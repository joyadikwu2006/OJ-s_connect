from datetime import datetime, timedelta
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Role, PasswordResetToken
from app.schemas import UserCreate, Login, Token, UserOut, PasswordResetRequestIn, PasswordResetRequestOut, PasswordResetConfirmIn
from app.auth import hash_password, verify_password, create_access_token, get_current_user
from app.config import settings

router = APIRouter(prefix="/api/auth", tags=["authentication"])


def _normalize_phone(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = "".join(ch for ch in value.strip() if ch.isdigit() or ch == '+')
    return cleaned or None


def _normalize_username(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value.lower() or None


RESET_TOKEN_MINUTES = 30


def _hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _find_user_by_identifier(db: Session, identifier: str) -> User | None:
    identifier = identifier.strip()
    identifier_lower = identifier.lower()
    identifier_phone = _normalize_phone(identifier)
    filters = [func.lower(User.email) == identifier_lower, func.lower(User.username) == identifier_lower]
    if identifier_phone:
        filters.append(User.phone == identifier_phone)
    if identifier != identifier_phone:
        filters.append(User.phone == identifier)
    return db.query(User).filter(or_(*filters)).order_by(User.id.asc()).first()


def _create_user(payload: UserCreate, db: Session, role: Role) -> User:
    username = _normalize_username(payload.username)
    phone = payload.phone.strip() if payload.phone else None
    normalized_phone = _normalize_phone(phone)
    email = payload.email.lower().strip() if payload.email else None

    if not email and not normalized_phone:
        raise HTTPException(400, "Provide an email address or mobile number.")

    if email and db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(409, "An account with this email already exists")
    if username and db.query(User).filter(func.lower(User.username) == username).first():
        raise HTTPException(409, "That username is already taken")
    if normalized_phone and db.query(User).filter(User.phone == normalized_phone).first():
        raise HTTPException(409, "An account with this mobile number already exists")

    # Phone-only signup: keep DB email non-null by using a synthetic internal email.
    if not email:
        phone_key = normalized_phone.lstrip('+').replace(' ', '')
        email = f"phone-{phone_key}@noemail.ojconnect.local"
        if db.query(User).filter(func.lower(User.email) == email).first():
            raise HTTPException(409, "An account with this mobile number already exists")

    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        phone=normalized_phone,
        username=username,
        birthday=payload.birthday,
        role=role,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/username-available")
def username_available(username: str, db: Session = Depends(get_db)):
    normalized = _normalize_username(username)
    if not normalized or len(normalized) < 3:
        return {"available": False, "reason": "Username must be at least 3 characters."}
    import re
    if not re.fullmatch(r'[A-Za-z0-9._]+', normalized):
        return {"available": False, "reason": "Use only letters, numbers, periods, or underscores."}
    exists = db.query(User.id).filter(func.lower(User.username) == normalized).first() is not None
    return {"available": not exists, "reason": None if not exists else "That username is already taken."}


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    return _create_user(payload, db, Role.CUSTOMER)


@router.post("/login", response_model=Token)
def login(payload: Login, response: Response, db: Session = Depends(get_db)):
    user = _find_user_by_identifier(db, payload.identifier)
    if not user or not verify_password(payload.password, user.hashed_password) or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid login details")
    access_token = create_access_token(str(user.id))
    response.set_cookie(
        key="oj_token",
        value=access_token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        secure=settings.environment.lower() == "production",
        samesite="lax",
        path="/",
    )
    return Token(access_token=access_token)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(key="oj_token", path="/", httponly=True, samesite="lax")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/register/vendor", response_model=UserOut, status_code=201)
def register_vendor(payload: UserCreate, db: Session = Depends(get_db)):
    return _create_user(payload, db, Role.VENDOR)

@router.post("/password-reset/request", response_model=PasswordResetRequestOut)
def password_reset_request(payload: PasswordResetRequestIn, db: Session = Depends(get_db)):
    # Do not reveal account existence. For non-production/dev preview we return the token
    # so the flow is testable on Render without email/SMS infrastructure.
    user = _find_user_by_identifier(db, payload.identifier)
    if user and user.is_active:
        now = datetime.utcnow()
        # Invalidate prior unused tokens for this user.
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        ).update({PasswordResetToken.used_at: now}, synchronize_session=False)
        raw_token = secrets.token_urlsafe(32)
        rec = PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_reset_token(raw_token),
            expires_at=now + timedelta(minutes=RESET_TOKEN_MINUTES),
        )
        db.add(rec)
        db.commit()
        token_out = raw_token if settings.environment.lower() != "production" else None
        # In production, keep response generic (no account enumeration / no token leak).
        # A real delivery channel (email/SMS) can be wired to send this link.
        reset_link = f"{settings.base_url.rstrip('/')}/login?reset_token={raw_token}" if token_out else None
        msg = "If an account matches those details, a reset token was generated." if token_out else "If an account matches those details, password reset instructions were sent."
        return PasswordResetRequestOut(ok=True, message=msg, reset_token=token_out, reset_link=reset_link, expires_in_minutes=RESET_TOKEN_MINUTES)
    return PasswordResetRequestOut(
        ok=True,
        message="If an account matches those details, password reset instructions were sent.",
        reset_token=None,
        expires_in_minutes=RESET_TOKEN_MINUTES,
    )


@router.post("/password-reset/confirm")
def password_reset_confirm(payload: PasswordResetConfirmIn, db: Session = Depends(get_db)):
    now = datetime.utcnow()
    token_hash = _hash_reset_token(payload.token.strip())
    rec = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()
    if not rec or rec.used_at is not None or rec.expires_at <= now:
        raise HTTPException(status_code=400, detail="Reset link/token is invalid or expired")
    user = db.query(User).filter(User.id == rec.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=400, detail="Reset link/token is invalid or expired")
    user.hashed_password = hash_password(payload.new_password)
    rec.used_at = now
    # Invalidate any other outstanding tokens for safety.
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
        PasswordResetToken.id != rec.id,
    ).update({PasswordResetToken.used_at: now}, synchronize_session=False)
    db.add(user)
    db.add(rec)
    db.commit()
    return {"ok": True, "message": "Password updated. You can now log in."}

