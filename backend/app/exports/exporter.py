from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_loader import load_all_configs
from app.integrations.r2_storage import StorageService
from app.models.assessment import SpamAssessment
from app.models.base import new_uuid, utc_now
from app.models.decision import (
    Decision,
    DecisionHistory,
    ExportRecord,
    RecoveryOpportunity,
    WhitelistEntry,
)
from app.models.ingestion import Anchor, Backlink, BacklinkObservation, ReferringDomain
from app.models.project import Project, ProjectContext, ProjectSetting


MASTER_SHEETS = [
    "Executive Summary",
    "Master Inventory",
    "Auto Disavow",
    "Disavow Review",
    "High-value",
    "Recovery",
    "Technical Issues",
    "Manual Review",
    "Pending",
    "Refdomains",
    "Anchor Patterns",
    "Audit Trail",
    "Configuration",
]

_HEADER_FILL = PatternFill(start_color="142B49", end_color="142B49", fill_type="solid")
_HEADER_FONT = Font(name="Be Vietnam Pro", size=11, bold=True, color="FFFFFF")
_BODY_FONT = Font(name="Be Vietnam Pro", size=10, color="0F172A")
_WRAP_ALIGN = Alignment(vertical="top", wrap_text=True)


def sanitize_excel_cell(value: Any) -> Any:
    """Escape spreadsheet formula injection prefixes (=, +, -, @, tab, CR)."""
    if value is None:
        return None
    if isinstance(value, (int, float, bool)):
        return value
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def _style_worksheet(ws: Any) -> None:
    if ws.max_row >= 1 and ws.max_column >= 1:
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.fill = _HEADER_FILL
            cell.font = _HEADER_FONT
            cell.alignment = _WRAP_ALIGN
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.font = _BODY_FONT
                cell.alignment = _WRAP_ALIGN


def _export_dir(project_id: str) -> Path:
    base = settings.storage_dir / "exports" / project_id
    base.mkdir(parents=True, exist_ok=True)
    return base


def _persist_export_artifact(project_id: str, local_path: Path, content_type: str) -> str:
    """Upload export artifact to Cloudflare R2 when enabled; otherwise keep local path."""
    storage = StorageService()
    if storage.is_r2_active:
        r2_uri = storage.upload_bytes(
            key=f"exports/{project_id}/{local_path.name}",
            data=local_path.read_bytes(),
            content_type=content_type,
        )
        if local_path.exists():
            local_path.unlink()
        return r2_uri
    return str(local_path)


