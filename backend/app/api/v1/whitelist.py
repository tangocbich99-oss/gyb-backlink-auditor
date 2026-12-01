from __future__ import annotations

from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.base import new_uuid
from app.models.decision import WhitelistEntry
from app.models.project import Project
from app.schemas.spam import WhitelistCreateIn, WhitelistOut
from app.services.normalization import extract_registrable_domain, normalize_url

router = APIRouter(prefix="/whitelist", tags=["whitelist"])


@router.post("", response_model=WhitelistOut, status_code=status.HTTP_201_CREATED)
def add_whitelist_entry(payload: WhitelistCreateIn, db: Session = Depends(get_db)) -> WhitelistOut:
    project = db.scalar(select(Project).where(Project.id == payload.project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if payload.entry_type == "url":
        parsed = normalize_url(payload.value)
        if not parsed.is_valid:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid URL")
        normalized_value = parsed.normalized
    else:
        normalized_value = extract_registrable_domain(payload.value)
        if not normalized_value:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid domain")

    entry = WhitelistEntry(
        id=new_uuid(),
        project_id=payload.project_id,
        entry_type=payload.entry_type,
        value=payload.value.strip(),
        normalized_value=normalized_value,
        reason=payload.reason,
        added_by=payload.added_by,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.get("", response_model=List[WhitelistOut])
def list_whitelist(
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> List[WhitelistOut]:
    stmt = (
        select(WhitelistEntry)
        .where(WhitelistEntry.project_id == project_id)
        .order_by(WhitelistEntry.created_at.desc())
    )
    return list(db.scalars(stmt).all())
