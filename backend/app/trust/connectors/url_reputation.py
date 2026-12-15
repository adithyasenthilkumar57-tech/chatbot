"""Permitted URL reputation & deterministic phishing heuristics connector."""

from __future__ import annotations

import ipaddress
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.trust.connectors.base import BaseConnector, ConnectorResult
from app.trust.identifiers import detect_lookalike_domain, normalize_domain
from app.trust.taxonomy import SourceCategory, VerificationStatus


_URL_SHORTENERS = frozenset(
    {"bit.ly", "tinyurl.com", "t.co", "rb.gy", "is.gd", "shorturl.at", "cutt.ly", "ow.ly", "rebrand.ly"}
)
_HIGH_ABUSE_TLDS = frozenset({".tk", ".ml", ".ga", ".cf", ".gq", ".top", ".xyz", ".buzz", ".work", ".click"})


class UrlReputationConnector(BaseConnector):
    """Evaluates job/application URLs via deterministic checks + optional configured APIs."""

    connector_id = "url_reputation"
    default_ttl_seconds = 1800

    async def run(self, **kwargs: Any) -> ConnectorResult:
        raw_url = str(kwargs.get("url") or "").strip()
        reference_domain = kwargs.get("reference_domain")
        if not raw_url:
            return ConnectorResult(
                connector_id=self.connector_id,
                source_name="URL Reputation & Phishing Check",
                source_category=SourceCategory.INDEPENDENT_THIRD_PARTY,
                is_official=False,
                status=VerificationStatus.INSUFFICIENT_DATA,
                verification_method="url_reputation",
                reliability_limitations="No URL provided for reputation evaluation.",
            )

        parsed = urlparse(raw_url if "://" in raw_url else f"https://{raw_url}")
        host = normalize_domain(parsed.hostname or "")
        warnings: list[str] = []
        signals: dict[str, Any] = {
            "host": host,
            "scheme": (parsed.scheme or "").lower(),
            "is_shortener": host in _URL_SHORTENERS,
            "has_embedded_userinfo": bool(parsed.username or parsed.password),
            "safe_browsing_checked": False,
        }

        if (parsed.scheme or "").lower() != "https":
            warnings.append("URL does not use HTTPS encryption.")
        if parsed.username or parsed.password:
            warnings.append("URL contains embedded `@` userinfo credentials — common phishing obfuscation.")
        try:
            if host:
                ipaddress.ip_address(host.strip("[]"))
                warnings.append("URL targets a raw IP address instead of a corporate domain name.")
        except ValueError:
            pass
        if host in _URL_SHORTENERS:
            warnings.append(f"Application/job link uses URL shortener '{host}', masking the final destination.")
        if any(host.endswith(tld) for tld in _HIGH_ABUSE_TLDS):
            warnings.append(f"Domain uses a TLD ('{'.' + host.rsplit('.', 1)[-1]}') frequently seen in disposable campaigns.")

        lookalike = detect_lookalike_domain(host, [reference_domain] if reference_domain else None)
        if lookalike["is_lookalike"]:
            warnings.extend(lookalike["warnings"])
        signals["lookalike_analysis"] = lookalike

        # Optional permitted API check: Google Safe Browsing v4 (only if key configured by operator)
        settings = get_settings()
        gsb_key = settings.google_safe_browsing_api_key
        gsb_matches: list[str] = []
        if gsb_key:
            try:
                async with httpx.AsyncClient(timeout=6.0) as client:
                    resp = await client.post(
                        "https://safebrowsing.googleapis.com/v4/threatMatches:find",
                        params={"key": gsb_key},
                        json={
                            "client": {"clientId": "echo-trust", "clientVersion": "1.0.0"},
                            "threatInfo": {
                                "threatTypes": ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE"],
                                "platformTypes": ["ANY_PLATFORM"],
                                "threatEntryTypes": ["URL"],
                                "threatEntries": [{"url": raw_url}],
                            },
                        },
                    )
                if resp.status_code == 200:
                    signals["safe_browsing_checked"] = True
                    body = resp.json()
                    for m in body.get("matches") or []:
                        tt = str(m.get("threatType") or "THREAT")
                        gsb_matches.append(tt)
                        warnings.append(f"Google Safe Browsing flagged URL for {tt}.")
            except Exception as exc:
                signals["safe_browsing_error"] = type(exc).__name__

        if gsb_matches or parsed.username or parsed.password or lookalike["is_lookalike"]:
            status = VerificationStatus.HIGH_RISK
        elif warnings:
            status = VerificationStatus.WARNING
        elif signals["safe_browsing_checked"]:
            status = VerificationStatus.VERIFIED
        else:
            status = VerificationStatus.PARTIALLY_VERIFIED

        limitations = (
            "External threat feeds require configured backend API keys (`GOOGLE_SAFE_BROWSING_API_KEY`). "
            "Without a threat-feed match, URL hygiene checks detect structural impersonation only."
            if not signals["safe_browsing_checked"]
            else "Checked against deterministic rules and Google Safe Browsing Threat Matches API."
        )

        return ConnectorResult(
            connector_id=self.connector_id,
            source_name="URL Reputation & Phishing Diagnostics",
            source_category=SourceCategory.INDEPENDENT_THIRD_PARTY,
            is_official=False,
            status=status,
            url=raw_url,
            freshness_note="Real-time URL diagnostics",
            verification_method="deterministic_url_rules"
            + (" + safe_browsing_v4" if signals["safe_browsing_checked"] else ""),
            reliability_limitations=limitations,
            facts=signals,
            warnings=warnings,
        )
