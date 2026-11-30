from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app import auth
from app.db import get_db
from app.models import Staff
from app.ratelimit import login_limiter, proxy_debug
from app.schemas import LoginIn, StaffOut, TokenOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut, dependencies=[Depends(login_limiter)])
def login(body: LoginIn, db: Session = Depends(get_db)):
    staff = auth.authenticate(db, body.email, body.password)
    if staff is None:
        # Same message for unknown email and wrong password.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return TokenOut(access_token=auth.create_session(db, staff))


@router.get("/me", response_model=StaffOut)
def me(staff: Staff = Depends(auth.require_staff)):
    return StaffOut(id=staff.id, email=staff.email)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    _staff: Staff = Depends(auth.require_staff),
    token: str = Depends(auth.get_token),
    db: Session = Depends(get_db),
):
    auth.delete_session(db, token)


@router.get("/client-ip")
def client_ip_debug(request: Request, _staff: Staff = Depends(auth.require_staff)):
    """Staff-only: shows which IP the rate limiter uses (to verify proxy setup in production)."""
    return proxy_debug(request)
