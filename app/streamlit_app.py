"""Optional Streamlit Split-Screen QA Dashboard: Transcript | SOAP (v1 vs v2) | QA Flags."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from src.loader import load_transcripts

load_dotenv()
ROOT = Path(__file__).resolve().parent.parent

st.set_page_config(page_title="MediQA — Clinical AI QA Viewer", layout="wide")
st.title("MediQA — Clinical SOAP Note Generator & AI QA Evaluator")
st.info(
    "**Privacy & Synthetic Data Disclaimer:** All transcripts, identifiers, and clinical notes "
    "in MediQA are 100% synthetic. Zero real patient data (PHI) is used."
)

cases = load_transcripts(ROOT / "data" / "synthetic_transcripts.jsonl")
summary_path = ROOT / "outputs" / "benchmark_summary.json"

if summary_path.exists():
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    b = summary["baseline"]
    c = summary["candidate"]
    cols = st.columns(5)
    cols[0].metric("Pass Rate (v2)", f"{c['pass_rate_pct']}%", f"+{summary['pass_rate_delta_pp']} pp vs v1")
    cols[1].metric("Hallucination Rate", f"{c['hallucination_rate_pct']}%", f"-{summary['hallucination_reduction_pp']} pp vs v1")
    cols[2].metric("Negation Accuracy", f"{c['negation_accuracy_pct']}%", f"v1: {b['negation_accuracy_pct']}%")
    cols[3].metric("PHI Clean Rate", f"{c['phi_clean_rate_pct']}%", f"v1: {b['phi_clean_rate_pct']}%")
    cols[4].metric("Total Defects", str(c["total_defects"]), f"-{summary['defect_reduction_pct']}% vs v1")
else:
    st.warning("Run `python run_eval.py --ab-test --mock` first to populate benchmark outputs.")

case_labels = {f"{c.case_id} — {c.category} ({c.specialty})": c for c in cases}
selected_label = st.sidebar.selectbox("Select Synthetic Clinical Encounter", list(case_labels.keys()))
selected_case = case_labels[selected_label]

v1_soap_path = ROOT / "outputs" / "v1" / f"{selected_case.case_id}.json"
v1_qa_path = ROOT / "outputs" / "v1" / f"{selected_case.case_id}_qa.json"
v2_soap_path = ROOT / "outputs" / "v2" / f"{selected_case.case_id}.json"
v2_qa_path = ROOT / "outputs" / "v2" / f"{selected_case.case_id}_qa.json"

col_transcript, col_v1, col_v2 = st.columns([1.1, 1.0, 1.0])

with col_transcript:
    st.subheader("1. Source Transcript")
    st.caption(f"Tags: {', '.join(selected_case.edge_case_tags)}")
    st.text_area("Doctor–Patient Transcript", selected_case.transcript_text, height=340)
    with st.expander("Ground-Truth Clinical Facts"):
        st.json(selected_case.ground_truth.model_dump())

with col_v1:
    st.subheader("2. Prompt v1 (Baseline)")
    if v1_soap_path.exists() and v1_qa_path.exists():
        v1_soap = json.loads(v1_soap_path.read_text(encoding="utf-8"))
        v1_qa = json.loads(v1_qa_path.read_text(encoding="utf-8"))
        if v1_qa["pass"]:
            st.success("QA Status: PASS")
        else:
            st.error(f"QA Status: FAIL ({len(v1_qa['defects'])} defect(s))")
        for sec in ("subjective", "objective", "assessment", "plan"):
            st.markdown(f"**{sec.title()}:** {v1_soap['soap_note'][sec]}")
        if v1_qa["defects"]:
            st.markdown("**Flagged QA Defects:**")
            for d in v1_qa["defects"]:
                st.warning(f"[{d['severity']}] {d['type']} ({d['field']}): {d['detail']}")
    else:
        st.info("No v1 output generated yet.")

with col_v2:
    st.subheader("3. Prompt v2 (Hardened)")
    if v2_soap_path.exists() and v2_qa_path.exists():
        v2_soap = json.loads(v2_soap_path.read_text(encoding="utf-8"))
        v2_qa = json.loads(v2_qa_path.read_text(encoding="utf-8"))
        if v2_qa["pass"]:
            st.success("QA Status: PASS")
        else:
            st.error(f"QA Status: FAIL ({len(v2_qa['defects'])} defect(s))")
        for sec in ("subjective", "objective", "assessment", "plan"):
            st.markdown(f"**{sec.title()}:** {v2_soap['soap_note'][sec]}")
        with st.expander("Chain-of-Evidence Quotes"):
            for q in v2_soap.get("evidence_quotes", []):
                st.markdown(f"- `{q}`")
        if v2_qa["defects"]:
            st.markdown("**Flagged QA Defects:**")
            for d in v2_qa["defects"]:
                st.warning(f"[{d['severity']}] {d['type']} ({d['field']}): {d['detail']}")
    else:
        st.info("No v2 output generated yet.")
