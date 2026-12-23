import numpy as np
import pandas as pd

from app.evaluate import calibration_bins, flag_metrics, top_share_metrics
from app.features import FEATURES
from app.model import LOWERS_RISK, RAISES_RISK, Dataset, fit, join, make_dataset, split
from tests.test_features import make_tables


def fake_dataset(rows=2000):
    rng = np.random.default_rng(1)
    y = rng.integers(0, 2, rows)
    x = pd.DataFrame(rng.normal(size=(rows, len(FEATURES))) + y[:, None], columns=FEATURES)
    x["week"] = rng.integers(3, 5, rows).astype(float)
    x[RAISES_RISK] = x[RAISES_RISK].abs() + y[:, None]
    x[LOWERS_RISK] *= -1
    x.loc[::3, "score_vs_class"] = np.nan
    info = pd.DataFrame(
        {
            "student_id": rng.integers(0, 1500, rows),
            "term": rng.choice(["2013B", "2013J", "2014B", "2014J"], rows),
            "final_result": np.where(y == 1, "Fail", "Pass"),
        }
    )
    return Dataset(x, info)


def test_split_by_year_without_shared_students():
    data = fake_dataset()
    train, test = split(data)
    assert set(train.info["term"].str[:4]) == {"2013"}
    assert set(test.info["term"].str[:4]) == {"2014"}
    assert not set(train.info["student_id"]) & set(test.info["student_id"])
    shared = data.info["term"].str.startswith("2013") & data.info["student_id"].isin(test.info["student_id"])
    assert shared.any()  # the rule had something to remove
    assert len(test.x) == data.info["term"].str.startswith("2014").sum()


def test_models_only_receive_the_allowed_features():
    train, test = split(fake_dataset())
    models, cv_scores = fit(train)
    for name, model in models.items():
        assert list(model.feature_names_in_) == FEATURES
        p = model.predict_proba(test.x)[:, 1]
        assert ((p >= 0) & (p <= 1)).all()
        assert set(cv_scores[name]) == {3, 4}
        assert min(cv_scores[name].values()) > 0.8  # the fake classes are easy to separate


def test_more_missing_work_never_lowers_the_risk():
    train, test = split(fake_dataset())
    model = fit(train)[0]["gradient_boosting"]
    before = model.predict_proba(test.x)[:, 1]
    worse = test.x.assign(missing_count=test.x["missing_count"] + 2, score_rank=test.x["score_rank"] - 2)
    assert (model.predict_proba(worse)[:, 1] >= before - 1e-9).all()


def test_a_test_year_student_is_removed_from_training_in_every_week():
    data = fake_dataset()
    early, late = (data.where(data.x["week"] == week) for week in (3, 4))
    train, test = split(join([early, late]))
    assert not set(train.info["student_id"]) & set(test.info["student_id"])


def test_withdrawn_students_without_a_date_are_left_out():
    tables = make_tables()
    tables.enrollments.loc[1, "final_result"] = "Withdrawn"  # student 2, no unregistration day
    data = make_dataset(tables, 3)
    assert list(data.x.index) == [1, 4]
    assert list(data.y) == [0, 1]


def test_flag_metrics():
    m = flag_metrics(np.array([1, 1, 0, 0]), np.array([True, False, True, False]))
    assert m["confusion"] == {"tn": 1, "fp": 1, "fn": 1, "tp": 1}
    assert (m["precision"], m["recall"], m["f1"]) == (0.5, 0.5, 0.5)


def test_top_share_is_taken_within_each_course():
    p = np.concatenate([np.linspace(0.9, 1, 10), np.linspace(0, 0.1, 10)])
    y = np.zeros(20, dtype=int)
    y[[9, 19]] = 1  # the highest-risk student of each course
    m = top_share_metrics(y, p, np.repeat([1, 2], 10))
    assert (m["students"], m["precision"], m["recall"]) == (2, 1, 1)


def test_calibration_bins_cover_everyone():
    p = np.array([0, 0.05, 0.55, 1.0])
    bins = calibration_bins(np.array([0, 0, 1, 1]), p)
    assert sum(b["students"] for b in bins) == 4
    assert [b["from"] for b in bins] == [0.0, 0.5, 0.9]
