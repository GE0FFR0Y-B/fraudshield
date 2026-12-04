"""Registre des versions de modèles ML : enregistrement, approbation, activation, retour arrière."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import ROOT_DIR, get_settings
from app.core.database import utcnow
from app.core.errors import AppError
from app.models import ModelVersion, User
from app.services import audit

log = logging.getLogger("fraudshield.models")
_cache: dict[str, object] = {}


def resolve(uri: str) -> Path:
    p = Path(uri)
    return p if p.is_absolute() else ROOT_DIR / p


def _load(mv: ModelVersion):
    if mv.version in _cache:
        return _cache[mv.version]
    from ml.inference.scorer import ModelScorer  # import tardif : scikit-learn est lourd
    scorer = ModelScorer.load(resolve(mv.artifact_uri))
    _cache[mv.version] = scorer
    return scorer


def clear_cache() -> None:
    _cache.clear()


def get_active_scorer(db: Session):
    """Retourne (scorer, version) du modèle actif, ou (None, None) si indisponible → repli sur les règles."""
    mv = db.execute(select(ModelVersion).where(ModelVersion.status == "active")).scalars().first()
    if mv is None:
        return None, None
    try:
        return _load(mv), mv.version
    except Exception:  # artefact absent ou incompatible : on dégrade proprement
        log.exception("Impossible de charger le modèle %s : repli sur les règles seules", mv.version)
        return None, None


def register_artifacts(db: Session, user: User | None = None) -> list[ModelVersion]:
    base = Path(get_settings().model_artifacts_dir)
    created: list[ModelVersion] = []
    if not base.exists():
        return created
    known = {v for (v,) in db.execute(select(ModelVersion.version))}
    for d in sorted(base.iterdir()):
        if not (d / "model.joblib").exists() or not (d / "metrics.json").exists():
            continue
        metrics = json.loads((d / "metrics.json").read_text(encoding="utf-8"))
        version = metrics.get("version", d.name)
        if version in known:
            continue
        try:
            uri = str(d.relative_to(ROOT_DIR))
        except ValueError:
            uri = str(d)
        mv = ModelVersion(version=version, artifact_uri=uri, metrics_json=metrics, status="candidate",
                          created_by=user.id if user else None)
        db.add(mv)
        created.append(mv)
    db.flush()
    for mv in created:
        audit.record(db, user, "model.register", "model", mv.id, {"version": mv.version})
    return created


def approve(db: Session, mv: ModelVersion, user: User) -> ModelVersion:
    if mv.status != "candidate":
        raise AppError(409, "model_not_candidate")
    if mv.created_by is not None and mv.created_by == user.id:
        raise AppError(403, "self_approval_forbidden")  # séparation des responsabilités
    mv.status, mv.approved_by, mv.approved_at = "approved", user.id, utcnow()
    audit.record(db, user, "model.approve", "model", mv.id, {"version": mv.version})
    return mv


def activate(db: Session, mv: ModelVersion, user: User | None) -> ModelVersion:
    if mv.status not in ("approved", "archived"):
        raise AppError(409, "model_not_approved")
    try:
        _cache.pop(mv.version, None)
        _load(mv)
    except Exception:
        raise AppError(422, "model_load_failed")
    previous = db.execute(select(ModelVersion).where(ModelVersion.status == "active")).scalars().all()
    for p in previous:
        p.status = "archived"
    rollback = mv.status == "archived"
    mv.status, mv.activated_at = "active", utcnow()
    audit.record(db, user, "model.rollback" if rollback else "model.activate", "model", mv.id,
                 {"version": mv.version, "previous": [p.version for p in previous]})
    return mv
