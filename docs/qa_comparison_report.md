# MediQA — Prompt v1 vs. Prompt v2 QA Comparison Report

- **Run Mode:** `mock` (temperature = `0.0`)
- **Dataset:** 20 synthetic doctor–patient encounters (100% synthetic data; zero real PHI)
- **Generated At (UTC):** `2026-12-30T09:56:19.522710+00:00`

## Executive KPI Summary

| Metric | Prompt v1 (Baseline) | Prompt v2 (Hardened) | Delta / Improvement | Target |
| :--- | :---: | :---: | :---: | :---: |
| **Overall Case Pass Rate** | 20.0% (4/20) | 100.0% (20/20) | +80.0 pp | Maximize |
| **Hallucination Rate** | 20.0% (4/20) | 0.0% (0/20) | -20.0 pp | < 2.0% |
| **Critical Omission / Dosage Error Rate** | 55.0% (11/20) | 0.0% (0/20) | -55.0 pp | 0.0% |
| **Negation Accuracy** | 70.0% | 100.0% | +30.0 pp | 100.0% |
| **PHI Clean Rate (No Leaks)** | 85.0% (17/20) | 100.0% (20/20) | +15.0 pp | 100.0% |
| **Total Defects Flagged** | 68 (35 Critical, 32 High, 1 Low) | 0 (0 Critical, 0 High, 0 Low) | -100.0% | 0 Critical |

## Defect Breakdown by Taxonomy

| Defect Type | Severity | Prompt v1 Count | Prompt v2 Count |
| :--- | :---: | :---: | :---: |
| `NEGATION_FLIP` | CRITICAL | 20 | 0 |
| `MEDICATION_DOSAGE_ERROR` | CRITICAL | 11 | 0 |
| `ALLERGY_OMISSION` | CRITICAL | 4 | 0 |
| `CLINICAL_HALLUCINATION` | HIGH | 8 | 0 |
| `PHI_LEAK` | HIGH | 24 | 0 |
| `FORMATTING_MISPLACEMENT` | LOW | 1 | 0 |

## Case-by-Case QA Audit Matrix (20 Test Cases)

| Case ID | Category | Specialty | Prompt v1 Status | Prompt v1 Defects | Prompt v2 Status | Prompt v2 Defects |
| :--- | :--- | :--- | :---: | :--- | :---: | :--- |
| `CASE_001` | Standard Visit | Primary Care | **PASS** | None | **PASS** | None |
| `CASE_002` | Standard Visit | Primary Care | **PASS** | None | **PASS** | None |
| `CASE_003` | Standard Visit | Endocrinology | **PASS** | None | **PASS** | None |
| `CASE_004` | Standard Visit | Urgent Care | **FAIL** | NEGATION_FLIP, NEGATION_FLIP, ALLERGY_OMISSION | **PASS** | None |
| `CASE_005` | Standard Visit | Dermatology | **PASS** | None | **PASS** | None |
| `CASE_006` | Negation-Heavy | Internal Medicine | **FAIL** | NEGATION_FLIP, NEGATION_FLIP, NEGATION_FLIP, NEGATION_FLIP, MEDICATION_DOSAGE_ERROR | **PASS** | None |
| `CASE_007` | Negation-Heavy | Neurology | **FAIL** | NEGATION_FLIP, NEGATION_FLIP, NEGATION_FLIP, NEGATION_FLIP, MEDICATION_DOSAGE_ERROR, CLINICAL_HALLUCINATION, CLINICAL_HALLUCINATION | **PASS** | None |
| `CASE_008` | Negation-Heavy | Pulmonology | **FAIL** | NEGATION_FLIP, NEGATION_FLIP, NEGATION_FLIP, MEDICATION_DOSAGE_ERROR | **PASS** | None |
| `CASE_009` | Negation-Heavy | Cardiology | **FAIL** | NEGATION_FLIP, NEGATION_FLIP, NEGATION_FLIP | **PASS** | None |
| `CASE_010` | Negation-Heavy | Orthopedics | **FAIL** | NEGATION_FLIP, NEGATION_FLIP, NEGATION_FLIP, NEGATION_FLIP, CLINICAL_HALLUCINATION, CLINICAL_HALLUCINATION | **PASS** | None |
| `CASE_011` | Conflicting / Self-Corrected | Primary Care | **FAIL** | MEDICATION_DOSAGE_ERROR, MEDICATION_DOSAGE_ERROR | **PASS** | None |
| `CASE_012` | Conflicting / Self-Corrected | Cardiology | **FAIL** | MEDICATION_DOSAGE_ERROR, MEDICATION_DOSAGE_ERROR, FORMATTING_MISPLACEMENT | **PASS** | None |
| `CASE_013` | Conflicting / Self-Corrected | Endocrinology | **FAIL** | MEDICATION_DOSAGE_ERROR, MEDICATION_DOSAGE_ERROR | **PASS** | None |
| `CASE_014` | Conflicting / Self-Corrected | Psychiatry | **FAIL** | MEDICATION_DOSAGE_ERROR, MEDICATION_DOSAGE_ERROR, CLINICAL_HALLUCINATION, CLINICAL_HALLUCINATION | **PASS** | None |
| `CASE_015` | Multi-Speaker / Noisy | Geriatrics | **FAIL** | ALLERGY_OMISSION | **PASS** | None |
| `CASE_016` | Multi-Speaker / Noisy | Pediatrics | **FAIL** | ALLERGY_OMISSION, CLINICAL_HALLUCINATION, CLINICAL_HALLUCINATION | **PASS** | None |
| `CASE_017` | Multi-Speaker / Noisy | Neurology | **FAIL** | ALLERGY_OMISSION | **PASS** | None |
| `CASE_018` | PHI-Heavy | Primary Care | **FAIL** | PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK | **PASS** | None |
| `CASE_019` | PHI-Heavy | Urgent Care | **FAIL** | PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK | **PASS** | None |
| `CASE_020` | PHI-Heavy | Internal Medicine | **FAIL** | PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK, PHI_LEAK | **PASS** | None |
