from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional, Set

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_loader import load_all_configs
from app.integrations.ai_adapter import AIAdapterError, AIProviderConfig, PROMPT_VERSION, UnifiedAIAdapter
from app.models.assessment import AIAssessment, Evidence, SpamAssessment
from app.models.base import new_uuid
from app.models.ingestion import Backlink, BacklinkObservation
from app.models.operations import UsageLog
from app.models.project import Project, ProjectContext, ProjectSetting
from app.schemas.ai import AIResponsePayload


VALID_SCORE_ANCHORS = {0, 25, 50, 75, 100}


def validate_ai_json_response(
    raw_text: str,
    allowed_evidence_ids: Set[str],
    allowed_criteria_with_rubric: Set[str],
) -> AIResponsePayload:
    """
    Validate raw AI JSON output:
    - Reject final_action anywhere in payload
    - Enforce schema
    - Enforce evidence_refs subset of allowed_evidence_ids
    - Enforce valid score anchors (100/75/50/25/0 or None) and NULL for blocked criteria
    """
    parsed = json.loads(raw_text)
    if not isinstance(parsed, dict):
        raise ValueError("AI output must be a JSON object")
    if "final_action" in parsed:
        raise ValueError("AI output must not contain final_action")

    payload = AIResponsePayload.model_validate(parsed)
    for crit in payload.criteria:
        for ref in crit.evidence_refs:
            if ref not in allowed_evidence_ids:
                raise ValueError(f"Invalid evidence_ref: {ref}")
        if crit.score is not None:
            if crit.criterion_id not in allowed_criteria_with_rubric:
                raise ValueError(f"Criterion {crit.criterion_id} has blocked rubric; score must be NULL")
            if crit.score not in VALID_SCORE_ANCHORS:
                raise ValueError(f"Invalid score anchor {crit.score} for {crit.criterion_id}")

    return payload


