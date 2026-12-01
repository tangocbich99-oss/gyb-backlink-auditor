from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

import idna
import tldextract


# Offline-safe PSL extractor using bundled snapshot only (no network calls).
_EXTRACTOR = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)


@dataclass(frozen=True)
class NormalizedURL:
    raw: str
    normalized: str
    fetch_url: str
    host: str
    registrable_domain: str
    is_valid: bool


def to_ascii_host(host: str) -> str:
    """Lowercase and IDNA-encode a hostname safely."""
    cleaned = host.strip().lower().rstrip(".")
    if not cleaned:
        return ""
    try:
        return idna.encode(cleaned, uts46=True).decode("ascii")
    except idna.IDNAError:
        return cleaned


def extract_registrable_domain(host_or_url: Optional[str]) -> str:
    """Extract registrable domain (eTLD+1) using PSL + IDNA."""
    if not host_or_url or not str(host_or_url).strip():
        return ""
    raw = str(host_or_url).strip()
    parsed = urlsplit(raw if "://" in raw else f"https://{raw}")
    hostname = parsed.hostname or ""
    ascii_host = to_ascii_host(hostname)
    if not ascii_host:
        return ""
    ext = _EXTRACTOR(ascii_host)
    if ext.domain and ext.suffix:
        return f"{ext.domain}.{ext.suffix}"
    return ascii_host


def normalize_url(raw_url: Optional[str]) -> NormalizedURL:
    """
    Normalize URL per 05_DATA_MAPPING.md:
    - Host lowercase (IDNA)
    - Preserve path case, query, and scheme
    - Strip #fragment only for fetch_url; preserve raw
    """
    if raw_url is None:
        return NormalizedURL(raw="", normalized="", fetch_url="", host="", registrable_domain="", is_valid=False)

    raw = str(raw_url).strip()
    if not raw:
        return NormalizedURL(raw="", normalized="", fetch_url="", host="", registrable_domain="", is_valid=False)

    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.netloc:
        return NormalizedURL(raw=raw, normalized=raw, fetch_url="", host="", registrable_domain="", is_valid=False)

    hostname = to_ascii_host(parts.hostname or "")
    if not hostname:
        return NormalizedURL(raw=raw, normalized=raw, fetch_url="", host="", registrable_domain="", is_valid=False)

    port_suffix = f":{parts.port}" if parts.port else ""
    netloc = f"{hostname}{port_suffix}"
    path = parts.path or "/"

    normalized = urlunsplit((scheme, netloc, path, parts.query, parts.fragment))
    fetch_url = urlunsplit((scheme, netloc, path, parts.query, ""))
    reg_domain = extract_registrable_domain(hostname)

    return NormalizedURL(
        raw=raw,
        normalized=normalized,
        fetch_url=fetch_url,
        host=hostname,
        registrable_domain=reg_domain,
        is_valid=True,
    )


def normalize_anchor(anchor_text: Optional[str]) -> Optional[str]:
    """Normalize anchor text using NFKC, casefold, and collapsed whitespace. Preserve NULL."""
    if anchor_text is None:
        return None
    text = str(anchor_text)
    if not text.strip():
        return None
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(normalized.split())
