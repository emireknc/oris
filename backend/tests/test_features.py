import copy

import pandas as pd
import pytest

from app.features import FEATURES, Tables, build_features, snapshot_at

WEEK = 3  # cutoff day 20


def make_tables():
    """1 is steady, 2 stopped after week 1, 3 left on day 20, 4 leaves on day 21, 5 joins on day 21."""
    enrollments = pd.DataFrame(
        {
            "enrollment_id": [1, 2, 3, 4, 5],
            "course_id": 1,
            "student_id": [1, 2, 3, 4, 5],
            "code": "AAA",
            "term": "2013J",
            "registered_day": [-5, -5, -5, None, 21],
            "unregistered_day": [None, None, 20, 21, None],
            "final_result": ["Pass", "Fail", "Withdrawn", "Withdrawn", "Pass"],
        }
    )
    activity = pd.DataFrame(
        [(1, w, 10, 5, 2, 7 * w - 2) for w in range(1, 6)] + [(2, 1, 40, 40, 4, 5), (4, 1, 10, 0, 1, 0)],
        columns=["enrollment_id", "week", "clicks", "material_clicks", "active_days", "last_active_day"],
    )
    assessments = pd.DataFrame(
        {
            "assessment_id": [1, 2, 3, 4],
            "course_id": 1,
            "kind": ["TMA", "CMA", "TMA", "Exam"],
            "due_day": [5, 18, 30, 10],
            "weight": [10, 30, 60, 100],
        }
    )
    submissions = pd.DataFrame(
        [(1, 1, 3, 80, False), (1, 2, 19, 60, False), (2, 1, 5, 40, False), (4, 2, 21, 90, False)],
        columns=["enrollment_id", "assessment_id", "submitted_day", "score", "is_banked"],
    )
    return Tables(enrollments, activity, assessments, submissions)


@pytest.fixture
def tables():
    return make_tables()


def test_activity_features(tables):
    x = build_features(tables, WEEK)
    assert x.loc[1, "own_trend"] == 0
    assert x.loc[2, "own_trend"] < 0
    assert x.loc[2, "clicks_vs_class"] <= 0 < x.loc[1, "clicks_vs_class"]
    assert list(x.loc[2, ["active_days_last_week", "active_days_recent"]]) == [0, 0]
    assert x.loc[2, "active_days_average"] == pytest.approx(4 / 3)
    assert x["days_since_active"].to_dict() == {1: 1, 2: 15, 4: 20}


def test_submission_features(tables):
    x = build_features(tables, WEEK)
    assert x["missing_count"].to_dict() == {1: 0, 2: 1, 4: 2}  # the exam and later work do not count
    assert x.loc[2, "missing_rate"] == 0.5
    assert x.loc[1, "late_rate"] == 0.5
    assert x.loc[1, "days_early"] == 0.5
    assert pd.isna(x.loc[4, "days_early"])


def test_added_features(tables):
    x = build_features(tables, WEEK)
    assert set(x["week"]) == {WEEK}
    assert x.loc[2, ["missing_weight", "last_missing", "inactive_weeks_share"]].tolist() == [0.75, 1, 2 / 3]
    assert x.loc[1, ["missing_weight", "last_missing", "inactive_weeks_share"]].tolist() == [0, 0, 0]
    assert x.loc[1, ["last_score_vs_class", "lowest_score_vs_class"]].tolist() == [0, 0]
    assert x.loc[2, ["last_score_vs_class", "lowest_score_vs_class", "score_rank"]].tolist() == [
        -20,
        -20,
        0.5,
    ]
    assert x["handed_in_ahead"].tolist() == [0, 0, 0]
    early = pd.DataFrame(
        [(1, 3, 20, 90.0, False), (2, 3, 21, 90.0, False)], columns=tables.submissions.columns
    )
    tables.submissions = pd.concat(
        [tables.submissions, early]
    )  # work due on day 30; day 21 is after the cutoff
    assert build_features(tables, WEEK)["handed_in_ahead"].tolist() == [1, 0, 0]


def test_scores_count_only_after_marking(tables):
    # Due on day 5 plus 14 marking days: known on day 19. One day later it would not be known by day 20.
    # Scores 80 and 40, so student 1 is 20 above the average there, and alone (0) in the second assessment.
    assert build_features(tables, WEEK)["score_vs_class"].dropna().to_dict() == {1: 10, 2: -20}
    tables.assessments.loc[0, "due_day"] = 7
    assert build_features(tables, WEEK).loc[1, "score_vs_class"] == 0


def test_a_low_score_in_a_hard_exam_is_above_average(tables):
    tables.assessments.loc[0, "kind"] = "Midterm"
    tables.submissions = tables.submissions.iloc[[0, 2]].assign(score=[40, 20])  # class average 30
    x = build_features(tables, WEEK)
    assert x["score_vs_class"].dropna().to_dict() == {1: 10, 2: -10}
    assert x["days_early"].isna().all()  # an exam is neither early nor late


# --- leakage rules ---


def test_only_students_registered_at_the_cutoff_are_scored(tables):
    assert list(build_features(tables, WEEK).index) == [1, 2, 4]


def test_snapshot_contains_no_outcome(tables):
    snap = snapshot_at(tables, WEEK)
    assert list(snap.enrollments.columns) == ["enrollment_id", "course_id"]


def test_later_events_change_nothing(tables):
    before = build_features(tables, WEEK)
    changed = copy.deepcopy(tables)
    late = changed.activity["week"] > WEEK
    assert late.any()
    changed.activity.loc[late, ["clicks", "material_clicks", "active_days", "last_active_day"]] = 999
    changed.submissions.loc[len(changed.submissions)] = [2, 2, 21, 100, False]
    changed.submissions.loc[len(changed.submissions)] = [2, 3, 29, 100, False]
    pd.testing.assert_frame_equal(before, build_features(changed, WEEK))


def test_outcome_and_future_withdrawal_change_nothing(tables):
    before = build_features(tables, WEEK)
    tables.enrollments["final_result"] = "Fail"
    tables.enrollments.loc[0, "unregistered_day"] = 60
    pd.testing.assert_frame_equal(before, build_features(tables, WEEK))


def test_no_forbidden_feature():
    forbidden = ("gender", "region", "age", "disab", "imd", "unregister", "result", "attendance")
    names = [name.replace("average", "mean") for name in FEATURES]
    assert not [n for n in names if any(word in n for word in forbidden)]


def test_too_early_week_is_refused(tables):
    with pytest.raises(ValueError):
        build_features(tables, 2)
