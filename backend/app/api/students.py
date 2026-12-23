"""Course overview, ranked list, student detail and intervention log.

Every answer is limited to the selected week, so replaying the term never shows the future.
"""

from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy import case, func, select, update

from app.api.deps import (
    Advisor,
    Db,
    Lecturer,
    Teaching,
    Week,
    audit,
    check_access,
    check_week,
    get_enrollment,
    last_week,
    read_midterm_week,
)
from app.api.referrals import as_dict as referral_dict
from app.features import FIRST_WEEK, SITTING, read_tables, snapshot_at
from app.models import (
    Assessment,
    Attendance,
    Course,
    CourseAccess,
    Enrollment,
    Intervention,
    Referral,
    RiskScore,
    Student,
    User,
    WeeklyActivity,
    now,
)
from app.rules import LEVELS, suggested_support
from app.sources.simulated import LAST_WEEK_NOTE, WEEKS, SimulatedSource
from app.weeks import cutoff_day

router = APIRouter()


@router.get("/courses")
def courses(db: Db, user: Teaching):
    midterm, finals = {read_midterm_week(db): "Vize haftası"}, {WEEKS: LAST_WEEK_NOTE}
    rows = db.scalars(select(Course).join(CourseAccess).where(CourseAccess.user_id == user.id))
    return [
        {
            "id": c.id,
            "code": c.code,
            "term": c.term,
            "title": c.title,
            "source": c.source,
            "start_date": c.start_date,
            "first_week": FIRST_WEEK,
            "last_week": last_week(c),
            "week_notes": midterm | (finals if c.source == SimulatedSource.name else {}),
        }
        for c in rows
    ]


def _attendance_rates(db, course_id: int, week: int) -> dict[int, float]:
    """Share of present students per week. Excused students are not counted."""
    present = func.sum(case((Attendance.status == "present", 1.0), else_=0.0))
    rows = db.execute(
        select(Attendance.week, present / func.count())
        .join(Enrollment, Enrollment.id == Attendance.enrollment_id)
        .where(Enrollment.course_id == course_id, Attendance.week <= week, Attendance.status != "excused")
        .group_by(Attendance.week)
    )
    return {w: float(rate) for w, rate in rows}


@router.get("/courses/{course_id}/overview")
def overview(course_id: int, week: Week, db: Db, user: Teaching):
    course = check_access(db, user, course_id)
    check_week(course, week)
    levels: dict[int, dict[str, int]] = {}
    for w, level, count in db.execute(
        select(RiskScore.week, RiskScore.combined_level, func.count())
        .join(Enrollment, Enrollment.id == RiskScore.enrollment_id)
        .where(Enrollment.course_id == course_id, RiskScore.week <= week)
        .group_by(RiskScore.week, RiskScore.combined_level)
    ):
        levels.setdefault(w, dict.fromkeys(LEVELS, 0))[level] = count
    students = db.scalar(select(func.count()).where(Enrollment.course_id == course_id))
    active_days = dict(
        db.execute(
            select(WeeklyActivity.week, func.sum(WeeklyActivity.active_days))
            .join(Enrollment, Enrollment.id == WeeklyActivity.enrollment_id)
            .where(Enrollment.course_id == course_id, WeeklyActivity.week.between(1, week))
            .group_by(WeeklyActivity.week)
        ).all()
    )
    attendance = _attendance_rates(db, course_id, week)
    return {
        "week": week,
        "week_end": course.start_date and course.start_date + timedelta(days=cutoff_day(week)),
        "students": students,
        "levels": levels.get(week, dict.fromkeys(LEVELS, 0)),
        "attendance_recorded": week in attendance,
        "weeks": [
            {
                "week": w,
                "levels": levels.get(w),  # no score before week 3
                "attendance_rate": attendance.get(w),
                "active_days": round(active_days.get(w, 0) / students, 2) if students else 0,
            }
            for w in range(1, week + 1)
        ],
    }


def _score(row: RiskScore | None):
    if row is None:
        return None
    return {
        "probability": round(row.probability, 3),
        "level": row.combined_level,
        "support": None if row.combined_level == "low" else suggested_support(row.reasons),
        "attendance_level": row.attendance_level,
        "attendance_reason": row.attendance_reason,
        "reasons": row.reasons,
    }


