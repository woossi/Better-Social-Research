"""Tests for real PNU parsing and report rendering."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest.mock import Mock, patch
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from legal_spatial.vworld_proxy_server import (
    building_register_query_from_pnu,
    summarize_building_register_payloads,
    summarize_overpass_buildings,
    summarize_overpass_roads,
)
from legal_spatial.real_parcel import (
    build_real_parcel_report,
    load_admin_area,
    load_env_file,
    main,
    parse_pnu,
    render_cesium_legal_map_html,
    render_legal_3d_html,
    render_real_parcel_html,
)


class RealParcelTests(unittest.TestCase):
    def test_parse_pnu(self) -> None:
        parsed = parse_pnu("1168010100108080000")

        self.assertEqual(parsed.legal_dong_code, "1168010100")
        self.assertEqual(parsed.land_form_label, "일반")
        self.assertEqual(parsed.main_lot, 808)
        self.assertEqual(parsed.sub_lot, 0)
        self.assertEqual(parsed.lot_number, "808")

    def test_parse_pnu_rejects_invalid_value(self) -> None:
        with self.assertRaisesRegex(ValueError, "19자리"):
            parse_pnu("11680")

    def test_load_admin_area_from_resource_metadata(self) -> None:
        row = load_admin_area("1168010100")

        self.assertEqual(row["area_name"], "서울특별시 강남구 역삼동")
        self.assertEqual(row["source_date"], "20260425")

    def test_build_report_without_live_api_uses_resource_admin_data(self) -> None:
        report = build_real_parcel_report("1168010100108080000", live=False)
        parcel = report["parcel"]
        vworld = report["vworld"]
        osm = report["osm"]
        envelope = report["envelope"]
        planning_overlays = report["planning_overlays"]
        legal_fact_graph = report["legal_fact_graph"]

        assert isinstance(parcel, dict)
        assert isinstance(vworld, dict)
        assert isinstance(osm, dict)
        assert isinstance(envelope, dict)
        assert isinstance(planning_overlays, list)
        assert isinstance(legal_fact_graph, dict)
        self.assertEqual(parcel["lot_address"], "서울특별시 강남구 역삼동 808")
        self.assertEqual(vworld["status"], "skipped")
        self.assertEqual(osm["status"], "skipped")
        self.assertEqual(envelope["status"], "대지면적 미산정")
        self.assertEqual(planning_overlays[0]["kind"], "용도지역")
        self.assertEqual(legal_fact_graph["schema_version"], "legal_fact_graph.v0.1")

    def test_render_html_is_korean_and_mentions_key_policy(self) -> None:
        report = build_real_parcel_report("1168010100108080000", live=False)
        html = render_real_parcel_html(report)

        self.assertIn("실제 대지정보 검토 리포트", html)
        self.assertIn("서울특별시 강남구 역삼동 808", html)
        self.assertIn("tile.openstreetmap.org", html)
        self.assertIn('L.map("osm-map"', html)
        self.assertIn("실험용 가능 매스", html)
        self.assertIn("도시계획 레이어", html)
        self.assertIn("추가 검토 레이어", html)
        self.assertIn("법 논리 그래프", html)
        self.assertIn("법 논리 관계", html)
        self.assertIn("추론 로그", html)
        self.assertIn("규칙 후보", html)
        self.assertIn("키 값은 환경변수에서만 읽고", html)

    def test_leaflet_popup_uses_text_nodes_for_report_values(self) -> None:
        report = build_real_parcel_report("1168010100108080000", live=False)
        parcel = report["parcel"]
        assert isinstance(parcel, dict)
        parcel["lot_address"] = '<img src=x onerror="alert(1)">'

        html = render_real_parcel_html(report)

        self.assertIn("popupAddress.textContent = mapData.address", html)
        self.assertIn("marker.bindPopup(popup)", html)
        self.assertNotIn("bindPopup(`<strong>${mapData.address}</strong>", html)

    def test_render_legal_3d_html_is_fullscreen_korean_scene(self) -> None:
        report = build_real_parcel_report("1168010100108080000", live=False)

        html = render_legal_3d_html(report)

        self.assertIn("3D 법적 논리공간", html)
        self.assertIn('id="legal-3d"', html)
        self.assertIn("position: fixed", html)
        self.assertIn("const logicData =", html)
        self.assertIn('type="importmap"', html)
        self.assertIn('"three": "https://unpkg.com/three@0.165.0/build/three.module.js"', html)
        self.assertIn("three.module.js", html)
        self.assertIn("threejs-load-error", html)
        self.assertIn("법적 사실", html)
        self.assertIn("법 논리 관계", html)
        self.assertIn("규칙 후보", html)
        self.assertIn("사람 검토", html)
        self.assertIn("검토 후보", html)

    def test_render_cesium_legal_map_html_combines_real_3d_map_and_envelope(self) -> None:
        report = build_real_parcel_report("1168010100108080000", live=False)

        html = render_cesium_legal_map_html(report)

        self.assertIn("실제 3D 지도 기반 법적 논리공간", html)
        self.assertIn('id="cesium-map"', html)
        self.assertIn("Cesium.Viewer", html)
        self.assertIn("UrlTemplateImageryProvider", html)
        self.assertIn("/vworld/wmts/Base/{z}/{y}/{x}.png", html)
        self.assertIn("/vworld/wmts/Hybrid/{z}/{y}/{x}.png", html)
        self.assertIn("VWorld Hybrid 도로", html)
        self.assertIn("/osm/buildings?", html)
        self.assertIn("/osm/roads?", html)
        self.assertIn("/public-data/building-register?", html)
        self.assertIn("건축물대장", html)
        self.assertIn("개 기능 응답", html)
        self.assertIn("지역지구구역", html)
        self.assertIn("주택가격", html)
        self.assertIn("주변 실제 건물", html)
        self.assertIn("참고 도로 중심선", html)
        self.assertIn("loadBuildings", html)
        self.assertIn("loadRoads", html)
        self.assertIn("loadBuildingRegister", html)
        self.assertIn('data-rule-id="zoning_building_restriction"', html)
        self.assertIn("확보된 입력", html)
        self.assertIn("남은 입력", html)
        self.assertIn("applyBuildingRegisterToRuleInputs", html)
        self.assertIn("applyRoadsToRuleInputs", html)
        self.assertIn("계산된 논리공간", html)
        self.assertIn("renderComputedLogicSpace", html)
        self.assertIn("renderAllBuildingLogicSpaces", html)
        self.assertIn("polygonAreaM2", html)
        self.assertIn("건폐율 후보 footprint", html)
        self.assertIn("조례 후보 FAR/BCR envelope", html)
        self.assertIn("건축물대장 실제 매스 후보", html)
        self.assertIn("주변 모든 건물 논리공간", html)
        self.assertIn("모든 건물 논리공간 후보", html)
        self.assertIn("OSM footprint 합계", html)
        self.assertIn("infoBox: false", html)
        self.assertIn("skyBox.show = false", html)
        self.assertIn("extrudedHeight", html)
        self.assertIn("법적 envelope", html)
        self.assertIn("검토 후보", html)

    def test_main_writes_html_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = Path(tmpdir) / "real.html"
            json_path = Path(tmpdir) / "real.json"

            with redirect_stdout(StringIO()):
                self.assertEqual(
                    main(
                        [
                            "--pnu",
                            "1168010100108080000",
                            "--no-live",
                            "--output-html",
                            str(html_path),
                            "--output-json",
                            str(json_path),
                        ]
                    ),
                    0,
                )

            self.assertIn("실제 대지정보", html_path.read_text(encoding="utf-8"))
            decoded = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(decoded["parcel"]["lot_address"], "서울특별시 강남구 역삼동 808")

    def test_main_writes_legal_3d_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = Path(tmpdir) / "real.html"
            html_3d_path = Path(tmpdir) / "logic-3d.html"

            with redirect_stdout(StringIO()):
                self.assertEqual(
                    main(
                        [
                            "--pnu",
                            "1168010100108080000",
                            "--no-live",
                            "--output-html",
                            str(report_path),
                            "--output-3d-html",
                            str(html_3d_path),
                            "--output-json",
                            "",
                        ]
                    ),
                    0,
                )

            self.assertIn("3D 법적 논리공간", html_3d_path.read_text(encoding="utf-8"))

    def test_main_writes_cesium_legal_map_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = Path(tmpdir) / "real.html"
            cesium_path = Path(tmpdir) / "cesium.html"

            with redirect_stdout(StringIO()):
                self.assertEqual(
                    main(
                        [
                            "--pnu",
                            "1168010100108080000",
                            "--no-live",
                            "--output-html",
                            str(report_path),
                            "--output-cesium-html",
                            str(cesium_path),
                            "--output-json",
                            "",
                        ]
                    ),
                    0,
                )

            self.assertIn("실제 3D 지도 기반 법적 논리공간", cesium_path.read_text(encoding="utf-8"))

    def test_summarize_overpass_buildings_extracts_height_candidates(self) -> None:
        payload = {
            "elements": [
                {
                    "type": "way",
                    "id": 1,
                    "tags": {"building": "yes", "building:levels": "5"},
                    "geometry": [
                        {"lon": 127.0, "lat": 37.5},
                        {"lon": 127.0001, "lat": 37.5},
                        {"lon": 127.0001, "lat": 37.5001},
                    ],
                },
                {"type": "node", "id": 2},
            ]
        }

        buildings = summarize_overpass_buildings(payload)

        self.assertEqual(len(buildings), 1)
        self.assertEqual(buildings[0]["heightM"], 15.0)
        polygon_degrees = buildings[0]["polygonDegrees"]
        assert isinstance(polygon_degrees, list)
        self.assertEqual(len(polygon_degrees), 6)

    def test_summarize_overpass_roads_extracts_width_candidates(self) -> None:
        payload = {
            "elements": [
                {
                    "type": "way",
                    "id": 10,
                    "tags": {"highway": "residential", "name": "테헤란로7길", "lanes": "2"},
                    "geometry": [
                        {"lon": 127.0, "lat": 37.5},
                        {"lon": 127.0001, "lat": 37.5001},
                    ],
                },
                {
                    "type": "way",
                    "id": 11,
                    "tags": {"building": "yes"},
                    "geometry": [{"lon": 127.0, "lat": 37.5}],
                },
            ]
        }

        roads = summarize_overpass_roads(payload)

        self.assertEqual(len(roads), 1)
        self.assertEqual(roads[0]["name"], "테헤란로7길")
        self.assertEqual(roads[0]["widthM"], 6.4)
        self.assertEqual(roads[0]["isOfficial"], False)
        polyline_degrees = roads[0]["polylineDegrees"]
        assert isinstance(polyline_degrees, list)
        self.assertEqual(len(polyline_degrees), 4)

    def test_building_register_query_from_pnu_uses_public_data_fields(self) -> None:
        query = building_register_query_from_pnu("1168010100108080000")

        self.assertEqual(
            query,
            {
                "sigunguCd": "11680",
                "bjdongCd": "10100",
                "platGbCd": "0",
                "bun": "0808",
                "ji": "0000",
            },
        )

    def test_summarize_building_register_payloads_normalizes_title_and_floor_data(self) -> None:
        payloads = {
            "title": {
                "status": "ok",
                "payload": {
                    "response": {
                        "header": {"resultMsg": "NORMAL SERVICE."},
                        "body": {
                            "totalCount": 1,
                            "items": {
                                "item": {
                                    "mgmBldrgstPk": "PK-1",
                                    "bldNm": "테스트빌딩",
                                    "dongNm": "주건축물제1동",
                                    "mainPurpsCdNm": "업무시설",
                                    "strctCdNm": "철근콘크리트구조",
                                    "heit": "42.5",
                                    "grndFlrCnt": "12",
                                    "ugrndFlrCnt": "3",
                                    "archArea": "410.1",
                                    "totArea": "3820.6",
                                    "bcRat": "55.6",
                                    "vlRat": "499.1",
                                    "useAprDay": "20240131",
                                }
                            },
                        },
                    }
                },
            },
            "recapTitle": {"status": "error", "message": "not used"},
            "basis": {"status": "ok", "payload": {"response": {"body": {"totalCount": 0, "items": {}}}}},
            "floor": {
                "status": "ok",
                "payload": {
                    "response": {
                        "header": {"resultMsg": "NORMAL SERVICE."},
                        "body": {
                            "totalCount": 1,
                            "items": {
                                "item": {
                                    "dongNm": "주건축물제1동",
                                    "flrNoNm": "지상1층",
                                    "mainPurpsCdNm": "근린생활시설",
                                    "area": "120.5",
                                }
                            },
                        },
                    }
                },
            },
            "exposPubuseArea": {"status": "ok", "payload": {"response": {"body": {"totalCount": 0, "items": {}}}}},
            "housePrice": {
                "status": "ok",
                "payload": {
                    "response": {
                        "body": {
                            "totalCount": 1,
                            "items": {"item": {"dongNm": "101동", "hoNm": "1001호", "hsprc": "900000000", "stdrYear": "2024"}},
                        }
                    }
                },
            },
            "expos": {
                "status": "ok",
                "payload": {
                    "response": {
                        "body": {
                            "totalCount": 1,
                            "items": {
                                "item": {
                                    "dongNm": "101동",
                                    "hoNm": "1001호",
                                    "flrNoNm": "지상10층",
                                    "mainPurpsCdNm": "공동주택",
                                    "area": "84.9",
                                }
                            },
                        }
                    }
                },
            },
            "wclf": {"status": "ok", "payload": {"response": {"body": {"totalCount": 0, "items": {}}}}},
            "atchJibun": {"status": "ok", "payload": {"response": {"body": {"totalCount": 0, "items": {}}}}},
            "jijigu": {
                "status": "ok",
                "payload": {
                    "response": {
                        "body": {
                            "totalCount": 1,
                            "items": {"item": {"jijiguGbCdNm": "용도지역", "jijiguCdNm": "일반상업지역", "reprYn": "1"}},
                        }
                    }
                },
            },
        }

        summary = summarize_building_register_payloads("1168010100108080000", payloads)

        self.assertEqual(summary["status"], "ok")
        normalized = summary["summary"]
        assert isinstance(normalized, dict)
        self.assertEqual(normalized["buildingName"], "테스트빌딩")
        self.assertEqual(normalized["heightM"], 42.5)
        self.assertEqual(normalized["useApprovalDate"], "2024-01-31")
        buildings = summary["buildings"]
        floors = summary["floors"]
        services = summary["services"]
        districts = summary["districts"]
        units = summary["units"]
        house_prices = summary["housePrices"]
        assert isinstance(buildings, list)
        assert isinstance(floors, list)
        assert isinstance(services, list)
        assert isinstance(districts, list)
        assert isinstance(units, list)
        assert isinstance(house_prices, list)
        self.assertEqual(len(services), 10)
        self.assertEqual(buildings[0]["managementPk"], "PK-1")
        self.assertEqual(floors[0]["floorName"], "지상1층")
        self.assertEqual(districts[0]["name"], "일반상업지역")
        self.assertEqual(units[0]["hoName"], "1001호")
        self.assertEqual(house_prices[0]["price"], 900000000.0)

    def test_load_env_file_does_not_override_existing_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text("VWORLD_API_KEY=file-value\nRESOURCE_TEST_ONLY=ok\n", encoding="utf-8")
            old_vworld = os.environ.get("VWORLD_API_KEY")
            old_test = os.environ.get("RESOURCE_TEST_ONLY")
            os.environ["VWORLD_API_KEY"] = "existing-value"
            os.environ.pop("RESOURCE_TEST_ONLY", None)
            try:
                load_env_file(env_path)

                self.assertEqual(os.environ["VWORLD_API_KEY"], "existing-value")
                self.assertEqual(os.environ["RESOURCE_TEST_ONLY"], "ok")
            finally:
                if old_vworld is None:
                    os.environ.pop("VWORLD_API_KEY", None)
                else:
                    os.environ["VWORLD_API_KEY"] = old_vworld
                if old_test is None:
                    os.environ.pop("RESOURCE_TEST_ONLY", None)
                else:
                    os.environ["RESOURCE_TEST_ONLY"] = old_test


if __name__ == "__main__":
    unittest.main()
