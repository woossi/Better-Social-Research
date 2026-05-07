"""Tests for the static HTML sample visualization."""

from __future__ import annotations

import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from legal_spatial.visualization import build_sample_report_html, main


class SampleVisualizationTests(unittest.TestCase):
    def test_html_contains_core_sections(self) -> None:
        html = build_sample_report_html()

        self.assertIn("법령-공간 자동검토 MVP 리포트", html)
        self.assertIn("2D 가능 영역", html)
        self.assertIn("3D 가능 매스", html)
        self.assertIn("건폐율 상한", html)
        self.assertIn("status-pass", html)
        self.assertIn("status-fail", html)
        self.assertIn("status-review-needed", html)
        self.assertIn("검토 필요", html)

    def test_main_writes_output_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "sample-report.html"

            with redirect_stdout(StringIO()):
                self.assertEqual(main(["--output", str(output_path)]), 0)

            html = output_path.read_text(encoding="utf-8")
            self.assertIn("<!doctype html>", html.lower())
            self.assertIn("필지 및 매스 정보", html)


if __name__ == "__main__":
    unittest.main()
