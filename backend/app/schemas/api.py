"""Schémas Pydantic (entrées/sorties de l'API)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Lang = Literal["fr", "en"]
RoleName = Literal["admin", "analyst", "supervisor", "auditor"]


class LoginIn(BaseModel):
    identifier: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    username: str | None = None
    is_active: bool
    language: str
    roles: list[str]
    permissions: list[str] = []
    last_login_at: datetime | None = None
    created_at: datetime | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    username: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{3,64}$")
    password: str = Field(min_length=1, max_length=256)
    roles: list[RoleName] = Field(min_length=1)
    language: Lang = "fr"


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    email: EmailStr | None = None
    username: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{3,64}$")
    roles: list[RoleName] | None = Field(default=None, min_length=1)
    is_active: bool | None = None
    language: Lang | None = None


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    language: Lang | None = None


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=2000)
    new_password: str = Field(min_length=1, max_length=256)


class AdminPasswordReset(BaseModel):
    new_password: str = Field(min_length=1, max_length=256)


class AlertPatch(BaseModel):
    status: Literal["new", "assigned", "in_progress", "pending"] | None = None
    assigned_to: int | None = None


class CommentIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("blank")
        return v


class ConcludeIn(BaseModel):
    conclusion: Literal["confirmed", "not_confirmed"]
    closure_reason: str = Field(min_length=1, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class I18n(BaseModel):
    fr: str = Field(min_length=1, max_length=200)
    en: str = Field(min_length=1, max_length=200)


class I18nLong(BaseModel):
    fr: str = Field(min_length=1, max_length=1000)
    en: str = Field(min_length=1, max_length=1000)


class RuleUpdate(BaseModel):
    name_i18n: I18n | None = None
    description_i18n: I18nLong | None = None
    justification: str | None = Field(default=None, max_length=2000)
    weight: int | None = Field(default=None, ge=0, le=100)
    is_active: bool | None = None
    condition_config: dict | None = None


class RuleCreate(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9-]{3,32}$")
    rule_type: str
    name_i18n: I18n
    description_i18n: I18nLong
    justification: str = Field(min_length=3, max_length=2000)
    weight: int = Field(ge=0, le=100)
    is_active: bool = False
    condition_config: dict = {}
