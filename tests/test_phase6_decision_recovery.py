from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import get_db
from app.engines.decision_engine import resolve_single_decision
from app.main import create_app
from app.models import (
    Backlink,
    BacklinkObservation,
    Base,
    CrawlerResult,
    Decision,
    DecisionHistory,
    QualityAssessment,
    RecoveryOpportunity,
    SpamAssessment,
)
from app.models.base import new_uuid, utc_now


def _setup_client(tmp_path: Path):
    db_path = tmp_path / "phase6_dec.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    settings.config_dir = ROOT_DIR / "config"
    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), SessionLocal


def test_deterministic_decision_precedence() -> None:
    """Covers Test Cases 07, 08, 09, 20, 21, 22, 29."""
    # Self link -> EXCLUDE (TC 20)
    act, _, _ = resolve_single_decision(
        is_self_link=True,
        is_valid_source=True,
        protection_status="NOT_PROTECTED",
        risk_status="NO_SPAM_DETECTED",
        is_auto_spam=False,
        quality_status="HIGH_VALUE",
        link_status="ACTIVE_VERIFIED",
        evidence_status="SUFFICIENT",
    )
    assert act == "EXCLUDE"

    # Protected + Auto Spam -> MANUAL_REVIEW (TC 29)
    act, _, _ = resolve_single_decision(
        is_self_link=False,
        is_valid_source=True,
        protection_status="WHITELISTED",
        risk_status="AUTO_SPAM_PROTECTED_CONFLICT",
        is_auto_spam=False,
        quality_status="NOT_ASSESSED",
        link_status="ACTIVE_REPORTED",
        evidence_status="SUFFICIENT",
    )
    assert act == "MANUAL_REVIEW"

    # High Value + High Risk -> MANUAL_REVIEW (TC 21)
    act, _, _ = resolve_single_decision(
        is_self_link=False,
        is_valid_source=True,
        protection_status="NOT_PROTECTED",
        risk_status="HIGH_RISK",
        is_auto_spam=False,
        quality_status="HIGH_VALUE",
        link_status="ACTIVE_VERIFIED",
        evidence_status="SUFFICIENT",
    )
    assert act == "MANUAL_REVIEW"

    # High Value + Active Verified + No Risk -> PROTECT (TC 07)
    act, _, _ = resolve_single_decision(
        is_self_link=False,
        is_valid_source=True,
        protection_status="NOT_PROTECTED",
        risk_status="NO_SPAM_DETECTED",
        is_auto_spam=False,
        quality_status="HIGH_VALUE",
        link_status="ACTIVE_VERIFIED",
        evidence_status="SUFFICIENT",
    )
    assert act == "PROTECT"

    # Unequal snapshot scope -> MONITOR, not removed (TC 22)
    act, _, _ = resolve_single_decision(
        is_self_link=False,
        is_valid_source=True,
        protection_status="NOT_PROTECTED",
        risk_status="NO_SPAM_DETECTED",
        is_auto_spam=False,
        quality_status="HIGH_VALUE",
        link_status="MISSING_FROM_SNAPSHOT",
        evidence_status="INSUFFICIENT",
    )
    assert act == "MONITOR"


