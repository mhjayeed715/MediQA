#!/usr/bin/env python3
"""Root CLI entrypoint for MediQA (e.g., `python run_eval.py --ab-test --mock`)."""

from src.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
