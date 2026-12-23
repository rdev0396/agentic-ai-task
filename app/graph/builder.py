from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.graph.nodes import BatchGraphNodes
from app.graph.state import BatchState, GraphRuntime


class BatchGraphBuilder:
    """Compiles the parallel fan-out / fan-in LangGraph StateGraph."""

    def __init__(self, rt: GraphRuntime, checkpointer: Any = None) -> None:
        self.nodes = BatchGraphNodes(rt)
        self.checkpointer = checkpointer

    @staticmethod
    def _fan_out_directors(state: BatchState) -> list[Send]:
        return [Send("director", {"batch_id": state["batch_id"], "brand_id": state["brand_id"], "brand_name": state["brand_name"], "reel": r}) for r in state.get("reels", [])]

    @staticmethod
    def _fan_out_reels(state: BatchState) -> list[Send]:
        return [Send("reel_worker", {"batch_id": state["batch_id"], "brand_id": state["brand_id"], "brand_name": state["brand_name"], "accent_color": state["accent_color"], "reel": r}) for r in state.get("reels", [])]

    def build(self):
        g = StateGraph(BatchState)
        g.add_node("planner", self.nodes.planner_node)
        g.add_node("director", self.nodes.director_node)
        g.add_node("budget", self.nodes.budget_node)
        g.add_node("reel_worker", self.nodes.reel_worker_node)
        g.add_node("finalize", self.nodes.finalize_node)
        g.add_edge(START, "planner")
        g.add_conditional_edges("planner", self._fan_out_directors, ["director"])
        g.add_edge("director", "budget")
        g.add_conditional_edges("budget", self._fan_out_reels, ["reel_worker"])
        g.add_edge("reel_worker", "finalize")
        g.add_edge("finalize", END)
        return g.compile(checkpointer=self.checkpointer)


def build_batch_graph(rt: GraphRuntime, checkpointer: Any = None):
    return BatchGraphBuilder(rt, checkpointer=checkpointer).build()
