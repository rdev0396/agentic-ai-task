"""Rule 7 Proof: Every AI call is logged with model, units, time and cost. No keys in git (.env.example only)."""
from __future__ import annotations

import re
from pathlib import Path

from app.core.config import BASE_DIR


def test_ai_calls_audit_log_schema_and_no_secrets_in_repo(temp_db):
    call_id = temp_db.log_ai_call(
        brand_id="brand_apex",
        batch_id="b1",
        reel_id="r1",
        shot_id="s1",
        agent="director_agent",
        provider="gemini_free",
        model="gemini-2.0-flash",
        operation="plan_3_shot_reel",
        units=420.0,
        unit_type="tokens",
        latency_ms=312,
        cost_usd=0.0,
        status="ok",
    )
    with temp_db.readonly() as conn:
        row = conn.execute("SELECT * FROM ai_calls WHERE id = ?", (call_id,)).fetchone()
    assert row is not None
    for col in ("model", "units", "unit_type", "latency_ms", "cost_usd", "status", "created_at"):
        assert row[col] is not None

    # Verify .env.example exists and .gitignore excludes .env
    assert (BASE_DIR / ".env.example").exists()
    gi = (BASE_DIR / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gi

    # Scan tracked source files for accidental leaked API keys
    secret_patterns = [
        re.compile(r"AIza[0-9A-Za-z\-_]{30,}"),
        re.compile(r"gsk_[0-9A-Za-z]{25,}"),
        re.compile(r"sk-[0-9A-Za-z]{30,}"),
        re.compile(r"hf_[0-9A-Za-z]{30,}"),
    ]
    for path in (BASE_DIR / "app").rglob("*"):
        if path.is_file() and path.suffix in {".py", ".js", ".html", ".css", ".md"}:
            txt = path.read_text(encoding="utf-8", errors="ignore")
            for pat in secret_patterns:
                assert not pat.search(txt), f"Possible secret leaked in {path}"
