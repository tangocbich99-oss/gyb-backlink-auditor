from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_loader import load_all_configs
from app.models.assessment import CrawlerResult, QualityAssessment, SpamAssessment
from app.models.base import new_uuid, utc_now
from app.models.decision import Decision, DecisionHistory, Override, RuleVersion, WhitelistEntry
from app.models.ingestion import Backlink, BacklinkObservation
from app.models.project import Project, ProjectContext
from app.services.normalization import extract_registrable_domain


def resolve_single_decision(
    *,
    is_self_link: bool,
    is_valid_source: bool,
    protection_status: str,
    risk_status: str,
    is_auto_spam: bool,
    quality_status: str,
    link_status: str,
    evidence_status: str,
    active_override_action: Optional[str] = None,
) -> Tuple[str, List[str], str]:
    """
    Deterministic Master Decision Engine following 8 priority groups from decision_rules.json:
    validation -> protection_conflict -> auto_spam -> risk -> required_evidence -> recovery -> quality -> fallback.
    Returns (primary_action, secondary_actions, reason).
    """
    # 1. Validation (MD01, MD02)
    if not is_valid_source:
        return "EXCLUDE", [], "MD01: invalid source URL"
    if is_self_link:
        return "EXCLUDE", [], "MD02: self-link excluded"

    # 2. Protection & Override Conflict (MD04-MD08, MD10)
    is_protected = protection_status in ("WHITELISTED", "PROTECTED", "VERIFIED_PARTNER", "MANUAL_OVERRIDE")
    if is_protected and (is_auto_spam or risk_status in ("AUTO_SPAM", "AUTO_SPAM_PROTECTED_CONFLICT", "CONFIRMED_SPAM", "HIGH_RISK")):
        return "MANUAL_REVIEW", ["PROTECT_CHECK"], "MD07/MD10: protected link has spam/risk conflict"

    if active_override_action and evidence_status != "CONFLICTING":
        return active_override_action, [], "MD08: applied active manual override"

    if protection_status == "WHITELISTED" and risk_status == "NO_SPAM_DETECTED":
        return "KEEP", [], "MD04: whitelisted with no new risk"

    if is_protected and link_status in ("ACTIVE_VERIFIED", "ACTIVE_REPORTED", "RECOVERED_VERIFIED"):
        return "PROTECT", [], "MD05: protected active link"

    if is_protected and link_status in ("LOST_REPORTED", "REMOVED_VERIFIED", "SOURCE_MISSING", "MISSING_FROM_SNAPSHOT"):
        return "ADDITIONAL_ASSESSMENT", [], "MD06: protected link lost or missing from snapshot"

    # 3. Auto Spam (MD09, MD33)
    if is_auto_spam or risk_status == "AUTO_SPAM":
        return "AUTO_DISAVOW", [], "MD09/MD33: hard rule auto spam (URL-level, no crawl/AI)"

    # 4. Risk (MD11-MD15, MD41)
    if evidence_status == "CONFLICTING":
        return "MANUAL_REVIEW", [], "MD41: conflicting evidence"

    if link_status == "ACCESS_RESTRICTED":
        return "MANUAL_REVIEW", ["PENDING_ACCESS"], "MD35: HTTP 403/restricted access is not removed"

    if risk_status == "CONFIRMED_SPAM":
        return "DISAVOW_REVIEW", [], "MD11: confirmed spam requires disavow review"

    if risk_status == "HIGH_RISK":
        if quality_status == "HIGH_VALUE":
            return "MANUAL_REVIEW", [], "MD12: high risk + high value conflict"
        return "DISAVOW_REVIEW", [], "MD13: high risk requires disavow review"

    if risk_status == "SUSPECTED_SPAM" and evidence_status == "INSUFFICIENT":
        return "ADDITIONAL_ASSESSMENT", [], "MD14: suspected spam with insufficient evidence"

    # 5. Required Evidence / Snapshot Scope (MD22, MD40)
    if link_status == "MISSING_FROM_SNAPSHOT":
        return "MONITOR", ["VERIFY_SCOPE"], "Missing from unequal snapshot scope; not proof of loss"

    # 6. Recovery (MD25-MD32) - only reached after passing Risk Gate
    if quality_status == "HIGH_VALUE":
        if link_status == "LOST_REPORTED":
            return "ADDITIONAL_ASSESSMENT", ["VERIFY_LIVE"], "High value reported lost; requires quick crawl"
        if link_status == "REMOVED_VERIFIED":
            return "RECOVER_OUTREACH", [], "MD25: high value verified removed; outreach recovery"
        if link_status == "TARGET_BROKEN":
            return "RECOVER_TECHNICAL", [], "MD26/MD27: high value target broken/redirect error"
        if link_status == "SOURCE_MISSING":
            return "ADDITIONAL_ASSESSMENT", ["ASSESS_REPLACEMENT"], "MD30: source page missing; assess replacement"
        if link_status in ("ACTIVE_VERIFIED", "RECOVERED_VERIFIED"):
            return "PROTECT", [], "MD17/MD29: high value active/recovered with low risk"

    if quality_status == "POTENTIAL_VALUE" and link_status == "LOST_REPORTED":
        return "ADDITIONAL_ASSESSMENT", ["QUICK_CRAWL"], "MD28: potential value reported lost; quick crawl"

    # 7. Quality (MD20, MD21, MD23)
    if quality_status == "NORMAL":
        if link_status in ("LOST_REPORTED", "REMOVED_VERIFIED"):
            return "MONITOR", [], "MD31: normal lost link"
        return "KEEP", [], "MD20: normal quality with no new risk"

    if quality_status == "LOW_VALUE":
        return "IGNORE", [], "MD21/MD32: low value with no new risk"

    # 8. Fallback (MD42)
    return "MONITOR", [], "MD42: fallback monitor until additional evidence/rubrics available"


