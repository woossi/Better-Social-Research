"""Local preview server for VWorld-backed legal-spatial visualizations."""

from __future__ import annotations

import argparse
import json
import os
import re
from collections.abc import Mapping
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from urllib.parse import parse_qs, quote, urlencode, urlparse
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .real_parcel import load_env_file


ALLOWED_VWORLD_WMTS_LAYERS = {"Base", "Hybrid", "Satellite"}
BUILDING_REGISTER_API_BASE = "https://apis.data.go.kr/1613000/BldRgstHubService"
BUILDING_REGISTER_DOC_URL = "https://www.data.go.kr/data/15134735/openapi.do"
BUILDING_REGISTER_ENDPOINTS = [
    {"key": "title", "label": "표제부", "path": "getBrTitleInfo", "rows": "50"},
    {"key": "basis", "label": "기본개요", "path": "getBrBasisOulnInfo", "rows": "20"},
    {"key": "floor", "label": "층별개요", "path": "getBrFlrOulnInfo", "rows": "100"},
    {"key": "exposPubuseArea", "label": "전유공용면적", "path": "getBrExposPubuseAreaInfo", "rows": "100"},
    {"key": "housePrice", "label": "주택가격", "path": "getBrHsprcInfo", "rows": "100"},
    {"key": "expos", "label": "전유부", "path": "getBrExposInfo", "rows": "100"},
    {"key": "wclf", "label": "오수정화시설", "path": "getBrWclfInfo", "rows": "50"},
    {"key": "recapTitle", "label": "총괄표제부", "path": "getBrRecapTitleInfo", "rows": "10"},
    {"key": "atchJibun", "label": "부속지번", "path": "getBrAtchJibunInfo", "rows": "50"},
    {"key": "jijigu", "label": "지역지구구역", "path": "getBrJijiguInfo", "rows": "100"},
]
DEFAULT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PORT = 8765
MAX_BUILDING_RADIUS_M = 300.0
MAX_ROAD_RADIUS_M = 300.0
OVERPASS_API_URL = "https://overpass-api.de/api/interpreter"


def building_register_query_from_pnu(pnu: str) -> dict[str, str]:
    """Build public-data building-register query fields from a Korean PNU."""
    cleaned = pnu.strip()
    if len(cleaned) != 19 or not cleaned.isdigit():
        raise ValueError("PNU는 숫자 19자리여야 합니다")
    return {
        "sigunguCd": cleaned[:5],
        "bjdongCd": cleaned[5:10],
        "platGbCd": "1" if cleaned[10] == "2" else "0",
        "bun": cleaned[11:15],
        "ji": cleaned[15:19],
    }


