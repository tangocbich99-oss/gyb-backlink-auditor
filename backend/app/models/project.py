from __future__ import annotations

from typing import Optional
from sqlalchemy import Boolean, Float, ForeignKey, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Project(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    target_domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    normalized_domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)

    context: Mapped[Optional["ProjectContext"]] = relationship(
        back_populates="project", uselist=False, cascade="all, delete-orphan"
    )
    settings: Mapped[Optional["ProjectSetting"]] = relationship(
        back_populates="project", uselist=False, cascade="all, delete-orphan"
    )


class ProjectContext(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "project_contexts"
    __table_args__ = (UniqueConstraint("project_id", name="uq_project_contexts_project_id"),)

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    industry: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    products_services: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_markets: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    core_topics: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    brand_terms: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    partner_domains: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    priority_pages: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    existing_disavow_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    project: Mapped["Project"] = relationship(back_populates="context")


class ProjectSetting(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "project_settings"
    __table_args__ = (UniqueConstraint("project_id", name="uq_project_settings_project_id"),)

    project_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    ai_budget_limit_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    crawl_budget_limit: Mapped[Optional[int]] = mapped_column(nullable=True)
    sp02_domain_as_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_disavow_scope: Mapped[str] = mapped_column(String(32), default="URL", nullable=False)
    dry_run_only: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    extra_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="settings")
