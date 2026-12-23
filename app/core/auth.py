from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

from app.core.config import settings
from app.core.database import Database, db as default_db, utc_now

COOKIE_NAME = "autopilot_session"
SESSION_TTL_SEC = 60 * 60 * 24 * 7
DEMO_BRANDS = [
    {"id": "brand_apex", "name": "Apex Studio", "slug": "apex-studio", "primary_color": "#111827", "accent_color": "#8b5cf6", "email": "apex@demo.local", "password": "apex-demo-123"},
    {"id": "brand_luma", "name": "Luma Goods", "slug": "luma-goods", "primary_color": "#0f172a", "accent_color": "#f97316", "email": "luma@demo.local", "password": "luma-demo-123"},
]


@dataclass(frozen=True)
class SessionUser:
    user_id: str
    brand_id: str
    brand_name: str
    email: str
    role: str
    accent_color: str


class AuthService:
    """Password hashing, HMAC session tokens, demo seeding, and authentication."""

    @staticmethod
    def hash_password(password: str, salt: str | None = None) -> str:
        s = salt or secrets.token_hex(16)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), s.encode(), 120_000)
        return f"pbkdf2_sha256${s}${dk.hex()}"

    @classmethod
    def verify_password(cls, password: str, stored: str) -> bool:
        try:
            algo, salt, _ = stored.split("$", 2)
            return algo == "pbkdf2_sha256" and hmac.compare_digest(cls.hash_password(password, salt), stored)
        except Exception:
            return False

    @staticmethod
    def _sign(payload_b64: str) -> str:
        sig = hmac.new(settings.session_secret.encode(), payload_b64.encode("ascii"), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")

    @classmethod
    def create_token(cls, user_id: str, brand_id: str, email: str) -> str:
        raw = json.dumps({"uid": user_id, "bid": brand_id, "email": email, "exp": int(time.time()) + SESSION_TTL_SEC}, separators=(",", ":")).encode()
        b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        return f"{b64}.{cls._sign(b64)}"

    @classmethod
    def decode_token(cls, token: str) -> dict | None:
        if not token or "." not in token:
            return None
        try:
            b64, sig = token.split(".", 1)
            if not hmac.compare_digest(sig, cls._sign(b64)):
                return None
            payload = json.loads(base64.urlsafe_b64decode((b64 + "=" * (-len(b64) % 4)).encode("ascii")).decode())
            return payload if int(payload.get("exp", 0)) >= int(time.time()) and payload.get("uid") and payload.get("bid") else None
        except Exception:
            return None

    @classmethod
    def seed_demo_brands(cls, database: Database | None = None) -> None:
        target, now = database or default_db, utc_now()
        with target.transaction(immediate=True) as conn:
            for b in DEMO_BRANDS:
                conn.execute("INSERT OR IGNORE INTO brands (id, name, slug, primary_color, accent_color, created_at) VALUES (?, ?, ?, ?, ?, ?)", (b["id"], b["name"], b["slug"], b["primary_color"], b["accent_color"], now))
                conn.execute("INSERT OR IGNORE INTO users (id, brand_id, email, password_hash, role, created_at) VALUES (?, ?, ?, ?, 'owner', ?)", (f"user_{b['id']}", b["id"], b["email"], cls.hash_password(b["password"]), now))
        for b in DEMO_BRANDS:
            target.ensure_default_quotas(b["id"])

    @classmethod
    def authenticate(cls, email: str, password: str, database: Database | None = None) -> SessionUser | None:
        with (database or default_db).readonly() as conn:
            row = conn.execute("SELECT u.id, u.brand_id, u.email, u.password_hash, u.role, b.name AS brand_name, b.accent_color FROM users u JOIN brands b ON b.id=u.brand_id WHERE LOWER(u.email)=?", (email.strip().lower(),)).fetchone()
        if not row or not cls.verify_password(password, row["password_hash"]):
            return None
        return SessionUser(row["id"], row["brand_id"], row["brand_name"], row["email"], row["role"], row["accent_color"])


# Backward-compatible module-level aliases
hash_password, verify_password = AuthService.hash_password, AuthService.verify_password
create_session_token, decode_session_token = AuthService.create_token, AuthService.decode_token
seed_demo_brands, authenticate_user = AuthService.seed_demo_brands, AuthService.authenticate
