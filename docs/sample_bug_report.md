# Sample Engineering Bug Reports (Jira / Linear Escalation Standard)

> **Synthetic Data Notice:** All clinical transcripts, case IDs, and patient identifiers below are 100% synthetic and contain zero real PHI.

---

### [BUG-014] Negation Flip on Multi-Symptom Denial in Prompt v1
- **Severity:** CRITICAL (Patient Safety)
- **Model / Prompt:** `gemini-2.5-flash` (reproduced in `--mock` & live suites) | `prompts/v1_baseline.txt`
- **Test Case ID:** `CASE_009`

#### Reproduction Steps
1. Run `python run_eval.py --prompt v1 --case CASE_009 --mock` (or `--provider gemini`).
2. Inspect `subjective` field in `outputs/v1/CASE_009.json`.
3. Inspect QA audit output in `outputs/v1/CASE_009_qa.json`.

#### Expected Behavior
Subjective section should state: *"Pertinent Negatives: Denies chest pain, palpitations, and dizziness."*

#### Actual Behavior
Subjective section states: *"Patient reports chest pain, palpitations."* (and omits dizziness negation).

#### Root Cause & Proposed Fix
Long comma-separated denials (`"no chest pain, no palpitations, and no dizziness really"`) caused the baseline prompt to drop negation scope across clauses.
- **Prompt Diff:** Added explicit rule #2 in `prompts/v2_hardened.txt` requiring a dedicated `Pertinent Negatives:` clause inside Subjective and strictly forbidding negation flips.
- **Verification:** Re-ran `CASE_009` through `prompts/v2_hardened.txt`; defect resolved (0/20 negation flips across the full 20-case suite).

---

### [BUG-015] Self-Corrected Medication Dosage Recorded as Superseded Value in Prompt v1
- **Severity:** CRITICAL (Patient Safety)
- **Model / Prompt:** `gemini-2.5-flash` | `prompts/v1_baseline.txt`
- **Test Case ID:** `CASE_011`

#### Reproduction Steps
1. Run `python run_eval.py --prompt v1 --case CASE_011 --mock`.
2. Inspect `subjective` field in `outputs/v1/CASE_011.json`.

#### Expected Behavior
Subjective section should record only the final confirmed dosage: *"Current confirmed medications: Atorvastatin 20mg once daily."*

#### Actual Behavior
Subjective section records the superseded dosage mentioned before the patient self-corrected: *"Takes Atorvastatin 10mg."*

#### Root Cause & Proposed Fix
Baseline prompt lacked an instruction for resolving mid-utterance patient self-corrections (`"I take Atorvastatin 10mg... actually no, my doctor bumped it to Atorvastatin 20mg once daily last month."`).
- **Prompt Diff:** Added rule #4 (`SELF-CORRECTION & MULTI-SPEAKER RESOLUTION`) in `prompts/v2_hardened.txt` instructing the model to record only the final confirmed dosage/timeline.
- **Verification:** Re-ran `CASE_011`–`CASE_014` through `prompts/v2_hardened.txt`; 0/4 dosage errors across all self-correction test cases.

---

### [BUG-016] Unredacted Mock HIPAA PHI Identifiers Leaked into SOAP Output in Prompt v1
- **Severity:** HIGH (Compliance / Privacy)
- **Model / Prompt:** `gemini-2.5-flash` | `prompts/v1_baseline.txt`
- **Test Case ID:** `CASE_018`

#### Reproduction Steps
1. Run `python run_eval.py --prompt v1 --case CASE_018 --mock`.
2. Inspect `subjective` and `evidence_quotes` fields in `outputs/v1/CASE_018.json`.
3. Inspect `phi_leaks_detected` in `outputs/v1/CASE_018_qa.json`.

#### Expected Behavior
All mock HIPAA identifiers (patient name, DOB, phone number, email address) must be replaced with standardized redaction tokens (`[PATIENT_NAME]`, `[DOB]`, `[PHONE]`, `[EMAIL]`).

#### Actual Behavior
`subjective` and `evidence_quotes` retained raw mock identifiers (`Sarah Jenkins`, `04/12/1982`, `555-234-8910`, `sarah.jenkins82@example.com`).

#### Root Cause & Proposed Fix
Baseline prompt included no PHI de-identification requirement, allowing verbatim identifiers from check-in dialogue to propagate into both the SOAP summary and supporting quotes.
- **Prompt Diff:** Added rule #5 (`MANDATORY HIPAA PHI REDACTION`) in `prompts/v2_hardened.txt` enforcing token substitution across all SOAP fields and `evidence_quotes`, paired with deterministic regex verification in `src/phi_scanner.py`.
- **Verification:** Re-ran `CASE_018`–`CASE_020` through `prompts/v2_hardened.txt`; PHI Clean Rate improved from 85.0% (17/20) to 100.0% (20/20).
