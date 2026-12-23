"""SIMULATED data: a fictional class for the demo. Never used for training or for any reported metric.

Each student follows one of five patterns. The pattern sets a weekly engagement level between 0 and 1, and
activity, submissions, scores and attendance are drawn from it at random with a fixed seed.
"""

from datetime import date

import numpy as np
import pandas as pd

from app.sources.base import COURSE_KEY, SourceBundle, StudentDataSource
from app.weeks import week_of

WEEKS = 14
ATTENDANCE_WEEKS = 13  # week 14 is left open, so that the scanner can fill it in the demo
START = date(2026, 9, 21)
# Dates follow Sakarya University's public 2026-2027 calendar. Week notes are labels only.
LAST_WEEK_NOTE = "Son ders haftası, finaller 28 Aralık'ta başlıyor"
COURSE = {"code": "DEMO101", "term": "2026-Güz"}
TITLE = "Örnek Ders (simüle veri)"
PATTERNS = {"steady": 26, "gradual": 10, "sudden": 8, "recovering": 7, "attends_low_grades": 9}
ASSESSMENTS = [  # external_id, kind, due_day, weight
    ("Quiz 1", "Quiz", 13, 5),
    ("Ödev 1", "Assignment", 20, 10),
    ("Quiz 2", "Quiz", 34, 5),
    ("Ödev 2", "Assignment", 41, 10),
    ("Vize", "Midterm", 53, 40),
    ("Quiz 3", "Quiz", 55, 5),
    ("Ödev 3", "Assignment", 62, 10),
    ("Quiz 4", "Quiz", 76, 5),
    ("Ödev 4", "Assignment", 90, 10),
]


def engagement(pattern: str, rng: np.random.Generator) -> np.ndarray:
    """Engagement for weeks 1 to 14."""
    week = np.arange(1, WEEKS + 1)
    base = rng.uniform(0.7, 0.95)
    if pattern == "gradual":
        start = rng.integers(3, 6)
        level = base - 0.11 * np.clip(week - start, 0, None)
    elif pattern == "sudden":
        level = np.where(week < rng.integers(5, 10), base, 0.03)
    elif pattern == "recovering":
        low = rng.integers(3, 5)
        level = np.where((week >= low) & (week < low + 4), 0.15, base)
    elif pattern == "attends_low_grades":
        level = np.full(WEEKS, rng.uniform(0.45, 0.65))
    else:
        level = np.full(WEEKS, base)
    return np.clip(level + rng.normal(0, 0.04, WEEKS), 0.02, 1)


class SimulatedSource(StudentDataSource):
    name = "simulated"

    def __init__(self, seed: int = 401):
        self.seed = seed

    def patterns(self) -> dict[str, str]:
        """Pattern per student, for tests only. It is never stored or shown."""
        rng = np.random.default_rng(self.seed)
        names = rng.permutation([name for name, size in PATTERNS.items() for _ in range(size)])
        return {f"SIM-{i:03d}": str(name) for i, name in enumerate(names, start=1)}

    def load(self) -> SourceBundle:
        rng, exam_rng = np.random.default_rng(self.seed + 1), np.random.default_rng(self.seed + 2)
        activity, submissions, attendance = [], [], []
        for student, pattern in self.patterns().items():
            level = engagement(pattern, rng)
            activity += self._activity(student, level, rng)
            submissions += self._submissions(student, pattern, level, rng)
            submissions += self._midterm(student, pattern, level, exam_rng)
            attendance += self._attendance(student, pattern, level, rng)

        students = pd.DataFrame({"pseudonym": list(self.patterns())})
        return SourceBundle(
            courses=pd.DataFrame([{**COURSE, "title": TITLE, "length_days": 7 * WEEKS, "start_date": START}]),
            students=students.assign(gender=None, age_band=None, disability=None),
            enrollments=students.assign(
                **COURSE, registered_day=-7, unregistered_day=None, final_result=None
            ),
            weekly_activity=pd.DataFrame(activity).assign(**COURSE),
            assessments=pd.DataFrame(
                ASSESSMENTS, columns=["external_id", "kind", "due_day", "weight"]
            ).assign(**COURSE)[[*COURSE_KEY, "external_id", "kind", "due_day", "weight"]],
            submissions=pd.DataFrame(submissions).assign(**COURSE),
            attendance=pd.DataFrame(attendance).assign(**COURSE),
        )

    @staticmethod
    def _activity(student, level, rng) -> list[dict]:
        rows = []
        for week, value in enumerate(level, start=1):
            days = np.flatnonzero(rng.random(7) < value * 0.65)
            if len(days) == 0:
                continue  # a missing week means no activity
            clicks = int(rng.poisson(4 + 18 * value, len(days)).sum()) + len(days)
            rows.append(
                {
                    "pseudonym": student,
                    "week": week,
                    "clicks": clicks,
                    "material_clicks": int(rng.binomial(clicks, 0.55)),
                    "active_days": len(days),
                    "last_active_day": 7 * (week - 1) + int(days[-1]),
                }
            )
        return rows

    @staticmethod
    def _submissions(student, pattern, level, rng) -> list[dict]:
        rows = []
        for external_id, kind, due_day, _weight in ASSESSMENTS:
            if kind == "Midterm":
                continue
            value = level[week_of(due_day) - 1]
            if rng.random() > min(1, 0.15 + 1.2 * value):
                continue
            centre = 42 if pattern == "attends_low_grades" else 35 + 48 * value
            rows.append(
                {
                    "pseudonym": student,
                    "external_id": external_id,
                    "submitted_day": due_day - round(rng.normal(5 * value - 1.5, 1.5)),
                    "score": float(np.clip(round(rng.normal(centre, 8)), 0, 100)),
                    "is_banked": False,
                }
            )
        return rows

    @staticmethod
    def _midterm(student, pattern, level, rng) -> list[dict]:
        """A hard exam: the class average is clearly below that of the quizzes and assignments."""
        value = level[:8].mean()  # preparation during the term so far
        score = rng.normal(22 if pattern == "attends_low_grades" else 12 + 45 * value, 9)
        if rng.random() > min(0.98, 0.5 + level[7]):
            return []
        name, day = next((name, due) for name, kind, due, _ in ASSESSMENTS if kind == "Midterm")
        score = float(np.clip(round(score), 0, 100))
        row = {"external_id": name, "submitted_day": day, "score": score, "is_banked": False}
        return [{"pseudonym": student, **row}]

    @staticmethod
    def _attendance(student, pattern, level, rng) -> list[dict]:
        rows = []
        for week, value in enumerate(level[:ATTENDANCE_WEEKS], start=1):
            present = 0.96 if pattern == "attends_low_grades" else min(0.97, 0.1 + value)
            status = "present" if rng.random() < present else "excused" if rng.random() < 0.1 else "absent"
            rows.append({"pseudonym": student, "week": week, "status": status, "recorded_by": "simulated"})
        return rows
