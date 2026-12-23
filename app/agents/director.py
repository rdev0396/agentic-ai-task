from __future__ import annotations

import time
from typing import Any

from app.agents.base import BaseAgent
from app.core.database import Database
from app.core.models import ReelPlan, ShotPlan

CURRENCY_SYMBOLS = {"USD": "$", "CAD": "$", "AUD": "$", "NZD": "$", "SGD": "$", "EUR": "€", "GBP": "£", "INR": "₹"}


def format_price(price: float, currency: str = "USD") -> str:
    if price <= 0:
        return "Limited Drop"
    cur = (currency or "USD").upper()
    sym = CURRENCY_SYMBOLS.get(cur)
    if not sym:
        return f"{cur} {price:.0f}"
    return f"{sym}{price:.0f}" if cur in ("USD", "EUR", "GBP", "INR") else f"{sym}{price:.0f} {cur}"


class DirectorAgent(BaseAgent):
    """Creates a typed 3-shot vertical reel plan (hook, hero_motion, cta)."""

    agent_name = "director_agent"

    @staticmethod
    def _short_benefit(desc: str, title: str) -> str:
        clean = " ".join((desc or "").split())
        if not clean:
            return f"Clean design and everyday comfort built into the {title}."
        first = clean.split(".")[0].strip()
        return (first[:75].rsplit(" ", 1)[0] + ".") if len(first) > 78 else (first if first.endswith(".") else first + ".")

    def run(self, product: dict[str, Any], *, brand_name: str, brand_id: str, batch_id: str = "", reel_id: str = "", pick_reason: str = "", user_feedback: str = "") -> ReelPlan:
        t0, title = time.monotonic(), product["title"]
        price_str = format_price(float(product.get("price") or 0), product.get("currency") or "USD")
        benefit, tag = self._short_benefit(product.get("description", ""), title), (product.get("tags") or ["New Drop"])[0].title()
        fb = f"\nApply feedback: {user_feedback}" if user_feedback else ""
        prompt = (
            f"Director Agent for {brand_name}. Create a 3-shot 9:16 reel (~11.5s) keeping exact product appearance.\n"
            f"Product: {title} | Price: {price_str} | Desc: {product.get('description','')[:220]} | Reason: {pick_reason}{fb}\n"
            'Return JSON: {"hook_summary":"...","shots":[{"shot_index":0,"role":"hook","duration_sec":3.5,"on_screen_text":"...","voiceover_line":"...","motion_prompt":"...","visual_focus":"...","preferred_camera":"parallax_push"},'
            '{"shot_index":1,"role":"hero_motion","duration_sec":4.5,"on_screen_text":"...","voiceover_line":"...","motion_prompt":"...","visual_focus":"...","preferred_camera":"ken_burns_zoom"},'
            '{"shot_index":2,"role":"cta","duration_sec":3.5,"on_screen_text":"...","voiceover_line":"...","motion_prompt":"...","visual_focus":"...","preferred_camera":"pan_lr"}]}'
        )
        llm = self.call_llm_json(prompt, brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, operation="plan_3_shot_reel")
        if llm and isinstance(llm[0], dict):
            try:
                shots = [ShotPlan(**s) for s in llm[0].get("shots", [])[:3]]
                if len(shots) == 3:
                    return ReelPlan(product_id=product["id"], title=title, hook_summary=str(llm[0].get("hook_summary") or shots[0].on_screen_text), vo_script=" ".join(s.voiceover_line for s in shots), shots=shots)
            except Exception:
                pass
        short_title = title.upper() if len(title) <= 26 else title[:26].rsplit(" ", 1)[0].upper()
        hook = f"{user_feedback[:26].upper()}!" if user_feedback else f"YOUR NEW {tag.upper()} ESSENTIAL"
        shots = [
            ShotPlan(shot_index=0, role="hook", duration_sec=3.5, on_screen_text=hook, voiceover_line=f"Stop scrolling. Meet the {title} from {brand_name}.", motion_prompt=f"Subtle push-in on exact {title}. Keep shape, color, and logo unchanged.", visual_focus="scroll-stop silhouette", preferred_camera="parallax_push"),
            ShotPlan(shot_index=1, role="hero_motion", duration_sec=4.5, on_screen_text=short_title, voiceover_line=benefit, motion_prompt=f"Slow studio light sweep across exact {title}. Preserve shape, color, and logo.", visual_focus="texture & natural motion", preferred_camera="ken_burns_zoom"),
            ShotPlan(shot_index=2, role="cta", duration_sec=3.5, on_screen_text=f"GET IT NOW  •  {price_str}", voiceover_line=f"Grab the {title} today for {price_str} at {brand_name}.", motion_prompt=f"Clean showcase pull-back of exact {title}.", visual_focus="price & CTA lockup", preferred_camera="pan_lr"),
        ]
        self.log_local(brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, provider="local_template", model="director-storyboard-v1", operation="plan_3_shot_reel", units=3.0, unit_type="shots", started_at=t0, metadata={"fallback": True})
        return ReelPlan(product_id=product["id"], title=title, hook_summary=hook, vo_script=" ".join(s.voiceover_line for s in shots), shots=shots)


def run_director_agent(product: dict[str, Any], *, brand_name: str, brand_id: str, batch_id: str = "", reel_id: str = "", pick_reason: str = "", user_feedback: str = "", database: Database | None = None) -> ReelPlan:
    return DirectorAgent(database).run(product, brand_name=brand_name, brand_id=brand_id, batch_id=batch_id, reel_id=reel_id, pick_reason=pick_reason, user_feedback=user_feedback)
