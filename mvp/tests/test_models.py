import unittest

import legal_spatial
from legal_spatial import (
    ArticleRef,
    BuildingConstraint,
    MassScenario,
    Parcel,
    RuleType,
    ValidationResult,
    ValidationStatus,
)


class ModelTests(unittest.TestCase):
    def test_valid_construction(self):
        article = ArticleRef(
            article_id="building_act.article_60",
            title="Height limit",
            source_path="kr/building_act/article_60.md",
        )
        parcel = Parcel(
            pnu="1168010100100010000",
            area_m2=532.4,
            admin_code="11680",
            reference_date="2026-05-08",
        )
        constraint = BuildingConstraint(
            rule_id="seoul_height_basic",
            rule_type=RuleType.HEIGHT,
            source_article=article,
            limit_value=20.0,
            unit="m",
            formula="height_m <= 20",
        )
        scenario = MassScenario(
            mass_id="mass_001",
            parcel_pnu=parcel.pnu,
            building_area_m2=310.0,
            gross_floor_area_m2=900.0,
            height_m=18.0,
            floors=5,
            parking_spaces=8,
            scenario_name="basic envelope",
        )
        assert scenario.height_m is not None
        assert constraint.limit_value is not None
        result = ValidationResult(
            rule_id=constraint.rule_id,
            status=ValidationStatus.PASS,
            measured_value=scenario.height_m,
            limit_value=constraint.limit_value,
            unit="m",
            calculation_log="18.0 <= 20.0",
            evidence_article_id=article.article_id,
            human_review_required=False,
        )

        self.assertEqual(result.status, ValidationStatus.PASS)
        self.assertFalse(result.is_blocking)

    def test_invalid_negative_values(self):
        article = ArticleRef(
            article_id="seoul_ord.article_35",
            title="BCR limit",
            source_path="ordinance/seoul/article_35.md",
        )

        with self.assertRaises(ValueError):
            Parcel(
                pnu="1168010100100010000",
                area_m2=-1.0,
                admin_code="11680",
                reference_date="2026-05-08",
            )
        with self.assertRaises(ValueError):
            BuildingConstraint(
                rule_id="bad_limit",
                rule_type=RuleType.BCR,
                source_article=article,
                limit_value=-60.0,
            )
        with self.assertRaises(ValueError):
            MassScenario(mass_id="mass_bad", parcel_pnu="11680", height_m=-0.1)
        with self.assertRaises(ValueError):
            ValidationResult(
                rule_id="bad_result",
                status=ValidationStatus.FAIL,
                measured_value=10.0,
                limit_value=-1.0,
                unit="%",
                calculation_log="10 <= -1",
                evidence_article_id=article.article_id,
                human_review_required=True,
            )

    def test_empty_required_identifiers(self):
        with self.assertRaises(ValueError):
            ArticleRef(article_id=" ", title="Title", source_path="source.md")
        with self.assertRaises(ValueError):
            MassScenario(mass_id="mass_001", parcel_pnu="")

    def test_citation_formatting(self):
        article = ArticleRef(
            article_id="building_act.article_60",
            title="Height limit",
            source_path="kr/building_act/article_60.md",
            official_url="https://example.test/law/article_60",
        )

        self.assertEqual(
            article.to_citation(),
            "Height limit (building_act.article_60) - "
            "kr/building_act/article_60.md [https://example.test/law/article_60]",
        )

    def test_is_blocking_behavior(self):
        failing = ValidationResult(
            rule_id="rule_fail",
            status=ValidationStatus.FAIL,
            measured_value=61.0,
            limit_value=60.0,
            unit="%",
            calculation_log="61.0 > 60.0",
            evidence_article_id="seoul_ord.article_35",
            human_review_required=False,
        )
        review = ValidationResult(
            rule_id="rule_review",
            status=ValidationStatus.REVIEW_NEEDED,
            measured_value=0.0,
            limit_value=0.0,
            unit="review",
            calculation_log="road width missing",
            evidence_article_id="building_act.article_42",
            human_review_required=True,
        )

        self.assertTrue(failing.is_blocking)
        self.assertTrue(review.is_blocking)

    def test_parcel_freezes_geometry_containers(self):
        geometry = {
            "type": "Polygon",
            "coordinates": [[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]]],
            "properties": {"source": "sample"},
        }
        parcel = Parcel(
            pnu="1168010100100010000",
            area_m2=532.4,
            admin_code="11680",
            reference_date="2026-05-08",
            geometry=geometry,
        )
        original_geometry = parcel.geometry

        geometry["coordinates"][0][0][0] = 99.0
        geometry["properties"]["source"] = "mutated"
        geometry["new_key"] = ["new value"]

        self.assertEqual(parcel.geometry, original_geometry)
        assert parcel.geometry is not None
        self.assertIn(("type", "Polygon"), parcel.geometry)
        self.assertIn(("properties", (("source", "sample"),)), parcel.geometry)

    def test_public_all_exports_expected_names(self):
        self.assertEqual(
            set(legal_spatial.__all__),
            {
                "ArticleRef",
                "BuildingConstraint",
                "MassScenario",
                "Parcel",
                "QualitativeStatus",
                "RuleType",
                "ValidationResult",
                "ValidationStatus",
                "RuleInputError",
                "evaluate_constraint",
                "evaluate_constraints",
                "build_sample_report",
            },
        )


if __name__ == "__main__":
    unittest.main()