def summarize_building_register_payloads(
    pnu: str,
    payloads: Mapping[str, Mapping[str, object]],
) -> dict[str, object]:
    """Normalize selected building-register API responses for the map panel."""
    services: list[dict[str, object]] = []
    items_by_key: dict[str, list[Mapping[str, object]]] = {}
    auth_error_count = 0
    for endpoint in BUILDING_REGISTER_ENDPOINTS:
        key = str(endpoint["key"])
        label = str(endpoint["label"])
        wrapper = payloads.get(key, {})
        if wrapper.get("status") != "ok":
            message = str(wrapper.get("message") or "조회 실패")
            if "401" in message or "Unauthorized" in message:
                auth_error_count += 1
            services.append(
                {
                    "key": key,
                    "label": label,
                    "status": wrapper.get("status") or "error",
                    "message": message,
                    "totalCount": 0,
                    "returnedCount": 0,
                }
            )
            items_by_key[key] = []
            continue
        payload = _as_mapping(wrapper.get("payload"))
        items, total_count, result_message = _public_data_items(payload)
        services.append(
            {
                "key": key,
                "label": label,
                "status": "ok",
                "message": result_message,
                "totalCount": total_count,
                "returnedCount": len(items),
            }
        )
        items_by_key[key] = items

    title_items = items_by_key.get("title", [])
    recap_items = items_by_key.get("recapTitle", [])
    floor_items = items_by_key.get("floor", [])
    jijigu_items = items_by_key.get("jijigu", [])
    expos_items = items_by_key.get("expos", [])
    house_price_items = items_by_key.get("housePrice", [])
    wclf_items = items_by_key.get("wclf", [])
    primary_record = title_items[0] if title_items else recap_items[0] if recap_items else {}
    buildings = [_normalize_building_title(item) for item in title_items[:24]]
    floors = [_normalize_floor_outline(item) for item in floor_items[:40]]
    result: dict[str, object] = {
        "status": "ok" if any(service["status"] == "ok" for service in services) else "error",
        "message": "건축물대장 후보를 조회했습니다",
        "pnu": pnu,
        "source": "국토교통부 건축HUB 건축물대장정보 서비스",
        "docUrl": BUILDING_REGISTER_DOC_URL,
        "services": services,
        "summary": {
            "buildingCount": len(title_items),
            "floorRecordCount": len(floor_items),
            "buildingName": _first_text(primary_record, ["bldNm", "건물명"]),
            "mainUse": _first_text(primary_record, ["mainPurpsCdNm", "etcPurps", "주용도코드명"]),
            "structure": _first_text(primary_record, ["strctCdNm", "etcStrct", "구조코드명"]),
            "roof": _first_text(primary_record, ["roofCdNm", "etcRoof"]),
            "heightM": _number_from_record(primary_record, ["heit", "height"]),
            "groundFloors": _number_from_record(primary_record, ["grndFlrCnt"]),
            "undergroundFloors": _number_from_record(primary_record, ["ugrndFlrCnt"]),
            "siteAreaM2": _number_from_record(primary_record, ["platArea"]),
            "buildingAreaM2": _number_from_record(primary_record, ["archArea"]),
            "totalAreaM2": _number_from_record(primary_record, ["totArea"]),
            "bcrPct": _number_from_record(primary_record, ["bcRat"]),
            "farPct": _number_from_record(primary_record, ["vlRat"]),
            "indoorMechanicalParking": _number_from_record(primary_record, ["indrMechUtcnt"]),
            "outdoorMechanicalParking": _number_from_record(primary_record, ["oudrMechUtcnt"]),
            "indoorSelfParking": _number_from_record(primary_record, ["indrAutoUtcnt"]),
            "outdoorSelfParking": _number_from_record(primary_record, ["oudrAutoUtcnt"]),
            "useApprovalDate": _date_text(primary_record.get("useAprDay")),
        },
        "buildings": buildings,
        "floors": floors,
        "districts": [_normalize_jijigu(item) for item in jijigu_items[:40]],
        "units": [_normalize_expos(item) for item in expos_items[:40]],
        "housePrices": [_normalize_house_price(item) for item in house_price_items[:40]],
        "waterFacilities": [_normalize_wclf(item) for item in wclf_items[:20]],
        "legalUse": "공식 속성 조회 후보입니다. 인허가 판단에는 원문 대장과 현장·도로·조례 검토가 필요합니다.",
    }
    if services and auth_error_count == len(services):
        result["status"] = "auth_error"
        result["message"] = "건축물대장 API 인증 실패: 활용신청 또는 인증키 형식을 확인해야 합니다"
    return result


def _normalize_building_title(record: Mapping[str, object]) -> dict[str, object]:
    return {
        "managementPk": _first_text(record, ["mgmBldrgstPk"]),
        "buildingName": _first_text(record, ["bldNm"]),
        "dongName": _first_text(record, ["dongNm"]),
        "mainUse": _first_text(record, ["mainPurpsCdNm", "etcPurps"]),
        "structure": _first_text(record, ["strctCdNm", "etcStrct"]),
        "roof": _first_text(record, ["roofCdNm", "etcRoof"]),
        "heightM": _number_from_record(record, ["heit"]),
        "groundFloors": _number_from_record(record, ["grndFlrCnt"]),
        "undergroundFloors": _number_from_record(record, ["ugrndFlrCnt"]),
        "buildingAreaM2": _number_from_record(record, ["archArea"]),
        "totalAreaM2": _number_from_record(record, ["totArea"]),
        "bcrPct": _number_from_record(record, ["bcRat"]),
        "farPct": _number_from_record(record, ["vlRat"]),
        "households": _number_from_record(record, ["hhldCnt"]),
        "families": _number_from_record(record, ["fmlyCnt"]),
        "useApprovalDate": _date_text(record.get("useAprDay")),
    }


def _normalize_floor_outline(record: Mapping[str, object]) -> dict[str, object]:
    return {
        "dongName": _first_text(record, ["dongNm"]),
        "floorName": _first_text(record, ["flrNoNm"]),
        "mainUse": _first_text(record, ["mainPurpsCdNm", "etcPurps"]),
        "structure": _first_text(record, ["strctCdNm", "etcStrct"]),
        "areaM2": _number_from_record(record, ["area"]),
    }


