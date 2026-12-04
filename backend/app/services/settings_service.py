"""Paramètres applicatifs persistés (seuils, SLA, session…)."""
from __future__ import annotations

import copy

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Setting, User

DEFAULTS: dict = {
    "thresholds": {"moderate": 30, "high": 60, "critical": 80},
    "alert_min_score": 60,
    "sla_hours": {"high": 24, "critical": 4},
    "session_timeout_minutes": 30,
    "allow_negative_amounts": False,
    "ml_enabled": True,
    "rules_version": 1,
    "retention_days": 365,
}


def get_all(db: Session) -> dict:
    out = copy.deepcopy(DEFAULTS)
    for s in db.execute(select(Setting)).scalars():
        if s.key in out:
            out[s.key] = s.value
    return out


def get(db: Session, key: str):
    return get_all(db)[key]


def set_value(db: Session, key: str, value, user: User | None = None) -> None:
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value, updated_by=user.id if user else None))
    else:
        row.value = value
        row.updated_by = user.id if user else None
    db.flush()


def validate(payload: dict) -> dict:
    """Valide un lot de paramètres modifiables ; lève AppError(422) sinon."""
    clean: dict = {}
    for key, val in payload.items():
        if key not in DEFAULTS or key == "rules_version":
            raise AppError(422, "setting_unknown", key=key)
        if key == "thresholds":
            m, h, c = (int(val.get(k, -1)) for k in ("moderate", "high", "critical"))
            if not (0 < m < h < c <= 100):
                raise AppError(422, "thresholds_invalid")
            val = {"moderate": m, "high": h, "critical": c}
        elif key == "alert_min_score":
            val = int(val)
            if not 1 <= val <= 100:
                raise AppError(422, "alert_min_score_invalid")
        elif key == "sla_hours":
            val = {"high": int(val.get("high", 24)), "critical": int(val.get("critical", 4))}
            if not (0 < val["critical"] <= val["high"] <= 24 * 30):
                raise AppError(422, "sla_invalid")
        elif key == "session_timeout_minutes":
            val = int(val)
            if not 5 <= val <= 480:
                raise AppError(422, "session_timeout_invalid")
        elif key == "retention_days":
            val = int(val)
            if not 30 <= val <= 3650:
                raise AppError(422, "retention_invalid")
        elif key in ("allow_negative_amounts", "ml_enabled"):
            val = bool(val)
        clean[key] = val
    return clean


def level_for(score: float, thresholds: dict) -> str:
    if score >= thresholds["critical"]:
        return "critical"
    if score >= thresholds["high"]:
        return "high"
    if score >= thresholds["moderate"]:
        return "moderate"
    return "low"
