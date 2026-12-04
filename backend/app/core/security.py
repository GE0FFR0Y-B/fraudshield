"""Sécurité : hachage Argon2id, jetons JWT, politique de mots de passe et matrice RBAC."""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings

_ph = PasswordHasher()  # Argon2id par défaut
_DUMMY_HASH = _ph.hash("dummy-password-for-timing")

ROLES = {
    "admin": "Administrateur / Administrator",
    "analyst": "Analyste fraude / Fraud analyst",
    "supervisor": "Superviseur / Supervisor",
    "auditor": "Auditeur / Auditor (lecture / read-only)",
}

# Matrice de permissions (moindre privilège). Contrôlée CÔTÉ SERVEUR sur chaque route.
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "admin": {"users:read", "users:write", "settings:read", "settings:write", "rules:read", "rules:write",
              "models:read", "models:approve", "models:activate", "models:register", "imports:create",
              "imports:read", "transactions:read", "transactions:view_refs", "transactions:score",
              "alerts:read", "dashboard:read", "reports:export", "audit:read", "escalation:run"},
    "analyst": {"imports:create", "imports:read", "transactions:read", "transactions:view_refs",
                "transactions:score", "alerts:read", "alerts:work", "dashboard:read", "rules:read"},
    "supervisor": {"imports:create", "imports:read", "transactions:read", "transactions:view_refs",
                   "transactions:score", "alerts:read", "alerts:work", "alerts:assign_others",
                   "alerts:close_confirmed", "alerts:reopen", "dashboard:read", "reports:export",
                   "rules:read", "settings:read", "models:read", "models:approve", "escalation:run",
                   "users:assignable"},
    "auditor": {"imports:read", "transactions:read", "alerts:read", "dashboard:read", "reports:export",
                "audit:read", "rules:read", "models:read"},
}


def permissions_for(role_names: list[str]) -> set[str]:
    perms: set[str] = set()
    for r in role_names:
        perms |= ROLE_PERMISSIONS.get(r, set())
    return perms


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return _ph.verify(hashed or _DUMMY_HASH, password) and hashed is not None
    except (VerifyMismatchError, InvalidHashError):
        return False


def password_policy_errors(password: str, *identifiers: str) -> list[str]:
    errs = []
    if len(password) < 10:
        errs.append("password_too_short")
    if not re.search(r"[a-z]", password) or not re.search(r"[A-Z]", password):
        errs.append("password_needs_mixed_case")
    if not re.search(r"\d", password):
        errs.append("password_needs_digit")
    if any(i and i.lower() in password.lower() for i in identifiers if len(i or "") >= 4):
        errs.append("password_contains_identifier")
    return errs


def create_token(user_id: int, minutes: int, purpose: str = "access") -> tuple[str, str, datetime]:
    s = get_settings()
    jti = secrets.token_hex(16)
    exp = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    token = jwt.encode({"sub": str(user_id), "jti": jti, "exp": exp, "purpose": purpose,
                        "iat": datetime.now(timezone.utc)}, s.secret_key, algorithm="HS256")
    return token, jti, exp


def decode_token(token: str, purpose: str = "access") -> dict:
    payload = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"], options={"require": ["exp", "sub", "jti"]})
    if payload.get("purpose") != purpose:
        raise jwt.InvalidTokenError("wrong purpose")
    return payload
