<p align="center">
  <img src="app/assets/mediqa_icon.svg" alt="MediQA Icon" width="64" height="64" />
</p>

<h1 align="center">MediQA — Clinical SOAP Note Generator & Automated AI QA Workbench</h1>

<p align="center">
  End-to-end ambient AI documentation QA pipeline built for US healthcare scribe workflows.<br />
  Generates structured SOAP notes, detects hallucinations & HIPAA PHI leaks, benchmarks Prompt v1 vs. v2, and exports Jira/Linear-ready engineering bug reports.
</p>

<p align="center">
  <a href="https://clinical-soap-audit.streamlit.app/"><strong>Live Workbench (Streamlit Cloud)</strong></a> &middot;
  <a href="https://github.com/mhjayeed715/MediQA/compare/v1.0-baseline...v2.0-hardened"><strong>v1.0 &rarr; v2.0 QA Diff</strong></a> &middot;
  <a href="docs/qa_comparison_report.md"><strong>Full Benchmark Report</strong></a> &middot;
  <a href="docs/sample_bug_report.md"><strong>Sample Bug Reports</strong></a>
</p>

---

> **Privacy & Synthetic Data Disclaimer:** All doctor–patient transcripts, encounters, and personal identifiers in this repository are **100% synthetic**. Zero real patient data or Protected Health Information (PHI) is used anywhere in this project.

## Live Demo