def test_decision_recovery_override_and_recrawl_verified(tmp_path: Path) -> None:
    """Covers Test Cases 08, 09, 10, 23, 24, 25."""
    client, SessionLocal = _setup_client(tmp_path)
    proj = client.post("/api/v1/projects", json={"name": "Dec Test", "target_domain": "example.vn"}).json()
    pid = proj["id"]

    with SessionLocal() as db:
        # 1) High value + REMOVED_VERIFIED -> RECOVER_OUTREACH + RecoveryOpportunity (PENDING priority)
        b_outreach = Backlink(
            id=new_uuid(),
            project_id=pid,
            normalized_source_url="https://news.org/removed",
            normalized_target_url="https://example.vn/",
            source_domain="news.org",
            target_domain="example.vn",
        )
        # 2) High value + SEMrush Lost but Live Crawler ACTIVE_VERIFIED -> PROTECT, NO recovery (TC 10)
        b_live = Backlink(
            id=new_uuid(),
            project_id=pid,
            normalized_source_url="https://blog.org/still-live",
            normalized_target_url="https://example.vn/",
            source_domain="blog.org",
            target_domain="example.vn",
        )
        db.add_all([b_outreach, b_live])
        db.flush()

        db.add_all([
            SpamAssessment(
                id=new_uuid(),
                project_id=pid,
                backlink_id=b_outreach.id,
                risk_status="NO_SPAM_DETECTED",
                is_auto_spam=False,
                is_dry_run=True,
            ),
            SpamAssessment(
                id=new_uuid(),
                project_id=pid,
                backlink_id=b_live.id,
                risk_status="NO_SPAM_DETECTED",
                is_auto_spam=False,
                is_dry_run=True,
            ),
            QualityAssessment(
                id=new_uuid(),
                project_id=pid,
                backlink_id=b_outreach.id,
                screening_label="HIGH",
                final_quality_tier="HIGH_VALUE",
                final_score=85.0,
            ),
            QualityAssessment(
                id=new_uuid(),
                project_id=pid,
                backlink_id=b_live.id,
                screening_label="HIGH",
                final_quality_tier="HIGH_VALUE",
                final_score=88.0,
            ),
            CrawlerResult(
                id=new_uuid(),
                project_id=pid,
                fetch_url="https://news.org/removed",
                crawl_level="quick",
                crawler_version="1.0.0",
                http_status=200,
                link_found=False,
                extracted_data={"live_status": "REMOVED_VERIFIED"},
                fetched_at=utc_now(),
            ),
            CrawlerResult(
                id=new_uuid(),
                project_id=pid,
                fetch_url="https://blog.org/still-live",
                crawl_level="quick",
                crawler_version="1.0.0",
                http_status=200,
                link_found=True,
                extracted_data={"live_status": "ACTIVE_VERIFIED"},
                fetched_at=utc_now(),
            ),
        ])
        db.commit()

    dec_res = client.post(f"/api/v1/audits/decision-dry-run?project_id={pid}")
    assert dec_res.status_code == 200
    summary = dec_res.json()
    assert summary["action_counts"]["RECOVER_OUTREACH"] == 1
    assert summary["action_counts"]["PROTECT"] == 1
    assert summary["recovery_opportunities_created"] == 1

    rec_list = client.get(f"/api/v1/recovery?project_id={pid}").json()
    assert len(rec_list) == 1
    assert rec_list[0]["recovery_type"] == "outreach"
    assert rec_list[0]["priority_tier"] == "PENDING"  # rubrics are null (TC 24)

    # Override b_live and verify decision_history (TC 23)
    ov_res = client.post(
        f"/api/v1/backlinks/{b_live.id}/override?project_id={pid}",
        json={"actor": "lead_seo", "reason": "Confirmed strategic partner", "after_action": "KEEP"},
    )
    assert ov_res.status_code == 201
    assert ov_res.json()["before_action"] == "PROTECT"
    assert ov_res.json()["after_action"] == "KEEP"

    with SessionLocal() as db:
        hist = db.scalars(select(DecisionHistory).where(DecisionHistory.backlink_id == b_live.id)).all()
        assert len(hist) == 1
        assert hist[0].previous_action == "PROTECT"
        assert hist[0].new_action == "KEEP"

        # Simulate recrawl finding b_outreach restored -> RECOVERED_VERIFIED (TC 25)
        cr = db.scalar(select(CrawlerResult).where(CrawlerResult.fetch_url == "https://news.org/removed"))
        cr.link_found = True
        cr.extracted_data = {"live_status": "ACTIVE_VERIFIED"}
        db.commit()

    client.post(f"/api/v1/audits/decision-dry-run?project_id={pid}")
    rec_after = client.get(f"/api/v1/recovery?project_id={pid}").json()
    assert rec_after[0]["verification_status"] == "RECOVERED_VERIFIED"
