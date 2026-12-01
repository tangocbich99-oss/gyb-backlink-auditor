from __future__ import annotations

from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class RuleVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rule_versions"

    config_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    production_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)


class Decision(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "decisions"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_version_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("rule_versions.id", ondelete="SET NULL"), nullable=True
    )
    primary_action: Mapped[str] = mapped_column(String(64), nullable=False)
    secondary_actions: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    risk_status: Mapped[str] = mapped_column(String(64), default="UNKNOWN", nullable=False)
    quality_status: Mapped[str] = mapped_column(String(64), default="NOT_ASSESSED", nullable=False)
    evidence_status: Mapped[str] = mapped_column(String(64), default="INSUFFICIENT", nullable=False)
    link_status: Mapped[str] = mapped_column(String(64), default="UNVERIFIED", nullable=False)
    protection_status: Mapped[str] = mapped_column(String(64), default="NOT_PROTECTED", nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_refs: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)


class DecisionHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "decision_history"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decision_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_action: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    new_action: Mapped[str] = mapped_column(String(64), nullable=False)
    changed_by: Mapped[str] = mapped_column(String(128), nullable=False)
    change_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    snapshot_payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class RecoveryOpportunity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recovery_opportunities"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recovery_type: Mapped[str] = mapped_column(String(64), nullable=False)  # outreach, technical, replacement
    priority_tier: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False)  # P1..P4, PENDING
    rp_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(64), default="PENDING", nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class RecoveryTask(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recovery_tasks"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    opportunity_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("recovery_opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(64), default="pending", nullable=False)
    assignee: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class WhitelistEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "whitelist"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)  # url, domain, partner
    value: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_value: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    added_by: Mapped[str] = mapped_column(String(128), nullable=False)


class Override(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "overrides"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    before_action: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    after_action: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class DisavowEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "disavow_entries"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="SET NULL"), nullable=True
    )
    scope: Mapped[str] = mapped_column(String(16), default="URL", nullable=False)  # URL or DOMAIN
    entry_value: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)  # auto_disavow, manual_approved, imported_existing
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)


class ExportRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "exports"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    export_type: Mapped[str] = mapped_column(String(64), nullable=False)  # disavow_txt, recovery_xlsx, master_xlsx, config_json
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    metadata_payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
