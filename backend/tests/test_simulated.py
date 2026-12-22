import pandas as pd
import pytest

from app.db import make_engine
from app.features import build_features, read_tables
from app.loader import load_bundle
from app.sources.simulated import ATTENDANCE_WEEKS, PATTERNS, SimulatedSource


@pytest.fixture(scope="module")
def bundle():
    return SimulatedSource().load()


def test_class_size_and_labels(bundle):
    assert len(bundle.students) == sum(PATTERNS.values()) == 60
    assert bundle.enrollments["final_result"].isna().all()  # so it can never enter a metric
    assert "simüle" in bundle.courses.loc[0, "title"]
    assert set(bundle.attendance["recorded_by"]) == {"simulated"}
    assert len(bundle.attendance) == 60 * ATTENDANCE_WEEKS


def test_same_seed_gives_the_same_class(bundle):
    again = SimulatedSource().load()
    pd.testing.assert_frame_equal(bundle.weekly_activity, again.weekly_activity)
    pd.testing.assert_frame_equal(bundle.submissions, again.submissions)


def test_patterns_are_visible_in_the_data(bundle):
    pattern = pd.Series(SimulatedSource().patterns())

    def mean_clicks(name, first, last):
        rows = bundle.weekly_activity
        rows = rows[rows["pseudonym"].map(pattern).eq(name) & rows["week"].between(first, last)]
        return rows["clicks"].sum() / PATTERNS[name] / (last - first + 1)

    assert mean_clicks("gradual", 11, 14) < 0.5 * mean_clicks("gradual", 1, 3)
    assert mean_clicks("sudden", 10, 14) < 0.1 * mean_clicks("sudden", 1, 4)
    assert mean_clicks("recovering", 9, 14) > 2 * mean_clicks("recovering", 5, 6)
    assert mean_clicks("steady", 11, 14) > 0.8 * mean_clicks("steady", 1, 3)

    present = bundle.attendance["status"].eq("present").groupby(bundle.attendance["pseudonym"]).mean()
    score = bundle.submissions.groupby("pseudonym")["score"].mean()
    low = pattern.index[pattern == "attends_low_grades"]
    assert present[low].mean() > 0.9
    assert score[low].mean() < 50


def test_loads_next_to_oulad_and_builds_features(bundle, tmp_path):
    engine = make_engine(f"sqlite:///{(tmp_path / 'sim.db').as_posix()}")
    counts = load_bundle(engine, "simulated", bundle)
    assert counts["attendance"] == 60 * ATTENDANCE_WEEKS
    with engine.connect() as con:
        tables = read_tables(con, "simulated")
        assert read_tables(con, "oulad").enrollments.empty
    for week in (3, 14):
        assert len(build_features(tables, week)) == 60
    engine.dispose()
