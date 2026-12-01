from __future__ import annotations

import json
import sys
import time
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
from app.models import Backlink, BacklinkObservation, Base, Snapshot
from app.models.base import new_uuid, utc_now
from app.services.normalization import normalize_anchor, normalize_url


def _setup_client(tmp_path: Path):
    db_path = tmp_path / "phase8_release.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    settings.storage_dir = tmp_path / "storage"
    settings.config_dir = ROOT_DIR / "config"
    settings.ai_api_key = "sk-test-secret-do-not-leak"

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), SessionLocal


def test_project_isolation_idempotency_and_no_secret_leak(tmp_path: Path) -> None:
    """Verify project scope isolation, idempotent dry-run re-evaluation, and zero secret exposure."""
    client, SessionLocal = _setup_client(tmp_path)

    proj_a = client.post("/api/v1/projects", json={"name": "Proj A", "target_domain": "alpha.vn"}).json()
    proj_b = client.post("/api/v1/projects", json={"name": "Proj B", "target_domain": "beta.vn"}).json()

    with SessionLocal() as db:
        snap_a = Snapshot(id=new_uuid(), project_id=proj_a["id"], label="sA", scope="full", captured_at=utc_now())
        snap_b = Snapshot(id=new_uuid(), project_id=proj_b["id"], label="sB", scope="full", captured_at=utc_now())
        db.add_all([snap_a, snap_b])
        db.flush()

        bl_a = Backlink(
            id=new_uuid(),
            project_id=proj_a["id"],
            normalized_source_url="https://src-a.com/1",
            normalized_target_url="https://alpha.vn/",
            source_domain="src-a.com",
            target_domain="alpha.vn",
            latest_snapshot_id=snap_a.id,
        )
        bl_b = Backlink(
            id=new_uuid(),
            project_id=proj_b["id"],
            normalized_source_url="https://src-b.com/1",
            normalized_target_url="https://beta.vn/",
            source_domain="src-b.com",
            target_domain="beta.vn",
            latest_snapshot_id=snap_b.id,
        )
        db.add_all([bl_a, bl_b])
        db.flush()
        db.add_all([
            BacklinkObservation(
                id=new_uuid(),
                project_id=proj_a["id"],
                backlink_id=bl_a.id,
                snapshot_id=snap_a.id,
                raw_source_url=bl_a.normalized_source_url,
                raw_target_url=bl_a.normalized_target_url,
                page_as=10,
            ),
            BacklinkObservation(
                id=new_uuid(),
                project_id=proj_b["id"],
                backlink_id=bl_b.id,
                snapshot_id=snap_b.id,
                raw_source_url=bl_b.normalized_source_url,
                raw_target_url=bl_b.normalized_target_url,
                page_as=10,
            ),
        ])
        db.commit()

    # Isolation check on backlinks, overview, and cross-project override
    bl_a_res = client.get(f"/api/v1/backlinks?project_id={proj_a['id']}").json()
    assert bl_a_res["total"] == 1
    assert bl_a_res["items"][0]["source_domain"] == "src-a.com"

    ov_b = client.get(f"/api/v1/overview?project_id={proj_b['id']}").json()
    assert ov_b["unique_backlinks"] == 1

    # Cross-project override must return 404
    cross_ov = client.post(
        f"/api/v1/backlinks/{bl_a_res['items'][0]['id']}/override?project_id={proj_b['id']}",
        json={"actor": "attacker", "reason": "cross-tenant", "after_action": "EXCLUDE"},
    )
    assert cross_ov.status_code == 404

    # Idempotency: running spam + decision dry-run twice yields identical counts
    s1 = client.post(f"/api/v1/audits/spam-dry-run?project_id={proj_a['id']}").json()
    s2 = client.post(f"/api/v1/audits/spam-dry-run?project_id={proj_a['id']}").json()
    assert s1["total_backlinks_evaluated"] == s2["total_backlinks_evaluated"] == 1

    d1 = client.post(f"/api/v1/audits/decision-dry-run?project_id={proj_a['id']}").json()
    d2 = client.post(f"/api/v1/audits/decision-dry-run?project_id={proj_a['id']}").json()
    assert d1["action_counts"] == d2["action_counts"]

    # No secret exposure in /rules or Audit Configuration.json export
    rules_text = json.dumps(client.get("/api/v1/rules").json())
    assert "sk-test-secret-do-not-leak" not in rules_text

    exp = client.post(
        "/api/v1/exports",
        json={"project_id": proj_a["id"], "export_type": "config_json"},
    ).json()
    cfg_text = Path(exp["file_path"]).read_text(encoding="utf-8")
    assert "sk-test-secret-do-not-leak" not in cfg_text


def test_100k_records_normalization_benchmark() -> None:
    """Measure normalization throughput on 100,000 synthetic URL + anchor records (no SLA asserted)."""
    t0 = time.perf_counter()
    for i in range(100_000):
        u = normalize_url(f"https://sub{i % 500}.example.com/Path/{i}?ref=1#frag")
        a = normalize_anchor(f"  Anchor Text {i % 200}  ")
        assert u.is_valid and a is not None
    elapsed = time.perf_counter() - t0
    print(f"\n[Phase 8 Benchmark] 100,000 URL+Anchor normalizations completed in {elapsed:.2f}s")
    assert elapsed > 0
