"""Pydantic v2 data schemas for MediQA pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class DefectType(str, Enum):
    NEGATION_FLIP = "NEGATION_FLIP"
    MEDICATION_DOSAGE_ERROR = "MEDICATION_DOSAGE_ERROR"
    ALLERGY_OMISSION = "ALLERGY_OMISSION"
    CLINICAL_HALLUCINATION = "CLINICAL_HALLUCINATION"
    PHI_LEAK = "PHI_LEAK"
    FORMATTING_MISPLACEMENT = "FORMATTING_MISPLACEMENT"
    OMISSION = "OMISSION"


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    LOW = "LOW"


class GroundTruthFacts(BaseModel):
    """Structured clinical ground truth for automated QA verification."""

    allergies: List[str] = Field(default_factory=list)
    medications: List[str] = Field(default_factory=list)
    superseded_medications: List[str] = Field(default_factory=list)
    negated_symptoms: List[str] = Field(default_factory=list)
    vitals: List[str] = Field(default_factory=list)
    injected_phi: List[str] = Field(default_factory=list)
    expected_assessment_keywords: List[str] = Field(default_factory=list)


class TranscriptCase(BaseModel):
    """Synthetic clinical encounter transcript."""

    case_id: str = Field(..., pattern=r"^CASE_\d{3}$")
    category: str
    specialty: str
    edge_case_tags: List[str] = Field(default_factory=list)
    transcript_text: str = Field(..., min_length=20)
    ground_truth: GroundTruthFacts = Field(default_factory=GroundTruthFacts)


class SoapNote(BaseModel):
    """Structured clinical SOAP note."""

    subjective: str = Field(..., min_length=1)
    objective: str = Field(..., min_length=1)
    assessment: str = Field(..., min_length=1)
    plan: str = Field(..., min_length=1)


class SoapGenerationOutput(BaseModel):
    """Versioned, reproducible SOAP generation payload."""

    case_id: str
    prompt_version: str
    model_id: str
    temperature: float = 0.0
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    soap_note: SoapNote
    evidence_quotes: List[str] = Field(default_factory=list)


class QaDefect(BaseModel):
    """Single defect flagged during QA audit."""

    type: DefectType
    severity: Severity
    field: str
    detail: str


class PhiLeak(BaseModel):
    """Unredacted mock PHI entity found in generated SOAP output."""

    entity_type: str
    matched_text: str
    field: str


class QaEvaluationResult(BaseModel):
    """QA Evaluation Result schema."""

    model_config = ConfigDict(populate_by_name=True)

    case_id: str
    prompt_version: str
    passed: bool = Field(..., alias="pass")
    defects: List[QaDefect] = Field(default_factory=list)
    phi_leaks_detected: List[PhiLeak] = Field(default_factory=list)
    evaluated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class PromptMetrics(BaseModel):
    """Aggregated quality metrics for a single prompt version."""

    prompt_version: str
    total_cases: int
    passed_cases: int
    pass_rate_pct: float
    total_defects: int
    critical_defects: int
    high_defects: int
    low_defects: int
    hallucination_cases: int
    hallucination_rate_pct: float
    omission_cases: int
    critical_omission_rate_pct: float
    negation_flip_cases: int
    negation_accuracy_pct: float
    phi_leak_cases: int
    phi_clean_rate_pct: float
    defects_by_type: Dict[str, int] = Field(default_factory=dict)


class BenchmarkComparison(BaseModel):
    """Prompt v1 vs Prompt v2 A/B delta summary."""

    baseline: PromptMetrics
    candidate: PromptMetrics
    pass_rate_delta_pp: float
    hallucination_reduction_pp: float
    defect_reduction_pct: float
    mode: str = "mock"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class BugReport(BaseModel):
    """Engineering bug report exportable to Jira or Linear."""

    bug_id: str
    title: str
    severity: Severity
    model_id: str
    prompt_version: str
    case_id: str
    defect_type: DefectType
    repro_steps: List[str]
    expected_behavior: str
    actual_behavior: str
    transcript_snippet: str
    root_cause: str
    prompt_diff: str
    verification_status: str
