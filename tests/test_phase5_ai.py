from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.engines.ai_engine import assess_backlink_with_ai
from app.integrations.ai_adapter import AIProviderConfig, UnifiedAIAdapter
from app.models import Backlink, Base, Project, ProjectSetting, SpamAssessment
from app.models.base import new_uuid


def _create_db(tmp_path: Path):
    db_path = tmp_path / "phase5_ai.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    return SessionLocal


def test_ai_unconfigured_provider_and_auto_spam_skip(tmp_path: Path) -> None:
    """Covers Test Case 03 (Auto Spam skips AI) and BLOCKED provider selection."""
    SessionLocal = _create_db(tmp_path)
    with SessionLocal() as db:
        proj = Project(id=new_uuid(), name="Test", target_domain="example.vn", normalized_domain="example.vn")
        db.add(proj)
        db.flush()

        b_spam = Backlink(
            id=new_uuid(),
            project_id=proj.id,
            normalized_source_url="https://spam.xyz/1",
            normalized_target_url="https://example.vn/",
            source_domain="spam.xyz",
            target_domain="example.vn",
        )
        b_clean = Backlink(
            id=new_uuid(),
            project_id=proj.id,
            normalized_source_url="https://clean.org/1",
            normalized_target_url="https://example.vn/",
            source_domain="clean.org",
            target_domain="example.vn",
        )
        db.add_all([b_spam, b_clean])
        db.flush()
        db.add(
            SpamAssessment(
                id=new_uuid(),
                project_id=proj.id,
                backlink_id=b_spam.id,
                risk_status="AUTO_SPAM",
                is_auto_spam=True,
                is_dry_run=True,
            )
        )
        db.commit()

        r_spam = assess_backlink_with_ai(db, proj, b_spam)
        assert r_spam.assessment_status == "SKIPPED_AUTO_SPAM"

        r_unconf = assess_backlink_with_ai(db, proj, b_clean)
        assert r_unconf.assessment_status == "PENDING_PROVIDER_SELECTION"


def test_ai_invalid_json_retry_evidence_ref_and_budget(tmp_path: Path) -> None:
    """Covers Test Cases 12 (invalid JSON retry once -> PENDING), 13 (budget exhausted), 28 (invalid evidence_ref)."""
    SessionLocal = _create_db(tmp_path)

    # 1) Invalid JSON retries once then PENDING
    calls = {"n": 0}

    def bad_json_handler(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"raw_text": "{not valid json"})

    bad_adapter = UnifiedAIAdapter(
        AIProviderConfig(provider="test-prov", model="test-model", api_key="test-key"),
        transport=httpx.MockTransport(bad_json_handler),
    )

    with SessionLocal() as db:
        proj = Project(id=new_uuid(), name="Test", target_domain="example.vn", normalized_domain="example.vn")
        db.add(proj)
        db.flush()
        db.add(ProjectSetting(id=new_uuid(), project_id=proj.id, ai_budget_limit_usd=0.05))
        bl = Backlink(
            id=new_uuid(),
            project_id=proj.id,
            normalized_source_url="https://blog.org/1",
            normalized_target_url="https://example.vn/",
            source_domain="blog.org",
            target_domain="example.vn",
        )
        db.add(bl)
        db.commit()

        res_bad = assess_backlink_with_ai(db, proj, bl, evidence_ids=["ev-1"], estimated_cost_usd=0.02, adapter_override=bad_adapter)
        assert res_bad.assessment_status == "PENDING"
        assert calls["n"] == 2  # initial + 1 retry

        # 2) Invalid evidence_ref or final_action rejected
        def bad_ref_handler(_req: httpx.Request) -> httpx.Response:
            payload = {
                "assessment_id": "a1",
                "rubric_version": "1.0-draft",
                "criteria": [
                    {
                        "criterion_id": "relevance",
                        "score": 75,
                        "confidence": 0.8,
                        "evidence_refs": ["ev-FAKE"],
                        "reasoning": "Industry match",
                        "missing_evidence": [],
                    }
                ],
                "risk_signals": [],
                "missing_evidence": [],
                "assessment_status": "COMPLETED",
            }
            return httpx.Response(200, json={"raw_text": json.dumps(payload)})

        bad_ref_adapter = UnifiedAIAdapter(
            AIProviderConfig(provider="test-prov", model="test-model", api_key="test-key"),
            transport=httpx.MockTransport(bad_ref_handler),
        )
        res_ref = assess_backlink_with_ai(db, proj, bl, evidence_ids=["ev-1"], estimated_cost_usd=0.02, adapter_override=bad_ref_adapter)
        assert res_ref.assessment_status == "PENDING"

        # 3) Budget exhausted (0.02 + 0.02 = 0.04 used, next 0.02 > 0.05 limit)
        res_budget = assess_backlink_with_ai(db, proj, bl, evidence_ids=["ev-1"], estimated_cost_usd=0.02, adapter_override=bad_ref_adapter)
        assert res_budget.assessment_status == "PENDING_BUDGET_EXHAUSTED"


def test_ai_valid_response_and_cache_reuse(tmp_path: Path) -> None:
    SessionLocal = _create_db(tmp_path)
    calls = {"n": 0}

    def ok_handler(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        payload = {
            "assessment_id": "a-ok",
            "rubric_version": "1.0-draft",
            "criteria": [
                {
                    "criterion_id": "relevance",
                    "score": 100,
                    "confidence": 0.9,
                    "evidence_refs": ["ev-1"],
                    "reasoning": "Direct product match",
                    "missing_evidence": [],
                },
                {
                    "criterion_id": "context",
                    "score": 75,
                    "confidence": 0.85,
                    "evidence_refs": ["ev-1"],
                    "reasoning": "Natural editorial mention",
                    "missing_evidence": [],
                },
            ],
            "risk_signals": [],
            "missing_evidence": [],
            "assessment_status": "COMPLETED",
        }
        return httpx.Response(200, json={"raw_text": json.dumps(payload)})

    ok_adapter = UnifiedAIAdapter(
        AIProviderConfig(provider="test-prov", model="test-model", api_key="test-key"),
        transport=httpx.MockTransport(ok_handler),
    )

    with SessionLocal() as db:
        proj = Project(id=new_uuid(), name="Test", target_domain="example.vn", normalized_domain="example.vn")
        db.add(proj)
        db.flush()
        bl = Backlink(
            id=new_uuid(),
            project_id=proj.id,
            normalized_source_url="https://tech.org/review",
            normalized_target_url="https://example.vn/",
            source_domain="tech.org",
            target_domain="example.vn",
        )
        db.add(bl)
        db.commit()

        r1 = assess_backlink_with_ai(db, proj, bl, evidence_ids=["ev-1"], adapter_override=ok_adapter)
        assert r1.assessment_status == "COMPLETED"
        assert calls["n"] == 1

        r2 = assess_backlink_with_ai(db, proj, bl, evidence_ids=["ev-1"], adapter_override=ok_adapter)
        assert r2.id == r1.id
        assert calls["n"] == 1
