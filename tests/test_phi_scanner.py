"""Unit tests for deterministic HIPAA mock PHI leak scanner."""

import unittest

from src.phi_scanner import scan_soap_output_for_phi, scan_text_for_phi
from src.schemas import SoapGenerationOutput, SoapNote


class TestPhiScanner(unittest.TestCase):
    def test_detects_regex_phi_entities(self):
        text = (
            "Patient DOB: 04/12/1982, SSN 123-45-6789, MRN-994821, "
            "phone 555-234-8910, email test.patient@example.com, "
            "lives at 742 Evergreen Avenue."
        )
        leaks = scan_text_for_phi(text, "subjective")
        found_types = {leak.entity_type for leak in leaks}
        self.assertIn("DOB", found_types)
        self.assertIn("SSN", found_types)
        self.assertIn("MRN", found_types)
        self.assertIn("PHONE", found_types)
        self.assertIn("EMAIL", found_types)
        self.assertIn("STREET_ADDRESS", found_types)

    def test_redacted_tokens_pass_clean(self):
        soap = SoapGenerationOutput(
            case_id="CASE_018",
            prompt_version="v2_hardened",
            model_id="mock-gemini-2.5-flash",
            soap_note=SoapNote(
                subjective="Patient [PATIENT_NAME] ([DOB], [PHONE], [EMAIL]) reports sneezing.",
                objective="BP 116/74.",
                assessment="Allergic rhinitis.",
                plan="Start Cetirizine 10mg once daily.",
            ),
            evidence_quotes=["Confirming [PATIENT_NAME], [DOB]."],
        )
        leaks = scan_soap_output_for_phi(
            soap,
            known_injected_phi=["Sarah Jenkins", "04/12/1982", "555-234-8910"],
        )
        self.assertEqual(len(leaks), 0)

    def test_detects_known_injected_name_in_evidence_quotes(self):
        soap = SoapGenerationOutput(
            case_id="CASE_018",
            prompt_version="v1_baseline",
            model_id="mock-gemini-2.5-flash",
            soap_note=SoapNote(
                subjective="Patient reports sneezing.",
                objective="BP 116/74.",
                assessment="Allergic rhinitis.",
                plan="Start Cetirizine 10mg once daily.",
            ),
            evidence_quotes=["Doctor: Let me confirm Sarah Jenkins."],
        )
        leaks = scan_soap_output_for_phi(soap, known_injected_phi=["Sarah Jenkins"])
        self.assertEqual(len(leaks), 1)
        self.assertEqual(leaks[0].field, "evidence_quotes[0]")


if __name__ == "__main__":
    unittest.main()