def _normalize_jijigu(record: Mapping[str, object]) -> dict[str, object]:
    return {
        "division": _first_text(record, ["jijiguGbCdNm", "jijiguGbNm"]),
        "name": _first_text(record, ["jijiguCdNm", "jijiguNm"]),
        "representative": _first_text(record, ["reprYn"]),
    }


def _normalize_expos(record: Mapping[str, object]) -> dict[str, object]:
    return {
        "dongName": _first_text(record, ["dongNm"]),
        "hoName": _first_text(record, ["hoNm"]),
        "floorName": _first_text(record, ["flrNoNm"]),
        "mainUse": _first_text(record, ["mainPurpsCdNm", "etcPurps"]),
        "areaM2": _number_from_record(record, ["area"]),
    }


def _normalize_house_price(record: Mapping[str, object]) -> dict[str, object]:
    return {
        "dongName": _first_text(record, ["dongNm"]),
        "hoName": _first_text(record, ["hoNm"]),
        "price": _number_from_record(record, ["hsprc", "price"]),
        "baseDate": _date_text(record.get("stdrYear") or record.get("stdrDe")),
    }


def _normalize_wclf(record: Mapping[str, object]) -> dict[str, object]:
    return {
        "type": _first_text(record, ["wclfKndCdNm", "wclfKndNm"]),
        "capacity": _number_from_record(record, ["vol"]),
        "unit": _first_text(record, ["volUnitCdNm", "volUnitNm"]),
    }


def summarize_overpass_buildings(payload: Mapping[str, object]) -> list[dict[str, object]]:
    """Convert Overpass building ways into compact Cesium polygon payloads."""
    elements = payload.get("elements")
    if not isinstance(elements, list):
        return []

    buildings: list[dict[str, object]] = []
    for element in elements:
        if not isinstance(element, Mapping):
            continue
        if element.get("type") not in {"way", "relation"}:
            continue
        tags = element.get("tags")
        if not isinstance(tags, Mapping) or "building" not in tags:
            continue
        geometry = element.get("geometry")
        if not isinstance(geometry, list):
            continue
        polygon_degrees = _polygon_degrees_from_overpass_geometry(geometry)
        if len(polygon_degrees) < 6:
            continue
        height_m = _building_height_m(tags)
        buildings.append(
            {
                "id": str(element.get("id") or ""),
                "heightM": height_m,
                "polygonDegrees": polygon_degrees,
            }
        )
        if len(buildings) >= 80:
            break
    return buildings


def summarize_overpass_roads(payload: Mapping[str, object]) -> list[dict[str, object]]:
    """Convert Overpass highway ways into compact Cesium polyline payloads."""
    elements = payload.get("elements")
    if not isinstance(elements, list):
        return []

    roads: list[dict[str, object]] = []
    for element in elements:
        if not isinstance(element, Mapping):
            continue
        if element.get("type") != "way":
            continue
        tags = element.get("tags")
        if not isinstance(tags, Mapping) or "highway" not in tags:
            continue
        geometry = element.get("geometry")
        if not isinstance(geometry, list):
            continue
        polyline_degrees = _polyline_degrees_from_overpass_geometry(geometry)
        if len(polyline_degrees) < 4:
            continue
        highway = str(tags.get("highway") or "")
        roads.append(
            {
                "id": str(element.get("id") or ""),
                "name": str(tags.get("name") or "이름 없는 도로"),
                "highway": highway,
                "widthM": _road_width_m(tags, highway),
                "polylineDegrees": polyline_degrees,
                "isOfficial": False,
            }
        )
        if len(roads) >= 120:
            break
    return roads


def _polygon_degrees_from_overpass_geometry(geometry: list[object]) -> list[float]:
    points: list[tuple[float, float]] = []
    for point in geometry:
        if not isinstance(point, Mapping):
            continue
        lon = _float_from_tag(point.get("lon"))
        lat = _float_from_tag(point.get("lat"))
        if lon is None or lat is None:
            continue
        if abs(lon) > 180 or abs(lat) > 90:
            continue
        points.append((lon, lat))
    if len(points) >= 2 and points[0] == points[-1]:
        points = points[:-1]
    if len(points) < 3:
        return []
    return [coordinate for lon, lat in points for coordinate in (lon, lat)]


