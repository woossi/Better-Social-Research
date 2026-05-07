"""Legal fact graph builder for the legal-spatial MVP.

This layer does not make permit decisions. It translates spatial lookup results
into legal fact candidates, applicable-source candidates, and explicit
human-review blockers.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


LEGAL_REFERENCES = [
    {
        "ref_id": "nlua.article_76",
        "label": "국토계획법 제76조",
        "title": "용도지역 및 용도지구에서의 건축물의 건축 제한 등",
        "role": "용도지역·용도지구가 건축 제한 검토를 촉발하는 상위법 근거",
        "url": "https://law.go.kr/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1023944969",
    },
    {
        "ref_id": "nlua.article_52_54",
        "label": "국토계획법 제52조·제54조",
        "title": "지구단위계획 내용 및 지구단위계획구역 안의 건축",
        "role": "지구단위계획이 있으면 용도·건폐율·용적률·높이 특례를 우선 검토하는 근거",
        "url": "https://www.law.go.kr/LSW/expcInfoP.do?expcSeq=336041",
    },
    {
        "ref_id": "building_act.article_44",
        "label": "건축법 제44조",
        "title": "대지와 도로의 관계",
        "role": "접도 및 도로폭 검토 필요성을 만드는 근거",
        "url": "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?ancYnChk=&chrClsCd=&lsJoLnkSeq=1026845517",
    },
    {
        "ref_id": "building_act.article_46",
        "label": "건축법 제46조",
        "title": "건축선의 지정",
        "role": "건축선·후퇴선 geometry 검토 필요성을 만드는 근거",
        "url": "https://www.law.go.kr/LSW/flDownload.do?bylClsCd=200201&flNm=%5B%EB%B3%84%ED%91%9C+1%5D+%ED%95%9C%EA%B5%AD%EA%B1%B4%EC%B6%95%EA%B7%9C%EC%A0%95&flSeq=139972513",
    },
]


def build_legal_fact_graph(report: Mapping[str, object]) -> dict[str, object]:
    """Build legal facts and rule candidates from a real parcel report."""

    parcel = _mapping(report.get("parcel", {}))
    vworld = _mapping(report.get("vworld", {}))
    overlays = _sequence_of_mappings(report.get("planning_overlays", []))
    pnu = str(parcel.get("pnu") or "")
    facts = _parcel_facts(pnu, parcel, vworld) + _overlay_facts(pnu, overlays)
    edges = _edges_from_facts(facts)
    rule_candidates = _rule_candidates(overlays)
    review_items = _review_items(rule_candidates)
    return {
        "schema_version": "legal_fact_graph.v0.1",
        "subject_pnu": pnu,
        "facts": facts,
        "edges": edges,
        "legal_references": LEGAL_REFERENCES,
        "rule_candidates": rule_candidates,
        "review_items": review_items,
        "reasoning_trace": _reasoning_trace(parcel, overlays, rule_candidates),
        "decision_policy": "검토 후보만 생성합니다. 수치 계산은 승인된 조례·지구단위계획 규칙이 있을 때만 확정합니다.",
    }


def _parcel_facts(pnu: str, parcel: Mapping[str, Any], vworld: Mapping[str, Any]) -> list[dict[str, object]]:
    facts = [
        {
            "fact_id": f"parcel:{pnu}",
            "predicate": "parcel_exists",
            "subject": pnu,
            "object": pnu,
            "value": True,
            "status": "confirmed",
            "source": "VWorld 연속지적도" if vworld.get("status") == "ok" else "PNU 입력값",
        },
        {
            "fact_id": f"jurisdiction:{pnu}",
            "predicate": "located_in",
            "subject": pnu,
            "object": parcel.get("legal_dong_name") or "",
            "value": parcel.get("legal_dong_code") or "",
            "status": "confirmed" if parcel.get("legal_dong_name") else "missing",
            "source": "resource 행정구역 마스터",
        },
    ]
    area = vworld.get("area_m2")
    if isinstance(area, (float, int)) and not isinstance(area, bool):
        facts.append(
            {
                "fact_id": f"area:{pnu}",
                "predicate": "parcel_area_m2",
                "subject": pnu,
                "object": "대지면적",
                "value": float(area),
                "status": "confirmed",
                "source": "VWorld 연속지적도 geometry",
            }
        )
    else:
        facts.append(
            {
                "fact_id": f"area:{pnu}",
                "predicate": "parcel_area_m2",
                "subject": pnu,
                "object": "대지면적",
                "value": None,
                "status": "missing",
                "source": "VWorld 연속지적도 geometry",
            }
        )
    return facts


def _overlay_facts(pnu: str, overlays: Sequence[Mapping[str, Any]]) -> list[dict[str, object]]:
    facts: list[dict[str, object]] = []
    for overlay in overlays:
        kind = str(overlay.get("kind") or "")
        status = str(overlay.get("status") or "")
        label = str(overlay.get("label") or "")
        if kind == "용도지역":
            facts.append(_overlay_fact(pnu, "has_zoning", kind, label, status, overlay))
        elif kind == "용도구역":
            facts.append(_overlay_fact(pnu, "has_overlay_zone", kind, label, status, overlay))
        elif kind == "지구단위계획구역":
            value = label if status == "ok" else status
            facts.append(_overlay_fact(pnu, "district_unit_plan_status", kind, value, status, overlay))
    return facts


def _overlay_fact(
    pnu: str,
    predicate: str,
    kind: str,
    value: str,
    status: str,
    overlay: Mapping[str, Any],
) -> dict[str, object]:
    return {
        "fact_id": f"{predicate}:{pnu}",
        "predicate": predicate,
        "subject": pnu,
        "object": kind,
        "value": value,
        "status": "confirmed" if status == "ok" else "review_needed",
        "source": f"VWorld {overlay.get('layer_id') or ''}",
    }


def _edges_from_facts(facts: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    edges: list[dict[str, object]] = []
    parcel_fact_id = _fact_id_for_predicate(facts, "parcel_exists") or "parcel"
    for fact in facts:
        predicate = fact.get("predicate")
        if predicate == "has_zoning":
            edges.append(
                {
                    "from": fact.get("fact_id"),
                    "to": "nlua.article_76",
                    "relation": "triggers",
                    "explanation": "용도지역 사실은 국토계획법 제76조 계열의 건축 제한 검토를 촉발합니다.",
                }
            )
        elif predicate == "district_unit_plan_status":
            edges.append(
                {
                    "from": fact.get("fact_id"),
                    "to": "nlua.article_52_54",
                    "relation": "may_override",
                    "explanation": "지구단위계획이 확인되면 일반 용도지역 규칙보다 우선 검토합니다.",
                }
            )
    edges.extend(
        [
            {
                "from": parcel_fact_id,
                "to": "building_act.article_44",
                "relation": "requires_input",
                "explanation": "접도와 도로폭 데이터가 있어야 대지와 도로의 관계를 검토할 수 있습니다.",
            },
            {
                "from": parcel_fact_id,
                "to": "building_act.article_46",
                "relation": "requires_input",
                "explanation": "도로경계 또는 지정 건축선 geometry가 있어야 건축선 후퇴를 검토할 수 있습니다.",
            },
        ]
    )
    return edges


def _fact_id_for_predicate(facts: Sequence[Mapping[str, object]], predicate: str) -> str:
    for fact in facts:
        if fact.get("predicate") == predicate:
            return str(fact.get("fact_id") or "")
    return ""


def _rule_candidates(overlays: Sequence[Mapping[str, Any]]) -> list[dict[str, object]]:
    zoning = _overlay_value(overlays, "용도지역")
    district_plan = _overlay_by_kind(overlays, "지구단위계획구역")
    district_status = str(district_plan.get("status") or "missing") if district_plan else "missing"
    zoning_input = [f"용도지역: {zoning}"] if zoning else []
    return [
        {
            "rule_id": "zoning_building_restriction",
            "label": "용도지역별 건축 제한",
            "status": "candidate_applicable" if zoning else "requires_zoning",
            "source_ref": "nlua.article_76",
            "inputs": {"zoning": zoning},
            "resolved_inputs": zoning_input,
            "missing_inputs": ["건축물 용도", "시행령/조례상 허용용도 표"],
        },
        {
            "rule_id": "bcr_limit",
            "label": "건폐율 상한",
            "status": "requires_ordinance_rule",
            "source_ref": "nlua.article_76",
            "inputs": {"zoning": zoning},
            "resolved_inputs": zoning_input,
            "missing_inputs": ["서울시 도시계획조례의 해당 용도지역 건폐율 수치", "지구단위계획 특례 여부"],
        },
        {
            "rule_id": "far_limit",
            "label": "용적률 상한",
            "status": "requires_ordinance_rule",
            "source_ref": "nlua.article_76",
            "inputs": {"zoning": zoning},
            "resolved_inputs": zoning_input,
            "missing_inputs": ["서울시 도시계획조례의 해당 용도지역 용적률 수치", "상한/허용/기준 용적률 구분"],
        },
        {
            "rule_id": "district_unit_plan",
            "label": "지구단위계획 특례",
            "status": "candidate_applicable" if district_status == "ok" else "review_not_found",
            "source_ref": "nlua.article_52_54",
            "inputs": {"vworld_layer_status": district_status},
            "resolved_inputs": [f"VWorld 지구단위계획구역 레이어 상태: {district_status}"],
            "missing_inputs": ["구역 geometry", "결정조서", "시행지침"] if district_status != "ok" else ["결정조서", "시행지침"],
        },
        {
            "rule_id": "road_contact",
            "label": "대지와 도로의 관계",
            "status": "requires_official_road_data",
            "source_ref": "building_act.article_44",
            "inputs": {},
            "resolved_inputs": ["OSM 참고 도로 중심선 API 연결"],
            "missing_inputs": ["공식 도로경계", "도로폭", "접도 길이"],
        },
        {
            "rule_id": "building_line",
            "label": "건축선 및 후퇴선",
            "status": "requires_official_building_line_data",
            "source_ref": "building_act.article_46",
            "inputs": {},
            "resolved_inputs": ["도로 중심선 참고자료 API 연결"],
            "missing_inputs": ["건축선 geometry", "도로경계선", "지구단위계획 건축한계선"],
        },
    ]


def _review_items(rule_candidates: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    return [
        {
            "rule_id": candidate.get("rule_id"),
            "label": candidate.get("label"),
            "reason": ", ".join(str(item) for item in _object_sequence(candidate.get("missing_inputs", [])) if item),
        }
        for candidate in rule_candidates
        if str(candidate.get("status", "")).startswith("requires_") or candidate.get("status") == "review_not_found"
    ]


def _reasoning_trace(
    parcel: Mapping[str, Any],
    overlays: Sequence[Mapping[str, Any]],
    rule_candidates: Sequence[Mapping[str, object]],
) -> list[str]:
    zoning = _overlay_value(overlays, "용도지역") or "미확인"
    district_plan = _overlay_by_kind(overlays, "지구단위계획구역")
    district_status = district_plan.get("status") if district_plan else "missing"
    blocking = sum(1 for candidate in rule_candidates if str(candidate.get("status", "")).startswith("requires_"))
    return [
        f"필지 {parcel.get('pnu') or ''}를 법 논리의 주어로 설정했습니다.",
        f"VWorld overlay에서 용도지역 '{zoning}'을 법적 사실 후보로 등록했습니다.",
        "용도지역 사실은 국토계획법 제76조 계열의 건축 제한 검토를 촉발합니다.",
        f"지구단위계획구역 레이어 상태는 '{district_status}'입니다. 확인되지 않으면 특례 없음으로 확정하지 않고 검토 필요로 둡니다.",
        f"조례 수치, 공식 도로폭, 건축선 geometry 등 {blocking}개 범주는 자동 확정하지 않았습니다.",
    ]


def _overlay_by_kind(overlays: Sequence[Mapping[str, Any]], kind: str) -> Mapping[str, Any]:
    for overlay in overlays:
        if overlay.get("kind") == kind:
            return overlay
    return {}


def _overlay_value(overlays: Sequence[Mapping[str, Any]], kind: str) -> str:
    overlay = _overlay_by_kind(overlays, kind)
    if overlay.get("status") == "ok":
        return str(overlay.get("label") or "")
    return ""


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
