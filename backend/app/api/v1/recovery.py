from __future__ import annotations

from typing import List
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.decision import RecoveryOpportunity
from app.schemas.decision import RecoveryOpportunityOut

router = APIRouter(prefix="/recovery", tags=["recovery"])


@router.get("", response_model=List[RecoveryOpportunityOut])
def list_recovery_opportunities(
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> List[RecoveryOpportunityOut]:
    stmt = (
        select(RecoveryOpportunity)
        .where(RecoveryOpportunity.project_id == project_id)
        .order_by(RecoveryOpportunity.created_at.desc())
    )
    return list(db.scalars(stmt).all())
