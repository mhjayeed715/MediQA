"""Unit tests for Pydantic schemas and transcript loader."""

import json
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from src.loader import load_transcripts
from src.schemas import DefectType, QaDefect, QaEvaluationResult, Severity, SoapNote, TranscriptCase


class TestSchemasAndLoader(unittest.TestCase):
    def test_valid_transcript_case(self):
        case = TranscriptCase(
            case_id="CASE_001",
            category="Standard Visit",
            specialty="Primary Care",
            transcript_text="Doctor: How are you? Patient: Doing well today.",
        )
        self.assertEqual(case.case_id, "CASE_001")

    def test_invalid_case_id_rejected(self):
        with self.assertRaises(ValidationError):
            TranscriptCase(
                case_id="BAD_ID",
                category="Standard Visit",
                specialty="Primary Care",
                transcript_text="Doctor: How are you? Patient: Doing well today.",
            )

    def test_qa_result_pass_alias_serialization(self):
        res = QaEvaluationResult(
            case_id="CASE_004",
            prompt_version="v1_baseline",
            passed=False,
            defects=[
                QaDefect(
                    type=DefectType.NEGATION_FLIP,
                    severity=Severity.CRITICAL,
                    field="subjective",
                    detail="Flipped chest pain negation.",
                )
            ],
        )
        dumped = res.model_dump(by_alias=True)
        self.assertIn("pass", dumped)
        self.assertFalse(dumped["pass"])

    def test_loader_reads_jsonl_and_filters_case_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cases.jsonl"
            rec1 = {
                "case_id": "CASE_001",
                "category": "Standard Visit",
                "specialty": "Primary Care",
                "transcript_text": "Doctor: Hello. Patient: Hi, feeling good today.",
            }
            rec2 = {
                "case_id": "CASE_002",
                "category": "Negation-Heavy",
                "specialty": "Cardiology",
                "transcript_text": "Doctor: Any pain? Patient: No chest pain at all.",
            }
            p.write_text(json.dumps(rec1) + "\n" + json.dumps(rec2) + "\n", encoding="utf-8")

            all_cases = load_transcripts(p)
            self.assertEqual(len(all_cases), 2)

            filtered = load_transcripts(p, case_id="CASE_002")
            self.assertEqual(len(filtered), 1)
            self.assertEqual(filtered[0].specialty, "Cardiology")

            with self.assertRaises(KeyError):
                load_transcripts(p, case_id="CASE_999")

    def test_soap_note_requires_non_empty_sections(self):
        with self.assertRaises(ValidationError):
            SoapNote(subjective="", objective="BP 120/80", assessment="OK", plan="Follow up")


if __name__ == "__main__":
    unittest.main()
