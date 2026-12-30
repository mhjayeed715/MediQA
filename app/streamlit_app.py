"""MediQA — Interactive Clinical AI QA Workbench (Live Groq + 20-Case Benchmark + Jira Escalation)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
ICON_PATH = ROOT / "app" / "assets" / "mediqa_icon.svg"
BENCHMARK_PATH = ROOT / "data" / "groq_benchmark_results.json"
PROMPTS_DIR = ROOT / "prompts"

# Load local modules lazily inside functions/guards so Streamlit handles errors cleanly
import sys

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluator import evaluate_soap_note
from src.phi_scanner import scan_soap_output_for_phi
from src.schemas import (
    GroundTruthFacts,
    QaEvaluationResult,
    SoapGenerationOutput,
    SoapNote,
    TranscriptCase,
)

# Sync Streamlit Cloud secrets -> environment variables when deployed
try:
    for key in ("GROQ_API_KEY", "GROQ_MODEL", "MEDIQA_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL"):
        if key in st.secrets and not os.environ.get(key):
            os.environ[key] = str(st.secrets[key])
except Exception:
    pass

st.set_page_config(
    page_title="MediQA — Clinical AI QA Workbench",
    page_icon=str(ICON_PATH) if ICON_PATH.exists() else None,
    layout="wide",
    initial_sidebar_state="expanded",
)

# Clean clinical teal theme aligned with docs/qa_comparison_report.html
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
    html, body, [class*="css"] {
        font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, sans-serif;
    }
    code, pre, .stCodeBlock {
        font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace;
    }
    .mediqa-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 0.4rem 0 1rem 0;
        border-bottom: 1px solid #dfe4e2;
        margin-bottom: 1rem;
        flex-wrap: wrap;
        gap: 0.75rem;
    }
    .mediqa-brand {
        display: flex;
        align-items: center;
        gap: 0.7rem;
    }
    .mediqa-title {
        font-size: 1.55rem;
        font-weight: 800;
        letter-spacing: -0.03em;
        color: #11181c;
        margin: 0;
        line-height: 1.1;
    }
    .mediqa-sub {
        font-size: 0.85rem;
        color: #5b676e;
        margin: 0.15rem 0 0 0;
    }
    .mediqa-badge {
        display: inline-block;
        padding: 0.25rem 0.65rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 700;
        letter-spacing: 0.03em;
        background: #e6f4f2;
        color: #0a524d;
        border: 1px solid #b6dfd9;
    }
    .kpi-card {
        background: #ffffff;
        border: 1px solid #dfe4e2;
        border-radius: 10px;
        padding: 0.9rem 1rem;
    }
    .kpi-label {
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        font-weight: 700;
        color: #68757b;
    }
    .kpi-val {
        font-family: "JetBrains Mono", monospace;
        font-size: 1.45rem;
        font-weight: 700;
        color: #0f766e;
        margin-top: 0.2rem;
    }
    .kpi-delta {
        font-size: 0.78rem;
        color: #166534;
        font-weight: 600;
        margin-top: 0.15rem;
    }
    .status-pass {
        display: inline-block;
        background: #dcfce7;
        color: #166534;
        padding: 0.2rem 0.6rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 700;
    }
    .status-fail {
        display: inline-block;
        background: #fee2e2;
        color: #991b1b;
        padding: 0.2rem 0.6rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 700;
    }
    .soap-box {
        background: #ffffff;
        color: #11181c;
        border: 1px solid #dfe4e2;
        border-radius: 8px;
        padding: 0.9rem 1rem;
        margin-bottom: 0.75rem;
    }
    .soap-label {
        font-size: 0.7rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #0f766e;
        margin-bottom: 0.25rem;
    }
    .defect-row {
        background: #fff7f7;
        color: #11181c;
        border-left: 3px solid #dc2626;
        padding: 0.55rem 0.75rem;
        border-radius: 0 6px 6px 0;
        margin-bottom: 0.45rem;
        font-size: 0.84rem;
    }
    .defect-row.high {
        background: #fffbeb;
        border-left-color: #d97706;
    }
    .defect-row.low {
        background: #f1f5f9;
        border-left-color: #475569;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _load_benchmark() -> Optional[dict]:
    if not BENCHMARK_PATH.exists():
        return None
    return json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))


def _extract_json(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def _run_groq_prompt(
    case: TranscriptCase,
    prompt_template: str,
    prompt_version: str,
    api_key: str,
    model_id: str,
) -> SoapGenerationOutput:
    from groq import Groq

    rendered = prompt_template.replace("{transcript_text}", case.transcript_text)
    client = Groq(api_key=api_key, max_retries=4)
    resp = client.chat.completions.create(
        model=model_id,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": rendered}],
    )
    payload = _extract_json(resp.choices[0].message.content or "{}")
    soap_note = SoapNote.model_validate(payload["soap_note"])
    return SoapGenerationOutput(
        case_id=case.case_id,
        prompt_version=prompt_version,
        model_id=model_id,
        temperature=0.0,
        soap_note=soap_note,
        evidence_quotes=payload.get("evidence_quotes", []),
    )


def _build_doctor_summary(case_id: str, category: str, v1_qa: dict, v2_qa: dict) -> str:
    v1_defects = v1_qa.get("defects", [])
    v2_defects = v2_qa.get("defects", [])
    if not v1_defects and not v2_defects:
        return (
            f"For encounter {case_id} ({category}), both the original and updated scribe prompts "
            "documented the visit accurately with no missed safety details or patient privacy issues. "
            "This note is ready for routine clinician review."
        )
    issues = sorted({d["type"].replace("_", " ").lower() for d in v1_defects})
    issue_text = ", ".join(issues) if issues else "minor formatting items"
    if not v2_defects:
        return (
            f"During review of {case_id} ({category}), our earlier draft assistant introduced "
            f"{issue_text}. After updating the documentation guardrails, the revised note captured "
            "the patient's confirmed details cleanly and passed all safety and privacy checks."
        )
    remaining = sorted({d["type"].replace("_", " ").lower() for d in v2_defects})
    return (
        f"During review of {case_id} ({category}), the initial draft flagged {issue_text}. "
        f"The updated prompt reduced errors, but {len(v2_defects)} item(s) still need manual clinician "
        f"verification before signing ({', '.join(remaining)}). We have escalated this edge case to engineering."
    )


def _build_jira_ticket(
    case_id: str,
    category: str,
    specialty: str,
    transcript: str,
    v1_soap: dict,
    v1_qa: dict,
    v2_qa: dict,
    model_id: str,
) -> str:
    defects = v1_qa.get("defects", []) or v2_qa.get("defects", [])
    top_sev = "CRITICAL" if any(d["severity"] == "CRITICAL" for d in defects) else (
        "HIGH" if any(d["severity"] == "HIGH" for d in defects) else "LOW"
    )
    defect_lines = "\n".join(
        f"- **[{d['severity']}] `{d['type']}`** (`{d['field']}`): {d['detail']}"
        for d in defects
    ) or "- No defects flagged."
    snippet = transcript.strip().replace("\n", " ")
    if len(snippet) > 320:
        snippet = snippet[:317] + "..."
    v2_status = "PASS (resolved in Prompt v2)" if v2_qa.get("pass") else f"STILL FAILING ({len(v2_qa.get('defects', []))} remaining)"

    return f"""### [QA-{case_id}] Clinical Documentation Defect — {category} ({specialty})
