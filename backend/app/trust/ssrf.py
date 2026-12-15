"""SSRF-safe external HTTP fetcher blocking private networks, cloud metadata, and unsafe redirects."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlparse

import httpx


class SSRFBlockedError(ValueError):
    """Raised when a URL targets a forbidden scheme, private IP, loopback, or metadata host."""


_ALLOWED_SCHEMES = {"http", "https"}
_ALLOWED_PORTS = {80, 443}
_BLOCKED_HOST_SUFFIXES = (
    ".local",
    ".internal",
    ".localhost",
    ".localdomain",
    ".home.arpa",
)
_BLOCKED_EXACT_HOSTS = {
    "localhost",
    "metadata.google.internal",
    "metadata",
    "instance-data",
}

_PROMPT_INJECTION_REGEXES = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"system\s+prompt\s*:", re.I),
    re.compile(r"</?(system|assistant|developer|tool_call)>", re.I),
)


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        if _is_forbidden_ip(ip_obj.ipv4_mapped):
            return True
    cgnat = ipaddress.ip_network("100.64.0.0/10")
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in cgnat:
        return True
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


async def validate_public_url(raw_url: str, *, resolve_dns: bool = True) -> tuple[str, list[str]]:
    """Validate URL scheme, hostname, port, and resolved public IP addresses."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise SSRFBlockedError("Empty URL cannot be fetched.")
    if len(cleaned) > 2048:
        raise SSRFBlockedError("URL exceeds maximum allowed length (2048 characters).")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise SSRFBlockedError(f"Unsupported URL scheme '{scheme or 'none'}'. Only http/https allowed.")

    if parsed.username or parsed.password:
        raise SSRFBlockedError("URLs containing embedded userinfo credentials are rejected.")

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise SSRFBlockedError("URL does not include a valid hostname.")

    if parsed.port is not None and parsed.port not in _ALLOWED_PORTS:
        raise SSRFBlockedError(f"Port {parsed.port} is blocked; only standard ports 80 and 443 are allowed.")

    if host in _BLOCKED_EXACT_HOSTS or any(host.endswith(suf) for suf in _BLOCKED_HOST_SUFFIXES):
        raise SSRFBlockedError(f"Internal or metadata hostname '{host}' is blocked.")

    # Direct IP literal check (parse strictly inside try/except so SSRFBlockedError is never swallowed)
    try:
        ip_literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_forbidden_ip(ip_literal):
            raise SSRFBlockedError(
                f"Target IP '{ip_literal}' is non-public and blocked by SSRF policy."
            )
        return cleaned, [str(ip_literal)]

    if "." not in host:
        raise SSRFBlockedError(f"Single-label internal hostname '{host}' is blocked.")

    resolved_ips: list[str] = []
    if resolve_dns:
        port = parsed.port or (443 if scheme == "https" else 80)
        try:
            loop = asyncio.get_running_loop()
            addr_info = await asyncio.wait_for(
                loop.getaddrinfo(host, port, type=socket.SOCK_STREAM),
                timeout=3.5,
            )
        except Exception as exc:
            raise SSRFBlockedError(f"DNS lookup failed for '{host}': {type(exc).__name__}") from exc

        for item in addr_info:
            sockaddr = item[4]
            ip_str = sockaddr[0].split("%")[0]
            try:
                ip_obj = ipaddress.ip_address(ip_str)
            except ValueError:
                continue
            if _is_forbidden_ip(ip_obj):
                raise SSRFBlockedError(
                    f"Hostname '{host}' resolved to non-public address '{ip_str}' and is blocked."
                )
            if ip_str not in resolved_ips:
                resolved_ips.append(ip_str)

        if not resolved_ips:
            raise SSRFBlockedError(f"Hostname '{host}' did not resolve to any routable public IP.")

    return cleaned, resolved_ips


def neutralize_untrusted_web_text(text: str, *, max_len: int = 20000) -> str:
    """Strip suspicious prompt-injection directives from untrusted remote page content."""
    cleaned = text or ""
    for pat in _PROMPT_INJECTION_REGEXES:
        cleaned = pat.sub("[FILTERED_UNTRUSTED_DIRECTIVE]", cleaned)
    return cleaned.strip()[:max_len]


@dataclass
class SafeFetchResponse:
    """Bounded response payload retrieved via strict SSRF-guarded HTTP fetch."""

    requested_url: str
    final_url: str
    status_code: int
    content_type: str
    text: str
    resolved_ips: list[str]
    redirect_chain: list[str]
    truncated: bool


async def safe_fetch_url(
    raw_url: str,
    *,
    timeout_seconds: float = 8.0,
    max_bytes: int = 1_500_000,
    max_redirects: int = 4,
    resolve_dns: bool = True,
) -> SafeFetchResponse:
    """Fetch an external URL with per-hop SSRF validation, manual redirect limits, and byte cap."""
    current_url, resolved_ips = await validate_public_url(raw_url, resolve_dns=resolve_dns)
    redirect_chain: list[str] = [current_url]
    headers = {
        "User-Agent": "ECHO-TRUST-Verifier/1.0 (+https://github.com/adithyasenthilkumar57-tech/chatbot)",
        "Accept": "text/html,application/json,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
    }

    async with httpx.AsyncClient(
        timeout=timeout_seconds,
        follow_redirects=False,
        max_redirects=0,
    ) as client:
        for _hop in range(max_redirects + 1):
            async with client.stream("GET", current_url, headers=headers) as resp:
                if resp.status_code in {301, 302, 303, 307, 308}:
                    location = (resp.headers.get("location") or "").strip()
                    if not location:
                        break
                    next_url = urljoin(current_url, location)
                    current_url, resolved_ips = await validate_public_url(
                        next_url, resolve_dns=resolve_dns
                    )
                    redirect_chain.append(current_url)
                    continue

                buf = bytearray()
                truncated = False
                async for chunk in resp.aiter_bytes():
                    remaining = max_bytes - len(buf)
                    if remaining <= 0:
                        truncated = True
                        break
                    if len(chunk) > remaining:
                        buf.extend(chunk[:remaining])
                        truncated = True
                        break
                    buf.extend(chunk)

                content_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                charset = resp.encoding or "utf-8"
                decoded = bytes(buf).decode(charset, errors="replace")
                return SafeFetchResponse(
                    requested_url=raw_url,
                    final_url=current_url,
                    status_code=resp.status_code,
                    content_type=content_type,
                    text=decoded,
                    resolved_ips=resolved_ips,
                    redirect_chain=redirect_chain,
                    truncated=truncated,
                )

    raise SSRFBlockedError(f"Exceeded maximum allowed HTTP redirects ({max_redirects}).")
