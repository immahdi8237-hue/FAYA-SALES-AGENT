from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.core.deps import DbSession, audit, require_admin, CurrentUser
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import User

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class UserCreate(BaseModel):
    username: str
    email: str
    password: str
    full_name: str = ""
    role: str = "employee"
    expertise: list[str] = []


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: str | None = None
    is_active: bool | None = None
    expertise: list[str] | None = None
    password: str | None = None
    notification_prefs: dict | None = None


def _user_out(u: User) -> dict:
    return {"id": u.id, "username": u.username, "email": u.email, "full_name": u.full_name,
            "role": u.role, "is_active": u.is_active, "expertise": u.expertise or [],
            "notification_prefs": u.notification_prefs or {}}


@router.post("/login")
def login(body: LoginRequest, db: DbSession):
    user = db.scalar(select(User).where(User.username == body.username).limit(1))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "نام کاربری یا رمز عبور نادرست است")
    if not user.is_active:
        raise HTTPException(403, "حساب کاربری غیرفعال است")
    token = create_access_token(str(user.id), user.role)
    audit(db, user, "login", "user", user.id)
    return {"access_token": token, "token_type": "bearer", "user": _user_out(user)}


@router.get("/me")
def me(user: CurrentUser):
    return _user_out(user)


@router.get("/users")
def list_users(db: DbSession, user: CurrentUser):
    if user.role not in ("admin", "sales_manager"):
        raise HTTPException(403, "دسترسی محدود")
    return [_user_out(u) for u in db.scalars(select(User).order_by(User.id)).all()]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    if db.scalar(select(User).where(User.username == body.username).limit(1)):
        raise HTTPException(409, "نام کاربری تکراری است")
    u = User(username=body.username, email=body.email, password_hash=hash_password(body.password),
             full_name=body.full_name, role=body.role, expertise=body.expertise)
    db.add(u)
    db.commit()
    db.refresh(u)
    audit(db, admin, "user_created", "user", u.id)
    return _user_out(u)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, db: DbSession, admin: CurrentUser):
    require_admin(admin)
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "کاربر یافت نشد")
    data = body.model_dump(exclude_unset=True)
    if "password" in data and data["password"]:
        u.password_hash = hash_password(data.pop("password"))
    else:
        data.pop("password", None)
    for k, v in data.items():
        setattr(u, k, v)
    db.commit()
    audit(db, admin, "user_updated", "user", u.id, {"fields": list(data.keys())})
    return _user_out(u)