def generate_disavow_txt(
    db: Session,
    project: Project,
    existing_disavow_text: Optional[str] = None,
) -> ExportRecord:
    """
    Generate UTF-8 disavow.txt:
    - Deduplicated unique source URLs (URL-level, never auto-promoted to domain)
    - Merges existing entries without removing them
    - Marks draft additions only when existing_disavow_confirmed is False
    - Reports whitelist conflicts
    """
    ctx = db.scalar(select(ProjectContext).where(ProjectContext.project_id == project.id))
    existing_confirmed = bool(ctx.existing_disavow_confirmed) if ctx else False

    decisions = db.scalars(select(Decision).where(Decision.project_id == project.id)).all()
    bl_map = {
        b.id: b for b in db.scalars(select(Backlink).where(Backlink.project_id == project.id)).all()
    }
    whitelist_domains = {
        w.normalized_value
        for w in db.scalars(select(WhitelistEntry).where(WhitelistEntry.project_id == project.id)).all()
    }

    existing_lines: List[str] = []
    seen_entries: Set[str] = set()
    if existing_disavow_text:
        for raw_line in existing_disavow_text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line not in seen_entries:
                seen_entries.add(line)
                existing_lines.append(line)

    new_url_lines: List[str] = []
    conflicts: List[str] = []

    for dec in decisions:
        bl = bl_map.get(dec.backlink_id)
        if bl is None:
            continue
        if dec.primary_action == "AUTO_DISAVOW":
            url_entry = bl.normalized_source_url
            if bl.source_domain in whitelist_domains or url_entry in whitelist_domains:
                conflicts.append(url_entry)
                continue
            if url_entry not in seen_entries:
                seen_entries.add(url_entry)
                new_url_lines.append(url_entry)
        elif dec.protection_status == "WHITELISTED" and "spam" in (dec.risk_status or "").lower():
            conflicts.append(bl.normalized_source_url)

    header_lines = [
        f"# GYB Backlink Auditor V1.0 — Disavow Export ({utc_now().isoformat()})",
        f"# Project: {project.name} ({project.normalized_domain})",
        "# Mode: DRAFT_ADDITIONS_ONLY (existing file unconfirmed)"
        if not existing_confirmed
        else "# Mode: MERGED_WITH_EXISTING_DISAVOW",
        f"# Whitelist conflicts excluded: {len(conflicts)}",
    ]
    for c in conflicts[:20]:
        header_lines.append(f"# CONFLICT_EXCLUDED: {c}")

    all_lines = header_lines + [""]
    if existing_lines:
        all_lines.append("# Existing entries (preserved)")
        all_lines.extend(existing_lines)
        all_lines.append("")
    all_lines.append("# New URL-level entries")
    all_lines.extend(sorted(new_url_lines))

    out_path = _export_dir(project.id) / f"disavow_{new_uuid()[:8]}.txt"
    out_path.write_text("\n".join(all_lines) + "\n", encoding="utf-8")
    stored_path = _persist_export_artifact(project.id, out_path, "text/plain; charset=utf-8")

    rec = ExportRecord(
        id=new_uuid(),
        project_id=project.id,
        export_type="disavow_txt",
        file_path=stored_path,
        status="completed",
        metadata_payload={
            "draft_additions_only": not existing_confirmed,
            "existing_entries_count": len(existing_lines),
            "new_unique_urls_count": len(new_url_lines),
            "whitelist_conflicts_count": len(conflicts),
        },
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def generate_master_xlsx(db: Session, project: Project) -> ExportRecord:
    """Generate 13-sheet Master Backlink Audit Report.xlsx with formula-injection escaping."""
    wb = Workbook()
    # Replace default sheet with Executive Summary
    ws_exec = wb.active
    ws_exec.title = "Executive Summary"

    sheets: Dict[str, Any] = {"Executive Summary": ws_exec}
    for name in MASTER_SHEETS[1:]:
        sheets[name] = wb.create_sheet(title=name)

    decisions = db.scalars(select(Decision).where(Decision.project_id == project.id)).all()
    bl_map = {b.id: b for b in db.scalars(select(Backlink).where(Backlink.project_id == project.id)).all()}
    obs_count = len(
        db.scalars(select(BacklinkObservation.id).where(BacklinkObservation.project_id == project.id)).all()
    )
    refdomains = db.scalars(select(ReferringDomain).where(ReferringDomain.project_id == project.id)).all()
    anchors = db.scalars(select(Anchor).where(Anchor.project_id == project.id)).all()
    recoveries = db.scalars(
        select(RecoveryOpportunity).where(RecoveryOpportunity.project_id == project.id)
    ).all()
    history = db.scalars(select(DecisionHistory).where(DecisionHistory.project_id == project.id)).all()
    configs = load_all_configs(settings.config_dir)

    ws_exec.append(["Metric", "Value"])
    ws_exec.append(["Project", sanitize_excel_cell(project.name)])
    ws_exec.append(["Domain", sanitize_excel_cell(project.normalized_domain)])
    ws_exec.append(["Raw Observations", obs_count])
    ws_exec.append(["Unique Backlinks", len(bl_map)])
    ws_exec.append(["Decisions Evaluated", len(decisions)])
    ws_exec.append(["Referring Domains", len(refdomains)])
    ws_exec.append(["Recovery Opportunities", len(recoveries)])

    inv_headers = ["Source URL", "Target URL", "Domain", "Primary Action", "Risk", "Quality", "Link Status", "Reason"]
    for sname in ("Master Inventory", "Auto Disavow", "Disavow Review", "High-value", "Technical Issues", "Manual Review", "Pending"):
        sheets[sname].append(inv_headers)

    for dec in decisions:
        bl = bl_map.get(dec.backlink_id)
        if bl is None:
            continue
        row = [
            sanitize_excel_cell(bl.normalized_source_url),
            sanitize_excel_cell(bl.normalized_target_url),
            sanitize_excel_cell(bl.source_domain),
            sanitize_excel_cell(dec.primary_action),
            sanitize_excel_cell(dec.risk_status),
            sanitize_excel_cell(dec.quality_status),
            sanitize_excel_cell(dec.link_status),
            sanitize_excel_cell(dec.reason),
        ]
        sheets["Master Inventory"].append(row)
        if dec.primary_action == "AUTO_DISAVOW":
            sheets["Auto Disavow"].append(row)
        elif dec.primary_action == "DISAVOW_REVIEW":
            sheets["Disavow Review"].append(row)
        elif dec.primary_action == "PROTECT" or dec.quality_status == "HIGH_VALUE":
            sheets["High-value"].append(row)
        elif dec.primary_action == "RECOVER_TECHNICAL":
            sheets["Technical Issues"].append(row)
        elif dec.primary_action == "MANUAL_REVIEW":
            sheets["Manual Review"].append(row)
        elif "PENDING" in (dec.primary_action or ""):
            sheets["Pending"].append(row)

    sheets["Recovery"].append(["Backlink ID", "Type", "Priority", "RP Score", "Verification", "Reason"])
    for r in recoveries:
        sheets["Recovery"].append([
            r.backlink_id,
            sanitize_excel_cell(r.recovery_type),
            sanitize_excel_cell(r.priority_tier),
            r.rp_score if r.rp_score is not None else "NULL",
            sanitize_excel_cell(r.verification_status),
            sanitize_excel_cell(r.reason),
        ])

    sheets["Refdomains"].append(["Referring Domain", "Domain AS", "Backlinks", "IP", "Country"])
    for rd in refdomains[:5000]:
        sheets["Refdomains"].append([
            sanitize_excel_cell(rd.referring_domain),
            rd.domain_as if rd.domain_as is not None else "NULL",
            rd.backlink_count if rd.backlink_count is not None else "NULL",
            sanitize_excel_cell(rd.ip_address),
            sanitize_excel_cell(rd.country),
        ])

    sheets["Anchor Patterns"].append(["Anchor", "Normalized Anchor", "Domains", "Backlinks"])
    for a in anchors[:5000]:
        sheets["Anchor Patterns"].append([
            sanitize_excel_cell(a.anchor_text),
            sanitize_excel_cell(a.normalized_anchor),
            a.referring_domain_count if a.referring_domain_count is not None else "NULL",
            a.backlink_count if a.backlink_count is not None else "NULL",
        ])

    sheets["Audit Trail"].append(["Backlink ID", "Before", "After", "Changed By", "Reason", "Created At"])
    for h in history:
        sheets["Audit Trail"].append([
            h.backlink_id,
            sanitize_excel_cell(h.previous_action),
            sanitize_excel_cell(h.new_action),
            sanitize_excel_cell(h.changed_by),
            sanitize_excel_cell(h.change_reason),
            h.created_at.isoformat(),
        ])

    sheets["Configuration"].append(["Config File", "Version", "Production Enabled", "SHA-256"])
    for cfg in configs.values():
        sheets["Configuration"].append([
            sanitize_excel_cell(cfg.name),
            sanitize_excel_cell(cfg.version),
            str(cfg.production_enabled),
            cfg.sha256,
        ])

    for ws in sheets.values():
        _style_worksheet(ws)

    out_path = _export_dir(project.id) / f"Master_Backlink_Audit_Report_{new_uuid()[:8]}.xlsx"
    wb.save(out_path)
    stored_path = _persist_export_artifact(
        project.id,
        out_path,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    rec = ExportRecord(
        id=new_uuid(),
        project_id=project.id,
        export_type="master_xlsx",
        file_path=stored_path,
        status="completed",
        metadata_payload={"sheets": MASTER_SHEETS, "decisions_count": len(decisions)},
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def generate_recovery_xlsx(db: Session, project: Project) -> ExportRecord:
    """Generate Backlink Recovery Report.xlsx."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Recovery"
    ws.append(["URL", "Quality", "Evidence", "Reason", "Priority", "Action", "Verification"])

    recoveries = db.scalars(
        select(RecoveryOpportunity).where(RecoveryOpportunity.project_id == project.id)
    ).all()
    bl_map = {b.id: b for b in db.scalars(select(Backlink).where(Backlink.project_id == project.id)).all()}
    dec_map = {d.backlink_id: d for d in db.scalars(select(Decision).where(Decision.project_id == project.id)).all()}

    for r in recoveries:
        bl = bl_map.get(r.backlink_id)
        dec = dec_map.get(r.backlink_id)
        ws.append([
            sanitize_excel_cell(bl.normalized_source_url if bl else r.backlink_id),
            sanitize_excel_cell(dec.quality_status if dec else "NOT_ASSESSED"),
            sanitize_excel_cell(dec.evidence_status if dec else "INSUFFICIENT"),
            sanitize_excel_cell(r.reason),
            sanitize_excel_cell(r.priority_tier),
            sanitize_excel_cell(r.recovery_type),
            sanitize_excel_cell(r.verification_status),
        ])

    _style_worksheet(ws)
    out_path = _export_dir(project.id) / f"Backlink_Recovery_Report_{new_uuid()[:8]}.xlsx"
    wb.save(out_path)
    stored_path = _persist_export_artifact(
        project.id,
        out_path,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    rec = ExportRecord(
        id=new_uuid(),
        project_id=project.id,
        export_type="recovery_xlsx",
        file_path=stored_path,
        status="completed",
        metadata_payload={"recovery_count": len(recoveries)},
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def generate_config_json(db: Session, project: Project) -> ExportRecord:
    """Export Audit Configuration.json snapshot."""
    configs = load_all_configs(settings.config_dir)
    proj_setting = db.scalar(select(ProjectSetting).where(ProjectSetting.project_id == project.id))
    payload = {
        "exported_at": utc_now().isoformat(),
        "project": {
            "id": project.id,
            "name": project.name,
            "normalized_domain": project.normalized_domain,
        },
        "project_settings": {
            "dry_run_only": proj_setting.dry_run_only if proj_setting else True,
            "sp02_domain_as_enabled": proj_setting.sp02_domain_as_enabled if proj_setting else True,
            "auto_disavow_scope": proj_setting.auto_disavow_scope if proj_setting else "URL",
        },
        "configs": {
            name: {
                "version": cfg.version,
                "production_enabled": cfg.production_enabled,
                "sha256": cfg.sha256,
            }
            for name, cfg in configs.items()
        },
    }
    out_path = _export_dir(project.id) / f"Audit_Configuration_{new_uuid()[:8]}.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    stored_path = _persist_export_artifact(project.id, out_path, "application/json; charset=utf-8")

    rec = ExportRecord(
        id=new_uuid(),
        project_id=project.id,
        export_type="config_json",
        file_path=stored_path,
        status="completed",
        metadata_payload={"configs_count": len(configs)},
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec
