from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_loader import load_all_configs
from app.models.base import new_uuid, utc_now
from app.models.decision import Decision, RecoveryOpportunity, RecoveryTask
from app.models.project import Project


BLOCKED_RISK_FOR_RECOVERY = {
    "AUTO_SPAM",
    "AUTO_SPAM_PROTECTED_CONFLICT",
    "CONFIRMED_SPAM",
    "HIGH_RISK",
}


def compute_recovery_priority(
    *,
    quality_score: Optional[float],
    business_score: Optional[float],
    recoverability_score: Optional[float],
    recency_score: Optional[float],
) -> Tuple[Optional[float], str]:
    """
    Compute RP = 0.4Q + 0.3B + 0.2R + 0.1T from recovery_rules.json.
    Returns (None, 'PENDING') if rubrics are null or any required score is missing.
    """
    configs = load_all_configs(settings.config_dir)
    rec_cfg = configs["recovery_rules.json"]
    if rec_cfg.payload.get("rubrics") is None:
        return None, "PENDING"

    if any(v is None for v in (quality_score, business_score, recoverability_score, recency_score)):
        return None, "PENDING"

    weights = rec_cfg.payload["weights"]
    thresholds = rec_cfg.payload["thresholds"]
    rp = (
        float(weights["quality"]) * float(quality_score)
        + float(weights["business"]) * float(business_score)
        + float(weights["recoverability"]) * float(recoverability_score)
        + float(weights["recency"]) * float(recency_score)
    )
    rp_rounded = round(rp, 2)
    if rp_rounded >= thresholds["P1"]:
        return rp_rounded, "P1"
    if rp_rounded >= thresholds["P2"]:
        return rp_rounded, "P2"
    if rp_rounded >= thresholds["P3"]:
        return rp_rounded, "P3"
    return rp_rounded, "P4"


def generate_recovery_opportunities(db: Session, project: Project) -> List[RecoveryOpportunity]:
    """
    Create recovery opportunities strictly after the Risk Gate:
    - Blocked if risk_status in BLOCKED_RISK_FOR_RECOVERY
    - Distinguishes outreach (REMOVED_VERIFIED), technical (TARGET_BROKEN), replacement (SOURCE_MISSING)
    - Marks RECOVERED_VERIFIED if existing opportunity is now ACTIVE_VERIFIED
    """
    decisions = db.scalars(select(Decision).where(Decision.project_id == project.id)).all()

    existing_opps = {
        o.backlink_id: o
        for o in db.scalars(
            select(RecoveryOpportunity).where(RecoveryOpportunity.project_id == project.id)
        ).all()
    }

    # Update already-tracked opportunities if recrawl verified recovery (Test Case 25)
    for dec in decisions:
        opp = existing_opps.get(dec.backlink_id)
        if opp is not None and dec.link_status in ("ACTIVE_VERIFIED", "RECOVERED_VERIFIED"):
            opp.verification_status = "RECOVERED_VERIFIED"
            tasks = db.scalars(
                select(RecoveryTask).where(RecoveryTask.opportunity_id == opp.id)
            ).all()
            for t in tasks:
                t.status = "verified"
                t.verified_at = utc_now()

    # Rebuild eligible new opportunities cleanly
    created: List[RecoveryOpportunity] = []
    for dec in decisions:
        if dec.risk_status in BLOCKED_RISK_FOR_RECOVERY:
            continue
        if dec.link_status in ("ACTIVE_VERIFIED", "RECOVERED_VERIFIED"):
            continue
        if dec.primary_action not in ("RECOVER_OUTREACH", "RECOVER_TECHNICAL") and not (
            dec.secondary_actions and "ASSESS_REPLACEMENT" in dec.secondary_actions
        ):
            continue

        if dec.backlink_id in existing_opps:
            continue

        if dec.primary_action == "RECOVER_OUTREACH":
            rec_type = "outreach"
            ver_status = "REMOVED_VERIFIED"
        elif dec.primary_action == "RECOVER_TECHNICAL":
            rec_type = "technical"
            ver_status = "TARGET_BROKEN"
        else:
            rec_type = "replacement"
            ver_status = "SOURCE_MISSING"

        rp_score, priority_tier = compute_recovery_priority(
            quality_score=None,
            business_score=None,
            recoverability_score=None,
            recency_score=None,
        )

        opp = RecoveryOpportunity(
            id=new_uuid(),
            project_id=project.id,
            backlink_id=dec.backlink_id,
            recovery_type=rec_type,
            priority_tier=priority_tier,
            rp_score=rp_score,
            verification_status=ver_status,
            reason=dec.reason,
        )
        db.add(opp)
        db.flush()
        db.add(
            RecoveryTask(
                id=new_uuid(),
                project_id=project.id,
                opportunity_id=opp.id,
                action_type=rec_type,
                status="pending",
            )
        )
        created.append(opp)

    db.commit()
    return list(
        db.scalars(select(RecoveryOpportunity).where(RecoveryOpportunity.project_id == project.id)).all()
    )
