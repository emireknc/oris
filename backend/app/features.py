"""Features for one cutoff week.

Leakage protection happens in one place: `snapshot_at` removes everything that was not known at the end of
the week, including the outcome columns. `build_features` only ever sees that snapshot.

Click volumes and scores are compared with the student's own course: courses differ widely in normal activity,
and a low score in a hard exam is not a warning sign if the whole class scored low.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sqlalchemy import Connection, text

from app.weeks import cutoff_day

FIRST_WEEK = 3  # two recent weeks plus at least one earlier week for the trend
RECENT_WEEKS = 2
AUTO_MARKED = {"CMA", "Quiz"}
SITTING = "Midterm"  # taken in class on a fixed day, so "early" and "late" have no meaning
MARKING_DAYS = 14  # assumption: OULAD does not say when tutor-marked scores were returned

FEATURES = [
    "clicks_vs_class",  # last 2 weeks against the course median (log ratio)
    "materials_vs_class",  # the same for learning materials only
    "activity_rank",  # percentile of all clicks so far within the course
    "own_trend",  # last 2 weeks against the student's own earlier weeks (log ratio)
    "active_days_last_week",
    "active_days_recent",  # last 2 weeks
    "active_days_average",  # per week since the start
    "days_since_active",
    "missing_rate",  # share of due assessments not submitted
    "missing_count",
    "late_rate",  # share of submitted work handed in after the deadline
    "days_early",  # mean days before the deadline (negative: late)
    "score_vs_class",  # returned scores against the class average of the same assessment (points)
    "clicks_last_week_vs_class",  # one week each, so the model sees when the activity fell
    "clicks_week_before_vs_class",
    "total_clicks_vs_class",
    "active_days_week_before",
    "active_days_rank",  # percentile of all active days so far within the course
    "inactive_weeks_share",
    "missing_weight",  # share of the due marks (assessment weights) not submitted
    "last_missing",  # 1 if the most recent due assessment was not submitted
    "handed_in_ahead",  # work already handed in although it is due after the cutoff
    "last_score_vs_class",
    "lowest_score_vs_class",
    "score_rank",  # mean percentile within the class
    "week",  # one model serves every week
]


@dataclass
class Tables:
    enrollments: pd.DataFrame
    activity: pd.DataFrame
    assessments: pd.DataFrame
    submissions: pd.DataFrame


@dataclass
class Snapshot(Tables):
    week: int
    ahead: pd.Series  # number of submissions for work due after the cutoff


def read_tables(con: Connection, source: str) -> Tables:
    of_course = "JOIN courses c ON c.id = {}.course_id WHERE c.source = :source"
    of_enrollment = "JOIN enrollments e ON e.id = x.enrollment_id " + of_course.format("e")
    queries = {
        "enrollments": "SELECT e.id AS enrollment_id, e.course_id, e.student_id, c.code, c.term,"
        " e.registered_day, e.unregistered_day, e.final_result FROM enrollments e " + of_course.format("e"),
        "activity": "SELECT x.* FROM weekly_activity x " + of_enrollment,
        "assessments": "SELECT a.id AS assessment_id, a.course_id, a.kind, a.due_day, a.weight"
        " FROM assessments a " + of_course.format("a"),
        "submissions": "SELECT x.* FROM submissions x " + of_enrollment,
    }
    return Tables(**{k: pd.read_sql(text(q), con, params={"source": source}) for k, q in queries.items()})


def snapshot_at(tables: Tables, week: int) -> Snapshot:
    """What was known at the end of `week`, for students still registered on that day."""
    cutoff = cutoff_day(week)
    people = tables.enrollments
    registered = people["registered_day"].isna() | (people["registered_day"] <= cutoff)
    still_here = people["unregistered_day"].isna() | (people["unregistered_day"] > cutoff)
    people = people.loc[registered & still_here, ["enrollment_id", "course_id"]]

    due = tables.assessments
    due = due[(due["due_day"] <= cutoff) & (due["kind"] != "Exam")]

    done = tables.submissions
    done = done[(done["submitted_day"] <= cutoff) & done["enrollment_id"].isin(people["enrollment_id"])]
    ahead = done[~done["assessment_id"].isin(due["assessment_id"])].groupby("enrollment_id").size()
    done = done.merge(due[["assessment_id", "kind", "due_day", "weight"]], on="assessment_id")
    # A score counts only once the student could have seen it. Banked scores come from an earlier term.
    returned = done[["submitted_day", "due_day"]].max(axis=1)
    returned += np.where(done["kind"].isin(AUTO_MARKED), 0, MARKING_DAYS)
    known = done["is_banked"].astype(bool) | (returned <= cutoff)
    done = done.assign(score=done["score"].astype(float).where(known))

    activity = tables.activity
    activity = activity[activity["enrollment_id"].isin(people["enrollment_id"])]
    activity = activity[activity["week"].between(1, week)]
    return Snapshot(people, activity, due, done, week, ahead)


def build_features(tables: Tables, week: int) -> pd.DataFrame:
    """One row per registered student, indexed by enrollment_id."""
    if week < FIRST_WEEK:
        raise ValueError(f"Features need at least {FIRST_WEEK} weeks of data")
    snap = snapshot_at(tables, week)
    course = snap.enrollments.set_index("enrollment_id")["course_id"]
    out = pd.concat([_activity_features(snap, course), _submission_features(snap, course)], axis=1)
    return out.assign(week=week)[FEATURES].astype(float)


def _activity_features(snap: Snapshot, course: pd.Series) -> pd.DataFrame:
    def per_week(column):
        wide = snap.activity.pivot(index="enrollment_id", columns="week", values=column)
        return wide.reindex(index=course.index, columns=range(1, snap.week + 1)).fillna(0).astype(float)

    clicks, materials, days = (per_week(c) for c in ("clicks", "material_clicks", "active_days"))
    recent = list(range(snap.week - RECENT_WEEKS + 1, snap.week + 1))
    earlier = list(range(1, snap.week - RECENT_WEEKS + 1))

    def against_class(values):
        return np.log1p(values) - np.log1p(values.groupby(course).transform("median"))

    last_day = snap.activity.groupby("enrollment_id")["last_active_day"].max().reindex(course.index)
    return pd.DataFrame(
        {
            "clicks_vs_class": against_class(clicks[recent].sum(axis=1)),
            "materials_vs_class": against_class(materials[recent].sum(axis=1)),
            "activity_rank": clicks.sum(axis=1).groupby(course).rank(pct=True),
            "own_trend": np.log1p(clicks[recent].mean(axis=1)) - np.log1p(clicks[earlier].mean(axis=1)),
            "active_days_last_week": days[snap.week],
            "active_days_recent": days[recent].sum(axis=1),
            "active_days_average": days.mean(axis=1),
            # Never active: counted from the day before the course start.
            "days_since_active": cutoff_day(snap.week) - last_day.fillna(-1),
            "clicks_last_week_vs_class": against_class(clicks[snap.week]),
            "clicks_week_before_vs_class": against_class(clicks[snap.week - 1]),
            "total_clicks_vs_class": against_class(clicks.sum(axis=1)),
            "active_days_week_before": days[snap.week - 1],
            "active_days_rank": days.sum(axis=1).groupby(course).rank(pct=True),
            "inactive_weeks_share": (clicks == 0).mean(axis=1),
        }
    )


def _submission_features(snap: Snapshot, course: pd.Series) -> pd.DataFrame:
    due = course.map(snap.assessments.groupby("course_id").size()).fillna(0)
    done = snap.submissions
    submitted = done.groupby("enrollment_id").size().reindex(course.index).fillna(0)
    # Banked work and exams have no meaningful submission time.
    own = done[~done["is_banked"].astype(bool) & (done["kind"] != SITTING)]
    score = done["score"]  # empty until the result is known, so the class average uses known results only
    against_class = score - score.groupby(done["assessment_id"]).transform("mean")
    early = own["due_day"] - own["submitted_day"]

    due_weight = course.map(snap.assessments.groupby("course_id")["weight"].sum()).fillna(0)
    submitted_weight = done.groupby("enrollment_id")["weight"].sum().reindex(course.index).fillna(0)
    in_order = ["due_day", "assessment_id"]
    last_due = snap.assessments.sort_values(in_order).groupby("course_id")["assessment_id"].last()
    has_last = done.loc[done["assessment_id"].isin(last_due), "enrollment_id"]
    by_student = against_class[score.notna()].groupby(done["enrollment_id"])
    newest_first = done[score.notna()].sort_values(in_order, ascending=False).index
    newest = against_class[newest_first].groupby(done["enrollment_id"]).first()
    rank = score.groupby(done["assessment_id"]).rank(pct=True)
    return pd.DataFrame(
        {
            "missing_rate": ((due - submitted) / due).where(due > 0),
            "missing_count": due - submitted,
            "late_rate": (early < 0).groupby(own["enrollment_id"]).mean().reindex(course.index),
            "days_early": early.groupby(own["enrollment_id"]).mean().reindex(course.index),
            "score_vs_class": by_student.mean().reindex(course.index),
            "missing_weight": ((due_weight - submitted_weight) / due_weight).where(due_weight > 0),
            "last_missing": (~course.index.to_series().isin(has_last)).astype(float).where(due > 0),
            "handed_in_ahead": snap.ahead.reindex(course.index).fillna(0),
            "last_score_vs_class": newest.reindex(course.index),
            "lowest_score_vs_class": by_student.min().reindex(course.index),
            "score_rank": rank.groupby(done["enrollment_id"]).mean().reindex(course.index),
        }
    )
