"""Cycle de vie des alertes : affectation, statuts, commentaires, conclusion, clôture, escalade."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.core.errors import AppError
from app.core.security import permissions_for
from app.models import Alert, AlertEvent, Comment, Investigation, RiskScore, Transaction, User
from app.services import audit

STATUSES = ["new", "assigned", "in_progress", "pending", "confirmed", "not_confirmed", "closed"]
OPEN_STATUSES = {"new", "assigned", "in_progress", "pending"}
TRANSITIONS = {
    "new": {"assigned", "in_progress"},
    "assigned": {"new", "in_progress", "pending"},
    "in_progress": {"assigned", "pending"},
    "pending": {"in_progress", "assigned"},
}
_UNSET = object()


def perms(user: User) -> set[str]:
    return permissions_for(user.role_names)


def add_event(db: Session, alert: Alert, actor: User | None, event_type: str, old=None, new=None, data=None) -> None:
    db.add(AlertEvent(alert_id=alert.id, actor_id=actor.id if actor else None, event_type=event_type,
                      old_value=None if old is None else str(old), new_value=None if new is None else str(new),
                      data_json=data or {}))


def is_overdue(alert: Alert, now: datetime | None = None) -> bool:
    return alert.status in OPEN_STATUSES and alert.due_at is not None and alert.due_at < (now or utcnow())


def open_alert(db: Session, tx: Transaction, score: RiskScore, cfg: dict) -> Alert:
    priority = "critical" if score.risk_level == "critical" else "high"
    due = utcnow() + timedelta(hours=cfg["sla_hours"][priority])
    alert = Alert(transaction_id=tx.id, score_id=score.id, priority=priority, status="new", due_at=due)
    db.add(alert)
    db.flush()
    add_event(db, alert, None, "created", new=f"{score.score:.0f}", data={"priority": priority})
    audit.record(db, None, "alert.create", "alert", alert.id, {"transaction": tx.external_id, "score": round(score.score, 1)})
    return alert


def _check_open(alert: Alert) -> None:
    if alert.status == "closed":
        raise AppError(409, "alert_closed")
    if alert.status in ("confirmed", "not_confirmed"):
        raise AppError(409, "alert_concluded")


def _can_handle(user: User, alert: Alert) -> bool:
    return "alerts:assign_others" in perms(user) or alert.assigned_to in (None, user.id)


def update_alert(db: Session, alert: Alert, user: User, status=_UNSET, assigned_to=_UNSET, ip=None) -> Alert:
    _check_open(alert)
    if not _can_handle(user, alert):
        raise AppError(403, "alert_not_yours")
    old_status, old_assignee = alert.status, alert.assigned_to
    new_assignee = old_assignee
    if assigned_to is not _UNSET:
        if assigned_to is not None:
            target = db.get(User, assigned_to)
            if target is None or not target.is_active or "alerts:work" not in perms(target):
                raise AppError(422, "assignee_invalid")
            if assigned_to != user.id and "alerts:assign_others" not in perms(user):
                raise AppError(403, "forbidden")
        elif old_assignee not in (None, user.id) and "alerts:assign_others" not in perms(user):
            raise AppError(403, "forbidden")
        new_assignee = assigned_to
    new_status = old_status if status is _UNSET else status
    if status is _UNSET:
        if new_assignee is not None and old_status == "new":
            new_status = "assigned"
        elif new_assignee is None and old_status in ("assigned", "in_progress", "pending"):
            new_status = "new"
    if new_status in ("confirmed", "not_confirmed", "closed") or new_status not in STATUSES:
        raise AppError(422, "status_invalid")
    if new_status != old_status and new_status not in TRANSITIONS.get(old_status, set()):
        raise AppError(409, "transition_invalid", old=old_status, new=new_status)
    if new_status in ("in_progress", "pending", "assigned") and new_assignee is None:
        if "alerts:work" in perms(user):
            new_assignee = user.id  # prise en charge automatique
        else:
            raise AppError(422, "assignee_required")
    if new_status == "new" and new_assignee is not None:
        new_assignee = None
    alert.assigned_to, alert.status = new_assignee, new_status
    if old_status == "new" and new_status != "new" and alert.first_action_at is None:
        alert.first_action_at = utcnow()
    if new_assignee != old_assignee:
        add_event(db, alert, user, "assigned", old_assignee, new_assignee)
        audit.record(db, user, "alert.assign", "alert", alert.id, {"from": old_assignee, "to": new_assignee}, ip)
    if new_status != old_status:
        add_event(db, alert, user, "status_changed", old_status, new_status)
        audit.record(db, user, "alert.status", "alert", alert.id, {"from": old_status, "to": new_status}, ip)
    db.flush()
    db.refresh(alert, ["assignee"])
    return alert


def add_comment(db: Session, alert: Alert, user: User, content: str, ip=None) -> Comment:
    if alert.status == "closed":
        raise AppError(409, "alert_closed")
    c = Comment(alert_id=alert.id, user_id=user.id, content=content.strip())
    db.add(c)
    db.flush()
    add_event(db, alert, user, "commented", data={"comment_id": c.id})
    audit.record(db, user, "alert.comment", "alert", alert.id, {"comment_id": c.id}, ip)
    return c


def conclude(db: Session, alert: Alert, user: User, conclusion: str, reason: str, notes: str | None, ip=None) -> Investigation:
    _check_open(alert)
    if not _can_handle(user, alert) or (alert.assigned_to is None and "alerts:assign_others" not in perms(user)):
        raise AppError(403, "alert_not_yours")
    if conclusion not in ("confirmed", "not_confirmed"):
        raise AppError(422, "conclusion_invalid")
    reason = (reason or "").strip()
    if len(reason) < 3:  # RG-05 : un motif est obligatoire
        raise AppError(422, "closure_reason_required")
    if alert.status == "new":
        raise AppError(409, "alert_not_taken")
    inv = Investigation(alert_id=alert.id, conclusion=conclusion, closure_reason=reason,
                        notes=(notes or "").strip() or None, created_by=user.id)
    old = alert.status
    alert.status, alert.conclusion, alert.closure_reason = conclusion, conclusion, reason
    db.add(inv)
    db.flush()
    add_event(db, alert, user, "concluded", old, conclusion, {"reason": reason, "investigation_id": inv.id})
    audit.record(db, user, "alert.conclude", "alert", alert.id, {"conclusion": conclusion, "reason": reason}, ip)
    return inv


def close(db: Session, alert: Alert, user: User, ip=None) -> Alert:
    if alert.status not in ("confirmed", "not_confirmed"):
        raise AppError(409, "alert_not_concluded")
    if alert.status == "confirmed" and "alerts:close_confirmed" not in perms(user):
        raise AppError(403, "supervisor_validation_required")
    if not _can_handle(user, alert):
        raise AppError(403, "alert_not_yours")
    inv = db.execute(select(Investigation).where(Investigation.alert_id == alert.id).order_by(Investigation.id.desc())).scalars().first()
    if inv:
        inv.validated_by, inv.validated_at = user.id, utcnow()
    old = alert.status
    alert.status, alert.closed_at = "closed", utcnow()
    add_event(db, alert, user, "closed", old, "closed", {"conclusion": alert.conclusion})
    audit.record(db, user, "alert.close", "alert", alert.id, {"conclusion": alert.conclusion}, ip)
    return alert


def reopen(db: Session, alert: Alert, user: User, reason: str, ip=None) -> Alert:
    if alert.status not in ("closed", "confirmed", "not_confirmed"):
        raise AppError(409, "alert_not_closed")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise AppError(422, "reopen_reason_required")
    old, prev_conclusion = alert.status, alert.conclusion
    alert.status, alert.closed_at, alert.conclusion, alert.closure_reason = "in_progress", None, None, None
    if alert.assigned_to is None:
        alert.assigned_to = user.id
    add_event(db, alert, user, "reopened", old, "in_progress", {"reason": reason, "previous_conclusion": prev_conclusion})
    audit.record(db, user, "alert.reopen", "alert", alert.id, {"reason": reason, "previous_conclusion": prev_conclusion}, ip)
    return alert


def run_escalation(db: Session, actor: User | None = None) -> int:
    now = utcnow()
    rows = db.execute(select(Alert).where(Alert.status.in_(OPEN_STATUSES), Alert.due_at < now,
                                          Alert.escalated_at.is_(None))).scalars().all()
    for a in rows:
        a.escalated_at = now
        add_event(db, a, None, "escalated", data={"due_at": a.due_at.isoformat(), "priority": a.priority})
        audit.record(db, actor, "alert.escalate", "alert", a.id, {"priority": a.priority})
    db.flush()
    return len(rows)
