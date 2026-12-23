"""Train on OULAD 2013, evaluate on OULAD 2014, and save the models and the metrics report."""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import Engine

from app.evaluate import flag_metrics, group_metrics, model_metrics
from app.features import FEATURES, FIRST_WEEK, MARKING_DAYS, read_tables
from app.model import SEED, coefficients, fit, join, make_dataset, split

REPORT_WEEKS = (3, 5, 8, 12)
LAST_WEEK = 14  # the simulated term has 14 weeks


def train_all(engine: Engine, model_path: Path, report_path: Path) -> dict:
    with engine.connect() as con:
        tables = read_tables(con, "oulad")
    # Read separately, after the features: demographics are only for the fairness check.
    people = pd.read_sql("SELECT * FROM student_demographics", engine, index_col="student_id")
    # Joined before the split, so a student seen in 2014 in any week is removed from training in every week.
    train, test = split(join([make_dataset(tables, w) for w in range(FIRST_WEEK, LAST_WEEK + 1)]))
    fitted, cv_scores = fit(train)
    models, weeks = {}, {}
    for week in range(FIRST_WEEK, LAST_WEEK + 1):
        models[week] = fitted  # the same model for every week; the week is one of its inputs
        cv_week = {name: scores[week] for name, scores in cv_scores.items()}
        parts = (data.where(data.x["week"] == week) for data in (train, test))
        weeks[week] = _evaluate(fitted, cv_week, *parts, people)

    # The model type is chosen inside the training year only.
    cv_mean = {name: float(np.mean([scores[w] for w in REPORT_WEEKS])) for name, scores in cv_scores.items()}
    chosen = max(cv_mean, key=cv_mean.get)
    report = {
        "data": "OULAD (real, distance learning). Trained on 2013, tested on 2014.",
        "features": FEATURES,
        "marking_days_assumed": MARKING_DAYS,
        "seed": SEED,
        "report_weeks": REPORT_WEEKS,
        "chosen_model": chosen,
        "cv_pr_auc_2013_mean": {name: round(score, 4) for name, score in cv_mean.items()},
        "logistic_coefficients": coefficients(fitted["logistic_regression"]),
        "weeks": weeks,
    }
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"features": FEATURES, "chosen": chosen, "models": models}, model_path)
    report_path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    return report


def _evaluate(models, cv_scores, train, test, people) -> dict:
    y, course = test.y, test.info["course_id"].to_numpy()
    probability = {name: model.predict_proba(test.x)[:, 1] for name, model in models.items()}
    group = people.loc[test.info["student_id"]]
    return {
        "train_students": len(train.x),
        "test_students": len(test.x),
        "train_at_risk_share": round(float(train.y.mean()), 4),
        "test_at_risk_share": round(float(y.mean()), 4),
        "cv_pr_auc_2013": {name: round(score, 4) for name, score in cv_scores.items()},
        "models": {name: model_metrics(y, p, course) for name, p in probability.items()},
        "rule_no_activity_2_weeks": flag_metrics(y, (test.x["active_days_recent"] == 0).to_numpy()),
        "by_module": {name: group_metrics(y, p, test.info["code"]) for name, p in probability.items()},
        "fairness": {
            name: {
                "gender": group_metrics(y, p, group["gender"]),
                "age_band": group_metrics(y, p, group["age_band"]),
                "disability": group_metrics(y, p, group["disability"].map({0: "no", 1: "yes"})),
            }
            for name, p in probability.items()
        },
    }


def summary(report: dict) -> str:
    lines = [f"chosen: {report['chosen_model']}  cv: {report['cv_pr_auc_2013_mean']}"]
    for week in report["report_weeks"]:
        result = report["weeks"][week]
        lines.append(f"week {week}: test n={result['test_students']} at risk={result['test_at_risk_share']}")
        for name, m in [*result["models"].items(), ("rule", result["rule_no_activity_2_weeks"])]:
            top = m.get("top_10_percent", {})
            lines.append(
                f"  {name:20} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f}"
                f" PR={m.get('pr_auc')} ROC={m.get('roc_auc')} ECE={m.get('calibration_error')}"
                f" top10 P={top.get('precision')} R={top.get('recall')}"
            )
    return "\n".join(lines)
