"""SIMULATED what-if: a lecturer talks to students during the term. Who gets reached in time?

This does NOT show that talking to students works. Whether a student listens, and how much that helps, are
assumptions written below. The comparison only shows how much the choice of students matters when every method
has the same number of conversations. The risk model is the real one, trained on OULAD.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from app.explain import explain
from app.features import Tables, build_features
from app.rules import LEVELS, AttendanceRule, attendance_indicator, combine, suggested_support
from app.scoring import load_models
from app.sources.simulated import ASSESSMENTS, PATTERNS, WEEKS, SimulatedSource, engagement
from app.weeks import week_of

# Assumptions, fixed before the first run and not adjusted to the results.
CLASSES = 30
CONTACT_WEEKS = range(3, 13)  # one round of conversations at the end of each of these weeks
CONTACTS_PER_WEEK = 2
BUDGET = CONTACTS_PER_WEEK * len(CONTACT_WEEKS)
RESULTS_WEEK = 10  # midterm results are known: "waiting for the exam" spends the whole budget here
LISTEN_RATES = (0.2, 0.4, 0.6)
TARGET = 0.85  # a student who listens moves half of the way to this engagement, from the next week on
EFFECT = 0.5
# Added after the first run, with the same effect size: extra teaching instead of a talk. They then move
# half of the way to the scores of a student at TARGET, in every later exam and piece of work.
# The "matched" methods choose between the two with `rules.suggested_support`, the rule of the interface.
GOOD_SCORES = {"midterm": 12 + 45 * TARGET, "other": 35 + 48 * TARGET}
WEIGHTS = {"coursework": 0.2, "midterm": 0.3, "final": 0.5}
PASS_GRADE = 50
METHODS = ("random", "inactive_rule", "after_midterm", "oris", "random_matched", "oris_matched")

NAMES = [name for name, *_ in ASSESSMENTS]
KINDS = {name: kind for name, kind, *_ in ASSESSMENTS}
DUE = {name: due for name, _, due, _ in ASSESSMENTS}
WEIGHT = {name: weight for name, *_, weight in ASSESSMENTS}


class Student:
    """The random draws belong to the student, so the same student has the same luck under every method."""

    def __init__(self, seed: int, number: int, pattern: str):
        self.key, self.pattern = [seed, number], pattern
        rng = np.random.default_rng([*self.key, 0])
        self.level = engagement(pattern, rng)
        self.listens_below = rng.random()
        self.final_luck, self.final_shows_up = rng.normal(0, 8), rng.random()

    def live(self, talk_week: int | None = None, support: str = "talk") -> dict:
        """The whole term, optionally changed by a talk or a lesson at the end of `talk_week`."""
        level, helped = self.level.copy(), 0.0
        lesson = bool(talk_week) and support == "lesson"
        if talk_week and not lesson:
            level[talk_week:] += EFFECT * np.clip(TARGET - level[talk_week:], 0, None)
            helped = EFFECT * (WEEKS - talk_week) / WEEKS
        rngs = [np.random.default_rng([*self.key, i]) for i in range(1, 5)]
        source = SimulatedSource
        work = source._submissions("", self.pattern, level, rngs[1])
        work += source._midterm("", self.pattern, level, rngs[2])
        if lesson:
            for row in work:
                if week_of(DUE[row["external_id"]]) > talk_week:
                    good = GOOD_SCORES["midterm" if KINDS[row["external_id"]] == "Midterm" else "other"]
                    row["score"] += EFFECT * max(0, good - row["score"])
        attendance = source._attendance("", self.pattern, level, rngs[3])
        return {
            "activity": source._activity("", level, rngs[0]),
            "work": work,
            "attendance": [row["status"] for row in attendance],
            "passed": self._grade(work, level, helped, lesson) >= PASS_GRADE,
        }

    def _grade(self, work: list[dict], level: np.ndarray, helped: float, lesson: bool) -> float:
        score = {row["external_id"]: row["score"] for row in work}
        coursework = [name for name in NAMES if KINDS[name] != "Midterm"]
        total = sum(WEIGHT[name] for name in coursework)
        parts = {"coursework": sum(WEIGHT[name] * score.get(name, 0) for name in coursework) / total}
        parts["midterm"] = score.get("Vize", 0)
        centre = 35 + 48 * level.mean()
        if self.pattern == "attends_low_grades":
            centre = 42 + helped * max(0, centre - 42)
        if lesson:
            centre += EFFECT * max(0, GOOD_SCORES["other"] - centre)
        takes_exam = self.final_shows_up <= min(0.98, 0.5 + level[-1])
        parts["final"] = float(np.clip(centre + self.final_luck, 0, 100)) if takes_exam else 0
        return sum(WEIGHTS[name] * value for name, value in parts.items())


def make_students(classes: int, seed: int) -> tuple[list[Student], np.ndarray]:
    patterns = [name for name, size in PATTERNS.items() for _ in range(size)]
    students = [Student(seed, i, pattern) for i, pattern in enumerate(patterns * classes)]
    return students, np.repeat(np.arange(classes), len(patterns))


def _tables(terms: list[dict], classes: np.ndarray, week: int) -> Tables:
    """What the system could have stored by the end of the week."""
    ids = {name: i for i, name in enumerate(NAMES)}
    activity = [
        {**r, "enrollment_id": i} for i, t in enumerate(terms) for r in t["activity"] if r["week"] <= week
    ]
    work = [
        {**r, "enrollment_id": i, "assessment_id": classes[i] * 100 + ids[r["external_id"]]}
        for i, term in enumerate(terms)
        for r in term["work"]
    ]
    people = pd.DataFrame({"enrollment_id": range(len(terms)), "course_id": classes})
    assessments = [
        {"assessment_id": c * 100 + ids[name], "course_id": c, "kind": kind, "due_day": due, "weight": weight}
        for c in np.unique(classes)
        for name, kind, due, weight in ASSESSMENTS
    ]
    return Tables(
        people.assign(registered_day=-7, unregistered_day=np.nan),
        pd.DataFrame(activity),
        pd.DataFrame(assessments),
        pd.DataFrame(work),
    )


def _support(chosen: list[int], week, terms, classes, models) -> dict[int, str]:
    """Talk or lesson for each chosen student, from the strongest reason shown in the interface."""
    x = build_features(_tables(terms, classes, week), week)[models["features"]]
    reasons = explain(models["models"][week][models["chosen"]], x, pd.Series(classes, index=x.index))
    by_student = dict(zip(x.index, reasons, strict=True))
    return {i: suggested_support(by_student[i]) for i in chosen}


def _candidates(method, week, terms, classes, models, luck) -> list[int]:
    """Students the method would talk to at the end of the week, most urgent first."""
    everyone = range(len(terms))
    if method.startswith("random"):
        return sorted(everyone, key=lambda i: luck[week, i])
    if method == "after_midterm":
        if week != RESULTS_WEEK:
            return []
        marks = [next((r["score"] for r in t["work"] if r["external_id"] == "Vize"), -1) for t in terms]
        return sorted(everyone, key=lambda i: (marks[i], luck[week, i]))
    x = build_features(_tables(terms, classes, week), week)[models["features"]]
    if method == "inactive_rule":
        silent = x.index[x["active_days_recent"] == 0]
        return sorted(silent, key=lambda i: luck[week, i])
    probability = models["models"][week][models["chosen"]].predict_proba(x)[:, 1]
    rank = {}
    for i, p in zip(x.index, probability, strict=True):
        attendance, _ = attendance_indicator(terms[i]["attendance"][:week], AttendanceRule())
        level = LEVELS.index(combine(p, attendance))
        if level > 0:
            rank[i] = (-level, -p)
    return sorted(rank, key=rank.get)


def run_term(
    method, listen_rate, students, classes, untouched, models, luck
) -> tuple[list[dict], dict[int, int]]:
    terms, talks = list(untouched), {}
    for week in CONTACT_WEEKS:
        places = dict.fromkeys(np.unique(classes), BUDGET if method == "after_midterm" else CONTACTS_PER_WEEK)
        chosen = []
        for i in _candidates(method, week, terms, classes, models, luck):
            if i in talks or places[classes[i]] == 0:
                continue
            places[classes[i]] -= 1
            talks[i] = week
            chosen.append(i)
        matched = method.endswith("_matched")
        support = _support(chosen, week, terms, classes, models) if matched and chosen else {}
        for i in chosen:
            if students[i].listens_below < listen_rate:
                terms[i] = students[i].live(week, support.get(i, "talk"))
    return terms, talks


def simulate(model_path: Path, classes: int = CLASSES, rates=LISTEN_RATES, seed: int = 2026) -> dict:
    models = load_models(model_path)
    students, group = make_students(classes, seed)
    luck = np.random.default_rng(seed).random((WEEKS + 1, len(students)))
    untouched = [s.live() for s in students]
    would_fail = np.array([not t["passed"] for t in untouched])
    share = 100 / len(students)

    results = {}
    for method in METHODS:
        for rate in rates:
            terms, talks = run_term(method, rate, students, group, untouched, models, luck)
            fails = np.array([not t["passed"] for t in terms])
            talked = np.zeros(len(students), bool)
            talked[list(talks)] = True
            listened = talked & np.array([s.listens_below < rate for s in students])
            fewer = [(would_fail[group == c].mean() - fails[group == c].mean()) * 100 for c in range(classes)]
            results.setdefault(method, {})[str(rate)] = {
                "talked_to": round(talked.sum() * share, 1),
                "talked_to_who_would_fail": round((talked & would_fail).sum() * share, 1),
                "of_these_listened": round((listened & would_fail).sum() * share, 1),
                "of_these_passed": round((listened & would_fail & ~fails).sum() * share, 1),
                "failed_in_the_end": round(fails.sum() * share, 1),
                "fewer_failures": round(float(np.mean(fewer)), 1),
                "margin_95": round(1.96 * float(np.std(fewer, ddof=1)) / classes**0.5, 1),
                "median_week": float(np.median([talks[i] for i in talks if would_fail[i]] or [0])),
            }
    return {
        "data": "SIMULATED students and SIMULATED reactions. Not evidence that conversations work.",
        "unit": "students per 100, averaged over the classes",
        "assumptions": {
            "classes": classes,
            "students_per_class": len(students) // classes,
            "most_conversations_per_class": BUDGET,
            "contact_weeks": [CONTACT_WEEKS[0], CONTACT_WEEKS[-1]],
            "after_midterm_week": RESULTS_WEEK,
            "effect": f"engagement moves {EFFECT:.0%} of the way to {TARGET} from the next week",
            "pass_grade": PASS_GRADE,
            "weights": WEIGHTS,
            "seed": seed,
        },
        "failures_without_contact": round(would_fail.sum() * share, 1),
        "methods": results,
    }
