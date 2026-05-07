"""Public schema models and sample report helpers for the legal-spatial MVP."""

from .models import (
    ArticleRef,
    BuildingConstraint,
    MassScenario,
    Parcel,
    QualitativeStatus,
    RuleType,
    ValidationResult,
    ValidationStatus,
)
from .rules import RuleInputError, evaluate_constraint, evaluate_constraints
from .sample_report import build_sample_report

__all__ = [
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
]
