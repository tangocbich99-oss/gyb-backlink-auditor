from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class CrawlUrlRequestIn(BaseModel):
    project_id: str
    source_url: str
    target_url: Optional[str] = None
    crawl_level: str = Field("quick", pattern="^(quick|content)$")


class CrawlerResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    fetch_url: str
    crawl_level: str
    crawler_version: str
    http_status: Optional[int] = None
    final_url: Optional[str] = None
    link_found: Optional[bool] = None
    error_code: Optional[str] = None
    extracted_data: Optional[Dict[str, Any]] = None
    fetched_at: datetime
    expires_at: Optional[datetime] = None


class CrawlCandidatesSummaryOut(BaseModel):
    project_id: str
    eligible_count: int
    auto_spam_skipped_count: int
    quality_rubric_status: str = "BLOCKED_PENDING_RUBRICS"
    sample_candidates: List[str]
