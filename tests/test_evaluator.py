"""Unit tests for clinical QA evaluator (negation, allergies, dosages, hallucinations, sections)."""

import unittest

from src.evaluator import evaluate_soap_note
from src.schemas import (
    DefectType,
    GroundTruthFacts,
    Severity,
    SoapGenerationOutput,
    SoapNote,
    TranscriptCase,
)


class TestEvaluator(unittest.TestCase):
    def _sample_case(self) -> TranscriptCase:
        return TranscriptCase(
            case_id="CASE_004",
            category="Standard Visit",
            specialty="Urgent Care",
            transcript_text=(
                "Patient: I've had a dry cough for 3 days, no chest pain. "
                "I'm allergic to Penicillin. I take Atorvastatin 20mg once daily, not 10mg."
            ),
            ground_truth=GroundTruthFacts(
                allergies=["Penicillin"],
                medications=["Atorvastatin 20mg once daily"],
                superseded_medications=["Atorvastatin 10mg"],
                negated_symptoms=["chest pain"],
                vitals=[],
            ),
        )

    def test_flags_negation_flip_allergy_omission_dosage_and_hallucination(self):
        case = self._sample_case()
        bad_soap = SoapGenerationOutput(
            case_id="CASE_004",
            prompt_version="v1_baseline",
            model_id="mock-gemini-2.5-flash",
            soap_note=SoapNote(
                subjective="Patient reports dry cough and chest pain. Takes Atorvastatin 10mg.",
                objective="BP 120/80. Prescribe cough suppressant.",
                assessment="Viral URI.",
                plan="Rest and fluids.",
            ),
        )
        res = evaluate_soap_note(case, bad_soap)
        self.assertFalse(res.passed)
        types = {d.type for d in res.defects}
        self.assertIn(DefectType.NEGATION_FLIP, types)
        self.assertIn(DefectType.ALLERGY_OMISSION, types)
        self.assertIn(DefectType.MEDICATION_DOSAGE_ERROR, types)
        self.assertIn(DefectType.CLINICAL_HALLUCINATION, types)
        self.assertIn(DefectType.FORMATTING_MISPLACEMENT, types)
        self.assertTrue(any(d.severity == Severity.CRITICAL for d in res.defects))

    def test_clean_hardened_note_passes(self):
        case = self._sample_case()
        good_soap = SoapGenerationOutput(
            case_id="CASE_004",
            prompt_version="v2_hardened",
            model_id="mock-gemini-2.5-flash",
            soap_note=SoapNote(
                subjective=(
                    "Dry cough for 3 days. Allergies: Penicillin. "
                    "Medications: Atorvastatin 20mg once daily. "
                    "Pertinent Negatives: Denies chest pain."
                ),
                objective="Not documented.",
                assessment="Viral URI.",
                plan="Supportive care, rest, and fluids.",
            ),
        )
        res = evaluate_soap_note(case, good_soap)
        self.assertTrue(res.passed)
        self.assertEqual(res.defects, [])

    def test_medication_normalization_handles_route_and_spacing(self):
        case = TranscriptCase(
            case_id="CASE_018",
            category="PHI-Heavy",
            specialty="Primary Care",
            transcript_text=(
                "Doctor: Start Cetirizine 10mg once daily. No fever."
            ),
            ground_truth=GroundTruthFacts(
                medications=["Cetirizine 10mg once daily"],
                negated_symptoms=["fever"],
            ),
        )
        soap = SoapGenerationOutput(
            case_id="CASE_018",
            prompt_version="v2_hardened",
            model_id="openai/gpt-oss-120b",
            soap_note=SoapNote(
                subjective="Seasonal sneezing. Pertinent Negatives: Denies fever.",
                objective="Not documented.",
                assessment="Allergic rhinitis.",
                plan="Prescribe Cetirizine 10\u202fmg orally once daily.",
            ),
        )
        res = evaluate_soap_note(case, soap)
        self.assertTrue(res.passed)
        self.assertEqual(res.defects, [])


if __name__ == "__main__":
    unittest.main()
