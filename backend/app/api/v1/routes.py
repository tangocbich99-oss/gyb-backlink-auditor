from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.audits import router as audits_router
from app.api.v1.backlinks import router as backlinks_router
from app.api.v1.exports import router as exports_router
from app.api.v1.imports import router as imports_router
from app.api.v1.recovery import router as recovery_router
from app.api.v1.whitelist import router as whitelist_router
from app.core.config import settings
from app.core.config_loader import load_all_configs
from app.core.database import check_database_health, get_db
from app.models.operations import UsageLog
from app.repositories.project_repo import ProjectRepository
from app.schemas.ai import UsageLogOut
from app.schemas.project import (
    HealthOut,
    PaginatedProjectsOut,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
    RuleConfigSummaryOut,
)

router = APIRouter()
router.include_router(imports_router)
router.include_router(whitelist_router)
router.include_router(audits_router)
router.include_router(backlinks_router)
router.include_router(recovery_router)
router.include_router(exports_router)


@router.get("/health", response_model=HealthOut, tags=["system"])
def health_check() -> HealthOut:
    configs = load_all_configs(settings.config_dir)
    any_prod = any(cfg.production_enabled for cfg in configs.values())
    return HealthOut(
        status="ok",
        app_name=settings.app_name,
        database_ok=check_database_health(),
        configs_loaded=len(configs),
        production_rules_enabled=any_prod,
        r2_enabled=settings.r2_enabled,
    )


@router.get("/projects", response_model=PaginatedProjectsOut, tags=["projects"])
def list_projects(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedProjectsOut:
    repo = ProjectRepository(db)
    items, total = repo.list_projects(page=page, page_size=page_size)
    return PaginatedProjectsOut(items=items, total=total, page=page, page_size=page_size)


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED, tags=["projects"])
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> ProjectOut:
    repo = ProjectRepository(db)
    return repo.create(payload)


@router.patch("/projects/{project_id}", response_model=ProjectOut, tags=["projects"])
def update_project(project_id: str, payload: ProjectUpdate, db: Session = Depends(get_db)) -> ProjectOut:
    repo = ProjectRepository(db)
    project = repo.get_by_id(project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return repo.update(project, payload)


@router.get("/rules", response_model=list[RuleConfigSummaryOut], tags=["rules"])
def list_rules() -> list[RuleConfigSummaryOut]:
    configs = load_all_configs(settings.config_dir)
    return [
        RuleConfigSummaryOut(
            name=cfg.name,
            version=cfg.version,
            production_enabled=cfg.production_enabled,
            sha256=cfg.sha256,
            payload=cfg.payload,
        )
        for cfg in configs.values()
    ]


@router.get("/usage", response_model=list[UsageLogOut], tags=["usage"])
def list_usage(
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> list[UsageLogOut]:
    from sqlalchemy import select

    stmt = select(UsageLog).where(UsageLog.project_id == project_id).order_by(UsageLog.created_at.desc())
    return list(db.scalars(stmt).all())


@router.get("/overview", tags=["overview"])
def get_project_overview(
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    from sqlalchemy import func, select
    from app.models.assessment import SpamAssessment
    from app.models.decision import Decision, RecoveryOpportunity, WhitelistEntry
    from app.models.ingestion import Backlink, BacklinkObservation, ImportRecord, ReferringDomain

    obs_count = db.scalar(
        select(func.count()).select_from(BacklinkObservation).where(BacklinkObservation.project_id == project_id)
    ) or 0
    unique_backlinks = db.scalar(
        select(func.count()).select_from(Backlink).where(Backlink.project_id == project_id)
    ) or 0
    unique_domains = db.scalar(
        select(func.count(func.distinct(Backlink.source_domain))).where(Backlink.project_id == project_id)
    ) or 0
    refdomains_count = db.scalar(
        select(func.count()).select_from(ReferringDomain).where(ReferringDomain.project_id == project_id)
    ) or 0
    auto_spam_count = db.scalar(
        select(func.count())
        .select_from(SpamAssessment)
        .where(SpamAssessment.project_id == project_id, SpamAssessment.is_auto_spam.is_(True))
    ) or 0
    manual_review_count = db.scalar(
        select(func.count())
        .select_from(Decision)
        .where(Decision.project_id == project_id, Decision.primary_action == "MANUAL_REVIEW")
    ) or 0
    recovery_count = db.scalar(
        select(func.count()).select_from(RecoveryOpportunity).where(RecoveryOpportunity.project_id == project_id)
    ) or 0
    whitelist_count = db.scalar(
        select(func.count()).select_from(WhitelistEntry).where(WhitelistEntry.project_id == project_id)
    ) or 0
    pending_imports_count = db.scalar(
        select(func.count())
        .select_from(ImportRecord)
        .where(ImportRecord.project_id == project_id, ImportRecord.status == "validated")
    ) or 0

    spam_rows = db.scalars(
        select(SpamAssessment).where(SpamAssessment.project_id == project_id, SpamAssessment.matched_rules.is_not(None))
    ).all()
    rule_counts = {rid: 0 for rid in ("SP01", "SP02", "SP03", "SP04", "SP05", "SP06")}
    for sr in spam_rows:
        for rid in sr.matched_rules or []:
            if rid in rule_counts:
                rule_counts[rid] += 1

    return {
        "project_id": project_id,
        "raw_observations": int(obs_count),
        "unique_backlinks": int(unique_backlinks),
        "unique_source_domains": int(unique_domains),
        "referring_domains_imported": int(refdomains_count),
        "auto_spam_count": int(auto_spam_count),
        "manual_review_count": int(manual_review_count),
        "recovery_opportunities": int(recovery_count),
        "whitelist_count": int(whitelist_count),
        "pending_imports_count": int(pending_imports_count),
        "rule_counts": rule_counts,
    }
