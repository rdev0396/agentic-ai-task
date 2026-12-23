from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel

from app.api.deps import get_current_user, get_db
from app.core.auth import COOKIE_NAME, DEMO_BRANDS, SessionUser, authenticate_user, create_session_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response):
    user = authenticate_user(body.email, body.password, database=get_db(request))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    token = create_session_token(user.user_id, user.brand_id, user.email)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7)
    return {"user_id": user.user_id, "brand_id": user.brand_id, "brand_name": user.brand_name, "email": user.email, "accent_color": user.accent_color}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/me")
def me(user: SessionUser = Depends(get_current_user)):
    return {"user_id": user.user_id, "brand_id": user.brand_id, "brand_name": user.brand_name, "email": user.email, "accent_color": user.accent_color}


@router.get("/demo-accounts")
def demo_accounts():
    return [{"brand_name": b["name"], "email": b["email"], "password": b["password"], "accent_color": b["accent_color"]} for b in DEMO_BRANDS]