@router.get("/courses/{course_id}/students")
def ranked_students(course_id: int, week: Week, db: Db, user: Advisor):
    """Highest combined level first, then highest model score."""
    course = check_access(db, user, course_id)
    check_week(course, week)
    rows = db.execute(
        select(RiskScore, Student.pseudonym)
        .join(Enrollment, Enrollment.id == RiskScore.enrollment_id)
        .join(Student, Student.id == Enrollment.student_id)
        .where(Enrollment.course_id == course_id, RiskScore.week.in_([week, week - 1]))
    ).all()
    before = {score.enrollment_id: score for score, _ in rows if score.week == week - 1}
    contacts = dict(
        db.execute(
            select(Intervention.enrollment_id, func.max(Intervention.contacted_on))
            .join(Enrollment, Enrollment.id == Intervention.enrollment_id)
            .where(Enrollment.course_id == course_id)
            .group_by(Intervention.enrollment_id)
        ).all()
    )
    referrals = {
        r.enrollment_id: "closed" if r.closed_at else "open"
        for r in db.scalars(
            select(Referral).join(Enrollment).where(Enrollment.course_id == course_id).order_by(Referral.id)
        )
    }
    result = []
    for score, pseudonym in rows:
        if score.week != week:
            continue
        previous = before.get(score.enrollment_id)
        result.append(
            {
                "id": score.enrollment_id,
                "pseudonym": pseudonym,
                **_score(score),
                "change": round(score.probability - previous.probability, 3) if previous else None,
                "previous_level": previous.combined_level if previous else None,
                "last_contact": contacts.get(score.enrollment_id),
                "referral": referrals.get(score.enrollment_id),
            }
        )
    result.sort(key=lambda s: (-LEVELS.index(s["level"]), -s["probability"], s["pseudonym"]))
    audit(db, user, "view_student_list", f"course={course_id} week={week}")
    db.commit()
    return result


@router.get("/courses/{course_id}/contacts")
def contacted_students(course_id: int, week: Week, db: Db, user: Teaching):
    """Everyone with a contact note, latest contact first. The level is the one of the selected week."""
    course = check_access(db, user, course_id)
    check_week(course, week)
    query = (
        select(Intervention, User.username, Student.pseudonym, RiskScore.combined_level)
        .join(User, User.id == Intervention.user_id)
        .join(Enrollment, Enrollment.id == Intervention.enrollment_id)
        .join(Student, Student.id == Enrollment.student_id)
        .outerjoin(RiskScore, (RiskScore.enrollment_id == Enrollment.id) & (RiskScore.week == week))
        .where(Enrollment.course_id == course_id)
        .order_by(Intervention.contacted_on.desc(), Intervention.id.desc())
    )
    if user.role == "lecturer":
        query = query.where(Enrollment.id.in_(select(Referral.enrollment_id)))
    students: dict[int, dict] = {}
    for contact, by, pseudonym, level in db.execute(query):
        student = students.setdefault(
            contact.enrollment_id,
            {"id": contact.enrollment_id, "pseudonym": pseudonym, "level": level, "contacts": []},
        )
        student["contacts"].append(_contact(contact, by))
    audit(db, user, "view_contacts", f"course={course_id}")
    db.commit()
    return list(students.values())


