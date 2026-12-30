"""Prompt A/B benchmark metric aggregation and delta computation."""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Sequence

from src.schemas import (
    BenchmarkComparison,
    DefectType,
    PromptMetrics,
    QaEvaluationResult,
    Severity,
    TranscriptCase,
)


def compute_prompt_metrics(
    prompt_version: str,
    qa_results: Sequence[QaEvaluationResult],
    cases_by_id: Dict[str, TranscriptCase],
) -> PromptMetrics:
    """Compute KPIs and defect counts across a batch of QA results."""
    total = len(qa_results)
    if total == 0:
        raise ValueError("Cannot compute metrics on an empty QA result list.")

    passed = sum(1 for r in qa_results if r.passed)
    all_defects = [d for r in qa_results for d in r.defects]
    type_counts = Counter(d.type.value for d in all_defects)

    critical_count = sum(1 for d in all_defects if d.severity == Severity.CRITICAL)
    high_count = sum(1 for d in all_defects if d.severity == Severity.HIGH)
    low_count = sum(1 for d in all_defects if d.severity == Severity.LOW)

    hallucination_cases = sum(
        1
        for r in qa_results
        if any(d.type == DefectType.CLINICAL_HALLUCINATION for d in r.defects)
    )
    omission_cases = sum(
        1
        for r in qa_results
        if any(
            d.type
            in (
                DefectType.ALLERGY_OMISSION,
                DefectType.MEDICATION_DOSAGE_ERROR,
                DefectType.OMISSION,
            )
            for d in r.defects
        )
    )
    negation_flip_cases = sum(
        1
        for r in qa_results
        if any(d.type == DefectType.NEGATION_FLIP for d in r.defects)
    )
    phi_leak_cases = sum(
        1
        for r in qa_results
        if r.phi_leaks_detected
        or any(d.type == DefectType.PHI_LEAK for d in r.defects)
    )

    # Negation accuracy measured over cases containing negated symptoms (or total if none)
    negation_applicable = sum(
        1
        for r in qa_results
        if cases_by_id.get(r.case_id)
        and cases_by_id[r.case_id].ground_truth.negated_symptoms
    )
    neg_denom = negation_applicable if negation_applicable > 0 else total
    negation_accuracy_pct = round(
        max(0.0, (neg_denom - negation_flip_cases) / neg_denom * 100.0), 1
    )

    return PromptMetrics(
        prompt_version=prompt_version,
        total_cases=total,
        passed_cases=passed,
        pass_rate_pct=round(passed / total * 100.0, 1),
        total_defects=len(all_defects),
        critical_defects=critical_count,
        high_defects=high_count,
        low_defects=low_count,
        hallucination_cases=hallucination_cases,
        hallucination_rate_pct=round(hallucination_cases / total * 100.0, 1),
        omission_cases=omission_cases,
        critical_omission_rate_pct=round(omission_cases / total * 100.0, 1),
        negation_flip_cases=negation_flip_cases,
        negation_accuracy_pct=negation_accuracy_pct,
        phi_leak_cases=phi_leak_cases,
        phi_clean_rate_pct=round((total - phi_leak_cases) / total * 100.0, 1),
        defects_by_type=dict(sorted(type_counts.items())),
    )


def compare_prompts(
    baseline: PromptMetrics,
    candidate: PromptMetrics,
    mode: str = "mock",
) -> BenchmarkComparison:
    """Compute delta metrics comparing Prompt v1 baseline against Prompt v2 hardened."""
    pass_rate_delta = round(candidate.pass_rate_pct - baseline.pass_rate_pct, 1)
    hallucination_reduction = round(
        baseline.hallucination_rate_pct - candidate.hallucination_rate_pct, 1
    )
    if baseline.total_defects > 0:
        defect_reduction_pct = round(
            (baseline.total_defects - candidate.total_defects)
            / baseline.total_defects
            * 100.0,
            1,
        )
    else:
        defect_reduction_pct = 0.0

    return BenchmarkComparison(
        baseline=baseline,
        candidate=candidate,
        pass_rate_delta_pp=pass_rate_delta,
        hallucination_reduction_pp=hallucination_reduction,
        defect_reduction_pct=defect_reduction_pct,
        mode=mode,
    )
