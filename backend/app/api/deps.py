"""Dépendances FastAPI : session, utilisateur courant, contrôle des permissions."""
from __future__ import annotations

from datetime import datetime, timezone

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import decode_token, permissions_for
from app.models import RevokedToken, User

bearer = HTTPBearer(auto_error=False)


def request_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if creds is None:
        raise AppError(401, "not_authenticated")
    try:
        payload = decode_token(creds.credentials)
    except jwt.ExpiredSignatureError:
        raise AppError(401, "session_expired")
    except jwt.PyJWTError:
        raise AppError(401, "not_authenticated")
    if db.get(RevokedToken, payload["jti"]):
        raise AppError(401, "not_authenticated")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise AppError(401, "not_authenticated")
    user._jti = payload["jti"]  # type: ignore[attr-defined]
    user._exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)  # type: ignore[attr-defined]
    return user


def require(*needed: str):
    """Exige TOUTES les permissions listées (vérification serveur, indépendante de l'interface)."""
    def dep(user: User = Depends(get_current_user)) -> User:
        have = permissions_for(user.role_names)
        if not all(p in have for p in needed):
            raise AppError(403, "forbidden")
        return user
    return dep


def has_perm(user: User, perm: str) -> bool:
    return perm in permissions_for(user.role_names)
