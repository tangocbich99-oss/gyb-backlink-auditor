from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class ProjectContextIn(BaseModel):
    industry: Optional[str] = None
    products_services: Optional[str] = None
    target_markets: Optional[List[str]] = None
    core_topics: Optional[List[str]] = None
    brand_terms: Optional[List[str]] = None
    partner_domains: Optional[List[str]] = None
    priority_pages: Optional[List[str]] = None
    existing_disavow_confirmed: bool = False


class ProjectContextOut(ProjectContextIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    target_domain: str = Field(..., min_length=1, max_length=255)
    context: Optional[ProjectContextIn] = None


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    target_domain: Optional[str] = Field(None, min_length=1, max_length=255)
    status: Optional[str] = None
    context: Optional[ProjectContextIn] = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    target_domain: str
    normalized_domain: str
    status: str
    created_at: datetime
    updated_at: datetime
    context: Optional[ProjectContextOut] = None


class PaginatedProjectsOut(BaseModel):
    items: List[ProjectOut]
    total: int
    page: int
    page_size: int


class RuleConfigSummaryOut(BaseModel):
    name: str
    version: str
    production_enabled: bool
    sha256: str
    payload: Dict[str, Any]


class HealthOut(BaseModel):
    status: str
    app_name: str
    database_ok: bool
    configs_loaded: int
    production_rules_enabled: bool
    r2_enabled: bool = False
