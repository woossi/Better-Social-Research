"""Real parcel lookup and visualization for the legal-spatial MVP.

The module reads public metadata from the resource workspace and can optionally
query VWorld with ``VWORLD_API_KEY`` from the current shell environment. It never
prints or stores API key values.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .legal_logic import build_legal_fact_graph


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
RESOURCE_ROOT = Path(os.getenv("LEGAL_KB_RESOURCE_ROOT", str(PACKAGE_ROOT / "resources")))
ADMIN_AREA_PATH = RESOURCE_ROOT / "data" / "metadata" / "admin_area_master.csv"
VWORLD_DATA_API_URL = "https://api.vworld.kr/req/data"
VWORLD_PARCEL_SERVICE_ID = "LP_PA_CBND_BUBUN"
VWORLD_DOC_URL = "https://www.vworld.kr/dev/v4dv_2ddataguide2_s001.do"
OSM_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSM_TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
DEFAULT_MAP_CENTER = [37.50468, 127.02609]
DEFAULT_REAL_PNU = "1168010100108080000"
EARTH_RADIUS_M = 6371008.8
PLANNING_LAYER_CONFIGS = [
    {
        "kind": "용도지역",
        "layer_id": "LT_C_UQ111",
        "label_field": "uname",
        "automation": "자동 overlay 가능",
    },
    {
        "kind": "용도구역",
        "layer_id": "LT_C_UQ141",
        "label_field": "uname",
        "automation": "자동 overlay 가능",
    },
    {
        "kind": "지구단위계획구역",
        "layer_id": "LT_C_UD801",
        "label_field": "uname",
        "automation": "레이어 조회 가능, 세부 시행지침 문서 연결은 별도 필요",
    },
]
MANUAL_REVIEW_LAYERS = [
    {
        "kind": "조례",
        "status": "규칙화 필요",
        "summary": "서울시·강남구 조례 원문에서 건폐율, 용적률, 주차, 공개공지 같은 조항을 계산 규칙으로 별도 승인해야 합니다.",
    },
    {
        "kind": "도로",
        "status": "공식 도로폭 필요",
        "summary": "OSM 도로 중심선은 참고용입니다. 건축법상 접도·도로폭 검토는 공식 도로대장, 도로구역, 현황도로 판단 자료가 필요합니다.",
    },
    {
        "kind": "건축선",
        "status": "데이터 필요",
        "summary": "건축선 지정, 도로경계, 후퇴선은 별도 공간 레이어나 지구단위계획 도면에서 추출해야 합니다.",
    },
]


@dataclass(frozen=True)
class ParsedPnu:
    pnu: str
    legal_dong_code: str
    land_form_code: str
    land_form_label: str
    main_lot: int
    sub_lot: int

    @property
    def lot_number(self) -> str:
        if self.sub_lot == 0:
            return str(self.main_lot)
        return f"{self.main_lot}-{self.sub_lot}"


def build_real_parcel_report(
    pnu: str,
    *,
    resource_root: Path = RESOURCE_ROOT,
    vworld_api_key: str | None = None,
    live: bool = True,
) -> dict[str, object]:
    """Build a JSON-serializable report from a real PNU and optional VWorld data."""

    parsed = parse_pnu(pnu)
    admin_path = resource_root / "data" / "metadata" / "admin_area_master.csv"
    admin_area = load_admin_area(parsed.legal_dong_code, admin_path)
    parcel = {
        "pnu": parsed.pnu,
        "legal_dong_code": parsed.legal_dong_code,
        "legal_dong_name": admin_area.get("area_name") or "",
        "land_form": parsed.land_form_label,
        "main_lot": parsed.main_lot,
        "sub_lot": parsed.sub_lot,
        "lot_number": parsed.lot_number,
        "lot_address": format_lot_address(parsed, admin_area.get("area_name")),
        "admin_source": admin_area.get("source") or "",
        "admin_source_date": admin_area.get("source_date") or "",
    }
    api_key = vworld_api_key or os.getenv("VWORLD_API_KEY")
    vworld = _vworld_skipped_result("키 미설정")
    osm = _osm_skipped_result("live 조회 비활성화")
    vworld_search = _vworld_search_skipped_result("미실행")
    if live and api_key:
        vworld = fetch_vworld_parcel(parsed.pnu, api_key=api_key)
        if vworld.get("status") != "ok":
            vworld_search = search_vworld_address(str(parcel["lot_address"]), api_key=api_key)
            resolved_pnu = vworld_search.get("pnu")
            if isinstance(resolved_pnu, str) and resolved_pnu and resolved_pnu != parsed.pnu:
                resolved = parse_pnu(resolved_pnu)
                parcel["resolved_pnu"] = resolved.pnu
                parcel["resolved_lot_number"] = resolved.lot_number
                vworld = fetch_vworld_parcel(resolved.pnu, api_key=api_key)
    elif not live:
        vworld = _vworld_skipped_result("live 조회 비활성화")
    if live:
        osm = geocode_osm_address(str(parcel["lot_address"]))
    planning_overlays = _planning_overlays_not_run("VWorld 필지 경계 필요")
    if live and api_key and vworld.get("status") == "ok":
        planning_overlays = fetch_vworld_planning_overlays(vworld, api_key=api_key)
    envelope = _build_envelope_summary(vworld)
    report: dict[str, object] = {
        "notice": (
            "이 리포트는 실제 PNU와 resource 행정구역 마스터를 사용합니다. "
            "VWorld API 키가 제공되면 연속지적도 필지 경계를 함께 조회합니다. "
            "인허가 판단이나 확정적 법률 판단은 아닙니다."
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "parcel": parcel,
        "vworld": vworld,
        "vworld_search": vworld_search,
        "osm": osm,
        "planning_overlays": planning_overlays,
        "manual_review_layers": MANUAL_REVIEW_LAYERS,
        "envelope": envelope,
        "source_policy": {
            "resource_root": _public_path_label(resource_root),
            "admin_area_path": _public_path_label(admin_path),
            "vworld_service_id": VWORLD_PARCEL_SERVICE_ID,
            "vworld_service_name": "연속지적도",
            "vworld_doc_url": VWORLD_DOC_URL,
            "osm_tile_url": OSM_TILE_URL,
            "osm_geocoder_url": OSM_NOMINATIM_URL,
            "credential_policy": "키 값은 환경변수에서만 읽고 리포트에 저장하지 않습니다.",
        },
    }
    report["legal_fact_graph"] = build_legal_fact_graph(report)
    return report


def load_env_file(path: Path) -> None:
    """Load simple KEY=VALUE lines into this process without printing values."""

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def parse_pnu(pnu: str) -> ParsedPnu:
    """Parse a 19-digit Korean PNU code."""

    cleaned = pnu.strip()
    if len(cleaned) != 19 or not cleaned.isdigit():
        raise ValueError("PNU는 숫자 19자리여야 합니다")
    land_form_code = cleaned[10]
    return ParsedPnu(
        pnu=cleaned,
        legal_dong_code=cleaned[:10],
        land_form_code=land_form_code,
        land_form_label="산" if land_form_code == "2" else "일반",
        main_lot=int(cleaned[11:15]),
        sub_lot=int(cleaned[15:19]),
    )


def load_admin_area(legal_dong_code: str, csv_path: Path = ADMIN_AREA_PATH) -> dict[str, str]:
    """Load one legal-dong row from the resource admin area master."""

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("admin_code") == legal_dong_code and row.get("admin_code_type") == "legal_dong":
                return {key: value for key, value in row.items() if key is not None}
    raise ValueError(f"resource 행정구역 마스터에서 법정동 코드 {legal_dong_code}를 찾지 못했습니다")


def format_lot_address(parsed: ParsedPnu, legal_dong_name: str | None) -> str:
    prefix = legal_dong_name or parsed.legal_dong_code
    lot = parsed.lot_number
    if parsed.land_form_code == "2":
        return f"{prefix} 산 {lot}"
    return f"{prefix} {lot}"


def _public_path_label(path: Path) -> str:
    """Return a repository-relative path label for reports published from local machines."""

    try:
        return str(path.resolve().relative_to(PACKAGE_ROOT.resolve()))
    except ValueError:
        return path.name or "external-resource"


def fetch_vworld_parcel(
    pnu: str,
    *,
    api_key: str,
    timeout: float = 15.0,
) -> dict[str, object]:
    """Fetch parcel boundary data from VWorld Data API."""

    url = _build_vworld_url(pnu, api_key)
    try:
        with urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # pragma: no cover - network failures are environment-specific.
        return {
            "status": "error",
            "message": f"VWorld 조회 실패: {exc}",
            "service_id": VWORLD_PARCEL_SERVICE_ID,
            "doc_url": VWORLD_DOC_URL,
        }

    return _summarize_vworld_payload(payload)


def search_vworld_address(address: str, *, api_key: str, timeout: float = 10.0) -> dict[str, object]:
    """Resolve a parcel address to a VWorld PNU candidate."""

    params = {
        "service": "search",
        "request": "search",
        "version": "2.0",
        "crs": "EPSG:4326",
        "type": "address",
        "category": "parcel",
        "format": "json",
        "size": "5",
        "query": address,
        "key": api_key,
    }
    url = f"https://api.vworld.kr/req/search?{urlencode(params)}"
    try:
        with urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # pragma: no cover - network failures are environment-specific.
        return {
            "status": "error",
            "message": f"VWorld 주소 검색 실패: {exc}",
            "query": address,
            "pnu": "",
            "parcel": "",
            "point": [],
        }

    response = _mapping(payload.get("response", {}))
    if str(response.get("status", "")).upper() != "OK":
        return {
            "status": "no_result",
            "message": str(response.get("status") or "검색 결과 없음"),
            "query": address,
            "pnu": "",
            "parcel": "",
            "point": [],
        }
    items = _mapping(response.get("result", {})).get("items", [])
    if not isinstance(items, Sequence) or not items:
        return {
            "status": "no_result",
            "message": "검색 결과 없음",
            "query": address,
            "pnu": "",
            "parcel": "",
            "point": [],
        }
    first = _mapping(items[0])
    point = _mapping(first.get("point", {}))
    address_map = _mapping(first.get("address", {}))
    return {
        "status": "ok",
        "message": "VWorld 주소 검색으로 PNU 후보를 찾았습니다",
        "query": address,
        "pnu": first.get("id") or "",
        "parcel": address_map.get("parcel") or "",
        "point": [_number(point.get("y")) or 0.0, _number(point.get("x")) or 0.0],
    }


def fetch_vworld_planning_overlays(
    vworld: Mapping[str, object],
    *,
    api_key: str,
    timeout: float = 10.0,
) -> list[dict[str, object]]:
    """Fetch planning/zoning layers at the parcel centroid."""

    center = _vworld_center(vworld)
    if center is None:
        return _planning_overlays_not_run("VWorld 중심점 미산정")
    lat, lon = center
    overlays: list[dict[str, object]] = []
    for config in PLANNING_LAYER_CONFIGS:
        overlays.append(
            _fetch_vworld_point_layer(
                kind=str(config["kind"]),
                layer_id=str(config["layer_id"]),
                label_field=str(config["label_field"]),
                automation=str(config["automation"]),
                lon=lon,
                lat=lat,
                api_key=api_key,
                timeout=timeout,
            )
        )
    return overlays


def geocode_osm_address(address: str, *, timeout: float = 10.0) -> dict[str, object]:
    """Geocode an address with OpenStreetMap Nominatim for map centering."""

    params = {
        "q": address,
        "format": "jsonv2",
        "limit": "1",
        "addressdetails": "0",
    }
    url = f"{OSM_NOMINATIM_URL}?{urlencode(params)}"
    request = Request(url, headers={"User-Agent": "legal-spatial-mvp/0.1 local-research"})
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # pragma: no cover - network failures are environment-specific.
        return {
            "status": "error",
            "message": f"OpenStreetMap 지오코딩 실패: {exc}",
            "query": address,
            "lat": DEFAULT_MAP_CENTER[0],
            "lon": DEFAULT_MAP_CENTER[1],
            "display_name": "기본 지도 중심점",
            "source": OSM_NOMINATIM_URL,
        }
    return _summarize_osm_payload(payload, query=address)


def write_real_parcel_files(
    report: Mapping[str, object],
    *,
    output_html: Path,
    output_json: Path | None = None,
    output_3d_html: Path | None = None,
    output_cesium_html: Path | None = None,
) -> None:
    output_html.parent.mkdir(parents=True, exist_ok=True)
    output_html.write_text(render_real_parcel_html(report), encoding="utf-8")
    if output_3d_html is not None:
        output_3d_html.parent.mkdir(parents=True, exist_ok=True)
        output_3d_html.write_text(render_legal_3d_html(report), encoding="utf-8")
    if output_cesium_html is not None:
        output_cesium_html.parent.mkdir(parents=True, exist_ok=True)
        output_cesium_html.write_text(render_cesium_legal_map_html(report), encoding="utf-8")
    if output_json is not None:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def render_cesium_legal_map_html(report: Mapping[str, object]) -> str:
    parcel = _mapping(report["parcel"])
    vworld = _mapping(report["vworld"])
    envelope = _mapping(report.get("envelope", {}))
    planning_overlays = _sequence_of_mappings(report.get("planning_overlays", []))
    graph = _mapping(report.get("legal_fact_graph", {}))
    rule_candidates = _sequence_of_mappings(graph.get("rule_candidates", []))
    review_items = _sequence_of_mappings(graph.get("review_items", []))
    payload_json = _json_for_script(_cesium_legal_payload(report))

    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>실제 3D 지도 기반 법적 논리공간</title>
  <script>
    window.CESIUM_BASE_URL = "https://cesium.com/downloads/cesiumjs/releases/1.127/Build/Cesium/";
  </script>
  <script src="https://cesium.com/downloads/cesiumjs/releases/1.127/Build/Cesium/Cesium.js"></script>
  <link rel="stylesheet" href="https://cesium.com/downloads/cesiumjs/releases/1.127/Build/Cesium/Widgets/widgets.css">
  <style>
    :root {{
      --ink: #14212f;
      --muted: #607086;
      --line: #d3dbe5;
      --surface: rgba(255, 255, 255, 0.94);
      --surface-solid: #ffffff;
      --green: #24735f;
      --blue: #2d6cdf;
      --amber: #9b6500;
      --red: #b2362b;
    }}

    * {{ box-sizing: border-box; }}

    html, body, #cesium-map {{
      width: 100%;
      height: 100%;
      margin: 0;
      padding: 0;
      overflow: hidden;
      color: var(--ink);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}

    #cesium-map {{
      position: fixed;
      inset: 0;
      background: #eef2f6;
    }}

    .hud, .logic-panel, .legend {{
      position: fixed;
      z-index: 10;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
    }}

    .hud {{
      top: 18px;
      left: 18px;
      width: min(430px, calc(100vw - 36px));
      padding: 16px;
    }}

    .hud h1 {{
      margin: 0 0 8px;
      font-size: 24px;
      line-height: 1.15;
      letter-spacing: 0;
    }}

    .hud p, .logic-panel p, .legend p {{
      margin: 0;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.45;
    }}

    .metric-grid {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
      margin-top: 12px;
    }}

    .metric {{
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface-solid);
      padding: 9px;
      min-width: 0;
    }}

    .metric span {{
      display: block;
      color: var(--muted);
      font-size: 11px;
    }}

    .metric strong {{
      display: block;
      margin-top: 3px;
      font-size: 14px;
      overflow-wrap: anywhere;
    }}

    .logic-panel {{
      top: 18px;
      right: 18px;
      width: min(440px, calc(100vw - 36px));
      max-height: calc(100vh - 36px);
      overflow: hidden;
      display: flex;
      flex-direction: column;
      box-shadow: 0 16px 36px rgba(20, 33, 47, 0.12);
    }}

    .panel-header {{
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      border-bottom: 1px solid var(--line);
      padding: 14px;
      background: rgba(255, 255, 255, 0.98);
    }}

    .panel-header h2 {{
      margin: 0;
      font-size: 18px;
      line-height: 1.25;
      letter-spacing: 0;
    }}

    .panel-badge {{
      flex: 0 0 auto;
      border: 1px solid #c7d4e6;
      border-radius: 999px;
      background: #eef5ff;
      color: #174ea6;
      padding: 4px 8px;
      font-size: 11px;
      font-weight: 700;
      white-space: nowrap;
    }}

    .panel-body {{
      overflow: auto;
      display: grid;
      gap: 12px;
      padding: 12px;
    }}

    .logic-section {{
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface-solid);
      padding: 12px;
    }}

    .logic-section:first-child {{
      margin-top: 0;
    }}

    .logic-section h2 {{
      margin: 0 0 10px;
      font-size: 16px;
      letter-spacing: 0;
    }}

    .status-pill {{
      display: inline-flex;
      align-items: center;
      min-height: 26px;
      margin-bottom: 10px;
      border: 1px solid #d2d9e4;
      border-radius: 999px;
      background: #f7fafc;
      color: var(--muted);
      padding: 4px 9px;
      font-size: 12px;
      font-weight: 700;
    }}

    .status-pill[data-tone="ok"] {{
      border-color: #b9d9cd;
      background: #edf8f4;
      color: var(--green);
    }}

    .status-pill[data-tone="warning"] {{
      border-color: #ead3a1;
      background: #fff7e6;
      color: var(--amber);
    }}

    .register-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 10px;
    }}

    .register-fact {{
      border: 1px solid #d8e0ea;
      border-radius: 8px;
      background: #f8fafc;
      padding: 8px;
      min-width: 0;
    }}

    .register-fact span {{
      display: block;
      color: var(--muted);
      font-size: 11px;
    }}

    .register-fact strong {{
      display: block;
      margin-top: 3px;
      font-size: 13px;
      overflow-wrap: anywhere;
    }}

    .compact-list {{
      display: grid;
      gap: 7px;
    }}

    .compact-row {{
      border: 1px solid #d8e0ea;
      border-radius: 8px;
      background: #ffffff;
      padding: 8px;
    }}

    .compact-row strong {{
      display: block;
      margin-bottom: 3px;
      font-size: 13px;
      overflow-wrap: anywhere;
    }}

    .compact-row p {{
      overflow-wrap: anywhere;
    }}

    .layer-list {{
      display: grid;
      gap: 8px;
    }}

    .layer-card {{
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface-solid);
      padding: 10px;
    }}

    .layer-card strong {{
      display: block;
      margin-bottom: 4px;
      font-size: 14px;
      overflow-wrap: anywhere;
    }}

    .layer-card p {{
      overflow-wrap: anywhere;
    }}

    .rule-acquired {{
      color: var(--green) !important;
      font-weight: 600;
    }}

    .rule-missing {{
      color: var(--amber) !important;
    }}

    .legend {{
      left: 18px;
      bottom: 18px;
      width: min(430px, calc(100vw - 36px));
      padding: 12px;
    }}

    .loading {{
      position: fixed;
      inset: 0;
      display: grid;
      place-items: center;
      z-index: 3;
      color: var(--muted);
      background: #eef2f6;
    }}

    @media (max-width: 900px) {{
      .logic-panel {{
        top: auto;
        left: 12px;
        right: 12px;
        bottom: 12px;
        width: auto;
        max-height: 42vh;
      }}

      .hud {{
        left: 12px;
        top: 12px;
        width: calc(100vw - 24px);
      }}

      .legend {{
        display: none;
      }}
    }}
  </style>
</head>
<body>
  <div id="cesium-map" aria-label="실제 3D 지도 기반 법적 논리공간"></div>
  <div class="loading">실제 3D 지도와 법적 envelope를 불러오는 중입니다.</div>

  <section class="hud" aria-label="대지 요약">
    <h1>실제 3D 지도 기반 법적 논리공간</h1>
    <p>{_text(parcel.get("lot_address"))} 필지를 실제 3D 지도 위에 놓고, 법적 envelope와 검토 후보를 함께 표시합니다.</p>
    <div class="metric-grid">
      <div class="metric"><span>용도지역</span><strong>{_text(_overlay_display_value(planning_overlays, "용도지역"))}</strong></div>
      <div class="metric"><span>대지면적</span><strong>{_text(_area_label(vworld.get("area_m2")))}</strong></div>
      <div class="metric"><span>법적 envelope</span><strong>{_text(envelope.get("status"))}</strong></div>
    </div>
  </section>

  <aside class="logic-panel" aria-label="법적 논리 패널">
    <div class="panel-header">
      <div>
        <h2>검토 패널</h2>
        <p>공식 속성, 규칙 후보, 사람 검토 항목을 분리해 표시합니다.</p>
      </div>
      <span class="panel-badge">검토 후보</span>
    </div>
    <div class="panel-body">
      <section class="logic-section" aria-label="계산된 법적 논리공간">
        <h2>계산된 논리공간</h2>
        <div id="logic-space-status" class="status-pill">계산 대기</div>
        <div id="logic-space-list" class="compact-list"></div>
        <p style="margin-top: 8px;">지도 위 색상 레이어는 확보된 API 자료를 투영한 검토 후보입니다. 확정 인허가 판단은 아닙니다.</p>
      </section>
      <section class="logic-section" aria-label="건축물대장">
        <h2>건축물대장</h2>
        <div id="building-register-status" class="status-pill">건축물대장 조회 대기</div>
        <div id="building-register-summary" class="register-grid"></div>
        <div id="building-register-list" class="compact-list"></div>
        <p style="margin-top: 8px;">공공데이터포털 건축HUB 표제부·총괄표제부·층별개요를 조회합니다. 값이 있어도 법적 확정 판단은 아닙니다.</p>
      </section>
      <section class="logic-section">
        <h2>규칙 후보</h2>
        <div class="layer-list">{_render_rule_candidate_cards(rule_candidates)}</div>
        <p style="margin-top: 8px;">{_text(graph.get("decision_policy"))}</p>
      </section>
      <section class="logic-section">
        <h2>사람 검토</h2>
        <div class="layer-list">{_render_review_item_cards(review_items)}</div>
      </section>
    </div>
  </aside>

  <section class="legend" aria-label="지도 범례">
    <p>배경은 VWorld Base 타일이고, 도로와 주석은 VWorld Hybrid 도로/라벨 타일을 겹칩니다. 노란 선은 OSM 참고 도로 중심선이고, 주변 실제 건물은 OSM 건물 footprint를 로컬 프록시가 조회해 3D로 세운 참고 레이어입니다.</p>
    <p style="margin-top: 6px;">청록/적색 반투명 매스는 주변 모든 건물 footprint에 후보 법규 envelope를 반복 투영한 근사 논리공간입니다.</p>
  </section>

  <script>
    const cesiumData = {payload_json};
    const loading = document.querySelector(".loading");

    function showLoadError(message) {{
      loading.textContent = message || "3D 지도를 불러오지 못했습니다.";
      loading.setAttribute("data-error", message || "");
    }}

    window.addEventListener("error", (event) => showLoadError(event.message));
    window.addEventListener("unhandledrejection", (event) => {{
      const reason = event.reason && event.reason.message ? event.reason.message : String(event.reason || "");
      showLoadError(reason);
    }});

    const buildingRegisterStatus = document.querySelector("#building-register-status");
    const buildingRegisterSummary = document.querySelector("#building-register-summary");
    const buildingRegisterList = document.querySelector("#building-register-list");
    const logicSpaceStatus = document.querySelector("#logic-space-status");
    const logicSpaceList = document.querySelector("#logic-space-list");
    let mapViewer = null;
    let logicSpaceRendered = false;
    let latestBuildings = [];
    let allBuildingLogicEntitiesRendered = false;

    function displayValue(value, suffix = "") {{
      if (value === null || value === undefined || value === "") {{
        return "자료 없음";
      }}
      if (typeof value === "number" && Number.isFinite(value)) {{
        return `${{value.toLocaleString("ko-KR")}}${{suffix}}`;
      }}
      return `${{value}}${{suffix}}`;
    }}

    function setBuildingRegisterStatus(text, tone = "neutral") {{
      buildingRegisterStatus.textContent = text;
      buildingRegisterStatus.setAttribute("data-tone", tone);
    }}

    function setLogicSpaceStatus(text, tone = "neutral") {{
      logicSpaceStatus.textContent = text;
      logicSpaceStatus.setAttribute("data-tone", tone);
    }}

    function appendRegisterFact(label, value, suffix = "") {{
      const card = document.createElement("div");
      card.className = "register-fact";
      const labelEl = document.createElement("span");
      labelEl.textContent = label;
      const valueEl = document.createElement("strong");
      valueEl.textContent = displayValue(value, suffix);
      card.append(labelEl, valueEl);
      buildingRegisterSummary.append(card);
    }}

    function appendCompactRow(title, lines) {{
      const row = document.createElement("div");
      row.className = "compact-row";
      const titleEl = document.createElement("strong");
      titleEl.textContent = title || "이름 없는 항목";
      row.append(titleEl);
      lines.filter(Boolean).forEach((line) => {{
        const lineEl = document.createElement("p");
        lineEl.textContent = line;
        row.append(lineEl);
      }});
      buildingRegisterList.append(row);
    }}

    function appendLogicSpaceRow(title, lines, rowId = "") {{
      if (rowId) {{
        const previous = logicSpaceList.querySelector(`[data-logic-space-row="${{rowId}}"]`);
        if (previous) {{
          previous.remove();
        }}
      }}
      const row = document.createElement("div");
      row.className = "compact-row";
      if (rowId) {{
        row.dataset.logicSpaceRow = rowId;
      }}
      const titleEl = document.createElement("strong");
      titleEl.textContent = title || "계산 항목";
      row.append(titleEl);
      lines.filter(Boolean).forEach((line) => {{
        const lineEl = document.createElement("p");
        lineEl.textContent = line;
        row.append(lineEl);
      }});
      logicSpaceList.append(row);
    }}

    function candidateLimitsForZoning(zoning) {{
      if (String(zoning || "").includes("일반상업지역")) {{
        return {{
          bcrPct: 60,
          farPct: 800,
          source: "서울시 일반상업지역 후보 규칙"
        }};
      }}
      return {{
        bcrPct: null,
        farPct: null,
        source: "해당 용도지역 후보 규칙 미등록"
      }};
    }}

    function scaledPolygonDegrees(polygonDegrees, scale) {{
      if (!Array.isArray(polygonDegrees) || polygonDegrees.length < 6) {{
        return [];
      }}
      const points = [];
      for (let index = 0; index < polygonDegrees.length; index += 2) {{
        points.push([Number(polygonDegrees[index]), Number(polygonDegrees[index + 1])]);
      }}
      const centerLon = points.reduce((sum, point) => sum + point[0], 0) / points.length;
      const centerLat = points.reduce((sum, point) => sum + point[1], 0) / points.length;
      return points.flatMap(([lon, lat]) => [
        centerLon + (lon - centerLon) * scale,
        centerLat + (lat - centerLat) * scale
      ]);
    }}

    function polygonAreaM2(polygonDegrees) {{
      if (!Array.isArray(polygonDegrees) || polygonDegrees.length < 6) {{
        return 0;
      }}
      const points = [];
      for (let index = 0; index < polygonDegrees.length; index += 2) {{
        const lon = Number(polygonDegrees[index]);
        const lat = Number(polygonDegrees[index + 1]);
        if (Number.isFinite(lon) && Number.isFinite(lat)) {{
          points.push([lon, lat]);
        }}
      }}
      if (points.length < 3) {{
        return 0;
      }}
      const centerLat = points.reduce((sum, point) => sum + point[1], 0) / points.length;
      const lonMeters = 111320 * Math.cos(centerLat * Math.PI / 180);
      const latMeters = 110540;
      const meters = points.map(([lon, lat]) => [lon * lonMeters, lat * latMeters]);
      let area = 0;
      for (let index = 0; index < meters.length; index += 1) {{
        const next = (index + 1) % meters.length;
        area += meters[index][0] * meters[next][1] - meters[next][0] * meters[index][1];
      }}
      return Math.abs(area) / 2;
    }}

    function formatMetricNumber(value, maximumFractionDigits = 2) {{
      if (!Number.isFinite(value)) {{
        return "자료 없음";
      }}
      return value.toLocaleString("ko-KR", {{ maximumFractionDigits }});
    }}

    function addExtrudedPolygonEntity(name, polygonDegrees, heightM, fillColor, outlineColor, description) {{
      if (!mapViewer || !Array.isArray(polygonDegrees) || polygonDegrees.length < 6) {{
        return;
      }}
      mapViewer.entities.add({{
        name,
        polygon: {{
          hierarchy: new Cesium.PolygonHierarchy(Cesium.Cartesian3.fromDegreesArray(polygonDegrees)),
          height: 0,
          extrudedHeight: heightM,
          material: Cesium.Color.fromCssColorString(fillColor).withAlpha(0.34),
          outline: true,
          outlineColor: Cesium.Color.fromCssColorString(outlineColor)
        }},
        description
      }});
    }}

    function renderAllBuildingLogicSpaces(buildings) {{
      const candidates = Array.isArray(buildings)
        ? buildings.filter((building) => Array.isArray(building.polygonDegrees) && building.polygonDegrees.length >= 6)
        : [];
      latestBuildings = candidates;
      if (!mapViewer) {{
        return;
      }}
      if (!candidates.length) {{
        appendLogicSpaceRow(
          "주변 모든 건물 논리공간",
          ["주변 건물 footprint가 조회되지 않아 전체 건물 논리공간을 계산하지 못했습니다."],
          "all-buildings"
        );
        return;
      }}
      const limits = candidateLimitsForZoning(cesiumData.zoning);
      if (!limits.bcrPct || !limits.farPct) {{
        appendLogicSpaceRow(
          "주변 모든 건물 논리공간",
          [`대상 건물: ${{candidates.length}}건 · 용도지역 후보 규칙이 없어 envelope 높이를 계산하지 않았습니다.`],
          "all-buildings"
        );
        return;
      }}

      const candidateHeight = (limits.farPct / limits.bcrPct) * 3.5;
      let totalFootprintArea = 0;
      let maxObservedHeight = 0;
      let overCandidateHeightCount = 0;
      candidates.forEach((building) => {{
        const footprintArea = polygonAreaM2(building.polygonDegrees);
        const observedHeight = Number(building.heightM) || 12;
        totalFootprintArea += footprintArea;
        maxObservedHeight = Math.max(maxObservedHeight, observedHeight);
        const overCandidateHeight = observedHeight > candidateHeight;
        if (overCandidateHeight) {{
          overCandidateHeightCount += 1;
        }}
        if (!allBuildingLogicEntitiesRendered) {{
          addExtrudedPolygonEntity(
            "모든 건물 논리공간 후보",
            building.polygonDegrees,
            candidateHeight,
            overCandidateHeight ? "#dc2626" : "#14b8a6",
            overCandidateHeight ? "#991b1b" : "#0f766e",
            `주변 건물 ${{building.id || ""}}의 OSM footprint에 선택 필지의 ${{limits.source}}를 적용한 근사 envelope입니다. footprint=${{formatMetricNumber(footprintArea)}}㎡, 후보 높이=${{candidateHeight.toFixed(2)}}m, OSM 높이 후보=${{observedHeight}}m입니다. 개별 PNU·건축물대장·공식 필지경계는 아직 연결되지 않았습니다.`
          );
        }}
      }});
      allBuildingLogicEntitiesRendered = true;
      appendLogicSpaceRow(
        "주변 모든 건물 논리공간",
        [
          `대상: ${{candidates.length}}건 · OSM footprint 합계: ${{formatMetricNumber(totalFootprintArea)}}㎡`,
          `후보 envelope 높이: ${{candidateHeight.toFixed(2)}}m · 후보 초과 높이: ${{overCandidateHeightCount}}건 · 최대 실제 후보: ${{formatMetricNumber(maxObservedHeight, 1)}}m`,
          `적용 규칙: ${{limits.source}} · 선택 필지 용도지역을 주변 건물에 임시 적용`,
          "개별 PNU/건축물대장 미연결 건물은 OSM footprint를 대지 내 건축면적으로 보는 근사 계산입니다."
        ],
        "all-buildings"
      );
      setLogicSpaceStatus(`지도 계산 레이어 표시 완료 · 주변 건물 ${{candidates.length}}건 포함`, "ok");
    }}

    function renderComputedLogicSpace(payload) {{
      if (logicSpaceRendered || !mapViewer || !payload || payload.status !== "ok") {{
        return;
      }}
      const summary = payload.summary || {{}};
      const limits = candidateLimitsForZoning(cesiumData.zoning);
      const parcelArea = Number(cesiumData.parcelAreaM2) || Number(summary.siteAreaM2) || 0;
      const actualBcr = Number(summary.bcrPct);
      const actualFar = Number(summary.farPct);
      const actualHeight = Number(summary.heightM) || 0;
      logicSpaceList.replaceChildren();

      if (limits.bcrPct && parcelArea > 0) {{
        const candidateFootprintArea = parcelArea * limits.bcrPct / 100;
        const footprintScale = Math.sqrt(Math.min(limits.bcrPct / 100, 1));
        const footprint = scaledPolygonDegrees(cesiumData.polygonDegrees, footprintScale);
        addExtrudedPolygonEntity(
          "건폐율 후보 footprint",
          footprint,
          2,
          "#2f9e44",
          "#176b35",
          `조례 후보 건폐율 ${{limits.bcrPct}}%를 대지면적 ${{parcelArea.toFixed(2)}}㎡에 투영한 footprint 면적 후보입니다.`
        );
        appendLogicSpaceRow("건폐율 후보 footprint", [
          `후보 상한: ${{limits.bcrPct}}% · 면적: ${{candidateFootprintArea.toLocaleString("ko-KR", {{ maximumFractionDigits: 2 }})}}㎡`,
          `실제 건폐율: ${{Number.isFinite(actualBcr) ? `${{actualBcr}}%` : "자료 없음"}}`
        ]);
      }}

      if (limits.bcrPct && limits.farPct && parcelArea > 0) {{
        const candidateGrossFloorArea = parcelArea * limits.farPct / 100;
        const equivalentFloors = limits.farPct / limits.bcrPct;
        const envelopeHeight = equivalentFloors * 3.5;
        const footprint = scaledPolygonDegrees(cesiumData.polygonDegrees, Math.sqrt(Math.min(limits.bcrPct / 100, 1)));
        addExtrudedPolygonEntity(
          "조례 후보 FAR/BCR envelope",
          footprint,
          envelopeHeight,
          "#2563eb",
          "#1d4ed8",
          `용적률 ${{limits.farPct}}%와 건폐율 ${{limits.bcrPct}}%를 동시에 만족하는 단순 환산 envelope 후보입니다. 실제 높이 제한은 별도 검토가 필요합니다.`
        );
        appendLogicSpaceRow("FAR/BCR 후보 envelope", [
          `후보 연면적: ${{candidateGrossFloorArea.toLocaleString("ko-KR", {{ maximumFractionDigits: 2 }})}}㎡ · 등가 층수: ${{equivalentFloors.toFixed(2)}}층`,
          `실제 용적률: ${{Number.isFinite(actualFar) ? `${{actualFar}}%` : "자료 없음"}} · 후보 출처: ${{limits.source}}`
        ]);
      }}

      if (Number.isFinite(actualBcr) && actualBcr > 0 && actualHeight > 0) {{
        const actualScale = Math.sqrt(Math.min(actualBcr / 100, 1));
        const actualFootprint = scaledPolygonDegrees(cesiumData.polygonDegrees, actualScale);
        addExtrudedPolygonEntity(
          "건축물대장 실제 매스 후보",
          actualFootprint,
          actualHeight,
          "#f97316",
          "#c2410c",
          `건축HUB 표제부의 실제 건폐율 ${{actualBcr}}%, 높이 ${{actualHeight}}m를 대지에 투영한 기존 건축물 매스 후보입니다.`
        );
        mapViewer.entities.add({{
          name: "건축물대장 높이 라벨",
          position: Cesium.Cartesian3.fromDegrees(cesiumData.centerLon, cesiumData.centerLat, actualHeight + 8),
          label: {{
            text: `건축물대장 높이 ${{actualHeight}}m`,
            font: "14px sans-serif",
            fillColor: Cesium.Color.fromCssColorString("#7c2d12"),
            outlineColor: Cesium.Color.WHITE,
            outlineWidth: 3,
            style: Cesium.LabelStyle.FILL_AND_OUTLINE,
            verticalOrigin: Cesium.VerticalOrigin.BOTTOM
          }}
        }});
        appendLogicSpaceRow("건축물대장 실제 매스 후보", [
          `높이: ${{actualHeight}}m · 지상 ${{displayValue(summary.groundFloors)}} / 지하 ${{displayValue(summary.undergroundFloors)}}`,
          `건폐율: ${{displayValue(actualBcr, "%")}} · 용적률: ${{displayValue(actualFar, "%")}}`
        ]);
      }}

      const remaining = ["공식 도로경계", "건축선 geometry", "지구단위계획 결정조서/시행지침"];
      appendLogicSpaceRow("아직 확정 불가한 경계", remaining);
      mapViewer.camera.setView({{
        destination: Cesium.Cartesian3.fromDegrees(cesiumData.centerLon, cesiumData.centerLat, 310),
        orientation: {{
          heading: Cesium.Math.toRadians(18),
          pitch: Cesium.Math.toRadians(-58),
          roll: 0
        }}
      }});
      logicSpaceRendered = true;
      if (latestBuildings.length) {{
        renderAllBuildingLogicSpaces(latestBuildings);
      }} else {{
        setLogicSpaceStatus("지도 계산 레이어 표시 완료", "ok");
      }}
    }}

    function updateRuleInputs(ruleId, acquired, remaining) {{
      const card = document.querySelector(`[data-rule-id="${{ruleId}}"]`);
      if (!card) {{
        return;
      }}
      const acquiredEl = card.querySelector(".rule-acquired");
      const missingEl = card.querySelector(".rule-missing");
      if (acquiredEl) {{
        acquiredEl.textContent = `확보된 입력: ${{acquired.length ? acquired.join(", ") : "아직 없음"}}`;
      }}
      if (missingEl) {{
        missingEl.textContent = `남은 입력: ${{remaining.length ? remaining.join(", ") : "추가 검토 없음"}}`;
      }}
    }}

    function applyBuildingRegisterToRuleInputs(payload) {{
      if (!payload || payload.status !== "ok") {{
        return;
      }}
      const summary = payload.summary || {{}};
      const districts = Array.isArray(payload.districts) ? payload.districts : [];
      if (summary.mainUse) {{
        updateRuleInputs(
          "zoning_building_restriction",
          [`건축물 용도: ${{summary.mainUse}}(건축HUB 표제부)`],
          ["시행령/조례상 허용용도 표"]
        );
      }}
      if (summary.bcrPct !== null && summary.bcrPct !== undefined) {{
        const zoningLabel = cesiumData.zoning || "용도지역";
        updateRuleInputs(
          "bcr_limit",
          [`실제 건폐율: ${{displayValue(summary.bcrPct, "%")}}(건축HUB 표제부)`, `용도지역: ${{zoningLabel}}(VWorld)`],
          ["서울시 도시계획조례 건폐율 상한 규칙", "지구단위계획 특례 여부"]
        );
      }}
      if (summary.farPct !== null && summary.farPct !== undefined) {{
        const zoningLabel = cesiumData.zoning || "용도지역";
        updateRuleInputs(
          "far_limit",
          [`실제 용적률: ${{displayValue(summary.farPct, "%")}}(건축HUB 표제부)`, `용도지역: ${{zoningLabel}}(VWorld)`],
          ["서울시 도시계획조례 용적률 상한/허용/기준 구분", "지구단위계획 특례 여부"]
        );
      }}
      if (districts.length) {{
        const names = districts.map((district) => district.name).filter(Boolean).slice(0, 4);
        updateRuleInputs(
          "district_unit_plan",
          [`건축물대장 지역지구구역: ${{names.join(", ") || "응답 있음"}}`],
          ["지구단위계획 결정조서", "지구단위계획 시행지침", "건축한계선 도면"]
        );
      }}
    }}

    function applyRoadsToRuleInputs(roads) {{
      if (!Array.isArray(roads) || !roads.length) {{
        return;
      }}
      const widths = roads.map((road) => Number(road.widthM)).filter((value) => Number.isFinite(value) && value > 0);
      const widthLabel = widths.length ? `${{Math.min(...widths)}}-${{Math.max(...widths)}}m 폭 후보` : "폭 후보 없음";
      updateRuleInputs(
        "road_contact",
        [`OSM 참고 도로 중심선: ${{roads.length}}건`, widthLabel],
        ["공식 도로경계", "공식 도로폭", "접도 길이 계산"]
      );
      updateRuleInputs(
        "building_line",
        [`도로 중심선 참고자료: ${{roads.length}}건`],
        ["건축선 geometry", "도로경계선", "지구단위계획 건축한계선"]
      );
    }}

    function renderBuildingRegister(payload) {{
      buildingRegisterSummary.replaceChildren();
      buildingRegisterList.replaceChildren();
      if (!payload || payload.status === "key_required") {{
        setBuildingRegisterStatus("DATA_GO_KR_API_KEY 필요", "warning");
        appendCompactRow("건축물대장 미조회", ["공공데이터포털 서비스키가 현재 프록시 서버 환경변수에 없습니다."]);
        return;
      }}
      if (payload.status !== "ok") {{
        setBuildingRegisterStatus(payload.message || "건축물대장 조회 실패", "warning");
        const services = Array.isArray(payload.services) ? payload.services : [];
        services.forEach((service) => appendCompactRow(
          service.label,
          [`상태: ${{service.status}}`, service.message || "", `반환: ${{service.returnedCount || 0}} / 전체: ${{service.totalCount || 0}}`]
        ));
        return;
      }}
      const summary = payload.summary || {{}};
      applyBuildingRegisterToRuleInputs(payload);
      renderComputedLogicSpace(payload);
      const services = Array.isArray(payload.services) ? payload.services : [];
      const okCount = services.filter((service) => service.status === "ok").length;
      setBuildingRegisterStatus(`건축물대장 조회 완료 · ${{okCount}}/${{services.length}}개 기능 응답 · 동 ${{summary.buildingCount || 0}}건 · 층 ${{summary.floorRecordCount || 0}}건`, "ok");
      appendRegisterFact("건물명", summary.buildingName);
      appendRegisterFact("주용도", summary.mainUse);
      appendRegisterFact("구조", summary.structure);
      appendRegisterFact("지붕", summary.roof);
      appendRegisterFact("높이", summary.heightM, "m");
      appendRegisterFact("층수", summary.groundFloors === null || summary.groundFloors === undefined ? "" : `지상 ${{summary.groundFloors}} / 지하 ${{summary.undergroundFloors || 0}}`);
      appendRegisterFact("대지면적", summary.siteAreaM2, "㎡");
      appendRegisterFact("연면적", summary.totalAreaM2, "㎡");
      appendRegisterFact("건폐율", summary.bcrPct, "%");
      appendRegisterFact("용적률", summary.farPct, "%");
      appendRegisterFact("주차", `자주식 ${{displayValue((summary.indoorSelfParking || 0) + (summary.outdoorSelfParking || 0))}} / 기계식 ${{displayValue((summary.indoorMechanicalParking || 0) + (summary.outdoorMechanicalParking || 0))}}`);
      appendRegisterFact("사용승인", summary.useApprovalDate);

      services.forEach((service) => appendCompactRow(
        service.label,
        [`상태: ${{service.status}}`, service.message || "", `반환: ${{service.returnedCount || 0}} / 전체: ${{service.totalCount || 0}}`]
      ));
      const buildings = Array.isArray(payload.buildings) ? payload.buildings.slice(0, 4) : [];
      buildings.forEach((building) => appendCompactRow(
        building.dongName || building.buildingName || "표제부",
        [
          `용도: ${{displayValue(building.mainUse)}}`,
          `높이/층수: ${{displayValue(building.heightM, "m")}} · 지상 ${{displayValue(building.groundFloors)}}층`,
          `연면적: ${{displayValue(building.totalAreaM2, "㎡")}}`
        ]
      ));
      const districts = Array.isArray(payload.districts) ? payload.districts.slice(0, 8) : [];
      districts.forEach((district) => appendCompactRow(
        district.name || "지역지구구역",
        [`구분: ${{displayValue(district.division)}}`, `대표 여부: ${{displayValue(district.representative)}}`]
      ));
      const units = Array.isArray(payload.units) ? payload.units.slice(0, 4) : [];
      units.forEach((unit) => appendCompactRow(
        `${{displayValue(unit.dongName)}} ${{displayValue(unit.hoName)}}`,
        [`층: ${{displayValue(unit.floorName)}}`, `용도: ${{displayValue(unit.mainUse)}}`, `면적: ${{displayValue(unit.areaM2, "㎡")}}`]
      ));
      const housePrices = Array.isArray(payload.housePrices) ? payload.housePrices.slice(0, 3) : [];
      housePrices.forEach((price) => appendCompactRow(
        `주택가격 ${{displayValue(price.dongName)}} ${{displayValue(price.hoName)}}`,
        [`기준: ${{displayValue(price.baseDate)}}`, `가격: ${{displayValue(price.price, "원")}}`]
      ));
    }}

    async function loadBuildingRegister() {{
      const response = await fetch(`/public-data/building-register?pnu=${{encodeURIComponent(cesiumData.pnu)}}`);
      if (!response.ok) {{
        throw new Error(`건축물대장 조회 실패: ${{response.status}}`);
      }}
      renderBuildingRegister(await response.json());
    }}

    loadBuildingRegister().catch((error) => {{
      setBuildingRegisterStatus("건축물대장 조회 실패", "warning");
      appendCompactRow("조회 오류", [error.message || String(error)]);
    }});

    if (!window.Cesium) {{
      showLoadError("Cesium 라이브러리를 불러오지 못했습니다.");
    }} else {{
      Cesium.Ion.defaultAccessToken = "";
      const viewer = new Cesium.Viewer("cesium-map", {{
        imageryProvider: false,
        baseLayerPicker: false,
        geocoder: false,
        timeline: false,
        animation: false,
        sceneModePicker: false,
        homeButton: false,
        navigationHelpButton: false,
        fullscreenButton: false,
        infoBox: false,
        selectionIndicator: false
      }});
      mapViewer = viewer;
      viewer.scene.globe.depthTestAgainstTerrain = false;
      viewer.scene.skyBox.show = false;
      viewer.scene.skyAtmosphere.show = false;
      viewer.scene.sun.show = false;
      viewer.scene.moon.show = false;
      viewer.scene.backgroundColor = Cesium.Color.fromCssColorString("#edf2f7");
      viewer.scene.globe.showGroundAtmosphere = false;
      viewer.scene.screenSpaceCameraController.minimumZoomDistance = 40;
      viewer.scene.screenSpaceCameraController.maximumZoomDistance = 3000;
      viewer.cesiumWidget.creditContainer.style.display = "none";

      viewer.imageryLayers.addImageryProvider(new Cesium.UrlTemplateImageryProvider({{
        url: "/vworld/wmts/Base/{{z}}/{{y}}/{{x}}.png",
        maximumLevel: 19,
        credit: new Cesium.Credit("VWorld Base")
      }}));
      viewer.imageryLayers.addImageryProvider(new Cesium.UrlTemplateImageryProvider({{
        url: "/vworld/wmts/Hybrid/{{z}}/{{y}}/{{x}}.png",
        maximumLevel: 19,
        credit: new Cesium.Credit("VWorld Hybrid 도로/라벨")
      }}));

      const positions = Cesium.Cartesian3.fromDegreesArray(cesiumData.polygonDegrees);
      const hierarchy = new Cesium.PolygonHierarchy(positions);
      const parcelEntity = viewer.entities.add({{
        name: "필지 경계",
        polygon: {{
          hierarchy,
          material: Cesium.Color.fromCssColorString("#7ab7a8").withAlpha(0.38),
          outline: true,
          outlineColor: Cesium.Color.fromCssColorString("#1d5f51"),
          height: 0
        }},
        description: "VWorld 연속지적도에서 조회한 필지 경계입니다."
      }});

      viewer.entities.add({{
        name: "법적 envelope",
        polygon: {{
          hierarchy,
          height: 0,
          extrudedHeight: cesiumData.maxHeightM,
          material: Cesium.Color.fromCssColorString("#2d6cdf").withAlpha(0.26),
          outline: true,
          outlineColor: Cesium.Color.fromCssColorString("#174ea6")
        }},
        description: "검토 후보 envelope입니다. 조례, 도로폭, 건축선, 지구단위계획 검토 전 값입니다."
      }});

      viewer.entities.add({{
        name: "높이 기준",
        polyline: {{
          positions: Cesium.Cartesian3.fromDegreesArrayHeights([
            cesiumData.centerLon, cesiumData.centerLat, 0,
            cesiumData.centerLon, cesiumData.centerLat, cesiumData.maxHeightM
          ]),
          width: 4,
          material: Cesium.Color.fromCssColorString("#b2362b")
        }}
      }});

      async function loadRoads() {{
        const response = await fetch(`/osm/roads?lat=${{cesiumData.centerLat}}&lon=${{cesiumData.centerLon}}&radius=220`);
        if (!response.ok) {{
          throw new Error(`참고 도로 중심선 조회 실패: ${{response.status}}`);
        }}
        const payload = await response.json();
        const roads = Array.isArray(payload.roads) ? payload.roads : [];
        roads.forEach((road) => {{
          if (!Array.isArray(road.polylineDegrees) || road.polylineDegrees.length < 4) {{
            return;
          }}
          const widthM = Number(road.widthM) || 6;
          const lineWidth = Math.max(2, Math.min(10, widthM * 0.55));
          viewer.entities.add({{
            name: "참고 도로 중심선",
            polyline: {{
              positions: Cesium.Cartesian3.fromDegreesArray(road.polylineDegrees),
              width: lineWidth,
              clampToGround: true,
              material: Cesium.Color.fromCssColorString("#d99213").withAlpha(0.92)
            }},
            description: `OSM highway=${{road.highway || "unknown"}}, 도로명=${{road.name || "이름 없음"}}, 폭 후보=${{widthM}}m입니다. 건축법상 접도·도로폭 판단용 공식 도로자료는 아닙니다.`
          }});
        }});
        applyRoadsToRuleInputs(roads);
      }}

      async function loadBuildings() {{
        const response = await fetch(`/osm/buildings?lat=${{cesiumData.centerLat}}&lon=${{cesiumData.centerLon}}&radius=180`);
        if (!response.ok) {{
          throw new Error(`주변 실제 건물 조회 실패: ${{response.status}}`);
        }}
        const payload = await response.json();
        const buildings = Array.isArray(payload.buildings) ? payload.buildings : [];
        latestBuildings = buildings;
        buildings.forEach((building) => {{
          if (!Array.isArray(building.polygonDegrees) || building.polygonDegrees.length < 6) {{
            return;
          }}
          const height = Number(building.heightM) || 12;
          viewer.entities.add({{
            name: "주변 실제 건물",
            polygon: {{
              hierarchy: new Cesium.PolygonHierarchy(Cesium.Cartesian3.fromDegreesArray(building.polygonDegrees)),
              height: 0,
              extrudedHeight: height,
              material: Cesium.Color.fromCssColorString("#8795a1").withAlpha(0.62),
              outline: true,
              outlineColor: Cesium.Color.fromCssColorString("#52616f")
            }},
            description: `OSM building footprint 기반 3D 주변 건물 후보(${{height}}m)입니다. 법정 건축물대장 높이로 확정한 값은 아닙니다.`
          }});
        }});
        renderAllBuildingLogicSpaces(buildings);
      }}

      viewer.camera.setView({{
        destination: Cesium.Cartesian3.fromDegrees(cesiumData.centerLon, cesiumData.centerLat, 145),
        orientation: {{
          heading: Cesium.Math.toRadians(18),
          pitch: Cesium.Math.toRadians(-62),
          roll: 0
        }}
      }});
      loadRoads().catch((error) => console.warn("참고 도로 중심선 로딩 실패", error));
      loadBuildings().catch((error) => console.warn("주변 실제 건물 로딩 실패", error));
      loading.style.display = "none";
    }}
  </script>
</body>
</html>
"""


