"""Tenant-configured lead qualification; an unset threshold stays UNSCORED."""

from dataclasses import dataclass
from typing import Literal

Qualification = Literal["UNSCORED", "UNQUALIFIED", "QUALIFIED"]


@dataclass(frozen=True)
class QualificationResult:
    status: Qualification
    threshold: int | None


def qualify_lead(score: int, threshold: int | None) -> QualificationResult:
    if not 0 <= score <= 100:
        raise ValueError("score must be between 0 and 100")
    if threshold is None:
        return QualificationResult("UNSCORED", None)
    if not 0 <= threshold <= 100:
        raise ValueError("qualification threshold must be between 0 and 100")
    return QualificationResult("QUALIFIED" if score >= threshold else "UNQUALIFIED", threshold)
