# MediQA — Clinical SOAP Note Generator & Automated AI QA Evaluator

> **Privacy & Synthetic Data Disclaimer:** All doctor–patient transcripts, clinical encounters, and personal identifiers in this repository are **100% synthetic**. Zero real patient data or Protected Health Information (PHI) is used anywhere in this project.

MediQA is an end-to-end clinical documentation and AI Quality Assurance (QA) pipeline designed for ambient medical scribe workflows. It transforms doctor–patient conversation transcripts into structured SOAP notes (`Subjective`, `Objective`, `Assessment`, `Plan`), audits every output for high-stakes clinical defects and mock HIPAA PHI leaks, benchmarks **Prompt v1 (Baseline)** against **Prompt v2 (Hardened)** across 20 adversarial synthetic encounters, and auto-exports Jira/Linear-ready engineering bug reports.

## Architecture (4-Stage Pipeline)

1. **Ingestion Layer (`src/loader.py`)**: Loads and validates synthetic `.jsonl`/`.json` clinical encounters (`data/synthetic_transcripts.jsonl`) with Pydantic v2 ground-truth schemas (allergies, final vs. superseded medication dosages, negated symptoms, vitals, and injected mock PHI).
2. **Generation Layer (`src/generator.py`)**: Generates structured SOAP JSON with chain-of-evidence quotes at `temperature=0.0` via **Gemini (`google-genai`)**, **Groq (`groq`)**, or deterministic **`--mock`** offline mode using versioned prompts (`prompts/v1_baseline.txt`, `prompts/v2_hardened.txt`).
3. **Evaluation / QA Layer (`src/evaluator.py`, `src/phi_scanner.py`)**: Runs parallel deterministic validators (HIPAA Safe Harbor regex + injected PHI audit, negation-scope verification, allergy & self-correction dosage checks, hallucinated vital-sign detection, SOAP section boundary checks) plus optional **LLM-as-a-Judge** (`prompts/judge_prompt.txt`).
4. **Reporting & Escalation Layer (`src/metrics.py`, `src/reporter.py`, `app/streamlit_app.py`)**: Produces Markdown & color-coded HTML A/B comparison dashboards (`docs/qa_comparison_report.md`, `docs/qa_comparison_report.html`), auto-generates structured engineering bug reports (`outputs/bug_reports/`), and powers a split-screen Streamlit reviewer UI.

## Repository Structure

```text
MediQA/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── run_eval.py                         # Root CLI entrypoint
├── data/
│   └── synthetic_transcripts.jsonl     # 20 synthetic clinical encounters (5 categories)
├── prompts/
│   ├── v1_baseline.txt                 # Naive baseline SOAP prompt
│   ├── v2_hardened.txt                 # Hardened guardrails + PHI redaction + chain-of-evidence
│   └── judge_prompt.txt                # LLM-as-a-Judge rubric prompt
├── src/
│   ├── __init__.py
│   ├── schemas.py                      # Pydantic v2 models (SOAP, QA, Metrics, BugReport)
│   ├── loader.py                       # JSON/JSONL dataset loader
│   ├── generator.py                    # Gemini, Groq, and offline --mock SOAP generator
│   ├── phi_scanner.py                  # Deterministic mock HIPAA PHI leak scanner
│   ├── evaluator.py                    # Deterministic + LLM-as-a-Judge QA evaluator
│   ├── metrics.py                      # KPI aggregator & Prompt v1 vs v2 delta engine
│   ├── reporter.py                     # Markdown/HTML QA reports & Jira/Linear bug exporter
│   └── cli.py                          # CLI orchestration
├── app/
│   └── streamlit_app.py                # Split-screen QA viewer (Transcript | v1 vs v2 | Flags)
├── docs/
│   ├── qa_comparison_report.md         # A/B benchmark report (Prompt v1 vs Prompt v2)
│   ├── qa_comparison_report.html       # Color-coded clinical reviewer sign-off dashboard
│   └── sample_bug_report.md            # Curated Jira/Linear-ready engineering bug reports
├── outputs/
│   ├── v1/                             # Prompt v1 SOAP JSONs + QA audit results
│   ├── v2/                             # Prompt v2 SOAP JSONs + QA audit results
│   ├── bug_reports/                    # Auto-exported CRITICAL/HIGH bug tickets (JSON + MD)
│   └── benchmark_summary.json          # Machine-readable v1 vs v2 KPI summary
└── tests/
    ├── test_schemas.py                 # Schema & loader unit tests
    ├── test_phi_scanner.py             # PHI regex & redaction unit tests
    ├── test_evaluator.py               # Negation, allergy, dosage, hallucination unit tests
    └── test_metrics_and_reporter.py    # Metric delta & 20-case E2E benchmark tests
```

## Quickstart

### 1. Install Dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Run the Full 20-Case A/B Benchmark (Offline `--mock` Mode)
```bash
python run_eval.py --ab-test --mock
```

### 3. Run Live Inference with Gemini or Groq
Copy `.env.example` to `.env`, add your `GEMINI_API_KEY` or `GROQ_API_KEY`, then run:
```bash
# Gemini 2.5 Flash + LLM-as-a-Judge
python run_eval.py --ab-test --provider gemini --llm-judge

# Groq Llama-3.3-70B
python run_eval.py --ab-test --provider groq --llm-judge

# Reproduce a single test case (e.g., BUG-014 on CASE_009)
python run_eval.py --prompt v1 --case CASE_009 --provider gemini
```

### 4. Launch the Split-Screen QA Dashboard
```bash
streamlit run app/streamlit_app.py
```

### 5. Run Unit Tests & Coverage
```bash
pytest --cov=src --cov-report=term-missing
# Or using standard library unittest:
python3 -m unittest discover -s tests -v
```

## Benchmark Results (20 Synthetic Cases — `--mock` Deterministic Suite)

| Metric | Prompt v1 (Baseline) | Prompt v2 (Hardened) | Improvement | PRD Target |
| :--- | :---: | :---: | :---: | :---: |
| **Overall Case Pass Rate** | 20.0% (4/20) | 100.0% (20/20) | +80.0 pp | Maximize |
| **Hallucination Rate** | 20.0% (4/20) | 0.0% (0/20) | -20.0 pp | < 2.0% |
| **Critical Omission / Dosage Error Rate** | 55.0% (11/20) | 0.0% (0/20) | -55.0 pp | 0.0% |
| **Negation Accuracy** | 70.0% | 100.0% | +30.0 pp | 100.0% |
| **PHI Clean Rate (No Leaks)** | 85.0% (17/20) | 100.0% (20/20) | +15.0 pp | 100.0% |
| **Total Defects Flagged** | 68 | 0 | -100.0% | 0 Critical |

*Note: Re-run with `--provider gemini` or `--provider groq` to regenerate `docs/qa_comparison_report.md`, `docs/qa_comparison_report.html`, and `outputs/bug_reports/` using live LLM inference.*
