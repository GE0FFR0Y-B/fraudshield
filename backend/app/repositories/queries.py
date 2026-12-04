"""Requêtes filtrées/paginées réutilisables (tri et pagination côté serveur)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import Alert, RiskScore, Transaction, User
from app.services.alerts import OPEN_STATUSES

TX_SORT = {"occurred_at": Transaction.occurred_at, "amount": Transaction.amount, "score": RiskScore.score,
           "created_at": Transaction.created_at}
ALERT_SORT = {"created_at": Alert.created_at, "due_at": Alert.due_at, "updated_at": Alert.updated_at,
              "score": RiskScore.score, "priority": Alert.priority, "status": Alert.status}


def transactions_query(q: str | None, date_from: datetime | None, date_to: datetime | None, min_amount: float | None,
                       max_amount: float | None, channel: str | None, risk_level: str | None, status: str | None,
                       import_id: int | None, currency: str | None) -> Select:
    stmt = (select(Transaction, RiskScore, Alert.id)
            .outerjoin(RiskScore, and_(RiskScore.transaction_id == Transaction.id, RiskScore.is_current.is_(True)))
            .outerjoin(Alert, Alert.transaction_id == Transaction.id))
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Transaction.external_id).like(like), func.lower(func.coalesce(Transaction.account_ref, "")).like(like)))
    if date_from:
        stmt = stmt.where(Transaction.occurred_at >= date_from)
    if date_to:
        stmt = stmt.where(Transaction.occurred_at <= date_to)
    if min_amount is not None:
        stmt = stmt.where(Transaction.amount >= min_amount)
    if max_amount is not None:
        stmt = stmt.where(Transaction.amount <= max_amount)
    if channel:
        stmt = stmt.where(Transaction.channel == channel)
    if currency:
        stmt = stmt.where(Transaction.currency == currency.upper())
    if import_id:
        stmt = stmt.where(Transaction.import_id == import_id)
    if risk_level:
        stmt = stmt.where(RiskScore.risk_level == risk_level)
    if status == "alerted":
        stmt = stmt.where(Alert.id.is_not(None))
    elif status == "scored":
        stmt = stmt.where(RiskScore.id.is_not(None), Alert.id.is_(None))
    elif status == "unscored":
        stmt = stmt.where(RiskScore.id.is_(None))
    return stmt


def alerts_query(user: User, statuses: list[str] | None, priority: str | None, assigned: str | None, channel: str | None,
                 date_from: datetime | None, date_to: datetime | None, min_score: float | None, overdue: bool | None,
                 q: str | None) -> Select:
    stmt = (select(Alert).join(Transaction, Alert.transaction_id == Transaction.id)
            .join(RiskScore, Alert.score_id == RiskScore.id))
    if statuses:
        stmt = stmt.where(Alert.status.in_(statuses))
    if priority:
        stmt = stmt.where(Alert.priority == priority)
    if assigned == "me":
        stmt = stmt.where(Alert.assigned_to == user.id)
    elif assigned == "unassigned":
        stmt = stmt.where(Alert.assigned_to.is_(None))
    elif assigned and assigned.isdigit():
        stmt = stmt.where(Alert.assigned_to == int(assigned))
    if channel:
        stmt = stmt.where(Transaction.channel == channel)
    if date_from:
        stmt = stmt.where(Alert.created_at >= date_from)
    if date_to:
        stmt = stmt.where(Alert.created_at <= date_to)
    if min_score is not None:
        stmt = stmt.where(RiskScore.score >= min_score)
    if overdue:
        stmt = stmt.where(Alert.status.in_(OPEN_STATUSES), Alert.due_at < utcnow())
    if q:
        like = f"%{q.strip().lower()}%"
        cond = [func.lower(Transaction.external_id).like(like)]
        if q.strip().isdigit():
            cond.append(Alert.id == int(q.strip()))
        stmt = stmt.where(or_(*cond))
    return stmt


def paginate(db: Session, stmt: Select, page: int, page_size: int, order_col, desc: bool):
    total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    stmt = stmt.order_by(order_col.desc() if desc else order_col.asc()).limit(page_size).offset((page - 1) * page_size)
    return total, stmt
