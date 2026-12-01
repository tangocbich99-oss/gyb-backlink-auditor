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
from app.models import Base


def test_batch_confirm_and_one_click_run_all_dry_run(tmp_path: Path) -> None:
    db_path = tmp_path / "ux_batch.db"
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
    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    proj = client.post(
        "/api/v1/projects",
        json={"name": "Batch UX", "target_domain": "hoanglongcomputer.vn"},
    ).json()
    pid = proj["id"]

    sample_dir = ROOT_DIR / "sample_data"
    import_ids = []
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
            import_ids.append(up.json()["id"])

    # Overview shows 2 pending_imports_count before batch confirm
    ov_before = client.get(f"/api/v1/overview?project_id={pid}").json()
    assert ov_before["pending_imports_count"] == 2
    assert ov_before["unique_backlinks"] == 0

    batch_res = client.post(
        "/api/v1/imports/batch-confirm",
        json={"project_id": pid, "import_ids": import_ids, "snapshot_label": "Batch Test"},
    )
    assert batch_res.status_code == 200
    assert batch_res.json()["confirmed_count"] == 2

    # 1-Click Full Audit Dry-run
    run_all = client.post(f"/api/v1/audits/run-all-dry-run?project_id={pid}")
    assert run_all.status_code == 200
    data = run_all.json()
    assert data["spam"]["auto_spam_count"] > 0
    assert data["decision"]["total_evaluated"] > 15000

    # Enriched Backlinks Workbench
    bl_res = client.get(f"/api/v1/backlinks?project_id={pid}&primary_action=AUTO_DISAVOW&page=1&page_size=5")
    assert bl_res.status_code == 200
    first_item = bl_res.json()["items"][0]
    assert "anchor_text" in first_item
    assert "page_as" in first_item
    assert "matched_rules" in first_item
    assert first_item["decision"]["primary_action"] == "AUTO_DISAVOW"
