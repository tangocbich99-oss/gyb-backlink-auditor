from __future__ import annotations

from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class AuditJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "audit_jobs"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("snapshots.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)  # queued, running, paused, cancelled, completed, failed
    is_dry_run: Mapped[bool] = mapped_column(default=True, nullable=False)
    checkpoint: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    processed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class UsageLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "usage_logs"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    audit_job_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("audit_jobs.id", ondelete="SET NULL"), nullable=True
    )
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)  # ai_tokens, crawl_request
    provider_or_level: Mapped[str] = mapped_column(String(64), nullable=False)
    units_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
