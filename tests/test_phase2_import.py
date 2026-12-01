from __future__ import annotations

import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import get_db
from app.main import create_app
from app.models import Anchor, Backlink, BacklinkObservation, Base, IndexedPage, ReferringDomain
from app.services.normalization import extract_registrable_domain, normalize_anchor, normalize_url


def test_normalization_rules() -> None:
    # Host lowercase, preserve path case & query & scheme, strip fragment only for fetch_url
    res = normalize_url("HTTPS://Sub.Example.COM/Path/Case?Key=Val#sec1")
    assert res.is_valid is True
    assert res.host == "sub.example.com"
    assert res.registrable_domain == "example.com"
    assert res.normalized == "https://sub.example.com/Path/Case?Key=Val#sec1"
    assert res.fetch_url == "https://sub.example.com/Path/Case?Key=Val"

    # PSL multi-part suffix (.com.vn)
    assert extract_registrable_domain("news.baoangiang.com.vn") == "baoangiang.com.vn"
    assert extract_registrable_domain("hoanglongcomputer.vn") == "hoanglongcomputer.vn"

    # Anchor NFKC + casefold + whitespace; NULL preserved
    assert normalize_anchor("  ＰＣ   Gaming\tPro ") == "pc gaming pro"
    assert normalize_anchor(None) is None
    assert normalize_anchor("   ") is None


def test_import_four_sample_csvs_and_benchmark(tmp_path: Path) -> None:
    db_path = tmp_path / "phase2_import.db"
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
    client = TestClient(app)

    proj_res = client.post(
        "/api/v1/projects",
        json={"name": "Hoang Long Sample", "target_domain": "hoanglongcomputer.vn"},
    )
    assert proj_res.status_code == 201
    project_id = proj_res.json()["id"]

    sample_dir = ROOT_DIR / "sample_data"
    files_to_import = [
        ("semrush_backlinks", sample_dir / "hoanglongcomputer.vn-backlinks.csv", 16314),
        ("semrush_anchors", sample_dir / "hoanglongcomputer.vn-backlinks_anchors.csv", 8445),
        ("semrush_pages", sample_dir / "hoanglongcomputer.vn-backlinks_pages.csv", 30000),
        ("semrush_refdomains", sample_dir / "hoanglongcomputer.vn-backlinks_refdomains.csv", 1395),
    ]

    t0 = time.perf_counter()
    reports = {}
    for source_type, csv_path, expected_rows in files_to_import:
        with csv_path.open("rb") as f:
            up_res = client.post(
                "/api/v1/imports",
                data={"project_id": project_id, "source_type": source_type},
                files={"file": (csv_path.name, f, "text/csv")},
            )
        assert up_res.status_code == 201
        up_data = up_res.json()
        assert up_data["status"] == "validated"
        assert up_data["row_count"] == expected_rows

        conf_res = client.post(
            f"/api/v1/imports/{up_data['id']}/confirm",
            json={"snapshot_label": f"Sample {source_type}"},
        )
        assert conf_res.status_code == 200
        reports[source_type] = conf_res.json()["data_quality_report"]

    elapsed = time.perf_counter() - t0
    assert elapsed < 30.0

    with TestingSessionLocal() as db:
        obs_count = db.scalar(select(func.count()).select_from(BacklinkObservation))
        bl_count = db.scalar(select(func.count()).select_from(Backlink))
        anchor_count = db.scalar(select(func.count()).select_from(Anchor))
        page_count = db.scalar(select(func.count()).select_from(IndexedPage))
        ref_count = db.scalar(select(func.count()).select_from(ReferringDomain))

        assert obs_count == 16314
        assert bl_count is not None and bl_count <= 16314
        assert anchor_count == 8445
        assert page_count == 30000
        assert ref_count == 1395

    assert reports["semrush_pages"]["page_roles"]["target_page"] == 30000
    assert reports["semrush_pages"]["page_roles"]["external_source_page"] == 0
    assert reports["semrush_pages"]["page_roles"]["invalid"] == 0
