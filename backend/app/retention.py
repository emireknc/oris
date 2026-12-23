"""Delete personal records that are older than the retention setting."""

from datetime import date, datetime, timedelta

from sqlalchemy import Connection, delete, select

from app.models import AuditLog, Course, Enrollment, Intervention, Referral, Setting, Student

DEFAULT_DAYS = 365


def read_retention_days(con: Connection) -> int:
    value = con.scalar(select(Setting.value).where(Setting.key == "retention"))
    return value["days"] if value else DEFAULT_DAYS


def purge(con: Connection, today: date) -> dict[str, int]:
    """Courses that ended long ago go with everything attached to them. OULAD is public research data."""
    limit = today - timedelta(days=read_retention_days(con))
    dated = select(Course).where(Course.source != "oulad", Course.start_date.isnot(None))
    ended = [
        course.id
        for course in con.execute(dated)
        if course.start_date + timedelta(days=course.length_days) < limit
    ]
    midnight = datetime.combine(limit, datetime.min.time())
    removed = {
        "courses": con.execute(delete(Course).where(Course.id.in_(ended))).rowcount,
        "interventions": con.execute(delete(Intervention).where(Intervention.contacted_on < limit)).rowcount,
        "referrals": con.execute(delete(Referral).where(Referral.created_at < midnight)).rowcount,
        "audit_entries": con.execute(delete(AuditLog).where(AuditLog.at < midnight)).rowcount,
    }
    if ended:
        enrolled = select(Enrollment.student_id)
        orphans = delete(Student).where(Student.source != "oulad", Student.id.not_in(enrolled))
        removed["students"] = con.execute(orphans).rowcount
    return removed
