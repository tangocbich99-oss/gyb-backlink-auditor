from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlsplit

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_loader import load_all_configs
from app.models.assessment import SpamAssessment
from app.models.base import new_uuid
from app.models.decision import Override, RuleVersion, WhitelistEntry
from app.models.ingestion import Backlink, BacklinkObservation, ReferringDomain
from app.models.project import Project, ProjectContext, ProjectSetting
from app.services.normalization import extract_registrable_domain, normalize_anchor


_CONTACT_OR_OFFER_RE = re.compile(
    r"(telegram|whatsapp|skype|icq|t\.me/|@[a-z0-9_]{3,}|buy\s+backlinks|order\s+now|seo\s+package|pbn\s+links)",
    re.IGNORECASE,
)
_CONTACT_HANDLE_RE = re.compile(r"(@[a-z0-9_]{3,}|t\.me/[a-z0-9_]+)", re.IGNORECASE)
_DIGIT_SEGMENT_RE = re.compile(r"/\d+(?=/|$)")


@dataclass
class SpamEvaluationSummary:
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


def _extract_url_pattern(normalized_url: str) -> str:
    parts = urlsplit(normalized_url)
    generalized_path = _DIGIT_SEGMENT_RE.sub("/{num}", parts.path or "/")
    return f"{parts.netloc}{generalized_path}"


def _match_signatures(text: str, signatures: List[Dict[str, str]]) -> List[str]:
    lowered = text.casefold()
    matched: List[str] = []
    for sig in signatures:
        pattern = str(sig.get("pattern", "")).casefold()
        if pattern and pattern in lowered:
            matched.append(str(sig["id"]))
    return matched


def _has_explicit_spam_ad(anchor_norm: Optional[str], title_norm: Optional[str], sigs: List[str]) -> bool:
    if sigs:
        return True
    combined = f"{anchor_norm or ''} {title_norm or ''}"
    return bool(
        re.search(
            r"(buy\s+backlinks|black\s*hat\s*seo|premium\s+pbn|mass\s+backlink|seo\s+links\s+service)",
            combined,
            re.IGNORECASE,
        )
    )


def _has_contact_or_offer(anchor_norm: Optional[str], title_norm: Optional[str]) -> bool:
    combined = f"{anchor_norm or ''} {title_norm or ''}"
    return bool(_CONTACT_OR_OFFER_RE.search(combined))


def _extract_contact_token(anchor_norm: Optional[str], title_norm: Optional[str]) -> str:
    combined = f"{anchor_norm or ''} {title_norm or ''}"
    m = _CONTACT_HANDLE_RE.search(combined)
    if m:
        return m.group(1).lower()
    return (anchor_norm or title_norm or "")[:80]