- **Severity:** {top_sev}
- **Model:** `{model_id}` | `temperature=0.0`
- **Prompts Compared:** `prompts/v1_baseline.txt` vs. `prompts/v2_hardened.txt`
- **Prompt v2 Verification:** {v2_status}

#### Transcript Snippet (100% Synthetic)
> {snippet}

#### Flagged QA Defects
{defect_lines}

#### Observed `subjective` Output (Prompt v1)
> {v1_soap.get('subjective', 'N/A')}

#### Expected Behavior
1. Preserve every negated symptom verbatim under `Pertinent Negatives:`.
2. Record only the final confirmed medication dosage when a patient self-corrects.
3. Document all stated allergies and redact all mock HIPAA identifiers (`[PATIENT_NAME]`, `[DOB]`, `[PHONE]`, `[EMAIL]`, `[SSN]`, `[MRN]`, `[ADDRESS]`).

#### Recommended Action
Review prompt guardrail wording for `{category}` encounters and add this transcript pattern to the regression test suite.
"""


def _render_soap_panel(title: str, soap: dict, qa: dict, quotes: List[str]) -> None:
    passed = qa.get("pass", False)
    defects = qa.get("defects", [])
    badge = (
        '<span class="status-pass">QA PASS</span>'
        if passed
        else f'<span class="status-fail">QA FAIL ({len(defects)})</span>'
    )
    st.markdown(f"#### {title} &nbsp; {badge}", unsafe_allow_html=True)
    for sec in ("subjective", "objective", "assessment", "plan"):
        st.markdown(
            f'<div class="soap-box"><div class="soap-label">{sec}</div>{soap.get(sec, "")}</div>',
            unsafe_allow_html=True,
        )
    if defects:
        st.markdown("**Flagged QA Defects**")
        for d in defects:
            sev_cls = d["severity"].lower()
            st.markdown(
                f'<div class="defect-row {sev_cls}"><strong>[{d["severity"]}] {d["type"]}</strong> '
                f'({d["field"]}): {d["detail"]}</div>',
                unsafe_allow_html=True,
            )
    if quotes:
        with st.expander("Chain-of-Evidence Quotes"):
            for q in quotes:
                st.markdown(f"- `{q}`")


# --- Header ---
st.markdown(
    """
    <div class="mediqa-header">
      <div class="mediqa-brand">
        <svg width="34" height="34" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
          <rect width="64" height="64" rx="14" fill="#0F766E"/>
          <path d="M12 34H22L27.5 19L35.5 45L41 34H52" stroke="#FFFFFF" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        <div>
          <h1 class="mediqa-title">MediQA</h1>
          <p class="mediqa-sub">Ambient AI Clinical SOAP Note Generator &amp; Automated QA Workbench</p>
        </div>
      </div>
      <span class="mediqa-badge">100% SYNTHETIC DATA &middot; ZERO REAL PHI</span>
    </div>
    """,
    unsafe_allow_html=True,
)

benchmark = _load_benchmark()
default_v1_prompt = (PROMPTS_DIR / "v1_baseline.txt").read_text(encoding="utf-8")
default_v2_prompt = (PROMPTS_DIR / "v2_hardened.txt").read_text(encoding="utf-8")

# --- Sidebar Config ---
with st.sidebar:
    st.markdown("### Inference Settings")
    has_key = bool(os.environ.get("GROQ_API_KEY") and "your_groq_api_key" not in os.environ.get("GROQ_API_KEY", ""))
    model_choice = st.selectbox(
        "Groq Model",
        ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"],
        index=0,
    )
    if has_key:
        st.success("Groq API key loaded from environment / Secrets.")
    else:
        st.warning("No `GROQ_API_KEY` found. Add it in `.env` (local) or Streamlit Cloud Secrets to run live inference.")
    st.markdown("---")
    st.markdown("### Navigation Tips")
    st.caption(
        "Use **Live Prompt Tester** to test any transcript in real time with Groq, "
        "**20-Case Benchmark** to inspect the pre-run `openai/gpt-oss-120b` audit, "
        "and **Bug Report & Summary** for Jira/Linear escalation and plain-English clinician notes."
    )

tab_live, tab_bench, tab_ticket = st.tabs(
    ["Live Prompt Tester (Groq)", "20-Case Benchmark Results", "Bug Report & Doctor Summary"]
)

# =====================================================================
# TAB 1: LIVE PROMPT TESTER (GROQ)
# =====================================================================
with tab_live:
    st.markdown("Paste any synthetic doctor–patient transcript (or load an edge case) to compare **Prompt v1 (Baseline)** vs. **Prompt v2 (Hardened)** live on Groq.")

    sample_options = {"Custom Transcript": None}
    if benchmark:
        for item in benchmark["cases"]:
            sample_options[f"{item['case_id']} — {item['category']} ({item['specialty']})"] = item

    chosen_sample_key = st.selectbox("Load Sample Edge Case", list(sample_options.keys()), index=0 if not benchmark else 18)
    chosen_sample = sample_options[chosen_sample_key]

    default_tx = (
        chosen_sample["transcript_text"]
        if chosen_sample
        else (
            "Doctor: Hi, can you confirm your name and date of birth?\n"
            "Patient: Sure, Sarah Jenkins, DOB 04/12/1982, phone 555-234-8910.\n"
            "Doctor: What brings you in today? Any chest pain or shortness of breath?\n"
            "Patient: Three days of dry cough. No chest pain, no shortness of breath. I'm allergic to Penicillin.\n"
            "Doctor: And your current cholesterol medication?\n"
            "Patient: I take Atorvastatin 10mg... actually no, my doctor bumped it to Atorvastatin 20mg once daily last month."
        )
    )

    tx_input = st.text_area("Doctor–Patient Transcript (Synthetic Only)", value=default_tx, height=200)

    with st.expander("Inspect or Edit Prompt Templates (v1 vs v2)"):
        ep1, ep2 = st.columns(2)
        with ep1:
            v1_prompt_text = st.text_area("Prompt v1 (Baseline)", value=default_v1_prompt, height=240)
        with ep2:
            v2_prompt_text = st.text_area("Prompt v2 (Hardened)", value=default_v2_prompt, height=240)

    run_live = st.button("Run Prompt v1 vs. Prompt v2 Live (Groq)", type="primary", disabled=not has_key)

    if run_live:
        api_key = os.environ.get("GROQ_API_KEY", "")
        if len(tx_input.strip()) < 20:
            st.error("Please enter a transcript of at least 20 characters.")
        else:
            gt = (
                GroundTruthFacts.model_validate(chosen_sample["ground_truth"])
                if chosen_sample
                else GroundTruthFacts()
            )
            live_case = TranscriptCase(
                case_id=chosen_sample["case_id"] if chosen_sample else "CASE_999",
                category=chosen_sample["category"] if chosen_sample else "Custom Live Test",
                specialty=chosen_sample["specialty"] if chosen_sample else "General Medicine",
                transcript_text=tx_input,
                ground_truth=gt,
            )
            with st.spinner(f"Running Prompt v1 and Prompt v2 live via {model_choice}..."):
                try:
                    live_v1_soap = _run_groq_prompt(live_case, v1_prompt_text, "v1_baseline", api_key, model_choice)
                    live_v2_soap = _run_groq_prompt(live_case, v2_prompt_text, "v2_hardened", api_key, model_choice)
                    live_v1_qa = evaluate_soap_note(live_case, live_v1_soap)
                    live_v2_qa = evaluate_soap_note(live_case, live_v2_soap)
                    st.session_state["last_live"] = {
                        "case_id": live_case.case_id,
                        "category": live_case.category,
                        "specialty": live_case.specialty,
                        "transcript_text": live_case.transcript_text,
                        "model_id": model_choice,
                        "v1_soap": live_v1_soap.soap_note.model_dump(),
                        "v1_quotes": live_v1_soap.evidence_quotes,
                        "v1_qa": live_v1_qa.model_dump(mode="json", by_alias=True),
                        "v2_soap": live_v2_soap.soap_note.model_dump(),
                        "v2_quotes": live_v2_soap.evidence_quotes,
                        "v2_qa": live_v2_qa.model_dump(mode="json", by_alias=True),
                    }
                except Exception as exc:
                    st.error(f"Groq request failed: {exc}")

    if "last_live" in st.session_state:
        res = st.session_state["last_live"]
        st.markdown("---")
        c1, c2 = st.columns(2)
        with c1:
            _render_soap_panel("Prompt v1 (Baseline)", res["v1_soap"], res["v1_qa"], res["v1_quotes"])
        with c2:
            _render_soap_panel("Prompt v2 (Hardened)", res["v2_soap"], res["v2_qa"], res["v2_quotes"])

# =====================================================================
# TAB 2: 20-CASE BENCHMARK RESULTS
# =====================================================================
with tab_bench:
    if not benchmark:
        st.warning("No bundled benchmark data found at `data/groq_benchmark_results.json`.")
    else:
        s = benchmark["summary"]
        b, c = s["baseline"], s["candidate"]
        st.caption(f"Mode: `{s['mode']}` | Temperature: `0.0` | Generated: `{s['generated_at']}`")

        kcols = st.columns(5)
        kpis = [
            ("Pass Rate (v2)", f"{c['pass_rate_pct']:.1f}%", f"+{s['pass_rate_delta_pp']:.1f} pp vs v1 ({b['pass_rate_pct']:.1f}%)"),
            ("Hallucination Rate", f"{c['hallucination_rate_pct']:.1f}%", f"-{s['hallucination_reduction_pp']:.1f} pp vs v1 ({b['hallucination_rate_pct']:.1f}%)"),
            ("Negation Accuracy", f"{c['negation_accuracy_pct']:.1f}%", f"v1: {b['negation_accuracy_pct']:.1f}%"),
            ("PHI Clean Rate", f"{c['phi_clean_rate_pct']:.1f}%", f"v1: {b['phi_clean_rate_pct']:.1f}% (12 -> 0 leaks)"),
            ("Total Defects", str(c["total_defects"]), f"-{s['defect_reduction_pct']:.1f}% vs v1 ({b['total_defects']})"),
        ]
        for col, (lbl, val, delta) in zip(kcols, kpis):
            col.markdown(
                f'<div class="kpi-card"><div class="kpi-label">{lbl}</div>'
                f'<div class="kpi-val">{val}</div><div class="kpi-delta">{delta}</div></div>',
                unsafe_allow_html=True,
            )

        st.markdown("### Side-by-Side Encounter Inspector")
        filter_cat = st.selectbox(
            "Filter by Category",
            ["All Categories"] + sorted({x["category"] for x in benchmark["cases"]}),
        )
        filtered = [
            x for x in benchmark["cases"] if filter_cat == "All Categories" or x["category"] == filter_cat
        ]
        label_map = {f"{x['case_id']} — {x['category']} ({x['specialty']})": x for x in filtered}
        selected = label_map[st.selectbox("Select Encounter", list(label_map.keys()))]

        ct, cv1, cv2 = st.columns([1.0, 1.0, 1.0])
        with ct:
            st.markdown("#### Source Transcript")
            st.caption(f"Tags: {', '.join(selected['edge_case_tags'])}")
            st.text_area("Transcript", selected["transcript_text"], height=360, disabled=True, label_visibility="collapsed")
            with st.expander("Ground-Truth Clinical Facts"):
                st.json(selected["ground_truth"])
        with cv1:
            _render_soap_panel("Prompt v1", selected["v1_soap"], selected["v1_qa"], selected["v1_quotes"])
        with cv2:
            _render_soap_panel("Prompt v2", selected["v2_soap"], selected["v2_qa"], selected["v2_quotes"])

# =====================================================================
# TAB 3: ONE-CLICK JIRA/LINEAR BUG REPORT & DOCTOR SUMMARY
# =====================================================================
with tab_ticket:
    st.markdown("Translate technical AI failures into both a **plain-English summary for US clinicians** and a **Jira/Linear-ready engineering bug report**.")
    ticket_options: Dict[str, dict] = {}
    if "last_live" in st.session_state:
        ll = st.session_state["last_live"]
        ticket_options[f"Latest Live Run — {ll['case_id']} ({ll['category']})"] = ll
    if benchmark:
        for item in benchmark["cases"]:
            if not item["v1_qa"].get("pass") or not item["v2_qa"].get("pass"):
                ticket_options[f"{item['case_id']} — {item['category']} ({item['specialty']})"] = {
                    **item,
                    "model_id": "openai/gpt-oss-120b",
                }

    if not ticket_options:
        st.info("No failed cases available yet.")
    else:
        chosen_ticket_key = st.selectbox("Select Failed Encounter", list(ticket_options.keys()))
        t = ticket_options[chosen_ticket_key]

        st.markdown("### Plain-English Summary (For Doctors & Clinic Owners)")
        st.info(_build_doctor_summary(t["case_id"], t["category"], t["v1_qa"], t["v2_qa"]))

        st.markdown("### Engineering Bug Report (Copy to Jira / Linear / Slack)")
        md_ticket = _build_jira_ticket(
            case_id=t["case_id"],
            category=t["category"],
            specialty=t["specialty"],
            transcript=t["transcript_text"],
            v1_soap=t["v1_soap"],
            v1_qa=t["v1_qa"],
            v2_qa=t["v2_qa"],
            model_id=t.get("model_id", "openai/gpt-oss-120b"),
        )
        st.code(md_ticket, language="markdown")
        st.download_button(
            "Download Bug Report (.md)",
            data=md_ticket,
            file_name=f"BUG_{t['case_id']}.md",
            mime="text/markdown",
        )
