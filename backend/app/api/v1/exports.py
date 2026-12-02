from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.exports.exporter import (
    generate_config_json,
    generate_disavow_txt,
    generate_master_xlsx,
    generate_recovery_xlsx,
)
from app.integrations.r2_storage import StorageService
from app.models.decision import ExportRecord
from app.models.project import Project

router = APIRouter(prefix="/exports", tags=["exports"])


class ExportCreateIn(BaseModel):
    project_id: str
    export_type: str = Field(..., pattern="^(disavow_txt|master_xlsx|recovery_xlsx|config_json)$")
    existing_disavow_text: Optional[str] = None


class ExportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    export_type: str
    file_path: str
    status: str
    metadata_payload: Optional[Dict[str, Any]] = None
    created_at: datetime


@router.post("", response_model=ExportOut, status_code=status.HTTP_201_CREATED)
def create_export(payload: ExportCreateIn, db: Session = Depends(get_db)) -> ExportOut:
    project = db.scalar(select(Project).where(Project.id == payload.project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if payload.export_type == "disavow_txt":
        return generate_disavow_txt(db, project, existing_disavow_text=payload.existing_disavow_text)
    if payload.export_type == "master_xlsx":
        return generate_master_xlsx(db, project)
    if payload.export_type == "recovery_xlsx":
        return generate_recovery_xlsx(db, project)
    return generate_config_json(db, project)


@router.get("", response_model=List[ExportOut])
def list_exports(
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> List[ExportOut]:
    stmt = (
        select(ExportRecord)
        .where(ExportRecord.project_id == project_id)
        .order_by(ExportRecord.created_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.get("/{export_id}/download")
def download_export(export_id: str, db: Session = Depends(get_db)) -> Response:
    rec = db.scalar(select(ExportRecord).where(ExportRecord.id == export_id))
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found")

    if rec.file_path.startswith("r2://"):
        storage = StorageService()
        filename = rec.file_path.rsplit("/", 1)[-1]
        presigned_url = storage.generate_presigned_get_url(rec.file_path, filename=filename)
        return RedirectResponse(url=presigned_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)

    path = Path(rec.file_path)
    if not path.exists():
        # On stateless serverless (Vercel /tmp), regenerate file from PostgreSQL on demand
        project = db.scalar(select(Project).where(Project.id == rec.project_id))
        if project is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
        if rec.export_type == "disavow_txt":
            regen = generate_disavow_txt(db, project)
        elif rec.export_type == "master_xlsx":
            regen = generate_master_xlsx(db, project)
        elif rec.export_type == "recovery_xlsx":
            regen = generate_recovery_xlsx(db, project)
        else:
            regen = generate_config_json(db, project)
        if regen.file_path.startswith("r2://"):
            storage = StorageService()
            filename = regen.file_path.rsplit("/", 1)[-1]
            return RedirectResponse(
                url=storage.generate_presigned_get_url(regen.file_path, filename=filename),
                status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            )
        path = Path(regen.file_path)
    return FileResponse(path=str(path), filename=path.name)
