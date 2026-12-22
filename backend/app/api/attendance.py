"""Printable roster, scan of the signed sheet, and saving the confirmed result."""

import base64
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.api.deps import Db, Lecturer, audit, check_access, check_week
from app.models import Attendance, Enrollment, Student
from app.scanner import MAX_BYTES, ScanError, decode_upload, draw_sheets, read_sheet, sheets_to_pdf
from app.scoring import score_source

router = APIRouter(prefix="/courses/{course_id}")
AnyWeek = Annotated[int, Query(ge=1, le=14)]


def _roster(db, course_id: int) -> list[tuple[int, str]]:
    """The fixed order used both for printing and for reading the sheet."""
    return list(
        db.execute(
            select(Enrollment.id, Student.pseudonym)
            .join(Student, Student.id == Enrollment.student_id)
            .where(Enrollment.course_id == course_id)
            .order_by(Student.pseudonym)
        ).all()
    )


@router.get("/roster.pdf")
def roster(course_id: int, week: AnyWeek, db: Db, user: Lecturer):
    course = check_access(db, user, course_id)
    check_week(course, week)
    pages = draw_sheets(course.title, week, [name for _, name in _roster(db, course_id)])
    audit(db, user, "print_roster", f"course={course_id} week={week}")
    db.commit()
    headers = {"Content-Disposition": f'attachment; filename="yoklama-hafta-{week}.pdf"'}
    return Response(sheets_to_pdf(pages), media_type="application/pdf", headers=headers)


@router.post("/scan")
def scan(course_id: int, week: AnyWeek, file: UploadFile, db: Db, user: Lecturer):
    """Read the sheet and return the result for review. Neither the image nor the result is stored."""
    course = check_access(db, user, course_id)
    check_week(course, week)
    students = _roster(db, course_id)
    try:
        sheet = read_sheet(decode_upload(file.file.read(MAX_BYTES + 1)), week, len(students))
    except ScanError as error:
        raise HTTPException(422, str(error)) from error
    return {
        "week": week,
        "page": sheet.page + 1,
        "boxes": [
            {
                "enrollment_id": students[b.number - 1][0],
                "pseudonym": students[b.number - 1][1],
                "number": b.number,
                "status": b.status,
                "crop": b.crop and "data:image/jpeg;base64," + base64.b64encode(b.crop).decode(),
            }
            for b in sheet.boxes
        ],
    }


class Entry(BaseModel):
    enrollment_id: int
    status: Literal["present", "absent", "excused"]


class AttendanceIn(BaseModel):
    recorded_by: Literal["scanner", "manual"]
    entries: list[Entry] = Field(min_length=1, max_length=240)


@router.put("/attendance")
def save(course_id: int, week: AnyWeek, body: AttendanceIn, request: Request, db: Db, user: Lecturer):
    """Save the confirmed statuses and update the risk levels, in one transaction."""
    course = check_access(db, user, course_id)
    check_week(course, week)
    ids = [entry.enrollment_id for entry in body.entries]
    if len(set(ids)) != len(ids) or not set(ids) <= {index for index, _ in _roster(db, course_id)}:
        raise HTTPException(422, "Listede bu derse ait olmayan ya da yinelenen öğrenci var.")
    db.execute(delete(Attendance).where(Attendance.week == week, Attendance.enrollment_id.in_(ids)))
    db.add_all(Attendance(week=week, recorded_by=body.recorded_by, **e.model_dump()) for e in body.entries)
    db.flush()
    score_source(db.connection(), course.source, request.app.state.model_path)
    audit(db, user, "save_attendance", f"course={course_id} week={week} by={body.recorded_by}")
    db.commit()
    return {"saved": len(ids)}
