from __future__ import annotations

from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.integrations.r2_storage import StorageService
from app.models.base import new_uuid, utc_now
from app.models.ingestion import ImportRecord, Snapshot
from app.models.project import Project
from app.schemas.ingestion import (
    BatchConfirmIn,
    ChunkIngestIn,
    ImportConfirmIn,
    ImportConfirmOut,
    ImportOut,
    R2PresignIn,
    R2PresignOut,
    SnapshotOut,
)
from app.services.csv_importer import EXPECTED_HEADERS, confirm_import_file, validate_csv_file

router = APIRouter(prefix="/imports", tags=["imports"])


def _stored_import_path(project_id: str, import_id: str) -> Path:
    base = settings.storage_dir / "imports" / project_id
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{import_id}.csv"


@router.post("", response_model=ImportOut, status_code=status.HTTP_201_CREATED)
async def upload_import(
    project_id: str = Form(...),
    source_type: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> ImportOut:
    project = db.scalar(select(Project).where(Project.id == project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if source_type not in EXPECTED_HEADERS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid source_type: {source_type}")

    import_id = new_uuid()
    dest_path = _stored_import_path(project_id, import_id)
    content = await file.read()
    dest_path.write_bytes(content)

    report = validate_csv_file(dest_path, source_type)
    storage = StorageService()
    if storage.is_r2_active:
        r2_uri = storage.upload_bytes(
            key=f"imports/{project_id}/{import_id}.csv",
            data=content,
            content_type="text/csv",
        )
        report["r2_uri"] = r2_uri

    record = ImportRecord(
        id=import_id,
        project_id=project_id,
        source_type=source_type,
        filename=file.filename or f"{source_type}.csv",
        file_sha256=report["file_sha256"],
        status="validated" if report["is_valid"] else "invalid",
        row_count=report["row_count"],
        validation_report=report,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("", response_model=List[ImportOut])
def list_imports(
    project_id: str = Query(...),
    db: Session = Depends(get_db),
) -> List[ImportOut]:
    stmt = (
        select(ImportRecord)
        .where(ImportRecord.project_id == project_id)
        .order_by(ImportRecord.created_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.post("/{import_id}/confirm", response_model=ImportConfirmOut)
def confirm_import(
    import_id: str,
    payload: ImportConfirmIn,
    db: Session = Depends(get_db),
) -> ImportConfirmOut:
    record = db.scalar(select(ImportRecord).where(ImportRecord.id == import_id))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import not found")
    if record.status == "invalid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot confirm invalid import")
    if record.status == "confirmed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Import already confirmed")

    project = db.scalar(select(Project).where(Project.id == record.project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    file_path = _stored_import_path(record.project_id, record.id)
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded CSV file missing")

    snapshot, quality_report = confirm_import_file(
        db=db,
        project=project,
        import_record=record,
        file_path=file_path,
        snapshot_id=payload.snapshot_id,
        snapshot_label=payload.snapshot_label,
        scope=payload.scope,
    )
    return ImportConfirmOut(import_record=record, snapshot=snapshot, data_quality_report=quality_report)


@router.post("/batch-confirm")
def batch_confirm_imports(payload: BatchConfirmIn, db: Session = Depends(get_db)) -> dict:
    project = db.scalar(select(Project).where(Project.id == payload.project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if not payload.import_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No import_ids provided")

    snapshot = Snapshot(
        id=new_uuid(),
        project_id=project.id,
        label=payload.snapshot_label or f"Batch Import ({len(payload.import_ids)} files)",
        scope=payload.scope,
        completeness="full" if len(payload.import_ids) >= 4 else "partial",
        captured_at=utc_now(),
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)

    reports = []
    for imp_id in payload.import_ids:
        record = db.scalar(
            select(ImportRecord).where(ImportRecord.id == imp_id, ImportRecord.project_id == project.id)
        )
        if record is None or record.status != "validated":
            continue
        file_path = _stored_import_path(project.id, record.id)
        if not file_path.exists():
            continue
        _, report = confirm_import_file(
            db=db,
            project=project,
            import_record=record,
            file_path=file_path,
            snapshot_id=snapshot.id,
            scope=payload.scope,
        )
        reports.append({"import_id": record.id, "filename": record.filename, **report})

    return {
        "snapshot": SnapshotOut.model_validate(snapshot).model_dump(),
        "confirmed_count": len(reports),
        "reports": reports,
    }


@router.post("/ingest-chunk")
def ingest_csv_chunk(payload: ChunkIngestIn, db: Session = Depends(get_db)) -> dict:
    """Stateless chunked CSV ingestion (< 4.5MB per request) safe for Vercel Serverless."""
    project = db.scalar(select(Project).where(Project.id == payload.project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if payload.source_type not in EXPECTED_HEADERS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid source_type: {payload.source_type}")

    if payload.snapshot_id:
        snapshot = db.scalar(
            select(Snapshot).where(Snapshot.id == payload.snapshot_id, Snapshot.project_id == project.id)
        )
        if snapshot is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Snapshot not found")
    else:
        snapshot = Snapshot(
            id=new_uuid(),
            project_id=project.id,
            label=payload.snapshot_label or f"Upload {payload.filename}",
            scope="full",
            completeness="full",
            captured_at=utc_now(),
        )
        db.add(snapshot)
        db.flush()

    if payload.import_id:
        record = db.scalar(
            select(ImportRecord).where(ImportRecord.id == payload.import_id, ImportRecord.project_id == project.id)
        )
        if record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import not found")
    else:
        record = ImportRecord(
            id=new_uuid(),
            project_id=project.id,
            source_type=payload.source_type,
            filename=payload.filename,
            status="validated",
            row_count=0,
        )
        db.add(record)
        db.flush()

    tmp_path = _stored_import_path(project.id, f"{record.id}_{new_uuid()[:8]}")
    tmp_path.write_text(payload.csv_chunk_text, encoding="utf-8")
    try:
        validation = validate_csv_file(tmp_path, payload.source_type)
        if not validation["is_valid"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Missing columns: {validation['missing_columns']}",
            )
        record.row_count = int(record.row_count or 0) + int(validation["row_count"])
        _, report = confirm_import_file(
            db=db,
            project=project,
            import_record=record,
            file_path=tmp_path,
            snapshot_id=snapshot.id,
            scope="full",
        )
        if not payload.is_final_chunk:
            record.status = "validating_chunks"
            db.commit()
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    return {
        "import_id": record.id,
        "snapshot_id": snapshot.id,
        "row_count_so_far": record.row_count,
        "is_final_chunk": payload.is_final_chunk,
        "chunk_report": report,
    }


@router.post("/presign", response_model=R2PresignOut)
def presign_r2_import(payload: R2PresignIn, db: Session = Depends(get_db)) -> R2PresignOut:
    """Issue a Presigned PUT URL for direct browser-to-R2 upload (bypasses Vercel 4.5MB limit)."""
    project = db.scalar(select(Project).where(Project.id == payload.project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if payload.source_type not in EXPECTED_HEADERS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid source_type: {payload.source_type}")

    storage = StorageService()
    if not storage.is_r2_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cloudflare R2 is not configured")

    import_id = new_uuid()
    object_key = f"imports/{project.id}/{import_id}.csv"
    upload_url = storage.generate_presigned_put_url(object_key, content_type=payload.content_type)

    record = ImportRecord(
        id=import_id,
        project_id=project.id,
        source_type=payload.source_type,
        filename=payload.filename,
        status="pending_r2_upload",
        validation_report={"r2_uri": f"r2://{settings.r2_bucket_name}/{object_key}"},
    )
    db.add(record)
    db.commit()
    return R2PresignOut(import_id=import_id, object_key=object_key, upload_url=upload_url)


@router.post("/{import_id}/confirm-r2", response_model=ImportConfirmOut)
def confirm_r2_import(
    import_id: str,
    payload: ImportConfirmIn,
    db: Session = Depends(get_db),
) -> ImportConfirmOut:
    """Download uploaded CSV from R2 to /tmp, validate, and confirm into Snapshot."""
    record = db.scalar(select(ImportRecord).where(ImportRecord.id == import_id))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import not found")
    project = db.scalar(select(Project).where(Project.id == record.project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    r2_uri = (record.validation_report or {}).get("r2_uri")
    if not r2_uri:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing r2_uri on import record")

    storage = StorageService()
    raw_bytes = storage.download_bytes(str(r2_uri))
    tmp_path = _stored_import_path(record.project_id, record.id)
    tmp_path.write_bytes(raw_bytes)
    try:
        report = validate_csv_file(tmp_path, record.source_type)
        report["r2_uri"] = r2_uri
        record.file_sha256 = report["file_sha256"]
        record.row_count = report["row_count"]
        record.validation_report = report
        if not report["is_valid"]:
            record.status = "invalid"
            db.commit()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Missing columns: {report['missing_columns']}")

        snapshot, quality_report = confirm_import_file(
            db=db,
            project=project,
            import_record=record,
            file_path=tmp_path,
            snapshot_id=payload.snapshot_id,
            snapshot_label=payload.snapshot_label,
            scope=payload.scope,
        )
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    return ImportConfirmOut(import_record=record, snapshot=snapshot, data_quality_report=quality_report)
