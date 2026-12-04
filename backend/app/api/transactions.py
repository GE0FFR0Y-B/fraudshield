"""Consultation des transactions et déclenchement du scoring."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import has_perm, request_ip, require
from app.api.serializers import page, score_out, tx_out
from app.core.database import get_db
from app.core.errors import AppError
from app.models import Alert, RiskScore, Transaction, User
from app.repositories.queries import TX_SORT, paginate, transactions_query
from app.services import audit, scoring

router = APIRouter(prefix="/transactions", tags=["Transactions"])


@router.get("")
def list_transactions(q: str | None = None, date_from: datetime | None = None, date_to: datetime | None = None,
                      min_amount: float | None = None, max_amount: float | None = None, channel: str | None = None,
                      risk_level: str | None = Query(None, pattern="^(low|moderate|high|critical)$"),
                      status: str | None = Query(None, pattern="^(unscored|scored|alerted)$"),
                      import_id: int | None = None, currency: str | None = Query(None, max_length=3),
                      sort: str = "occurred_at", order: str = Query("desc", pattern="^(asc|desc)$"),
                      page_no: int = Query(1, alias="page", ge=1), page_size: int = Query(20, ge=1, le=100),
                      db: Session = Depends(get_db), user: User = Depends(require("transactions:read"))):
    stmt = transactions_query(q, date_from, date_to, min_amount, max_amount, channel, risk_level, status, import_id, currency)
    total, stmt = paginate(db, stmt, page_no, page_size, TX_SORT.get(sort, Transaction.occurred_at), order == "desc")
    show = has_perm(user, "transactions:view_refs")
    items = [tx_out(t, show, s, aid) for t, s, aid in db.execute(stmt).all()]
    return page(items, total, page_no, page_size)


@router.get("/{tx_id}")
def get_transaction(tx_id: int, db: Session = Depends(get_db), user: User = Depends(require("transactions:read"))):
    t = db.get(Transaction, tx_id)
    if t is None:
        raise AppError(404, "not_found")
    show = has_perm(user, "transactions:view_refs")
    cur = db.execute(select(RiskScore).where(RiskScore.transaction_id == t.id, RiskScore.is_current.is_(True))).scalars().first()
    alert_id = db.execute(select(Alert.id).where(Alert.transaction_id == t.id)).scalar()
    history = db.execute(select(RiskScore).where(RiskScore.transaction_id == t.id).order_by(RiskScore.id.desc())).scalars().all()
    # Données brutes, variables calculées et résultat du modèle sont présentés séparément (§4.3).
    return {"transaction": tx_out(t, show, cur, alert_id), "raw": {**tx_out(t, show), "extra": t.data_json},
            "score": score_out(cur, full=True), "score_history": [score_out(h) for h in history],
            "disclaimer": "score_is_not_proof"}


@router.post("/{tx_id}/score")
def rescore(tx_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require("transactions:score"))):
    t = db.get(Transaction, tx_id)
    if t is None:
        raise AppError(404, "not_found")
    summary = scoring.score_transactions(db, [t])
    audit.record(db, user, "transaction.score", "transaction", t.id, {"alerts_created": summary.alerts_created}, request_ip(request))
    db.commit()
    cur = db.execute(select(RiskScore).where(RiskScore.transaction_id == t.id, RiskScore.is_current.is_(True))).scalars().first()
    return {"score": score_out(cur, full=True), "alerts_created": summary.alerts_created}