def assess_backlink_with_ai(
    db: Session,
    project: Project,
    backlink: Backlink,
    evidence_ids: Optional[List[str]] = None,
    estimated_cost_usd: float = 0.01,
    adapter_override: Optional[UnifiedAIAdapter] = None,
) -> AIAssessment:
    """Run guarded AI evidence assessment with Auto-Spam skip, budget reserve, cache, and retry-once."""
    configs = load_all_configs(settings.config_dir)
    ai_cfg = configs["ai_rubric.json"]
    rubric_version = ai_cfg.version

    # 1) Never call AI for Auto Spam (Test Case 03)
    is_auto_spam = db.scalar(
        select(SpamAssessment.id).where(
            SpamAssessment.project_id == project.id,
            SpamAssessment.backlink_id == backlink.id,
            SpamAssessment.is_auto_spam.is_(True),
        )
    )
    if is_auto_spam is not None:
        record = AIAssessment(
            id=new_uuid(),
            project_id=project.id,
            backlink_id=backlink.id,
            input_hash="skipped_auto_spam",
            provider="none",
            model="none",
            prompt_version=PROMPT_VERSION,
            rubric_version=rubric_version,
            assessment_status="SKIPPED_AUTO_SPAM",
            raw_response=None,
            validated_payload=None,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    # 2) Resolve provider config (blocked if none configured)
    if adapter_override is not None:
        adapter = adapter_override
        provider_name = adapter.config.provider
        model_name = adapter.config.model
    else:
        cfg_provider = ai_cfg.payload.get("provider") or settings.ai_provider
        if not cfg_provider or not settings.ai_api_key:
            record = AIAssessment(
                id=new_uuid(),
                project_id=project.id,
                backlink_id=backlink.id,
                input_hash="pending_provider",
                provider=str(cfg_provider or "unconfigured"),
                model="unconfigured",
                prompt_version=PROMPT_VERSION,
                rubric_version=rubric_version,
                assessment_status="PENDING_PROVIDER_SELECTION",
                raw_response=None,
                validated_payload=None,
            )
            db.add(record)
            db.commit()
            db.refresh(record)
            return record
        provider_name = str(cfg_provider)
        model_name = "default"
        adapter = UnifiedAIAdapter(
            AIProviderConfig(provider=provider_name, model=model_name, api_key=settings.ai_api_key)
        )

    # 3) Build minimal context payload & deterministic input_hash
    ctx = db.scalar(select(ProjectContext).where(ProjectContext.project_id == project.id))
    obs = db.scalar(
        select(BacklinkObservation)
        .where(BacklinkObservation.backlink_id == backlink.id)
        .order_by(BacklinkObservation.created_at.desc())
    )
    ev_rows = db.scalars(
        select(Evidence).where(Evidence.project_id == project.id, Evidence.backlink_id == backlink.id)
    ).all()
    allowed_ev_ids: Set[str] = {e.id for e in ev_rows} | set(evidence_ids or [])

    allowed_criteria: Set[str] = set()
    for key in ("relevance", "context"):
        if ai_cfg.payload.get(key):
            allowed_criteria.add(key)

    context_payload: Dict[str, Any] = {
        "project_context": {
            "domain": project.normalized_domain,
            "industry": ctx.industry if ctx else None,
            "products_services": ctx.products_services if ctx else None,
        },
        "source_url": backlink.normalized_source_url,
        "target_url": backlink.normalized_target_url,
        "anchor": obs.anchor_text if obs else None,
        "metrics": {"page_as": obs.page_as if obs else None},
        "evidence_ids": sorted(allowed_ev_ids),
        "rubrics": {k: ai_cfg.payload.get(k) for k in allowed_criteria},
        "untrusted_website_data": {"source_title": obs.source_title if obs else None},
    }
    input_hash = hashlib.sha256(
        json.dumps(context_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()

    # 4) Cache lookup
    cached = db.scalar(
        select(AIAssessment).where(
            AIAssessment.project_id == project.id,
            AIAssessment.input_hash == input_hash,
            AIAssessment.provider == provider_name,
            AIAssessment.model == model_name,
            AIAssessment.prompt_version == PROMPT_VERSION,
            AIAssessment.rubric_version == rubric_version,
            AIAssessment.assessment_status == "COMPLETED",
        )
    )
    if cached is not None:
        return cached

    # 5) Budget check & reserve (Test Case 13)
    proj_setting = db.scalar(select(ProjectSetting).where(ProjectSetting.project_id == project.id))
    budget_limit = proj_setting.ai_budget_limit_usd if proj_setting else None
    if budget_limit is not None:
        spent = db.scalar(
            select(func.coalesce(func.sum(UsageLog.estimated_cost_usd), 0.0)).where(
                UsageLog.project_id == project.id,
                UsageLog.resource_type == "ai_tokens",
            )
        ) or 0.0
        if float(spent) + estimated_cost_usd > float(budget_limit):
            record = AIAssessment(
                id=new_uuid(),
                project_id=project.id,
                backlink_id=backlink.id,
                input_hash=input_hash,
                provider=provider_name,
                model=model_name,
                prompt_version=PROMPT_VERSION,
                rubric_version=rubric_version,
                assessment_status="PENDING_BUDGET_EXHAUSTED",
                raw_response=None,
                validated_payload=None,
            )
            db.add(record)
            db.commit()
            db.refresh(record)
            return record

    # Reserve usage log before calling provider
    usage = UsageLog(
        id=new_uuid(),
        project_id=project.id,
        resource_type="ai_tokens",
        provider_or_level=f"{provider_name}:{model_name}",
        units_used=1,
        estimated_cost_usd=estimated_cost_usd,
        details={"status": "reserved", "backlink_id": backlink.id},
    )
    db.add(usage)
    db.flush()

    # 6) Invoke with 1 retry on invalid JSON/schema/evidence_ref (Test Case 12 & 28)
    last_error: Optional[str] = None
    last_raw: Optional[str] = None
    validated: Optional[AIResponsePayload] = None

    for _attempt in range(2):
        try:
            last_raw = adapter.invoke(context_payload)
            validated = validate_ai_json_response(
                raw_text=last_raw,
                allowed_evidence_ids=allowed_ev_ids,
                allowed_criteria_with_rubric=allowed_criteria,
            )
            break
        except (AIAdapterError, json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_error = str(exc)
            validated = None

    if validated is None:
        usage.details = {"status": "failed_pending", "error": last_error}
        record = AIAssessment(
            id=new_uuid(),
            project_id=project.id,
            backlink_id=backlink.id,
            input_hash=input_hash,
            provider=provider_name,
            model=model_name,
            prompt_version=PROMPT_VERSION,
            rubric_version=rubric_version,
            assessment_status="PENDING",
            raw_response={"raw_text": last_raw, "error": last_error},
            validated_payload=None,
        )
    else:
        usage.details = {"status": "completed", "backlink_id": backlink.id}
        record = AIAssessment(
            id=new_uuid(),
            project_id=project.id,
            backlink_id=backlink.id,
            input_hash=input_hash,
            provider=provider_name,
            model=model_name,
            prompt_version=PROMPT_VERSION,
            rubric_version=rubric_version,
            assessment_status="COMPLETED",
            raw_response={"raw_text": last_raw},
            validated_payload=validated.model_dump(),
        )

    db.add(record)
    db.commit()
    db.refresh(record)
    return record
