from app.core.security import (ROLE_PERMISSIONS, create_token, decode_token, hash_password, password_policy_errors,
                               permissions_for, verify_password)
import jwt
import pytest


def test_argon2id_hash_and_verify():
    h = hash_password("Abcdefghij1")
    assert h.startswith("$argon2id$")
    assert verify_password("Abcdefghij1", h)
    assert not verify_password("wrong", h)
    assert not verify_password("x", None)


@pytest.mark.parametrize("pw,expected", [("short1A", "password_too_short"), ("alllowercase123", "password_needs_mixed_case"),
                                         ("NoDigitsHereAtAll", "password_needs_digit")])
def test_password_policy(pw, expected):
    assert expected in password_policy_errors(pw)


def test_token_purpose_and_expiry():
    tok, _, _ = create_token(1, 5)
    assert decode_token(tok)["sub"] == "1"
    with pytest.raises(jwt.PyJWTError):
        decode_token(tok, purpose="reset")
    expired, _, _ = create_token(1, -1)
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(expired)


def test_least_privilege_matrix():
    assert "alerts:work" not in ROLE_PERMISSIONS["auditor"]
    assert "alerts:work" not in ROLE_PERMISSIONS["admin"]  # séparation des responsabilités
    assert "users:write" not in permissions_for(["supervisor", "analyst"])
    assert "alerts:close_confirmed" in permissions_for(["supervisor"])
    assert "transactions:view_refs" not in permissions_for(["auditor"])
