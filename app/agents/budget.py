from __future__ import annotations

import time
from typing import Any

from app.agents.base import BaseAgent
from app.core.config import settings
from app.core.database import Database
from app.core.models import BudgetDecision

TACTILE_KW = ("jacket", "hoodie", "shirt", "coat", "sweat", "pant", "dress", "bag", "shoe", "slide", "sneaker", "knit", "wool", "silk")
CHEAP_MODE = {"hook": "parallax_push", "hero_motion": "ken_burns_zoom", "cta": "pan_lr"}


class BudgetAgent(BaseAgent):
    """Allocates scarce I2V credits where motion matters most with plain-English reasons."""

    agent_name = "budget_agent"

    @staticmethod
    def _motion_value(role: str, title: str, tags: list[str], pick_rank: int) -> float:
        base = {"hero_motion": 0.88, "hook": 0.42, "cta": 0.18}.get(role, 0.3)
        boost = 0.08 if any(k in f"{title} {' '.join(tags)}".lower() for k in TACTILE_KW) else 0.0
        return round(min(1.0, base + boost + max(0.0, (6 - pick_rank) * 0.015)), 3)

    def run(
        self, reel_shots: list[dict[str, Any]], *, max_video_seconds: float, max_video_credits: int,
        brand_id: str, shot_i2v_seconds: float | None = None, shot_i2v_credits: int | None = None, batch_id: str = "",
    ) -> list[BudgetDecision]:
        t0 = time.monotonic()
        i2v_sec = settings.shot_i2v_seconds if shot_i2v_seconds is None else shot_i2v_seconds
        i2v_cred = settings.shot_i2v_credits if shot_i2v_credits is None else shot_i2v_credits
        scored = sorted([(self._motion_value(s["role"], s.get("product_title", ""), s.get("tags", []), int(s.get("pick_rank", 5))), s) for s in reel_shots], key=lambda x: x[0], reverse=True)
        rem_sec, rem_cred, i2v_count, decisions = float(max_video_seconds), int(max_video_credits), 0, {}

        for priority, s in scored:
            role, idx, label, key = s["role"], int(s["shot_index"]), f"Shot {int(s['shot_index']) + 1} ({s['role'].replace('_', ' ')})", (s["reel_id"], int(s["shot_index"]))
            if role == "hero_motion" and rem_sec + 1e-6 >= i2v_sec and rem_cred >= i2v_cred:
                rem_sec, rem_cred, i2v_count = rem_sec - i2v_sec, rem_cred - i2v_cred, i2v_count + 1
                mode, est_s, est_c = "i2v_video", i2v_sec, i2v_cred
                reason = f"{label} got REAL I2V video because hero motion shows shape/drape & light (value {priority:.2f}); spent {i2v_sec:.1f}s / {i2v_cred} cr, leaving {rem_sec:.1f}s / {rem_cred} cr."
            else:
                mode, est_s, est_c = CHEAP_MODE.get(role, "ken_burns_zoom"), 0.0, 0
                why = {"hook": "kinetic hook text carries attention — reserving I2V credits for hero shots", "cta": "clean static lockup keeps price & CTA legible"}.get(role, f"quota reserved for higher-ranked hero shots ({rem_sec:.1f}s / {rem_cred} cr left)")
                reason = f"{label} got cheap motion ({mode.replace('_', ' ')}) because {why}."
            decisions[key] = BudgetDecision(reel_id=s["reel_id"], product_title=s.get("product_title", ""), shot_index=idx, role=role, motion_mode=mode, estimated_seconds=est_s, estimated_credits=est_c, priority_score=priority, reason=reason)  # type: ignore[arg-type]

        self.log_local(brand_id=brand_id, batch_id=batch_id, provider="local_policy", model="budget-optimizer-v1", operation="allocate_video_credits", units=float(len(decisions)), unit_type="shots", started_at=t0, metadata={"i2v_allocated": i2v_count, "cheap_allocated": len(decisions) - i2v_count})
        return [decisions[(s["reel_id"], int(s["shot_index"]))] for s in reel_shots]


def run_budget_agent(reel_shots: list[dict[str, Any]], *, max_video_seconds: float, max_video_credits: int, brand_id: str, shot_i2v_seconds: float | None = None, shot_i2v_credits: int | None = None, batch_id: str = "", database: Database | None = None) -> list[BudgetDecision]:
    return BudgetAgent(database).run(reel_shots, max_video_seconds=max_video_seconds, max_video_credits=max_video_credits, brand_id=brand_id, shot_i2v_seconds=shot_i2v_seconds, shot_i2v_credits=shot_i2v_credits, batch_id=batch_id)
