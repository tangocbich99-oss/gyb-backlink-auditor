from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import get_db
from app.exports.exporter import MASTER_SHEETS
from app.main import create_app
from app.models import Backlink, Base, Decision
from app.models.base import new_uuid


def _setup_client(tmp_path: Path):
    db_path = tmp_path / "phase7_exp.db"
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
    return TestClient(app), SessionLocal


def test_disavow_dedup_merge_draft_and_xlsx_formula_escape(tmp_path: Path) -> None:
    """Covers Test Cases 18, 19, 26, 30 + 13-sheet XLSX + formula injection escape."""
    client, SessionLocal = _setup_client(tmp_path)
    proj = client.post("/api/v1/projects", json={"name": "Export Test", "target_domain": "example.vn"}).json()
    pid = proj["id"]

    with SessionLocal() as db:
        # Two backlinks sharing same normalized_source_url -> must dedupe in disavow.txt (TC 18)
        b1 = Backlink(
            id=new_uuid(),
            project_id=pid,
            normalized_source_url="https://spam.xyz/page1",
            normalized_target_url="https://example.vn/a",
            source_domain="spam.xyz",
            target_domain="example.vn",
        )
        b2 = Backlink(
            id=new_uuid(),
            project_id=pid,
            normalized_source_url="https://spam.xyz/page1",
            normalized_target_url="https://example.vn/b",
            source_domain="spam.xyz",
            target_domain="example.vn",
        )
        # Keep link on same domain (mixed domain -> must NOT promote to domain:spam.xyz, TC 30)
        b3 = Backlink(
            id=new_uuid(),
            project_id=pid,
            normalized_source_url="https://spam.xyz/legit-article",
            normalized_target_url="https://example.vn/",
            source_domain="spam.xyz",
            target_domain="example.vn",
        )
        db.add_all([b1, b2, b3])
        db.flush()

        db.add_all([
            Decision(
                id=new_uuid(),
                project_id=pid,
                backlink_id=b1.id,
                primary_action="AUTO_DISAVOW",
                risk_status="AUTO_SPAM",
                quality_status="NOT_ASSESSED",
                evidence_status="SUFFICIENT",
                link_status="ACTIVE_REPORTED",
                protection_status="NOT_PROTECTED",
                reason="=CMD|'/C calc'!A0",  # Formula injection payload
            ),
            Decision(
                id=new_uuid(),
                project_id=pid,
                backlink_id=b2.id,
                primary_action="AUTO_DISAVOW",
                risk_status="AUTO_SPAM",
                quality_status="NOT_ASSESSED",
                evidence_status="SUFFICIENT",
                link_status="ACTIVE_REPORTED",
                protection_status="NOT_PROTECTED",
                reason="SP01",
            ),
            Decision(
                id=new_uuid(),
                project_id=pid,
                backlink_id=b3.id,
                primary_action="KEEP",
                risk_status="NO_SPAM_DETECTED",
                quality_status="NORMAL",
                evidence_status="SUFFICIENT",
                link_status="ACTIVE_VERIFIED",
                protection_status="NOT_PROTECTED",
                reason="Normal",
            ),
        ])
        db.commit()

    # 1) Disavow TXT (merge existing + draft mode since unconfirmed + dedup + no domain promotion)
    dis_res = client.post(
        "/api/v1/exports",
        json={
            "project_id": pid,
            "export_type": "disavow_txt",
            "existing_disavow_text": "domain:legacy-spam.com\n",
        },
    )
    assert dis_res.status_code == 201
    dis_meta = dis_res.json()["metadata_payload"]
    assert dis_meta["draft_additions_only"] is True
    assert dis_meta["existing_entries_count"] == 1
    assert dis_meta["new_unique_urls_count"] == 1

    dis_text = client.get(f"/api/v1/exports/{dis_res.json()['id']}/download").text
    assert "DRAFT_ADDITIONS_ONLY" in dis_text
    assert "domain:legacy-spam.com" in dis_text
    assert dis_text.count("https://spam.xyz/page1") == 1
    assert "domain:spam.xyz" not in dis_text

    # 2) Master XLSX (13 sheets + formula injection escaped)
    mx_res = client.post("/api/v1/exports", json={"project_id": pid, "export_type": "master_xlsx"})
    assert mx_res.status_code == 201
    wb = load_workbook(mx_res.json()["file_path"])
    assert wb.sheetnames == MASTER_SHEETS
    ws_inv = wb["Master Inventory"]
    reasons = [ws_inv.cell(row=r, column=8).value for r in range(2, ws_inv.max_row + 1)]
    assert any(isinstance(v, str) and v.startswith("'=CMD") for v in reasons)

    # 3) Recovery XLSX & Config JSON & Overview
    rx_res = client.post("/api/v1/exports", json={"project_id": pid, "export_type": "recovery_xlsx"})
    assert rx_res.status_code == 201
    cj_res = client.post("/api/v1/exports", json={"project_id": pid, "export_type": "config_json"})
    assert cj_res.status_code == 201
    cfg_data = json.loads(Path(cj_res.json()["file_path"]).read_text(encoding="utf-8"))
    assert len(cfg_data["configs"]) == 8

    ov_res = client.get(f"/api/v1/overview?project_id={pid}")
    assert ov_res.status_code == 200
    assert ov_res.json()["unique_backlinks"] == 3
