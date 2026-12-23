from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 declarative base for multi-tenant Autopilot tables."""


class Brand(Base):
    __tablename__ = "brands"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    slug: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    primary_color: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'#111827'"))
    accent_color: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'#8b5cf6'"))
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id"), nullable=False)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'owner'"))
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("brand_id", "external_id"), Index("idx_products_brand", "brand_id"))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id"), nullable=False)
    external_id: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    price: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0.0"))
    currency: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'USD'"))
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'[]'"))
    product_type: Mapped[str] = mapped_column(String, nullable=False, server_default=text("''"))
    image_url: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    local_image_path: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    imported_at: Mapped[str] = mapped_column(String, nullable=False)


class Batch(Base):
    __tablename__ = "batches"
    __table_args__ = (UniqueConstraint("brand_id", "idempotency_key"), Index("idx_batches_brand", "brand_id"))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'pending'"))
    target_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("5"))
    max_video_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    max_video_credits: Mapped[int] = mapped_column(Integer, nullable=False)
    used_video_seconds: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0.0"))
    used_video_credits: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    reserved_video_seconds: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0.0"))
    reserved_video_credits: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    catalog_hash: Mapped[str] = mapped_column(String, nullable=False, server_default=text("''"))
    error: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)
    completed_at: Mapped[str | None] = mapped_column(String, nullable=True)


class Reel(Base):
    __tablename__ = "reels"
    __table_args__ = (UniqueConstraint("batch_id", "product_id"), Index("idx_reels_brand_batch", "brand_id", "batch_id"))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id"), nullable=False)
    batch_id: Mapped[str] = mapped_column(ForeignKey("batches.id"), nullable=False)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), nullable=False)
    pick_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    pick_reason: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    score_breakdown_json: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'{}'"))
    title: Mapped[str] = mapped_column(String, nullable=False)
    hook_summary: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    vo_script: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    status: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'planned'"))
    review_status: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'pending'"))
    review_note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    final_video_path: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    audio_path: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    captions_path: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0.0"))
    used_i2v: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    critic_summary: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class Shot(Base):
    __tablename__ = "shots"
    __table_args__ = (UniqueConstraint("reel_id", "shot_index"), Index("idx_shots_brand_reel", "brand_id", "reel_id"))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id"), nullable=False)
    batch_id: Mapped[str] = mapped_column(ForeignKey("batches.id"), nullable=False)
    reel_id: Mapped[str] = mapped_column(ForeignKey("reels.id"), nullable=False)
    shot_index: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False)
    on_screen_text: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    voiceover_line: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    motion_prompt: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    visual_focus: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    planned_mode: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'ken_burns_zoom'"))
    motion_mode: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'ken_burns_zoom'"))
    budget_reason: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    seed: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("42"))
    status: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'planned'"))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    clip_path: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    critic_status: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'pending'"))
    critic_report_json: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'{}'"))
    user_comment: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    error: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class BudgetLedgerEntry(Base):
    __tablename__ = "budget_ledger"
    __table_args__ = (Index("idx_budget_ledger_batch", "brand_id", "batch_id"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id"), nullable=False)
    batch_id: Mapped[str] = mapped_column(ForeignKey("batches.id"), nullable=False)
    reel_id: Mapped[str] = mapped_column(String, nullable=False)
    shot_id: Mapped[str] = mapped_column(String, nullable=False)
    action: Mapped[str] = mapped_column(String, nullable=False)
    video_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    video_credits: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class ProviderQuota(Base):
    __tablename__ = "provider_quotas"
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id"), primary_key=True)
    provider: Mapped[str] = mapped_column(String, primary_key=True)
    quota_name: Mapped[str] = mapped_column(String, primary_key=True)
    limit_value: Mapped[float] = mapped_column(Float, nullable=False)
    used_value: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0.0"))
    unit: Mapped[str] = mapped_column(String, nullable=False)
    resets_at: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'daily'"))
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class AICall(Base):
    __tablename__ = "ai_calls"
    __table_args__ = (Index("idx_ai_calls_brand", "brand_id", "created_at"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    brand_id: Mapped[str] = mapped_column(String, nullable=False)
    batch_id: Mapped[str] = mapped_column(String, nullable=False, server_default=text("''"))
    reel_id: Mapped[str] = mapped_column(String, nullable=False, server_default=text("''"))
    shot_id: Mapped[str] = mapped_column(String, nullable=False, server_default=text("''"))
    agent: Mapped[str] = mapped_column(String, nullable=False)
    provider: Mapped[str] = mapped_column(String, nullable=False)
    model: Mapped[str] = mapped_column(String, nullable=False)
    operation: Mapped[str] = mapped_column(String, nullable=False)
    units: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0.0"))
    unit_type: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'calls'"))
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0.0"))
    status: Mapped[str] = mapped_column(String, nullable=False)
    error: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'{}'"))
    created_at: Mapped[str] = mapped_column(String, nullable=False)
