"""Gestion des utilisateurs et des rôles (administration)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.auth import check_password_policy, user_out
from app.api.deps import request_ip, require
from app.api.serializers import page
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import ROLES, hash_password, permissions_for
from app.models import Role, User
from app.schemas.api import AdminPasswordReset, UserCreate, UserOut, UserUpdate
from app.services import audit

router = APIRouter(tags=["Utilisateurs"])


def _roles(db: Session, names: list[str]) -> list[Role]:
    rows = db.execute(select(Role).where(Role.name.in_(names))).scalars().all()
    if len(rows) != len(set(names)):
        raise AppError(422, "role_unknown")
    return list(rows)


def _active_admins(db: Session, excluding: int | None = None) -> int:
    q = select(User).where(User.is_active.is_(True))
    return sum(1 for u in db.execute(q).scalars() if "admin" in u.role_names and u.id != excluding)


@router.get("/roles")
def list_roles(db: Session = Depends(get_db), _: User = Depends(require("users:read"))):
    from app.core.security import ROLE_PERMISSIONS
    return [{"name": r, "description": d, "permissions": sorted(ROLE_PERMISSIONS[r])} for r, d in ROLES.items()]


@router.get("/users")
def list_users(q: str | None = None, role: str | None = None, active: bool | None = None,
               page_no: int = Query(1, alias="page", ge=1), page_size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db), _: User = Depends(require("users:read"))):
    stmt = select(User)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(User.name).like(like), func.lower(User.email).like(like), func.lower(func.coalesce(User.username, "")).like(like)))
    if active is not None:
        stmt = stmt.where(User.is_active.is_(active))
    users = [u for u in db.execute(stmt.order_by(User.name)).scalars().all() if not role or role in u.role_names]
    total = len(users)
    sl = users[(page_no - 1) * page_size: page_no * page_size]
    return page([user_out(u).model_dump(mode="json") for u in sl], total, page_no, page_size)


@router.get("/users/assignable")
def assignable(db: Session = Depends(get_db), _: User = Depends(require("alerts:read"))):
    out = [{"id": u.id, "name": u.name} for u in db.execute(select(User).where(User.is_active.is_(True)).order_by(User.name)).scalars()
           if "alerts:work" in permissions_for(u.role_names)]
    return out


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require("users:write"))):
    email = body.email.lower()
    if db.execute(select(User).where(User.email == email)).scalars().first():
        raise AppError(409, "email_taken")
    if body.username and db.execute(select(User).where(User.username == body.username)).scalars().first():
        raise AppError(409, "username_taken")
    check_password_policy(body.password, None, body.username or "", email.split("@")[0])
    u = User(name=body.name.strip(), email=email, username=body.username, password_hash=hash_password(body.password),
             language=body.language, roles=_roles(db, body.roles))
    db.add(u)
    db.flush()
    audit.record(db, admin, "user.create", "user", u.id, {"email": email, "roles": body.roles}, request_ip(request))
    db.commit()
    return user_out(u)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require("users:write"))):
    u = db.get(User, user_id)
    if u is None:
        raise AppError(404, "not_found")
    changes = body.model_dump(exclude_unset=True)
    if "email" in changes and changes["email"]:
        email = changes["email"].lower()
        other = db.execute(select(User).where(User.email == email, User.id != u.id)).scalars().first()
        if other:
            raise AppError(409, "email_taken")
        u.email = email
    if "username" in changes and changes["username"]:
        other = db.execute(select(User).where(User.username == changes["username"], User.id != u.id)).scalars().first()
        if other:
            raise AppError(409, "username_taken")
        u.username = changes["username"]
    if changes.get("name"):
        u.name = changes["name"].strip()
    if changes.get("language"):
        u.language = changes["language"]
    losing_admin = False
    if changes.get("roles") is not None:
        losing_admin = "admin" in u.role_names and "admin" not in changes["roles"]
        new_roles = _roles(db, changes["roles"])
    if changes.get("is_active") is False and "admin" in u.role_names:
        losing_admin = True
    if losing_admin and _active_admins(db, excluding=u.id) == 0:
        raise AppError(409, "last_admin")  # on garde toujours au moins un administrateur actif
    if changes.get("is_active") is False and u.id == admin.id:
        raise AppError(409, "cannot_deactivate_self")
    if changes.get("roles") is not None:
        old = u.role_names
        u.roles = new_roles
        audit.record(db, admin, "user.roles_change", "user", u.id, {"from": old, "to": sorted(changes["roles"])}, request_ip(request))
    if "is_active" in changes and changes["is_active"] is not None and changes["is_active"] != u.is_active:
        u.is_active = changes["is_active"]
        if u.is_active:
            u.failed_attempts, u.locked_until = 0, None
        audit.record(db, admin, "user.activate" if u.is_active else "user.deactivate", "user", u.id, {}, request_ip(request))
    audit.record(db, admin, "user.update", "user", u.id, {k: v for k, v in changes.items() if k not in ("roles", "is_active")}, request_ip(request))
    db.commit()
    return user_out(u)


@router.post("/users/{user_id}/reset-password", status_code=204)
def admin_reset_password(user_id: int, body: AdminPasswordReset, request: Request, db: Session = Depends(get_db), admin: User = Depends(require("users:write"))):
    u = db.get(User, user_id)
    if u is None:
        raise AppError(404, "not_found")
    check_password_policy(body.new_password, u, u.username or "")
    u.password_hash = hash_password(body.new_password)
    u.failed_attempts, u.locked_until = 0, None
    audit.record(db, admin, "user.password_reset_by_admin", "user", u.id, {}, request_ip(request))
    db.commit()
