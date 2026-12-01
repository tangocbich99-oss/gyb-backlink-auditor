from __future__ import annotations

import re
from datetime import timedelta
from typing import Any, Callable, Dict, List, Optional, Set
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_loader import load_all_configs
from app.engines.crawler_ssrf import SSRFBlockedError, validate_url_ssrf
from app.models.assessment import CrawlerResult
from app.models.base import new_uuid, utc_now
from app.services.normalization import extract_registrable_domain, normalize_url


CRAWLER_VERSION = "1.0.0"
_HIDDEN_STYLE_RE = re.compile(
    r"(display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?(?:\s*;|$)|font-size\s*:\s*0)",
    re.IGNORECASE,
)


def _detect_dom_placement(tag: Any) -> str:
    for parent in tag.parents:
        name = getattr(parent, "name", None)
        if name in ("header", "nav", "footer", "aside", "article", "main"):
            return str(name)
    return "body"


def _has_static_hidden_signal(tag: Any) -> bool:
    for node in [tag, *tag.parents]:
        style = getattr(node, "attrs", {}).get("style") if hasattr(node, "attrs") else None
        if style and _HIDDEN_STYLE_RE.search(str(style)):
            return True
        if hasattr(node, "attrs") and "hidden" in node.attrs:
            return True
    return False


