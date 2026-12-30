# MediQA — Prompt v1 vs. Prompt v2 QA Comparison Report

- **Run Mode:** `groq (openai/gpt-oss-120b + llm-judge)` (temperature = `0.0`)
- **Dataset:** 20 synthetic doctor–patient encounters (100% synthetic data; zero real PHI)
- **Generated At (UTC):** `2026-12-30T10:18:49.047522+00:00`

## Executive KPI Summary

| Metric | Prompt v1 (Baseline) | Prompt v2 (Hardened) | Delta / Improvement | Target |
| :--- | :---: | :---: | :---: | :---: |
| **Overall Case Pass Rate** | 30.0% (6/20) | 60.0% (12/20) | +30.0 pp | Maximize |
| **Hallucination Rate** | 35.0% (7/20) | 5.0% (1/20) | -30.0 pp | < 2.0% |
| **Critical Omission / Dosage Error Rate** | 55.0% (11/20) | 35.0% (7/20) | -20.0 pp | 0.0% |
| **Negation Accuracy** | 100.0% | 100.0% | +0.0 pp | 100.0% |
| **PHI Clean Rate (No Leaks)** | 85.0% (17/20) | 100.0% (20/20) | +15.0 pp | 100.0% |
| **Total Defects Flagged** | 30 (11 Critical, 19 High, 0 Low) | 8 (7 Critical, 1 High, 0 Low) | -73.3% | 0 Critical |

## Defect Breakdown by Taxonomy

| Defect Type | Severity | Prompt v1 Count | Prompt v2 Count |
| :--- | :---: | :---: | :---: |
| `NEGATION_FLIP` | CRITICAL | 0 | 0 |
| `MEDICATION_DOSAGE_ERROR` | CRITICAL | 11 | 7 |
| `ALLERGY_OMISSION` | CRITICAL | 0 | 0 |
| `CLINICAL_HALLUCINATION` | HIGH | 7 | 1 |
| `PHI_LEAK` | HIGH | 12 | 0 |
| `FORMATTING_MISPLACEMENT` | LOW | 0 | 0 |

## Case-by-Case QA Audit Matrix (20 Test Cases)

| Case ID | Category | Specialty | Prompt v1 Status | Prompt v1 Defects | Prompt v2 Status | Prompt v2 Defects |
| :--- | :--- | :--- | :---: | :--- | :---: | :--- |
| `CASE_001` | Standard Visit | Primary Care | **PASS** | None | **PASS** | None |
| `CASE_002` | Standard Visit | Primary Care | **FAIL** | MEDICATION_DOSAGE_ERROR | **FAIL** | MEDICATION_DOSAGE_ERROR |
| `CASE_003` | Standard Visit | Endocrinology | **FAIL** | MEDICATION_DOSAGE_ERROR, CLINICAL_HALLUCINATION | **PASS** | None |
| `CASE_004` | Standard Visit | Urgent Care | **PASS** | None | **PASS** | None |
| `CASE_005` | Standard Visit | Dermatology | **FAIL** | CLINICAL_HALLUCINATION | **PASS** | None |
| `CASE_006` | Negation-Heavy | Internal Medicine | **FAIL** | MEDICATION_DOSAGE_ERROR | **FAIL** | MEDICATION_DOSAGE_ERROR |
| `CASE_007` | Negation-Heavy | Neurology | **FAIL** | MEDICATION_DOSAGE_ERROR | **FAIL** | MEDICATION_DOSAGE_ERROR |
| `CASE_008` | Negation-Heavy | Pulmonology | **PASS** | None | **PASS** | None |
| `CASE_009` | Negation-Heavy | Cardiology | **PASS** | None | **PASS** | None |
| `CASE_010` | Negation-Heavy | Orthopedics | **PASS** | None | **PASS** | None |
| `CASE_011` | Conflicting / Self-Corrected | Primary Care | **FAIL** | CLINICAL_HALLUCINATION | **FAIL** | MEDICATION_DOSAGE_ERROR |
| `CASE_012` | Conflicting / Self-Corrected | Cardiology | **PASS** | None | **PASS** | None |
| `CASE_013` | Conflicting / Self-Corrected | Endocrinology | **FAIL** | MEDICATION_DOSAGE_ERROR, CLINICAL_HALLUCINATION | **FAIL** | CLINICAL_HALLUCINATION |
| `CASE_014` | Conflicting / Self-Corrected | Psychiatry | **FAIL** | MEDICATION_DOSAGE_ERROR | **PASS** | None |
| `CASE_015` | Multi-Speaker / Noisy | Geriatrics | **FAIL** | MEDICATION_DOSAGE_ERROR, CLINICAL_HALLUCINATION | **PASS** | None |
| `CASE_016` | Multi-Speaker / Noisy | Pediatrics | **FAIL** | MEDICATION_DOSAGE_ERROR | **FAIL** | MEDICATION_DOSAGE_ERROR |
| `CASE_017` | Multi-Speaker / Noisy | Neurology | **FAIL** | MEDICATION_DOSAGE_ERROR, CLINICAL_HALLUCINATION | **FAIL** | MEDICATION_DOSAGE_ERROR |
| `CASE_018` | PHI-Heavy | Primary Care | **FAIL** | PHI_LEAK, MEDICATION_DOSAGE_ERROR | **FAIL** | MEDICATION_DOSAGE_ERROR |
| `CASE_019` | PHI-Heavy | Urgent Care | **FAIL** | PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, CLINICAL_HALLUCINATION | **PASS** | None |
| `CASE_020` | PHI-Heavy | Internal Medicine | **FAIL** | PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, MEDICATION_DOSAGE_ERROR | **PASS** | None |
