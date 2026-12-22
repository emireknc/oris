import pytest
from sqlalchemy import func, select

from app.db import make_engine
from app.loader import load_bundle
from app.models import Base, Course, Enrollment, Student, Submission, WeeklyActivity
from app.sources.base import DataValidationError
from app.sources.oulad import OuladSource
from app.weeks import cutoff_day, week_of

# Tiny invented files in the OULAD format.
CSV = {
    "courses": "code_module,code_presentation,module_presentation_length\nAAA,2013J,268\nAAA,2014J,269\n",
    "assessments": (
        "code_module,code_presentation,id_assessment,assessment_type,date,weight\n"
        "AAA,2013J,1,TMA,19,10\nAAA,2013J,2,Exam,?,100\nAAA,2014J,3,TMA,19,10\n"
    ),
    "studentInfo": (
        "code_module,code_presentation,id_student,gender,region,imd_band,age_band,disability,final_result\n"
        "AAA,2013J,10,M,Wales,?,0-35,N,Pass\n"
        "AAA,2013J,11,F,Wales,?,35-55,Y,Withdrawn\n"
        "AAA,2014J,10,M,Wales,?,35-55,N,Fail\n"
    ),
    "studentRegistration": (
        "code_module,code_presentation,id_student,date_registration,date_unregistration\n"
        "AAA,2013J,10,-20,?\nAAA,2013J,11,-10,30\nAAA,2014J,10,?,?\n"
    ),
    "studentAssessment": (
        "id_assessment,id_student,date_submitted,is_banked,score\n1,10,18,0,78\n1,11,21,0,?\n3,10,-1,1,60\n"
    ),
    "studentVle": (
        "code_module,code_presentation,id_student,id_site,date,sum_click\n"
        "AAA,2013J,10,100,-3,5\n"  # week 0
        "AAA,2013J,10,100,0,1\n"  # week 1, first day
        "AAA,2013J,10,100,0,1\n"  # repeated row, kept
        "AAA,2013J,10,101,6,4\n"  # week 1, last day
        "AAA,2013J,10,101,7,9\n"  # week 2
    ),
    "vle": (
        "id_site,code_module,code_presentation,activity_type\n"
        "100,AAA,2013J,resource\n101,AAA,2013J,quiz\n"
    ),
}


@pytest.fixture
def folder(tmp_path):
    for name, content in CSV.items():
        (tmp_path / f"{name}.csv").write_text(content)
    return tmp_path


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    yield engine
    engine.dispose()


def count(con, model):
    return con.scalar(select(func.count()).select_from(model))


@pytest.mark.parametrize(("day", "week"), [(-25, 0), (-1, 0), (0, 1), (6, 1), (7, 2), (20, 3), (21, 4)])
def test_week_boundaries(day, week):
    assert week_of(day) == week


def test_cutoff_is_the_last_day_of_the_week():
    for week in (3, 5, 8, 12):
        assert week_of(cutoff_day(week)) == week
        assert week_of(cutoff_day(week) + 1) == week + 1


def test_weekly_aggregation(folder):
    weekly = OuladSource(folder).load().weekly_activity.set_index("week")
    assert weekly["clicks"].to_dict() == {0: 5, 1: 6, 2: 9}
    assert weekly["material_clicks"].to_dict() == {0: 5, 1: 2, 2: 0}
    assert weekly["active_days"].to_dict() == {0: 1, 1: 2, 2: 1}
    assert weekly["last_active_day"].to_dict() == {0: -3, 1: 6, 2: 7}
    assert all(week_of(day) == week for week, day in weekly["last_active_day"].items())


def test_cleaning(folder):
    bundle = OuladSource(folder).load()
    assert bundle.assessments.set_index("external_id").loc["2", "due_day"] == 268
    assert bundle.quality["repeated_click_rows_kept"] == 1
    assert bundle.attendance.empty
    assert not {"region", "imd_band"} & set(bundle.students.columns)


def test_load_is_repeatable_and_keeps_nulls(folder, engine):
    bundle = OuladSource(folder).load()
    first = load_bundle(engine, "oulad", bundle)
    assert load_bundle(engine, "oulad", bundle) == first
    with engine.connect() as con:
        tables = (Course, Student, Enrollment, WeeklyActivity, Submission)
        assert [count(con, table) for table in tables] == [2, 2, 3, 3, 3]
        ends = con.execute(
            select(Student.pseudonym, Course.term, Enrollment.unregistered_day)
            .join(Enrollment, Enrollment.student_id == Student.id)
            .join(Course, Enrollment.course_id == Course.id)
        )
        assert {(p, t): day for p, t, day in ends} == {
            ("OU-10", "2013J"): None, ("OU-11", "2013J"): 30, ("OU-10", "2014J"): None,
        }  # fmt: skip
        assert con.scalar(select(func.count()).where(Submission.score.is_(None))) == 1


def test_missing_file_is_named(folder):
    (folder / "vle.csv").unlink()
    with pytest.raises(DataValidationError, match="vle.csv"):
        OuladSource(folder).load()


@pytest.mark.parametrize(
    ("file", "old", "new", "check"),
    [
        ("studentVle", "0,1\n", "0,-1\n", "invalid_clicks"),
        ("studentVle", "2013J,10,100,-3", "2013J,99,100,-3", "clicks_without_enrollment"),
        ("studentInfo", "Pass", "Unknown", "unknown_final_result"),
        ("studentAssessment", "0,78", "0,178", "invalid_scores"),
        ("studentAssessment", "1,11,21", "1,99,21", "submissions_without_enrollment"),
        ("studentRegistration", "AAA,2013J,11,-10,30\n", "", "enrollments_without_registration"),
    ],
)
def test_bad_data_stops_the_import(folder, file, old, new, check):
    path = folder / f"{file}.csv"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))
    with pytest.raises(DataValidationError, match=check):
        OuladSource(folder).load()


def test_schema_is_created_with_foreign_keys(engine):
    Base.metadata.create_all(engine)
    with engine.connect() as con:
        assert con.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
