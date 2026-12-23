from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class ProductPick(BaseModel):
    """Output of PlannerAgent."""
    product_id: str
    title: str
    rank: int = Field(ge=1, le=5)
    reason: str
    score: float
    score_breakdown: dict[str, float] = Field(default_factory=dict)


class ShotPlan(BaseModel):
    """Single shot inside a DirectorAgent 3-shot plan."""
    shot_index: int = Field(ge=0, le=2)
    role: Literal["hook", "hero_motion", "cta"]
    duration_sec: float = Field(gt=0.5, le=8.0)
    on_screen_text: str
    voiceover_line: str
    motion_prompt: str
    visual_focus: str
    preferred_camera: Literal["ken_burns_zoom", "pan_lr", "parallax_push", "slow_orbit"] = "ken_burns_zoom"


class ReelPlan(BaseModel):
    """Output of DirectorAgent."""
    product_id: str
    title: str
    hook_summary: str
    vo_script: str
    shots: list[ShotPlan] = Field(min_length=3, max_length=3)


class BudgetDecision(BaseModel):
    """Output of BudgetAgent for a single shot."""
    reel_id: str
    product_title: str
    shot_index: int
    role: str
    motion_mode: Literal["i2v_video", "ken_burns_zoom", "pan_lr", "parallax_push"]
    estimated_seconds: float
    estimated_credits: int
    priority_score: float
    reason: str


class CriticVerdict(BaseModel):
    """Output of CriticAgent."""
    status: Literal["pass", "retry", "needs_person"]
    shape_ok: bool
    color_ok: bool
    logo_text_ok: bool
    similarity_score: float = Field(ge=0.0, le=1.0)
    color_corr: float = Field(ge=0.0, le=1.0)
    edge_overlap: float = Field(ge=0.0, le=1.0)
    phash_similarity: float = Field(ge=0.0, le=1.0)
    drifted_aspects: list[str] = Field(default_factory=list)
    explanation: str
    used_vision_llm: bool = False
    frame_paths: list[str] = Field(default_factory=list)
    comparison_image_path: str = ""
    checked_by: str = "cv_critic"


class WordTiming(BaseModel):
    word: str
    start: float
    end: float
