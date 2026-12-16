"""Checks that run before a question is sent to the model.

Designed for Harbourline's DPO requirements:
- Block tenant personal data (names with titles, addresses, postcodes,
  tenancy refs, phone numbers, emails, dates of birth) before API dispatch.
- Err on the side of caution, while allowing anonymous vulnerability or
  health details (e.g. '3-month-old baby', 'asthma', 'aged 70').
"""

from __future__ import annotations

import re

# Harbourline tenancy reference: HL- followed by 6 digits (ARR 3.4)
_TENANCY_REF_RE = re.compile(r"\bHL[-\s]?\d{6}\b", re.IGNORECASE)

# Standard UK postcode (e.g. SW1A 1AA, E14 9GE, M1 1AE)
_UK_POSTCODE_RE = re.compile(
    r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b", re.IGNORECASE
)

# Email address (ignore Harbourline's own fictional .example addresses if ever pasted)
_EMAIL_RE = re.compile(
    r"\b[A-Z0-9._%+-]+@(?!harbourline\.example\b)[A-Z0-9.-]+\.[A-Z]{2,}\b",
    re.IGNORECASE,
)

# UK phone numbers: mobile (07...), geographic/non-geo (01/02/03...), or +44
# Deliberately excludes emergency/helpline numbers (999, 0800, 0808)
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+44\s?|0)(?:7\d{3}|[123]\d{2,3})[\s.-]?\d{3}[\s.-]?\d{3,4}(?!\d)"
)

# Dates of birth / numeric dates (DD/MM/YYYY, DD-MM-YYYY, or 'DOB' / 'born on')
_DOB_RE = re.compile(
    r"\b(?:\d{1,2}[/-]\d{1,2}[/-](?:19|20)\d{2}|(?:dob|date of birth|born on)\b)",
    re.IGNORECASE,
)

# House/flat number followed by a street type (e.g. '42 Oak Road', 'Flat 3, High Street')
_ADDRESS_RE = re.compile(
    r"\b(?:flat\s+\d+[a-z]?[\s,]+)?\d{1,4}[a-z]?\s+(?:[A-Z][a-z]+\s+){1,3}"
    r"(?:Road|Rd|Street|St|Avenue|Ave|Lane|Ln|Close|Cl|Drive|Dr|Way|Place|Pl|"
    r"Gardens|Gdns|Court|Ct|Terrace|Crescent|Cres|Grove|Park|Square|Sq|Walk|Mews)\b",
    re.IGNORECASE,
)

# Personal name cues: titles (Mr/Mrs/Ms/Miss/Dr + Capitalised name) or explicit labels
# Note: Free-text names without titles cannot be caught reliably by regex alone
# (documented as a known limitation in Change Plan Section 7).
_NAME_CUE_RE = re.compile(
    r"\b(?:(?:Mr|Mrs|Ms|Miss|Mx|Dr)\.?\s+[A-Z][a-z]+|"
    r"(?:tenant|caller|resident|named|called)\s*(?::|is)?\s+[A-Z][a-z]+\s+[A-Z][a-z]+)\b"
)


def check_personal_data(text: str) -> list[str]:
    """Return a list of warnings if the text appears to contain tenant personal data.

    An empty list means nothing was found and the question can be sent.
    """
    warnings: list[str] = []

    if _TENANCY_REF_RE.search(text):
        warnings.append("Possible tenancy reference (format HL-000000). Remove before sending.")
    if _UK_POSTCODE_RE.search(text):
        warnings.append("Possible UK postcode. Remove before sending.")
    if _EMAIL_RE.search(text):
        warnings.append("Possible email address. Remove before sending.")
    if _PHONE_RE.search(text):
        warnings.append("Possible phone number. Remove before sending.")
    if _DOB_RE.search(text):
        warnings.append("Possible date of birth. Describe age generally instead (e.g. 'under 5' or 'over 65').")
    if _ADDRESS_RE.search(text):
        warnings.append("Possible street address. Remove the property address before sending.")
    if _NAME_CUE_RE.search(text):
        warnings.append("Possible tenant name. Ask about the situation without naming the person.")

    return warnings
