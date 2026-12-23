from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from app.agents.base import BaseAgent
from app.core.database import Database
from app.core.models import ProductPick


class PlannerAgent(BaseAgent):
    """Selects top products worth promoting with one-line reasons."""

    agent_name = "planner_agent"

    @staticmethod
    def _score_photo(p: dict[str, Any]) -> tuple[float, str]:
        lp = p.get("local_image_path") or ""
        if lp and Path(lp).exists():
            try:
                w, h = Image.open(lp).size
                if w >= 800 and h >= 800:
                    return 1.0, f"sharp {w}x{h} photo"
                return (0.78, f"clean {w}x{h} photo") if min(w, h) >= 400 else (0.45, f"low-res {w}x{h} photo")
            except Exception:
                pass
        return (0.65, "remote photo URL ready") if p.get("image_url") else (0.1, "missing photo")

    @classmethod
    def _score(cls, p: dict[str, Any]) -> tuple[float, dict[str, float], str]:
        ps, note = cls._score_photo(p)
        price = float(p.get("price") or 0.0)
        prs = 0.95 if 25 <= price <= 140 else (0.78 if price > 0 else 0.45)
        try:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(str(p.get("created_at", "")).replace("Z", "+00:00"))).total_seconds() / 86400
            ns = 0.95 if age <= 120 else (0.72 if age <= 365 else 0.52)
        except Exception:
            ns = 0.5
        cs, ts = min(1.0, 0.35 + len(p.get("description") or "") / 220.0), min(1.0, 0.4 + 0.2 * len(p.get("tags") or []))
        total = round(0.32 * ps + 0.26 * prs + 0.16 * ns + 0.14 * cs + 0.12 * ts, 3)
        return total, {"photo": round(ps, 2), "price": round(prs, 2), "newness": round(ns, 2), "copy": round(cs, 2), "tags": round(ts, 2)}, note

    @staticmethod
    def _reason(p: dict[str, Any], bd: dict[str, float], note: str) -> str:
        bits = [note] if bd["photo"] >= 0.78 else []
        if float(p.get("price") or 0) > 0:
            bits.append(f"strong price ({p.get('currency', 'USD')} {float(p['price']):.0f})")
        if bd["newness"] >= 0.9:
            bits.append("fresh arrival")
        if p.get("tags"):
            bits.append(f"tagged '{p['tags'][0]}'")
        return ("; ".join(bits[:3]) or "balanced reel candidate").capitalize() + "."

    def run(self, products: list[dict[str, Any]], *, brand_id: str, target_count: int = 5, batch_id: str = "") -> list[ProductPick]:
        if not products:
            raise ValueError("Cannot plan reels from an empty catalog.")
        t0, k, by_id = time.monotonic(), min(target_count, len(products)), {p["id"]: p for p in products}
        compact = [{"id": p["id"], "title": p["title"], "price": f"{p.get('currency','USD')} {p.get('price',0):.2f}", "tags": p.get("tags", [])[:4]} for p in products[:25]]
        llm = self.call_llm_json(f'Pick best {k} distinct products for 9:16 social reels. Return JSON: {{"picks":[{{"product_id":"...","reason":"one-line","score":0.9}}]}}\nCatalog:{json.dumps(compact)}', brand_id=brand_id, batch_id=batch_id, operation="pick_products")
        if llm and isinstance(llm[0], dict):
            picks, seen = [], set()
            for item in llm[0].get("picks", []):
                pid = str(item.get("product_id", ""))
                if pid in by_id and pid not in seen:
                    seen.add(pid)
                    picks.append(ProductPick(product_id=pid, title=by_id[pid]["title"], rank=len(picks) + 1, reason=str(item.get("reason") or "High-converting pick")[:220], score=round(float(item.get("score") or 0.85), 3)))
                if len(picks) >= k:
                    return picks
        scored = sorted([(*self._score(p), p) for p in products], key=lambda x: x[0], reverse=True)
        chosen, used_tags = [], set()
        for row in scored:
            tag = (row[3].get("tags") or [""])[0].lower()
            if len(chosen) < k and (not tag or tag not in used_tags):
                chosen.append(row)
                used_tags.add(tag) if tag else None
        chosen += [r for r in scored if r[3]["id"] not in {c[3]["id"] for c in chosen}][: max(0, k - len(chosen))]
        self.log_local(brand_id=brand_id, batch_id=batch_id, provider="local_heuristic", model="catalog-scorer-v1", operation="pick_products", units=float(len(products)), unit_type="products", started_at=t0, metadata={"fallback": True})
        return [ProductPick(product_id=p["id"], title=p["title"], rank=i + 1, reason=self._reason(p, bd, note), score=sc, score_breakdown=bd) for i, (sc, bd, note, p) in enumerate(chosen)]


def run_planner_agent(products: list[dict[str, Any]], *, brand_id: str, target_count: int = 5, batch_id: str = "", database: Database | None = None) -> list[ProductPick]:
    return PlannerAgent(database).run(products, brand_id=brand_id, target_count=target_count, batch_id=batch_id)
