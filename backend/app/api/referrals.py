"""Referrals: the advisor follows the risk list and passes a student on to the lecturers of the course.

A lecturer sees only referred students. `get_enrollment` in deps.py enforces this for every student page.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy import func, select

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
)
from app.models import Enrollment, Intervention, Referral, RiskScore, Student, User, now

router = APIRouter()


class ReferralIn(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


def _time(value: datetime | None) -> str | None:
    return value and f"{value:%Y-%m-%dT%H:%M:%S}Z"


def as_dict(row: Referral, by: str) -> dict:
    return {
        "id": row.id,
        "at": _time(row.created_at),
        "by": by,
        "note": row.note,
        "closed_at": _time(row.closed_at),
    }


@router.get("/courses/{course_id}/referrals")
def referred_students(course_id: int, week: Week, db: Db, user: Teaching):
    """Open referrals first, then the newest. The level is the one of the selected week."""
    course = check_access(db, user, course_id)
    check_week(course, week)
    last_contact = (
        select(func.max(Intervention.contacted_on))
        .where(Intervention.enrollment_id == Enrollment.id)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Referral, User.username, Student.pseudonym, RiskScore.combined_level, last_contact)
        .join(User, User.id == Referral.user_id)
        .join(Enrollment, Enrollment.id == Referral.enrollment_id)
        .join(Student, Student.id == Enrollment.student_id)
        .outerjoin(RiskScore, (RiskScore.enrollment_id == Enrollment.id) & (RiskScore.week == week))
        .where(Enrollment.course_id == course_id)
        .order_by(Referral.closed_at.isnot(None), Referral.id.desc())
    ).all()
    audit(db, user, "view_referrals", f"course={course_id}")
    db.commit()
    return [
        {
            **as_dict(referral, by),
            "enrollment_id": referral.enrollment_id,
            "pseudonym": pseudonym,
            "level": level,
            "last_contact": contact,
        }
        for referral, by, pseudonym, level, contact in rows
    ]


@router.post("/students/{enrollment_id}/referrals", status_code=201)
def refer(enrollment_id: int, body: ReferralIn, db: Db, user: Advisor):
    get_enrollment(db, user, enrollment_id)
    is_open = (Referral.enrollment_id == enrollment_id) & Referral.closed_at.is_(None)
    if db.scalar(select(Referral.id).where(is_open)):
        raise HTTPException(409, "Bu öğrenci zaten hocaya yönlendirilmiş.")
    referral = Referral(enrollment_id=enrollment_id, user_id=user.id, note=body.note)
    db.add(referral)
    audit(db, user, "refer_student", f"enrollment={enrollment_id}")
    db.commit()
    return as_dict(referral, user.username)


@router.post("/referrals/{referral_id}/close", status_code=204)
def close_referral(referral_id: int, db: Db, user: Lecturer):
    """The lecturer has dealt with it. The student stays visible to the lecturer for the follow-up."""
    referral = db.get(Referral, referral_id)
    if referral is None:
        raise HTTPException(404, "Yönlendirme bulunamadı.")
    get_enrollment(db, user, referral.enrollment_id)
    if referral.closed_at is None:
        referral.closed_at = now()
        audit(db, user, "close_referral", f"enrollment={referral.enrollment_id}")
        db.commit()
