import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Staff, StaffSession

SESSION_HOURS = 8
BCRYPT_MAX_BYTES = 72  # bcrypt only uses the first 72 bytes; bcrypt>=5 raises above that

# Used when the email doesn't exist, so the response time doesn't reveal which emails are staff.
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt()).decode()

_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    pw = password.encode()
    if len(pw) > BCRYPT_MAX_BYTES:
        raise ValueError("Password too long (max 72 bytes)")
    return bcrypt.hashpw(pw, bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    pw = password.encode()
    if len(pw) > BCRYPT_MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(pw, password_hash.encode())
    except ValueError:  # malformed hash in DB -> treat as failed login, not a 500
        return False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    # SQLite returns naive datetimes; we always store UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def authenticate(db: Session, email: str, password: str) -> Staff | None:
    staff = db.scalar(select(Staff).where(Staff.email == email.lower()))
    if staff is None:
        verify_password(password, _DUMMY_HASH)
        return None
    return staff if verify_password(password, staff.password_hash) else None


def create_session(db: Session, staff: Staff) -> str:
    token = secrets.token_urlsafe(32)
    db.add(
        StaffSession(
            staff_id=staff.id,
            token_hash=_hash_token(token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS),
        )
    )
    db.commit()
    return token


def delete_session(db: Session, token: str) -> None:
    session = db.scalar(select(StaffSession).where(StaffSession.token_hash == _hash_token(token)))
    if session:
        db.delete(session)
        db.commit()


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_staff(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Staff:
    if creds is None:
        raise _unauthorized()
    session = db.scalar(
        select(StaffSession).where(StaffSession.token_hash == _hash_token(creds.credentials))
    )
    if session is None or _as_utc(session.expires_at) <= datetime.now(timezone.utc):
        raise _unauthorized()
    staff = db.get(Staff, session.staff_id)
    if staff is None:
        raise _unauthorized()
    return staff


def get_token(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    if creds is None:
        raise _unauthorized()
    return creds.credentials
