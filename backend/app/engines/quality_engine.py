from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_loader import load_all_configs
from app.models.assessment import QualityAssessment, SpamAssessment
from app.models.base import new_uuid
from app.models.decision import RuleVersion
from app.models.ingestion import Backlink


CRITERIA_KEYS = ("authority", "relevance", "context", "content", "naturalness", "technical")


@dataclass(frozen=True)
class QualityMetricsResult:
    screening_label: str
    final_quality_tier: str
    final_score: Optional[float]
    observed_score: Optional[float]
    coverage_pct: float
    is_dry_run: bool


def select_crawl_candidates(db: Session, project_id: str, limit: int = 100) -> List[Backlink]:
    """Return non-self-link backlinks that are NOT Auto Spam (Auto Spam skips crawl)."""
    auto_spam_ids = set(
        db.scalars(
            select(SpamAssessment.backlink_id).where(
                SpamAssessment.project_id == project_id,
                SpamAssessment.is_auto_spam.is_(True),
            )
        ).all()
    )
    backlinks = db.scalars(
        select(Backlink).where(Backlink.project_id == project_id, Backlink.is_self_link.is_(False))
    ).all()
    candidates = [b for b in backlinks if b.id not in auto_spam_ids]
    return candidates[:limit]


def compute_quality_metrics(
    criteria_scores: Dict[str, Optional[float]],
    allow_final_scoring: bool = False,
) -> QualityMetricsResult:
    """
    Compute observed_score, coverage_pct, and (only if all 6 criteria + production allowed) final_score.
    Respects 12_DECISIONS_REQUIRED.md: screening_predicates & 4/6 rubrics are BLOCKED.
    """
    configs = load_all_configs(settings.config_dir)
    q_rules = configs["quality_rules.json"]
    q_weights = configs["quality_weights.json"]

    weights: Dict[str, float] = q_weights.payload["weights"]
    thresholds: Dict[str, float] = q_weights.payload["thresholds"]
    require_all = bool(q_weights.payload.get("require_all", True))
    production_enabled = bool(q_weights.production_enabled and q_rules.production_enabled)

    # Screening predicates are null in draft config -> UNKNOWN
    screening_label = str(q_rules.payload.get("missing", "UNKNOWN"))

    w_available = 0.0
    weighted_sum = 0.0
    available_count = 0

    for key in CRITERIA_KEYS:
        score = criteria_scores.get(key)
        if score is not None:
            w = float(weights[key])
            w_available += w
            weighted_sum += w * float(score)
            available_count += 1

    coverage_pct = round(100.0 * w_available, 2)
    observed_score = round(weighted_sum / w_available, 2) if w_available > 0 else None

    can_finalize = (
        (production_enabled or allow_final_scoring)
        and (not require_all or available_count == len(CRITERIA_KEYS))
        and observed_score is not None
    )

    if not can_finalize:
        return QualityMetricsResult(
            screening_label=screening_label,
            final_quality_tier="NOT_ASSESSED",
            final_score=None,
            observed_score=observed_score,
            coverage_pct=coverage_pct,
            is_dry_run=not production_enabled,
        )

    final_score = round(weighted_sum, 2)
    if final_score >= thresholds["high"]:
        tier = "HIGH_VALUE"
    elif final_score >= thresholds["potential"]:
        tier = "POTENTIAL_VALUE"
    elif final_score >= thresholds["normal"]:
        tier = "NORMAL"
    else:
        tier = "LOW_VALUE"

    return QualityMetricsResult(
        screening_label=screening_label,
        final_quality_tier=tier,
        final_score=final_score,
        observed_score=observed_score,
        coverage_pct=coverage_pct,
        is_dry_run=not production_enabled,
    )


def record_quality_assessment(
    db: Session,
    project_id: str,
    backlink_id: str,
    criteria_scores: Dict[str, Optional[float]],
    allow_final_scoring: bool = False,
) -> QualityAssessment:
    configs = load_all_configs(settings.config_dir)
    q_weights = configs["quality_weights.json"]

    rule_ver = db.scalar(
        select(RuleVersion).where(
            RuleVersion.config_name == "quality_weights.json",
            RuleVersion.sha256 == q_weights.sha256,
        )
    )
    if rule_ver is None:
        rule_ver = RuleVersion(
            id=new_uuid(),
            config_name="quality_weights.json",
            version=q_weights.version,
            sha256=q_weights.sha256,
            production_enabled=q_weights.production_enabled,
            payload=q_weights.payload,
        )
        db.add(rule_ver)
        db.flush()

    metrics = compute_quality_metrics(criteria_scores, allow_final_scoring=allow_final_scoring)
    qa = QualityAssessment(
        id=new_uuid(),
        project_id=project_id,
        backlink_id=backlink_id,
        rule_version_id=rule_ver.id,
        screening_label=metrics.screening_label,
        final_quality_tier=metrics.final_quality_tier,
        final_score=metrics.final_score,
        observed_score=metrics.observed_score,
        coverage_pct=metrics.coverage_pct,
        criteria_scores=criteria_scores,
        is_dry_run=metrics.is_dry_run,
    )
    db.add(qa)
    db.commit()
    db.refresh(qa)
    return qa