def _polyline_degrees_from_overpass_geometry(geometry: list[object]) -> list[float]:
    coordinates: list[float] = []
    for point in geometry:
        if not isinstance(point, Mapping):
            continue
        lon = _float_from_tag(point.get("lon"))
        lat = _float_from_tag(point.get("lat"))
        if lon is None or lat is None:
            continue
        if abs(lon) > 180 or abs(lat) > 90:
            continue
        coordinates.extend([lon, lat])
    return coordinates


def _building_height_m(tags: Mapping[object, object]) -> float:
    direct_height = _float_from_tag(tags.get("height") or tags.get("building:height"))
    if direct_height is not None and direct_height > 0:
        return _clamped_height(direct_height)
    levels = _float_from_tag(tags.get("building:levels") or tags.get("levels"))
    if levels is not None and levels > 0:
        return _clamped_height(levels * 3.0)
    return 12.0


def _road_width_m(tags: Mapping[object, object], highway: str) -> float:
    direct_width = _float_from_tag(tags.get("width"))
    if direct_width is not None and direct_width > 0:
        return _clamped_road_width(direct_width)
    lanes = _float_from_tag(tags.get("lanes"))
    if lanes is not None and lanes > 0:
        return _clamped_road_width(lanes * 3.2)
    defaults = {
        "motorway": 28.0,
        "trunk": 22.0,
        "primary": 18.0,
        "secondary": 15.0,
        "tertiary": 12.0,
        "residential": 6.0,
        "unclassified": 6.0,
        "service": 4.0,
        "living_street": 4.0,
        "pedestrian": 4.0,
        "footway": 2.0,
        "path": 2.0,
    }
    return defaults.get(highway, 6.0)


def _clamped_height(value: float) -> float:
    return round(min(max(value, 3.0), 120.0), 2)


def _clamped_road_width(value: float) -> float:
    return round(min(max(value, 1.5), 40.0), 2)


def _public_data_items(payload: Mapping[str, object]) -> tuple[list[Mapping[str, object]], int, str]:
    response = _as_mapping(payload.get("response"))
    header = _as_mapping(response.get("header"))
    body = _as_mapping(response.get("body"))
    result_message = str(header.get("resultMsg") or header.get("resultCode") or "응답 확인")
    total_count = int(_float_from_tag(body.get("totalCount")) or 0)
    items_container = _as_mapping(body.get("items"))
    raw_items = items_container.get("item")
    if isinstance(raw_items, list):
        return [_as_mapping(item) for item in raw_items if isinstance(item, Mapping)], total_count, result_message
    if isinstance(raw_items, Mapping):
        return [_as_mapping(raw_items)], total_count or 1, result_message
    return [], total_count, result_message


def _as_mapping(value: object) -> Mapping[str, object]:
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items()}
    return {}


def _first_text(record: Mapping[str, object], keys: list[str]) -> str:
    for key in keys:
        value = record.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _number_from_record(record: Mapping[str, object], keys: list[str]) -> float | None:
    for key in keys:
        value = _float_from_tag(record.get(key))
        if value is not None:
            return value
    return None


def _date_text(value: object) -> str:
    if value is None:
        return ""
    text = re.sub(r"\D", "", str(value))
    if len(text) == 8:
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return str(value).strip()


def _public_data_service_key_param(api_key: str) -> str:
    # 공공데이터포털은 화면에서 Encoding/Decoding 키를 함께 제공하므로,
    # 이미 인코딩된 키는 그대로 두고 일반 키만 URL-safe 하게 변환합니다.
    return api_key if "%" in api_key else quote(api_key, safe="")


def _float_from_tag(value: object) -> float | None:
    if value is None:
        return None
    match = re.search(r"-?\d+(?:[.,]\d+)?", str(value))
    if match is None:
        return None
    try:
        return float(match.group(0).replace(",", "."))
    except ValueError:
        return None


