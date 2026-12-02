"""Credential encryption at rest, password hashing, JWT, and masking (spec security constraints).

The spec mandates credentials are encrypted at rest, never appear in plaintext, and are never
exposed. These tests assert the ciphertext never contains the plaintext and that masking is safe.
"""
from __future__ import annotations

from app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_json,
    decrypt_secret,
    encrypt_json,
    encrypt_secret,
    hash_password,
    mask_secret,
    verify_password,
)

SECRET = "SuperSecretPassword!@#1234"


def test_encrypt_decrypt_roundtrip():
    token = encrypt_secret(SECRET)
    assert decrypt_secret(token) == SECRET


def test_ciphertext_never_contains_plaintext():
    token = encrypt_secret(SECRET)
    assert token != SECRET
    assert SECRET not in token
    assert "SuperSecret" not in token


def test_encryption_is_non_deterministic():
    # Fernet includes a timestamp/IV, so two encryptions differ but both decrypt correctly
    a, b = encrypt_secret(SECRET), encrypt_secret(SECRET)
    assert a != b
    assert decrypt_secret(a) == decrypt_secret(b) == SECRET


def test_encrypt_json_roundtrip_with_persian():
    obj = {"username": "کاربر", "password": SECRET, "cookies": [{"name": "sid", "value": "abc"}]}
    token = encrypt_json(obj)
    assert SECRET not in token
    assert decrypt_json(token) == obj


def test_password_hash_verifies():
    h = hash_password(SECRET)
    assert h != SECRET
    assert SECRET not in h
    assert verify_password(SECRET, h) is True
    assert verify_password("wrong", h) is False


def test_password_hash_is_salted():
    assert hash_password(SECRET) != hash_password(SECRET)


def test_verify_password_rejects_malformed():
    assert verify_password(SECRET, "not-a-valid-hash") is False


def test_jwt_roundtrip():
    token = create_access_token("42", "admin")
    payload = decode_access_token(token)
    assert payload["sub"] == "42"
    assert payload["role"] == "admin"


def test_mask_secret_never_reveals_full_value():
    masked = mask_secret(SECRET)
    assert SECRET not in masked
    assert masked.startswith("****")
    assert masked == f"****{SECRET[-4:]}"


def test_mask_secret_short_value():
    assert mask_secret("abc") == "****"
    assert mask_secret("") == ""
