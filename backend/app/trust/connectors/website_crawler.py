"""SSRF-safe official company website, contact & careers-page metadata analyzer."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.trust.connectors.base import BaseConnector, ConnectorResult
from app.trust.identifiers import normalize_domain
from app.trust.ssrf import SSRFBlockedError, neutralize_untrusted_web_text, safe_fetch_url
from app.trust.taxonomy import SourceCategory, VerificationStatus


_EMAIL_TEXT_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CIN_TEXT_RE = re.compile(r"\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b")
_GSTIN_TEXT_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
_PARKED_PHRASES = (
    "domain is for sale",
    "buy this domain",
    "this domain is parked",
    "courtesy of godaddy",
    "sedoparking",
)


class OfficialWebsiteConnector(BaseConnector):
    """Fetches company website pages safely via SSRF guard without bypassing login/CAPTCHAs."""

    connector_id = "official_website"
    default_ttl_seconds = 3600

    async def run(self, **kwargs: Any) -> ConnectorResult:
        raw_target = str(kwargs.get("website_url") or kwargs.get("domain") or "").strip()
        if not raw_target:
            return ConnectorResult(
                connector_id=self.connector_id,
                source_name="Official Website Analysis",
                source_category=SourceCategory.COMPANY_STATEMENT,
                is_official=False,
                status=VerificationStatus.INSUFFICIENT_DATA,
                verification_method="ssrf_html_inspector",
                reliability_limitations="No website URL or domain supplied.",
            )

        target_url = raw_target if "://" in raw_target else f"https://{raw_target}"
        domain = normalize_domain(target_url)

        try:
            root_resp = await safe_fetch_url(target_url, timeout_seconds=8.0, max_bytes=1_000_000)
        except SSRFBlockedError as exc:
            return ConnectorResult(
                connector_id=self.connector_id,
                source_name="Official Website Analysis",
                source_category=SourceCategory.COMPANY_STATEMENT,
                is_official=False,
                status=VerificationStatus.HIGH_RISK,
                url=target_url,
                verification_method="ssrf_guard",
                reliability_limitations="Submitted URL violated SSRF network boundary rules.",
                warnings=[str(exc)],
            )
        except Exception as exc:
            return ConnectorResult(
                connector_id=self.connector_id,
                source_name="Official Website Analysis",
                source_category=SourceCategory.COMPANY_STATEMENT,
                is_official=False,
                status=VerificationStatus.UNVERIFIED,
                url=target_url,
                verification_method="ssrf_html_inspector",
                reliability_limitations=f"Website could not be fetched ({type(exc).__name__}).",
                warnings=[f"Website unreachable or timed out ({type(exc).__name__})."],
            )

        soup = BeautifulSoup(root_resp.text, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()

        title = (soup.title.string.strip() if soup.title and soup.title.string else "")[:200]
        visible_text = neutralize_untrusted_web_text(" ".join(soup.get_text(" ").split()), max_len=15000)
        low_text = visible_text.lower()

        emails_found = sorted(set(e.lower() for e in _EMAIL_TEXT_RE.findall(visible_text)))[:10]
        cins_found = sorted(set(_CIN_TEXT_RE.findall(visible_text)))[:5]
        gstins_found = sorted(set(_GSTIN_TEXT_RE.findall(visible_text)))[:5]

        careers_links: list[str] = []
        contact_links: list[str] = []
        for a in soup.find_all("a", href=True):
            href = str(a["href"]).strip()
            label = (a.get_text(" ") or "").strip().lower()
            full = urljoin(root_resp.final_url, href)
            low_href = full.lower()
            if any(tok in label or tok in low_href for tok in ("career", "jobs", "hiring", "openings")):
                if full not in careers_links:
                    careers_links.append(full)
            if any(tok in label or tok in low_href for tok in ("contact", "about")):
                if full not in contact_links:
                    contact_links.append(full)

        careers_checked: dict[str, Any] | None = None
        if careers_links:
            first_career = careers_links[0]
            try:
                c_resp = await safe_fetch_url(first_career, timeout_seconds=6.0, max_bytes=600_000)
                c_soup = BeautifulSoup(c_resp.text, "html.parser")
                c_text = neutralize_untrusted_web_text(" ".join(c_soup.get_text(" ").split()), max_len=6000)
                careers_checked = {
                    "url": c_resp.final_url,
                    "status_code": c_resp.status_code,
                    "same_domain": normalize_domain(c_resp.final_url) == domain,
                    "snippet": c_text[:600],
                }
            except Exception as exc:
                careers_checked = {"url": first_career, "error": type(exc).__name__}

        warnings: list[str] = []
        final_domain = normalize_domain(root_resp.final_url)
        if final_domain and domain and final_domain != domain and not final_domain.endswith(f".{domain}"):
            warnings.append(
                f"Requested domain '{domain}' redirected externally to '{final_domain}'."
            )
        if any(phrase in low_text for phrase in _PARKED_PHRASES):
            warnings.append("Website appears to be a parked or placeholder domain page.")
        if root_resp.status_code >= 400:
            warnings.append(f"Homepage returned HTTP {root_resp.status_code}.")

        if root_resp.status_code < 400 and not warnings:
            status = VerificationStatus.VERIFIED if (emails_found or careers_links) else VerificationStatus.PARTIALLY_VERIFIED
        elif root_resp.status_code < 400:
            status = VerificationStatus.WARNING
        else:
            status = VerificationStatus.UNVERIFIED

        return ConnectorResult(
            connector_id=self.connector_id,
            source_name=f"Website Inspection ({domain or urlparse(root_resp.final_url).netloc})",
            source_category=SourceCategory.COMPANY_STATEMENT,
            is_official=False,  # Self-published site claims require external corroboration
            status=status,
            url=root_resp.final_url,
            freshness_note="Live website content snapshot",
            verification_method="ssrf_safe_http_fetch + html_parse",
            reliability_limitations=(
                "Website text and identifiers are self-reported by the site operator and must be "
                "cross-checked against government registries before treating legal claims as verified."
            ),
            facts={
                "requested_url": target_url,
                "final_url": root_resp.final_url,
                "http_status": root_resp.status_code,
                "title": title,
                "redirect_chain": root_resp.redirect_chain,
                "emails_found": emails_found,
                "cins_mentioned": cins_found,
                "gstins_mentioned": gstins_found,
                "careers_links": careers_links[:6],
                "contact_links": contact_links[:6],
                "careers_preview": careers_checked,
            },
            warnings=warnings,
        )
