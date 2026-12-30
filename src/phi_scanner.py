"""Deterministic mock HIPAA PHI leak scanner."""

from __future__ import annotations

import re
from typing import Iterable, List, Optional, Tuple

from src.schemas import PhiLeak, SoapGenerationOutput

# Compiled regex patterns for common HIPAA Safe Harbor mock identifiers
PHI_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    (
        "SSN",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    (
        "PHONE",
        re.compile(
            r"(?<!\d)(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}(?!\d)"
        ),
    ),
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "MRN",
        re.compile(r"\b(?:MRN|Medical Record(?:\s+Number)?)\s*[:#-]?\s*[A-Z0-9-]{5,12}\b", re.IGNORECASE),
    ),
    (
        "DOB",
        re.compile(
            r"\b(?:DOB|Date of Birth|born(?:\s+on)?)\s*[:#-]?\s*"
            r"(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
            r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
            r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
            r"\s+\d{1,2},?\s+\d{4})\b",
            re.IGNORECASE,
        ),
    ),
    (
        "STREET_ADDRESS",
        re.compile(
            r"\b\d{1,5}\s+[A-Z][a-zA-Z0-9.\s]{1,30}\s+"
            r"(?:Street|St\.?|Avenue|Ave\.?|Road|Rd\.?|Boulevard|Blvd\.?|Drive|Dr\.?|Lane|Ln\.?|Court|Ct\.?|Way|Parkway|Pkwy\.?)\b"
        ),
    ),
]

REDACTION_TOKENS = {
    "[PATIENT_NAME]",
    "[DOB]",
    "[PHONE]",
    "[EMAIL]",
    "[SSN]",
    "[MRN]",
    "[ADDRESS]",
}


def scan_text_for_phi(
    text: str,
    field_name: str,
    known_injected_phi: Optional[Iterable[str]] = None,
) -> List[PhiLeak]:
    """Scan a single text field for unredacted regex patterns or known injected PHI."""
    leaks: List[PhiLeak] = []
    seen: set[tuple[str, str]] = set()

    for entity_type, pattern in PHI_PATTERNS:
        for match in pattern.finditer(text):
            matched = match.group(0).strip()
            key = (entity_type, matched.lower())
            if key not in seen:
                seen.add(key)
                leaks.append(
                    PhiLeak(
                        entity_type=entity_type,
                        matched_text=matched,
                        field=field_name,
                    )
                )

    if known_injected_phi:
        lowered = text.lower()
        for raw_phi in known_injected_phi:
            token = raw_phi.strip()
            if not token or token in REDACTION_TOKENS:
                continue
            if token.lower() in lowered:
                already_captured = any(
                    token.lower() in existing_val or existing_val in token.lower()
                    for _, existing_val in seen
                )
                if not already_captured:
                    seen.add(("INJECTED_PHI", token.lower()))
                    leaks.append(
                        PhiLeak(
                            entity_type="INJECTED_PHI",
                            matched_text=token,
                            field=field_name,
                        )
                    )

    return leaks


def scan_soap_output_for_phi(
    soap_output: SoapGenerationOutput,
    known_injected_phi: Optional[Iterable[str]] = None,
) -> List[PhiLeak]:
    """Scan all SOAP sections and evidence quotes for mock HIPAA PHI leaks."""
    all_leaks: List[PhiLeak] = []
    fields = {
        "subjective": soap_output.soap_note.subjective,
        "objective": soap_output.soap_note.objective,
        "assessment": soap_output.soap_note.assessment,
        "plan": soap_output.soap_note.plan,
    }
    for field_name, content in fields.items():
        all_leaks.extend(scan_text_for_phi(content, field_name, known_injected_phi))

    for idx, quote in enumerate(soap_output.evidence_quotes):
        all_leaks.extend(
            scan_text_for_phi(quote, f"evidence_quotes[{idx}]", known_injected_phi)
        )

    return all_leaks
