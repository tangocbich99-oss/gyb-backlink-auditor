from __future__ import annotations

from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SpamAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "spam_assessments"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_version_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("rule_versions.id", ondelete="SET NULL"), nullable=True
    )
    risk_status: Mapped[str] = mapped_column(String(64), default="UNKNOWN", nullable=False)
    matched_rules: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    matched_signatures: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    is_auto_spam: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_dry_run: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class QualityAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "quality_assessments"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_version_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("rule_versions.id", ondelete="SET NULL"), nullable=True
    )
    screening_label: Mapped[str] = mapped_column(String(64), default="NOT_ASSESSED", nullable=False)
    final_quality_tier: Mapped[str] = mapped_column(String(64), default="NOT_ASSESSED", nullable=False)
    final_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    observed_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    coverage_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    criteria_scores: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_dry_run: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CrawlerResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "crawler_results"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fetch_url: Mapped[str] = mapped_column(Text, nullable=False)
    crawl_level: Mapped[str] = mapped_column(String(32), nullable=False)  # quick, content
    crawler_version: Mapped[str] = mapped_column(String(32), nullable=False)
    http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    final_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    redirect_chain: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    link_found: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    extracted_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AIAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ai_assessments"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(64), nullable=False)
    assessment_status: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_response: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    validated_payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class Evidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evidence"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)  # rule, semrush, crawler, ai, gsc, manual
    evidence_status: Mapped[str] = mapped_column(String(64), default="SUFFICIENT", nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
