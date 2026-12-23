"""Attendance rule and the combined level.

This layer is a transparent rule, not a model. It is NOT validated on real data: OULAD has no attendance.
"""

from collections.abc import Sequence

from pydantic import BaseModel, Field, model_validator

LEVELS = ("low", "medium", "high")
# "medium" starts at the threshold used in the model evaluation, so the reported precision and recall
# describe students at medium or high.
MODEL_MEDIUM, MODEL_HIGH = 0.5, 0.7


class AttendanceRule(BaseModel):
    """Limits can be changed by an administrator. The defaults are our own suggestion."""

    row_medium: int = Field(2, ge=1, le=14)
    row_high: int = Field(3, ge=1, le=14)
    rate_medium: float = Field(0.2, gt=0, le=1)
    rate_high: float = Field(0.3, gt=0, le=1)
    rate_min_weeks: int = Field(5, ge=1, le=14)  # a rate over fewer weeks jumps too much

    @model_validator(mode="after")
    def ordered(self):
        if self.row_medium > self.row_high or self.rate_medium > self.rate_high:
            raise ValueError("medium limits must not exceed high limits")
        return self


def attendance_indicator(statuses: Sequence[str], rule: AttendanceRule) -> tuple[str | None, str | None]:
    """Level and Turkish reason from the recorded weeks, oldest first. Excused weeks are ignored."""
    counted = [status for status in statuses if status != "excused"]
    if not counted:
        return None, None
    in_a_row = 0
    for status in reversed(counted):
        if status != "absent":
            break
        in_a_row += 1
    absent = counted.count("absent")
    rate = absent / len(counted) if len(counted) >= rule.rate_min_weeks else 0

    if in_a_row >= rule.row_high or rate >= rule.rate_high:
        level = "high"
    elif in_a_row >= rule.row_medium or rate >= rule.rate_medium:
        level = "medium"
    else:
        return "low", None
    if in_a_row >= rule.row_medium:
        return level, f"Son {in_a_row} derse üst üste katılmadı"
    return level, f"Yoklaması alınan {len(counted)} dersin {absent} tanesine katılmadı"


def suggested_support(reasons: Sequence[str]) -> str:
    """A suggestion for the lecturer, from the strongest reason: low scores need teaching, the rest a talk."""
    return "lesson" if reasons and reasons[0].startswith("Açıklanan notları") else "talk"


def model_level(probability: float) -> str:
    return "high" if probability >= MODEL_HIGH else "medium" if probability >= MODEL_MEDIUM else "low"


def combine(probability: float, attendance: str | None) -> str:
    """The model level, raised by one step when the attendance level is higher. Never lowered."""
    level = LEVELS.index(model_level(probability))
    if attendance and LEVELS.index(attendance) > level:
        level += 1
    return LEVELS[level]
