"""Security primitives: password hashing, JWT, and Fernet encryption for credentials at rest.

Credentials and API keys are encrypted with Fernet before being written to the database and
are only decrypted inside backend services. They are never returned by any API response,
never logged, and never included in AI prompts.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

_PBKDF2_ROUNDS = 240_000


def _derive_fernet_key() -> bytes:
    if settings.fernet_key:
        key = settings.fernet_key.encode()
    else:
        key = hashlib.sha256(settings.secret_key.encode()).digest()
        key = base64.urlsafe_b64encode(key)
    return key


_fernet = Fernet(_derive_fernet_key())


def encrypt_secret(plaintext: str) -> str:
    return _fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str:
    try:
        return _fernet.decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:  # pragma: no cover
        raise ValueError("رمز解密‌ناپذیر است — کلید رمزنگاری تغییر کرده است") from exc


def encrypt_json(obj: Any) -> str:
    return encrypt_secret(json.dumps(obj, ensure_ascii=False))


def decrypt_json(token: str) -> Any:
    return json.loads(decrypt_secret(token))


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${_PBKDF2_ROUNDS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt_hex, dk_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(rounds))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except (ValueError, AttributeError):
        return False


def create_access_token(subject: str, role: str, expires_minutes: int | None = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes or settings.jwt_expire_minutes)
    payload = {"sub": subject, "role": role, "exp": expire, "iat": int(time.time())}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])


def mask_secret(value: str) -> str:
    """Return a display-safe masked version of a secret (never the secret itself)."""
    if not value:
        return ""
    if len(value) <= 4:
        return "****"
    return f"****{value[-4:]}"
