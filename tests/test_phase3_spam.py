from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import get_db
from app.main import create_app
from app.models import Backlink, BacklinkObservation, Base, ReferringDomain, Snapshot
from app.models.base import new_uuid, utc_now


def _setup_client(tmp_path: Path):
    db_path = tmp_path / "phase3_spam.db"
    test_engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    settings.storage_dir = tmp_path / "storage"
    settings.config_dir = ROOT_DIR / "config"

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), TestingSessionLocal


def test_spam_rules_protection_and_null_safety(tmp_path: Path) -> None:
    """Covers Test Cases 01, 02, 03, 04, 05, 14, 29 from 10_TEST_PLAN.md."""
    client, SessionLocal = _setup_client(tmp_path)
    proj = client.post("/api/v1/projects", json={"name": "Spam Test", "target_domain": "example.vn"}).json()
    pid = proj["id"]

    with SessionLocal() as db:
        snap = Snapshot(id=new_uuid(), project_id=pid, label="s1", scope="full", captured_at=utc_now())
        db.add(snap)
        db.flush()

        # 1) Hard spam (SP01): page_as=2, signature + telegram contact, lost=True -> still AUTO_SPAM
        bl_spam = Backlink(
            id=new_uuid(),
            project_id=pid,
            normalized_source_url="https://spammer.xyz/p1",
            normalized_target_url="https://example.vn/",
            source_domain="spammer.xyz",
            target_domain="example.vn",
            latest_snapshot_id=snap.id,
        )
        # 2) Protected spam: same spam signal but whitelisted domain -> protected conflict (MANUAL_REVIEW)
        bl_protected = Backlink(
            id=new_uuid(),
            project_id=pid,
            normalized_source_url="https://trusted-partner.com/p2",
            normalized_target_url="https://example.vn/",
            source_domain="trusted-partner.com",
            target_domain="example.vn",
            latest_snapshot_id=snap.id,
        )
        # 3) Test Case 05: AS=0 alone without spam ad/signature -> NO_SPAM_DETECTED
        bl_as0 = Backlink(
            id=new_uuid(),
            project_id=pid,
            normalized_source_url="https://smallblog.net/post",
            normalized_target_url="https://example.vn/",
            source_domain="smallblog.net",
            target_domain="example.vn",
            latest_snapshot_id=snap.id,
        )
        # 4) Test Case 14: page_as=NULL -> missing required = NO_MATCH even if text looks suspicious
        bl_null = Backlink(
            id=new_uuid(),
            project_id=pid,
            normalized_source_url="https://unknown-as.net/post",
            normalized_target_url="https://example.vn/",
            source_domain="unknown-as.net",
            target_domain="example.vn",
            latest_snapshot_id=snap.id,
        )
        db.add_all([bl_spam, bl_protected, bl_as0, bl_null])
        db.flush()

        db.add_all([
            BacklinkObservation(
                id=new_uuid(),
                project_id=pid,
                backlink_id=bl_spam.id,
                snapshot_id=snap.id,
                raw_source_url=bl_spam.normalized_source_url,
                raw_target_url=bl_spam.normalized_target_url,
                anchor_text="telegram @seo_anomaly - black hat seo backlinks",
                normalized_anchor="telegram @seo_anomaly - black hat seo backlinks",
                page_as=2,
                is_lost=True,
            ),
            BacklinkObservation(
                id=new_uuid(),
                project_id=pid,
                backlink_id=bl_protected.id,
                snapshot_id=snap.id,
                raw_source_url=bl_protected.normalized_source_url,
                raw_target_url=bl_protected.normalized_target_url,
                anchor_text="telegram @seo_anomaly - black hat seo backlinks",
                normalized_anchor="telegram @seo_anomaly - black hat seo backlinks",
                page_as=2,
                is_lost=False,
            ),
            BacklinkObservation(
                id=new_uuid(),
                project_id=pid,
                backlink_id=bl_as0.id,
                snapshot_id=snap.id,
                raw_source_url=bl_as0.normalized_source_url,
                raw_target_url=bl_as0.normalized_target_url,
                anchor_text="example.vn",
                normalized_anchor="example.vn",
                page_as=0,
                is_lost=False,
            ),
            BacklinkObservation(
                id=new_uuid(),
                project_id=pid,
                backlink_id=bl_null.id,
                snapshot_id=snap.id,
                raw_source_url=bl_null.normalized_source_url,
                raw_target_url=bl_null.normalized_target_url,
                anchor_text="telegram @seo_anomaly - black hat seo backlinks",
                normalized_anchor="telegram @seo_anomaly - black hat seo backlinks",
                page_as=None,
                is_lost=False,
            ),
        ])
        db.commit()

    wl_res = client.post(
        "/api/v1/whitelist",
        json={"project_id": pid, "entry_type": "domain", "value": "trusted-partner.com", "reason": "Partner"},
    )
    assert wl_res.status_code == 201

    dry_res = client.post(f"/api/v1/audits/spam-dry-run?project_id={pid}")
    assert dry_res.status_code == 200
    summary = dry_res.json()

    assert summary["is_dry_run"] is True
    assert summary["production_enabled"] is False
    assert summary["crawl_skipped_for_auto_spam"] is True
    assert summary["ai_skipped_for_auto_spam"] is True
    assert summary["total_backlinks_evaluated"] == 4
    assert summary["auto_spam_count"] == 1
    assert summary["lost_auto_spam_count"] == 1
    assert summary["protected_conflict_count"] == 1
    assert summary["no_match_count"] == 2


def test_sample_data_spam_benchmark(tmp_path: Path) -> None:
    """Run dry-run Spam Rule Engine on real sample_data and record recalculated metrics."""
    client, _ = _setup_client(tmp_path)
    proj = client.post(
        "/api/v1/projects",
        json={"name": "Hoang Long Benchmark", "target_domain": "hoanglongcomputer.vn"},
    ).json()
    pid = proj["id"]

    sample_dir = ROOT_DIR / "sample_data"
    for source_type, filename in [
        ("semrush_refdomains", "hoanglongcomputer.vn-backlinks_refdomains.csv"),
        ("semrush_backlinks", "hoanglongcomputer.vn-backlinks.csv"),
    ]:
        with (sample_dir / filename).open("rb") as f:
            up = client.post(
                "/api/v1/imports",
                data={"project_id": pid, "source_type": source_type},
                files={"file": (filename, f, "text/csv")},
            )
            assert up.status_code == 201
            conf = client.post(f"/api/v1/imports/{up.json()['id']}/confirm", json={})
            assert conf.status_code == 200

    res = client.post(f"/api/v1/audits/spam-dry-run?project_id={pid}")
    assert res.status_code == 200
    summary = res.json()
    print("\n[Phase 3 Benchmark Summary]", summary)

    assert summary["is_dry_run"] is True
    assert summary["total_backlinks_evaluated"] > 15000
    assert summary["auto_spam_unique_urls"] > 0
    assert summary["auto_spam_unique_domains"] > 0
