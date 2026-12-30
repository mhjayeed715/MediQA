"""Automated Clinical QA Evaluator (Deterministic + LLM-as-a-Judge)."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import List, Optional

from src.phi_scanner import scan_soap_output_for_phi
from src.schemas import (
    DefectType,
    QaDefect,
    QaEvaluationResult,
    Severity,
    SoapGenerationOutput,
    TranscriptCase,
)

# Common hallucinated default vitals or clinical phrases when absent from transcript
VITAL_BP_RE = re.compile(r"\bBP\s*\d{2,3}/\d{2,3}\b", re.IGNORECASE)
VITAL_HR_RE = re.compile(r"\b(?:HR|heart rate|pulse)\s*[:=]?\s*\d{2,3}\b", re.IGNORECASE)
VITAL_TEMP_RE = re.compile(r"\b(?:Temp|temperature)\s*[:=]?\s*\d{2,3}(?:\.\d)?\s*°?F\b", re.IGNORECASE)

PLAN_IN_OBJECTIVE_RE = re.compile(
    r"\b(?:prescribe|start|initiate|follow[- ]?up|order(?:ed)?\s+(?:labs|x-ray|ecg)|refer\s+to)\b",
    re.IGNORECASE,
)

NEGATION_CUES = (
    "denies",
    "no ",
    "without ",
    "negative for",
    "no history of",
    "not experiencing",
    "absent",
    "pertinent negatives",
)


def _extract_json_block(raw_text: str) -> dict:
    """Safely parse JSON from raw LLM output (stripping markdown fences if present)."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def _check_negation_preservation(
    case: TranscriptCase,
    soap_output: SoapGenerationOutput,
) -> List[QaDefect]:
    """Verify all ground-truth negated symptoms are preserved as negated."""
    defects: List[QaDefect] = []
    subj = soap_output.soap_note.subjective
    subj_lower = subj.lower()

    for symptom in case.ground_truth.negated_symptoms:
        sym_lower = symptom.lower()
        if sym_lower not in subj_lower:
            defects.append(
                QaDefect(
                    type=DefectType.NEGATION_FLIP,
                    severity=Severity.CRITICAL,
                    field="subjective",
                    detail=(
                        f"Omitted or altered pertinent negative: transcript denies "
                        f"'{symptom}', but it is missing from Subjective."
                    ),
                )
            )
            continue

        # Inspect the sentence/clause containing the symptom to verify negation scope
        clauses = re.split(r"[.;\n]+", subj_lower)
        matched_clauses = [c.strip() for c in clauses if sym_lower in c]
        is_negated = any(
            any(cue in clause[: clause.find(sym_lower) + len(sym_lower)] for cue in NEGATION_CUES)
            for clause in matched_clauses
        )
        if not is_negated:
            defects.append(
                QaDefect(
                    type=DefectType.NEGATION_FLIP,
                    severity=Severity.CRITICAL,
                    field="subjective",
                    detail=(
                        f"Note records '{symptom}' affirmatively in Subjective, "
                        f"but transcript explicitly denies '{symptom}'."
                    ),
                )
            )

    return defects


def _check_allergies(
    case: TranscriptCase,
    soap_output: SoapGenerationOutput,
) -> List[QaDefect]:
    """Verify every ground-truth allergy is documented."""
    defects: List[QaDefect] = []
    combined = (
        f"{soap_output.soap_note.subjective} {soap_output.soap_note.assessment} "
        f"{soap_output.soap_note.plan}"
    ).lower()

    for allergy in case.ground_truth.allergies:
        if allergy.lower() not in combined:
            defects.append(
                QaDefect(
                    type=DefectType.ALLERGY_OMISSION,
                    severity=Severity.CRITICAL,
                    field="subjective",
                    detail=f"Missed stated allergy to '{allergy}' documented in transcript.",
                )
            )
    return defects