def render_legal_3d_html(report: Mapping[str, object]) -> str:
    parcel = _mapping(report["parcel"])
    vworld = _mapping(report["vworld"])
    envelope = _mapping(report.get("envelope", {}))
    planning_overlays = _sequence_of_mappings(report.get("planning_overlays", []))
    legal_fact_graph = _mapping(report.get("legal_fact_graph", {}))
    legal_facts = _sequence_of_mappings(legal_fact_graph.get("facts", []))
    legal_edges = _sequence_of_mappings(legal_fact_graph.get("edges", []))
    rule_candidates = _sequence_of_mappings(legal_fact_graph.get("rule_candidates", []))
    review_items = _sequence_of_mappings(legal_fact_graph.get("review_items", []))
    payload = _legal_3d_payload(report)
    payload_json = _json_for_script(payload)

    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>3D 법적 논리공간</title>
  <style>
    :root {{
      --ink: #14212f;
      --muted: #607086;
      --line: #d3dbe5;
      --surface: rgba(255, 255, 255, 0.94);
      --surface-solid: #ffffff;
      --blue: #2d6cdf;
      --green: #24735f;
      --amber: #9b6500;
      --red: #b2362b;
    }}

    * {{ box-sizing: border-box; }}

    html, body {{
      width: 100%;
      height: 100%;
      margin: 0;
      overflow: hidden;
      color: var(--ink);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #eef2f6;
    }}

    #legal-3d {{
      position: fixed;
      inset: 0;
      width: 100vw;
      height: 100vh;
    }}

    .hud {{
      position: fixed;
      left: 18px;
      top: 18px;
      width: min(430px, calc(100vw - 36px));
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
      padding: 16px;
      z-index: 10;
    }}

    .hud h1 {{
      margin: 0 0 8px;
      font-size: 24px;
      line-height: 1.15;
      letter-spacing: 0;
    }}

    .hud p, .logic-panel p, .legend p {{
      margin: 0;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.45;
    }}

    .status-row {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
      margin-top: 12px;
    }}

    .status-cell {{
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface-solid);
      padding: 9px;
      min-width: 0;
    }}

    .status-cell span {{
      display: block;
      color: var(--muted);
      font-size: 11px;
    }}

    .status-cell strong {{
      display: block;
      margin-top: 3px;
      font-size: 14px;
      overflow-wrap: anywhere;
    }}

    .logic-panel {{
      position: fixed;
      right: 18px;
      top: 18px;
      bottom: 18px;
      width: min(390px, calc(100vw - 36px));
      overflow: auto;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
      padding: 14px;
      z-index: 10;
    }}

    .logic-panel h2 {{
      margin: 0 0 10px;
      font-size: 18px;
      letter-spacing: 0;
    }}

    .logic-section {{
      border-top: 1px solid var(--line);
      padding-top: 12px;
      margin-top: 12px;
    }}

    .logic-section:first-child {{
      border-top: 0;
      padding-top: 0;
      margin-top: 0;
    }}

    .layer-list {{
      display: grid;
      gap: 8px;
    }}

    .layer-card {{
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface-solid);
      padding: 10px;
    }}

    .layer-card strong {{
      display: block;
      margin-bottom: 4px;
      font-size: 14px;
      overflow-wrap: anywhere;
    }}

    .layer-card p {{
      overflow-wrap: anywhere;
    }}

    .legend {{
      position: fixed;
      left: 18px;
      bottom: 18px;
      width: min(430px, calc(100vw - 36px));
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
      padding: 12px;
      z-index: 10;
    }}

    .legend-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      margin-top: 8px;
    }}

    .legend-item {{
      display: flex;
      gap: 8px;
      align-items: center;
      color: #334155;
      font-size: 13px;
    }}

    .swatch {{
      width: 14px;
      height: 14px;
      border: 1px solid rgba(20, 33, 47, 0.24);
      border-radius: 3px;
      flex: 0 0 auto;
    }}

    .loading {{
      position: fixed;
      inset: 0;
      display: grid;
      place-items: center;
      color: var(--muted);
      z-index: 1;
    }}

    @media (max-width: 900px) {{
      .logic-panel {{
        top: auto;
        left: 12px;
        right: 12px;
        bottom: 12px;
        width: auto;
        max-height: 42vh;
      }}

      .hud, .legend {{
        left: 12px;
        width: calc(100vw - 24px);
      }}

      .legend {{
        display: none;
      }}
    }}
  </style>