def parse_html_evidence(
    html: str,
    page_url: str,
    target_domain: str,
    target_url: Optional[str],
    crawl_level: str,
) -> Dict[str, Any]:
    """Extract Quick or Content SEO evidence from static HTML without executing scripts."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else None

    canonical_tag = soup.find("link", rel=lambda v: v and "canonical" in [x.lower() for x in (v if isinstance(v, list) else [v])])
    canonical = canonical_tag.get("href") if canonical_tag else None

    meta_robots_tag = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.IGNORECASE)})
    meta_robots = meta_robots_tag.get("content") if meta_robots_tag else None

    target_reg = extract_registrable_domain(target_domain)
    target_norm = normalize_url(target_url).normalized if target_url else None
    page_reg = extract_registrable_domain(page_url)

    matched_occurrences: List[Dict[str, Any]] = []
    external_domains: Set[str] = set()
    external_count = 0

    for a_tag in soup.find_all("a", href=True):
        raw_href = str(a_tag["href"]).strip()
        resolved_href = urljoin(page_url, raw_href)
        parsed_href = normalize_url(resolved_href)
        if not parsed_href.is_valid:
            continue

        if parsed_href.registrable_domain and parsed_href.registrable_domain != page_reg:
            external_count += 1
            external_domains.add(parsed_href.registrable_domain)

        is_target_match = (
            (target_norm is not None and parsed_href.normalized == target_norm)
            or (target_reg != "" and parsed_href.registrable_domain == target_reg)
        )
        if is_target_match:
            rel_raw = a_tag.get("rel") or []
            rel_list = [str(r).lower() for r in (rel_raw if isinstance(rel_raw, list) else [rel_raw])]
            parent_text = a_tag.parent.get_text(" ", strip=True) if a_tag.parent else ""
            matched_occurrences.append(
                {
                    "resolved_href": parsed_href.normalized,
                    "actual_anchor": a_tag.get_text(" ", strip=True) or None,
                    "rel": rel_list,
                    "is_nofollow": "nofollow" in rel_list,
                    "is_sponsored": "sponsored" in rel_list,
                    "is_ugc": "ugc" in rel_list,
                    "dom_placement": _detect_dom_placement(a_tag),
                    "surrounding_block": parent_text[:400] if parent_text else None,
                    "static_hidden": _has_static_hidden_signal(a_tag),
                }
            )

    has_scripts = bool(soup.find("script"))
    link_found = len(matched_occurrences) > 0
    live_status = "ACTIVE_VERIFIED" if link_found else ("UNVERIFIED" if has_scripts else "REMOVED_VERIFIED")

    data: Dict[str, Any] = {
        "title": title,
        "canonical": canonical,
        "meta_robots": meta_robots,
        "link_found": link_found,
        "live_status": live_status,
        "possible_js": (not link_found and has_scripts),
        "occurrences": matched_occurrences,
    }

    if crawl_level == "content":
        headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"])[:20]]
        body_text = soup.body.get_text(" ", strip=True) if soup.body else soup.get_text(" ", strip=True)
        words = [w for w in body_text.split() if w]
        word_count = len(words)
        density_per_100 = round((external_count / word_count) * 100, 2) if word_count > 0 else None
        data.update(
            {
                "headings": headings,
                "main_word_count": word_count,
                "external_occurrences": external_count,
                "unique_external_domains": len(external_domains),
                "density_per_100_words": density_per_100,
                "static_hidden_count": sum(1 for o in matched_occurrences if o["static_hidden"]),
            }
        )

    return data


def crawl_url_with_cache(
    db: Session,
    project_id: str,
    raw_url: str,
    target_domain: str,
    target_url: Optional[str] = None,
    crawl_level: str = "quick",
    transport: Optional[httpx.BaseTransport] = None,
    dns_resolver: Optional[Callable[[str], List[str]]] = None,
) -> CrawlerResult:
    """
    Crawl a source URL safely (SSRF-validated, redirect-validated, capped response, cached by fetch_url+level+version).
    """
    configs = load_all_configs(settings.config_dir)
    crawl_cfg = configs["crawler_rules.json"].payload

    if crawl_level == "deep" and not crawl_cfg.get("deep_enabled", False):
        raise ValueError("Deep crawl is disabled in V1 (deep_enabled=false)")
    if crawl_level not in ("quick", "content"):
        raise ValueError(f"Unsupported crawl_level: {crawl_level}")

    parsed = normalize_url(raw_url)
    if not parsed.is_valid:
        raise ValueError(f"Invalid URL: {raw_url}")

    fetch_url = parsed.fetch_url
    now = utc_now()

    # Check valid cache
    cached = db.scalar(
        select(CrawlerResult)
        .where(
            CrawlerResult.project_id == project_id,
            CrawlerResult.fetch_url == fetch_url,
            CrawlerResult.crawl_level == crawl_level,
            CrawlerResult.crawler_version == CRAWLER_VERSION,
        )
        .order_by(CrawlerResult.fetched_at.desc())
    )
    if cached is not None and cached.expires_at is not None:
        exp = cached.expires_at
        if exp.tzinfo is None:
            from datetime import timezone
            exp = exp.replace(tzinfo=timezone.utc)
        if exp > now:
            return cached

    ttl_days = int(crawl_cfg["quick_ttl_days"] if crawl_level == "quick" else crawl_cfg["content_ttl_days"])
    max_redirects = int(crawl_cfg.get("max_redirects", 5))
    max_bytes = int(crawl_cfg.get("max_bytes", 5_000_000))
    timeout = httpx.Timeout(
        connect=float(crawl_cfg.get("connect_timeout", 10)),
        read=float(crawl_cfg.get("read_timeout", 20)),
        write=10.0,
        pool=10.0,
    )

    redirect_chain: List[Dict[str, Any]] = []
    current_url = fetch_url
    http_status: Optional[int] = None
    final_url: Optional[str] = None
    error_code: Optional[str] = None
    extracted: Dict[str, Any] = {}
    link_found: Optional[bool] = None

    try:
        client_kwargs: Dict[str, Any] = {"timeout": timeout, "follow_redirects": False}
        if transport is not None:
            client_kwargs["transport"] = transport

        with httpx.Client(**client_kwargs) as client:
            for hop in range(max_redirects + 1):
                validate_url_ssrf(current_url, resolver=dns_resolver)
                resp = client.get(current_url, headers={"User-Agent": "GYB-Backlink-Auditor/1.0"})
                http_status = resp.status_code

                if resp.status_code in (301, 302, 303, 307, 308) and "location" in resp.headers:
                    next_url = urljoin(current_url, resp.headers["location"])
                    redirect_chain.append({"url": current_url, "status": resp.status_code, "location": next_url})
                    if hop == max_redirects:
                        error_code = "MAX_REDIRECTS_EXCEEDED"
                        extracted = {"live_status": "UNVERIFIED"}
                        break
                    current_url = next_url
                    continue

                final_url = current_url
                if resp.status_code == 403:
                    error_code = "HTTP_403"
                    extracted = {"live_status": "ACCESS_RESTRICTED", "x_robots_tag": resp.headers.get("X-Robots-Tag")}
                elif resp.status_code == 429 or resp.status_code >= 500:
                    error_code = f"HTTP_{resp.status_code}"
                    extracted = {"live_status": "UNVERIFIED", "x_robots_tag": resp.headers.get("X-Robots-Tag")}
                elif 200 <= resp.status_code < 300:
                    raw_content = resp.content[:max_bytes]
                    html = raw_content.decode(resp.encoding or "utf-8", errors="replace")
                    extracted = parse_html_evidence(
                        html=html,
                        page_url=final_url,
                        target_domain=target_domain,
                        target_url=target_url,
                        crawl_level=crawl_level,
                    )
                    extracted["x_robots_tag"] = resp.headers.get("X-Robots-Tag")
                    extracted["truncated"] = len(resp.content) > max_bytes
                    link_found = bool(extracted.get("link_found"))
                else:
                    error_code = f"HTTP_{resp.status_code}"
                    extracted = {"live_status": "UNVERIFIED"}
                break

    except SSRFBlockedError as exc:
        error_code = "SSRF_BLOCKED"
        extracted = {"live_status": "UNVERIFIED", "detail": str(exc)}
    except httpx.TimeoutException:
        error_code = "TIMEOUT"
        extracted = {"live_status": "UNVERIFIED"}
    except httpx.HTTPError as exc:
        error_code = "HTTP_ERROR"
        extracted = {"live_status": "UNVERIFIED", "detail": str(exc)}

    result = CrawlerResult(
        id=new_uuid(),
        project_id=project_id,
        fetch_url=fetch_url,
        crawl_level=crawl_level,
        crawler_version=CRAWLER_VERSION,
        http_status=http_status,
        final_url=final_url,
        redirect_chain=redirect_chain or None,
        link_found=link_found,
        extracted_data=extracted,
        error_code=error_code,
        fetched_at=now,
        expires_at=now + timedelta(days=ttl_days),
    )
    db.add(result)
    db.commit()
    db.refresh(result)
    return result
