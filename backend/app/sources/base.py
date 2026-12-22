"""Common interface: every source returns the same tables, so the rest of the system is source-agnostic."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import pandas as pd

COURSE_KEY = ["code", "term"]
ENROLLMENT_KEY = [*COURSE_KEY, "pseudonym"]

COLUMNS = {
    "courses": [*COURSE_KEY, "title", "length_days", "start_date"],
    "students": ["pseudonym", "gender", "age_band", "disability"],
    "enrollments": [*ENROLLMENT_KEY, "registered_day", "unregistered_day", "final_result"],
    "weekly_activity": [
        *ENROLLMENT_KEY, "week", "clicks", "material_clicks", "active_days", "last_active_day",
    ],
    "assessments": [*COURSE_KEY, "external_id", "kind", "due_day", "weight"],
    "submissions": [*ENROLLMENT_KEY, "external_id", "submitted_day", "score", "is_banked"],
    "attendance": [*ENROLLMENT_KEY, "week", "status", "recorded_by"],
}  # fmt: skip


class DataValidationError(ValueError):
    pass


@dataclass
class SourceBundle:
    courses: pd.DataFrame
    students: pd.DataFrame
    enrollments: pd.DataFrame
    weekly_activity: pd.DataFrame
    assessments: pd.DataFrame
    submissions: pd.DataFrame
    attendance: pd.DataFrame
    quality: dict[str, int] = field(default_factory=dict)

    def __post_init__(self):
        for table, columns in COLUMNS.items():
            missing = set(columns) - set(getattr(self, table).columns)
            if missing:
                raise DataValidationError(f"{table}: missing columns {sorted(missing)}")


class StudentDataSource(ABC):
    name: str  # stored in courses.source and students.source

    @abstractmethod
    def load(self) -> SourceBundle:
        """Read, validate and clean the source. Raise DataValidationError if it is unusable."""


def empty(table: str) -> pd.DataFrame:
    return pd.DataFrame(columns=COLUMNS[table])
