from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class AICriterionResult(BaseModel):
    criterion_id: str
    score: Optional[int] = None
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    evidence_refs: List[str] = Field(default_factory=list)
    reasoning: str
    missing_evidence: List[str] = Field(default_factory=list)


class AIResponsePayload(BaseModel):
    assessment_id: str
    rubric_version: str
    criteria: List[AICriterionResult]
    risk_signals: List[str] = Field(default_factory=list)
    missing_evidence: List[str] = Field(default_factory=list)
    assessment_status: str


class AIAssessRequestIn(BaseModel):
    project_id: str
    backlink_id: str
    evidence_ids: List[str] = Field(default_factory=list)
    estimated_cost_usd: float = Field(0.01, ge=0.0)


class AIAssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    backlink_id: str
    input_hash: str
    provider: str
    model: str
    prompt_version: str
    rubric_version: str
    assessment_status: str
    validated_payload: Optional[Dict[str, Any]] = None
    created_at: datetime


class UsageLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    resource_type: str
    provider_or_level: str
    units_used: int
    estimated_cost_usd: Optional[float] = None
    details: Optional[Dict[str, Any]] = None
    created_at: datetime
