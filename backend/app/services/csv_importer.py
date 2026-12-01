from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import new_uuid, utc_now
from app.models.ingestion import (
    Anchor,
    Backlink,
    BacklinkObservation,
    ImportRecord,
    IndexedPage,
    ReferringDomain,
    Snapshot,
)
from app.models.project import Project
from app.services.normalization import extract_registrable_domain, normalize_anchor, normalize_url


EXPECTED_HEADERS: Dict[str, List[str]] = {
    "semrush_backlinks": [
        "Page ascore",
        "Source title",
        "Source url",
        "Target url",
        "Anchor",
        "External links",
        "Internal links",
        "Nofollow",
        "Sponsored",
        "Ugc",
        "Text",
        "Frame",
        "Form",
        "Image",
        "Sitewide",
        "First seen",
        "Last seen",
        "New link",
        "Lost link",
    ],
    "semrush_anchors": ["Anchor", "Domains", "Backlinks", "First seen", "Last seen"],
    "semrush_pages": [
        "Source url",
        "Source title",
        "Response code",
        "Backlinks",
        "Domains",
        "External links",
        "Internal links",
        "Last seen",
    ],
    "semrush_refdomains": [
        "Domain ascore",
        "Domain",
        "Backlinks",
        "IP Address",
        "Country",
        "First seen",
        "Last seen",
    ],
}


def _to_int(val: Any) -> Optional[int]:
    if val is None or pd.isna(val):
        return None
    text = str(val).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except (ValueError, TypeError):
        return None


def _to_bool(val: Any) -> Optional[bool]:
    if val is None or pd.isna(val):
        return None
    if isinstance(val, bool):
        return val
    text = str(val).strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no"):
        return False
    return None


def _to_str(val: Any) -> Optional[str]:
    if val is None or pd.isna(val):
        return None
    text = str(val)
    return text if text.strip() != "" else None


def _to_date(val: Any) -> Optional[datetime]:
    if val is None or pd.isna(val):
        return None
    text = str(val).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def validate_csv_file(file_path: Path, source_type: str) -> Dict[str, Any]:
    """Validate CSV headers, compute SHA-256, and generate a preview + validation report."""
    if source_type not in EXPECTED_HEADERS:
        raise ValueError(f"Unsupported source_type: {source_type}")

    raw_bytes = file_path.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()

    df_preview = pd.read_csv(file_path, nrows=5, dtype=str, keep_default_na=False)
    actual_cols = list(df_preview.columns)
    expected_cols = EXPECTED_HEADERS[source_type]

    missing_cols = [c for c in expected_cols if c not in actual_cols]
    extra_cols = [c for c in actual_cols if c not in expected_cols]

    # Count total data rows efficiently
    row_count = sum(
        len(chunk) for chunk in pd.read_csv(file_path, usecols=[actual_cols[0]], chunksize=5000, dtype=str)
    )

    is_valid = len(missing_cols) == 0
    return {
        "file_sha256": sha256,
        "row_count": int(row_count),
        "is_valid": is_valid,
        "missing_columns": missing_cols,
        "extra_columns": extra_cols,
        "preview_rows": df_preview.to_dict(orient="records"),
    }


