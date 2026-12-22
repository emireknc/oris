"""Score every student of a source for every week and store the result."""

from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd
from sqlalchemy import Connection, delete, insert, select

from app.explain import explain
from app.features import build_features, read_tables
from app.models import Attendance, Course, Enrollment, RiskScore, Setting
from app.rules import AttendanceRule, attendance_indicator, combine
from app.weeks import week_of


@lru_cache(maxsize=2)
def load_models(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"{path} not found. Run: python -m app.cli train")
    return joblib.load(path)


def read_rule(con: Connection) -> AttendanceRule:
    value = con.scalar(select(Setting.value).where(Setting.key == "attendance_rule"))
    return AttendanceRule(**(value or {}))


def score_source(con: Connection, source: str, model_path: Path) -> int:
    """Replace all risk scores of a source. Week N uses only data up to the end of week N."""
    saved = load_models(model_path)
    rule = read_rule(con)
    tables = read_tables(con, source)
    course = tables.enrollments.set_index("enrollment_id")["course_id"]
    length = pd.read_sql(select(Course.id, Course.length_days).where(Course.source == source), con)
    last_week = course.map(length.set_index("id")["length_days"].map(lambda days: week_of(days - 1)))
    of_source = (
        select(Enrollment.id).join(Course, Course.id == Enrollment.course_id).where(Course.source == source)
    )
    attendance = pd.read_sql(
        select(Attendance.enrollment_id, Attendance.week, Attendance.status)
        .where(Attendance.enrollment_id.in_(of_source))
        .order_by(Attendance.week),
        con,
    )

    rows = []
    for week, models in saved["models"].items():
        x = build_features(tables, week)[saved["features"]]
        x = x[last_week.loc[x.index] >= week]
        if x.empty:
            continue
        model = models[saved["chosen"]]
        reasons = explain(model, x, course.loc[x.index])
        recorded = attendance[attendance["week"] <= week].groupby("enrollment_id")["status"].agg(list)
        for index, probability, texts in zip(x.index, model.predict_proba(x)[:, 1], reasons, strict=True):
            level, attendance_reason = attendance_indicator(recorded.get(index, []), rule)
            rows.append(
                {
                    "enrollment_id": int(index),
                    "week": week,
                    "probability": float(probability),
                    "attendance_level": level,
                    "attendance_reason": attendance_reason,
                    "combined_level": combine(probability, level),
                    "reasons": texts,
                    "model_version": saved["chosen"],
                }
            )
    con.execute(delete(RiskScore).where(RiskScore.enrollment_id.in_(of_source)))
    if rows:
        con.execute(insert(RiskScore), rows)
    return len(rows)
