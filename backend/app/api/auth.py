"""Authentification : connexion, déconnexion, rafraîchissement, profil, mot de passe."""
from __future__ import annotations

import logging
import smtplib
from datetime import timedelta
from email.message import EmailMessage

import jwt
from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.api.deps import bearer, get_current_user, request_ip
from app.core import ratelimit
from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.errors import AppError
from app.core.security import (create_token, decode_token, hash_password, password_policy_errors,
                               permissions_for, verify_password)
from app.models import RevokedToken, User
from app.schemas.api import ForgotIn, LoginIn, PasswordChange, ProfileUpdate, ResetIn, TokenOut, UserOut
from app.services import audit
from app.services import settings_service as cfg_svc

router = APIRouter(prefix="/auth", tags=["Authentification"])
log = logging.getLogger("fraudshield.auth")


def user_out(u: User) -> UserOut:
    return UserOut(id=u.id, name=u.name, email=u.email, username=u.username, is_active=u.is_active,
                   language=u.language, roles=u.role_names, permissions=sorted(permissions_for(u.role_names)),
                   last_login_at=u.last_login_at, created_at=u.created_at)


def check_password_policy(password: str, user_like: User | None = None, *extra: str) -> None:
    ids = [extra[0] if extra else "", user_like.email.split("@")[0] if user_like else ""]
    errs = password_policy_errors(password, *ids)
    if errs:
        raise AppError(422, "password_policy", rules=errs)


def _issue(db: Session, user: User) -> TokenOut:
    minutes = cfg_svc.get(db, "session_timeout_minutes")
    token, _, _ = create_token(user.id, minutes)
    return TokenOut(access_token=token, expires_in=minutes * 60, user=user_out(user))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    ip = request_ip(request)
    ratelimit.check(f"login:{ip}", s.rate_limit_login_per_minute)
    ident = body.identifier.strip()
    user = db.execute(select(User).where(or_(User.email == ident.lower(), User.username == ident))).scalars().first()
    now = utcnow()
    if user and user.locked_until and user.locked_until > now:
        audit.record(db, None, "auth.login_blocked", "user", user.id, {"identifier": ident}, ip, actor_label=ident)
        db.commit()
        raise AppError(423, "account_locked", until=user.locked_until.isoformat())
    ok = verify_password(body.password, user.password_hash if user else None)
    if not user or not ok or not user.is_active:
        if user:
            user.failed_attempts += 1
            if user.failed_attempts >= s.login_max_attempts:
                user.locked_until = now + timedelta(minutes=s.lockout_minutes)
                user.failed_attempts = 0
                audit.record(db, None, "auth.lockout", "user", user.id, {"minutes": s.lockout_minutes}, ip, actor_label=ident)
        audit.record(db, None, "auth.login_failed", "user", user.id if user else "", {"identifier": ident}, ip, actor_label=ident)
        db.commit()
        raise AppError(401, "invalid_credentials")
    user.failed_attempts, user.locked_until, user.last_login_at = 0, None, now
    audit.record(db, user, "auth.login", "user", user.id, {}, ip)
    out = _issue(db, user)
    db.commit()
    return out


@router.post("/logout", status_code=204)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < utcnow()))
    db.add(RevokedToken(jti=user._jti, expires_at=user._exp))  # type: ignore[attr-defined]
    audit.record(db, user, "auth.logout", "user", user.id, {}, request_ip(request))
    db.commit()


@router.post("/refresh", response_model=TokenOut)
def refresh(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Renouvelle le jeton (session glissante : l'inactivité est mesurée côté serveur par la durée de vie du jeton)."""
    db.add(RevokedToken(jti=user._jti, expires_at=user._exp))  # type: ignore[attr-defined]
    out = _issue(db, user)
    db.commit()
    return out


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileUpdate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.name is not None:
        user.name = body.name.strip()
    if body.language is not None:
        user.language = body.language
    audit.record(db, user, "user.profile_update", "user", user.id, body.model_dump(exclude_none=True), request_ip(request))
    db.commit()
    return user_out(user)


@router.post("/change-password", status_code=204)
def change_password(body: PasswordChange, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise AppError(400, "current_password_wrong")
    check_password_policy(body.new_password, user, user.username or "")
    user.password_hash = hash_password(body.new_password)
    audit.record(db, user, "auth.password_change", "user", user.id, {}, request_ip(request))
    db.commit()


def _send_reset_mail(user: User, token: str) -> None:
    s = get_settings()
    link = f"{s.frontend_url.rstrip('/')}/reset-password?token={token}"
    if not s.email_enabled:
        # Mode démonstration : pas de SMTP configuré, le lien est écrit dans les journaux du serveur.
        log.warning("Lien de réinitialisation (SMTP non configuré) pour %s : %s", user.email, link)
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = "FraudShield – password reset / réinitialisation", s.smtp_from, user.email
    msg.set_content(f"Bonjour,\n\nPour réinitialiser votre mot de passe : {link}\n(valable {s.reset_token_minutes} min)\n\n"
                    f"Hello,\n\nTo reset your password: {link}\n(valid {s.reset_token_minutes} min)\n")
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
        smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


@router.post("/forgot-password", status_code=202)
def forgot_password(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    ip = request_ip(request)
    ratelimit.check(f"forgot:{ip}", 5)
    user = db.execute(select(User).where(User.email == body.email.lower())).scalars().first()
    if user and user.is_active:
        token, _, _ = create_token(user.id, get_settings().reset_token_minutes, purpose="reset")
        try:
            _send_reset_mail(user, token)
        except Exception:
            log.exception("Échec d'envoi du courriel de réinitialisation")
        audit.record(db, user, "auth.password_reset_requested", "user", user.id, {}, ip)
        db.commit()
    return {"status": "accepted"}  # réponse identique que le compte existe ou non


@router.post("/reset-password", status_code=204)
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    try:
        payload = decode_token(body.token, purpose="reset")
    except jwt.PyJWTError:
        raise AppError(400, "reset_token_invalid")
    if db.get(RevokedToken, payload["jti"]):
        raise AppError(400, "reset_token_invalid")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise AppError(400, "reset_token_invalid")
    check_password_policy(body.new_password, user, user.username or "")
    user.password_hash = hash_password(body.new_password)
    user.failed_attempts, user.locked_until = 0, None
    db.add(RevokedToken(jti=payload["jti"], expires_at=utcnow() + timedelta(days=1)))  # usage unique
    audit.record(db, user, "auth.password_reset", "user", user.id, {}, request_ip(request))
    db.commit()
