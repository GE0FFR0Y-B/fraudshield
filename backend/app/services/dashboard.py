"""Indicateurs du tableau de bord (agrégations SQL + calculs Python pour les durées)."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import Alert, Investigation, ModelVersion, RiskScore, Transaction
from app.services import settings_service as cfg_svc
from app.services.alerts import OPEN_STATUSES


def _d(v) -> str:
    return str(v)[:10]


def summary(db: Session, date_from: datetime | None = None, date_to: datetime | None = None) -> dict:
    now = utcnow()
    date_to = date_to or now
    date_from = date_from or (date_to - timedelta(days=30))
    cfg = cfg_svc.get_all(db)

    tx_range = [Transaction.occurred_at >= date_from, Transaction.occurred_at <= date_to]
    al_range = [Alert.created_at >= date_from, Alert.created_at <= date_to]

    tx_count = db.execute(select(func.count(Transaction.id)).where(*tx_range)).scalar_one()
    scored = db.execute(select(func.count(RiskScore.id)).join(Transaction, RiskScore.transaction_id == Transaction.id)
                        .where(RiskScore.is_current.is_(True), *tx_range)).scalar_one()
    levels = {k: 0 for k in ("low", "moderate", "high", "critical")}
    for lvl, n in db.execute(select(RiskScore.risk_level, func.count(RiskScore.id)).join(Transaction, RiskScore.transaction_id == Transaction.id)
                             .where(RiskScore.is_current.is_(True), *tx_range).group_by(RiskScore.risk_level)):
        levels[lvl] = n

    alerts_total = db.execute(select(func.count(Alert.id)).where(*al_range)).scalar_one()
    by_status = {s: 0 for s in ("new", "assigned", "in_progress", "pending", "confirmed", "not_confirmed", "closed")}
    for st, n in db.execute(select(Alert.status, func.count(Alert.id)).where(*al_range).group_by(Alert.status)):
        by_status[st] = n
    by_priority = {"high": 0, "critical": 0}
    for p, n in db.execute(select(Alert.priority, func.count(Alert.id)).where(*al_range).group_by(Alert.priority)):
        by_priority[p] = n
    by_channel = {c: n for c, n in db.execute(select(Transaction.channel, func.count(Alert.id)).join(Transaction, Alert.transaction_id == Transaction.id)
                                              .where(*al_range).group_by(Transaction.channel).order_by(func.count(Alert.id).desc()))}
    overdue = db.execute(select(func.count(Alert.id)).where(Alert.status.in_(OPEN_STATUSES), Alert.due_at < now)).scalar_one()
    open_total = db.execute(select(func.count(Alert.id)).where(Alert.status.in_(OPEN_STATUSES))).scalar_one()

    # Séries temporelles journalières
    series: dict[str, dict] = defaultdict(lambda: {"transactions": 0, "alerts": 0, "closed": 0})
    for d, n in db.execute(select(func.date(Transaction.occurred_at), func.count(Transaction.id)).where(*tx_range).group_by(func.date(Transaction.occurred_at))):
        series[_d(d)]["transactions"] = n
    for d, n in db.execute(select(func.date(Alert.created_at), func.count(Alert.id)).where(*al_range).group_by(func.date(Alert.created_at))):
        series[_d(d)]["alerts"] = n
    for d, n in db.execute(select(func.date(Alert.closed_at), func.count(Alert.id)).where(Alert.closed_at.is_not(None), Alert.closed_at >= date_from, Alert.closed_at <= date_to).group_by(func.date(Alert.closed_at))):
        series[_d(d)]["closed"] = n
    timeline = [{"date": k, **v} for k, v in sorted(series.items())]

    # Durées moyennes (heures)
    rows = db.execute(select(Alert.created_at, Alert.first_action_at, Alert.closed_at).where(*al_range)).all()
    take = [(f - c).total_seconds() / 3600 for c, f, _ in rows if f]
    close = [(x - c).total_seconds() / 3600 for c, _, x in rows if x]
    avg = lambda v: round(sum(v) / len(v), 2) if v else None  # noqa: E731
    closed_n = sum(1 for *_, x in rows if x)

    # Décisions des analystes et faux positifs estimés
    dec = {"confirmed": 0, "not_confirmed": 0}
    for c, n in db.execute(select(Investigation.conclusion, func.count(Investigation.id)).where(Investigation.created_at >= date_from, Investigation.created_at <= date_to).group_by(Investigation.conclusion)):
        dec[c] = n
    decided = dec["confirmed"] + dec["not_confirmed"]

    # Performance sur données étiquetées
    live = _live_metrics(db, tx_range, cfg["alert_min_score"])
    active = db.execute(select(ModelVersion).where(ModelVersion.status == "active")).scalars().first()
    top = db.execute(select(Alert).where(Alert.status.in_(OPEN_STATUSES)).join(RiskScore, Alert.score_id == RiskScore.id)
                     .order_by(RiskScore.score.desc(), Alert.created_at).limit(5)).scalars().unique().all()
    return {
        "period": {"from": date_from, "to": date_to},
        "kpis": {"transactions": tx_count, "scored": scored, "alerts": alerts_total, "open_alerts": open_total,
                 "overdue_alerts": overdue,
                 "alert_rate": round(alerts_total / tx_count, 4) if tx_count else 0,
                 "treatment_rate": round(closed_n / len(rows), 4) if rows else 0,
                 "avg_takeover_hours": avg(take), "avg_closure_hours": avg(close)},
        "levels": levels, "alerts_by_status": by_status, "alerts_by_priority": by_priority, "alerts_by_channel": by_channel,
        "timeline": timeline,
        "decisions": {**dec, "false_positive_rate": round(dec["not_confirmed"] / decided, 4) if decided else None},
        "model_performance": {"live": live, "active_model": None if active is None else {
            "version": active.version, "selected_model": active.metrics_json.get("selected_model"),
            "test": active.metrics_json.get("test")}},
        "top_alerts": [{"id": a.id, "score": a.score.score, "priority": a.priority, "status": a.status,
                        "external_id": a.transaction.external_id, "amount": float(a.transaction.amount),
                        "currency": a.transaction.currency} for a in top],
        "alert_min_score": cfg["alert_min_score"],
    }


def _live_metrics(db: Session, tx_range: list, threshold: float) -> dict | None:
    rows = db.execute(select(Transaction.label_fraud, RiskScore.score).join(RiskScore, RiskScore.transaction_id == Transaction.id)
                      .where(RiskScore.is_current.is_(True), Transaction.label_fraud.is_not(None), *tx_range)).all()
    if not rows:
        return None
    y = [1 if r[0] else 0 for r in rows]
    s = [r[1] for r in rows]
    tp = sum(1 for a, b in zip(y, s) if a and b >= threshold)
    fp = sum(1 for a, b in zip(y, s) if not a and b >= threshold)
    fn = sum(1 for a, b in zip(y, s) if a and b < threshold)
    tn = len(y) - tp - fp - fn
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    out = {"labeled": len(y), "positives": sum(y), "threshold": threshold,
           "precision": round(prec, 4), "recall": round(rec, 4),
           "f1": round(2 * prec * rec / (prec + rec), 4) if prec + rec else 0.0,
           "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp}, "pr_auc": None}
    if 0 < sum(y) < len(y):
        from sklearn.metrics import average_precision_score
        out["pr_auc"] = round(float(average_precision_score(y, s)), 4)
    return out
