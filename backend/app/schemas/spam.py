from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class WhitelistCreateIn(BaseModel):
    project_id: str
    entry_type: str = Field(..., pattern="^(url|domain|partner)$")
    value: str = Field(..., min_length=1)
    reason: Optional[str] = None
    added_by: str = "seo_specialist"


class WhitelistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    entry_type: str
    value: str
    normalized_value: str
    reason: Optional[str] = None
    added_by: str
    created_at: datetime


class SpamDryRunSummaryOut(BaseModel):
    project_id: str
    is_dry_run: bool
    production_enabled: bool
    total_backlinks_evaluated: int
    auto_spam_count: int
    protected_conflict_count: int
    no_match_count: int
    auto_spam_unique_urls: int
    auto_spam_unique_domains: int
    lost_auto_spam_count: int
    rule_counts: Dict[str, int]
    crawl_skipped_for_auto_spam: bool = True
    ai_skipped_for_auto_spam: bool = True


class SpamSampleRowOut(BaseModel):
    backlink_id: str
    normalized_source_url: str
    source_domain: str
    risk_status: str
    matched_rules: List[str]
    matched_signatures: List[str]
    is_auto_spam: bool
    is_dry_run: bool
