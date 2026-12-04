"""Conversion ORM → dictionnaires JSON (masquage des références selon les droits)."""
from __future__ import annotations

from app.core.database import utcnow
from app.models import Alert, Comment, Investigation, RiskScore, Transaction, User
from app.services import alerts as alerts_svc


def mask_ref(ref: str | None) -> str | None:
    if not ref:
        return ref
    return f"{ref[:4]}•••{ref[-2:]}" if len(ref) > 6 else "•••"


def user_brief(u: User | None) -> dict | None:
    return None if u is None else {"id": u.id, "name": u.name}


def tx_out(t: Transaction, show_refs: bool, score: RiskScore | None = None, alert_id: int | None = None) -> dict:
    refs = (lambda r: r) if show_refs else mask_ref
    status = "unscored" if score is None else ("alerted" if alert_id else "scored")
    return {
        "id": t.id, "external_id": t.external_id, "account_ref": refs(t.account_ref), "occurred_at": t.occurred_at,
        "amount": float(t.amount), "currency": t.currency, "channel": t.channel,
        "merchant_category": t.merchant_category, "country_code": t.country_code,
        "device_ref": refs(t.device_ref), "label_fraud": t.label_fraud, "import_id": t.import_id,
        "created_at": t.created_at, "status": status, "alert_id": alert_id,
        "score": None if score is None else score.score,
        "risk_level": None if score is None else score.risk_level,
    }


def score_out(s: RiskScore | None, full: bool = False) -> dict | None:
    if s is None:
        return None
    d = {"id": s.id, "score": s.score, "rules_score": s.rules_score, "ml_score": s.ml_score,
         "risk_level": s.risk_level, "model_version": s.model_version, "rules_version": s.rules_version,
         "scored_at": s.scored_at}
    if full:
        d |= {"explanation": s.explanation_json, "features": s.features_json}
    return d


def alert_out(a: Alert, show_refs: bool) -> dict:
    now = utcnow()
    return {
        "id": a.id, "status": a.status, "priority": a.priority, "score": a.score.score,
        "risk_level": a.score.risk_level, "created_at": a.created_at, "updated_at": a.updated_at,
        "due_at": a.due_at, "is_overdue": alerts_svc.is_overdue(a, now), "escalated_at": a.escalated_at,
        "closed_at": a.closed_at, "conclusion": a.conclusion, "closure_reason": a.closure_reason,
        "assigned_to": user_brief(a.assignee),
        "transaction": {"id": a.transaction.id, "external_id": a.transaction.external_id,
                        "amount": float(a.transaction.amount), "currency": a.transaction.currency,
                        "channel": a.transaction.channel, "occurred_at": a.transaction.occurred_at,
                        "account_ref": a.transaction.account_ref if show_refs else mask_ref(a.transaction.account_ref)},
    }


def comment_out(c: Comment) -> dict:
    return {"id": c.id, "content": c.content, "created_at": c.created_at, "author": user_brief(c.author)}


def investigation_out(i: Investigation) -> dict:
    return {"id": i.id, "alert_id": i.alert_id, "conclusion": i.conclusion, "closure_reason": i.closure_reason,
            "notes": i.notes, "created_at": i.created_at, "author": user_brief(i.author),
            "validated_at": i.validated_at, "validated_by": i.validated_by,
            "alert_status": i.alert.status, "score": i.alert.score.score,
            "transaction_external_id": i.alert.transaction.external_id}


def page(items: list, total: int, page_no: int, page_size: int) -> dict:
    return {"items": items, "total": total, "page": page_no, "page_size": page_size,
            "pages": max(1, -(-total // page_size))}
