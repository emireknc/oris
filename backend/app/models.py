"""Database schema.

All "day" columns are integers relative to the course start (day 0), as in OULAD.
"""

from datetime import UTC, date, datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def now() -> datetime:
    return datetime.now(UTC)


def fk(target: str, **kwargs):
    return mapped_column(ForeignKey(target, ondelete="CASCADE"), **kwargs)


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("source", "code", "term"),
        CheckConstraint("source IN ('oulad', 'simulated', 'csv')", name="ck_course_source"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20))
    code: Mapped[str] = mapped_column(String(30))
    term: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    length_days: Mapped[int]
    start_date: Mapped[date | None]


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (UniqueConstraint("source", "pseudonym"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20))
    pseudonym: Mapped[str] = mapped_column(String(40))


class StudentDemographics(Base):
    """Kept apart from the features on purpose: used only by the fairness check."""

    __tablename__ = "student_demographics"
    student_id: Mapped[int] = fk("students.id", primary_key=True)
    gender: Mapped[str | None] = mapped_column(String(10))
    age_band: Mapped[str | None] = mapped_column(String(10))
    disability: Mapped[bool | None]


class Enrollment(Base):
    """unregistered_day only decides who is scored; final_result is only the label."""

    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("course_id", "student_id"),
        CheckConstraint(
            "final_result IN ('Pass', 'Distinction', 'Fail', 'Withdrawn')", name="ck_enrollment_result"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = fk("courses.id")
    student_id: Mapped[int] = fk("students.id", index=True)
    registered_day: Mapped[int | None]
    unregistered_day: Mapped[int | None]
    final_result: Mapped[str | None] = mapped_column(String(20))


class WeeklyActivity(Base):
    """One row per week with activity. A missing week means no activity."""

    __tablename__ = "weekly_activity"
    __table_args__ = (CheckConstraint("clicks >= 0 AND active_days BETWEEN 0 AND 400", name="ck_activity"),)
    enrollment_id: Mapped[int] = fk("enrollments.id", primary_key=True)
    week: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    clicks: Mapped[int]
    material_clicks: Mapped[int]
    active_days: Mapped[int]
    last_active_day: Mapped[int]


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (UniqueConstraint("course_id", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = fk("courses.id")
    external_id: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(20))
    due_day: Mapped[int]
    weight: Mapped[float]


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (CheckConstraint("score BETWEEN 0 AND 100", name="ck_submission_score"),)
    enrollment_id: Mapped[int] = fk("enrollments.id", primary_key=True)
    assessment_id: Mapped[int] = fk("assessments.id", primary_key=True, index=True)
    submitted_day: Mapped[int]
    score: Mapped[float | None]
    is_banked: Mapped[bool]


class Attendance(Base):
    """Never filled for OULAD, which is distance learning."""

    __tablename__ = "attendance"
    __table_args__ = (
        CheckConstraint("status IN ('present', 'absent', 'excused')", name="ck_attendance_status"),
        CheckConstraint("recorded_by IN ('simulated', 'manual', 'scanner', 'csv')", name="ck_attendance_by"),
    )
    enrollment_id: Mapped[int] = fk("enrollments.id", primary_key=True)
    week: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    status: Mapped[str] = mapped_column(String(10))
    recorded_by: Mapped[str] = mapped_column(String(10))


class RiskScore(Base):
    __tablename__ = "risk_scores"
    __table_args__ = (CheckConstraint("probability BETWEEN 0 AND 1", name="ck_risk_probability"),)
    enrollment_id: Mapped[int] = fk("enrollments.id", primary_key=True)
    week: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    probability: Mapped[float]
    attendance_level: Mapped[str | None] = mapped_column(String(10))
    attendance_reason: Mapped[str | None] = mapped_column(String(200))
    combined_level: Mapped[str] = mapped_column(String(10))
    reasons: Mapped[list] = mapped_column(JSON)
    model_version: Mapped[str] = mapped_column(String(40))


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('lecturer', 'advisor', 'admin')", name="ck_user_role"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = fk("users.id")
    expires_at: Mapped[int]  # Unix time


class CourseAccess(Base):
    __tablename__ = "course_access"
    user_id: Mapped[int] = fk("users.id", primary_key=True)
    course_id: Mapped[int] = fk("courses.id", primary_key=True)


class Intervention(Base):
    __tablename__ = "interventions"
    id: Mapped[int] = mapped_column(primary_key=True)
    enrollment_id: Mapped[int] = fk("enrollments.id", index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    contacted_on: Mapped[date]
    channel: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Referral(Base):
    """An advisor passes a student on to the lecturers of the course. Open until a lecturer closes it."""

    __tablename__ = "referrals"
    id: Mapped[int] = mapped_column(primary_key=True)
    enrollment_id: Mapped[int] = fk("enrollments.id", index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=now)
    closed_at: Mapped[datetime | None]


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(default=now, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50))
    target: Mapped[str] = mapped_column(String(100))


class Setting(Base):
    """Configurable values, such as attendance rule limits and retention days."""

    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
