"""Synthetic clinical transcript loader (.json / .jsonl)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

from src.schemas import TranscriptCase


def load_transcripts(
    file_path: str | Path,
    case_id: Optional[str] = None,
) -> List[TranscriptCase]:
    """Load and validate synthetic clinical transcripts from JSON or JSONL."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Transcript file not found: {path}")

    raw_records: List[dict] = []
    if path.suffix.lower() == ".jsonl":
        with path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    raw_records.append(json.loads(stripped))
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid JSON on line {line_no} of {path}: {exc}"
                    ) from exc
    elif path.suffix.lower() == ".json":
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            raw_records = data
        elif isinstance(data, dict):
            raw_records = [data]
        else:
            raise ValueError(f"Unsupported JSON root structure in {path}")
    else:
        raise ValueError(f"Unsupported file extension '{path.suffix}'. Use .json or .jsonl.")

    cases = [TranscriptCase.model_validate(rec) for rec in raw_records]

    if case_id:
        filtered = [c for c in cases if c.case_id == case_id]
        if not filtered:
            raise KeyError(f"Case ID '{case_id}' not found in {path}")
        return filtered

    return cases