def run_spam_dry_run(db: Session, project: Project) -> SpamEvaluationSummary:
    """
    Evaluate SP01–SP06 against project backlinks in dry-run mode (or production if enabled).
    Enforces:
    - Protection gate (whitelist, partner_domains, overrides) prevents AUTO_DISAVOW
    - Missing required fields -> NO_MATCH (NULL != 0)
    - Group counts use unique source URLs and registrable domains
    - Auto Spam skips crawl and AI, including Lost links
    """
    configs = load_all_configs(settings.config_dir)
    spam_cfg = configs["spam_rules.json"]
    sig_cfg = configs["spam_signatures.json"]

    rules_by_id = {r["id"]: r for r in spam_cfg.payload.get("rules", [])}
    signatures = sig_cfg.payload.get("signatures", [])
    production_enabled = bool(spam_cfg.production_enabled)
    is_dry_run = not production_enabled

    # Record/lookup RuleVersion
    rule_ver = db.scalar(
        select(RuleVersion).where(
            RuleVersion.config_name == "spam_rules.json",
            RuleVersion.sha256 == spam_cfg.sha256,
        )
    )
    if rule_ver is None:
        rule_ver = RuleVersion(
            id=new_uuid(),
            config_name="spam_rules.json",
            version=spam_cfg.version,
            sha256=spam_cfg.sha256,
            production_enabled=production_enabled,
            payload=spam_cfg.payload,
        )
        db.add(rule_ver)
        db.flush()

    # Load project settings & context
    proj_setting = db.scalar(select(ProjectSetting).where(ProjectSetting.project_id == project.id))
    sp02_domain_as_enabled = proj_setting.sp02_domain_as_enabled if proj_setting else True

    proj_ctx = db.scalar(select(ProjectContext).where(ProjectContext.project_id == project.id))
    partner_domains: Set[str] = set()
    if proj_ctx and proj_ctx.partner_domains:
        for d in proj_ctx.partner_domains:
            reg = extract_registrable_domain(d)
            if reg:
                partner_domains.add(reg)

    whitelist_entries = db.scalars(select(WhitelistEntry).where(WhitelistEntry.project_id == project.id)).all()
    whitelisted_urls: Set[str] = {w.normalized_value for w in whitelist_entries if w.entry_type == "url"}
    whitelisted_domains: Set[str] = {
        w.normalized_value for w in whitelist_entries if w.entry_type in ("domain", "partner")
    } | partner_domains

    active_overrides: Set[str] = {
        o.backlink_id
        for o in db.scalars(
            select(Override).where(Override.project_id == project.id, Override.is_active.is_(True))
        ).all()
    }

    # Load refdomain AS map (latest per domain)
    refdomain_as_map: Dict[str, Optional[int]] = {}
    for rd in db.scalars(select(ReferringDomain).where(ReferringDomain.project_id == project.id)).all():
        if rd.referring_domain not in refdomain_as_map or rd.domain_as is not None:
            refdomain_as_map[rd.referring_domain] = rd.domain_as

    # Load backlinks and latest observation per backlink
    backlinks = db.scalars(
        select(Backlink).where(Backlink.project_id == project.id, Backlink.is_self_link.is_(False))
    ).all()
    obs_rows = db.scalars(select(BacklinkObservation).where(BacklinkObservation.project_id == project.id)).all()

    latest_obs: Dict[str, BacklinkObservation] = {}
    for obs in obs_rows:
        prev = latest_obs.get(obs.backlink_id)
        if prev is None or (obs.last_seen and (prev.last_seen is None or obs.last_seen > prev.last_seen)):
            latest_obs[obs.backlink_id] = obs

    # Pre-compute group counts using unique normalized_source_url and source_domain
    anchor_urls: Dict[str, Set[str]] = defaultdict(set)
    anchor_domains: Dict[str, Set[str]] = defaultdict(set)
    sig_contact_urls: Dict[Tuple[str, str], Set[str]] = defaultdict(set)
    sp05_urls: Dict[Tuple[str, str, str], Set[str]] = defaultdict(set)
    sig_urls: Dict[str, Set[str]] = defaultdict(set)
    sig_domains: Dict[str, Set[str]] = defaultdict(set)

    row_features: Dict[str, Dict[str, Any]] = {}
    for bl in backlinks:
        obs = latest_obs.get(bl.id)
        if obs is None:
            continue
        anchor_norm = obs.normalized_anchor or normalize_anchor(obs.anchor_text)
        title_norm = normalize_anchor(obs.source_title)
        combined_text = f"{obs.anchor_text or ''} {obs.source_title or ''}"
        sigs = _match_signatures(combined_text, signatures)
        has_ad = _has_explicit_spam_ad(anchor_norm, title_norm, sigs)
        has_contact = _has_contact_or_offer(anchor_norm, title_norm)
        contact_tok = _extract_contact_token(anchor_norm, title_norm)
        url_pattern = _extract_url_pattern(bl.normalized_source_url)
        domain_as = refdomain_as_map.get(bl.source_domain)

        if anchor_norm:
            anchor_urls[anchor_norm].add(bl.normalized_source_url)
            anchor_domains[anchor_norm].add(bl.source_domain)
        for sig_id in sigs:
            sig_urls[sig_id].add(bl.normalized_source_url)
            sig_domains[sig_id].add(bl.source_domain)
            sig_contact_urls[(sig_id, contact_tok)].add(bl.normalized_source_url)
        if has_ad:
            sp05_key_part = sigs[0] if sigs else (anchor_norm or "")
            sp05_urls[(bl.source_domain, url_pattern, sp05_key_part)].add(bl.normalized_source_url)

        row_features[bl.id] = {
            "bl": bl,
            "obs": obs,
            "anchor_norm": anchor_norm,
            "title_norm": title_norm,
            "sigs": sigs,
            "has_ad": has_ad,
            "has_contact": has_contact,
            "contact_tok": contact_tok,
            "url_pattern": url_pattern,
            "domain_as": domain_as,
        }

    # Clear previous spam assessments for this project before writing fresh run
    db.execute(delete(SpamAssessment).where(SpamAssessment.project_id == project.id))

    rule_counts: Dict[str, int] = {rid: 0 for rid in ("SP01", "SP02", "SP03", "SP04", "SP05", "SP06")}
    auto_spam_urls: Set[str] = set()
    auto_spam_domains: Set[str] = set()
    auto_spam_count = 0
    protected_conflict_count = 0
    no_match_count = 0
    lost_auto_spam_count = 0

    assessments: List[SpamAssessment] = []
    for bl_id, feat in row_features.items():
        bl: Backlink = feat["bl"]
        obs: BacklinkObservation = feat["obs"]
        page_as = obs.page_as
        domain_as = feat["domain_as"]
        sigs: List[str] = feat["sigs"]
        has_ad: bool = feat["has_ad"]
        has_contact: bool = feat["has_contact"]
        anchor_norm: Optional[str] = feat["anchor_norm"]

        matched_rules: List[str] = []

        # SP01: page_as <= 5 AND explicit_spam_advertising AND contact_or_offer
        r1 = rules_by_id.get("SP01")
        if r1 and page_as is not None and page_as <= r1["page_as_max"]:
            if has_ad and has_contact:
                matched_rules.append("SP01")

        # SP02: page_as <= 5 AND (domain_as <= 10 if enabled) AND group(normalized_anchor) >= 50 urls & >= 5 domains AND explicit_spam_anchor
        r2 = rules_by_id.get("SP02")
        if r2 and page_as is not None and page_as <= r2["page_as_max"] and anchor_norm:
            das_ok = (not sp02_domain_as_enabled) or (domain_as is not None and domain_as <= r2["domain_as_max"])
            if das_ok and _has_explicit_spam_ad(anchor_norm, None, _match_signatures(anchor_norm, signatures)):
                if (
                    len(anchor_urls[anchor_norm]) >= r2["min_urls"]
                    and len(anchor_domains[anchor_norm]) >= r2["min_domains"]
                ):
                    matched_rules.append("SP02")

        # SP03: page_as <= 5 AND group(sig, contact) >= 20 urls
        r3 = rules_by_id.get("SP03")
        if r3 and page_as is not None and page_as <= r3["page_as_max"] and sigs:
            for sig_id in sigs:
                if len(sig_contact_urls[(sig_id, feat["contact_tok"])]) >= r3["min_urls"]:
                    matched_rules.append("SP03")
                    break

        # SP04: page_as <= 5 AND external >= 1000 AND ratio >= 10 AND explicit_spam_anchor_or_title
        r4 = rules_by_id.get("SP04")
        if (
            r4
            and page_as is not None
            and page_as <= r4["page_as_max"]
            and obs.external_links is not None
            and obs.internal_links is not None
            and obs.external_links >= r4["min_external"]
        ):
            ratio = obs.external_links / max(obs.internal_links, 1)
            if ratio >= r4["min_ratio"] and has_ad:
                matched_rules.append("SP04")

        # SP05: page_as <= 5 AND group(domain, url_pattern, anchor_or_sig) >= 30 urls AND explicit_spam_advertising
        r5 = rules_by_id.get("SP05")
        if r5 and page_as is not None and page_as <= r5["page_as_max"] and has_ad:
            sp05_key_part = sigs[0] if sigs else (anchor_norm or "")
            if len(sp05_urls[(bl.source_domain, feat["url_pattern"], sp05_key_part)]) >= r5["min_urls"]:
                matched_rules.append("SP05")

        # SP06: page_as <= 5 AND domain_as <= 10 AND group(sig) >= 50 urls & >= 10 domains
        r6 = rules_by_id.get("SP06")
        if (
            r6
            and page_as is not None
            and page_as <= r6["page_as_max"]
            and domain_as is not None
            and domain_as <= r6["domain_as_max"]
            and sigs
        ):
            for sig_id in sigs:
                if (
                    len(sig_urls[sig_id]) >= r6["min_urls"]
                    and len(sig_domains[sig_id]) >= r6["min_domains"]
                ):
                    matched_rules.append("SP06")
                    break

        for rid in matched_rules:
            rule_counts[rid] += 1

        is_protected = (
            bl.normalized_source_url in whitelisted_urls
            or bl.source_domain in whitelisted_domains
            or bl_id in active_overrides
        )

        if matched_rules:
            if is_protected:
                risk_status = "AUTO_SPAM_PROTECTED_CONFLICT"
                is_auto_spam = False
                protected_conflict_count += 1
            else:
                risk_status = "AUTO_SPAM"
                is_auto_spam = True
                auto_spam_count += 1
                auto_spam_urls.add(bl.normalized_source_url)
                auto_spam_domains.add(bl.source_domain)
                if obs.is_lost:
                    lost_auto_spam_count += 1
        else:
            risk_status = "NO_SPAM_DETECTED"
            is_auto_spam = False
            no_match_count += 1

        assessments.append(
            SpamAssessment(
                id=new_uuid(),
                project_id=project.id,
                backlink_id=bl_id,
                rule_version_id=rule_ver.id,
                risk_status=risk_status,
                matched_rules=matched_rules or None,
                matched_signatures=sigs or None,
                is_auto_spam=is_auto_spam,
                is_dry_run=is_dry_run,
            )
        )

    if assessments:
        db.bulk_save_objects(assessments)
    db.commit()

    return SpamEvaluationSummary(
        project_id=project.id,
        is_dry_run=is_dry_run,
        production_enabled=production_enabled,
        total_backlinks_evaluated=len(assessments),
        auto_spam_count=auto_spam_count,
        protected_conflict_count=protected_conflict_count,
        no_match_count=no_match_count,
        auto_spam_unique_urls=len(auto_spam_urls),
        auto_spam_unique_domains=len(auto_spam_domains),
        lost_auto_spam_count=lost_auto_spam_count,
        rule_counts=rule_counts,
    )
