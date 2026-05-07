"""Dataclass schema layer for the legal-spatial MVP.

These models describe review-support data only. They do not perform GIS
geometry operations, legal retrieval, or final permit/legal determinations.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class RuleType(Enum):
    """Supported MVP rule families."""

    BCR = "BCR"
    FAR = "FAR"
    HEIGHT = "HEIGHT"
    SETBACK = "SETBACK"
    PARKING = "PARKING"
    USE = "USE"
    REVIEW_ONLY = "REVIEW_ONLY"


class ValidationStatus(Enum):
    """Rule validation status for review candidates."""

    PASS = "PASS"
    FAIL = "FAIL"
    REVIEW_NEEDED = "REVIEW_NEEDED"


class QualitativeStatus(Enum):
    """Confidence/status marker for non-numeric facts."""

    CONFIRMED = "CONFIRMED"
    PARTIAL = "PARTIAL"
    INFERRED = "INFERRED"
    MISSING = "MISSING"
    CONFLICTING = "CONFLICTING"
    REVIEW_NEEDED = "REVIEW_NEEDED"


def _require_non_empty(value: str, field_name: str) -> None:
    if not value or not value.strip():
        raise ValueError(f"{field_name} must not be empty")


def _require_non_negative(value: float | int | None, field_name: str) -> None:
    if value is not None and value < 0:
        raise ValueError(f"{field_name} must not be negative")


def _freeze_geometry(value: Any) -> Any:
    if isinstance(value, dict):
        items = ((_freeze_geometry(key), _freeze_geometry(item)) for key, item in value.items())
        return tuple(sorted(items, key=repr))
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_geometry(item) for item in value)
    if isinstance(value, (set, frozenset)):
        items = tuple(_freeze_geometry(item) for item in value)
        try:
            return frozenset(items)
        except TypeError:
            return tuple(sorted(items, key=repr))
    return value


@dataclass(frozen=True)
class ArticleRef:
    article_id: str
    title: str
    source_path: str
    official_url: str | None = None

    def __post_init__(self) -> None:
        _require_non_empty(self.article_id, "article_id")
        _require_non_empty(self.title, "title")
        _require_non_empty(self.source_path, "source_path")
        if self.official_url is not None:
            _require_non_empty(self.official_url, "official_url")

    def to_citation(self) -> str:
        citation = f"{self.title} ({self.article_id}) - {self.source_path}"
        if self.official_url:
            return f"{citation} [{self.official_url}]"
        return citation


@dataclass(frozen=True)
class Parcel:
    pnu: str
    area_m2: float
    admin_code: str
    reference_date: str
    geometry: Any | None = None
    source_date: str | None = None

    def __post_init__(self) -> None:
        _require_non_empty(self.pnu, "pnu")
        _require_non_empty(self.admin_code, "admin_code")
        _require_non_empty(self.reference_date, "reference_date")
        _require_non_negative(self.area_m2, "area_m2")
        object.__setattr__(self, "geometry", _freeze_geometry(self.geometry))
        if self.source_date is not None:
            _require_non_empty(self.source_date, "source_date")


@dataclass(frozen=True)
class BuildingConstraint:
    rule_id: str
    rule_type: RuleType
    source_article: ArticleRef
    jurisdiction: str | None = None
    zone_name: str | None = None
    building_use: str | None = None
    limit_value: float | None = None
    unit: str | None = None
    formula: str | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    requires_human_review: bool = False
    uncertainty_reason: str | None = None

    def __post_init__(self) -> None:
        _require_non_empty(self.rule_id, "rule_id")
        if not isinstance(self.rule_type, RuleType):
            raise ValueError("rule_type must be a RuleType")
        if not isinstance(self.source_article, ArticleRef):
            raise ValueError("source_article must be an ArticleRef")
        _require_non_negative(self.limit_value, "limit_value")
        for field_name in (
            "jurisdiction",
            "zone_name",
            "building_use",
            "unit",
            "formula",
            "effective_from",
            "effective_to",
            "uncertainty_reason",
        ):
            value = getattr(self, field_name)
            if value is not None:
                _require_non_empty(value, field_name)


@dataclass(frozen=True)
class MassScenario:
    mass_id: str
    parcel_pnu: str
    building_area_m2: float | None = None
    gross_floor_area_m2: float | None = None
    height_m: float | None = None
    floors: int | None = None
    parking_spaces: int | None = None
    scenario_name: str | None = None

    def __post_init__(self) -> None:
        _require_non_empty(self.mass_id, "mass_id")
        _require_non_empty(self.parcel_pnu, "parcel_pnu")
        _require_non_negative(self.building_area_m2, "building_area_m2")
        _require_non_negative(self.gross_floor_area_m2, "gross_floor_area_m2")
        _require_non_negative(self.height_m, "height_m")
        _require_non_negative(self.floors, "floors")
        _require_non_negative(self.parking_spaces, "parking_spaces")
        if self.scenario_name is not None:
            _require_non_empty(self.scenario_name, "scenario_name")


@dataclass(frozen=True)
class ValidationResult:
    rule_id: str
    status: ValidationStatus
    measured_value: float
    limit_value: float
    unit: str
    calculation_log: str
    evidence_article_id: str
    human_review_required: bool
    message: str | None = None

    def __post_init__(self) -> None:
        _require_non_empty(self.rule_id, "rule_id")
        if not isinstance(self.status, ValidationStatus):
            raise ValueError("status must be a ValidationStatus")
        _require_non_negative(self.measured_value, "measured_value")
        _require_non_negative(self.limit_value, "limit_value")
        _require_non_empty(self.unit, "unit")
        _require_non_empty(self.calculation_log, "calculation_log")
        _require_non_empty(self.evidence_article_id, "evidence_article_id")
        if self.message is not None:
            _require_non_empty(self.message, "message")

    @property
    def is_blocking(self) -> bool:
        return self.status is ValidationStatus.FAIL or self.human_review_required
