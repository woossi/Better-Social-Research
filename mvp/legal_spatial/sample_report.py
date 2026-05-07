"""Tiny JSON sample report for the legal-spatial MVP rule engine."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from typing import Any

from .models import ArticleRef, BuildingConstraint, MassScenario, Parcel, RuleType, ValidationResult
from .rules import evaluate_constraints


def build_sample_report() -> dict[str, object]:
    """Build a JSON-serializable sample review report."""

    article = ArticleRef(
        article_id="seoul_ord.sample_development_limits",
        title="서울시 조례 개발행위 제한 샘플",
        source_path="sample_sources/seoul_ordinance_development_limits.md",
        official_url="https://www.law.go.kr/",
    )
    parcel = Parcel(
        pnu="1168010100100010000",
        area_m2=500.0,
        admin_code="11680",
        reference_date="2026-05-08",
    )
    scenario = MassScenario(
        mass_id="sample_mass_001",
        parcel_pnu=parcel.pnu,
        building_area_m2=290.0,
        gross_floor_area_m2=990.0,
        height_m=18.0,
        parking_spaces=8,
    )
    constraints = [
        BuildingConstraint(
            rule_id="sample_bcr_max",
            rule_type=RuleType.BCR,
            source_article=article,
            limit_value=60.0,
            unit="%",
            formula="building_area_m2 / parcel.area_m2 * 100 <= 60",
        ),
        BuildingConstraint(
            rule_id="sample_far_max",
            rule_type=RuleType.FAR,
            source_article=article,
            limit_value=200.0,
            unit="%",
            formula="gross_floor_area_m2 / parcel.area_m2 * 100 <= 200",
        ),
        BuildingConstraint(
            rule_id="sample_height_max",
            rule_type=RuleType.HEIGHT,
            source_article=article,
            limit_value=20.0,
            unit="m",
            formula="height_m <= 20",
        ),
        BuildingConstraint(
            rule_id="sample_parking_min",
            rule_type=RuleType.PARKING,
            source_article=article,
            limit_value=9.0,
            unit="대",
            formula="parking_spaces >= 9",
        ),
        BuildingConstraint(
            rule_id="sample_setback_review",
            rule_type=RuleType.SETBACK,
            source_article=article,
            requires_human_review=True,
            uncertainty_reason="이 MVP에서는 이격거리 기하 계산을 아직 자동화하지 않았습니다",
        ),
    ]

    results = evaluate_constraints(parcel, scenario, constraints)
    return {
        "notice": (
            "이 MVP 리포트는 인허가 판단이나 확정적 법률 판단이 아닙니다. "
            "근거 조문, 계산 로그, 사람 검토 필요 항목을 함께 보여주는 검토 후보입니다."
        ),
        "parcel": {
            "pnu": parcel.pnu,
            "area_m2": parcel.area_m2,
            "admin_code": parcel.admin_code,
            "reference_date": parcel.reference_date,
        },
        "scenario": {
            "mass_id": scenario.mass_id,
            "building_area_m2": scenario.building_area_m2,
            "gross_floor_area_m2": scenario.gross_floor_area_m2,
            "height_m": scenario.height_m,
            "parking_spaces": scenario.parking_spaces,
        },
        "results": [_result_to_dict(result) for result in results],
        "summary": _summary(results),
    }


def main(argv: list[str] | None = None) -> int:
    """Print the sample report as pretty JSON."""

    parser = argparse.ArgumentParser(
        prog="legal_spatial",
        description="법령-공간 자동검토 MVP 샘플 리포트를 JSON으로 출력합니다.",
    )
    parser.parse_args(argv)
    print(json.dumps(build_sample_report(), ensure_ascii=False, indent=2))
    return 0


def _result_to_dict(result: ValidationResult) -> dict[str, Any]:
    return {
        "rule_id": result.rule_id,
        "status": result.status.value,
        "measured_value": round(result.measured_value, 2),
        "limit_value": round(result.limit_value, 2),
        "unit": result.unit,
        "calculation_log": result.calculation_log,
        "evidence_article_id": result.evidence_article_id,
        "human_review_required": result.human_review_required,
        "message": result.message,
    }


def _summary(results: Sequence[ValidationResult]) -> dict[str, int]:
    return {
        "pass": sum(1 for result in results if result.status.value == "PASS"),
        "fail": sum(1 for result in results if result.status.value == "FAIL"),
        "review_needed": sum(1 for result in results if result.status.value == "REVIEW_NEEDED"),
        "blocking": sum(1 for result in results if result.is_blocking),
    }
