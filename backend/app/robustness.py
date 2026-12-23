"""Test the chosen model on many different divisions of the real data, without changing it.

Each exam trains a new copy of the same model with the same settings. No student is ever in both parts.
Nothing is chosen from these results; they show how much the quality depends on the term and the course.
"""

import pandas as pd
from sklearn.metrics import roc_auc_score
from sqlalchemy import Engine

from app.evaluate import top_share_metrics
from app.features import FIRST_WEEK, read_tables
from app.model import Dataset, estimators, join, make_dataset
from app.train import LAST_WEEK, REPORT_WEEKS


def exams(info: pd.DataFrame) -> dict[str, tuple[pd.Series, pd.Series]]:
    """Name -> rows for training, rows for testing."""
    term, year, code = info["term"], info["term"].str[:4], info["code"]
    found = {
        "2013B -> 2013J": (term == "2013B", term == "2013J"),
        "2013 -> 2014B": (year == "2013", term == "2014B"),
        "2013 -> 2014J": (year == "2013", term == "2014J"),
        "2013 and 2014B -> 2014J": (term != "2014J", term == "2014J"),
    }
    for course in sorted(code.unique()):
        # Next year and a course the model has never seen.
        found[f"2013 without {course} -> {course} 2014"] = (
            (year == "2013") & (code != course),
            (year == "2014") & (code == course),
        )
    return {
        name: (train & ~info["student_id"].isin(info.loc[test, "student_id"]), test)
        for name, (train, test) in found.items()
    }


def run_exam(data: Dataset, train_rows: pd.Series, test_rows: pd.Series) -> dict:
    train, test = data.where(train_rows), data.where(test_rows)
    model = estimators()["gradient_boosting"].fit(train.x, train.y)
    weeks = {}
    for week in REPORT_WEEKS:
        part = test.where(test.x["week"] == week)
        p = model.predict_proba(part.x)[:, 1]
        top = top_share_metrics(part.y, p, part.info["course_id"].to_numpy())
        weeks[week] = {
            "students": len(part.x),
            "at_risk_share": round(float(part.y.mean()), 4),
            "top_10_percent_precision": top["precision"],
            "roc_auc": round(float(roc_auc_score(part.y, p)), 4),
        }
    return weeks


def run(engine: Engine) -> dict:
    with engine.connect() as con:
        tables = read_tables(con, "oulad")
    data = join([make_dataset(tables, week) for week in range(FIRST_WEEK, LAST_WEEK + 1)])
    results = {name: run_exam(data, *rows) for name, rows in exams(data.info).items()}
    return {"data": "OULAD (real, distance learning)", "model": "gradient_boosting", "exams": results}
