"""Import a course from a folder of CSV files, one per table in `COLUMNS` (see sources/base.py)."""

from pathlib import Path

import pandas as pd

from app.sources.base import (
    COLUMNS,
    COURSE_KEY,
    ENROLLMENT_KEY,
    DataValidationError,
    SourceBundle,
    StudentDataSource,
    empty,
)

OPTIONAL = {"attendance"}
UNIQUE = {
    "courses": COURSE_KEY,
    "students": ["pseudonym"],
    "enrollments": ENROLLMENT_KEY,
    "weekly_activity": [*ENROLLMENT_KEY, "week"],
    "assessments": [*COURSE_KEY, "external_id"],
    "submissions": [*ENROLLMENT_KEY, "external_id"],
    "attendance": [*ENROLLMENT_KEY, "week"],
}


class CsvSource(StudentDataSource):
    name = "csv"

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def load(self) -> SourceBundle:
        frames = {}
        for table in COLUMNS:
            path = self.folder / f"{table}.csv"
            if path.is_file():
                frames[table] = pd.read_csv(path, dtype={"pseudonym": str, "external_id": str, "term": str})
            elif table in OPTIONAL:
                frames[table] = empty(table)
            else:
                raise DataValidationError(f"Missing file: {table}.csv")
        bundle = SourceBundle(**frames)
        for table, key in UNIQUE.items():
            if frames[table].duplicated(key).any():
                raise DataValidationError(f"{table}: duplicate rows for {key}")
        bundle.courses["start_date"] = pd.to_datetime(bundle.courses["start_date"]).dt.date
        return bundle