def run_decision_dry_run(db: Session, project: Project) -> Dict[str, Any]:
    """Evaluate Master Decision Engine across all project backlinks in dry-run/draft mode."""
    configs = load_all_configs(settings.config_dir)
    dec_cfg = configs["decision_rules.json"]
    production_enabled = bool(dec_cfg.production_enabled)

    rule_ver = db.scalar(
        select(RuleVersion).where(
            RuleVersion.config_name == "decision_rules.json",
            RuleVersion.sha256 == dec_cfg.sha256,
        )
    )
    if rule_ver is None:
        rule_ver = RuleVersion(
            id=new_uuid(),
            config_name="decision_rules.json",
            version=dec_cfg.version,
            sha256=dec_cfg.sha256,
            production_enabled=production_enabled,
            payload=dec_cfg.payload,
        )
        db.add(rule_ver)
        db.flush()

    proj_ctx = db.scalar(select(ProjectContext).where(ProjectContext.project_id == project.id))
    partner_domains: Set[str] = set()
    if proj_ctx and proj_ctx.partner_domains:
        for d in proj_ctx.partner_domains:
            reg = extract_registrable_domain(d)
            if reg:
                partner_domains.add(reg)

    whitelist_entries = db.scalars(select(WhitelistEntry).where(WhitelistEntry.project_id == project.id)).all()
    whitelisted_urls = {w.normalized_value for w in whitelist_entries if w.entry_type == "url"}
    whitelisted_domains = {
        w.normalized_value for w in whitelist_entries if w.entry_type in ("domain", "partner")
    } | partner_domains

    active_overrides = {
        o.backlink_id: o
        for o in db.scalars(
            select(Override).where(Override.project_id == project.id, Override.is_active.is_(True))
        ).all()
    }
    spam_map = {
        s.backlink_id: s
        for s in db.scalars(select(SpamAssessment).where(SpamAssessment.project_id == project.id)).all()
    }
    quality_map = {
        q.backlink_id: q
        for q in db.scalars(select(QualityAssessment).where(QualityAssessment.project_id == project.id)).all()
    }
    crawler_by_url: Dict[str, CrawlerResult] = {}
    for cr in db.scalars(select(CrawlerResult).where(CrawlerResult.project_id == project.id)).all():
        crawler_by_url[cr.fetch_url] = cr

    obs_map: Dict[str, BacklinkObservation] = {}
    for obs in db.scalars(select(BacklinkObservation).where(BacklinkObservation.project_id == project.id)).all():
        obs_map[obs.backlink_id] = obs

    backlinks = db.scalars(select(Backlink).where(Backlink.project_id == project.id)).all()
    db.execute(delete(Decision).where(Decision.project_id == project.id))

    decisions_to_save: List[Decision] = []
    action_counts: Counter[str] = Counter()

    for bl in backlinks:
        spam = spam_map.get(bl.id)
        qual = quality_map.get(bl.id)
        obs = obs_map.get(bl.id)
        fetch_key = bl.normalized_source_url.split("#", 1)[0]
        crawl = crawler_by_url.get(fetch_key)

        if bl.normalized_source_url in whitelisted_urls or bl.source_domain in whitelisted_domains:
            protection_status = "WHITELISTED"
        elif bl.id in active_overrides:
            protection_status = "MANUAL_OVERRIDE"
        else:
            protection_status = "NOT_PROTECTED"

        risk_status = spam.risk_status if spam else "UNKNOWN"
        is_auto_spam = bool(spam.is_auto_spam) if spam else False
        quality_status = qual.final_quality_tier if qual else "NOT_ASSESSED"

        # Live crawler wins current link existence over SEMrush Lost (Test Case 10)
        if crawl and crawl.extracted_data and crawl.extracted_data.get("live_status"):
            link_status = str(crawl.extracted_data["live_status"])
        elif obs and obs.is_lost:
            link_status = "LOST_REPORTED"
        elif obs:
            link_status = "ACTIVE_REPORTED"
        else:
            link_status = "UNVERIFIED"

        evidence_status = "SUFFICIENT" if (spam or crawl) else "INSUFFICIENT"
        override_obj = active_overrides.get(bl.id)

        primary_action, secondary_actions, reason = resolve_single_decision(
            is_self_link=bl.is_self_link,
            is_valid_source=bl.normalized_source_url.startswith(("http://", "https://")),
            protection_status=protection_status,
            risk_status=risk_status,
            is_auto_spam=is_auto_spam,
            quality_status=quality_status,
            link_status=link_status,
            evidence_status=evidence_status,
            active_override_action=override_obj.after_action if override_obj else None,
        )
        action_counts[primary_action] += 1

        decisions_to_save.append(
            Decision(
                id=new_uuid(),
                project_id=project.id,
                backlink_id=bl.id,
                rule_version_id=rule_ver.id,
                primary_action=primary_action,
                secondary_actions=secondary_actions or None,
                risk_status=risk_status,
                quality_status=quality_status,
                evidence_status=evidence_status,
                link_status=link_status,
                protection_status=protection_status,
                reason=reason,
                evidence_refs=None,
            )
        )

    if decisions_to_save:
        db.bulk_save_objects(decisions_to_save)
    db.commit()

    return {
        "project_id": project.id,
        "is_dry_run": not production_enabled,
        "production_enabled": production_enabled,
        "total_evaluated": len(decisions_to_save),
        "action_counts": dict(action_counts),
    }


def apply_backlink_override(
    db: Session,
    project_id: str,
    backlink_id: str,
    actor: str,
    reason: str,
    after_action: str,
) -> Override:
    """Record manual override and append immutable audit trail to decision_history."""
    existing_decision = db.scalar(
        select(Decision).where(Decision.project_id == project_id, Decision.backlink_id == backlink_id)
    )
    before_action = existing_decision.primary_action if existing_decision else None

    override = Override(
        id=new_uuid(),
        project_id=project_id,
        backlink_id=backlink_id,
        actor=actor,
        reason=reason,
        before_action=before_action,
        after_action=after_action,
        is_active=True,
    )
    db.add(override)

    if existing_decision is not None:
        existing_decision.primary_action = after_action
        existing_decision.protection_status = "MANUAL_OVERRIDE"
        existing_decision.reason = f"Manual override by {actor}: {reason}"
        db.add(
            DecisionHistory(
                id=new_uuid(),
                project_id=project_id,
                decision_id=existing_decision.id,
                backlink_id=backlink_id,
                previous_action=before_action,
                new_action=after_action,
                changed_by=actor,
                change_reason=reason,
                snapshot_payload={"timestamp": utc_now().isoformat()},
            )
        )

    db.commit()
    db.refresh(override)
    return override
