from __future__ import annotations

from fastapi import HTTPException, Request, status

from app.core.auth import COOKIE_NAME, SessionUser, decode_session_token
from app.core.database import Database, db as default_db


def get_db(request: Request) -> Database:
    return getattr(request.app.state, "db", default_db)


def get_current_user(request: Request) -> SessionUser:
    """Resolve authenticated user and brand strictly from signed HttpOnly cookie."""
    payload = decode_session_token(request.cookies.get(COOKIE_NAME, ""))
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    with get_db(request).readonly() as conn:
        row = conn.execute(
            "SELECT u.id, u.brand_id, u.email, u.role, b.name AS brand_name, b.accent_color "
            "FROM users u JOIN brands b ON b.id = u.brand_id WHERE u.id = ? AND u.brand_id = ?",
            (payload["uid"], payload["bid"]),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    return SessionUser(row["id"], row["brand_id"], row["brand_name"], row["email"], row["role"], row["accent_color"])
