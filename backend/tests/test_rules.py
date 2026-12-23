import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from app.explain import GROUPS, explain, sentence
from app.features import FEATURES
from app.rules import AttendanceRule, attendance_indicator, combine, suggested_support

RULE = AttendanceRule()
P, A, E = "present", "absent", "excused"


@pytest.mark.parametrize(
    ("statuses", "level"),
    [
        ([], None),
        ([E, E], None),
        ([P, P, A], "low"),
        ([P, A, A], "medium"),
        ([A, A, A], "high"),
        ([A, A, E, A], "high"),  # an excused week neither counts nor breaks the row
        ([A, A, A, P, P, P, P, P, P, P, P, P], "medium"),  # back in class, 25% absent overall
        ([A, P, P, P], "low"),  # too few weeks for a rate
        ([A, P, A, P, P], "high"),
    ],
)
def test_attendance_levels(statuses, level):
    assert attendance_indicator(statuses, RULE)[0] == level


def test_attendance_reason_matches_the_data():
    assert attendance_indicator([P, A, A], RULE)[1] == "Son 2 derse üst üste katılmadı"
    assert attendance_indicator([A, P, A, P, P], RULE)[1] == "Yoklaması alınan 5 dersin 2 tanesine katılmadı"


def test_rule_is_configurable_and_checked():
    assert attendance_indicator([P, A, A], AttendanceRule(row_medium=3, row_high=4))[0] == "low"
    with pytest.raises(ValidationError):
        AttendanceRule(row_medium=4, row_high=3)


@pytest.mark.parametrize(
    ("probability", "attendance", "level"),
    [
        (0.1, None, "low"),
        (0.1, "medium", "medium"),
        (0.1, "high", "medium"),  # attendance alone raises by one step only
        (0.5, "low", "medium"),
        (0.6, "high", "high"),
        (0.7, "low", "high"),  # good attendance never hides a high score
    ],
)
def test_combined_level(probability, attendance, level):
    assert combine(probability, attendance) == level


def student(**changes):
    typical = dict.fromkeys(FEATURES, 0.0) | {
        "active_days_last_week": 3, "active_days_recent": 6, "days_since_active": 1, "score_vs_class": 5,
    }  # fmt: skip
    return typical | changes


def test_support_follows_the_strongest_reason():
    low = sentence("scores", pd.Series(student(score_vs_class=-20)))
    assert suggested_support([low, "Son 2 haftadır sisteme girmedi"]) == "lesson"
    assert suggested_support(["Son 2 haftadır sisteme girmedi", low]) == suggested_support([]) == "talk"


def test_groups_cover_every_feature_once():
    assert sorted([*sum(GROUPS.values(), []), "week"]) == sorted(FEATURES)


@pytest.mark.parametrize(
    ("group", "values", "text"),
    [
        ("recency", {"active_days_recent": 0, "active_days_last_week": 0}, "Son 2 haftadır sisteme girmedi"),
        ("recency", {}, None),
        (
            "activity",
            {"clicks_vs_class": np.log(0.4)},
            "Son 2 haftadaki etkinliği sınıf ortancasının %60 altında",
        ),
        ("trend", {"own_trend": np.log(0.5)}, "Etkinliği kendi önceki haftalarına göre %50 azaldı"),
        ("trend", {"own_trend": 1}, None),
        ("missing", {"missing_count": 2, "missing_rate": 0.5}, "Süresi dolan 4 çalışmadan 2 tanesi eksik"),
        ("timing", {"late_rate": np.nan}, None),
        ("scores", {"score_vs_class": -18.2}, "Açıklanan notları sınıf ortalamasının 18 puan altında"),
        ("scores", {"score_vs_class": 10}, None),
        ("scores", {"score_vs_class": np.nan}, None),
    ],
)
def test_sentences(group, values, text):
    assert sentence(group, pd.Series(student(**values))) == text


class MissingWorkModel:
    """The score depends on missing work only."""

    def predict_proba(self, x):
        p = 0.2 + 0.2 * x["missing_count"].to_numpy()
        return np.column_stack([1 - p, p])


def test_only_reasons_that_move_the_score_are_given():
    x = pd.DataFrame([student(), student(), student(missing_count=2, missing_rate=1, score_vs_class=-30)])
    reasons = explain(MissingWorkModel(), x, pd.Series(1, index=x.index))
    assert reasons == [[], [], ["Süresi dolan 2 çalışmadan 2 tanesi eksik"]]
