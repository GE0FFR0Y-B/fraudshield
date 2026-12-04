"""Journal d'audit chaîné : chaque entrée contient l'empreinte de la précédente."""
from __future__ import annotations

import hashlib
import json
import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import AuditLog, User

_lock = threading.Lock()
_SENSITIVE = ("password", "token", "secret", "authorization")


def _clean(meta: dict | None) -> dict:
    out = {}
    for k, v in (meta or {}).items():
        out[k] = "***" if any(s in k.lower() for s in _SENSITIVE) else v
    return json.loads(json.dumps(out, default=str))


def _digest(prev: str, actor_id, action, rtype, rid, created_iso, meta_json) -> str:
    raw = "|".join([prev, str(actor_id or ""), action, rtype, rid, created_iso, meta_json])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def record(db: Session, actor: User | None, action: str, resource_type: str = "", resource_id: str | int = "",
           metadata: dict | None = None, ip: str | None = None, actor_label: str | None = None) -> AuditLog:
    meta = _clean(metadata)
    created = utcnow().replace(microsecond=0)
    with _lock:
        last = db.execute(select(AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1)).scalar()
        prev = last or ""
        meta_json = json.dumps(meta, sort_keys=True, ensure_ascii=False)
        entry = AuditLog(
            actor_id=actor.id if actor else None,
            actor_label=actor_label or (actor.email if actor else "system"),
            action=action, resource_type=resource_type, resource_id=str(resource_id),
            metadata_json=meta, ip=ip, created_at=created, prev_hash=prev,
            entry_hash=_digest(prev, actor.id if actor else None, action, resource_type, str(resource_id),
                               created.isoformat(), meta_json))
        db.add(entry)
        db.flush()
    return entry


def verify_chain(db: Session) -> dict:
    prev = ""
    count = 0
    for e in db.execute(select(AuditLog).order_by(AuditLog.id)).scalars():
        meta_json = json.dumps(e.metadata_json, sort_keys=True, ensure_ascii=False)
        expected = _digest(prev, e.actor_id, e.action, e.resource_type, e.resource_id, e.created_at.isoformat(), meta_json)
        if e.prev_hash != prev or e.entry_hash != expected:
            return {"valid": False, "checked": count, "first_invalid_id": e.id}
        prev = e.entry_hash
        count += 1
    return {"valid": True, "checked": count, "first_invalid_id": None}
