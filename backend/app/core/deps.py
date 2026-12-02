"""Shared FastAPI dependencies: DB session, current user, RBAC permission checks, audit logging."""
from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.base import get_db
from app.db.models import ROLE_PERMISSIONS, AuditLog, User

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "اعتبارنامه ارائه نشده است")
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "نشست منقضی شده است")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "توکن نامعتبر است")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "کاربر یافت نشد یا غیرفعال است")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def has_permission(user: User, permission: str) -> bool:
    perms = ROLE_PERMISSIONS.get(user.role, set())
    return "*" in perms or permission in perms


def require_permission(permission: str):
    def checker(user: CurrentUser) -> User:
        if not has_permission(user, permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "شما دسترسی لازم را ندارید")
        return user

    return checker


def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "فقط مدیر مجاز است")
    return user


def audit(db: Session, user: User | None, action: str, entity_type: str = "", entity_id: int | None = None, detail: dict | None = None) -> None:
    """Write an audit log entry. detail must never contain plaintext secrets."""
    db.add(AuditLog(
        user_id=user.id if user else None,
        action=action, entity_type=entity_type, entity_id=entity_id,
        detail=detail or {},
    ))
    db.commit()