def _confirm_backlinks(
    db: Session,
    project: Project,
    import_record: ImportRecord,
    snapshot: Snapshot,
    file_path: Path,
) -> Dict[str, Any]:
    existing_map: Dict[Tuple[str, str], Backlink] = {}
    existing_rows = db.scalars(select(Backlink).where(Backlink.project_id == project.id)).all()
    for b in existing_rows:
        existing_map[(b.normalized_source_url, b.normalized_target_url)] = b

    project_reg_domain = extract_registrable_domain(project.normalized_domain)
    new_backlinks: List[Backlink] = []
    observations: List[BacklinkObservation] = []

    total_rows = 0
    invalid_url_rows = 0
    self_link_rows = 0
    duplicate_observation_rows = 0
    missing_page_as = 0
    missing_anchor = 0

    for chunk in pd.read_csv(file_path, chunksize=2000, dtype=str, keep_default_na=False):
        for row in chunk.to_dict(orient="records"):
            total_rows += 1
            src = normalize_url(row.get("Source url"))
            tgt = normalize_url(row.get("Target url"))
            if not src.is_valid or not tgt.is_valid:
                invalid_url_rows += 1
                continue

            key = (src.normalized, tgt.normalized)
            is_self = src.registrable_domain == project_reg_domain and project_reg_domain != ""
            if is_self:
                self_link_rows += 1

            backlink = existing_map.get(key)
            if backlink is None:
                backlink = Backlink(
                    id=new_uuid(),
                    project_id=project.id,
                    normalized_source_url=src.normalized,
                    normalized_target_url=tgt.normalized,
                    source_domain=src.registrable_domain or src.host,
                    target_domain=tgt.registrable_domain or tgt.host,
                    latest_snapshot_id=snapshot.id,
                    is_self_link=is_self,
                )
                existing_map[key] = backlink
                new_backlinks.append(backlink)
            else:
                duplicate_observation_rows += 1
                backlink.latest_snapshot_id = snapshot.id

            anchor_raw = _to_str(row.get("Anchor"))
            if anchor_raw is None:
                missing_anchor += 1
            page_as_val = _to_int(row.get("Page ascore"))
            if page_as_val is None:
                missing_page_as += 1

            observations.append(
                BacklinkObservation(
                    id=new_uuid(),
                    project_id=project.id,
                    backlink_id=backlink.id,
                    snapshot_id=snapshot.id,
                    import_id=import_record.id,
                    raw_source_url=src.raw,
                    raw_target_url=tgt.raw,
                    source_title=_to_str(row.get("Source title")),
                    anchor_text=anchor_raw,
                    normalized_anchor=normalize_anchor(anchor_raw),
                    page_as=page_as_val,
                    external_links=_to_int(row.get("External links")),
                    internal_links=_to_int(row.get("Internal links")),
                    is_nofollow=_to_bool(row.get("Nofollow")),
                    is_sponsored=_to_bool(row.get("Sponsored")),
                    is_ugc=_to_bool(row.get("Ugc")),
                    is_text=_to_bool(row.get("Text")),
                    is_frame=_to_bool(row.get("Frame")),
                    is_form=_to_bool(row.get("Form")),
                    is_image=_to_bool(row.get("Image")),
                    is_sitewide=_to_bool(row.get("Sitewide")),
                    first_seen=_to_date(row.get("First seen")),
                    last_seen=_to_date(row.get("Last seen")),
                    is_new=_to_bool(row.get("New link")),
                    is_lost=_to_bool(row.get("Lost link")),
                )
            )

    if new_backlinks:
        db.bulk_save_objects(new_backlinks)
        db.flush()
    if observations:
        db.bulk_save_objects(observations)

    return {
        "source_type": "semrush_backlinks",
        "total_rows": total_rows,
        "unique_backlinks_created": len(new_backlinks),
        "observations_inserted": len(observations),
        "duplicate_observations": duplicate_observation_rows,
        "invalid_urls": invalid_url_rows,
        "self_links": self_link_rows,
        "missing_page_as": missing_page_as,
        "missing_anchor": missing_anchor,
    }


def _confirm_refdomains(
    db: Session,
    project: Project,
    snapshot: Snapshot,
    file_path: Path,
) -> Dict[str, Any]:
    rows_to_insert: List[ReferringDomain] = []
    total_rows = 0
    missing_domain_as = 0

    for chunk in pd.read_csv(file_path, chunksize=2000, dtype=str, keep_default_na=False):
        for row in chunk.to_dict(orient="records"):
            total_rows += 1
            raw_domain = _to_str(row.get("Domain"))
            if not raw_domain:
                continue
            norm_domain = extract_registrable_domain(raw_domain) or raw_domain.lower()
            das = _to_int(row.get("Domain ascore"))
            if das is None:
                missing_domain_as += 1
            rows_to_insert.append(
                ReferringDomain(
                    id=new_uuid(),
                    project_id=project.id,
                    snapshot_id=snapshot.id,
                    referring_domain=norm_domain,
                    domain_as=das,
                    backlink_count=_to_int(row.get("Backlinks")),
                    ip_address=_to_str(row.get("IP Address")),
                    country=_to_str(row.get("Country")),
                    first_seen=_to_date(row.get("First seen")),
                    last_seen=_to_date(row.get("Last seen")),
                )
            )

    if rows_to_insert:
        db.bulk_save_objects(rows_to_insert)

    return {
        "source_type": "semrush_refdomains",
        "total_rows": total_rows,
        "refdomains_inserted": len(rows_to_insert),
        "missing_domain_as": missing_domain_as,
    }


