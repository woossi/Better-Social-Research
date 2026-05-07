import contextlib
import io
import json
import unittest
from typing import Any, cast

from legal_spatial import ValidationResult, ValidationStatus
from legal_spatial.sample_report import _result_to_dict, build_sample_report, main


class SampleReportTests(unittest.TestCase):
    def test_report_shape_and_summary_counts(self):
        report = build_sample_report()

        self.assertEqual(
            set(report),
            {"notice", "parcel", "scenario", "results", "summary"},
        )
        self.assertIn("확정적 법률 판단이 아닙니다", cast(str, report["notice"]))
        self.assertEqual(
            report["parcel"],
            {
                "pnu": "1168010100100010000",
                "area_m2": 500.0,
                "admin_code": "11680",
                "reference_date": "2026-05-08",
            },
        )
        scenario = cast(dict[str, object], report["scenario"])
        self.assertEqual(scenario["mass_id"], "sample_mass_001")
        self.assertEqual(
            report["summary"],
            {"pass": 3, "fail": 1, "review_needed": 1, "blocking": 2},
        )

    def test_results_are_review_records_with_evidence(self):
        report = build_sample_report()
        results = cast(list[dict[str, object]], report["results"])

        self.assertEqual(len(results), 5)
        self.assertEqual(
            set(results[0]),
            {
                "rule_id",
                "status",
                "measured_value",
                "limit_value",
                "unit",
                "calculation_log",
                "evidence_article_id",
                "human_review_required",
                "message",
            },
        )
        self.assertEqual(results[0]["measured_value"], 58.0)
        self.assertEqual(results[0]["limit_value"], 60.0)
        self.assertIn("58.00% <= 60.00%", cast(str, results[0]["calculation_log"]))
        self.assertEqual(results[-1]["rule_id"], "sample_setback_review")
        self.assertEqual(results[-1]["status"], "REVIEW_NEEDED")
        self.assertTrue(results[-1]["human_review_required"])
        self.assertIn("기하 계산", cast(str, results[-1]["message"]))

    def test_result_serialization_rounds_values_but_keeps_log_text(self):
        result = ValidationResult(
            rule_id="regression_rounding",
            status=ValidationStatus.PASS,
            measured_value=58.123,
            limit_value=60.987,
            unit="%",
            calculation_log="raw log stays 58.123 <= 60.987",
            evidence_article_id="seoul_ord.sample_development_limits",
            human_review_required=False,
            message="rounding regression check",
        )

        serialized = _result_to_dict(result)

        self.assertEqual(serialized["measured_value"], 58.12)
        self.assertEqual(serialized["limit_value"], 60.99)
        self.assertEqual(serialized["calculation_log"], "raw log stays 58.123 <= 60.987")

    def test_report_is_json_serializable(self):
        encoded = json.dumps(build_sample_report())

        self.assertIsInstance(encoded, str)

    def test_main_prints_pretty_json_and_returns_zero(self):
        output = io.StringIO()

        with contextlib.redirect_stdout(output):
            exit_code = main([])

        self.assertEqual(exit_code, 0)
        decoded = cast(dict[str, Any], json.loads(output.getvalue()))
        self.assertEqual(decoded["summary"]["blocking"], 2)
        self.assertIn("\n  ", output.getvalue())

    def test_main_rejects_unknown_args(self):
        error_output = io.StringIO()

        with contextlib.redirect_stderr(error_output), self.assertRaises(SystemExit) as raised:
            main(["--unexpected-arg"])

        self.assertNotEqual(raised.exception.code, 0)
        self.assertIn("unrecognized arguments: --unexpected-arg", error_output.getvalue())


if __name__ == "__main__":
    unittest.main()
