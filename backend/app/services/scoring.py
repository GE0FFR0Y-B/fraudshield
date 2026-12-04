"""Chaîne de scoring : variables → règles → modèle ML → agrégation → alerte éventuelle."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import utcnow
from app.models import Alert, AlertEvent, Rule, RiskScore, Transaction
from app.services import alerts as alerts_svc
from app.services import model_registry, rules_engine
from app.services import settings_service as cfg_svc
from ml.features.engineering import FEATURE_COLUMNS, build_features

log = logging.getLogger("fraudshield.scoring")
CHUNK = 400
AGG_FORMULA = "min(100, max(r, m) + 0.25 × min(r, m))"


@dataclass
class ScoreSummary:
    scored: int = 0
    alerts_created: int = 0
    levels: dict = field(default_factory=lambda: {"low": 0, "moderate": 0, "high": 0, "critical": 0})
    model_version: str | None = None


def aggregate(rules_score: float, ml_score: float | None) -> float:
    if ml_score is None:
        return float(min(100.0, rules_score))
    hi, lo = max(rules_score, ml_score), min(rules_score, ml_score)
    return float(min(100.0, hi + 0.25 * lo))


def tx_frame(rows: list[Transaction]) -> pd.DataFrame:
    return pd.DataFrame({
        "transaction_id": [r.external_id for r in rows],
        "account_ref": [r.account_ref for r in rows],
        "transaction_timestamp": [r.occurred_at for r in rows],
        "amount": [float(r.amount) for r in rows],
        "currency": [r.currency for r in rows],
        "channel": [r.channel for r in rows],
        "merchant_category": [r.merchant_category for r in rows],
        "country_code": [r.country_code for r in rows],
        "device_ref": [r.device_ref for r in rows],
    })


def _history(db: Session, rows: list[Transaction]) -> pd.DataFrame | None:
    accounts = sorted({r.account_ref for r in rows if r.account_ref})
    if not accounts:
        return None
    lo = min(r.occurred_at for r in rows) - pd.Timedelta(days=get_settings().history_days)
    hi = max(r.occurred_at for r in rows)
    ids = {r.id for r in rows}
    found: list[Transaction] = []
    for i in range(0, len(accounts), CHUNK):
        q = select(Transaction).where(Transaction.account_ref.in_(accounts[i:i + CHUNK]),
                                      Transaction.occurred_at >= lo, Transaction.occurred_at <= hi)
        found += [t for t in db.execute(q).scalars() if t.id not in ids]
    return tx_frame(found) if found else None


def score_transactions(db: Session, rows: list[Transaction], create_alerts: bool = True) -> ScoreSummary:
    summary = ScoreSummary()
    if not rows:
        return summary
    cfg = cfg_svc.get_all(db)
    rules = db.execute(select(Rule)).scalars().all()
    scorer, mver = (model_registry.get_active_scorer(db) if cfg["ml_enabled"] else (None, None))
    summary.model_version = mver
    rules_version = f"rv{cfg['rules_version']}"

    for start in range(0, len(rows), 5000):  # lots de 5000 pour limiter la mémoire
        part = rows[start:start + 5000]
        tx = tx_frame(part)
        feats = build_features(tx, _history(db, part))
        r_scores, r_trig = rules_engine.evaluate_rules(rules, feats, tx)
        if scorer is not None:
            m_scores, m_factors = scorer.score(feats)
        else:
            m_scores, m_factors = [None] * len(part), [[] for _ in part]
        db.execute(update(RiskScore).where(RiskScore.transaction_id.in_([t.id for t in part])).values(is_current=False))
        existing = {a.transaction_id: a for a in db.execute(
            select(Alert).where(Alert.transaction_id.in_([t.id for t in part]))).scalars()}
        for i, t in enumerate(part):
            ml = None if m_scores[i] is None else float(m_scores[i])
            final = aggregate(float(r_scores[i]), ml)
            level = cfg_svc.level_for(final, cfg["thresholds"])
            rs = RiskScore(
                transaction_id=t.id, score=round(final, 2), rules_score=round(float(r_scores[i]), 2),
                ml_score=None if ml is None else round(ml, 2), risk_level=level, model_version=mver,
                rules_version=rules_version, is_current=True, scored_at=utcnow(),
                features_json={c: round(float(feats.iloc[i][c]), 4) for c in FEATURE_COLUMNS},
                explanation_json={
                    "rules": r_trig[i],
                    "ml": {"score": None if ml is None else round(ml, 1), "model_version": mver, "factors": m_factors[i]},
                    "aggregation": {"rules_score": round(float(r_scores[i]), 1), "ml_score": None if ml is None else round(ml, 1),
                                    "formula": AGG_FORMULA},
                })
            db.add(rs)
            db.flush()
            summary.scored += 1
            summary.levels[level] += 1
            if create_alerts and final >= cfg["alert_min_score"]:
                if t.id in existing:
                    a = existing[t.id]
                    old = a.score_id
                    a.score_id = rs.id
                    alerts_svc.add_event(db, a, None, "rescored", old, rs.id, {"score": rs.score})
                else:
                    alerts_svc.open_alert(db, t, rs, cfg)
                    summary.alerts_created += 1
    db.flush()
    return summary
