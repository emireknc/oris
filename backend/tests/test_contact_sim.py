import numpy as np
import pytest

from app import contact_sim
from app.contact_sim import METHODS, make_students, simulate


@pytest.fixture(scope="module")
def students():
    return make_students(2, seed=1)[0]


def test_nobody_listening_changes_nothing(model_path):
    report = simulate(model_path, classes=2, rates=(0.0,))
    for method in METHODS:
        assert report["methods"][method]["0.0"]["fewer_failures"] == 0


def test_every_method_respects_the_same_limit(model_path):
    report = simulate(model_path, classes=2, rates=(1.0,))
    limit = 100 * contact_sim.BUDGET / 60
    assert all(0 < report["methods"][m]["1.0"]["talked_to"] <= limit + 0.1 for m in METHODS)


def test_a_conversation_changes_only_later_weeks(students):
    for student in students[:60]:
        before, after = student.live(), student.live(6)
        early = [[r for r in term["activity"] if r["week"] <= 6] for term in (before, after)]
        assert early[0] == early[1]
        assert before["attendance"][:6] == after["attendance"][:6]


def test_same_student_same_luck(students):
    assert students[0].live() == students[0].live()
    assert np.array_equal(make_students(2, seed=1)[0][5].level, students[5].level)