class VWorldProxyHandler(SimpleHTTPRequestHandler):
    """Serve generated HTML and proxy VWorld WMTS tiles without storing keys."""

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler name
        if self.path == "/":
            self.send_response(302)
            self.send_header("Location", "/visualizations/legal-logic-cesium.html")
            self.end_headers()
            return
        if self.path.startswith("/vworld/wmts/"):
            self._proxy_vworld_wmts()
            return
        if self.path.startswith("/osm/buildings"):
            self._proxy_osm_buildings()
            return
        if self.path.startswith("/osm/roads"):
            self._proxy_osm_roads()
            return
        if self.path.startswith("/public-data/building-register"):
            self._proxy_building_register()
            return
        super().do_GET()

    def log_message(self, format: str, *args: object) -> None:
        # Keep preview logs quiet and avoid accidental credential echoing.
        return

    def _proxy_vworld_wmts(self) -> None:
        parts = self.path.split("?", 1)[0].split("/")
        if len(parts) != 7:
            self.send_error(404, "잘못된 VWorld WMTS 경로입니다")
            return
        _, vworld, wmts, layer, z, y, x_file = parts
        if (vworld, wmts) != ("vworld", "wmts") or layer not in ALLOWED_VWORLD_WMTS_LAYERS:
            self.send_error(404, "지원하지 않는 VWorld 레이어입니다")
            return
        if not z.isdigit() or not y.isdigit() or not x_file.endswith((".png", ".jpeg", ".jpg")):
            self.send_error(404, "지원하지 않는 VWorld 타일 좌표입니다")
            return
        api_key = cast("VWorldProxyServer", self.server).vworld_api_key
        if not api_key:
            self.send_error(503, "VWORLD_API_KEY 환경변수가 필요합니다")
            return
        tile_url = f"https://api.vworld.kr/req/wmts/1.0.0/{api_key}/{layer}/{z}/{y}/{x_file}"
        request = Request(tile_url, headers={"User-Agent": "legal-spatial-mvp/0.1 local-preview"})
        try:
            with urlopen(request, timeout=15) as response:
                body = response.read()
                content_type = response.headers.get("Content-Type", "image/png")
        except HTTPError as exc:
            self.send_error(exc.code, "VWorld 타일 조회 실패")
            return
        except URLError:
            self.send_error(502, "VWorld 타일 서버에 연결하지 못했습니다")
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "public, max-age=86400")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _proxy_osm_buildings(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        lat = _float_from_query(params, "lat")
        lon = _float_from_query(params, "lon")
        radius = _float_from_query(params, "radius") or 180.0
        if lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180:
            self.send_error(400, "lat/lon 좌표가 필요합니다")
            return
        radius = min(max(radius, 25.0), MAX_BUILDING_RADIUS_M)
        overpass_query = f"""
        [out:json][timeout:15];
        (
          way["building"](around:{radius:.0f},{lat:.8f},{lon:.8f});
          relation["building"](around:{radius:.0f},{lat:.8f},{lon:.8f});
        );
        out geom 80;
        """
        request_body = urlencode({"data": overpass_query}).encode("utf-8")
        request = Request(
            OVERPASS_API_URL,
            data=request_body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
                "User-Agent": "legal-spatial-mvp/0.1 local-preview",
            },
        )
        try:
            with urlopen(request, timeout=25) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            self.send_error(exc.code, "OSM 주변 건물 조회 실패")
            return
        except (URLError, json.JSONDecodeError):
            self.send_error(502, "OSM 주변 건물 서버에 연결하지 못했습니다")
            return
        if not isinstance(payload, Mapping):
            self.send_error(502, "OSM 주변 건물 응답 형식이 올바르지 않습니다")
            return
        self._send_json({"buildings": summarize_overpass_buildings(payload)})

    def _proxy_osm_roads(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        lat = _float_from_query(params, "lat")
        lon = _float_from_query(params, "lon")
        radius = _float_from_query(params, "radius") or 220.0
        if lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180:
            self.send_error(400, "lat/lon 좌표가 필요합니다")
            return
        radius = min(max(radius, 25.0), MAX_ROAD_RADIUS_M)
        overpass_query = f"""
        [out:json][timeout:15];
        way["highway"](around:{radius:.0f},{lat:.8f},{lon:.8f});
        out geom 120;
        """
        request_body = urlencode({"data": overpass_query}).encode("utf-8")
        request = Request(
            OVERPASS_API_URL,
            data=request_body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
                "User-Agent": "legal-spatial-mvp/0.1 local-preview",
            },
        )
        try:
            with urlopen(request, timeout=25) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            self.send_error(exc.code, "OSM 주변 도로 조회 실패")
            return
        except (URLError, json.JSONDecodeError):
            self.send_error(502, "OSM 주변 도로 서버에 연결하지 못했습니다")
            return
        if not isinstance(payload, Mapping):
            self.send_error(502, "OSM 주변 도로 응답 형식이 올바르지 않습니다")
            return
        self._send_json({"roads": summarize_overpass_roads(payload)})

    def _proxy_building_register(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        pnu_values = params.get("pnu") or []
        pnu = pnu_values[0].strip() if pnu_values else ""
        try:
            query_fields = building_register_query_from_pnu(pnu)
        except ValueError:
            self.send_error(400, "올바른 19자리 PNU가 필요합니다")
            return
        server = cast("VWorldProxyServer", self.server)
        refresh_requested = (params.get("refresh") or ["0"])[0] == "1"
        if not refresh_requested and pnu in server.building_register_cache:
            self._send_json(server.building_register_cache[pnu])
            return
        api_key = cast("VWorldProxyServer", self.server).data_go_kr_api_key
        if not api_key:
            self._send_json(
                {
                    "status": "key_required",
                    "message": "DATA_GO_KR_API_KEY 환경변수가 필요합니다",
                    "pnu": pnu,
                    "source": "국토교통부 건축HUB 건축물대장정보 서비스",
                    "docUrl": BUILDING_REGISTER_DOC_URL,
                    "services": [],
                    "summary": {},
                    "buildings": [],
                    "floors": [],
                }
            )
            return

        payloads: dict[str, Mapping[str, object]] = {}
        for endpoint in BUILDING_REGISTER_ENDPOINTS:
            key = str(endpoint["key"])
            payloads[key] = self._fetch_building_register_payload(
                path=str(endpoint["path"]),
                rows=str(endpoint["rows"]),
                query_fields=query_fields,
                api_key=api_key,
            )
        result = summarize_building_register_payloads(pnu, payloads)
        server.building_register_cache[pnu] = result
        self._send_json(result)

    def _fetch_building_register_payload(
        self,
        *,
        path: str,
        rows: str,
        query_fields: Mapping[str, str],
        api_key: str,
    ) -> Mapping[str, object]:
        params = {
            **query_fields,
            "numOfRows": rows,
            "pageNo": "1",
            "_type": "json",
        }
        url = (
            f"{BUILDING_REGISTER_API_BASE}/{path}?{urlencode(params)}"
            f"&serviceKey={_public_data_service_key_param(api_key)}"
        )
        request = Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "legal-spatial-mvp/0.1 local-preview",
            },
        )
        try:
            with urlopen(request, timeout=20) as response:
                body = response.read()
                if not body:
                    return {"status": "error", "message": "공공데이터포털 빈 응답: Accept 헤더 또는 인증 상태를 확인해야 합니다"}
                text = body.decode("utf-8-sig", errors="replace")
                try:
                    payload = json.loads(text)
                except json.JSONDecodeError:
                    snippet = re.sub(r"\s+", " ", text.strip())[:120]
                    return {"status": "error", "message": f"공공데이터포털 비JSON 응답: {snippet or '내용 없음'}"}
        except HTTPError as exc:
            error_text = exc.read().decode("utf-8", errors="replace").strip()
            suffix = f": {error_text}" if error_text else ""
            return {"status": "error", "message": f"공공데이터포털 응답 오류 {exc.code}{suffix}"}
        except URLError:
            return {"status": "error", "message": "건축물대장 서버에 연결하지 못했습니다"}
        if not isinstance(payload, Mapping):
            return {"status": "error", "message": "건축물대장 응답 형식이 올바르지 않습니다"}
        return {"status": "ok", "payload": payload}

    def _send_json(self, payload: Mapping[str, object]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _float_from_query(params: Mapping[str, list[str]], name: str) -> float | None:
    values = params.get(name)
    if not values:
        return None
    return _float_from_tag(values[0])


class VWorldProxyServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], handler_class: type[VWorldProxyHandler]) -> None:
        super().__init__(server_address, handler_class)
        self.vworld_api_key = os.getenv("VWORLD_API_KEY", "")
        self.data_go_kr_api_key = os.getenv("DATA_GO_KR_API_KEY", "")
        self.building_register_cache: dict[str, dict[str, object]] = {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m legal_spatial.vworld_proxy_server",
        description="VWorld 타일을 프록시하면서 생성된 법적 논리공간 HTML을 미리봅니다.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="바인딩할 호스트")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="바인딩할 포트")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="정적 파일 루트")
    parser.add_argument(
        "--env-file",
        default="",
        help="선택 사항입니다. KEY=VALUE 형식의 키 파일을 현재 실행 프로세스에만 읽어옵니다.",
    )
    args = parser.parse_args(argv)
    if args.env_file:
        load_env_file(Path(args.env_file))
    root = Path(args.root).resolve()
    os.chdir(root)
    server = VWorldProxyServer((args.host, args.port), VWorldProxyHandler)
    print(f"http://{args.host}:{args.port}/visualizations/legal-logic-cesium.html")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
