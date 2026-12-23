from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from app.agents.budget import BudgetAgent
from app.agents.director import DirectorAgent
from app.agents.planner import PlannerAgent
from app.core.database import utc_now
from app.graph.state import BatchState, DirectorTask, GraphRuntime, ReelTask, SimulatedCrashError
from app.services.reel_assembly import assemble_reel_from_shots
from app.services.shot_runner import process_single_shot


class BatchGraphNodes:
    """Cohesive OOP class encapsulating all LangGraph DAG nodes."""

    def __init__(self, rt: GraphRuntime) -> None:
        self.rt = rt
        self.planner = PlannerAgent(rt.db)
        self.director = DirectorAgent(rt.db)
        self.budget = BudgetAgent(rt.db)

    def planner_node(self, state: BatchState) -> dict[str, Any]:
        bid, brand_id = state["batch_id"], state["brand_id"]
        with self.rt.db.readonly() as conn:
            reels = [dict(r) for r in conn.execute("SELECT * FROM reels WHERE batch_id=? AND brand_id=? ORDER BY pick_rank ASC", (bid, brand_id)).fetchall()]
        if not reels:
            picks, now = self.planner.run(list(self.rt.prod_by_id.values()), target_count=int(state["target_count"]), brand_id=brand_id, batch_id=bid), utc_now()
            with self.rt.db.transaction(immediate=True) as conn:
                for pk in picks:
                    conn.execute("INSERT OR IGNORE INTO reels (id,brand_id,batch_id,product_id,pick_rank,pick_reason,score_breakdown_json,title,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,'planned',?,?)", (str(uuid.uuid4()), brand_id, bid, pk.product_id, pk.rank, pk.reason, json.dumps(pk.score_breakdown), pk.title, now, now))
                reels = [dict(r) for r in conn.execute("SELECT * FROM reels WHERE batch_id=? AND brand_id=? ORDER BY pick_rank ASC", (bid, brand_id)).fetchall()]
        return {"reels": reels, "directed_shots": [], "completed_reel_ids": []}

    def director_node(self, task: DirectorTask) -> dict[str, Any]:
        bid, brand_id, reel = task["batch_id"], task["brand_id"], task["reel"]
        prod = self.rt.prod_by_id[reel["product_id"]]
        with self.rt.db.readonly() as conn:
            rshots = [dict(s) for s in conn.execute("SELECT * FROM shots WHERE reel_id=? AND brand_id=? ORDER BY shot_index ASC", (reel["id"], brand_id)).fetchall()]
        if len(rshots) < 3:
            plan = self.director.run(prod, brand_name=task["brand_name"], brand_id=brand_id, batch_id=bid, reel_id=reel["id"], pick_reason=reel["pick_reason"])
            with self.rt.db.transaction(immediate=True) as conn:
                conn.execute("UPDATE reels SET hook_summary=?, vo_script=?, status='directed', updated_at=? WHERE id=?", (plan.hook_summary, plan.vo_script, utc_now(), reel["id"]))
                for sp in plan.shots:
                    conn.execute("INSERT OR IGNORE INTO shots (id,brand_id,batch_id,reel_id,shot_index,role,duration_sec,on_screen_text,voiceover_line,motion_prompt,visual_focus,planned_mode,motion_mode,status,seed,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'planned',?,?,?)", (str(uuid.uuid4()), brand_id, bid, reel["id"], sp.shot_index, sp.role, sp.duration_sec, sp.on_screen_text, sp.voiceover_line, sp.motion_prompt, sp.visual_focus, sp.preferred_camera, sp.preferred_camera, 42 + reel["pick_rank"] * 17 + sp.shot_index, utc_now(), utc_now()))
                rshots = [dict(s) for s in conn.execute("SELECT * FROM shots WHERE reel_id=? AND brand_id=? ORDER BY shot_index ASC", (reel["id"], brand_id)).fetchall()]
        return {"directed_shots": [{**s, "product_title": prod["title"], "tags": prod.get("tags", []), "pick_rank": reel["pick_rank"]} for s in rshots]}

    def budget_node(self, state: BatchState) -> dict[str, Any]:
        bid, brand_id, shots = state["batch_id"], state["brand_id"], state.get("directed_shots", [])
        if any(not s.get("budget_reason") for s in shots):
            decisions = self.budget.run(shots, max_video_seconds=float(state["max_video_seconds"]), max_video_credits=int(state["max_video_credits"]), brand_id=brand_id, batch_id=bid)
            with self.rt.db.transaction(immediate=True) as conn:
                for d in decisions:
                    conn.execute("UPDATE shots SET planned_mode=?, motion_mode=?, budget_reason=?, updated_at=? WHERE reel_id=? AND shot_index=? AND brand_id=? AND (budget_reason='' OR status='planned')", (d.motion_mode, d.motion_mode, d.reason, utc_now(), d.reel_id, d.shot_index, brand_id))
                conn.execute("UPDATE reels SET status='budgeted', updated_at=? WHERE batch_id=? AND status IN ('planned','directed')", (utc_now(), bid))
        return {"status": "budgeted"}

    def reel_worker_node(self, task: ReelTask) -> dict[str, Any]:
        bid, brand_id, reel = task["batch_id"], task["brand_id"], task["reel"]
        with self.rt.db.readonly() as conn:
            fresh = dict(conn.execute("SELECT * FROM reels WHERE id=? AND brand_id=?", (reel["id"], brand_id)).fetchone())
        if fresh["status"] in ("ready", "needs_person") and fresh.get("final_video_path") and Path(fresh["final_video_path"]).exists():
            return {"completed_reel_ids": [reel["id"]]}
        if self.rt.crash_after_reels is not None and self.rt._done_count >= self.rt.crash_after_reels:
            raise SimulatedCrashError(f"Simulated mid-batch crash after {self.rt.crash_after_reels} reel(s)")
        with self.rt.db.transaction(immediate=True) as conn:
            conn.execute("UPDATE reels SET status='rendering', updated_at=? WHERE id=?", (utc_now(), reel["id"]))
            shots = [dict(s) for s in conn.execute("SELECT * FROM shots WHERE reel_id=? AND brand_id=? ORDER BY shot_index ASC", (reel["id"], brand_id)).fetchall()]
        for s in shots:
            process_single_shot(shot=s, reel=fresh, product=self.rt.prod_by_id[reel["product_id"]], brand_name=task["brand_name"], accent_color=task["accent_color"], brand_id=brand_id, batch_id=bid, database=self.rt.db, i2v_fn=self.rt.i2v_fn)
        assemble_reel_from_shots(reel=fresh, brand_id=brand_id, accent_color=task["accent_color"], database=self.rt.db)
        self.rt._done_count += 1
        return {"completed_reel_ids": [reel["id"]]}

    def finalize_node(self, state: BatchState) -> dict[str, Any]:
        with self.rt.db.transaction(immediate=True) as conn:
            conn.execute("UPDATE batches SET status='completed', updated_at=?, completed_at=? WHERE id=?", (utc_now(), utc_now(), state["batch_id"]))
        return {"status": "completed"}


def make_nodes(rt: GraphRuntime) -> dict[str, Any]:
    n = BatchGraphNodes(rt)
    return {"planner": n.planner_node, "director": n.director_node, "budget": n.budget_node, "reel_worker": n.reel_worker_node, "finalize": n.finalize_node}
