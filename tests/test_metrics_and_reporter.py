"""Unit tests for metric aggregation, A/B comparison, and bug report generation."""

import unittest
from pathlib import Path

from src.cli import main
from src.loader import load_transcripts
from src.metrics import compare_prompts, compute_prompt_metrics
from src.schemas import DefectType, QaDefect, QaEvaluationResult, Severity, TranscriptCase

ROOT = Path(__file__).resolve().parent.parent


class TestMetricsAndPipelineE2E(unittest.TestCase):
    def test_metric_aggregator_and_delta(self):
        cases = {
            "CASE_001": TranscriptCase(
                case_id="CASE_001",
                category="Standard Visit",
                specialty="Primary Care",
                transcript_text="Doctor: Any fever? Patient: No fever.",
            )
        }
        v1 = [
            QaEvaluationResult(
                case_id="CASE_001",
                prompt_version="v1_baseline",
                passed=False,
                defects=[
                    QaDefect(
                        type=DefectType.CLINICAL_HALLUCINATION,
                        severity=Severity.HIGH,
                        field="objective",
                        detail="Fabricated BP 120/80.",
                    )
                ],
            )
        ]
        v2 = [
            QaEvaluationResult(
                case_id="CASE_001",
                prompt_version="v2_hardened",
                passed=True,
                defects=[],
            )
        ]
        m1 = compute_prompt_metrics("v1_baseline", v1, cases)
        m2 = compute_prompt_metrics("v2_hardened", v2, cases)
        comp = compare_prompts(m1, m2, mode="mock")

        self.assertEqual(m1.pass_rate_pct, 0.0)
        self.assertEqual(m2.pass_rate_pct, 100.0)
        self.assertEqual(comp.pass_rate_delta_pp, 100.0)
        self.assertEqual(comp.hallucination_reduction_pp, 100.0)
        self.assertEqual(comp.defect_reduction_pct, 100.0)

    def test_full_20_case_mock_ab_benchmark(self):
        dataset = ROOT / "data" / "synthetic_transcripts.jsonl"
        cases = load_transcripts(dataset)
        self.assertEqual(len(cases), 20)

        rc = main(["--ab-test", "--mock", "--dataset", str(dataset)])
        self.assertEqual(rc, 0)
        self.assertTrue((ROOT / "docs" / "qa_comparison_report.md").exists())
        self.assertTrue((ROOT / "docs" / "qa_comparison_report.html").exists())
        self.assertTrue((ROOT / "outputs" / "benchmark_summary.json").exists())
        self.assertTrue((ROOT / "outputs" / "bug_reports" / "all_bug_reports.md").exists())


if __name__ == "__main__":
    unittest.main()