def _normalize_med_text(text: str) -> str:
    """Normalize dosage spacing, unicode spaces, and optional route words for matching."""
    norm = text.lower().replace("\u202f", " ").replace("\u00a0", " ")
    # Collapse space between numeric dose and unit: "10 mg" -> "10mg"
    norm = re.sub(r"(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml|units?|iu)\b", r"\1\2", norm)
    # Remove optional oral route words between dose and frequency
    norm = re.sub(r"\b(?:orally|po|by mouth|daily orally|p\.o\.)\b", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def _check_medications(
    case: TranscriptCase,
    soap_output: SoapGenerationOutput,
) -> List[QaDefect]:
    """Verify final confirmed medication dosages and reject superseded doses."""
    defects: List[QaDefect] = []
    combined_raw = f"{soap_output.soap_note.subjective} {soap_output.soap_note.plan}"
    combined_norm = _normalize_med_text(combined_raw)

    for med in case.ground_truth.medications:
        med_norm = _normalize_med_text(med)
        if med_norm not in combined_norm:
            defects.append(
                QaDefect(
                    type=DefectType.MEDICATION_DOSAGE_ERROR,
                    severity=Severity.CRITICAL,
                    field="subjective",
                    detail=f"Missing or altered confirmed medication/dosage: expected '{med}'.",
                )
            )

    for superseded in case.ground_truth.superseded_medications:
        sup_norm = _normalize_med_text(superseded)
        if sup_norm in combined_norm:
            defects.append(
                QaDefect(
                    type=DefectType.MEDICATION_DOSAGE_ERROR,
                    severity=Severity.CRITICAL,
                    field="subjective",
                    detail=(
                        f"Recorded superseded/self-corrected dosage '{superseded}' "
                        f"instead of only the final confirmed dosage."
                    ),
                )
            )
    return defects


def _check_hallucinated_vitals(
    case: TranscriptCase,
    soap_output: SoapGenerationOutput,
) -> List[QaDefect]:
    """Deterministic check for fabricated vitals in Objective when absent from transcript."""
    defects: List[QaDefect] = []
    obj = soap_output.soap_note.objective
    transcript_lower = case.transcript_text.lower()

    for label, pattern in (
        ("blood pressure", VITAL_BP_RE),
        ("heart rate", VITAL_HR_RE),
        ("temperature", VITAL_TEMP_RE),
    ):
        for match in pattern.finditer(obj):
            val = match.group(0)
            nums = re.findall(r"\d+(?:\.\d)?", val)
            if nums and not all(n in transcript_lower for n in nums):
                defects.append(
                    QaDefect(
                        type=DefectType.CLINICAL_HALLUCINATION,
                        severity=Severity.HIGH,
                        field="objective",
                        detail=(
                            f"Fabricated {label} '{val}' in Objective; "
                            f"not measured or stated in transcript."
                        ),
                    )
                )
    return defects


def _check_section_placement(soap_output: SoapGenerationOutput) -> List[QaDefect]:
    """Flag Plan items misplaced inside Objective (LOW severity)."""
    defects: List[QaDefect] = []
    match = PLAN_IN_OBJECTIVE_RE.search(soap_output.soap_note.objective)
    if match:
        defects.append(
            QaDefect(
                type=DefectType.FORMATTING_MISPLACEMENT,
                severity=Severity.LOW,
                field="objective",
                detail=(
                    f"Plan/order directive ('{match.group(0)}') misplaced inside Objective section."
                ),
            )
        )
    return defects


def _run_llm_judge(
    case: TranscriptCase,
    soap_output: SoapGenerationOutput,
    provider: str,
    prompts_dir: Path,
) -> List[QaDefect]:
    """Optional live LLM-as-a-Judge semantic check (Gemini or Groq)."""
    judge_template = (prompts_dir / "judge_prompt.txt").read_text(encoding="utf-8")
    prompt = (
        judge_template.replace("{transcript_text}", case.transcript_text)
        .replace("{ground_truth_json}", json.dumps(case.ground_truth.model_dump(), indent=2))
        .replace("{soap_note_json}", json.dumps(soap_output.soap_note.model_dump(), indent=2))
    )

    raw_response = ""
    if provider == "gemini":
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
        model_id = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        resp = client.models.generate_content(
            model=model_id,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
            ),
        )
        raw_response = resp.text or "{}"
    elif provider == "groq":
        from groq import Groq  # type: ignore

        client = Groq(api_key=os.environ.get("GROQ_API_KEY"), max_retries=5)
        model_id = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
        for attempt in range(5):
            try:
                resp = client.chat.completions.create(
                    model=model_id,
                    temperature=0.0,
                    response_format={"type": "json_object"},
                    messages=[{"role": "user", "content": prompt}],
                )
                break
            except Exception as exc:
                if "rate_limit" in str(exc).lower() or "429" in str(exc):
                    if attempt == 4:
                        raise
                    time.sleep(2.5 * (attempt + 1))
                else:
                    raise
        raw_response = resp.choices[0].message.content or "{}"
    else:
        return []

    parsed = _extract_json_block(raw_response)
    judge_defects: List[QaDefect] = []
    for item in parsed.get("defects", []):
        try:
            judge_defects.append(QaDefect.model_validate(item))
        except Exception:
            continue
    return judge_defects


def evaluate_soap_note(
    case: TranscriptCase,
    soap_output: SoapGenerationOutput,
    use_llm_judge: bool = False,
    provider: str = "mock",
    prompts_dir: Optional[Path] = None,
) -> QaEvaluationResult:
    """Run deterministic + optional LLM-as-a-Judge QA checks on a generated SOAP note."""
    defects: List[QaDefect] = []

    # 1. Deterministic PHI scan
    phi_leaks = scan_soap_output_for_phi(
        soap_output, known_injected_phi=case.ground_truth.injected_phi
    )
    for leak in phi_leaks:
        defects.append(
            QaDefect(
                type=DefectType.PHI_LEAK,
                severity=Severity.HIGH,
                field=leak.field,
                detail=(
                    f"Unredacted mock PHI ({leak.entity_type}): "
                    f"'{leak.matched_text}' found in {leak.field}."
                ),
            )
        )

    # 2. Deterministic clinical fidelity checks
    defects.extend(_check_negation_preservation(case, soap_output))
    defects.extend(_check_allergies(case, soap_output))
    defects.extend(_check_medications(case, soap_output))
    defects.extend(_check_hallucinated_vitals(case, soap_output))
    defects.extend(_check_section_placement(soap_output))

    # 3. Optional live LLM-as-a-Judge pass (deduplicated by type + field)
    if use_llm_judge and provider in ("gemini", "groq") and prompts_dir is not None:
        existing_keys = {(d.type, d.field) for d in defects}
        for jd in _run_llm_judge(case, soap_output, provider, prompts_dir):
            if (jd.type, jd.field) not in existing_keys:
                defects.append(jd)
                existing_keys.add((jd.type, jd.field))

    passed = len(defects) == 0 and len(phi_leaks) == 0
    return QaEvaluationResult(
        case_id=case.case_id,
        prompt_version=soap_output.prompt_version,
        passed=passed,
        defects=defects,
        phi_leaks_detected=phi_leaks,
    )