@router.get("/students/{enrollment_id}")
def student_detail(enrollment_id: int, week: Week, db: Db, user: Teaching):
    enrollment, course = get_enrollment(db, user, enrollment_id)
    check_week(course, week)
    # The same snapshot the features use, so this page cannot show more than the model was allowed to see.
    snap = snapshot_at(read_tables(db.connection(), course.source), week)
    classmates = snap.enrollments.loc[snap.enrollments["course_id"] == course.id, "enrollment_id"]
    activity = snap.activity[snap.activity["enrollment_id"].isin(classmates)]
    own = activity[activity["enrollment_id"] == enrollment_id].set_index("week")
    class_totals = activity.groupby("week")[["clicks", "active_days"]].sum() / max(len(classmates), 1)

    attendance = dict(
        db.execute(
            select(Attendance.week, Attendance.status).where(
                Attendance.enrollment_id == enrollment_id, Attendance.week <= week
            )
        ).all()
    )
    class_attendance = _attendance_rates(db, course.id, week)
    scores = {
        s.week: s
        for s in db.scalars(
            select(RiskScore).where(RiskScore.enrollment_id == enrollment_id, RiskScore.week <= week)
        )
    }

    def total(frame, w, column):
        return round(float(frame[column].get(w, 0)), 2)

    names = dict(
        db.execute(
            select(Assessment.id, Assessment.external_id).where(Assessment.course_id == course.id)
        ).all()
    )
    done = snap.submissions[snap.submissions["enrollment_id"] == enrollment_id].set_index("assessment_id")
    of_class = snap.submissions[snap.submissions["enrollment_id"].isin(classmates)]
    averages = of_class.groupby("assessment_id")["score"].mean().dropna().round(1).to_dict()
    submissions = []
    due = snap.assessments[snap.assessments["course_id"] == course.id].sort_values("due_day")
    for item in due.itertuples():
        row = done.loc[item.assessment_id] if item.assessment_id in done.index else None
        submissions.append(
            {
                "name": names[item.assessment_id],
                "is_exam": item.kind == SITTING,
                "due_date": course.start_date and course.start_date + timedelta(days=int(item.due_day)),
                "due_week": int(item.due_day) // 7 + 1,
                "submitted": row is not None,
                "days_early": None if row is None else int(item.due_day - row["submitted_day"]),
                "score": None if row is None or row["score"] != row["score"] else float(row["score"]),
                "class_average": averages.get(item.assessment_id),
            }
        )

    audit(db, user, "view_student", f"enrollment={enrollment_id} week={week}")
    db.commit()
    return {
        "id": enrollment.id,
        "pseudonym": db.get(Student, enrollment.student_id).pseudonym,
        "course_id": course.id,
        "start_date": course.start_date,
        "score": _score(scores.get(week)),
        "weeks": [
            {
                "week": w,
                "clicks": total(own, w, "clicks"),
                "class_clicks": total(class_totals, w, "clicks"),
                "active_days": total(own, w, "active_days"),
                "class_active_days": total(class_totals, w, "active_days"),
                "attendance": attendance.get(w),
                "class_attendance_rate": class_attendance.get(w),
                "probability": round(scores[w].probability, 3) if w in scores else None,
                "level": scores[w].combined_level if w in scores else None,
            }
            for w in range(1, week + 1)
        ],
        "submissions": submissions,
        "interventions": _interventions(db, enrollment_id),
        "referrals": [
            referral_dict(referral, by)
            for referral, by in db.execute(
                select(Referral, User.username)
                .join(User, User.id == Referral.user_id)
                .where(Referral.enrollment_id == enrollment_id)
                .order_by(Referral.id.desc())
            )
        ],
    }


def _contact(row: Intervention, by: str) -> dict:
    return {"id": row.id, "date": row.contacted_on, "channel": row.channel, "note": row.note, "by": by}


def _interventions(db, enrollment_id: int) -> list[dict]:
    rows = db.execute(
        select(Intervention, User.username)
        .join(User, User.id == Intervention.user_id)
        .where(Intervention.enrollment_id == enrollment_id)
        .order_by(Intervention.contacted_on.desc(), Intervention.id.desc())
    )
    return [_contact(contact, by) for contact, by in rows]


class InterventionIn(BaseModel):
    contacted_on: date
    channel: Literal[
        "meeting", "email", "phone", "extra_lesson", "online_lesson", "extra_work", "referral", "other"
    ]
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


@router.post("/students/{enrollment_id}/interventions", status_code=201)
def add_intervention(enrollment_id: int, body: InterventionIn, db: Db, user: Lecturer):
    """The lecturer writes what was done; the advisor reads it. This also closes the waiting referral."""
    _, course = get_enrollment(db, user, enrollment_id)
    if body.contacted_on > date.today():
        raise HTTPException(422, "Görüşme tarihi gelecekte olamaz.")
    if course.start_date and body.contacted_on < course.start_date:
        raise HTTPException(422, "Görüşme tarihi dönem başlangıcından önce olamaz.")
    db.add(Intervention(enrollment_id=enrollment_id, user_id=user.id, **body.model_dump()))
    waiting = (Referral.enrollment_id == enrollment_id) & Referral.closed_at.is_(None)
    db.execute(update(Referral).where(waiting).values(closed_at=now()))
    audit(db, user, "add_intervention", f"enrollment={enrollment_id}")
    db.commit()
    return _interventions(db, enrollment_id)
