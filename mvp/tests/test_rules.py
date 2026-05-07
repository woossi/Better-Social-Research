import unittest

from legal_spatial import (
    ArticleRef,
    BuildingConstraint,
    MassScenario,
    Parcel,
    RuleInputError,
    RuleType,
    ValidationStatus,
    evaluate_constraint,
    evaluate_constraints,
)


class RuleEngineTests(unittest.TestCase):
    def setUp(self):
        self.article = ArticleRef(
            article_id="seoul_ord.article_35",
            title="Development control",
            source_path="ordinance/seoul/article_35.md",
        )
        self.parcel = Parcel(
            pnu="1168010100100010000",
            area_m2=500.0,
            admin_code="11680",
            reference_date="2026-05-08",
        )
        self.scenario = MassScenario(
            mass_id="mass_001",
            parcel_pnu=self.parcel.pnu,
            building_area_m2=290.0,
            gross_floor_area_m2=990.0,
            height_m=18.0,
            parking_spaces=8,
        )

    def constraint(self, rule_type: RuleType, limit_value: float | None = 60.0, **overrides):
        values = {
            "rule_id": f"rule_{rule_type.value.lower()}",
            "rule_type": rule_type,
            "source_article": self.article,
            "limit_value": limit_value,
            "unit": "%",
        }
        values.update(overrides)
        return BuildingConstraint(**values)

    def test_bcr_pass_and_fail(self):
        passing = evaluate_constraint(
            self.parcel,
            self.scenario,
            self.constraint(RuleType.BCR, limit_value=60.0),
        )
        failing = evaluate_constraint(
            self.parcel,
            self.scenario,
            self.constraint(RuleType.BCR, limit_value=55.0),
        )

        self.assertEqual(passing.status, ValidationStatus.PASS)
        self.assertAlmostEqual(passing.measured_value, 58.0)
        self.assertIn("건축면적 / 대지면적 * 100 = 58.00% <= 60.00%", passing.calculation_log)
        self.assertEqual(failing.status, ValidationStatus.FAIL)
        self.assertIn("58.00% > 55.00%", failing.calculation_log)

    def test_far_validation(self):
        result = evaluate_constraint(
            self.parcel,
            self.scenario,
            self.constraint(RuleType.FAR, limit_value=200.0),
        )

        self.assertEqual(result.status, ValidationStatus.PASS)
        self.assertEqual(result.measured_value, 198.0)
        self.assertEqual(result.limit_value, 200.0)
        self.assertEqual(result.unit, "%")

    def test_height_validation(self):
        result = evaluate_constraint(
            self.parcel,
            self.scenario,
            self.constraint(RuleType.HEIGHT, limit_value=15.0, unit="m"),
        )

        self.assertEqual(result.status, ValidationStatus.FAIL)
        self.assertEqual(result.measured_value, 18.0)
        self.assertIn("건축물 높이 = 18.00m > 15.00m", result.calculation_log)

    def test_parking_minimum_validation(self):
        result = evaluate_constraint(
            self.parcel,
            self.scenario,
            self.constraint(RuleType.PARKING, limit_value=9.0, unit="대"),
        )

        self.assertEqual(result.status, ValidationStatus.FAIL)
        self.assertEqual(result.measured_value, 8.0)
        self.assertIn("주차대수 = 8.00 대 < 9.00 대", result.calculation_log)

    def test_missing_input_errors_name_missing_field(self):
        missing_building_area = MassScenario(
            mass_id="mass_missing",
            parcel_pnu=self.parcel.pnu,
        )

        with self.assertRaisesRegex(RuleInputError, "scenario.building_area_m2"):
            evaluate_constraint(
                self.parcel,
                missing_building_area,
                self.constraint(RuleType.BCR, limit_value=60.0),
            )
        with self.assertRaisesRegex(RuleInputError, "constraint.limit_value"):
            evaluate_constraint(
                self.parcel,
                self.scenario,
                self.constraint(RuleType.HEIGHT, limit_value=None, unit="m"),
            )

    def test_parcel_scenario_id_mismatch_error_names_both_ids(self):
        mismatched_scenario = MassScenario(
            mass_id="mass_wrong_parcel",
            parcel_pnu="DIFFERENT_PNU",
            building_area_m2=290.0,
        )

        with self.assertRaisesRegex(RuleInputError, "DIFFERENT_PNU.*1168010100100010000"):
            evaluate_constraint(
                self.parcel,
                mismatched_scenario,
                self.constraint(RuleType.BCR, limit_value=60.0),
            )

    def test_non_finite_numeric_input_error(self):
        nan_scenario = MassScenario(
            mass_id="mass_nan",
            parcel_pnu=self.parcel.pnu,
            height_m=float("nan"),
        )
        infinite_limit = self.constraint(RuleType.HEIGHT, limit_value=float("inf"), unit="m")

        with self.assertRaisesRegex(RuleInputError, "scenario.height_m must be a finite number"):
            evaluate_constraint(
                self.parcel,
                nan_scenario,
                self.constraint(RuleType.HEIGHT, limit_value=20.0, unit="m"),
            )
        with self.assertRaisesRegex(RuleInputError, "constraint.limit_value must be a finite number"):
            evaluate_constraint(
                self.parcel,
                self.scenario,
                infinite_limit,
            )

    def test_zero_parcel_area_error_for_ratio_rules(self):
        zero_area = Parcel(
            pnu="1168010100100010000",
            area_m2=0.0,
            admin_code="11680",
            reference_date="2026-05-08",
        )

        with self.assertRaisesRegex(RuleInputError, "parcel.area_m2"):
            evaluate_constraint(
                zero_area,
                self.scenario,
                self.constraint(RuleType.FAR, limit_value=200.0),
            )

    def test_review_needed_for_setback_and_human_review_constraints(self):
        setback = evaluate_constraint(
            self.parcel,
            self.scenario,
            self.constraint(RuleType.SETBACK, limit_value=None, unit=None),
        )
        human_review = evaluate_constraint(
            self.parcel,
            self.scenario,
            self.constraint(
                RuleType.BCR,
                limit_value=60.0,
                requires_human_review=True,
                uncertainty_reason="자료 출처 충돌",
            ),
        )

        self.assertEqual(setback.status, ValidationStatus.REVIEW_NEEDED)
        self.assertTrue(setback.human_review_required)
        assert setback.message is not None
        self.assertIn("사람 검토가 필요", setback.message)
        self.assertEqual(human_review.status, ValidationStatus.REVIEW_NEEDED)
        self.assertTrue(human_review.human_review_required)
        assert human_review.message is not None
        self.assertIn("자료 출처 충돌", human_review.message)

    def test_evaluate_constraints_preserves_order(self):
        constraints = [
            self.constraint(RuleType.HEIGHT, limit_value=20.0, unit="m", rule_id="height"),
            self.constraint(RuleType.PARKING, limit_value=8.0, unit="spaces", rule_id="parking"),
        ]

        results = evaluate_constraints(self.parcel, self.scenario, constraints)

        self.assertEqual([result.rule_id for result in results], ["height", "parking"])
        self.assertTrue(all(result.status is ValidationStatus.PASS for result in results))


if __name__ == "__main__":
    unittest.main()
