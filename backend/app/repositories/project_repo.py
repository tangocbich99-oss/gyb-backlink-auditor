from __future__ import annotations

from typing import Optional, Tuple
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.project import Project, ProjectContext, ProjectSetting
from app.schemas.project import ProjectCreate, ProjectUpdate


def normalize_domain_basic(raw_domain: str) -> str:
    """Basic host lowercase & scheme/trailing-slash cleanup for Phase 1 project creation."""
    cleaned = raw_domain.strip().lower()
    for prefix in ("https://", "http://"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
    return cleaned.split("/")[0].rstrip(".")


class ProjectRepository:
    """Repository enforcing project-scoped persistence."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_projects(self, page: int = 1, page_size: int = 20) -> Tuple[list[Project], int]:
        total = self.db.scalar(select(func.count()).select_from(Project)) or 0
        offset = (page - 1) * page_size
        stmt = (
            select(Project)
            .options(selectinload(Project.context))
            .order_by(Project.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list(self.db.scalars(stmt).all())
        return items, int(total)

    def get_by_id(self, project_id: str) -> Optional[Project]:
        stmt = select(Project).options(selectinload(Project.context)).where(Project.id == project_id)
        return self.db.scalar(stmt)

    def create(self, payload: ProjectCreate) -> Project:
        project = Project(
            name=payload.name.strip(),
            target_domain=payload.target_domain.strip(),
            normalized_domain=normalize_domain_basic(payload.target_domain),
        )
        self.db.add(project)
        self.db.flush()

        ctx_data = payload.context.model_dump() if payload.context else {}
        self.db.add(ProjectContext(project_id=project.id, **ctx_data))
        self.db.add(ProjectSetting(project_id=project.id, dry_run_only=True))
        self.db.commit()
        return self.get_by_id(project.id)  # type: ignore[return-value]

    def update(self, project: Project, payload: ProjectUpdate) -> Project:
        if payload.name is not None:
            project.name = payload.name.strip()
        if payload.target_domain is not None:
            project.target_domain = payload.target_domain.strip()
            project.normalized_domain = normalize_domain_basic(payload.target_domain)
        if payload.status is not None:
            project.status = payload.status
        if payload.context is not None:
            ctx = project.context or ProjectContext(project_id=project.id)
            for key, value in payload.context.model_dump(exclude_unset=True).items():
                setattr(ctx, key, value)
            if project.context is None:
                self.db.add(ctx)
        self.db.commit()
        return self.get_by_id(project.id)  # type: ignore[return-value]
