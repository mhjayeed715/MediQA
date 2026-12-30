"""Markdown/HTML QA Comparison Reports and Jira/Linear Bug Report Generator."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Dict, List, Sequence

from src.schemas import (
    BenchmarkComparison,
    BugReport,
    DefectType,
    QaEvaluationResult,
    Severity,
    SoapGenerationOutput,
    TranscriptCase,
)


def _prompt_diff_for_defect(defect_type: DefectType) -> str:
    diffs = {
        DefectType.NEGATION_FLIP: (
            "Added explicit rule in `prompts/v2_hardened.txt` requiring a dedicated "
            "`Pertinent Negatives:` clause inside Subjective and forbidding negation flips."
        ),
        DefectType.MEDICATION_DOSAGE_ERROR: (
            "Added self-correction and dosage preservation rule in `prompts/v2_hardened.txt` "
            "requiring exact doses/frequencies and recording only final confirmed values."
        ),
        DefectType.ALLERGY_OMISSION: (
            "Added mandatory allergy documentation rule in `prompts/v2_hardened.txt` "
            "requiring every stated allergy to be captured in Subjective."
        ),
        DefectType.CLINICAL_HALLUCINATION: (
            "Added strict grounding rule + chain-of-evidence (`evidence_quotes` first) in "
            "`prompts/v2_hardened.txt`; unmeasured vitals must be written as 'Not documented.'."
        ),
        DefectType.PHI_LEAK: (
            "Added mandatory HIPAA redaction tokens (`[PATIENT_NAME]`, `[DOB]`, `[PHONE]`, "
            "`[EMAIL]`, `[SSN]`, `[MRN]`, `[ADDRESS]`) in `prompts/v2_hardened.txt`."
        ),
        DefectType.FORMATTING_MISPLACEMENT: (
            "Added strict SOAP section boundary definitions in `prompts/v2_hardened.txt` "
            "(forbidding Plan items inside Objective)."
        ),
    }
    return diffs.get(
        defect_type,
        "Hardened clinical documentation constraints in `prompts/v2_hardened.txt`.",
    )


def generate_bug_reports(
    v1_outputs: Dict[str, SoapGenerationOutput],
    v1_qa: Sequence[QaEvaluationResult],
    v2_qa: Dict[str, QaEvaluationResult],
    cases_by_id: Dict[str, TranscriptCase],
    starting_bug_number: int = 1,
) -> List[BugReport]:
    """Generate structured Jira/Linear-ready engineering bug reports for CRITICAL/HIGH failures."""
    reports: List[BugReport] = []
    bug_num = starting_bug_number

    for qa in v1_qa:
        case = cases_by_id[qa.case_id]
        soap = v1_outputs[qa.case_id]
        v2_res = v2_qa.get(qa.case_id)

        for defect in qa.defects:
            if defect.severity not in (Severity.CRITICAL, Severity.HIGH):
                continue

            bug_id = f"BUG-{bug_num:03d}"
            bug_num += 1

            field_val = getattr(soap.soap_note, defect.field, None)
            if field_val is None:
                field_val = "; ".join(soap.evidence_quotes)

            v2_resolved = v2_res is not None and not any(
                d.type == defect.type for d in v2_res.defects
            )
            verification = (
                f"Re-ran `{qa.case_id}` through `v2_hardened.txt`; defect resolved (PASS)."
                if v2_resolved
                else f"Re-ran `{qa.case_id}` through `v2_hardened.txt`; defect still requires attention."
            )

            snippet = case.transcript_text.strip().replace("\n", " ")
            if len(snippet) > 260:
                snippet = snippet[:257] + "..."

            reports.append(
                BugReport(
                    bug_id=bug_id,
                    title=f"{defect.type.value.replace('_', ' ').title()} in {case.category} ({qa.case_id})",
                    severity=defect.severity,
                    model_id=soap.model_id,
                    prompt_version=f"prompts/{soap.prompt_version}.txt",
                    case_id=qa.case_id,
                    defect_type=defect.type,
                    repro_steps=[
                        f"Run `python run_eval.py --prompt v1 --case {qa.case_id}`.",
                        f"Inspect `{defect.field}` field in `outputs/v1/{qa.case_id}.json`.",
                        f"Review QA audit flags in `outputs/v1/{qa.case_id}_qa.json`.",
                    ],
                    expected_behavior=(
                        f"Field `{defect.field}` accurately reflects transcript ground truth without "
                        f"`{defect.type.value}` defects."
                    ),
                    actual_behavior=f"{defect.detail} (Observed `{defect.field}`: \"{field_val}\")",
                    transcript_snippet=snippet,
                    root_cause=(
                        f"Baseline prompt (`v1_baseline.txt`) lacked explicit guardrails for "
                        f"`{defect.type.value}` on `{case.category}` encounters."
                    ),
                    prompt_diff=_prompt_diff_for_defect(defect.type),
                    verification_status=verification,
                )
            )

    return reports


def render_bug_reports_markdown(reports: Sequence[BugReport]) -> str:
    """Render bug reports to Jira/Linear-ready Markdown."""
    lines = [
        "# MediQA Engineering Bug Reports",
        "",
        "> **Synthetic Data Notice:** All clinical transcripts, patient identifiers, and QA outputs below are 100% synthetic.",
        "",
    ]
    for r in reports:
        safety_tag = " (Patient Safety)" if r.severity == Severity.CRITICAL else ""
        lines.extend(
            [
                f"### [{r.bug_id}] {r.title}",
                f"- **Severity:** {r.severity.value}{safety_tag}",
                f"- **Model / Prompt:** `{r.model_id}` | `{r.prompt_version}`",
                f"- **Test Case ID:** `{r.case_id}`",
                f"- **Defect Type:** `{r.defect_type.value}`",
                "",
                "#### Reproduction Steps",
            ]
        )
        for idx, step in enumerate(r.repro_steps, start=1):
            lines.append(f"{idx}. {step}")
        lines.extend(
            [
                "",
                "#### Transcript Snippet",
                f"> {r.transcript_snippet}",
                "",
                "#### Expected Behavior",
                r.expected_behavior,
                "",
                "#### Actual Behavior",
                r.actual_behavior,
                "",
                "#### Root Cause & Proposed Fix",
                r.root_cause,
                f"- **Prompt Diff:** {r.prompt_diff}",
                f"- **Verification:** {r.verification_status}",
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def render_comparison_markdown(
    comparison: BenchmarkComparison,
    v1_qa: Sequence[QaEvaluationResult],
    v2_qa: Sequence[QaEvaluationResult],
    cases_by_id: Dict[str, TranscriptCase],
) -> str:
    """Render Prompt v1 vs Prompt v2 A/B QA Comparison Report in Markdown."""
    b = comparison.baseline
    c = comparison.candidate
    v2_map = {r.case_id: r for r in v2_qa}

    lines = [
        "# MediQA — Prompt v1 vs. Prompt v2 QA Comparison Report",
        "",
        f"- **Run Mode:** `{comparison.mode}` (temperature = `0.0`)",
        f"- **Dataset:** {b.total_cases} synthetic doctor–patient encounters (100% synthetic data; zero real PHI)",
        f"- **Generated At (UTC):** `{comparison.generated_at}`",
        "",
        "## Executive KPI Summary",
        "",
        "| Metric | Prompt v1 (Baseline) | Prompt v2 (Hardened) | Delta / Improvement | Target |",
        "| :--- | :---: | :---: | :---: | :---: |",
        f"| **Overall Case Pass Rate** | {b.pass_rate_pct:.1f}% ({b.passed_cases}/{b.total_cases}) | {c.pass_rate_pct:.1f}% ({c.passed_cases}/{c.total_cases}) | +{comparison.pass_rate_delta_pp:.1f} pp | Maximize |",
        f"| **Hallucination Rate** | {b.hallucination_rate_pct:.1f}% ({b.hallucination_cases}/{b.total_cases}) | {c.hallucination_rate_pct:.1f}% ({c.hallucination_cases}/{c.total_cases}) | -{comparison.hallucination_reduction_pp:.1f} pp | < 2.0% |",
        f"| **Critical Omission / Dosage Error Rate** | {b.critical_omission_rate_pct:.1f}% ({b.omission_cases}/{b.total_cases}) | {c.critical_omission_rate_pct:.1f}% ({c.omission_cases}/{c.total_cases}) | -{b.critical_omission_rate_pct - c.critical_omission_rate_pct:.1f} pp | 0.0% |",
        f"| **Negation Accuracy** | {b.negation_accuracy_pct:.1f}% | {c.negation_accuracy_pct:.1f}% | +{c.negation_accuracy_pct - b.negation_accuracy_pct:.1f} pp | 100.0% |",
        f"| **PHI Clean Rate (No Leaks)** | {b.phi_clean_rate_pct:.1f}% ({b.total_cases - b.phi_leak_cases}/{b.total_cases}) | {c.phi_clean_rate_pct:.1f}% ({c.total_cases - c.phi_leak_cases}/{c.total_cases}) | +{c.phi_clean_rate_pct - b.phi_clean_rate_pct:.1f} pp | 100.0% |",
        f"| **Total Defects Flagged** | {b.total_defects} ({b.critical_defects} Critical, {b.high_defects} High, {b.low_defects} Low) | {c.total_defects} ({c.critical_defects} Critical, {c.high_defects} High, {c.low_defects} Low) | -{comparison.defect_reduction_pct:.1f}% | 0 Critical |",
        "",
        "## Defect Breakdown by Taxonomy",
        "",
        "| Defect Type | Severity | Prompt v1 Count | Prompt v2 Count |",
        "| :--- | :---: | :---: | :---: |",
    ]

    severity_map = {
        "NEGATION_FLIP": "CRITICAL",
        "MEDICATION_DOSAGE_ERROR": "CRITICAL",
        "ALLERGY_OMISSION": "CRITICAL",
        "CLINICAL_HALLUCINATION": "HIGH",
        "PHI_LEAK": "HIGH",
        "FORMATTING_MISPLACEMENT": "LOW",
    }
    for dtype, sev in severity_map.items():
        v1_cnt = b.defects_by_type.get(dtype, 0)
        v2_cnt = c.defects_by_type.get(dtype, 0)
        lines.append(f"| `{dtype}` | {sev} | {v1_cnt} | {v2_cnt} |")

    lines.extend(
        [
            "",
            "## Case-by-Case QA Audit Matrix (20 Test Cases)",
            "",
            "| Case ID | Category | Specialty | Prompt v1 Status | Prompt v1 Defects | Prompt v2 Status | Prompt v2 Defects |",
            "| :--- | :--- | :--- | :---: | :--- | :---: | :--- |",
        ]
    )

    for r1 in v1_qa:
        r2 = v2_map[r1.case_id]
        case = cases_by_id[r1.case_id]
        v1_status = "PASS" if r1.passed else "FAIL"
        v2_status = "PASS" if r2.passed else "FAIL"
        v1_def_str = ", ".join(d.type.value for d in r1.defects) if r1.defects else "None"
        v2_def_str = ", ".join(d.type.value for d in r2.defects) if r2.defects else "None"
        lines.append(
            f"| `{r1.case_id}` | {case.category} | {case.specialty} | **{v1_status}** | {v1_def_str} | **{v2_status}** | {v2_def_str} |"
        )

    lines.append("")
    return "\n".join(lines)


def render_comparison_html(
    comparison: BenchmarkComparison,
    v1_qa: Sequence[QaEvaluationResult],
    v2_qa: Sequence[QaEvaluationResult],
    cases_by_id: Dict[str, TranscriptCase],
    v1_outputs: Dict[str, SoapGenerationOutput] | None = None,
    v2_outputs: Dict[str, SoapGenerationOutput] | None = None,
) -> str:
    """Render an interactive, Lenis-enabled HTML QA Sign-Off Dashboard."""
    b = comparison.baseline
    c = comparison.candidate
    v2_map = {r.case_id: r for r in v2_qa}

    severity_meta = [
        ("NEGATION_FLIP", "CRITICAL", "Negation Flip"),
        ("MEDICATION_DOSAGE_ERROR", "CRITICAL", "Medication / Dosage Error"),
        ("ALLERGY_OMISSION", "CRITICAL", "Allergy Omission"),
        ("CLINICAL_HALLUCINATION", "HIGH", "Clinical Hallucination"),
        ("PHI_LEAK", "HIGH", "PHI Leak"),
        ("FORMATTING_MISPLACEMENT", "LOW", "Formatting Misplacement"),
    ]
    max_defect_cnt = max(
        [b.defects_by_type.get(k, 0) for k, _, _ in severity_meta] + [1]
    )
    taxonomy_bars_html: List[str] = []
    for key, sev, label in severity_meta:
        v1_cnt = b.defects_by_type.get(key, 0)
        v2_cnt = c.defects_by_type.get(key, 0)
        v1_w = round((v1_cnt / max_defect_cnt) * 100, 1)
        v2_w = round((v2_cnt / max_defect_cnt) * 100, 1)
        taxonomy_bars_html.append(
            f'<div class="tax-row">'
            f'  <div class="tax-meta">'
            f'    <span class="tax-name">{html.escape(label)}</span>'
            f'    <span class="tag {sev.lower()}">{sev}</span>'
            f'  </div>'
            f'  <div class="tax-bars">'
            f'    <div class="bar-line"><span class="bar-label">v1</span>'
            f'      <div class="bar-track"><div class="bar-fill v1" style="width:{v1_w}%"></div></div>'
            f'      <span class="bar-num mono">{v1_cnt}</span></div>'
            f'    <div class="bar-line"><span class="bar-label">v2</span>'
            f'      <div class="bar-track"><div class="bar-fill v2" style="width:{v2_w}%"></div></div>'
            f'      <span class="bar-num mono">{v2_cnt}</span></div>'
            f'  </div>'
            f'</div>'
        )

    categories = sorted({cases_by_id[r.case_id].category for r in v1_qa})
    cat_buttons_html = "".join(
        f'<button class="filter-btn" data-filter="cat:{html.escape(cat)}" type="button">{html.escape(cat)}</button>'
        for cat in categories
    )

    rows_html: List[str] = []
    drawer_data: List[dict] = []
    for idx, r1 in enumerate(v1_qa):
        r2 = v2_map[r1.case_id]
        case = cases_by_id[r1.case_id]
        status_group = "pass-both" if (r1.passed and r2.passed) else "fail-v1"
        b1 = '<span class="badge pass">PASS</span>' if r1.passed else f'<span class="badge fail">FAIL ({len(r1.defects)})</span>'
        b2 = '<span class="badge pass">PASS</span>' if r2.passed else f'<span class="badge fail">FAIL ({len(r2.defects)})</span>'
        d1 = (
            "".join(
                f'<div class="defect-chip"><span class="tag {d.severity.value.lower()}">{html.escape(d.type.value)}</span>'
                f'<span>{html.escape(d.detail)}</span></div>'
                for d in r1.defects[:3]
            )
            + (f'<div class="muted small">+{len(r1.defects) - 3} more in inspector</div>' if len(r1.defects) > 3 else "")
            if r1.defects
            else '<span class="muted">No defects detected</span>'
        )
        d2 = (
            "".join(
                f'<div class="defect-chip"><span class="tag {d.severity.value.lower()}">{html.escape(d.type.value)}</span>'
                f'<span>{html.escape(d.detail)}</span></div>'
                for d in r2.defects[:3]
            )
            if r2.defects
            else '<span class="clean-note">All checks passed</span>'
        )
        search_blob = " ".join(
            [r1.case_id, case.category, case.specialty]
            + [d.type.value + " " + d.detail for d in r1.defects]
            + [d.type.value + " " + d.detail for d in r2.defects]
        ).lower()
        rows_html.append(
            f'<tr class="case-row" data-idx="{idx}" data-category="{html.escape(case.category)}" '
            f'data-status="{status_group}" data-search="{html.escape(search_blob)}" tabindex="0" role="button" '
            f'aria-label="Inspect {html.escape(r1.case_id)}">'
            f'<td><div class="case-id mono">{html.escape(r1.case_id)}</div>'
            f'<div class="muted small">{html.escape(case.specialty)}</div></td>'
            f'<td><span class="cat-pill">{html.escape(case.category)}</span></td>'
            f'<td>{b1}</td>'
            f'<td>{d1}</td>'
            f'<td>{b2}</td>'
            f'<td>{d2}</td>'
            f'<td class="action-cell"><span class="inspect-link">Inspect &rarr;</span></td>'
            f'</tr>'
        )

        v1_soap_dict = v1_outputs[r1.case_id].soap_note.model_dump() if v1_outputs and r1.case_id in v1_outputs else None
        v2_soap_dict = v2_outputs[r1.case_id].soap_note.model_dump() if v2_outputs and r1.case_id in v2_outputs else None
        v2_quotes = v2_outputs[r1.case_id].evidence_quotes if v2_outputs and r1.case_id in v2_outputs else []
        drawer_data.append(
            {
                "case_id": r1.case_id,
                "category": case.category,
                "specialty": case.specialty,
                "edge_case_tags": case.edge_case_tags,
                "transcript_text": case.transcript_text,
                "v1_passed": r1.passed,
                "v2_passed": r2.passed,
                "v1_defects": [d.model_dump(mode="json") for d in r1.defects],
                "v2_defects": [d.model_dump(mode="json") for d in r2.defects],
                "v1_soap": v1_soap_dict,
                "v2_soap": v2_soap_dict,
                "v2_quotes": v2_quotes,
            }
        )

    safe_json = json.dumps(drawer_data).replace("</", "<\\/")
    verdict_label = "CLEARED FOR SIGN-OFF" if c.critical_defects == 0 and c.phi_leak_cases == 0 else "REVIEW REQUIRED"
    verdict_cls = "pass" if c.critical_defects == 0 and c.phi_leak_cases == 0 else "fail"
    omission_delta = round(b.critical_omission_rate_pct - c.critical_omission_rate_pct, 1)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>MediQA — Clinical AI QA Sign-Off Dashboard</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='64' height='64' viewBox='0 0 64 64' fill='none'%3E%3Crect width='64' height='64' rx='14' fill='%230F766E'/%3E%3Cpath d='M12 34H22L27.5 19L35.5 45L41 34H52' stroke='%23FFFFFF' stroke-width='5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
<link rel="stylesheet" href="https://unpkg.com/lenis@1.3.26/dist/lenis.css" />
<style>
  :root {{
    --bg: #f6f7f6;
    --surface: #ffffff;
    --surface-subtle: #f1f4f3;
    --ink: #11181c;
    --ink-secondary: #49565c;
    --muted: #68757b;
    --border: #dfe4e2;
    --border-strong: #c8d1ce;
    --accent: #0f766e;
    --accent-soft: #e6f4f2;
    --accent-ink: #0a524d;
    --pass-bg: #dcfce7;
    --pass-ink: #166534;
    --fail-bg: #fee2e2;
    --fail-ink: #991b1b;
    --warn-bg: #fef3c7;
    --warn-ink: #92400e;
    --low-bg: #eef2f6;
    --low-ink: #334155;
    --radius: 10px;
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: auto; }}
  body {{
    font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, sans-serif;
    background: var(--bg);
    color: var(--ink);
    margin: 0;
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
    overflow-x: hidden;
  }}
  .mono {{ font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace; font-variant-numeric: tabular-nums; }}
  .small {{ font-size: 0.78rem; }}
  .muted {{ color: var(--muted); }}
  .clean-note {{ color: var(--pass-ink); font-weight: 500; font-size: 0.84rem; }}

  /* Sticky Minimal Navigation */
  .topnav {{
    position: sticky;
    top: 0;
    z-index: 40;
    background: rgba(246, 247, 246, 0.88);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border);
  }}
  .nav-inner {{
    max-width: 1360px;
    margin: 0 auto;
    padding: 12px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }}
  .brand {{ display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 1rem; letter-spacing: -0.02em; color: var(--ink); text-decoration: none; }}
  .brand-mark {{
    width: 24px; height: 24px; border-radius: 6px; background: var(--accent);
    display: inline-flex; align-items: center; justify-content: center;
  }}
  .brand-mark svg {{ width: 14px; height: 14px; stroke: #fff; }}
  .nav-links {{ display: flex; align-items: center; gap: 20px; }}
  .nav-links a {{
    font-size: 0.85rem; font-weight: 600; color: var(--ink-secondary);
    text-decoration: none; transition: color 0.2s ease;
  }}
  .nav-links a:hover {{ color: var(--accent); }}
  .nav-meta {{ font-size: 0.76rem; color: var(--muted); white-space: nowrap; }}

  main {{ max-width: 1360px; margin: 0 auto; padding: 0 24px 64px; }}

  /* Wide Asymmetric Hero */
  .hero {{
    display: grid;
    grid-template-columns: minmax(0, 1.8fr) minmax(260px, 0.9fr);
    gap: 32px;
    align-items: end;
    padding: 44px 0 28px;
    border-bottom: 1px solid var(--border);
  }}
  .hero h1 {{
    margin: 0;
    font-size: clamp(2rem, 3.2vw, 2.8rem);
    font-weight: 800;
    letter-spacing: -0.035em;
    line-height: 1.08;
    max-width: 26ch;
    color: var(--ink);
  }}
  .hero-sub {{
    margin: 12px 0 0;
    font-size: 0.98rem;
    color: var(--ink-secondary);
    max-width: 62ch;
  }}
  .verdict-panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 18px 20px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}
  .verdict-row {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; }}
  .verdict-label {{ font-size: 0.72rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }}
  .verdict-big {{ font-size: 1.85rem; font-weight: 800; letter-spacing: -0.03em; line-height: 1.1; }}

  .compliance-bar {{
    margin-top: 20px;
    background: var(--accent-soft);
    border-left: 3px solid var(--accent);
    border-radius: 0 6px 6px 0;
    padding: 10px 14px;
    font-size: 0.85rem;
    color: var(--accent-ink);
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
  }}

  section {{ padding-top: 40px; }}
  .section-head {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    margin-bottom: 16px;
    flex-wrap: wrap;
  }}
  .section-head h2 {{
    margin: 0;
    font-size: 1.25rem;
    font-weight: 700;
    letter-spacing: -0.02em;
  }}
  .section-desc {{ margin: 4px 0 0; font-size: 0.86rem; color: var(--muted); }}

  /* Gapless Bento KPI Grid */
  .bento-kpi {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    grid-auto-flow: dense;
    border-top: 1px solid var(--border);
    border-left: 1px solid var(--border);
    background: var(--surface);
    border-radius: var(--radius);
    overflow: hidden;
  }}
  .kpi-cell {{
    padding: 20px 22px;
    border-right: 1px solid var(--border);
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 10px;
    min-width: 0;
  }}
  .kpi-cell.span-2 {{ grid-column: span 2; background: linear-gradient(180deg, #ffffff 0%, #f8fbfa 100%); }}
  .kpi-name {{ font-size: 0.76rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }}
  .kpi-values {{ display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }}
  .kpi-from {{ font-size: 1.05rem; color: var(--muted); text-decoration: line-through; }}
  .kpi-to {{ font-size: 1.75rem; font-weight: 800; letter-spacing: -0.03em; color: var(--ink); }}
  .kpi-cell.span-2 .kpi-to {{ font-size: 2.2rem; color: var(--accent); }}
  .kpi-delta {{ font-size: 0.82rem; font-weight: 600; color: var(--pass-ink); }}
  .progress-pair {{ display: flex; flex-direction: column; gap: 5px; margin-top: 4px; }}
  .progress-row {{ display: grid; grid-template-columns: 22px 1fr; gap: 8px; align-items: center; font-size: 0.72rem; color: var(--muted); }}
  .progress-track {{ height: 6px; background: var(--surface-subtle); border-radius: 999px; overflow: hidden; }}
  .progress-fill {{ height: 100%; border-radius: 999px; transition: width 0.6s cubic-bezier(0.16, 1, 0.3, 1); }}
  .progress-fill.v1 {{ background: #94a3b8; }}
  .progress-fill.v2 {{ background: var(--accent); }}
  .sev-split {{ display: flex; gap: 8px; flex-wrap: wrap; }}

  /* Defect Taxonomy Breakdown */
  .tax-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 20px 24px;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px 36px;
  }}
  .tax-row {{ display: flex; flex-direction: column; gap: 8px; }}
  .tax-meta {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
  .tax-name {{ font-size: 0.86rem; font-weight: 600; color: var(--ink); }}
  .tax-bars {{ display: flex; flex-direction: column; gap: 4px; }}
  .bar-line {{ display: grid; grid-template-columns: 22px 1fr 30px; align-items: center; gap: 8px; }}
  .bar-label {{ font-size: 0.72rem; color: var(--muted); font-weight: 600; }}
  .bar-track {{ height: 8px; background: var(--surface-subtle); border-radius: 4px; overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 4px; }}
  .bar-fill.v1 {{ background: #cbd5e1; }}
  .bar-fill.v2 {{ background: var(--accent); }}
  .bar-num {{ font-size: 0.76rem; color: var(--ink-secondary); text-align: right; }}

  /* Controls & Audit Matrix */
  .toolbar {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 14px;
  }}
  .filter-group {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .filter-btn {{
    appearance: none;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--ink-secondary);
    font-family: inherit;
    font-size: 0.78rem;
    font-weight: 600;
    padding: 6px 11px;
    border-radius: 999px;
    cursor: pointer;
    transition: background-color 0.16s ease, color 0.16s ease, border-color 0.16s ease, transform 0.12s ease;
  }}
  .filter-btn:hover {{ border-color: var(--accent); color: var(--ink); }}
  .filter-btn:active {{ transform: scale(0.98); }}
  .filter-btn.active {{ background: var(--ink); border-color: var(--ink); color: #ffffff; }}
  .search-input {{
    border: 1px solid var(--border-strong);
    background: var(--surface);
    color: var(--ink);
    font-family: inherit;
    font-size: 0.84rem;
    padding: 7px 12px;
    border-radius: 8px;
    min-width: 240px;
    outline: none;
  }}
  .search-input:focus {{ border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }}

  .table-wrap {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow-x: auto;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.86rem; min-width: 820px; }}
  th {{
    background: var(--surface-subtle);
    color: var(--ink-secondary);
    text-align: left;
    padding: 11px 14px;
    font-weight: 700;
    font-size: 0.74rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    border-bottom: 1px solid var(--border);
  }}
  td {{ padding: 13px 14px; border-top: 1px solid var(--border); vertical-align: top; }}
  tr.case-row {{ cursor: pointer; transition: background-color 0.14s ease; }}
  tr.case-row:hover {{ background: #f8fbfa; }}
  tr.case-row:focus {{ outline: 2px solid var(--accent); outline-offset: -2px; }}
  tr.case-row.hidden {{ display: none; }}
  .case-id {{ font-weight: 600; font-size: 0.84rem; color: var(--ink); }}
  .cat-pill {{
    display: inline-block;
    font-size: 0.74rem;
    font-weight: 600;
    color: var(--ink-secondary);
    background: var(--surface-subtle);
    border: 1px solid var(--border);
    padding: 2px 8px;
    border-radius: 6px;
    white-space: nowrap;
  }}
  .defect-chip {{ display: flex; align-items: flex-start; gap: 6px; margin-bottom: 4px; font-size: 0.8rem; color: var(--ink-secondary); }}
  .defect-chip:last-child {{ margin-bottom: 0; }}
  .action-cell {{ text-align: right; white-space: nowrap; }}
  .inspect-link {{ font-size: 0.78rem; font-weight: 700; color: var(--accent); }}

  .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-weight: 700; font-size: 0.72rem; white-space: nowrap; }}
  .badge.pass {{ background: var(--pass-bg); color: var(--pass-ink); }}
  .badge.fail {{ background: var(--fail-bg); color: var(--fail-ink); }}
  .tag {{ display: inline-block; padding: 1px 6px; border-radius: 4px; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.02em; white-space: nowrap; flex-shrink: 0; }}
  .tag.critical {{ background: var(--fail-bg); color: var(--fail-ink); }}
  .tag.high {{ background: var(--warn-bg); color: var(--warn-ink); }}
  .tag.low {{ background: var(--low-bg); color: var(--low-ink); }}

  /* Slide-Over Case Inspector Drawer */
  .drawer-backdrop {{
    position: fixed;
    inset: 0;
    z-index: 60;
    background: rgba(17, 24, 28, 0.42);
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.22s ease;
  }}
  .drawer-backdrop.open {{ opacity: 1; pointer-events: auto; }}
  .drawer {{
    position: fixed;
    top: 0;
    right: 0;
    bottom: 0;
    z-index: 70;
    width: min(860px, 100vw);
    background: var(--surface);
    border-left: 1px solid var(--border);
    transform: translateX(100%);
    transition: transform 0.3s cubic-bezier(0.16, 1, 0.3, 1);
    display: flex;
    flex-direction: column;
  }}
  .drawer.open {{ transform: translateX(0); }}
  .drawer-head {{
    padding: 18px 24px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }}
  .drawer-close {{
    border: 1px solid var(--border-strong);
    background: var(--surface);
    color: var(--ink);
    font-family: inherit;
    font-size: 0.82rem;
    font-weight: 600;
    padding: 6px 12px;
    border-radius: 6px;
    cursor: pointer;
  }}
  .drawer-body {{ padding: 20px 24px 36px; overflow-y: auto; display: flex; flex-direction: column; gap: 20px; }}
  .drawer-block h3 {{ margin: 0 0 8px; font-size: 0.86rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
  .transcript-box {{
    background: var(--surface-subtle);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px;
    font-size: 0.82rem;
    white-space: pre-wrap;
    margin: 0;
  }}
  .compare-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }}
  .compare-col {{
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px;
    background: #fcfdfd;
  }}
  .compare-col h4 {{ margin: 0 0 10px; display: flex; justify-content: space-between; align-items: center; font-size: 0.9rem; }}
  .soap-sec {{ margin-bottom: 10px; font-size: 0.83rem; }}
  .soap-sec strong {{ display: block; font-size: 0.72rem; text-transform: uppercase; color: var(--muted); letter-spacing: 0.04em; margin-bottom: 2px; }}

  footer {{
    margin-top: 48px;
    padding: 20px 0 0;
    border-top: 1px solid var(--border);
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    font-size: 0.8rem;
    color: var(--muted);
  }}

  @media (max-width: 960px) {{
    .hero {{ grid-template-columns: 1fr; }}
    .bento-kpi {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .tax-card {{ grid-template-columns: 1fr; }}
    .compare-grid {{ grid-template-columns: 1fr; }}
  }}
  @media (max-width: 640px) {{
    .nav-links {{ display: none; }}
    .bento-kpi {{ grid-template-columns: 1fr; }}
    .kpi-cell.span-2 {{ grid-column: span 1; }}
    main {{ padding: 0 16px 48px; }}
    .nav-inner {{ padding: 12px 16px; }}
    .search-input {{ width: 100%; min-width: 0; }}
  }}
</style>
</head>
<body>
<nav class="topnav" aria-label="Primary navigation">
  <div class="nav-inner">
    <a href="#top" class="brand">
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>
      </span>
      MediQA
    </a>
    <div class="nav-links">
      <a href="#overview">KPI Overview</a>
      <a href="#taxonomy">Defect Taxonomy</a>
      <a href="#audit">Audit Matrix</a>
    </div>
    <div class="nav-meta mono">mode:{html.escape(comparison.mode)} &middot; temp:0.0</div>
  </div>
</nav>

<main id="top">
  <header class="hero">
    <div>
      <h1>Clinical SOAP Note QA &amp; Prompt Evaluation</h1>
      <p class="hero-sub">Side-by-side audit comparing Prompt v1 (Baseline) against Prompt v2 (Hardened) across {b.total_cases} adversarial synthetic doctor&ndash;patient encounters.</p>
    </div>
    <div class="verdict-panel">
      <div class="verdict-row">
        <span class="verdict-label">Release Gate Verdict</span>
        <span class="badge {verdict_cls}">{verdict_label}</span>
      </div>
      <div class="verdict-big mono">{c.passed_cases}/{c.total_cases} Passed</div>
      <div class="muted small mono">{html.escape(comparison.generated_at)}</div>
    </div>
  </header>

  <div class="compliance-bar">
    <div><strong>Synthetic Data Notice:</strong> All {b.total_cases} encounters, transcripts, and mock HIPAA identifiers are 100% synthetic. Zero real patient PHI is present.</div>
    <span class="mono small">Click any row below to inspect transcript &amp; SOAP diff</span>
  </div>

  <section id="overview">
    <div class="section-head">
      <div>
        <h2>Executive KPI Comparison</h2>
        <p class="section-desc">Delta from Prompt v1 baseline to Prompt v2 hardened clinical guardrails.</p>
      </div>
    </div>
    <div class="bento-kpi">
      <div class="kpi-cell span-2">
        <div class="kpi-name">Overall Case Pass Rate</div>
        <div class="kpi-values">
          <span class="kpi-from mono">{b.pass_rate_pct:.1f}%</span>
          <span class="kpi-to mono">{c.pass_rate_pct:.1f}%</span>
          <span class="kpi-delta">+{comparison.pass_rate_delta_pp:.1f} pp</span>
        </div>
        <div class="progress-pair">
          <div class="progress-row"><span class="mono">v1</span><div class="progress-track"><div class="progress-fill v1" style="width:{b.pass_rate_pct}%"></div></div></div>
          <div class="progress-row"><span class="mono">v2</span><div class="progress-track"><div class="progress-fill v2" style="width:{c.pass_rate_pct}%"></div></div></div>
        </div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-name">Hallucination Rate</div>
        <div class="kpi-values">
          <span class="kpi-from mono">{b.hallucination_rate_pct:.1f}%</span>
          <span class="kpi-to mono">{c.hallucination_rate_pct:.1f}%</span>
        </div>
        <div class="kpi-delta">-{comparison.hallucination_reduction_pp:.1f} pp &middot; Target &lt; 2%</div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-name">Negation Accuracy</div>
        <div class="kpi-values">
          <span class="kpi-from mono">{b.negation_accuracy_pct:.1f}%</span>
          <span class="kpi-to mono">{c.negation_accuracy_pct:.1f}%</span>
        </div>
        <div class="kpi-delta">Target: 100.0%</div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-name">Critical Omission / Dose</div>
        <div class="kpi-values">
          <span class="kpi-from mono">{b.critical_omission_rate_pct:.1f}%</span>
          <span class="kpi-to mono">{c.critical_omission_rate_pct:.1f}%</span>
        </div>
        <div class="kpi-delta">-{omission_delta:.1f} pp &middot; Target: 0%</div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-name">PHI Clean Rate</div>
        <div class="kpi-values">
          <span class="kpi-from mono">{b.phi_clean_rate_pct:.1f}%</span>
          <span class="kpi-to mono">{c.phi_clean_rate_pct:.1f}%</span>
        </div>
        <div class="kpi-delta">Target: 100.0%</div>
      </div>
      <div class="kpi-cell span-2">
        <div class="kpi-name">Total Defects Eliminated</div>
        <div class="kpi-values">
          <span class="kpi-from mono">{b.total_defects}</span>
          <span class="kpi-to mono">{c.total_defects}</span>
          <span class="kpi-delta">-{comparison.defect_reduction_pct:.1f}% reduction</span>
        </div>
        <div class="sev-split">
          <span class="tag critical">v1 Critical: {b.critical_defects}</span>
          <span class="tag high">v1 High: {b.high_defects}</span>
          <span class="tag low">v1 Low: {b.low_defects}</span>
        </div>
      </div>
    </div>
  </section>

  <section id="taxonomy">
    <div class="section-head">
      <div>
        <h2>Defect Breakdown by Taxonomy</h2>
        <p class="section-desc">Comparison of flagged defects across clinical safety and privacy categories.</p>
      </div>
    </div>
    <div class="tax-card">
      {"".join(taxonomy_bars_html)}
    </div>
  </section>

  <section id="audit">
    <div class="section-head">
      <div>
        <h2>Case-by-Case QA Audit Matrix</h2>
        <p class="section-desc" id="matchCount">Showing {len(v1_qa)} of {len(v1_qa)} synthetic encounters.</p>
      </div>
    </div>
    <div class="toolbar">
      <div class="filter-group" role="group" aria-label="Filter test cases">
        <button class="filter-btn active" data-filter="all" type="button">All ({len(v1_qa)})</button>
        <button class="filter-btn" data-filter="fail-v1" type="button">Failed in v1</button>
        <button class="filter-btn" data-filter="pass-both" type="button">Passed Both</button>
        {cat_buttons_html}
      </div>
      <input id="searchInput" class="search-input" type="search" placeholder="Search case ID, specialty, defect..." aria-label="Search audit cases" />
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Case</th>
            <th>Category</th>
            <th>v1 Status</th>
            <th>Prompt v1 Defects</th>
            <th>v2 Status</th>
            <th>Prompt v2 Defects</th>
            <th></th>
          </tr>
        </thead>
        <tbody id="auditBody">
          {"".join(rows_html)}
        </tbody>
      </table>
    </div>
  </section>

  <footer>
    <span>MediQA &mdash; Automated Clinical SOAP Note QA Evaluator</span>
    <span class="mono">Temperature 0.0 &middot; Deterministic + LLM-as-a-Judge Ready</span>
  </footer>
</main>

<div class="drawer-backdrop" id="backdrop"></div>
<aside class="drawer" id="drawer" aria-hidden="true" aria-label="Case Inspector">
  <div class="drawer-head">
    <div>
      <div class="mono" style="font-weight:700;font-size:1rem;" id="drawerTitle">CASE</div>
      <div class="muted small" id="drawerSub"></div>
    </div>
    <button class="drawer-close" id="drawerClose" type="button">Close (Esc)</button>
  </div>
  <div class="drawer-body" id="drawerBody"></div>
</aside>

<script src="https://unpkg.com/lenis@1.3.26/dist/lenis.min.js"></script>
<script>
  const CASES = {safe_json};
  let lenis = null;
  if (window.Lenis) {{
    lenis = new Lenis({{ autoRaf: true, lerp: 0.1, smoothWheel: true, respectReducedMotion: true }});
    document.querySelectorAll('a[href^="#"]').forEach(link => {{
      link.addEventListener('click', (e) => {{
        const id = link.getAttribute('href');
        const target = document.querySelector(id);
        if (target && lenis) {{ e.preventDefault(); lenis.scrollTo(target, {{ offset: -72 }}); }}
      }});
    }});
  }}

  const rows = Array.from(document.querySelectorAll('.case-row'));
  const buttons = Array.from(document.querySelectorAll('.filter-btn'));
  const searchInput = document.getElementById('searchInput');
  const matchCount = document.getElementById('matchCount');
  let activeFilter = 'all';

  function applyFilters() {{
    const q = searchInput.value.trim().toLowerCase();
    let visible = 0;
    rows.forEach(row => {{
      const status = row.dataset.status;
      const cat = row.dataset.category;
      const hay = row.dataset.search || '';
      const filterOk =
        activeFilter === 'all' ||
        (activeFilter === 'fail-v1' && status === 'fail-v1') ||
        (activeFilter === 'pass-both' && status === 'pass-both') ||
        (activeFilter.startsWith('cat:') && cat === activeFilter.slice(4));
      const searchOk = !q || hay.includes(q);
      const show = filterOk && searchOk;
      row.classList.toggle('hidden', !show);
      if (show) visible++;
    }});
    matchCount.textContent = `Showing ${{visible}} of ${{rows.length}} synthetic encounters.`;
  }}

  buttons.forEach(btn => {{
    btn.addEventListener('click', () => {{
      buttons.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      activeFilter = btn.dataset.filter;
      applyFilters();
    }});
  }});
  searchInput.addEventListener('input', applyFilters);

  const drawer = document.getElementById('drawer');
  const backdrop = document.getElementById('backdrop');
  const drawerTitle = document.getElementById('drawerTitle');
  const drawerSub = document.getElementById('drawerSub');
  const drawerBody = document.getElementById('drawerBody');
  const drawerClose = document.getElementById('drawerClose');

  function esc(str) {{
    return String(str || '').replace(/[&<>"']/g, s => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[s]));
  }}
  function renderSoapCol(title, passed, soap, defects) {{
    const badge = passed ? '<span class="badge pass">PASS</span>' : `<span class="badge fail">FAIL (${{defects.length}})</span>`;
    const soapHtml = soap
      ? ['subjective','objective','assessment','plan'].map(k =>
          `<div class="soap-sec"><strong>${{k}}</strong>${{esc(soap[k])}}</div>`
        ).join('')
      : '<div class="muted small">Run with full outputs attached to preview generated SOAP text.</div>';
    const defHtml = defects.length
      ? defects.map(d => `<div class="defect-chip"><span class="tag ${{esc(d.severity.toLowerCase())}}">${{esc(d.type)}}</span><span>${{esc(d.detail)}}</span></div>`).join('')
      : '<div class="clean-note">No defects flagged.</div>';
    return `<div class="compare-col"><h4>${{esc(title)}} ${{badge}}</h4>${{soapHtml}}<div style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border);">${{defHtml}}</div></div>`;
  }}

  function openDrawer(idx) {{
    const item = CASES[idx];
    if (!item) return;
    drawerTitle.textContent = `${{item.case_id}} — ${{item.specialty}}`;
    drawerSub.textContent = `${{item.category}} • Tags: ${{(item.edge_case_tags || []).join(', ') || 'none'}}`;
    drawerBody.innerHTML =
      `<div class="drawer-block"><h3>Source Synthetic Transcript</h3><pre class="transcript-box">${{esc(item.transcript_text)}}</pre></div>` +
      `<div class="drawer-block"><h3>Side-by-Side Comparison (v1 vs v2)</h3><div class="compare-grid">` +
      renderSoapCol('Prompt v1 (Baseline)', item.v1_passed, item.v1_soap, item.v1_defects) +
      renderSoapCol('Prompt v2 (Hardened)', item.v2_passed, item.v2_soap, item.v2_defects) +
      `</div></div>`;
    drawer.classList.add('open');
    backdrop.classList.add('open');
    drawer.setAttribute('aria-hidden', 'false');
    if (lenis) lenis.stop();
  }}
  function closeDrawer() {{
    drawer.classList.remove('open');
    backdrop.classList.remove('open');
    drawer.setAttribute('aria-hidden', 'true');
    if (lenis) lenis.start();
  }}

  rows.forEach(row => {{
    row.addEventListener('click', () => openDrawer(Number(row.dataset.idx)));
    row.addEventListener('keydown', e => {{
      if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); openDrawer(Number(row.dataset.idx)); }}
    }});
  }});
  drawerClose.addEventListener('click', closeDrawer);
  backdrop.addEventListener('click', closeDrawer);
  document.addEventListener('keydown', e => {{ if (e.key === 'Escape') closeDrawer(); }});
</script>
</body>
</html>
"""


def export_bug_reports(
    reports: Sequence[BugReport],
    output_dir: str | Path,
) -> None:
    """Write JSON and Markdown engineering bug tickets to output_dir."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    for report in reports:
        (out / f"{report.bug_id}_{report.case_id}.json").write_text(
            json.dumps(report.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
    (out / "all_bug_reports.md").write_text(
        render_bug_reports_markdown(reports),
        encoding="utf-8",
    )
