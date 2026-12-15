"""Indian public registry interfaces and honest assisted-verification workflows (no CAPTCHA bypass)."""

from __future__ import annotations

from typing import Any, Protocol

from app.trust.connectors.base import BaseConnector, ConnectorResult
from app.trust.identifiers import validate_cin, validate_gstin, validate_llpin, validate_udyam
from app.trust.taxonomy import SourceCategory, VerificationStatus


INDIAN_OFFICIAL_PORTALS: dict[str, dict[str, str]] = {
    "mca_master_data": {
        "name": "MCA Company / LLP Master Data",
        "url": "https://www.mcacdm.nic.in/",
        "official_home": "https://www.mca.gov.in/",
        "why": "Check legal incorporation status (Active/Strike-off), RoC filing status, registered office, and directors.",
        "access_note": "Public web portal uses CAPTCHA/session controls; use assisted manual lookup unless licensed API adapter is configured.",
    },
    "gst_search": {
        "name": "GST Portal — Search Taxpayer",
        "url": "https://services.gst.gov.in/services/searchtp",
        "official_home": "https://www.gst.gov.in/",
        "why": "Verify active GSTIN registration, legal/trade name match, state jurisdiction, and filing status.",
        "access_note": "CAPTCHA-protected public lookup.",
    },
    "epfo_establishment": {
        "name": "EPFO Establishment Search",
        "url": "https://unifiedportal-epfo.epfindia.gov.in/publicPortal/no-auth/misReport/home/loadEstSearchHome",
        "official_home": "https://www.epfindia.gov.in/",
        "why": "Check employer PF establishment registration and employee remittance continuity as operational evidence.",
        "access_note": "CAPTCHA-protected public portal.",
    },
    "udyam_verify": {
        "name": "Udyam Registration Verification",
        "url": "https://udyamregistration.gov.in/Udyam_Verify.aspx",
        "official_home": "https://udyamregistration.gov.in/",
        "why": "Verify MSME / small-business Udyam registration certificate.",
        "access_note": "CAPTCHA-protected official portal.",
    },
    "ibbi": {
        "name": "Insolvency and Bankruptcy Board of India (IBBI)",
        "url": "https://ibbi.gov.in/",
        "official_home": "https://ibbi.gov.in/",
        "why": "Check CIRP / liquidation orders where relevant.",
        "access_note": "Public orders/notices.",
    },
    "ecourts": {
        "name": "eCourts Services",
        "url": "https://ecourts.gov.in/",
        "official_home": "https://ecourts.gov.in/",
        "why": "Search court case records when specific case metadata is known.",
        "access_note": "CAPTCHA-protected public portal.",
    },
    "ncs": {
        "name": "National Career Service (NCS)",
        "url": "https://www.ncs.gov.in/",
        "official_home": "https://www.ncs.gov.in/",
        "why": "Cross-check official government employment listings.",
        "access_note": "Public portal.",
    },
    "cert_in": {
        "name": "CERT-In Advisories",
        "url": "https://www.cert-in.org.in/",
        "official_home": "https://www.cert-in.org.in/",
        "why": "Check cyber security advisories involving impersonated domains or phishing campaigns.",
        "access_note": "Public advisories.",
    },
    "cybercrime": {
        "name": "National Cyber Crime Reporting Portal",
        "url": "https://cybercrime.gov.in/",
        "official_home": "https://cybercrime.gov.in/",
        "why": "Official channel for reporting recruitment scams, fake UPI payment fraud, or impersonation.",
        "access_note": "Official Government of India reporting portal (helpline 1930).",
    },
}


class RegistryLookupProvider(Protocol):
    """Extensible interface for future licensed Indian MCA/GST/EPFO B2B API connectors."""

    provider_id: str

    async def lookup(self, *, identifier_type: str, normalized_value: str) -> ConnectorResult | None: ...


class AssistedIndianRegistryConnector(BaseConnector):
    """Validates supplied IDs deterministically and returns official assisted-verification links."""

    connector_id = "indian_registries_assisted"
    default_ttl_seconds = 3600

    def __init__(self, licensed_provider: RegistryLookupProvider | None = None) -> None:
        self._licensed_provider = licensed_provider

    async def run(self, **kwargs: Any) -> ConnectorResult:
        cin = str(kwargs.get("cin") or "").strip()
        llpin = str(kwargs.get("llpin") or "").strip()
        gstin = str(kwargs.get("gstin") or "").strip()
        udyam = str(kwargs.get("udyam") or "").strip()

        validations: dict[str, Any] = {}
        warnings: list[str] = []
        any_invalid_format = False
        any_valid_format = False

        for id_type, val, fn in (
            ("cin", cin, validate_cin),
            ("llpin", llpin, validate_llpin),
            ("gstin", gstin, validate_gstin),
            ("udyam", udyam, validate_udyam),
        ):
            if not val:
                continue
            res = fn(val)
            validations[id_type] = {
                "normalized_value": res.normalized_value,
                "format_valid": res.format_valid,
                "checksum_valid": res.checksum_valid,
                "registry_verified": False,
                "parsed_fields": res.parsed_fields,
                "errors": res.errors,
                "limitation_note": res.limitation_note,
            }
            if res.format_valid:
                any_valid_format = True
                if self._licensed_provider is not None:
                    live_res = await self._licensed_provider.lookup(
                        identifier_type=id_type, normalized_value=res.normalized_value
                    )
                    if live_res is not None:
                        return live_res
            else:
                any_invalid_format = True
                warnings.extend(res.errors)

        if not validations:
            return ConnectorResult(
                connector_id=self.connector_id,
                source_name="Indian Corporate Registry Assisted Check",
                source_category=SourceCategory.ASSISTED_LOOKUP,
                is_official=False,
                status=VerificationStatus.INSUFFICIENT_DATA,
                verification_method="assisted_official_portal_workflow",
                reliability_limitations=(
                    "No CIN, LLPIN, GSTIN, or Udyam identifier provided. Note: sole proprietorships "
                    "and small local businesses do not appear in MCA company records and should not "
                    "be flagged fraudulent solely for lacking a CIN."
                ),
                facts={"assisted_portals": INDIAN_OFFICIAL_PORTALS},
            )

        status = VerificationStatus.WARNING if any_invalid_format else (
            VerificationStatus.PARTIALLY_VERIFIED if any_valid_format else VerificationStatus.UNVERIFIED
        )
        return ConnectorResult(
            connector_id=self.connector_id,
            source_name="Indian Corporate Registry Format Check + Assisted Portal Links",
            source_category=SourceCategory.ASSISTED_LOOKUP,
            is_official=False,
            status=status,
            url=INDIAN_OFFICIAL_PORTALS["mca_master_data"]["url"],
            freshness_note="Format/checksum validated; live portal check assisted",
            verification_method="deterministic_validator + assisted_portal_workflow",
            reliability_limitations=(
                "Official MCA, GST, EPFO, and Udyam public portals use CAPTCHA protection; ECHO TRUST "
                "never bypasses CAPTCHAs or invents registration records. Use the official portal links "
                "to confirm live registration status against these identifiers."
            ),
            facts={
                "identifier_validations": validations,
                "assisted_portals": INDIAN_OFFICIAL_PORTALS,
            },
            warnings=warnings,
        )
