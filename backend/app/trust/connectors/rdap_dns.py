"""Live RDAP domain registration, DNS (MX/SPF/DMARC), and TLS certificate inspection."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import socket
import ssl
from typing import Any

import dns.resolver

from app.trust.connectors.base import BaseConnector, ConnectorResult
from app.trust.identifiers import normalize_domain
from app.trust.ssrf import SSRFBlockedError, safe_fetch_url, validate_public_url
from app.trust.taxonomy import SourceCategory, VerificationStatus


def _parse_iso_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    cleaned = raw.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _query_dns_sync(domain: str) -> dict[str, Any]:
    resolver = dns.resolver.Resolver(configure=True)
    resolver.lifetime = 4.0
    resolver.timeout = 2.5

    def _resolve(qname: str, rdtype: str) -> list[str]:
        try:
            ans = resolver.resolve(qname, rdtype)
            return [str(r).strip() for r in ans]
        except Exception:
            return []

    a_recs = _resolve(domain, "A")
    mx_recs = _resolve(domain, "MX")
    txt_recs = _resolve(domain, "TXT")
    dmarc_recs = _resolve(f"_dmarc.{domain}", "TXT")
    spf_recs = [t for t in txt_recs if "v=spf1" in t.lower()]
    dmarc_valid = [t for t in dmarc_recs if "v=dmarc1" in t.lower()]

    return {
        "has_a_records": bool(a_recs),
        "a_record_count": len(a_recs),
        "mx_records": mx_recs[:10],
        "has_mx": bool(mx_recs),
        "spf_records": spf_recs[:5],
        "has_spf": bool(spf_recs),
        "dmarc_records": dmarc_valid[:5],
        "has_dmarc": bool(dmarc_valid),
    }


def _probe_tls_sync(domain: str) -> dict[str, Any]:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((domain, 443), timeout=4.5) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                cert = ssock.getpeercert() or {}
                protocol = ssock.version()
    except ssl.SSLCertVerificationError as exc:
        return {"valid_tls": False, "error": f"Certificate verification failed: {exc.reason or type(exc).__name__}"}
    except Exception as exc:
        return {"valid_tls": False, "error": f"TLS handshake unavailable ({type(exc).__name__})."}

    subject = {k: v for part in cert.get("subject", ()) for k, v in part}
    issuer = {k: v for part in cert.get("issuer", ()) for k, v in part}
    not_before = cert.get("notBefore")
    not_after = cert.get("notAfter")
    days_remaining: int | None = None
    if not_after:
        try:
            exp_dt = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            days_remaining = int((exp_dt - datetime.now(timezone.utc)).total_seconds() // 86400)
        except Exception:
            days_remaining = None

    return {
        "valid_tls": True,
        "protocol": protocol,
        "subject_cn": subject.get("commonName"),
        "issuer_org": issuer.get("organizationName") or issuer.get("commonName"),
        "not_before": not_before,
        "not_after": not_after,
        "days_remaining": days_remaining,
    }


class RdapDnsTlsConnector(BaseConnector):
    """Queries live RDAP registration metadata, DNS email posture (MX/SPF/DMARC), and TLS."""

    connector_id = "rdap_dns_tls"
    default_ttl_seconds = 6 * 3600  # 6 hours

    async def run(self, **kwargs: Any) -> ConnectorResult:
        domain = normalize_domain(str(kwargs.get("domain") or ""))
        if not domain:
            return ConnectorResult(
                connector_id=self.connector_id,
                source_name="RDAP / DNS / TLS Technical Probe",
                source_category=SourceCategory.INDEPENDENT_THIRD_PARTY,
                is_official=False,
                status=VerificationStatus.INSUFFICIENT_DATA,
                verification_method="rdap_dns_tls",
                reliability_limitations="No domain provided to inspect.",
            )

        try:
            await validate_public_url(f"https://{domain}", resolve_dns=True)
        except SSRFBlockedError as exc:
            return ConnectorResult(
                connector_id=self.connector_id,
                source_name="RDAP / DNS / TLS Technical Probe",
                source_category=SourceCategory.INDEPENDENT_THIRD_PARTY,
                is_official=False,
                status=VerificationStatus.HIGH_RISK,
                verification_method="ssrf_guard",
                reliability_limitations="Domain blocked by SSRF safety policy.",
                warnings=[str(exc)],
            )

        rdap_url = f"https://rdap.org/domain/{domain}"
        rdap_task = self._fetch_rdap(rdap_url)
        dns_task = asyncio.to_thread(_query_dns_sync, domain)
        tls_task = asyncio.to_thread(_probe_tls_sync, domain)
        rdap_data, dns_data, tls_data = await asyncio.gather(rdap_task, dns_task, tls_task)

        warnings: list[str] = []
        if rdap_data.get("domain_age_days") is not None and rdap_data["domain_age_days"] < 90:
            warnings.append(
                f"Domain was registered recently ({rdap_data['domain_age_days']} days ago); verify independent operating history."
            )
        if not dns_data.get("has_mx"):
            warnings.append("Domain has no MX records configured and cannot receive official corporate email.")
        if not dns_data.get("has_spf") or not dns_data.get("has_dmarc"):
            warnings.append("Domain lacks full SPF/DMARC email authentication posture (easier to spoof).")
        if not tls_data.get("valid_tls"):
            warnings.append(str(tls_data.get("error") or "Valid HTTPS/TLS certificate could not be verified."))

        if rdap_data.get("available") and tls_data.get("valid_tls") and dns_data.get("has_a_records"):
            status = VerificationStatus.WARNING if warnings else VerificationStatus.VERIFIED
        elif dns_data.get("has_a_records") or tls_data.get("valid_tls"):
            status = VerificationStatus.PARTIALLY_VERIFIED
        else:
            status = VerificationStatus.UNVERIFIED

        return ConnectorResult(
            connector_id=self.connector_id,
            source_name="ICANN RDAP, DNS & TLS Inspection",
            source_category=SourceCategory.INDEPENDENT_THIRD_PARTY,
            is_official=False,
            status=status,
            url=rdap_url,
            published_at=rdap_data.get("registration_date"),
            freshness_note="Live technical DNS/TLS/RDAP lookup",
            verification_method="rdap_http + dnspython + tls_handshake",
            reliability_limitations=(
                "Domain age and DNS/TLS hygiene indicate technical setup only; young domains can belong to "
                "new startups, and older domains do not guarantee genuine job postings."
            ),
            facts={
                "domain": domain,
                "rdap": rdap_data,
                "dns": dns_data,
                "tls": tls_data,
            },
            warnings=warnings,
        )

    async def _fetch_rdap(self, rdap_url: str) -> dict[str, Any]:
        try:
            resp = await safe_fetch_url(rdap_url, timeout_seconds=7.0, max_bytes=512_000, resolve_dns=True)
            if resp.status_code != 200:
                return {"available": False, "http_status": resp.status_code}
            payload = json.loads(resp.text)
            events = payload.get("events") or []
            reg_date: str | None = None
            last_changed: str | None = None
            for ev in events:
                act = str(ev.get("eventAction") or "").lower()
                if act in {"registration", "created"} and not reg_date:
                    reg_date = ev.get("eventDate")
                elif act == "last changed" and not last_changed:
                    last_changed = ev.get("eventDate")
            age_days: int | None = None
            reg_dt = _parse_iso_dt(reg_date)
            if reg_dt is not None:
                age_days = max(0, int((datetime.now(timezone.utc) - reg_dt).total_seconds() // 86400))

            nameservers = [
                str(ns.get("ldhName") or "").lower()
                for ns in (payload.get("nameservers") or [])
                if ns.get("ldhName")
            ]
            registrar_name: str | None = None
            for ent in payload.get("entities") or []:
                if "registrar" in (ent.get("roles") or []):
                    vcard = ent.get("vcardArray")
                    if isinstance(vcard, list) and len(vcard) > 1:
                        for prop in vcard[1]:
                            if isinstance(prop, list) and len(prop) >= 4 and prop[0] == "fn":
                                registrar_name = str(prop[3])
                                break
                if registrar_name:
                    break

            return {
                "available": True,
                "registration_date": reg_date,
                "last_changed": last_changed,
                "domain_age_days": age_days,
                "registrar": registrar_name,
                "nameservers": nameservers[:8],
                "statuses": list(payload.get("status") or [])[:8],
            }
        except Exception as exc:
            return {"available": False, "error": type(exc).__name__}
