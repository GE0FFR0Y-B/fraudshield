"""Centre d'alertes, détail, affectation, commentaires, conclusion, clôture, investigations."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import has_perm, request_ip, require
from app.api.serializers import alert_out, comment_out, investigation_out, page, score_out, tx_out, user_brief
from app.core.database import get_db
from app.core.errors import AppError
from app.models import Alert, AlertEvent, Comment, Investigation, RiskScore, User
from app.repositories.queries import ALERT_SORT, alerts_query, paginate
from app.schemas.api import AlertPatch, CommentIn, ConcludeIn, ReasonIn
from app.services import alerts as svc

router = APIRouter(tags=["Alertes"])


def _get(db: Session, alert_id: int) -> Alert:
    a = db.get(Alert, alert_id)
    if a is None:
        raise AppError(404, "not_found")
    return a


@router.get("/alerts")
def list_alerts(status: list[str] | None = Query(None), priority: str | None = Query(None, pattern="^(high|critical)$"),
                assigned: str | None = None, channel: str | None = None, date_from: datetime | None = None,
                date_to: datetime | None = None, min_score: float | None = None, overdue: bool | None = None,
                q: str | None = None, sort: str = "created_at", order: str = Query("desc", pattern="^(asc|desc)$"),
                page_no: int = Query(1, alias="page", ge=1), page_size: int = Query(20, ge=1, le=100),
                db: Session = Depends(get_db), user: User = Depends(require("alerts:read"))):
    stmt = alerts_query(user, status, priority, assigned, channel, date_from, date_to, min_score, overdue, q)
    total, stmt = paginate(db, stmt, page_no, page_size, ALERT_SORT.get(sort, Alert.created_at), order == "desc")
    show = has_perm(user, "transactions:view_refs")
    return page([alert_out(a, show) for a in db.execute(stmt).scalars().unique().all()], total, page_no, page_size)


@router.get("/alerts/{alert_id}")
def alert_detail(alert_id: int, db: Session = Depends(get_db), user: User = Depends(require("alerts:read"))):
    a = _get(db, alert_id)
    show = has_perm(user, "transactions:view_refs")
    events = db.execute(select(AlertEvent).where(AlertEvent.alert_id == a.id).order_by(AlertEvent.id)).scalars().all()
    comments = db.execute(select(Comment).where(Comment.alert_id == a.id).order_by(Comment.id)).scalars().all()
    invs = db.execute(select(Investigation).where(Investigation.alert_id == a.id).order_by(Investigation.id)).scalars().all()
    scores = db.execute(select(RiskScore).where(RiskScore.transaction_id == a.transaction_id).order_by(RiskScore.id.desc())).scalars().all()
    return {
        **alert_out(a, show),
        "transaction_detail": tx_out(a.transaction, show, a.score, a.id),
        "score_detail": score_out(a.score, full=True),
        "score_history": [score_out(s) for s in scores],
        "events": [{"id": e.id, "type": e.event_type, "old": e.old_value, "new": e.new_value, "data": e.data_json,
                    "created_at": e.created_at, "actor": user_brief(e.actor)} for e in events],
        "comments": [comment_out(c) for c in comments],
        "investigations": [investigation_out(i) for i in invs],
        "disclaimer": "score_is_not_proof",
    }


@router.patch("/alerts/{alert_id}")
def patch_alert(alert_id: int, body: AlertPatch, request: Request, db: Session = Depends(get_db), user: User = Depends(require("alerts:work"))):
    a = _get(db, alert_id)
    kwargs = {}
    if "status" in body.model_fields_set and body.status is not None:
        kwargs["status"] = body.status
    if "assigned_to" in body.model_fields_set:
        kwargs["assigned_to"] = body.assigned_to
    svc.update_alert(db, a, user, ip=request_ip(request), **kwargs)
    db.commit()
    return alert_out(a, has_perm(user, "transactions:view_refs"))


@router.post("/alerts/{alert_id}/comments", status_code=201)
def comment(alert_id: int, body: CommentIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require("alerts:work"))):
    a = _get(db, alert_id)
    c = svc.add_comment(db, a, user, body.content, request_ip(request))
    db.commit()
    return comment_out(c)


@router.post("/alerts/{alert_id}/conclude")
def conclude(alert_id: int, body: ConcludeIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require("alerts:work"))):
    a = _get(db, alert_id)
    inv = svc.conclude(db, a, user, body.conclusion, body.closure_reason, body.notes, request_ip(request))
    db.commit()
    return investigation_out(inv)


@router.post("/alerts/{alert_id}/close")
def close(alert_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require("alerts:work"))):
    a = _get(db, alert_id)
    svc.close(db, a, user, request_ip(request))
    db.commit()
    return alert_out(a, has_perm(user, "transactions:view_refs"))


@router.post("/alerts/{alert_id}/reopen")
def reopen(alert_id: int, body: ReasonIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require("alerts:reopen"))):
    a = _get(db, alert_id)
    svc.reopen(db, a, user, body.reason, request_ip(request))
    db.commit()
    return alert_out(a, has_perm(user, "transactions:view_refs"))


@router.post("/alerts/escalate-overdue")
def escalate(db: Session = Depends(get_db), user: User = Depends(require("escalation:run"))):
    n = svc.run_escalation(db, user)
    db.commit()
    return {"escalated": n}


@router.get("/investigations")
def list_investigations(conclusion: str | None = Query(None, pattern="^(confirmed|not_confirmed)$"), author: int | None = None,
                        date_from: datetime | None = None, date_to: datetime | None = None,
                        page_no: int = Query(1, alias="page", ge=1), page_size: int = Query(20, ge=1, le=100),
                        db: Session = Depends(get_db), _: User = Depends(require("alerts:read"))):
    stmt = select(Investigation)
    if conclusion:
        stmt = stmt.where(Investigation.conclusion == conclusion)
    if author:
        stmt = stmt.where(Investigation.created_by == author)
    if date_from:
        stmt = stmt.where(Investigation.created_at >= date_from)
    if date_to:
        stmt = stmt.where(Investigation.created_at <= date_to)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(Investigation.id.desc()).limit(page_size).offset((page_no - 1) * page_size)).scalars().unique().all()
    return page([investigation_out(i) for i in rows], total, page_no, page_size)