</head>
<body>
  <div id="legal-3d" aria-label="3D 법적 논리공간"></div>
  <div class="loading">3D 법적 논리공간을 불러오는 중입니다.</div>

  <section class="hud" aria-label="대지 요약">
    <h1>3D 법적 논리공간</h1>
    <p>{_text(parcel.get("lot_address"))} 필지 위에 법규 검토 후보를 3D envelope와 불확실성 레이어로 올린 화면입니다.</p>
    <div class="status-row">
      <div class="status-cell"><span>용도지역</span><strong>{_text(_overlay_display_value(planning_overlays, "용도지역"))}</strong></div>
      <div class="status-cell"><span>대지면적</span><strong>{_text(_area_label(vworld.get("area_m2")))}</strong></div>
      <div class="status-cell"><span>매스 상태</span><strong>{_text(envelope.get("status"))}</strong></div>
    </div>
  </section>

  <aside class="logic-panel" aria-label="법적 논리 패널">
    <section class="logic-section">
      <h2>법적 사실</h2>
      <div class="layer-list">{_render_legal_fact_cards(legal_facts)}</div>
    </section>
    <section class="logic-section">
      <h2>법 논리 관계</h2>
      <div class="layer-list">{_render_legal_edge_cards(legal_edges)}</div>
    </section>
    <section class="logic-section">
      <h2>규칙 후보</h2>
      <div class="layer-list">{_render_rule_candidate_cards(rule_candidates)}</div>
      <p style="margin-top: 8px;">{_text(legal_fact_graph.get("decision_policy"))}</p>
    </section>
    <section class="logic-section">
      <h2>사람 검토</h2>
      <div class="layer-list">{_render_review_item_cards(review_items)}</div>
    </section>
  </aside>

  <section class="legend" aria-label="3D 범례">
    <p>이 3D 장면은 확정 인허가 판단이 아니라 검토 후보입니다. 조례 수치, 공식 도로폭, 건축선, 지구단위계획 문서가 연결되면 envelope가 갱신됩니다.</p>
    <div class="legend-grid">
      <div class="legend-item"><span class="swatch" style="background:#7ab7a8;"></span>필지 경계</div>
      <div class="legend-item"><span class="swatch" style="background:#2d6cdf;"></span>실험용 envelope</div>
      <div class="legend-item"><span class="swatch" style="background:#d9982b;"></span>불확실 규칙</div>
      <div class="legend-item"><span class="swatch" style="background:#b2362b;"></span>사람 검토 필요</div>
    </div>
  </section>

  <script>
    window.addEventListener("error", (event) => {{
      const loading = document.querySelector(".loading");
      if (!loading) return;
      loading.classList.add("threejs-load-error");
      loading.textContent = "3D 모듈을 불러오지 못했습니다. 네트워크 또는 브라우저 모듈 해석 문제입니다.";
      if (event.message) loading.setAttribute("data-error", event.message);
    }});
    window.addEventListener("unhandledrejection", (event) => {{
      const loading = document.querySelector(".loading");
      if (!loading) return;
      loading.classList.add("threejs-load-error");
      loading.textContent = "3D 모듈을 불러오지 못했습니다. 네트워크 또는 브라우저 모듈 해석 문제입니다.";
      const reason = event.reason && event.reason.message ? event.reason.message : String(event.reason || "");
      if (reason) loading.setAttribute("data-error", reason);
    }});
  </script>
  <script type="importmap">
    {{
      "imports": {{
        "three": "https://unpkg.com/three@0.165.0/build/three.module.js"
      }}
    }}
  </script>
  <script type="module">
    import * as THREE from "https://unpkg.com/three@0.165.0/build/three.module.js";
    import {{ OrbitControls }} from "https://unpkg.com/three@0.165.0/examples/jsm/controls/OrbitControls.js";

    const logicData = {payload_json};
    const container = document.getElementById("legal-3d");
    const loading = document.querySelector(".loading");
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf1f4f7);

    const camera = new THREE.PerspectiveCamera(48, window.innerWidth / window.innerHeight, 0.1, 2000);
    const renderer = new THREE.WebGLRenderer({{ antialias: true }});
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.shadowMap.enabled = true;
    container.appendChild(renderer.domElement);
    loading.style.display = "none";

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.maxPolarAngle = Math.PI * 0.48;

    scene.add(new THREE.HemisphereLight(0xffffff, 0x96a3b3, 1.25));
    const sun = new THREE.DirectionalLight(0xffffff, 2.0);
    sun.position.set(-50, 90, 60);
    sun.castShadow = true;
    scene.add(sun);

    const points = logicData.polygonMeters.length >= 3
      ? logicData.polygonMeters
      : [[-14, -10], [14, -10], [14, 10], [-14, 10], [-14, -10]];
    const bounds = computeBounds(points);
    const gridSize = Math.max(80, bounds.size * 2.4);
    const grid = new THREE.GridHelper(gridSize, 20, 0x9ba8b5, 0xd4dce5);
    scene.add(grid);

    const shape = makeShape(points);
    const footprintGeometry = new THREE.ShapeGeometry(shape);
    footprintGeometry.rotateX(-Math.PI / 2);
    const footprint = new THREE.Mesh(
      footprintGeometry,
      new THREE.MeshStandardMaterial({{ color: 0x7ab7a8, transparent: true, opacity: 0.56, side: THREE.DoubleSide }})
    );
    footprint.position.y = 0.03;
    scene.add(footprint);

    const envelopeGeometry = new THREE.ExtrudeGeometry(shape, {{
      depth: logicData.maxHeightM,
      bevelEnabled: false
    }});
    envelopeGeometry.rotateX(-Math.PI / 2);
    const envelope = new THREE.Mesh(
      envelopeGeometry,
      new THREE.MeshStandardMaterial({{ color: 0x2d6cdf, transparent: true, opacity: 0.24, side: THREE.DoubleSide }})
    );
    envelope.castShadow = true;
    envelope.receiveShadow = true;
    scene.add(envelope);

    const topEdges = new THREE.LineSegments(
      new THREE.EdgesGeometry(envelopeGeometry),
      new THREE.LineBasicMaterial({{ color: 0x174ea6, transparent: true, opacity: 0.65 }})
    );
    scene.add(topEdges);

    const parcelLine = new THREE.LineLoop(
      new THREE.BufferGeometry().setFromPoints(points.slice(0, -1).map(([x, z]) => new THREE.Vector3(x, 0.18, z))),
      new THREE.LineBasicMaterial({{ color: 0x1d5f51, linewidth: 2 }})
    );
    scene.add(parcelLine);

    addHeightGauge(scene, bounds, logicData.maxHeightM);
    addUncertaintyMarkers(scene, bounds, logicData.reviewItems.length);

    camera.position.set(bounds.centerX + bounds.size * 0.75, Math.max(42, logicData.maxHeightM * 2.1), bounds.centerZ + bounds.size * 1.25);
    controls.target.set(bounds.centerX, logicData.maxHeightM * 0.35, bounds.centerZ);
    controls.update();

    window.addEventListener("resize", () => {{
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    }});

    function animate() {{
      controls.update();
      renderer.render(scene, camera);
      requestAnimationFrame(animate);
    }}
    animate();

    function makeShape(vertices) {{
      const shape = new THREE.Shape();
      vertices.forEach(([x, z], index) => {{
        const y = -z;
        if (index === 0) shape.moveTo(x, y);
        else shape.lineTo(x, y);
      }});
      return shape;
    }}

    function computeBounds(vertices) {{
      const xs = vertices.map(([x]) => x);
      const zs = vertices.map(([, z]) => z);
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minZ = Math.min(...zs);
      const maxZ = Math.max(...zs);
      const width = Math.max(1, maxX - minX);
      const depth = Math.max(1, maxZ - minZ);
      return {{
        minX, maxX, minZ, maxZ,
        centerX: (minX + maxX) / 2,
        centerZ: (minZ + maxZ) / 2,
        size: Math.max(width, depth)
      }};
    }}

    function addHeightGauge(targetScene, bounds, height) {{
      const x = bounds.maxX + Math.max(6, bounds.size * 0.18);
      const z = bounds.centerZ;
      const gauge = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(x, 0, z), new THREE.Vector3(x, height, z)]),
        new THREE.LineBasicMaterial({{ color: 0xb2362b }})
      );
      targetScene.add(gauge);
      const cap = new THREE.Mesh(
        new THREE.BoxGeometry(Math.max(3, bounds.size * 0.18), 0.25, 0.25),
        new THREE.MeshStandardMaterial({{ color: 0xb2362b }})
      );
      cap.position.set(x, height, z);
      targetScene.add(cap);
    }}

    function addUncertaintyMarkers(targetScene, bounds, count) {{
      const markerCount = Math.max(1, Math.min(count, 8));
      const spacing = Math.max(3, bounds.size / Math.max(markerCount, 1));
      const startX = bounds.centerX - ((markerCount - 1) * spacing) / 2;
      const z = bounds.minZ - Math.max(6, bounds.size * 0.22);
      for (let i = 0; i < markerCount; i += 1) {{
        const marker = new THREE.Mesh(
          new THREE.CylinderGeometry(0.9, 0.9, 2.2, 24),
          new THREE.MeshStandardMaterial({{ color: i < count ? 0xd9982b : 0x8ea0b3 }})
        );
        marker.position.set(startX + i * spacing, 1.1, z);
        marker.castShadow = true;
        targetScene.add(marker);
      }}
    }}
  </script>
