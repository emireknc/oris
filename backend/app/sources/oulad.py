"""Real data: Open University Learning Analytics Dataset (distance learning, 2013-2014).

DuckDB reads the CSV files directly, so the 430 MB click log is aggregated without loading it into pandas.
"""

from pathlib import Path

import duckdb

from app.sources.base import DataValidationError, SourceBundle, StudentDataSource, empty

# Only the columns we need. Region and deprivation band are left out (data minimisation).
FILES = {
    "courses": {
        "code_module": "VARCHAR", "code_presentation": "VARCHAR", "module_presentation_length": "INT",
    },
    "assessments": {
        "code_module": "VARCHAR", "code_presentation": "VARCHAR", "id_assessment": "VARCHAR",
        "assessment_type": "VARCHAR", "date": "INT", "weight": "DOUBLE",
    },
    "studentInfo": {
        "code_module": "VARCHAR", "code_presentation": "VARCHAR", "id_student": "VARCHAR",
        "gender": "VARCHAR", "age_band": "VARCHAR", "disability": "VARCHAR", "final_result": "VARCHAR",
    },
    "studentRegistration": {
        "code_module": "VARCHAR", "code_presentation": "VARCHAR", "id_student": "VARCHAR",
        "date_registration": "INT", "date_unregistration": "INT",
    },
    "studentAssessment": {
        "id_assessment": "VARCHAR", "id_student": "VARCHAR", "date_submitted": "INT",
        "is_banked": "INT", "score": "DOUBLE",
    },
    "studentVle": {
        "code_module": "VARCHAR", "code_presentation": "VARCHAR", "id_student": "VARCHAR",
        "id_site": "VARCHAR", "date": "INT", "sum_click": "INT",
    },
    "vle": {
        "code_module": "VARCHAR", "code_presentation": "VARCHAR", "id_site": "VARCHAR",
        "activity_type": "VARCHAR",
    },
}  # fmt: skip

KEY = "code_module, code_presentation, id_student"
MATERIAL_TYPES = "('resource', 'oucontent', 'subpage', 'url', 'page', 'folder')"

# Each check counts bad rows. Any non-zero count stops the import.
FATAL_CHECKS = {
    "duplicate_enrollments": f"SELECT count(*) - count(DISTINCT ({KEY})) FROM studentInfo",
    "duplicate_registrations": f"SELECT count(*) - count(DISTINCT ({KEY})) FROM studentRegistration",
    "duplicate_submissions": (
        "SELECT count(*) - count(DISTINCT (id_assessment, id_student)) FROM studentAssessment"
    ),
    "enrollments_without_registration": (
        f"SELECT count(*) FROM studentInfo ANTI JOIN studentRegistration USING ({KEY})"
    ),
    "unknown_final_result": (
        "SELECT count(*) FROM studentInfo WHERE final_result IS NULL"
        " OR final_result NOT IN ('Pass', 'Distinction', 'Fail', 'Withdrawn')"
    ),
    "invalid_clicks": (
        "SELECT count(*) FROM studentVle WHERE date IS NULL OR sum_click IS NULL OR sum_click < 0"
    ),
    "clicks_without_enrollment": f"SELECT count(*) FROM studentVle ANTI JOIN studentInfo USING ({KEY})",
    "invalid_scores": "SELECT count(*) FROM studentAssessment WHERE score NOT BETWEEN 0 AND 100",
    "submissions_without_enrollment": (
        "SELECT count(*) FROM studentAssessment LEFT JOIN assessments USING (id_assessment)"
        f" ANTI JOIN studentInfo USING ({KEY})"
    ),
}

# Known oddities that are kept and reported.
NOTES = {
    "raw_click_rows": "SELECT count(*) FROM studentVle",
    "repeated_click_rows_kept": (
        "SELECT (SELECT count(*) FROM studentVle)"
        " - (SELECT count(*) FROM (SELECT DISTINCT * FROM studentVle))"
    ),
    "exams_without_date_set_to_course_end": "SELECT count(*) FROM assessments WHERE date IS NULL",
    "submissions_without_score": "SELECT count(*) FROM studentAssessment WHERE score IS NULL",
    "banked_submissions": "SELECT count(*) FROM studentAssessment WHERE is_banked = 1",
    "missing_registration_day": "SELECT count(*) FROM studentRegistration WHERE date_registration IS NULL",
    "withdrawn_without_unregistration_day": (
        f"SELECT count(*) FROM studentInfo JOIN studentRegistration USING ({KEY})"
        " WHERE final_result = 'Withdrawn' AND date_unregistration IS NULL"
    ),
    "unregistered_before_start": "SELECT count(*) FROM studentRegistration WHERE date_unregistration < 0",
}

