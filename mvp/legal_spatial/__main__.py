"""Command-line entry point for `python -m legal_spatial`."""

from __future__ import annotations

import sys

from .sample_report import main


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