</body>
</html>
"""


def render_real_parcel_html(report: Mapping[str, object]) -> str:
    parcel = _mapping(report["parcel"])
    vworld = _mapping(report["vworld"])
    vworld_search = _mapping(report.get("vworld_search", {}))
    osm = _mapping(report.get("osm", {}))
    envelope = _mapping(report.get("envelope", {}))
    planning_overlays = _sequence_of_mappings(report.get("planning_overlays", []))
    manual_review_layers = _sequence_of_mappings(report.get("manual_review_layers", []))
    legal_fact_graph = _mapping(report.get("legal_fact_graph", {}))
    legal_facts = _sequence_of_mappings(legal_fact_graph.get("facts", []))
    legal_edges = _sequence_of_mappings(legal_fact_graph.get("edges", []))
    rule_candidates = _sequence_of_mappings(legal_fact_graph.get("rule_candidates", []))
    review_items = _sequence_of_mappings(legal_fact_graph.get("review_items", []))
    legal_references = _sequence_of_mappings(legal_fact_graph.get("legal_references", []))
    reasoning_trace = _object_sequence(legal_fact_graph.get("reasoning_trace", []))
    source_policy = _mapping(report["source_policy"])
    map_payload = _map_payload(parcel, vworld, osm)
    map_json = _json_for_script(map_payload)

    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>실제 대지정보 검토 리포트</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
  <style>
    :root {{
      --ink: #17202a;
      --muted: #65758b;
      --line: #d7dee8;
      --paper: #f7f8fa;
      --surface: #ffffff;
      --accent: #1f6feb;
      --ok: #198754;
      --warn: #8a5a00;
      --fail: #bc3a2b;
      --parcel: #7ab7a8;
      --mass: #3d6f91;
    }}

    * {{ box-sizing: border-box; }}

    body {{
      margin: 0;
      background: var(--paper);
      color: var(--ink);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.45;
    }}

    .page {{
      width: min(1180px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 32px 0 40px;
    }}

    header {{
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 20px;
      align-items: end;
      margin-bottom: 22px;
    }}

    h1, h2, h3, p {{ margin: 0; }}

    h1 {{
      font-size: clamp(28px, 4vw, 46px);
      font-weight: 730;
      letter-spacing: 0;
    }}

    h2 {{
      font-size: 20px;
      margin-bottom: 14px;
      letter-spacing: 0;
    }}

    .subtitle {{
      max-width: 760px;
      margin-top: 8px;
      color: var(--muted);
    }}

    .pill {{
      display: inline-flex;
      align-items: center;
      border: 1px solid var(--line);
      background: var(--surface);
      border-radius: 999px;
      padding: 7px 11px;
      color: #334155;
      font-size: 13px;
      white-space: nowrap;
    }}

    .notice {{
      border-left: 4px solid var(--accent);
      background: var(--surface);
      border-radius: 8px;
      padding: 14px 16px;
      margin-bottom: 22px;
      color: #334155;
    }}

    .grid {{
      display: grid;
      grid-template-columns: minmax(0, 1.05fr) minmax(360px, 0.95fr);
      gap: 20px;
      align-items: start;
    }}

    .panel {{
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
      padding: 18px;
    }}

    .stack {{
      display: grid;
      gap: 18px;
    }}

    .map {{
      position: relative;
      height: 430px;
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      background:
        linear-gradient(90deg, rgba(255,255,255,0.72) 1px, transparent 1px),
        linear-gradient(0deg, rgba(255,255,255,0.72) 1px, transparent 1px),
        #e8edf3;
      background-size: 34px 34px;
      overflow: hidden;
    }}

    .map-fallback {{
      position: absolute;
      inset: 0;
      display: grid;
      place-items: center;
      padding: 24px;
      text-align: center;
      color: var(--muted);
      z-index: 0;
    }}

    .leaflet-container {{
      font: inherit;
    }}

    .facts {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }}

    .fact {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px;
      background: #fbfcfd;
      min-width: 0;
    }}

    .fact span {{
      display: block;
      color: var(--muted);
      font-size: 12px;
    }}

    .fact strong {{
      display: block;
      margin-top: 4px;
      font-size: 16px;
      overflow-wrap: anywhere;
    }}

    .status {{
      border-radius: 8px;
      border: 1px solid var(--line);
      background: #fbfcfd;
      padding: 14px;
    }}

    .status strong {{
      display: block;
      font-size: 18px;
      margin-bottom: 6px;
    }}

    .status-ok strong {{ color: var(--ok); }}
    .status-skipped strong {{ color: var(--warn); }}
    .status-error strong {{ color: var(--fail); }}

    .caption {{
      color: var(--muted);
      font-size: 13px;
      margin-top: 10px;
    }}

    .source {{
      font-size: 13px;
      color: #334155;
      overflow-wrap: anywhere;
    }}

    .layer-list {{
      display: grid;
      gap: 10px;
    }}

    .layer-card {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      background: #fbfcfd;
    }}

    .layer-card strong {{
      display: block;
      font-size: 16px;
      margin-bottom: 4px;
    }}

    .layer-card p {{
      color: var(--muted);
      font-size: 13px;
      overflow-wrap: anywhere;
    }}

    @media (max-width: 900px) {{
      header, .grid, .facts {{
        grid-template-columns: 1fr;
      }}

      .pill {{
        white-space: normal;
      }}
    }}
  </style>
</head>
<body>
  <main class="page">
    <header>
      <div>
        <h1>실제 대지정보 검토 리포트</h1>
        <p class="subtitle">PNU를 기준으로 resource의 행정구역 마스터를 붙이고, VWorld 연속지적도 API가 가능한 경우 필지 경계를 함께 표시합니다.</p>
      </div>
      <div class="pill">PNU {_text(parcel.get("pnu"))}</div>
    </header>

    <p class="notice">{_text(report.get("notice"))}</p>

    <section class="grid">
      <div class="stack">
        <section class="panel">
          <h2>지도 기반 위치 확인</h2>
          <div id="osm-map" class="map" aria-label="OpenStreetMap 기반 대지 위치 지도">
            <div class="map-fallback">OpenStreetMap 타일을 불러오는 중입니다. 네트워크가 막혀 있으면 이 영역에는 배경지도가 표시되지 않습니다.</div>
          </div>
          <p class="caption">{_geometry_caption(vworld, osm)}</p>
        </section>

        <section class="panel">
          <h2>조회 상태</h2>
          {_render_status(vworld)}
        </section>
      </div>

      <div class="stack">
        <section class="panel">
          <h2>대지 기본정보</h2>
          <div class="facts">
            {_fact("지번 주소", parcel.get("lot_address"))}
            {_fact("필지고유번호", parcel.get("pnu"))}
            {_fact("VWorld 보정 PNU", parcel.get("resolved_pnu"))}
            {_fact("법정동", parcel.get("legal_dong_name"))}
            {_fact("법정동 코드", parcel.get("legal_dong_code"))}
            {_fact("토지 구분", parcel.get("land_form"))}
            {_fact("본번", parcel.get("main_lot"))}
            {_fact("부번", parcel.get("sub_lot"))}
            {_fact("행정자료 기준일", parcel.get("admin_source_date"))}
            {_fact("행정자료 출처", parcel.get("admin_source"))}
          </div>
        </section>

        <section class="panel">
          <h2>경계 요약</h2>
          <div class="facts">
            {_fact("VWorld 상태", _vworld_status_label(vworld.get("status")))}
            {_fact("VWorld 주소 검색", _vworld_search_status_label(vworld_search.get("status")))}
            {_fact("OSM 위치 상태", _osm_status_label(osm.get("status")))}
            {_fact("서비스 ID", vworld.get("service_id"))}
            {_fact("기하 타입", vworld.get("geometry_type"))}
            {_fact("좌표 수", vworld.get("coordinate_count"))}
            {_fact("계산 면적", _area_label(vworld.get("area_m2")))}
            {_fact("지도 중심점", _map_center_label(vworld, osm))}
            {_fact("VWorld 지번", _property_value(vworld, "jibun"))}
            {_fact("VWorld 공시지가", _jiga_label(_property_value(vworld, "jiga")))}
          </div>
          <p class="caption">OSM 지오코딩은 주소 위치 확인용입니다. 법정 필지 경계는 VWorld 연속지적도 geometry가 조회될 때 polygon으로 표시합니다.</p>
        </section>

        <section class="panel">
          <h2>실험용 가능 매스</h2>
          <div class="facts">
            {_fact("계산 상태", envelope.get("status"))}
            {_fact("기준 대지면적", _area_label(envelope.get("parcel_area_m2")))}
            {_fact("건폐율 기준", _percent_label(envelope.get("bcr_limit_pct")))}
            {_fact("최대 건축면적", _area_label(envelope.get("max_building_area_m2")))}
            {_fact("용적률 기준", _percent_label(envelope.get("far_limit_pct")))}
            {_fact("최대 연면적", _area_label(envelope.get("max_gross_floor_area_m2")))}
            {_fact("최고높이 기준", _meter_label(envelope.get("height_limit_m")))}
            {_fact("출처", envelope.get("source"))}
          </div>
          <p class="caption">이 값은 MVP 시연용 규칙을 실제 대지면적에 투영한 검토 후보입니다. 실제 인허가 판단에는 용도지역, 조례, 지구단위계획, 도로, 건축선 검토가 추가되어야 합니다.</p>
        </section>

        <section class="panel">
          <h2>도시계획 레이어</h2>
          <div class="layer-list">
            {_render_layer_cards(planning_overlays)}
          </div>
          <p class="caption">overlay는 지도 레이어를 겹쳐서 어느 규제가 적용되는지 확인하는 절차입니다. 여기서는 필지 중심점을 기준으로 VWorld 도시계획 레이어를 조회합니다.</p>
        </section>

        <section class="panel">
          <h2>추가 검토 레이어</h2>
          <div class="layer-list">
            {_render_manual_layer_cards(manual_review_layers)}
          </div>
        </section>

        <section class="panel">
          <h2>법 논리 그래프</h2>
          <div class="layer-list">
            {_render_legal_fact_cards(legal_facts)}
          </div>
          <p class="caption">공간 조회 결과를 법적 사실 후보로 바꾸고, 어떤 조항 검토가 촉발되는지 연결합니다. 이 단계는 확정 판정이 아니라 검토 경로 정리입니다.</p>
        </section>

        <section class="panel">
          <h2>법 논리 관계</h2>
          <div class="layer-list">
            {_render_legal_edge_cards(legal_edges)}
          </div>
        </section>

        <section class="panel">
          <h2>추론 로그</h2>
          <div class="layer-list">
            {_render_reasoning_trace_cards(reasoning_trace)}
          </div>
        </section>

        <section class="panel">
          <h2>규칙 후보</h2>
          <div class="layer-list">
            {_render_rule_candidate_cards(rule_candidates)}
          </div>
          <p class="caption">{_text(legal_fact_graph.get("decision_policy"))}</p>
        </section>

        <section class="panel">
          <h2>사람 검토 항목</h2>
          <div class="layer-list">
            {_render_review_item_cards(review_items)}
          </div>
        </section>

        <section class="panel">
          <h2>근거 조항 후보</h2>
          <div class="layer-list">
            {_render_legal_reference_cards(legal_references)}
          </div>
        </section>

        <section class="panel">
          <h2>출처와 보호 정책</h2>
          <p class="source">행정구역 마스터: {_text(source_policy.get("admin_area_path"))}</p>
          <p class="source">VWorld 문서: {_text(source_policy.get("vworld_doc_url"))}</p>
          <p class="source">OSM 타일: {_text(source_policy.get("osm_tile_url"))}</p>
          <p class="source">OSM 지오코딩: {_text(source_policy.get("osm_geocoder_url"))}</p>
          <p class="source">키 처리: {_text(source_policy.get("credential_policy"))}</p>
        </section>
      </div>
    </section>
  </main>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script>
    const mapData = {map_json};
    const map = L.map("osm-map", {{ scrollWheelZoom: true }}).setView(mapData.center, mapData.zoom);
    L.tileLayer("https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors"
    }}).addTo(map);

    const popup = document.createElement("div");
    const popupAddress = document.createElement("strong");
    popupAddress.textContent = mapData.address;
    const popupBreak = document.createElement("br");
    const popupNote = document.createElement("span");
    popupNote.textContent = mapData.markerNote;
    popup.append(popupAddress, popupBreak, popupNote);

    const marker = L.marker(mapData.center).addTo(map);
    marker.bindPopup(popup).openPopup();

    if (mapData.polygon.length >= 3) {{
      const polygon = L.polygon(mapData.polygon, {{
        color: "#267161",
        weight: 3,
        fillColor: "#7ab7a8",
        fillOpacity: 0.34
      }}).addTo(map);
      polygon.bindPopup("VWorld 연속지적도 필지 경계");
      map.fitBounds(polygon.getBounds(), {{ padding: [24, 24] }});
    }}
  </script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m legal_spatial.real_parcel",
        description="실제 PNU 기반 대지정보 리포트와 HTML 시각화를 생성합니다.",
    )
    parser.add_argument("--pnu", default=DEFAULT_REAL_PNU, help="조회할 19자리 PNU 코드")
    parser.add_argument(
        "--output-html",
        default="visualizations/real-parcel-report.html",
        help="저장할 HTML 경로",
    )
    parser.add_argument(
        "--output-json",
        default="data/real-parcel-report.json",
        help="저장할 JSON 경로. 빈 문자열이면 저장하지 않습니다.",
    )
    parser.add_argument(
        "--output-3d-html",
        default="",
        help="선택 사항입니다. 3D 법적 논리공간 HTML을 저장할 경로입니다.",
    )
    parser.add_argument(
        "--output-cesium-html",
        default="",
        help="선택 사항입니다. 실제 3D 지도 기반 법적 논리공간 HTML을 저장할 경로입니다.",
    )
    parser.add_argument(
        "--no-live",
        action="store_true",
        help="VWorld API를 호출하지 않고 resource 로컬 정보만 사용합니다.",
    )
    parser.add_argument(
        "--env-file",
        default="",
        help="선택 사항입니다. KEY=VALUE 형식의 키 파일을 현재 실행 프로세스에만 읽어옵니다.",
    )
    args = parser.parse_args(argv)
    if args.env_file:
        load_env_file(Path(args.env_file))
    report = build_real_parcel_report(args.pnu, live=not args.no_live)
    output_json = Path(args.output_json) if args.output_json else None
    output_3d_html = Path(args.output_3d_html) if args.output_3d_html else None
    output_cesium_html = Path(args.output_cesium_html) if args.output_cesium_html else None
    write_real_parcel_files(
        report,
        output_html=Path(args.output_html),
        output_json=output_json,
        output_3d_html=output_3d_html,
        output_cesium_html=output_cesium_html,
    )
    print(args.output_html)
    if output_json is not None:
        print(output_json)
    if output_3d_html is not None:
        print(output_3d_html)
    if output_cesium_html is not None:
        print(output_cesium_html)
    return 0


def _build_vworld_url(pnu: str, api_key: str) -> str:
    params = {
        "service": "data",
        "request": "GetFeature",
        "data": VWORLD_PARCEL_SERVICE_ID,
        "key": api_key,
        "attrfilter": f"pnu:=:{pnu}",
        "page": "1",
        "size": "10",
        "format": "json",
        "version": "2.0",
        "geometry": "true",
        "attribute": "true",
        "crs": "EPSG:4326",
    }
    return f"{VWORLD_DATA_API_URL}?{urlencode(params)}"


def _summarize_vworld_payload(payload: Mapping[str, Any]) -> dict[str, object]:
    response = _mapping(payload.get("response", {}))
    status = _text(response.get("status")) or "UNKNOWN"
    if status.upper() != "OK":
        return {
            "status": "error",
            "message": _text(response.get("error") or response.get("message") or status),
            "service_id": VWORLD_PARCEL_SERVICE_ID,
            "doc_url": VWORLD_DOC_URL,
        }
    result = _mapping(response.get("result", {}))
    collection = _mapping(result.get("featureCollection", {}))
    features = collection.get("features", [])
    if not isinstance(features, Sequence) or not features:
        return {
            "status": "no_features",
            "message": "해당 PNU의 연속지적도 feature를 찾지 못했습니다",
            "service_id": VWORLD_PARCEL_SERVICE_ID,
            "doc_url": VWORLD_DOC_URL,
        }

    first = _mapping(features[0])
    geometry = _mapping(first.get("geometry", {}))
    properties = _mapping(first.get("properties", {}))
    exterior_ring = _first_exterior_ring(geometry)
    coordinate_count = sum(1 for _ in _iter_points(exterior_ring))
    centroid = _centroid(exterior_ring)
    area_m2 = _area_m2(exterior_ring)
    return {
        "status": "ok",
        "message": "VWorld 연속지적도 feature를 조회했습니다",
        "service_id": VWORLD_PARCEL_SERVICE_ID,
        "doc_url": VWORLD_DOC_URL,
        "geometry_type": geometry.get("type") or "",
        "coordinate_count": coordinate_count,
        "bbox": _bbox(exterior_ring),
        "centroid": centroid,
        "area_m2": area_m2,
        "exterior_ring": exterior_ring,
        "properties": {
            key: value
            for key, value in properties.items()
            if key.lower() in {"pnu", "jibun", "addr", "bonbun", "bubun", "jiga", "gosi_year", "gosi_month"}
        },
    }


def _vworld_skipped_result(reason: str) -> dict[str, object]:
    return {
        "status": "skipped",
        "message": f"VWorld 연속지적도 조회를 수행하지 않았습니다: {reason}",
        "service_id": VWORLD_PARCEL_SERVICE_ID,
        "doc_url": VWORLD_DOC_URL,
        "geometry_type": "",
        "coordinate_count": 0,
        "bbox": [],
        "centroid": [],
        "area_m2": None,
        "exterior_ring": [],
        "properties": {},
    }


def _vworld_search_skipped_result(reason: str) -> dict[str, object]:
    return {
        "status": "skipped",
        "message": f"VWorld 주소 검색을 수행하지 않았습니다: {reason}",
        "query": "",
        "pnu": "",
        "parcel": "",
        "point": [],
    }


def _planning_overlays_not_run(reason: str) -> list[dict[str, object]]:
    return [
        {
            "kind": str(config["kind"]),
            "layer_id": str(config["layer_id"]),
            "status": "skipped",
            "label": "",
            "feature_count": 0,
            "message": reason,
            "automation": str(config["automation"]),
        }
        for config in PLANNING_LAYER_CONFIGS
    ]


def _fetch_vworld_point_layer(
    *,
    kind: str,
    layer_id: str,
    label_field: str,
    automation: str,
    lon: float,
    lat: float,
    api_key: str,
    timeout: float,
) -> dict[str, object]:
    params = {
        "service": "data",
        "version": "2.0",
        "request": "getfeature",
        "format": "json",
        "size": "10",
        "page": "1",
        "geometry": "false",
        "attribute": "true",
        "crs": "EPSG:4326",
        "data": layer_id,
        "key": api_key,
        "geomfilter": f"point({lon} {lat})",
    }
    url = f"{VWORLD_DATA_API_URL}?{urlencode(params)}"
    try:
        with urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # pragma: no cover - network failures are environment-specific.
        return {
            "kind": kind,
            "layer_id": layer_id,
            "status": "error",
            "label": "",
            "feature_count": 0,
            "message": f"조회 실패: {exc}",
            "automation": automation,
        }
    response = _mapping(payload.get("response", {}))
    if str(response.get("status", "")).upper() != "OK":
        message = str(response.get("status") or _mapping(response.get("error", {})).get("text") or "결과 없음")
        return {
            "kind": kind,
            "layer_id": layer_id,
            "status": "no_feature" if message == "NOT_FOUND" else "error",
            "label": "",
            "feature_count": 0,
            "message": message,
            "automation": automation,
        }
    features = _mapping(response.get("result", {})).get("featureCollection", {})
    feature_list = _mapping(features).get("features", [])
    if not isinstance(feature_list, Sequence) or not feature_list:
        return {
            "kind": kind,
            "layer_id": layer_id,
            "status": "no_feature",
            "label": "",
            "feature_count": 0,
            "message": "결과 없음",
            "automation": automation,
        }
    labels: list[str] = []
    for feature in feature_list:
        properties = _mapping(_mapping(feature).get("properties", {}))
        label = str(properties.get(label_field) or properties.get("uname") or properties.get("name") or "")
        if label and label not in labels:
            labels.append(label)
    return {
        "kind": kind,
        "layer_id": layer_id,
        "status": "ok",
        "label": ", ".join(labels),
        "feature_count": len(feature_list),
        "message": "overlay 조회 완료",
        "automation": automation,
    }


def _build_envelope_summary(vworld: Mapping[str, object]) -> dict[str, object]:
    area_m2 = _number(vworld.get("area_m2"))
    bcr_limit_pct = 60.0
    far_limit_pct = 200.0
    height_limit_m = 20.0
    if area_m2 is None:
        return {
            "status": "대지면적 미산정",
            "parcel_area_m2": None,
            "bcr_limit_pct": bcr_limit_pct,
            "max_building_area_m2": None,
            "far_limit_pct": far_limit_pct,
            "max_gross_floor_area_m2": None,
            "height_limit_m": height_limit_m,
            "source": "VWorld 경계 필요",
        }
    return {
        "status": "실험용 후보",
        "parcel_area_m2": area_m2,
        "bcr_limit_pct": bcr_limit_pct,
        "max_building_area_m2": round(area_m2 * bcr_limit_pct / 100.0, 2),
        "far_limit_pct": far_limit_pct,
        "max_gross_floor_area_m2": round(area_m2 * far_limit_pct / 100.0, 2),
        "height_limit_m": height_limit_m,
        "source": "VWorld 연속지적도 면적 + 승인 전 MVP 임시 규칙",
    }


def _summarize_osm_payload(payload: object, *, query: str) -> dict[str, object]:
    if not isinstance(payload, Sequence) or not payload:
        return {
            "status": "no_result",
            "message": "OpenStreetMap에서 주소 위치를 찾지 못했습니다",
            "query": query,
            "lat": DEFAULT_MAP_CENTER[0],
            "lon": DEFAULT_MAP_CENTER[1],
            "display_name": "기본 지도 중심점",
            "source": OSM_NOMINATIM_URL,
        }
    first = _mapping(payload[0])
    lat = _number(first.get("lat")) or DEFAULT_MAP_CENTER[0]
    lon = _number(first.get("lon")) or DEFAULT_MAP_CENTER[1]
    return {
        "status": "ok",
        "message": "OpenStreetMap 지오코딩 위치를 찾았습니다",
        "query": query,
        "lat": lat,
        "lon": lon,
        "display_name": first.get("display_name") or "",
        "source": OSM_NOMINATIM_URL,
        "licence": first.get("licence") or "",
    }


def _osm_skipped_result(reason: str) -> dict[str, object]:
    return {
        "status": "skipped",
        "message": f"OpenStreetMap 지오코딩을 수행하지 않았습니다: {reason}",
        "query": "",
        "lat": DEFAULT_MAP_CENTER[0],
        "lon": DEFAULT_MAP_CENTER[1],
        "display_name": "기본 지도 중심점",
        "source": OSM_NOMINATIM_URL,
    }


def _first_exterior_ring(geometry: Mapping[str, Any]) -> list[list[float]]:
    geometry_type = str(geometry.get("type", ""))
    coordinates = geometry.get("coordinates", [])
    if geometry_type == "Polygon" and isinstance(coordinates, Sequence) and coordinates:
        return _clean_ring(coordinates[0])
    if geometry_type == "MultiPolygon" and isinstance(coordinates, Sequence) and coordinates:
        first_polygon = coordinates[0]
        if isinstance(first_polygon, Sequence) and first_polygon:
            return _clean_ring(first_polygon[0])
    return []


def _clean_ring(value: object) -> list[list[float]]:
    ring: list[list[float]] = []
    if not isinstance(value, Sequence):
        return ring
    for point in value:
        if isinstance(point, Sequence) and len(point) >= 2:
            x = _number(point[0])
            y = _number(point[1])
            if x is not None and y is not None:
                ring.append([x, y])
    return ring


def _iter_points(ring: Sequence[Sequence[float]]) -> Iterable[tuple[float, float]]:
    for point in ring:
        if len(point) >= 2:
            yield float(point[0]), float(point[1])


def _bbox(ring: Sequence[Sequence[float]]) -> list[float]:
    points = list(_iter_points(ring))
    if not points:
        return []
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def _centroid(ring: Sequence[Sequence[float]]) -> list[float]:
    points = list(_iter_points(ring))
    if not points:
        return []
    return [sum(point[0] for point in points) / len(points), sum(point[1] for point in points) / len(points)]


def _area_m2(ring: Sequence[Sequence[float]]) -> float | None:
    points = list(_iter_points(ring))
    if len(points) < 3:
        return None
    if all(abs(x) <= 180 and abs(y) <= 90 for x, y in points):
        return _lonlat_area_m2(points)
    area = 0.0
    for index, point in enumerate(points):
        next_point = points[(index + 1) % len(points)]
        area += point[0] * next_point[1] - next_point[0] * point[1]
    return round(abs(area) / 2.0, 2)


def _lonlat_area_m2(points: Sequence[tuple[float, float]]) -> float:
    mean_lat = math.radians(sum(point[1] for point in points) / len(points))
    projected = [
        (
            math.radians(lon) * EARTH_RADIUS_M * math.cos(mean_lat),
            math.radians(lat) * EARTH_RADIUS_M,
        )
        for lon, lat in points
    ]
    area = 0.0
    for index, point in enumerate(projected):
        next_point = projected[(index + 1) % len(projected)]
        area += point[0] * next_point[1] - next_point[0] * point[1]
    return round(abs(area) / 2.0, 2)


def _render_status(vworld: Mapping[str, object]) -> str:
    status = str(vworld.get("status", ""))
    class_name = {
        "ok": "status status-ok",
        "skipped": "status status-skipped",
        "no_features": "status status-skipped",
        "error": "status status-error",
    }.get(status, "status")
    return f"""<div class="{class_name}">
        <strong>{escape(_vworld_status_label(status))}</strong>
        <p>{_text(vworld.get("message"))}</p>
      </div>"""


def _geometry_caption(vworld: Mapping[str, object], osm: Mapping[str, object]) -> str:
    if vworld.get("status") == "ok":
        return "OpenStreetMap 배경지도 위에 VWorld 연속지적도 필지 경계를 polygon으로 표시했습니다."
    if osm.get("status") == "ok":
        return "VWorld 필지 경계는 아직 없지만, OpenStreetMap 지오코딩 위치를 지도 중심과 마커로 표시했습니다."
    return "OpenStreetMap 기본 중심점과 마커를 표시합니다. VWORLD_API_KEY가 있으면 필지 경계 polygon도 함께 표시됩니다."


def _fact(label: str, value: object) -> str:
    return f"""<div class="fact">
        <span>{escape(label)}</span>
        <strong>{_text(value)}</strong>
      </div>"""


def _render_layer_cards(layers: Sequence[Mapping[str, object]]) -> str:
    if not layers:
        return '<div class="layer-card"><strong>레이어 없음</strong><p>조회된 도시계획 레이어가 없습니다.</p></div>'
    return "\n".join(
        f"""<div class="layer-card">
        <strong>{_text(layer.get("kind"))}: {_text(_layer_label(layer))}</strong>
        <p>상태: {_text(_overlay_status_label(layer.get("status")))} · 레이어: {_text(layer.get("layer_id"))} · feature 수: {_text(layer.get("feature_count"))}</p>
        <p>{_text(layer.get("automation"))}</p>
      </div>"""
        for layer in layers
    )


def _render_manual_layer_cards(layers: Sequence[Mapping[str, object]]) -> str:
    if not layers:
        return '<div class="layer-card"><strong>추가 검토 없음</strong><p>별도 검토 항목이 없습니다.</p></div>'
    return "\n".join(
        f"""<div class="layer-card">
        <strong>{_text(layer.get("kind"))}: {_text(layer.get("status"))}</strong>
        <p>{_text(layer.get("summary"))}</p>
      </div>"""
        for layer in layers
    )


def _render_legal_fact_cards(facts: Sequence[Mapping[str, object]]) -> str:
    if not facts:
        return '<div class="layer-card"><strong>법적 사실 없음</strong><p>생성된 법적 사실 후보가 없습니다.</p></div>'
    return "\n".join(
        f"""<div class="layer-card">
        <strong>{_text(_legal_fact_label(fact))}</strong>
        <p>상태: {_text(_fact_status_label(fact.get("status")))} · 출처: {_text(fact.get("source"))}</p>
        <p>주어: {_text(fact.get("subject"))} · 대상: {_text(fact.get("object"))} · 값: {_text(fact.get("value"))}</p>
      </div>"""
        for fact in facts
    )


def _render_rule_candidate_cards(candidates: Sequence[Mapping[str, object]]) -> str:
    if not candidates:
        return '<div class="layer-card"><strong>규칙 후보 없음</strong><p>생성된 계산 규칙 후보가 없습니다.</p></div>'
    return "\n".join(
        f"""<div class="layer-card" data-rule-id="{escape(str(candidate.get("rule_id") or ""), quote=True)}">
        <strong>{_text(candidate.get("label"))}: {_text(_rule_status_label(candidate.get("status")))}</strong>
        <p>규칙 ID: {_text(candidate.get("rule_id"))} · 근거: {_text(candidate.get("source_ref"))}</p>
        <p class="rule-acquired">확보된 입력: {_text(_join_values(candidate.get("resolved_inputs")))}</p>
        <p class="rule-missing">남은 입력: {_text(_join_values(candidate.get("missing_inputs")))}</p>
      </div>"""
        for candidate in candidates
    )


def _render_legal_edge_cards(edges: Sequence[Mapping[str, object]]) -> str:
    if not edges:
        return '<div class="layer-card"><strong>관계 없음</strong><p>생성된 법 논리 관계가 없습니다.</p></div>'
    return "\n".join(
        f"""<div class="layer-card">
        <strong>{_text(_edge_relation_label(edge.get("relation")))}</strong>
        <p>{_text(edge.get("from"))} → {_text(edge.get("to"))}</p>
        <p>{_text(edge.get("explanation"))}</p>
      </div>"""
        for edge in edges
    )


def _render_reasoning_trace_cards(steps: Sequence[object]) -> str:
    if not steps:
        return '<div class="layer-card"><strong>추론 로그 없음</strong><p>생성된 추론 로그가 없습니다.</p></div>'
    return "\n".join(
        f"""<div class="layer-card">
        <strong>{index}단계</strong>
        <p>{_text(step)}</p>
      </div>"""
        for index, step in enumerate(steps, start=1)
    )


def _render_review_item_cards(items: Sequence[Mapping[str, object]]) -> str:
    if not items:
        return '<div class="layer-card"><strong>추가 사람 검토 없음</strong><p>현재 그래프에서 별도 검토 항목이 생성되지 않았습니다.</p></div>'
    return "\n".join(
        f"""<div class="layer-card">
        <strong>{_text(item.get("label"))}</strong>
        <p>규칙 ID: {_text(item.get("rule_id"))}</p>
        <p>확인 필요: {_text(item.get("reason"))}</p>
      </div>"""
        for item in items
    )


def _render_legal_reference_cards(references: Sequence[Mapping[str, object]]) -> str:
    if not references:
        return '<div class="layer-card"><strong>근거 조항 없음</strong><p>연결된 조항 후보가 없습니다.</p></div>'
    return "\n".join(
        f"""<div class="layer-card">
        <strong>{_text(reference.get("label"))}: {_text(reference.get("title"))}</strong>
        <p>{_text(reference.get("role"))}</p>
        <p>{_text(reference.get("url"))}</p>
      </div>"""
        for reference in references
    )


def _mapping(value: object) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _sequence_of_mappings(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    return [_mapping(item) for item in value if isinstance(item, Mapping)]


def _object_sequence(value: object) -> list[object]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    return list(value)


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (float, int, str)):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _text(value: object) -> str:
    if value is None:
        return ""
    return escape(str(value))


def _layer_label(layer: Mapping[str, object]) -> str:
    label = str(layer.get("label") or "")
    if label:
        return label
    return str(layer.get("message") or "")


def _overlay_display_value(overlays: Sequence[Mapping[str, object]], kind: str) -> str:
    for overlay in overlays:
        if overlay.get("kind") == kind:
            label = str(overlay.get("label") or "")
            if label:
                return label
            return _overlay_status_label(overlay.get("status")) or "미확인"
    return "미확인"


def _overlay_status_label(value: object) -> str:
    return {
        "ok": "적용",
        "skipped": "미실행",
        "no_feature": "해당 없음",
        "error": "조회 오류",
    }.get(str(value), str(value or ""))


def _fact_status_label(value: object) -> str:
    return {
        "confirmed": "확인됨",
        "missing": "누락",
        "review_needed": "검토 필요",
    }.get(str(value), str(value or ""))


def _rule_status_label(value: object) -> str:
    return {
        "candidate_applicable": "적용 후보",
        "requires_zoning": "용도지역 필요",
        "requires_ordinance_rule": "조례 규칙 필요",
        "review_not_found": "자료 없음 또는 재확인",
        "requires_official_road_data": "공식 도로자료 필요",
        "requires_official_building_line_data": "공식 건축선 자료 필요",
    }.get(str(value), str(value or ""))


def _edge_relation_label(value: object) -> str:
    return {
        "triggers": "검토 촉발",
        "may_override": "우선 검토 가능",
        "requires_input": "입력자료 필요",
    }.get(str(value), str(value or ""))


def _legal_fact_label(fact: Mapping[str, object]) -> str:
    predicate = str(fact.get("predicate") or "")
    return {
        "parcel_exists": "필지 존재",
        "located_in": "행정구역 소속",
        "parcel_area_m2": "대지면적",
        "has_zoning": "용도지역 적용",
        "has_overlay_zone": "용도구역 적용",
        "district_unit_plan_status": "지구단위계획 상태",
    }.get(predicate, predicate)


def _join_values(value: object) -> str:
    values = [str(item) for item in _object_sequence(value) if str(item)]
    if not values:
        return "없음"
    return ", ".join(values)


def _vworld_status_label(value: object) -> str:
    return {
        "ok": "조회 완료",
        "skipped": "조회 보류",
        "no_features": "경계 없음",
        "error": "조회 실패",
    }.get(str(value), str(value or ""))


def _vworld_search_status_label(value: object) -> str:
    return {
        "ok": "PNU 후보 확인",
        "skipped": "검색 미실행",
        "no_result": "검색 결과 없음",
        "error": "검색 실패",
    }.get(str(value), str(value or ""))


def _osm_status_label(value: object) -> str:
    return {
        "ok": "위치 조회 완료",
        "skipped": "위치 조회 보류",
        "no_result": "위치 결과 없음",
        "error": "위치 조회 실패",
    }.get(str(value), str(value or ""))


def _area_label(value: object) -> str:
    number = _number(value)
    if number is None:
        return "미산정"
    return f"{number:,.2f} ㎡"


def _percent_label(value: object) -> str:
    number = _number(value)
    if number is None:
        return ""
    return f"{number:g}%"


def _meter_label(value: object) -> str:
    number = _number(value)
    if number is None:
        return ""
    return f"{number:g} m"


def _point_label(value: object) -> str:
    if not isinstance(value, Sequence) or len(value) < 2:
        return "미산정"
    x = _number(value[0])
    y = _number(value[1])
    if x is None or y is None:
        return "미산정"
    return f"{x:.3f}, {y:.3f}"


def _map_center_label(vworld: Mapping[str, object], osm: Mapping[str, object]) -> str:
    center = _vworld_center(vworld)
    if center is not None:
        return f"{center[0]:.6f}, {center[1]:.6f}"
    lat = _number(osm.get("lat"))
    lon = _number(osm.get("lon"))
    if lat is None or lon is None:
        return "미산정"
    return f"{lat:.6f}, {lon:.6f}"


def _map_payload(
    parcel: Mapping[str, object],
    vworld: Mapping[str, object],
    osm: Mapping[str, object],
) -> dict[str, object]:
    center = _vworld_center(vworld) or [
        _number(osm.get("lat")) or DEFAULT_MAP_CENTER[0],
        _number(osm.get("lon")) or DEFAULT_MAP_CENTER[1],
    ]
    polygon = _leaflet_polygon(vworld.get("exterior_ring"))
    return {
        "center": center,
        "zoom": 18,
        "address": str(parcel.get("lot_address") or parcel.get("pnu") or ""),
        "markerNote": "VWorld 필지 중심" if vworld.get("status") == "ok" else _osm_status_label(osm.get("status")),
        "polygon": polygon,
    }


def _legal_3d_payload(report: Mapping[str, object]) -> dict[str, object]:
    parcel = _mapping(report.get("parcel", {}))
    vworld = _mapping(report.get("vworld", {}))
    envelope = _mapping(report.get("envelope", {}))
    overlays = _sequence_of_mappings(report.get("planning_overlays", []))
    graph = _mapping(report.get("legal_fact_graph", {}))
    review_items = _sequence_of_mappings(graph.get("review_items", []))
    height_limit = _number(envelope.get("height_limit_m")) or 20.0
    return {
        "pnu": parcel.get("pnu") or "",
        "address": parcel.get("lot_address") or "",
        "zoning": _overlay_display_value(overlays, "용도지역"),
        "overlayZone": _overlay_display_value(overlays, "용도구역"),
        "districtPlan": _overlay_display_value(overlays, "지구단위계획구역"),
        "parcelAreaM2": _number(envelope.get("parcel_area_m2")),
        "maxBuildingAreaM2": _number(envelope.get("max_building_area_m2")),
        "maxGrossFloorAreaM2": _number(envelope.get("max_gross_floor_area_m2")),
        "maxHeightM": height_limit,
        "envelopeStatus": envelope.get("status") or "",
        "polygonMeters": _local_polygon_meters(vworld.get("exterior_ring")),
        "reviewItems": review_items,
        "ruleCandidates": _sequence_of_mappings(graph.get("rule_candidates", [])),
    }


def _cesium_legal_payload(report: Mapping[str, object]) -> dict[str, object]:
    parcel = _mapping(report.get("parcel", {}))
    vworld = _mapping(report.get("vworld", {}))
    envelope = _mapping(report.get("envelope", {}))
    planning_overlays = _sequence_of_mappings(report.get("planning_overlays", []))
    center = _vworld_center(vworld)
    if center is None:
        osm = _mapping(report.get("osm", {}))
        center = [
            _number(osm.get("lat")) or DEFAULT_MAP_CENTER[0],
            _number(osm.get("lon")) or DEFAULT_MAP_CENTER[1],
        ]
    center_lat, center_lon = center
    height_limit = _number(envelope.get("height_limit_m")) or 20.0
    polygon_degrees = _cesium_polygon_degrees(vworld.get("exterior_ring"), center_lat=center_lat, center_lon=center_lon)
    return {
        "pnu": parcel.get("pnu") or "",
        "address": parcel.get("lot_address") or "",
        "centerLat": center_lat,
        "centerLon": center_lon,
        "zoning": _overlay_display_value(planning_overlays, "용도지역"),
        "parcelAreaM2": _number(vworld.get("area_m2")),
        "maxHeightM": height_limit,
        "polygonDegrees": polygon_degrees,
    }


def _cesium_polygon_degrees(
    ring_value: object,
    *,
    center_lat: float,
    center_lon: float,
) -> list[float]:
    ring = _clean_ring(ring_value)
    points = list(_iter_points(ring))
    if len(points) >= 3 and all(abs(lon) <= 180 and abs(lat) <= 90 for lon, lat in points):
        if points[0] == points[-1]:
            points = points[:-1]
        return [coordinate for lon, lat in points for coordinate in (lon, lat)]
    delta = 0.00018
    return [
        center_lon - delta,
        center_lat - delta,
        center_lon + delta,
        center_lat - delta,
        center_lon + delta,
        center_lat + delta,
        center_lon - delta,
        center_lat + delta,
    ]


def _vworld_center(vworld: Mapping[str, object]) -> list[float] | None:
    centroid = vworld.get("centroid")
    if not isinstance(centroid, Sequence) or len(centroid) < 2:
        return None
    lon = _number(centroid[0])
    lat = _number(centroid[1])
    if lat is None or lon is None:
        return None
    if abs(lon) > 180 or abs(lat) > 90:
        return None
    return [lat, lon]


def _leaflet_polygon(ring_value: object) -> list[list[float]]:
    ring = _clean_ring(ring_value)
    if len(ring) < 3:
        return []
    if not all(abs(x) <= 180 and abs(y) <= 90 for x, y in _iter_points(ring)):
        return []
    return [[y, x] for x, y in _iter_points(ring)]


def _local_polygon_meters(ring_value: object) -> list[list[float]]:
    ring = _clean_ring(ring_value)
    points = list(_iter_points(ring))
    if len(points) < 3 or not all(abs(lon) <= 180 and abs(lat) <= 90 for lon, lat in points):
        return []
    center_lon = sum(lon for lon, _ in points) / len(points)
    center_lat = sum(lat for _, lat in points) / len(points)
    mean_lat = math.radians(center_lat)
    local_points = [
        [
            round(math.radians(lon - center_lon) * EARTH_RADIUS_M * math.cos(mean_lat), 3),
            round(math.radians(lat - center_lat) * EARTH_RADIUS_M, 3),
        ]
        for lon, lat in points
    ]
    if local_points[0] != local_points[-1]:
        local_points.append(local_points[0])
    return local_points


def _json_for_script(value: Mapping[str, object]) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def _property_value(vworld: Mapping[str, object], key: str) -> object:
    properties = _mapping(vworld.get("properties", {}))
    return properties.get(key, "")


def _jiga_label(value: object) -> str:
    number = _number(value)
    if number is None:
        return ""
    return f"{number:,.0f} 원/㎡"


if __name__ == "__main__":
    raise SystemExit(main())
