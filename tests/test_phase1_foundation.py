from __future__ import annotations

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.config_loader import EXPECTED_CONFIG_FILES, load_all_configs
from app.core.database import get_db
from app.main import create_app
from app.models import Base


EXPECTED_TABLES = {
    "projects",
    "project_contexts",
    "project_settings",
    "imports",
    "snapshots",
    "backlinks",
    "backlink_observations",
    "referring_domains",
    "anchors",
    "indexed_pages",
    "spam_assessments",
    "quality_assessments",
    "crawler_results",
    "ai_assessments",
    "evidence",
    "rule_versions",
    "decisions",
    "decision_history",
    "recovery_opportunities",
    "recovery_tasks",
    "whitelist",
    "overrides",
    "disavow_entries",
    "exports",
    "audit_jobs",
    "usage_logs",
}


def test_load_all_configs_draft_state() -> None:
    configs = load_all_configs(ROOT_DIR / "config")
    assert set(configs.keys()) == set(EXPECTED_CONFIG_FILES)
    for name, cfg in configs.items():
        assert cfg.production_enabled is False, f"{name} must remain disabled in draft mode"
        assert cfg.version == "1.0-draft"


def test_schema_contains_all_26_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "schema_test.db"
    test_engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=test_engine)

    inspector = inspect(test_engine)
    created_tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(created_tables)
    assert len(EXPECTED_TABLES) == 26


def test_api_health_projects_and_rules(tmp_path: Path) -> None:
    db_path = tmp_path / "api_test.db"
    test_engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    os.environ["CONFIG_DIR"] = str(ROOT_DIR / "config")
    settings.config_dir = ROOT_DIR / "config"

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    health_res = client.get("/api/v1/health")
    assert health_res.status_code == 200
    health_data = health_res.json()
    assert health_data["status"] == "ok"
    assert health_data["configs_loaded"] == 8
    assert health_data["production_rules_enabled"] is False

    create_res = client.post(
        "/api/v1/projects",
        json={"name": "Hoang Long Computer", "target_domain": "https://hoanglongcomputer.vn/"},
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["normalized_domain"] == "hoanglongcomputer.vn"

    list_res = client.get("/api/v1/projects?page=1&page_size=20")
    assert list_res.status_code == 200
    listed = list_res.json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == created["id"]

    patch_res = client.patch(
        f"/api/v1/projects/{created['id']}",
        json={"name": "Hoang Long SEO", "context": {"industry": "PC & Gaming Gear"}},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "Hoang Long SEO"
    assert patch_res.json()["context"]["industry"] == "PC & Gaming Gear"

    rules_res = client.get("/api/v1/rules")
    assert rules_res.status_code == 200
    assert len(rules_res.json()) == 8
