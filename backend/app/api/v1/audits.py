from __future__ import annotations

from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.engines.ai_engine import assess_backlink_with_ai
from app.engines.crawler_engine import crawl_url_with_cache
from app.engines.decision_engine import run_decision_dry_run
from app.engines.quality_engine import select_crawl_candidates
from app.engines.recovery_engine import generate_recovery_opportunities
from app.engines.spam_engine import run_spam_dry_run
from app.models.assessment import SpamAssessment
from app.models.ingestion import Backlink
from app.models.project import Project
from app.schemas.ai import AIAssessRequestIn, AIAssessmentOut
from app.schemas.crawler_quality import CrawlCandidatesSummaryOut, CrawlUrlRequestIn, CrawlerResultOut
from app.schemas.decision import DecisionSummaryOut
from app.schemas.spam import SpamDryRunSummaryOut, SpamSampleRowOut

router = APIRouter(prefix="/audits", tags=["audits"])


@router.post("/spam-dry-run", response_model=SpamDryRunSummaryOut)
def trigger_spam_dry_run(
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> SpamDryRunSummaryOut:
    project = db.scalar(select(Project).where(Project.id == project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    summary = run_spam_dry_run(db, project)
    return SpamDryRunSummaryOut(
        project_id=summary.project_id,
        is_dry_run=summary.is_dry_run,
        production_enabled=summary.production_enabled,
        total_backlinks_evaluated=summary.total_backlinks_evaluated,
        auto_spam_count=summary.auto_spam_count,
        protected_conflict_count=summary.protected_conflict_count,
        no_match_count=summary.no_match_count,
        auto_spam_unique_urls=summary.auto_spam_unique_urls,
        auto_spam_unique_domains=summary.auto_spam_unique_domains,
        lost_auto_spam_count=summary.lost_auto_spam_count,
        rule_counts=summary.rule_counts,
    )


@router.get("/spam-results", response_model=List[SpamSampleRowOut])
def list_spam_results(
    project_id: str = Query(...),
    only_matched: bool = Query(True),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> List[SpamSampleRowOut]:
    stmt = (
        select(SpamAssessment, Backlink)
        .join(Backlink, SpamAssessment.backlink_id == Backlink.id)
        .where(SpamAssessment.project_id == project_id)
    )
    if only_matched:
        stmt = stmt.where(SpamAssessment.risk_status != "NO_SPAM_DETECTED")
    stmt = stmt.limit(limit)

    rows = db.execute(stmt).all()
    return [
        SpamSampleRowOut(
            backlink_id=sa.backlink_id,
            normalized_source_url=bl.normalized_source_url,
            source_domain=bl.source_domain,
            risk_status=sa.risk_status,
            matched_rules=sa.matched_rules or [],
            matched_signatures=sa.matched_signatures or [],
            is_auto_spam=sa.is_auto_spam,
            is_dry_run=sa.is_dry_run,
        )
        for sa, bl in rows
    ]


@router.get("/crawl-candidates", response_model=CrawlCandidatesSummaryOut)
def get_crawl_candidates(
    project_id: str = Query(...),
    limit: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> CrawlCandidatesSummaryOut:
    project = db.scalar(select(Project).where(Project.id == project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    auto_spam_count = len(
        db.scalars(
            select(SpamAssessment.id).where(
                SpamAssessment.project_id == project_id,
                SpamAssessment.is_auto_spam.is_(True),
            )
        ).all()
    )
    candidates = select_crawl_candidates(db, project_id, limit=limit)
    return CrawlCandidatesSummaryOut(
        project_id=project_id,
        eligible_count=len(candidates),
        auto_spam_skipped_count=auto_spam_count,
        sample_candidates=[c.normalized_source_url for c in candidates],
    )


@router.post("/crawl-url", response_model=CrawlerResultOut)
def crawl_single_url(payload: CrawlUrlRequestIn, db: Session = Depends(get_db)) -> CrawlerResultOut:
    project = db.scalar(select(Project).where(Project.id == payload.project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    return crawl_url_with_cache(
        db=db,
        project_id=project.id,
        raw_url=payload.source_url,
        target_domain=project.normalized_domain,
        target_url=payload.target_url,
        crawl_level=payload.crawl_level,
    )


@router.post("/ai-assess", response_model=AIAssessmentOut)
def ai_assess_backlink(payload: AIAssessRequestIn, db: Session = Depends(get_db)) -> AIAssessmentOut:
    project = db.scalar(select(Project).where(Project.id == payload.project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    backlink = db.scalar(
        select(Backlink).where(Backlink.id == payload.backlink_id, Backlink.project_id == payload.project_id)
    )
    if backlink is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backlink not found in project")

    return assess_backlink_with_ai(
        db=db,
        project=project,
        backlink=backlink,
        evidence_ids=payload.evidence_ids,
        estimated_cost_usd=payload.estimated_cost_usd,
    )


@router.post("/decision-dry-run", response_model=DecisionSummaryOut)
def trigger_decision_dry_run(
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> DecisionSummaryOut:
    project = db.scalar(select(Project).where(Project.id == project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    dec_summary = run_decision_dry_run(db, project)
    opps = generate_recovery_opportunities(db, project)
    return DecisionSummaryOut(
        **dec_summary,
        recovery_opportunities_created=len(opps),
    )


@router.post("/run-all-dry-run")
def trigger_full_dry_run_pipeline(
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    """Run Spam Dry-run -> Decision Dry-run -> Recovery Opportunity generation in 1 click."""
    project = db.scalar(select(Project).where(Project.id == project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    spam_summary = run_spam_dry_run(db, project)
    dec_summary = run_decision_dry_run(db, project)
    opps = generate_recovery_opportunities(db, project)

    return {
        "project_id": project.id,
        "is_dry_run": spam_summary.is_dry_run,
        "production_enabled": spam_summary.production_enabled,
        "spam": {
            "total_backlinks_evaluated": spam_summary.total_backlinks_evaluated,
            "auto_spam_count": spam_summary.auto_spam_count,
            "protected_conflict_count": spam_summary.protected_conflict_count,
            "no_match_count": spam_summary.no_match_count,
            "auto_spam_unique_urls": spam_summary.auto_spam_unique_urls,
            "auto_spam_unique_domains": spam_summary.auto_spam_unique_domains,
            "lost_auto_spam_count": spam_summary.lost_auto_spam_count,
            "rule_counts": spam_summary.rule_counts,
        },
        "decision": {
            **dec_summary,
            "recovery_opportunities_created": len(opps),
        },
    }
