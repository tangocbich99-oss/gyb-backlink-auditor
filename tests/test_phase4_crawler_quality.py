from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.engines.crawler_engine import crawl_url_with_cache
from app.engines.crawler_ssrf import SSRFBlockedError, validate_url_ssrf
from app.engines.quality_engine import compute_quality_metrics, select_crawl_candidates
from app.models import Backlink, Base, Project, SpamAssessment
from app.models.base import new_uuid


def _public_resolver(_hostname: str):
    return ["93.184.216.34"]


def test_ssrf_blocks_private_loopback_metadata_and_redirects(tmp_path: Path) -> None:
    # Literal private/loopback/metadata/scheme checks
    for unsafe_url in [
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://[::1]/",
        "file:///etc/passwd",
        "http://localhost:8000/",
    ]:
        with pytest.raises(SSRFBlockedError):
            validate_url_ssrf(unsafe_url)

    # DNS resolving to private IP
    with pytest.raises(SSRFBlockedError):
        validate_url_ssrf("https://evil.example.com/", resolver=lambda _: ["192.168.1.10"])

    # Redirect hop to metadata IP must be blocked by crawler
    db_path = tmp_path / "ssrf_redirect.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

    with SessionLocal() as db:
        proj = Project(id=new_uuid(), name="Test", target_domain="example.vn", normalized_domain="example.vn")
        db.add(proj)
        db.commit()

        res = crawl_url_with_cache(
            db=db,
            project_id=proj.id,
            raw_url="https://public.example.com/start",
            target_domain="example.vn",
            transport=httpx.MockTransport(handler),
            dns_resolver=_public_resolver,
        )
        assert res.error_code == "SSRF_BLOCKED"
        assert res.link_found is None


def test_quick_content_cache_and_403_semantics(tmp_path: Path) -> None:
    """Covers Test Cases 11, 15, 16 from 10_TEST_PLAN.md."""
    db_path = tmp_path / "crawler_cache.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    calls = {"count": 0}
    html_body = """
    <html>
      <head>
        <title>Hardware Review</title>
        <link rel="canonical" href="https://partner.example.com/review" />
        <meta name="robots" content="index,follow" />
      </head>
      <body>
        <article>
          <h1>Top Gaming PC</h1>
          <p>Check out <a href="https://example.vn/pc-gaming" rel="nofollow">PC Gaming</a> here.</p>
          <p style="display:none"><a href="https://example.vn/hidden">Hidden</a></p>
        </article>
      </body>
    </html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if "forbidden" in str(request.url):
            return httpx.Response(403, text="Forbidden")
        return httpx.Response(200, text=html_body, headers={"Content-Type": "text/html; charset=utf-8"})

    transport = httpx.MockTransport(handler)
    with SessionLocal() as db:
        proj = Project(id=new_uuid(), name="Test", target_domain="example.vn", normalized_domain="example.vn")
        db.add(proj)
        db.commit()

        # 1) First quick crawl hits transport
        r1 = crawl_url_with_cache(
            db=db,
            project_id=proj.id,
            raw_url="https://partner.example.com/review#frag",
            target_domain="example.vn",
            crawl_level="quick",
            transport=transport,
            dns_resolver=_public_resolver,
        )
        assert r1.http_status == 200
        assert r1.link_found is True
        assert r1.extracted_data["live_status"] == "ACTIVE_VERIFIED"
        assert calls["count"] == 1

        # 2) Second quick crawl on same fetch_url reuses cache (0 new HTTP calls)
        r2 = crawl_url_with_cache(
            db=db,
            project_id=proj.id,
            raw_url="https://partner.example.com/review#otherfrag",
            target_domain="example.vn",
            crawl_level="quick",
            transport=transport,
            dns_resolver=_public_resolver,
        )
        assert r2.id == r1.id
        assert calls["count"] == 1

        # 3) Content crawl extracts headings, density, hidden signals
        r3 = crawl_url_with_cache(
            db=db,
            project_id=proj.id,
            raw_url="https://partner.example.com/review",
            target_domain="example.vn",
            crawl_level="content",
            transport=transport,
            dns_resolver=_public_resolver,
        )
        assert r3.extracted_data["static_hidden_count"] == 1
        assert "Top Gaming PC" in r3.extracted_data["headings"]
        assert calls["count"] == 2

        # 4) HTTP 403 is ACCESS_RESTRICTED, NOT REMOVED_VERIFIED (Test Case 11)
        r4 = crawl_url_with_cache(
            db=db,
            project_id=proj.id,
            raw_url="https://partner.example.com/forbidden",
            target_domain="example.vn",
            crawl_level="quick",
            transport=transport,
            dns_resolver=_public_resolver,
        )
        assert r4.http_status == 403
        assert r4.extracted_data["live_status"] == "ACCESS_RESTRICTED"
        assert r4.link_found is None


def test_quality_math_and_auto_spam_skip_crawl(tmp_path: Path) -> None:
    """Covers Test Cases 02, 14 and BLOCKED final scoring guard."""
    # Missing criteria keeps final_score = None (NULL != 0)
    partial = compute_quality_metrics({"authority": 80, "relevance": 75, "context": None})
    assert partial.final_score is None
    assert partial.final_quality_tier == "NOT_ASSESSED"
    assert partial.observed_score is not None
    assert partial.coverage_pct == 45.0  # 0.20 + 0.25

    # In draft mode (allow_final_scoring=False), even 6 criteria keeps final_score = None
    full_draft = compute_quality_metrics(
        {"authority": 90, "relevance": 100, "context": 75, "content": 80, "naturalness": 80, "technical": 80},
        allow_final_scoring=False,
    )
    assert full_draft.final_score is None
    assert full_draft.is_dry_run is True

    # With allow_final_scoring=True in test fixture, verify exact weighted sum
    full_enabled = compute_quality_metrics(
        {"authority": 90, "relevance": 100, "context": 75, "content": 80, "naturalness": 80, "technical": 80},
        allow_final_scoring=True,
    )
    assert full_enabled.final_score == 86.0
    assert full_enabled.final_quality_tier == "HIGH_VALUE"

    # Auto Spam backlinks are excluded from crawl candidates
    db_path = tmp_path / "skip_spam.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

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

        candidates = select_crawl_candidates(db, proj.id)
        assert [c.id for c in candidates] == [b_clean.id]
