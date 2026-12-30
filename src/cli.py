"""CLI runner for MediQA SOAP generation, QA evaluation, and A/B benchmarking."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv

from src.evaluator import evaluate_soap_note
from src.generator import generate_soap_note
from src.loader import load_transcripts
from src.metrics import compare_prompts, compute_prompt_metrics
from src.reporter import (
    export_bug_reports,
    render_comparison_html,
    render_comparison_markdown,
)
from src.schemas import QaEvaluationResult, SoapGenerationOutput

ROOT_DIR = Path(__file__).resolve().parent.parent


def _run_single_prompt(
    cases,
    prompt_alias: str,
    provider: str,
    use_llm_judge: bool,
    prompts_dir: Path,
    outputs_dir: Path,
):
    canonical = "v1_baseline" if prompt_alias in ("v1", "v1_baseline") else "v2_hardened"
    short_dir = "v1" if canonical == "v1_baseline" else "v2"
    target_dir = outputs_dir / short_dir
    target_dir.mkdir(parents=True, exist_ok=True)

    soaps: Dict[str, SoapGenerationOutput] = {}
    qa_results: List[QaEvaluationResult] = []

    for case in cases:
        soap = generate_soap_note(
            case=case,
            prompt_version=canonical,
            prompts_dir=prompts_dir,
            provider=provider,
        )
        qa = evaluate_soap_note(
            case=case,
            soap_output=soap,
            use_llm_judge=use_llm_judge,
            provider=provider,
            prompts_dir=prompts_dir,
        )
        soaps[case.case_id] = soap
        qa_results.append(qa)

        (target_dir / f"{case.case_id}.json").write_text(
            json.dumps(soap.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
        (target_dir / f"{case.case_id}_qa.json").write_text(
            json.dumps(qa.model_dump(mode="json", by_alias=True), indent=2),
            encoding="utf-8",
        )

    return soaps, qa_results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="MediQA — Clinical SOAP Note Generator & Automated AI QA Evaluator"
    )
    parser.add_argument(
        "--dataset",
        default=str(ROOT_DIR / "data" / "synthetic_transcripts.jsonl"),
        help="Path to synthetic transcripts JSON/JSONL dataset.",
    )
    parser.add_argument(
        "--prompt",
        choices=["v1", "v2", "v1_baseline", "v2_hardened"],
        default="v2",
        help="Prompt version to run (ignored when --ab-test is set).",
    )
    parser.add_argument(
        "--case",
        default=None,
        help="Optional single Case ID (e.g., CASE_009) to evaluate.",
    )
    parser.add_argument(
        "--ab-test",
        action="store_true",
        help="Run both Prompt v1 and Prompt v2, compute delta metrics, and export QA reports + bug tickets.",
    )
    parser.add_argument(
        "--provider",
        choices=["gemini", "groq", "mock"],
        default=None,
        help="Inference provider (defaults to MEDIQA_PROVIDER env var or 'mock').",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Shortcut for --provider mock (deterministic offline evaluation without API keys).",
    )
    parser.add_argument(
        "--llm-judge",
        action="store_true",
        help="Enable live LLM-as-a-Judge semantic evaluation alongside deterministic checks.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)

    provider = "mock" if args.mock else (args.provider or os.environ.get("MEDIQA_PROVIDER", "mock"))
    prompts_dir = ROOT_DIR / "prompts"
    outputs_dir = ROOT_DIR / "outputs"
    docs_dir = ROOT_DIR / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    cases = load_transcripts(args.dataset, case_id=args.case)
    cases_by_id = {c.case_id: c for c in cases}

    print(f"[MediQA] Loaded {len(cases)} synthetic transcript(s) | provider={provider}")
    print("[MediQA] Notice: 100% synthetic clinical data — zero real PHI.")

    if args.ab_test:
        v1_soaps, v1_qa = _run_single_prompt(
            cases, "v1", provider, args.llm_judge, prompts_dir, outputs_dir
        )
        v2_soaps, v2_qa = _run_single_prompt(
            cases, "v2", provider, args.llm_judge, prompts_dir, outputs_dir
        )

        m1 = compute_prompt_metrics("v1_baseline", v1_qa, cases_by_id)
        m2 = compute_prompt_metrics("v2_hardened", v2_qa, cases_by_id)
        comparison = compare_prompts(m1, m2, mode=provider)

        md_report = render_comparison_markdown(comparison, v1_qa, v2_qa, cases_by_id)
        html_report = render_comparison_html(
            comparison,
            v1_qa,
            v2_qa,
            cases_by_id,
            v1_outputs=v1_soaps,
            v2_outputs=v2_soaps,
        )

        (docs_dir / "qa_comparison_report.md").write_text(md_report, encoding="utf-8")
        (docs_dir / "qa_comparison_report.html").write_text(html_report, encoding="utf-8")
        (outputs_dir / "benchmark_summary.json").write_text(
            json.dumps(comparison.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )

        v2_qa_map = {r.case_id: r for r in v2_qa}
        bug_reports = export_bug_reports_and_return(
            v1_soaps, v1_qa, v2_qa_map, cases_by_id, outputs_dir / "bug_reports"
        )

        print(
            f"[MediQA] Prompt v1 Pass Rate: {m1.pass_rate_pct:.1f}% ({m1.passed_cases}/{m1.total_cases}) "
            f"| Defects: {m1.total_defects}"
        )
        print(
            f"[MediQA] Prompt v2 Pass Rate: {m2.pass_rate_pct:.1f}% ({m2.passed_cases}/{m2.total_cases}) "
            f"| Defects: {m2.total_defects}"
        )
        print(
            f"[MediQA] Hallucination Rate: {m1.hallucination_rate_pct:.1f}% -> {m2.hallucination_rate_pct:.1f}% "
            f"| Defect Reduction: {comparison.defect_reduction_pct:.1f}%"
        )
        print(f"[MediQA] Exported {len(bug_reports)} engineering bug report(s) to outputs/bug_reports/")
        print("[MediQA] Reports written to docs/qa_comparison_report.md and docs/qa_comparison_report.html")
        return 0

    _, qa_results = _run_single_prompt(
        cases, args.prompt, provider, args.llm_judge, prompts_dir, outputs_dir
    )
    metrics = compute_prompt_metrics(args.prompt, qa_results, cases_by_id)
    print(
        f"[MediQA] {args.prompt} Pass Rate: {metrics.pass_rate_pct:.1f}% "
        f"({metrics.passed_cases}/{metrics.total_cases}) | Total Defects: {metrics.total_defects}"
    )
    return 0


def export_bug_reports_and_return(v1_soaps, v1_qa, v2_qa_map, cases_by_id, bug_dir):
    from src.reporter import generate_bug_reports

    reports = generate_bug_reports(v1_soaps, v1_qa, v2_qa_map, cases_by_id)
    export_bug_reports(reports, bug_dir)
    return reports


if __name__ == "__main__":
    raise SystemExit(main())
