from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    backlink_id: str
    primary_action: str
    secondary_actions: Optional[List[str]] = None
    risk_status: str
    quality_status: str
    evidence_status: str
    link_status: str
    protection_status: str
    reason: Optional[str] = None
    evidence_refs: Optional[List[str]] = None
    updated_at: datetime


class BacklinkListItemOut(BaseModel):
    id: str
    project_id: str
    normalized_source_url: str
    normalized_target_url: str
    source_domain: str
    target_domain: str
    is_self_link: bool
    anchor_text: Optional[str] = None
    page_as: Optional[int] = None
    external_links: Optional[int] = None
    internal_links: Optional[int] = None
    is_nofollow: Optional[bool] = None
    is_lost: Optional[bool] = None
    matched_rules: List[str] = Field(default_factory=list)
    matched_signatures: List[str] = Field(default_factory=list)
    decision: Optional[DecisionOut] = None


class PaginatedBacklinksOut(BaseModel):
    items: List[BacklinkListItemOut]
    total: int
    page: int
    page_size: int


class OverrideCreateIn(BaseModel):
    actor: str = Field(..., min_length=1, max_length=128)
    reason: str = Field(..., min_length=1)
    after_action: str = Field(..., min_length=1, max_length=64)


class OverrideOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    backlink_id: str
    actor: str
    reason: str
    before_action: Optional[str] = None
    after_action: str
    is_active: bool
    created_at: datetime


class DecisionSummaryOut(BaseModel):
    project_id: str
    is_dry_run: bool
    production_enabled: bool
    total_evaluated: int
    action_counts: Dict[str, int]
    recovery_opportunities_created: int


class RecoveryOpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    backlink_id: str
    recovery_type: str
    priority_tier: str
    rp_score: Optional[float] = None
    verification_status: str
    reason: Optional[str] = None
    created_at: datetime
