"""Deterministic Indian corporate identifier validators and email/domain lookalike checks.

IMPORTANT PRODUCT RULE:
Format and checksum validation confirms structural well-formedness ONLY. It never proves active
or genuine registration with MCA, GST, Udyam, or any government authority (`registry_verified=False`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
from typing import Any


INDIAN_ROC_STATES: dict[str, str] = {
    "AN": "Andaman and Nicobar Islands",
    "AP": "Andhra Pradesh",
    "AR": "Arunachal Pradesh",
    "AS": "Assam",
    "BR": "Bihar",
    "CG": "Chhattisgarh",
    "CH": "Chandigarh",
    "CT": "Chhattisgarh",
    "DD": "Daman and Diu",
    "DL": "Delhi",
    "DN": "Dadra and Nagar Haveli",
    "GA": "Goa",
    "GJ": "Gujarat",
    "HP": "Himachal Pradesh",
    "HR": "Haryana",
    "JH": "Jharkhand",
    "JK": "Jammu and Kashmir",
    "KA": "Karnataka",
    "KL": "Kerala",
    "LA": "Ladakh",
    "LD": "Lakshadweep",
    "MH": "Maharashtra",
    "ML": "Meghalaya",
    "MN": "Manipur",
    "MP": "Madhya Pradesh",
    "MZ": "Mizoram",
    "NL": "Nagaland",
    "OD": "Odisha",
    "OR": "Odisha",
    "PB": "Punjab",
    "PY": "Puducherry",
    "RJ": "Rajasthan",
    "SK": "Sikkim",
    "TG": "Telangana",
    "TN": "Tamil Nadu",
    "TR": "Tripura",
    "TS": "Telangana",
    "UK": "Uttarakhand",
    "UP": "Uttar Pradesh",
    "UR": "Uttarakhand",
    "UT": "Uttarakhand",
    "WB": "West Bengal",
}

CIN_COMPANY_CLASSES: dict[str, str] = {
    "PTC": "Private Limited Company",
    "PLC": "Public Limited Company",
    "OPC": "One Person Company",
    "NPL": "Section 8 / Non-Profit Company",
    "GAP": "Government Company (Public/Autonomous)",
    "GOI": "Government of India Undertaking",
    "SGC": "State Government Company",
    "FTC": "Foreign Company Subsidiary",
    "FLC": "Foreign Company Liaison",
    "ULT": "Unlimited Liability Company",
    "GAT": "Guarantee Association",
}

GST_STATE_CODES: dict[str, str] = {
    "01": "Jammu and Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "25": "Daman and Diu (Merged)",
    "26": "Dadra and Nagar Haveli and Daman and Diu",
    "27": "Maharashtra",
    "28": "Andhra Pradesh (Pre-division)",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman and Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
    "99": "Centre Jurisdiction",
}

PAN_ENTITY_TYPES: dict[str, str] = {
    "P": "Individual / Sole Proprietor",
    "C": "Company",
    "H": "Hindu Undivided Family (HUF)",
    "F": "Partnership Firm / LLP",
    "A": "Association of Persons (AOP)",
    "T": "Trust",
    "B": "Body of Individuals (BOI)",
    "L": "Local Authority",
    "J": "Artificial Juridical Person",
    "G": "Government Agency",
}

FREE_WEBMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.co.in",
        "yahoo.in",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "msn.com",
        "icloud.com",
        "me.com",
        "proton.me",
        "protonmail.com",
        "rediffmail.com",
        "zohomail.in",
        "aol.com",
        "gmx.com",
        "yandex.com",
    }
)

DISPOSABLE_EMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        "mailinator.com",
        "yopmail.com",
        "guerrillamail.com",
        "10minutemail.com",
        "temp-mail.org",
        "tempmail.com",
        "trashmail.com",
        "sharklasers.com",
        "throwawaymail.com",
    }
)

_GSTIN_MOD36_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_CIN_RE = re.compile(r"^([LU])(\d{5})([A-Z]{2})(\d{4})([A-Z]{3})(\d{6})$")
_LLPIN_RE = re.compile(r"^([A-Z]{3})-?(\d{4})$")
_GSTIN_RE = re.compile(r"^(\d{2})([A-Z]{5}\d{4}[A-Z])([1-9A-Z])(Z)([0-9A-Z])$")
_UDYAM_RE = re.compile(r"^UDYAM-([A-Z]{2})-(\d{2})-(\d{7})$")
_EMAIL_RE = re.compile(r"^[^@\s]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})$")


@dataclass
class IdentifierValidationResult:
    """Structured validation outcome preserving format vs registry verification boundary."""

    identifier_type: str
    raw_value: str
    normalized_value: str
    format_valid: bool
    checksum_valid: bool | None = None
    registry_verified: bool = False  # Always False without an authorized live registry response
    parsed_fields: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    limitation_note: str = (
        "Deterministic structure/checksum validation does NOT prove active MCA/GST/government registration."
    )


def validate_cin(raw_value: str) -> IdentifierValidationResult:
    """Validate Indian 21-character MCA Corporate Identification Number (CIN)."""
    cleaned = re.sub(r"\s+", "", (raw_value or "")).upper()
    m = _CIN_RE.fullmatch(cleaned)
    if not m:
        return IdentifierValidationResult(
            identifier_type="cin",
            raw_value=raw_value,
            normalized_value=cleaned,
            format_valid=False,
            errors=["CIN must match the 21-character MCA format (e.g., L17110MH1973PLC019786)."],
        )

    listing_flag, nic_code, state_code, year_str, company_class, seq_num = m.groups()
    year_val = int(year_str)
    max_year = datetime.now(timezone.utc).year + 1
    errors: list[str] = []
    if state_code not in INDIAN_ROC_STATES:
        errors.append(f"Unrecognized RoC state/UT code '{state_code}'.")
    if year_val < 1850 or year_val > max_year:
        errors.append(f"Incorporation year '{year_val}' is outside plausible bounds (1850..{max_year}).")

    parsed = {
        "listing_status": "Listed" if listing_flag == "L" else "Unlisted",
        "nic_industry_code": nic_code,
        "roc_state_code": state_code,
        "roc_state_name": INDIAN_ROC_STATES.get(state_code),
        "incorporation_year": year_val,
        "company_class_code": company_class,
        "company_class_label": CIN_COMPANY_CLASSES.get(company_class, "Registered Corporate Entity"),
        "roc_sequence_number": seq_num,
    }
    return IdentifierValidationResult(
        identifier_type="cin",
        raw_value=raw_value,
        normalized_value=cleaned,
        format_valid=(len(errors) == 0),
        registry_verified=False,
        parsed_fields=parsed,
        errors=errors,
    )


def validate_llpin(raw_value: str) -> IdentifierValidationResult:
    """Validate Indian MCA LLP Identification Number (LLPIN)."""
    cleaned_raw = re.sub(r"\s+", "", (raw_value or "")).upper()
    m = _LLPIN_RE.fullmatch(cleaned_raw)
    if not m:
        return IdentifierValidationResult(
            identifier_type="llpin",
            raw_value=raw_value,
            normalized_value=cleaned_raw,
            format_valid=False,
            errors=["LLPIN must match 7-character MCA format such as AAA-1234."],
        )
    prefix, num = m.groups()
    normalized = f"{prefix}-{num}"
    return IdentifierValidationResult(
        identifier_type="llpin",
        raw_value=raw_value,
        normalized_value=normalized,
        format_valid=True,
        registry_verified=False,
        parsed_fields={"prefix": prefix, "sequence": num, "entity_type": "Limited Liability Partnership (LLP)"},
    )


def compute_gstin_check_digit(first_14: str) -> str:
    """Calculate the official Indian GSTIN MOD-36 weighted check character for characters 1..14."""
    clean = first_14.upper()
    if len(clean) != 14 or any(ch not in _GSTIN_MOD36_ALPHABET for ch in clean):
        raise ValueError("First 14 characters of GSTIN must be alphanumeric.")
    total = 0
    for idx, ch in enumerate(clean):
        val = _GSTIN_MOD36_ALPHABET.index(ch)
        factor = 2 if (idx % 2 == 1) else 1
        prod = val * factor
        total += (prod // 36) + (prod % 36)
    rem = total % 36
    check_val = (36 - rem) % 36
    return _GSTIN_MOD36_ALPHABET[check_val]


def validate_gstin(raw_value: str) -> IdentifierValidationResult:
    """Validate 15-character Indian GSTIN structure, state code, PAN constitution, and MOD-36 checksum."""
    cleaned = re.sub(r"\s+", "", (raw_value or "")).upper()
    m = _GSTIN_RE.fullmatch(cleaned)
    if not m:
        return IdentifierValidationResult(
            identifier_type="gstin",
            raw_value=raw_value,
            normalized_value=cleaned,
            format_valid=False,
            checksum_valid=False,
            errors=["GSTIN must match 15-character format (e.g., 29AABCI1681G1Z5)."],
        )

    state_code, embedded_pan, entity_reg_num, z_char, supplied_check = m.groups()
    errors: list[str] = []
    if state_code not in GST_STATE_CODES:
        errors.append(f"Invalid Indian GST state code '{state_code}'.")

    expected_check = compute_gstin_check_digit(cleaned[:14])
    checksum_ok = supplied_check == expected_check
    if not checksum_ok:
        errors.append(
            f"GSTIN MOD-36 checksum mismatch (got '{supplied_check}', expected '{expected_check}')."
        )

    pan_type_char = embedded_pan[3]
    parsed = {
        "state_code": state_code,
        "state_name": GST_STATE_CODES.get(state_code),
        "pan_entity_code": pan_type_char,
        "pan_entity_constitution": PAN_ENTITY_TYPES.get(pan_type_char, "Other Entity"),
        "state_registration_index": entity_reg_num,
        "default_marker": z_char,
        "checksum_char": supplied_check,
        "expected_checksum_char": expected_check,
    }
    return IdentifierValidationResult(
        identifier_type="gstin",
        raw_value=raw_value,
        normalized_value=cleaned,
        format_valid=(state_code in GST_STATE_CODES and checksum_ok),
        checksum_valid=checksum_ok,
        registry_verified=False,
        parsed_fields=parsed,
        errors=errors,
    )


def validate_udyam(raw_value: str) -> IdentifierValidationResult:
    """Validate Indian MSME Udyam Registration Number (`UDYAM-XX-00-0000000`)."""
    cleaned = re.sub(r"\s+", "", (raw_value or "")).upper()
    m = _UDYAM_RE.fullmatch(cleaned)
    if not m:
        return IdentifierValidationResult(
            identifier_type="udyam",
            raw_value=raw_value,
            normalized_value=cleaned,
            format_valid=False,
            errors=["Udyam number must match UDYAM-XX-00-0000000."],
        )
    state_code, district_code, seq = m.groups()
    errors = []
    if state_code not in INDIAN_ROC_STATES:
        errors.append(f"Unrecognized Udyam state code '{state_code}'.")
    return IdentifierValidationResult(
        identifier_type="udyam",
        raw_value=raw_value,
        normalized_value=cleaned,
        format_valid=(len(errors) == 0),
        registry_verified=False,
        parsed_fields={
            "state_code": state_code,
            "state_name": INDIAN_ROC_STATES.get(state_code),
            "district_code": district_code,
            "sequence": seq,
        },
        errors=errors,
    )


def normalize_domain(domain_or_url: str) -> str:
    """Extract normalized lowercase domain from URL or bare domain string."""
    raw = (domain_or_url or "").strip().lower()
    if "://" in raw:
        from urllib.parse import urlparse

        raw = (urlparse(raw).hostname or "").strip().lower()
    raw = raw.split("/", 1)[0].split(":", 1)[0].strip(".")
    if raw.startswith("www.") and raw.count(".") >= 2:
        raw = raw[4:]
    return raw


def _levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (ca != cb)))
        prev = curr
    return prev[-1]


def detect_lookalike_domain(
    candidate_domain: str,
    reference_domains: list[str] | None = None,
) -> dict[str, Any]:
    """Detect punycode homoglyphs, typo-squats, and hiring/career suffix impersonation domains."""
    cand = normalize_domain(candidate_domain)
    warnings: list[str] = []
    impersonated_target: str | None = None

    if not cand:
        return {"domain": cand, "is_lookalike": False, "warnings": [], "impersonated_target": None}

    is_punycode = "xn--" in cand or any(ord(ch) > 127 for ch in cand)
    if is_punycode:
        warnings.append("Domain contains Internationalized/Punycode (IDN) characters that may mask homoglyphs.")

    cand_label = cand.split(".", 1)[0]
    cand_norm_confusable = (
        cand_label.replace("0", "o")
        .replace("1", "l")
        .replace("rn", "m")
        .replace("vv", "w")
    )

    hiring_tokens = ("career", "careers", "hiring", "jobs", "recruit", "recruitment", "hr", "offer", "portal")

    for ref in reference_domains or []:
        ref_clean = normalize_domain(ref)
        if not ref_clean or ref_clean == cand or cand.endswith(f".{ref_clean}"):
            continue
        ref_label = ref_clean.split(".", 1)[0]
        # Typo-squat / character distance check on brand stem (exact match on TLD swap or dist <= 2)
        if cand_label == ref_label and cand != ref_clean:
            impersonated_target = ref_clean
            warnings.append(
                f"Domain '{cand}' uses an identical stem to official domain '{ref_clean}' under a different TLD."
            )
            break
        if len(ref_label) >= 4 and (
            _levenshtein(cand_label, ref_label) <= 2 or cand_norm_confusable == ref_label
        ):
            impersonated_target = ref_clean
            warnings.append(
                f"Domain '{cand}' visually resembles official domain '{ref_clean}' (possible typosquat/lookalike)."
            )
            break
        if len(ref_label) >= 3 and ref_label in cand_label:
            if any(tok in cand_label for tok in hiring_tokens):
                impersonated_target = ref_clean
                warnings.append(
                    f"Domain '{cand}' combines brand stem '{ref_label}' with recruitment keywords outside official '{ref_clean}'."
                )
                break

    return {
        "domain": cand,
        "is_punycode": is_punycode,
        "is_lookalike": bool(impersonated_target or is_punycode),
        "impersonated_target": impersonated_target,
        "warnings": warnings,
    }


def analyze_email_domain(
    email: str,
    *,
    official_company_domain: str | None = None,
) -> dict[str, Any]:
    """Classify email domain ownership cleanly without claiming employment proof."""
    cleaned = (email or "").strip().lower()
    m = _EMAIL_RE.fullmatch(cleaned)
    if not m:
        return {
            "valid_syntax": False,
            "domain": None,
            "domain_kind": "invalid",
            "matches_official_domain": False,
            "warnings": ["Email address syntax is invalid."],
        }

    domain = normalize_domain(m.group(1))
    official = normalize_domain(official_company_domain or "")
    warnings: list[str] = []

    if domain in DISPOSABLE_EMAIL_DOMAINS:
        kind = "disposable"
        warnings.append(f"Sender uses disposable email provider '{domain}'.")
    elif domain in FREE_WEBMAIL_DOMAINS:
        kind = "free_webmail"
        warnings.append(
            f"Sender uses consumer webmail '{domain}' instead of a verified corporate domain."
        )
    else:
        kind = "custom_domain"

    matches_official = False
    if official:
        matches_official = domain == official or domain.endswith(f".{official}")
        if not matches_official and kind == "custom_domain":
            lookalike = detect_lookalike_domain(domain, [official])
            warnings.extend(lookalike["warnings"])
            if not lookalike["warnings"]:
                warnings.append(
                    f"Sender email domain '{domain}' differs from claimed company domain '{official}'."
                )

    return {
        "valid_syntax": True,
        "email": cleaned,
        "domain": domain,
        "domain_kind": kind,
        "matches_official_domain": matches_official,
        "warnings": warnings,
    }
