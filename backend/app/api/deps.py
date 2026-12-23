"""Shared request dependencies: database, current user, roles and course access."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features import FIRST_WEEK
from app.models import AuditLog, Course, CourseAccess, Enrollment, Referral, Setting, User
from app.security import session_user
from app.weeks import week_of

COOKIE = "session"


def get_db(request: Request):
    with Session(request.app.state.engine) as db:
        yield db


Db = Annotated[Session, Depends(get_db)]


def current_user(request: Request, db: Db) -> User:
    user = session_user(db, request.cookies.get(COOKIE))
    if user is None:
        raise HTTPException(401, "Oturum açmanız gerekiyor.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require(*roles: str):
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Bu işlem için yetkiniz yok.")
        return user

    return Depends(check)


# Administrators manage settings and the audit log; they do not see students (data minimisation).
Teaching = Annotated[User, require("lecturer", "advisor")]
Advisor = Annotated[User, require("advisor")]
Lecturer = Annotated[User, require("lecturer")]
Admin = Annotated[User, require("admin")]


def check_access(db: Session, user: User, course_id: int) -> Course:
    """The same answer for "does not exist" and "not yours", so ids cannot be probed."""
    course = db.scalar(
        select(Course)
        .join(CourseAccess, CourseAccess.course_id == Course.id)
        .where(CourseAccess.user_id == user.id, Course.id == course_id)
    )
    if course is None:
        raise HTTPException(404, "Ders bulunamadı.")
    return course


def get_enrollment(db: Session, user: User, enrollment_id: int) -> tuple[Enrollment, Course]:
    """Advisors open every student of their courses, lecturers only the referred ones."""
    enrollment = db.get(Enrollment, enrollment_id)
    if enrollment is None:
        raise HTTPException(404, "Öğrenci bulunamadı.")
    course = check_access(db, user, enrollment.course_id)
    referred = select(Referral.id).where(Referral.enrollment_id == enrollment_id)
    if user.role == "lecturer" and db.scalar(referred.limit(1)) is None:
        raise HTTPException(404, "Öğrenci bulunamadı.")
    return enrollment, course


def last_week(course: Course) -> int:
    return week_of(course.length_days - 1)


Week = Annotated[int, Query(ge=FIRST_WEEK, le=14)]


DEFAULT_MIDTERM_WEEK = 8  # 9-15 November in the university calendar of 2026-2027


def read_midterm_week(db: Session) -> int:
    value = db.scalar(select(Setting.value).where(Setting.key == "midterm"))
    return value["week"] if value else DEFAULT_MIDTERM_WEEK


def check_week(course: Course, week: int) -> None:
    if week > last_week(course):
        raise HTTPException(422, "Seçilen hafta dönemin dışında.")


def audit(db: Session, user: User | None, action: str, target: str = "") -> None:
    db.add(AuditLog(user_id=user.id if user else None, action=action, target=target[:100]))
