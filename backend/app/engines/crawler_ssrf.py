from __future__ import annotations

import ipaddress
import socket
from typing import Callable, List, Optional
from urllib.parse import urlsplit


class SSRFBlockedError(ValueError):
    """Raised when a URL, resolved DNS IP, or redirect hop targets an unsafe network."""


def is_safe_ip(ip_str: str) -> bool:
    """Return True only for globally routable IP addresses (blocks private, loopback, link-local, metadata, reserved)."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return False

    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return False

    # Explicit cloud metadata & CGNAT guard
    if isinstance(ip_obj, ipaddress.IPv4Address):
        if ip_obj in ipaddress.IPv4Network("169.254.0.0/16"):
            return False
        if ip_obj in ipaddress.IPv4Network("100.64.0.0/10"):
            return False

    return ip_obj.is_global


def default_dns_resolver(hostname: str) -> List[str]:
    """Resolve hostname to a deduplicated list of IPv4/IPv6 strings."""
    infos = socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
    ips: List[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr and sockaddr[0] not in ips:
            ips.append(str(sockaddr[0]))
    return ips


def validate_url_ssrf(
    url: str,
    resolver: Optional[Callable[[str], List[str]]] = None,
) -> List[str]:
    """
    Validate scheme (http/https only) and verify every resolved IP is globally routable.
    Returns the list of validated IP strings.
    """
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ("http", "https"):
        raise SSRFBlockedError(f"Unsupported scheme: {parts.scheme}")

    hostname = parts.hostname
    if not hostname:
        raise SSRFBlockedError("Missing hostname")

    if hostname.lower() in ("localhost", "localhost.localdomain"):
        raise SSRFBlockedError("Loopback hostname blocked")

    # Direct IP literal check
    ip_literal = None
    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if not is_safe_ip(hostname):
            raise SSRFBlockedError(f"Unsafe literal IP blocked: {hostname}")
        return [hostname]

    resolve_fn = resolver or default_dns_resolver
    try:
        resolved_ips = resolve_fn(hostname)
    except OSError as exc:
        raise SSRFBlockedError(f"DNS resolution failed for {hostname}: {exc}") from exc

    if not resolved_ips:
        raise SSRFBlockedError(f"No DNS records for {hostname}")

    for ip_str in resolved_ips:
        if not is_safe_ip(ip_str):
            raise SSRFBlockedError(f"Resolved unsafe IP {ip_str} for {hostname}")

    return resolved_ips
