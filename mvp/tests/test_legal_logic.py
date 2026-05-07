"""Tests for legal fact graph construction."""

from __future__ import annotations

import unittest
from typing import Any, cast

from legal_spatial.legal_logic import build_legal_fact_graph


class LegalLogicTests(unittest.TestCase):
    def test_builds_legal_fact_graph_from_real_parcel_report(self) -> None:
        report = {
            "parcel": {
                "pnu": "1168010100108080000",
                "legal_dong_name": "서울특별시 강남구 역삼동",
                "legal_dong_code": "1168010100",
            },
            "vworld": {
                "area_m2": 737.7,
                "status": "ok",
            },
            "planning_overlays": [
                {
                    "kind": "용도지역",
                    "status": "ok",
                    "label": "일반상업지역",
                    "layer_id": "LT_C_UQ111",
                },
                {
                    "kind": "용도구역",
                    "status": "ok",
                    "label": "토지거래계약에관한허가구역",
                    "layer_id": "LT_C_UQ141",
                },
                {
                    "kind": "지구단위계획구역",
                    "status": "no_feature",
                    "label": "",
                    "layer_id": "LT_C_UD801",
                },
            ],
        }

        graph = build_legal_fact_graph(report)

        self.assertEqual(graph["schema_version"], "legal_fact_graph.v0.1")
        self.assertEqual(graph["subject_pnu"], "1168010100108080000")
        facts = cast(list[dict[str, Any]], graph["facts"])
        predicates = {fact["predicate"] for fact in facts}
        self.assertIn("has_zoning", predicates)
        self.assertIn("has_overlay_zone", predicates)
        self.assertIn("district_unit_plan_status", predicates)
        self.assertIn("parcel_area_m2", predicates)

        rule_candidates = cast(list[dict[str, Any]], graph["rule_candidates"])
        candidates = {candidate["rule_id"]: candidate for candidate in rule_candidates}
        self.assertEqual(candidates["zoning_building_restriction"]["status"], "candidate_applicable")
        self.assertIn("용도지역: 일반상업지역", candidates["zoning_building_restriction"]["resolved_inputs"])
        self.assertEqual(candidates["bcr_limit"]["status"], "requires_ordinance_rule")
        self.assertIn("용도지역: 일반상업지역", candidates["bcr_limit"]["resolved_inputs"])
        self.assertEqual(candidates["road_contact"]["status"], "requires_official_road_data")
        self.assertIn("OSM 참고 도로 중심선 API 연결", candidates["road_contact"]["resolved_inputs"])
        self.assertEqual(candidates["building_line"]["status"], "requires_official_building_line_data")

        edges = cast(list[dict[str, Any]], graph["edges"])
        reasoning_trace = cast(list[str], graph["reasoning_trace"])
        self.assertTrue(any(edge["relation"] == "triggers" for edge in edges))
        self.assertTrue(any("국토계획법 제76조" in step for step in reasoning_trace))

        fact_ids = {str(fact["fact_id"]) for fact in facts}
        legal_refs = cast(list[dict[str, Any]], graph["legal_references"])
        reference_ids = {str(reference["ref_id"]) for reference in legal_refs}
        for edge in edges:
            self.assertIn(edge["from"], fact_ids)
            self.assertIn(edge["to"], fact_ids | reference_ids)


if __name__ == "__main__":
    unittest.main()
