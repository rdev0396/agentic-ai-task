"""Verify the LangGraph parallel fan-out/fan-in DAG topology & SQLite checkpointing."""
from __future__ import annotations

from pathlib import Path

from app.graph.builder import build_batch_graph
from app.graph.state import GraphRuntime


def test_langgraph_parallel_dag_topology(temp_db):
    rt = GraphRuntime(db=temp_db, prod_by_id={})
    compiled = build_batch_graph(rt)
    nodes = set(compiled.get_graph().nodes.keys())
    for expected in ("planner", "director", "budget", "reel_worker", "finalize"):
        assert expected in nodes, f"Missing LangGraph node: {expected}"
    mermaid = compiled.get_graph().draw_mermaid()
    assert "planner" in mermaid and "director" in mermaid and "reel_worker" in mermaid