- **Interactive Streamlit Workbench:** [https://clinical-soap-audit.streamlit.app/](https://clinical-soap-audit.streamlit.app/)
  - **Live Prompt Tester (Groq):** Paste any synthetic transcript (or pick from 20 adversarial edge cases), inspect or tweak Prompt v1 & v2 live, and run real-time SOAP generation with QA flags and highlighted HIPAA redaction badges.
  - **20-Case Benchmark Results:** Explore the pre-run `openai/gpt-oss-120b` + `--llm-judge` audit side-by-side (Transcript | Prompt v1 | Prompt v2 | Ground Truth).
  - **Bug Report & Doctor Summary:** Translate any failed encounter into both a **plain-English clinician summary** and a downloadable **Jira/Linear-ready Markdown bug ticket**.
- **Version Progression (QA Story):** Compare [`v1.0-baseline`](https://github.com/mhjayeed715/MediQA/tree/v1.0-baseline) against [`v2.0-hardened`](https://github.com/mhjayeed715/MediQA/compare/v1.0-baseline...v2.0-hardened) on GitHub to see real defects caught, root-cause fixes, and UI/UX polish.

## Screenshots

### 1. Live Prompt Tester (Groq)
Paste any synthetic transcript (or pick from 20 edge cases), inspect or tweak Prompt v1 & v2, and run live side-by-side SOAP generation with QA flags and highlighted HIPAA redaction badges.

![Live Prompt Tester (Groq)](docs/screenshots/live_prompt_tester.png)

### 2. 20-Case Benchmark Results (`openai/gpt-oss-120b` + `--llm-judge`)
At-a-glance KPI comparison cards with `v1` vs. `v2` progress bars, defect reduction metrics, and a side-by-side encounter inspector.

![20-Case Benchmark Results](docs/screenshots/benchmark_dashboard.png)

### 3. Bug Report & Plain-English Doctor Summary
Translates any failed encounter into both a jargon-free clinician summary and a downloadable Jira/Linear-ready Markdown engineering ticket.

![Bug Report & Doctor Summary](docs/screenshots/bug_report_view.png)

---

## Live Benchmark Results (Groq `openai/gpt-oss-120b` + `--llm-judge`)

Evaluated across **20 synthetic clinical encounters** spanning 5 edge-case categories: *Standard Visits (5)*, *Negation-Heavy (5)*, *Conflicting / Self-Corrected Dosages (4)*, *Multi-Speaker / Noisy (3)*, and *PHI-Heavy (3)*.

| Metric | Prompt v1 (Baseline) | Prompt v2 (Hardened) | Improvement | Target |
| :--- | :---: | :---: | :---: | :---: |
| **Overall Case Pass Rate** | 30.0% (6/20) | **60.0% (12/20)** | **+30.0 pp** | Maximize |
| **Hallucination Rate** | 35.0% (7/20) | **5.0% (1/20)** | **-30.0 pp** | < 2.0% |
| **Critical Omission / Dosage Error** | 55.0% (11/20) | **35.0% (7/20)** | **-20.0 pp** | 0.0% |
| **Negation Accuracy** | 100.0% | **100.0%** | +0.0 pp | 100.0% |
| **PHI Clean Rate (No Leaks)** | 85.0% (17/20) | **100.0% (20/20)** | **+15.0 pp** (12 &rarr; 0 leaks) | 100.0% |
| **Total Defects Flagged** | 30 (11 Critical, 19 High) | **8 (7 Critical, 1 High)** | **-73.3%** | 0 Critical |

*Source:* [docs/qa_comparison_report.md](docs/qa_comparison_report.md) & [data/groq_benchmark_results.json](data/groq_benchmark_results.json) (`temperature=0.0`, generated `2026-12-30`).

## Real Bugs Caught & Fixed During QA Iteration

1. **Prompt Template Brace Crash (`KeyError`):** Calling Python `.format()` on templates containing literal JSON schema braces crashed live Groq/Gemini inference. Fixed by switching to `.replace()` in [src/generator.py](src/generator.py) and [src/evaluator.py](src/evaluator.py).
2. **Groq Model Availability & Rate-Limit Resilience:** Replaced deprecated `llama-3.3-70b-versatile` (404) with `openai/gpt-oss-120b` and added automatic HTTP 429 retry/backoff for Groq's 8,000 TPM tier.
3. **Evaluator False Positive on Valid Medication Phrasing (`CASE_018`):** Live testing caught valid outputs like `"Cetirizine 10\u202fmg orally once daily"` failing naive exact substring matching against `"Cetirizine 10mg once daily"`. Added `_normalize_med_text()` in [src/evaluator.py](src/evaluator.py) (with regression test in [tests/test_evaluator.py](tests/test_evaluator.py)) to normalize Unicode spaces, unit spacing, and optional oral route words.
4. **Dark-Mode Readability on Streamlit Cloud:** Locked a clean clinical light theme via [.streamlit/config.toml](.streamlit/config.toml) and explicit high-contrast text tokens inside custom cards so OS dark mode never washes out clinical notes.

---

## Architecture (4-Stage Pipeline)

1. **Ingestion (`src/loader.py`):** Loads and validates synthetic `.jsonl`/`.json` encounters with Pydantic v2 ground-truth schemas (allergies, final vs. superseded medication dosages, negated symptoms, vitals, and injected mock PHI).
2. **Generation (`src/generator.py`):** Produces structured SOAP JSON with chain-of-evidence quotes at `temperature=0.0` via **Groq**, **Gemini**, or deterministic offline **`--mock`** mode using versioned prompts (`prompts/v1_baseline.txt`, `prompts/v2_hardened.txt`).
3. **QA & Audit (`src/evaluator.py`, `src/phi_scanner.py`):** Combines deterministic checks (HIPAA Safe Harbor regex + injected PHI audit, negation preservation, normalized allergy/dosage checks, hallucinated vital detection, SOAP section boundaries) with optional **LLM-as-a-Judge** (`prompts/judge_prompt.txt`).
4. **Reporting & UI (`src/metrics.py`, `src/reporter.py`, `app/streamlit_app.py`):** Computes Prompt v1 vs. v2 deltas, renders Markdown and interactive Lenis-enabled HTML dashboards, exports Jira/Linear bug reports, and powers the live Streamlit Cloud workbench.

## Repository Structure

```text
MediQA/
├── .streamlit/config.toml              # Clinical light theme config for Streamlit Cloud
├── app/
│   ├── assets/mediqa_icon.svg          # Custom MediQA favicon / brand mark
│   └── streamlit_app.py                # Live Groq QA workbench (3 tabs)
├── data/
│   ├── synthetic_transcripts.jsonl     # 20 synthetic clinical encounters (5 categories)
│   └── groq_benchmark_results.json     # Compact real Groq benchmark bundle (84 KB)
├── docs/
│   ├── qa_comparison_report.md         # Live Groq Prompt v1 vs v2 Markdown report
│   ├── qa_comparison_report.html       # Interactive HTML QA dashboard (served via Vercel)
│   └── sample_bug_report.md            # Curated Jira/Linear engineering bug tickets
├── prompts/
│   ├── v1_baseline.txt                 # Baseline SOAP prompt
│   ├── v2_hardened.txt                 # Hardened guardrails + PHI redaction + evidence quotes
│   └── judge_prompt.txt                # LLM-as-a-Judge rubric prompt
├── src/
│   ├── schemas.py                      # Pydantic v2 models
│   ├── loader.py                       # JSON/JSONL dataset loader
│   ├── generator.py                    # Groq, Gemini, and offline --mock SOAP generator
│   ├── phi_scanner.py                  # Deterministic mock HIPAA PHI leak scanner
│   ├── evaluator.py                    # Deterministic + LLM-as-a-Judge QA evaluator
│   ├── metrics.py                      # KPI aggregation & A/B delta engine
│   ├── reporter.py                     # Markdown/HTML reports & Jira/Linear ticket exporter
│   └── cli.py                          # CLI runner (auto-loads .env via python-dotenv)
├── tests/                              # Unit & E2E tests (13 passing)
├── run_eval.py                         # Root CLI entrypoint
├── requirements.txt                    # Python dependencies
├── vercel.json                         # Static HTML dashboard rewrite for Vercel
└── .env.example                        # Environment variable template
```

*(Local `outputs/` artifacts and `.env` secrets are intentionally gitignored.)*

---

## Quickstart

### 1. Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure API Key (`.env`)
Copy `.env.example` to `.env` and add your Groq (or Gemini) key:
```env
MEDIQA_PROVIDER=groq
GROQ_API_KEY=gsk_your_key_here
GROQ_MODEL=openai/gpt-oss-120b
```

### 3. Run the CLI Benchmark
```powershell
# Live Groq A/B test with LLM-as-a-Judge
python run_eval.py --ab-test --provider groq --llm-judge

# Fast offline deterministic run (no API key needed)
python run_eval.py --ab-test --mock

# Reproduce a single encounter (e.g., CASE_018)
python run_eval.py --prompt v2 --case CASE_018 --provider groq
```

### 4. Run the Streamlit Workbench Locally
```powershell
streamlit run app/streamlit_app.py
```

### 5. Run Unit Tests
```powershell
python -m unittest discover -s tests -v
```