def _confirm_anchors(
    db: Session,
    project: Project,
    snapshot: Snapshot,
    file_path: Path,
) -> Dict[str, Any]:
    rows_to_insert: List[Anchor] = []
    total_rows = 0
    empty_anchors = 0

    for chunk in pd.read_csv(file_path, chunksize=2000, dtype=str, keep_default_na=False):
        for row in chunk.to_dict(orient="records"):
            total_rows += 1
            raw_anchor = _to_str(row.get("Anchor"))
            if raw_anchor is None:
                empty_anchors += 1
                continue
            norm_anchor = normalize_anchor(raw_anchor) or ""
            rows_to_insert.append(
                Anchor(
                    id=new_uuid(),
                    project_id=project.id,
                    snapshot_id=snapshot.id,
                    anchor_text=raw_anchor,
                    normalized_anchor=norm_anchor,
                    referring_domain_count=_to_int(row.get("Domains")),
                    backlink_count=_to_int(row.get("Backlinks")),
                    first_seen=_to_date(row.get("First seen")),
                    last_seen=_to_date(row.get("Last seen")),
                )
            )

    if rows_to_insert:
        db.bulk_save_objects(rows_to_insert)

    return {
        "source_type": "semrush_anchors",
        "total_rows": total_rows,
        "anchors_inserted": len(rows_to_insert),
        "empty_anchors": empty_anchors,
    }


def _confirm_pages(
    db: Session,
    project: Project,
    snapshot: Snapshot,
    file_path: Path,
) -> Dict[str, Any]:
    project_reg_domain = extract_registrable_domain(project.normalized_domain)
    rows_to_insert: List[IndexedPage] = []
    total_rows = 0
    target_role_count = 0
    external_role_count = 0
    invalid_role_count = 0

    for chunk in pd.read_csv(file_path, chunksize=5000, dtype=str, keep_default_na=False):
        for row in chunk.to_dict(orient="records"):
            total_rows += 1
            parsed = normalize_url(row.get("Source url"))
            if not parsed.is_valid:
                role = "invalid"
                invalid_role_count += 1
                norm_url = parsed.raw
            elif parsed.registrable_domain == project_reg_domain and project_reg_domain != "":
                role = "target_page"
                target_role_count += 1
                norm_url = parsed.normalized
            else:
                role = "external_source_page"
                external_role_count += 1
                norm_url = parsed.normalized

            rows_to_insert.append(
                IndexedPage(
                    id=new_uuid(),
                    project_id=project.id,
                    snapshot_id=snapshot.id,
                    reported_page_url=parsed.raw,
                    normalized_page_url=norm_url,
                    page_role=role,
                    page_title=_to_str(row.get("Source title")),
                    reported_http_status=_to_int(row.get("Response code")),
                    backlink_count=_to_int(row.get("Backlinks")),
                    domain_count=_to_int(row.get("Domains")),
                    external_links=_to_int(row.get("External links")),
                    internal_links=_to_int(row.get("Internal links")),
                    last_seen=_to_date(row.get("Last seen")),
                )
            )

    if rows_to_insert:
        db.bulk_save_objects(rows_to_insert)

    return {
        "source_type": "semrush_pages",
        "total_rows": total_rows,
        "pages_inserted": len(rows_to_insert),
        "page_roles": {
            "target_page": target_role_count,
            "external_source_page": external_role_count,
            "invalid": invalid_role_count,
        },
    }


def confirm_import_file(
    db: Session,
    project: Project,
    import_record: ImportRecord,
    file_path: Path,
    snapshot_id: Optional[str] = None,
    snapshot_label: Optional[str] = None,
    scope: str = "full",
) -> Tuple[Snapshot, Dict[str, Any]]:
    """Persist validated CSV rows into a Snapshot with full normalization & Data Quality Report."""
    if snapshot_id:
        snapshot = db.scalar(
            select(Snapshot).where(Snapshot.id == snapshot_id, Snapshot.project_id == project.id)
        )
        if snapshot is None:
            raise ValueError("Snapshot not found in project scope")
    else:
        snapshot = Snapshot(
            id=new_uuid(),
            project_id=project.id,
            import_id=import_record.id,
            label=snapshot_label or f"Import {import_record.source_type}",
            scope=scope,
            completeness="partial",
            captured_at=utc_now(),
        )
        db.add(snapshot)
        db.flush()

    handlers = {
        "semrush_backlinks": lambda: _confirm_backlinks(db, project, import_record, snapshot, file_path),
        "semrush_refdomains": lambda: _confirm_refdomains(db, project, snapshot, file_path),
        "semrush_anchors": lambda: _confirm_anchors(db, project, snapshot, file_path),
        "semrush_pages": lambda: _confirm_pages(db, project, snapshot, file_path),
    }

    handler = handlers.get(import_record.source_type)
    if handler is None:
        raise ValueError(f"Unsupported source_type: {import_record.source_type}")

    report = handler()
    import_record.status = "confirmed"
    import_record.confirmed_at = utc_now()
    db.commit()
    db.refresh(import_record)
    db.refresh(snapshot)
    return snapshot, report
