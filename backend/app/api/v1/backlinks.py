from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.engines.decision_engine import apply_backlink_override
from app.models.assessment import SpamAssessment
from app.models.decision import Decision
from app.models.ingestion import Backlink, BacklinkObservation
from app.schemas.decision import (
    BacklinkListItemOut,
    DecisionOut,
    OverrideCreateIn,
    OverrideOut,
    PaginatedBacklinksOut,
)

router = APIRouter(prefix="/backlinks", tags=["backlinks"])


@router.get("", response_model=PaginatedBacklinksOut)
def list_backlinks(
    project_id: str = Query(...),
    primary_action: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedBacklinksOut:
    base_stmt = (
        select(Backlink, Decision)
        .outerjoin(Decision, Decision.backlink_id == Backlink.id)
        .where(Backlink.project_id == project_id)
    )
    if primary_action:
        base_stmt = base_stmt.where(Decision.primary_action == primary_action)
    if search:
        like_term = f"%{search.strip()}%"
        base_stmt = base_stmt.where(Backlink.normalized_source_url.ilike(like_term))

    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    rows = db.execute(base_stmt.offset((page - 1) * page_size).limit(page_size)).all()

    bl_ids = [bl.id for bl, _ in rows]
    obs_map = {}
    spam_map = {}
    if bl_ids:
        for obs in db.scalars(
            select(BacklinkObservation).where(BacklinkObservation.backlink_id.in_(bl_ids))
        ).all():
            obs_map[obs.backlink_id] = obs
        for sa in db.scalars(
            select(SpamAssessment).where(SpamAssessment.backlink_id.in_(bl_ids))
        ).all():
            spam_map[sa.backlink_id] = sa

    items = []
    for bl, dec in rows:
        obs = obs_map.get(bl.id)
        sa = spam_map.get(bl.id)
        items.append(
            BacklinkListItemOut(
                id=bl.id,
                project_id=bl.project_id,
                normalized_source_url=bl.normalized_source_url,
                normalized_target_url=bl.normalized_target_url,
                source_domain=bl.source_domain,
                target_domain=bl.target_domain,
                is_self_link=bl.is_self_link,
                anchor_text=obs.anchor_text if obs else None,
                page_as=obs.page_as if obs else None,
                external_links=obs.external_links if obs else None,
                internal_links=obs.internal_links if obs else None,
                is_nofollow=obs.is_nofollow if obs else None,
                is_lost=obs.is_lost if obs else None,
                matched_rules=(sa.matched_rules or []) if sa else [],
                matched_signatures=(sa.matched_signatures or []) if sa else [],
                decision=DecisionOut.model_validate(dec) if dec else None,
            )
        )
    return PaginatedBacklinksOut(items=items, total=int(total), page=page, page_size=page_size)


@router.post("/{backlink_id}/override", response_model=OverrideOut, status_code=status.HTTP_201_CREATED)
def override_backlink(
    backlink_id: str,
    payload: OverrideCreateIn,
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> OverrideOut:
    bl = db.scalar(select(Backlink).where(Backlink.id == backlink_id, Backlink.project_id == project_id))
    if bl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backlink not found in project")

    return apply_backlink_override(
        db=db,
        project_id=project_id,
        backlink_id=backlink_id,
        actor=payload.actor,
        reason=payload.reason,
        after_action=payload.after_action,
    )
