from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict


class ImportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    source_type: str
    filename: str
    file_sha256: Optional[str] = None
    status: str
    row_count: Optional[int] = None
    validation_report: Optional[Dict[str, Any]] = None
    confirmed_at: Optional[datetime] = None
    created_at: datetime


class ImportConfirmIn(BaseModel):
    snapshot_id: Optional[str] = None
    snapshot_label: Optional[str] = None
    scope: str = "full"


class SnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    import_id: Optional[str] = None
    label: str
    scope: str
    completeness: Optional[str] = None
    captured_at: datetime


class ImportConfirmOut(BaseModel):
    import_record: ImportOut
    snapshot: SnapshotOut
    data_quality_report: Dict[str, Any]


class BatchConfirmIn(BaseModel):
    project_id: str
    import_ids: List[str]
    snapshot_label: Optional[str] = None
    scope: str = "full"


class ChunkIngestIn(BaseModel):
    project_id: str
    snapshot_id: Optional[str] = None
    snapshot_label: Optional[str] = None
    source_type: str
    filename: str
    csv_chunk_text: str
    is_final_chunk: bool = True
    import_id: Optional[str] = None


class R2PresignIn(BaseModel):
    project_id: str
    source_type: str
    filename: str
    content_type: str = "text/csv"


class R2PresignOut(BaseModel):
    import_id: str
    object_key: str
    upload_url: str
