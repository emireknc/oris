"""Write a validated SourceBundle to the database, replacing earlier data from the same source."""

import pandas as pd
from sqlalchemy import Connection, Engine, delete, func, select, text

from app.models import Assessment, Base, Course, Enrollment, Student
from app.sources.base import COURSE_KEY, ENROLLMENT_KEY, SourceBundle


def load_bundle(engine: Engine, source: str, bundle: SourceBundle) -> dict[str, int]:
    """Load everything in one transaction and return the row count per table."""
    Base.metadata.create_all(engine)
    counts: dict[str, int] = {}

    with engine.begin() as con:
        # Child rows are removed by ON DELETE CASCADE.
        con.execute(delete(Course).where(Course.source == source))
        con.execute(delete(Student).where(Student.source == source))

        def insert(frame: pd.DataFrame, table: str) -> None:
            columns = [c.name for c in Base.metadata.tables[table].columns if c.name in frame.columns]
            frame[columns].to_sql(table, con, if_exists="append", index=False, chunksize=50_000)
            counts[table] = len(frame)

        courses = _with_ids(con, bundle.courses, Course).assign(source=source)
        students = _with_ids(con, bundle.students, Student).assign(source=source)
        insert(courses, "courses")
        insert(students, "students")
        insert(students.rename(columns={"id": "student_id"}), "student_demographics")

        course_ids = courses[["id", *COURSE_KEY]].rename(columns={"id": "course_id"})
        student_ids = students[["id", "pseudonym"]].rename(columns={"id": "student_id"})

        enrollments = _with_ids(con, bundle.enrollments, Enrollment)
        enrollments = _join(enrollments, course_ids, COURSE_KEY)
        enrollments = _join(enrollments, student_ids, ["pseudonym"])
        insert(enrollments, "enrollments")
        enrollment_ids = enrollments[["id", *ENROLLMENT_KEY]].rename(columns={"id": "enrollment_id"})

        assessments = _join(_with_ids(con, bundle.assessments, Assessment), course_ids, COURSE_KEY)
        insert(assessments, "assessments")
        assessment_key = [*COURSE_KEY, "external_id"]
        assessment_ids = assessments[["id", *assessment_key]].rename(columns={"id": "assessment_id"})

        insert(_join(bundle.weekly_activity, enrollment_ids, ENROLLMENT_KEY), "weekly_activity")
        submissions = _join(bundle.submissions, enrollment_ids, ENROLLMENT_KEY)
        insert(_join(submissions, assessment_ids, assessment_key), "submissions")
        if len(bundle.attendance):
            insert(_join(bundle.attendance, enrollment_ids, ENROLLMENT_KEY), "attendance")

        _sync_postgres_sequences(con)
    return counts


def _with_ids(con: Connection, frame: pd.DataFrame, model) -> pd.DataFrame:
    start = (con.scalar(select(func.max(model.id))) or 0) + 1
    return frame.assign(id=range(start, start + len(frame)))


def _join(frame: pd.DataFrame, ids: pd.DataFrame, key: list[str]) -> pd.DataFrame:
    joined = frame.merge(ids, on=key, how="left", validate="many_to_one")
    unmatched = int(joined[ids.columns.difference(key)].isna().any(axis=1).sum())
    if unmatched:
        raise ValueError(f"{unmatched} rows have no matching {key}")
    return joined


def _sync_postgres_sequences(con: Connection) -> None:
    """We insert explicit ids, so PostgreSQL has to be told where to continue."""
    if con.dialect.name != "postgresql":
        return
    for table in ("courses", "students", "enrollments", "assessments"):
        con.execute(
            text(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), coalesce(max(id), 1)) FROM {table}")
        )