ENROLLMENT = "code_module AS code, code_presentation AS term, 'OU-' || id_student AS pseudonym"


class OuladSource(StudentDataSource):
    name = "oulad"

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def load(self) -> SourceBundle:
        missing = [f"{name}.csv" for name in FILES if not (self.folder / f"{name}.csv").is_file()]
        if missing:
            raise DataValidationError(f"Missing in {self.folder}: {', '.join(missing)}")
        with duckdb.connect() as con:
            self._read_files(con)
            quality = self._validate(con)
            return self._build_bundle(con, quality)

    def _read_files(self, con) -> None:
        for table, columns in FILES.items():
            select = ", ".join(f"CAST({name} AS {kind}) AS {name}" for name, kind in columns.items())
            path = str(self.folder / f"{table}.csv").replace("'", "''")
            try:
                con.execute(
                    f"CREATE TABLE {table} AS SELECT {select}"
                    f" FROM read_csv('{path}', header=true, nullstr='?', all_varchar=true)"
                )
            except duckdb.Error as error:
                raise DataValidationError(f"{table}.csv is not in the expected format: {error}") from error

    def _validate(self, con) -> dict[str, int]:
        def scalar(sql):
            return con.sql(sql).fetchall()[0][0]

        failed = {name: count for name, sql in FATAL_CHECKS.items() if (count := scalar(sql))}
        if failed:
            raise DataValidationError(f"OULAD validation failed: {failed}")
        return {name: scalar(sql) for name, sql in NOTES.items()}

    def _build_bundle(self, con, quality) -> SourceBundle:
        def table(sql):
            return con.sql(sql).df()

        return SourceBundle(
            courses=table("""
                SELECT code_module AS code, code_presentation AS term, 'OULAD ' || code_module AS title,
                       module_presentation_length AS length_days, NULL::DATE AS start_date
                FROM courses ORDER BY ALL"""),
            # A student can appear in several courses; keep the values from the earliest one.
            students=table("""
                SELECT 'OU-' || id_student AS pseudonym,
                       arg_min(gender, code_presentation || code_module) AS gender,
                       arg_min(age_band, code_presentation || code_module) AS age_band,
                       arg_min(disability, code_presentation || code_module) = 'Y' AS disability
                FROM studentInfo GROUP BY id_student ORDER BY pseudonym"""),
            enrollments=table(f"""
                SELECT {ENROLLMENT}, date_registration AS registered_day,
                       date_unregistration AS unregistered_day, final_result
                FROM studentInfo JOIN studentRegistration USING ({KEY}) ORDER BY ALL"""),
            # Same week rule as app.weeks.week_of; a test keeps the two in step.
            weekly_activity=table(f"""
                SELECT {ENROLLMENT}, CASE WHEN date < 0 THEN 0 ELSE date // 7 + 1 END AS week,
                       sum(sum_click)::BIGINT AS clicks,
                       coalesce(sum(sum_click) FILTER (WHERE activity_type IN {MATERIAL_TYPES}), 0)::BIGINT
                           AS material_clicks,
                       count(DISTINCT date) AS active_days, max(date) AS last_active_day
                FROM studentVle LEFT JOIN vle USING (code_module, code_presentation, id_site)
                GROUP BY ALL ORDER BY ALL"""),
            assessments=table("""
                SELECT a.code_module AS code, a.code_presentation AS term, id_assessment AS external_id,
                       assessment_type AS kind, coalesce(date, module_presentation_length) AS due_day, weight
                FROM assessments a JOIN courses USING (code_module, code_presentation) ORDER BY ALL"""),
            submissions=table(f"""
                SELECT {ENROLLMENT}, id_assessment AS external_id, date_submitted AS submitted_day,
                       score, is_banked = 1 AS is_banked
                FROM studentAssessment JOIN assessments USING (id_assessment) ORDER BY ALL"""),
            attendance=empty("attendance"),
            quality=quality,
        )
