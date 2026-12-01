from __future__ import annotations

from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ImportRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "imports"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)  # semrush_backlinks, refdomains, anchors, pages, gsc_links
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    file_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    row_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    validation_report: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Snapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "snapshots"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    import_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("imports.id", ondelete="SET NULL"), nullable=True
    )
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    scope: Mapped[str] = mapped_column(String(64), default="full", nullable=False)
    completeness: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Backlink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "backlinks"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "normalized_source_url",
            "normalized_target_url",
            name="uq_backlinks_project_source_target",
        ),
    )

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    normalized_source_url: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_target_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    target_domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    latest_snapshot_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("snapshots.id", ondelete="SET NULL"), nullable=True
    )
    is_self_link: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class BacklinkObservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "backlink_observations"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    backlink_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    import_id: Mapped[Optional[str]] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("imports.id", ondelete="SET NULL"), nullable=True
    )
    raw_source_url: Mapped[str] = mapped_column(Text, nullable=False)
    raw_target_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    anchor_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    normalized_anchor: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    page_as: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    external_links: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    internal_links: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_nofollow: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    is_sponsored: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    is_ugc: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    is_text: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    is_frame: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    is_form: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    is_image: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    is_sitewide: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    first_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_new: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    is_lost: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)


class ReferringDomain(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "referring_domains"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    referring_domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    domain_as: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    backlink_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    first_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Anchor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "anchors"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    anchor_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_anchor: Mapped[str] = mapped_column(Text, nullable=False)
    referring_domain_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    backlink_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    first_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class IndexedPage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "indexed_pages"

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reported_page_url: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_page_url: Mapped[str] = mapped_column(Text, nullable=False)
    page_role: Mapped[str] = mapped_column(String(32), default="unvalidated", nullable=False)
    page_title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reported_http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    backlink_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    domain_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    external_links: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    internal_links: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
