import pandas as pd

from app.robustness import exams
from tests.test_model import fake_dataset


def test_exams_never_share_students_or_look_ahead():
    info = fake_dataset().info
    info["code"] = pd.Series(["AAA", "BBB", "CCC"] * len(info), dtype=str).iloc[: len(info)].to_numpy()
    found = exams(info)
    assert len(found) == 4 + 3
    for name, (train, test) in found.items():
        assert train.any() and test.any(), name
        assert not set(info.loc[train, "student_id"]) & set(info.loc[test, "student_id"]), name
        assert info.loc[train, "term"].max() < info.loc[test, "term"].min(), name
    train, test = found["2013 without BBB -> BBB 2014"]
    assert "BBB" not in set(info.loc[train, "code"])
    assert set(info.loc[test, "code"]) == {"BBB"}
