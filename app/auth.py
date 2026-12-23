"""PostgreSQL-backed authentication, password hashing, and JWT helpers."""

from datetime import datetime, timedelta, timezone
from typing import Literal

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import get_db
from app.models import UserRecord

RoleType = Literal["hr", "manager", "employee"]

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


class User(BaseModel):
    """Authenticated user context used for RBAC and RAG filtering."""

    id: int
    username: str
    full_name: str
    role: RoleType
    employee_id: str
    team_id: str
    is_active: bool = True


def hash_password(password: str) -> str:
    """Hash a plain-text password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain-text password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _to_user_schema(record: UserRecord) -> User:
    return User(
        id=record.id,
        username=record.username,
        full_name=record.full_name,
        role=record.role,  # type: ignore[arg-type]
        employee_id=record.employee_id,
        team_id=record.department.code,
        is_active=record.is_active,
    )


def authenticate_user(db: Session, username: str, password: str) -> User | None:
    """Validate username and password against PostgreSQL users table."""
    stmt = (
        select(UserRecord)
        .options(joinedload(UserRecord.department))
        .where(UserRecord.username == username)
    )
    record = db.scalar(stmt)
    if not record or not record.is_active:
        return None
    if not verify_password(password, record.password_hash):
        return None
    return _to_user_schema(record)


def create_access_token(user: User) -> str:
    """Create a signed JWT token containing user role and identity claims."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {
        "sub": user.username,
        "uid": user.id,
        "full_name": user.full_name,
        "role": user.role,
        "employee_id": user.employee_id,
        "team_id": user.team_id,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Decode JWT token and verify the user is still active in PostgreSQL."""
    settings = get_settings()
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        username = payload["sub"]
    except (jwt.PyJWTError, KeyError):
        raise credentials_error

    stmt = (
        select(UserRecord)
        .options(joinedload(UserRecord.department))
        .where(UserRecord.username == username)
    )
    record = db.scalar(stmt)
    if not record or not record.is_active:
        raise credentials_error
    return _to_user_schema(record)


def require_hr_role(current_user: User = Depends(get_current_user)) -> User:
    """Ensure the caller has the HR role."""
    if current_user.role != "hr":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR users can perform this action.",
        )
    return current_user
