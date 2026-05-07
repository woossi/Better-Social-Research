"""Approved-rule validation engine for the legal-spatial MVP.

This module evaluates already-approved numeric constraints only. Rules that
need geometry, use interpretation, or human judgment are returned as review
candidates instead of being guessed.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from .models import (
    BuildingConstraint,
    MassScenario,
    Parcel,
    RuleType,
    ValidationResult,
    ValidationStatus,
)


_FIELD_LABELS = {
    "building_area_m2": "건축면적",
    "gross_floor_area_m2": "연면적",
    "height_m": "건축물 높이",
    "parking_spaces": "주차대수",
    "parcel.area_m2": "대지면적",
}


class RuleInputError(ValueError):
    """Raised when a rule cannot be evaluated from the supplied values."""


def evaluate_constraint(
    parcel: Parcel,
    scenario: MassScenario,
    constraint: BuildingConstraint,
) -> ValidationResult:
    """Evaluate one approved constraint against a parcel and massing scenario."""

    if scenario.parcel_pnu != parcel.pnu:
        raise RuleInputError(
            f"scenario.parcel_pnu ({scenario.parcel_pnu}) must match parcel.pnu ({parcel.pnu})"
        )

    if constraint.requires_human_review:
        return _review_result(
            constraint,
            _human_review_message(constraint),
        )

    if constraint.rule_type is RuleType.BCR:
        return _evaluate_ratio_rule(
            parcel=parcel,
            numerator=_required_number(scenario.building_area_m2, "scenario.building_area_m2"),
            numerator_label="building_area_m2",
            constraint=constraint,
        )
    if constraint.rule_type is RuleType.FAR:
        return _evaluate_ratio_rule(
            parcel=parcel,
            numerator=_required_number(scenario.gross_floor_area_m2, "scenario.gross_floor_area_m2"),
            numerator_label="gross_floor_area_m2",
            constraint=constraint,
        )
    if constraint.rule_type is RuleType.HEIGHT:
        return _evaluate_maximum_rule(
            measured=_required_number(scenario.height_m, "scenario.height_m"),
            measured_label="height_m",
            limit=_required_number(constraint.limit_value, "constraint.limit_value"),
            constraint=constraint,
            unit=constraint.unit or "m",
        )
    if constraint.rule_type is RuleType.PARKING:
        return _evaluate_minimum_rule(
            measured=_required_number(scenario.parking_spaces, "scenario.parking_spaces"),
            measured_label="parking_spaces",
            limit=_required_number(constraint.limit_value, "constraint.limit_value"),
            constraint=constraint,
            unit=constraint.unit or "spaces",
        )
    if constraint.rule_type in {RuleType.SETBACK, RuleType.USE, RuleType.REVIEW_ONLY}:
        return _review_result(
            constraint,
            f"{_rule_type_label(constraint.rule_type)} 규칙은 사람 검토가 필요합니다. "
            "기하 조건 또는 용도 판단은 아직 자동화하지 않았습니다.",
        )

    return _review_result(
        constraint,
        f"{_rule_type_label(constraint.rule_type)} 규칙은 현재 MVP 규칙엔진에서 자동 검토하지 않습니다.",
    )


def evaluate_constraints(
    parcel: Parcel,
    scenario: MassScenario,
    constraints: Iterable[BuildingConstraint],
) -> list[ValidationResult]:
    """Evaluate constraints in the supplied order."""

    return [evaluate_constraint(parcel, scenario, constraint) for constraint in constraints]


def _required_number(value: float | int | None, field_name: str) -> float:
    if value is None:
        raise RuleInputError(f"{field_name} is required for rule evaluation")
    number = float(value)
    if not math.isfinite(number):
        raise RuleInputError(f"{field_name} must be a finite number")
    return number


def _evaluate_ratio_rule(
    parcel: Parcel,
    numerator: float,
    numerator_label: str,
    constraint: BuildingConstraint,
) -> ValidationResult:
    area = _required_number(parcel.area_m2, "parcel.area_m2")
    if area == 0:
        raise RuleInputError("parcel.area_m2 must be greater than 0 for ratio rule evaluation")
    limit = _required_number(constraint.limit_value, "constraint.limit_value")
    measured = numerator / area * 100
    passed = measured <= limit
    operator = "<=" if passed else ">"
    return ValidationResult(
        rule_id=constraint.rule_id,
        status=ValidationStatus.PASS if passed else ValidationStatus.FAIL,
        measured_value=measured,
        limit_value=limit,
        unit=constraint.unit or "%",
        calculation_log=(
            f"{_field_label(numerator_label)} / {_field_label('parcel.area_m2')} * 100 = "
            f"{measured:.2f}% {operator} {limit:.2f}%"
        ),
        evidence_article_id=constraint.source_article.article_id,
        human_review_required=False,
        message=_status_message(passed, constraint),
    )


def _evaluate_maximum_rule(
    measured: float,
    measured_label: str,
    limit: float,
    constraint: BuildingConstraint,
    unit: str,
) -> ValidationResult:
    passed = measured <= limit
    operator = "<=" if passed else ">"
    return ValidationResult(
        rule_id=constraint.rule_id,
        status=ValidationStatus.PASS if passed else ValidationStatus.FAIL,
        measured_value=measured,
        limit_value=limit,
        unit=unit,
        calculation_log=f"{_field_label(measured_label)} = {measured:.2f}{unit} {operator} {limit:.2f}{unit}",
        evidence_article_id=constraint.source_article.article_id,
        human_review_required=False,
        message=_status_message(passed, constraint),
    )


def _evaluate_minimum_rule(
    measured: float,
    measured_label: str,
    limit: float,
    constraint: BuildingConstraint,
    unit: str,
) -> ValidationResult:
    passed = measured >= limit
    operator = ">=" if passed else "<"
    return ValidationResult(
        rule_id=constraint.rule_id,
        status=ValidationStatus.PASS if passed else ValidationStatus.FAIL,
        measured_value=measured,
        limit_value=limit,
        unit=unit,
        calculation_log=f"{_field_label(measured_label)} = {measured:.2f} {unit} {operator} {limit:.2f} {unit}",
        evidence_article_id=constraint.source_article.article_id,
        human_review_required=False,
        message=_status_message(passed, constraint),
    )


def _review_result(constraint: BuildingConstraint, message: str) -> ValidationResult:
    return ValidationResult(
        rule_id=constraint.rule_id,
        status=ValidationStatus.REVIEW_NEEDED,
        measured_value=0.0,
        limit_value=constraint.limit_value or 0.0,
        unit=constraint.unit or "검토",
        calculation_log=message,
        evidence_article_id=constraint.source_article.article_id,
        human_review_required=True,
        message=message,
    )


def _human_review_message(constraint: BuildingConstraint) -> str:
    if constraint.uncertainty_reason:
        return f"이 규칙은 사람 검토가 필요합니다: {constraint.uncertainty_reason}"
    return "이 규칙은 자동 판정 전에 사람 검토가 필요합니다"


def _status_message(passed: bool, constraint: BuildingConstraint) -> str:
    if passed:
        return "자동 수치 검토를 통과했습니다"
    return "자동 수치 검토에서 위반 후보로 표시되었습니다"


def _field_label(field_name: str) -> str:
    return _FIELD_LABELS.get(field_name, field_name)


def _rule_type_label(rule_type: RuleType) -> str:
    return {
        RuleType.SETBACK: "이격거리",
        RuleType.USE: "허용용도",
        RuleType.REVIEW_ONLY: "검토 전용",
        RuleType.BCR: "건폐율",
        RuleType.FAR: "용적률",
        RuleType.HEIGHT: "높이",
        RuleType.PARKING: "주차대수",
    }.get(rule_type, rule_type.value)
