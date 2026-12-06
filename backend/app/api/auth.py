from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.deps import DbSession, audit, require_admin, CurrentUser
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import User

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str
    full_name: str = ""


class ForgotPasswordRequest(BaseModel):
    identifier: str  # username or email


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


class RejectRequest(BaseModel):
    reason: str = ""


def _user_out(u: User) -> dict:
    return {"id": u.id, "username": u.username, "email": u.email, "full_name": u.full_name,
            "role": u.role, "is_active": u.is_active, "expertise": u.expertise or [],
            "notification_prefs": u.notification_prefs or {},
            "signup_status": u.signup_status, "review_note": u.review_note}


def _pending_out(u: User) -> dict:
    return {"id": u.id, "username": u.username, "email": u.email, "full_name": u.full_name,
            "created_at": u.created_at.isoformat() if u.created_at else None}


@router.post("/login")
def login(body: LoginRequest, db: DbSession):
    user = db.scalar(select(User).where(User.username == body.username).limit(1))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "نام کاربری یا رمز عبور نادرست است")
    if not user.is_active:
        if user.signup_status == "pending":
            raise HTTPException(403, "حساب شما هنوز در انتظار تأیید مدیر است. پس از تأیید می‌توانید وارد شوید.")
        if user.signup_status == "rejected":
            raise HTTPException(403, "درخواست ثبت‌نام شما رد شده است. برای پیگیری با مدیر تماس بگیرید.")
        raise HTTPException(403, "حساب کاربری غیرفعال است")
    token = create_access_token(str(user.id), user.role)
    audit(db, user, "login", "user", user.id)
    return {"access_token": token, "token_type": "bearer", "user": _user_out(user)}


@router.post("/register", status_code=201)
def register(body: RegisterRequest, db: DbSession):
    """Self-service signup that does NOT grant access: the account is created inactive and an admin
    must approve it (flip is_active) before login works. This keeps the 'authorized users only' gate."""
    from app.services.notifications import notify_role

    username = body.username.strip()
    email = body.email.strip().lower()
    if len(username) < 3:
        raise HTTPException(422, "نام کاربری باید حداقل ۳ نویسه باشد")
    if len(body.password) < 8:
        raise HTTPException(422, "رمز عبور باید حداقل ۸ نویسه باشد")
    if db.scalar(select(User).where(User.username == username).limit(1)):
        raise HTTPException(409, "این نام کاربری قبلاً ثبت شده است")
    if db.scalar(select(User).where(User.email == email).limit(1)):
        raise HTTPException(409, "این ایمیل قبلاً ثبت شده است")
    u = User(username=username, email=email, password_hash=hash_password(body.password),
             full_name=body.full_name.strip(), role="employee", is_active=False, signup_status="pending")
    db.add(u)
    db.commit()
    db.refresh(u)
    audit(db, None, "signup_request", "user", u.id, {"username": u.username, "email": u.email})
    notify_role(db, "admin", "signup_request",
                f"درخواست ثبت‌نام جدید — {u.username}",
                f"کاربر «{u.full_name or u.username}» با ایمیل {u.email} ثبت‌نام کرد و در انتظار تأیید شماست.",
                link="/users", urgency="normal")
    return {"ok": True,
            "message": "درخواست ثبت‌نام شما ثبت شد. پس از تأیید مدیر می‌توانید وارد سامانه شوید."}


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordRequest, db: DbSession):
    """Records a reset request for an admin to fulfil. Always returns the same generic message so it
    never reveals whether an account exists (no user enumeration)."""
    from app.services.notifications import notify_role

    ident = (body.identifier or "").strip()
    lowered = ident.lower()
    user = db.scalar(select(User).where((User.username == ident) | (func.lower(User.email) == lowered)).limit(1))
    if user:
        audit(db, None, "password_reset_request", "user", user.id, {"identifier": ident})
        notify_role(db, "admin", "password_reset_request",
                    f"درخواست بازیابی رمز عبور — {user.username}",
                    f"کاربر «{user.full_name or user.username}» درخواست بازیابی رمز عبور داده است. "
                    "از بخش کاربران رمز جدید تنظیم کنید.",
                    link="/users", urgency="normal")
    return {"ok": True,
            "message": "اگر حسابی با این مشخصات وجود داشته باشد، درخواست شما برای مدیر ثبت شد تا رمز تازه تعیین کند."}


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


@router.get("/users/pending")
def list_pending_signups(db: DbSession, admin: CurrentUser):
    require_admin(admin)
    rows = db.scalars(
        select(User).where(User.signup_status == "pending").order_by(User.created_at.desc())
    ).all()
    return [_pending_out(u) for u in rows]


@router.post("/users/{user_id}/approve")
def approve_signup(user_id: int, db: DbSession, admin: CurrentUser):
    """Grant access to a self-service signup: activate the account and notify the applicant."""
    from app.services.notifications import notify_user

    require_admin(admin)
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "کاربر یافت نشد")
    if u.signup_status != "pending":
        raise HTTPException(409, "این حساب در انتظار تأیید نیست")
    u.signup_status = "approved"
    u.review_note = ""
    u.is_active = True
    db.commit()
    audit(db, admin, "signup_approved", "user", u.id, {"username": u.username})
    notify_user(db, u, "signup_approved", "حساب شما تأیید شد",
                f"حساب «{u.full_name or u.username}» تأیید شد و اکنون می‌توانید وارد سامانه شوید.",
                link="/dashboard", urgency="normal")
    return _user_out(u)


@router.post("/users/{user_id}/reject")
def reject_signup(user_id: int, body: RejectRequest, db: DbSession, admin: CurrentUser):
    """Decline a self-service signup: keep it inactive, record the reason, notify the applicant."""
    from app.services.notifications import notify_user

    require_admin(admin)
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "کاربر یافت نشد")
    if u.signup_status != "pending":
        raise HTTPException(409, "این حساب در انتظار تأیید نیست")
    reason = (body.reason or "").strip()[:255]
    u.signup_status = "rejected"
    u.review_note = reason
    u.is_active = False
    db.commit()
    audit(db, admin, "signup_rejected", "user", u.id, {"username": u.username, "reason": reason})
    msg = f"متأسفانه درخواست ثبت‌نام «{u.full_name or u.username}» رد شد."
    if reason:
        msg += f" دلیل: {reason}"
    notify_user(db, u, "signup_rejected", "درخواست ثبت‌نام رد شد", msg, link="/login", urgency="normal")
    return _user_out(u)
