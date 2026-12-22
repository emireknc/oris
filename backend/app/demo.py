"""Set up the local demo: simulated class, users, risk scores and a generated photo of a signed sheet."""

import json
import secrets
from pathlib import Path

import cv2
import numpy as np
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from app.loader import load_bundle
from app.models import Attendance, Course, CourseAccess, Enrollment, Student, User
from app.scanner_eval import make_photo
from app.scoring import score_source
from app.security import hash_password
from app.sources.simulated import ATTENDANCE_WEEKS, SimulatedSource

USERS = {"ogretim": "lecturer", "danisman": "advisor", "yonetici": "admin"}


def demo_passwords(path: Path) -> dict[str, str]:
    """Random local passwords, created once and kept out of Git."""
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({name: secrets.token_urlsafe(8) for name in USERS}, indent=2), encoding="utf-8"
        )
    return json.loads(path.read_text(encoding="utf-8"))


def seed(engine: Engine, model_path: Path, passwords: dict[str, str]) -> int:
    """Reset the simulated class and give the demo users access to it. Returns the course id."""
    load_bundle(engine, SimulatedSource.name, SimulatedSource().load())
    with Session(engine) as db:
        course_id = db.scalar(select(Course.id).where(Course.source == SimulatedSource.name))
        for name, role in USERS.items():
            user = db.scalar(select(User).where(User.username == name))
            if user is None:
                user = User(username=name)
                db.add(user)
            user.role, user.password_hash = role, hash_password(passwords[name])
            db.flush()
            db.execute(delete(CourseAccess).where(CourseAccess.user_id == user.id))
            if role != "admin":
                db.add(CourseAccess(user_id=user.id, course_id=course_id))
        score_source(db.connection(), SimulatedSource.name, model_path)
        db.commit()
        return course_id


def write_demo_photo(engine: Engine, path: Path) -> None:
    """A generated photo for the first week without attendance. Who signs follows the week before."""
    with Session(engine) as db:
        title = db.scalar(select(Course.title).where(Course.source == SimulatedSource.name))
        rows = db.execute(
            select(Student.pseudonym, Attendance.status)
            .join(Enrollment, Enrollment.student_id == Student.id)
            .join(Attendance, Attendance.enrollment_id == Enrollment.id)
            .where(Student.source == SimulatedSource.name, Attendance.week == ATTENDANCE_WEEKS)
            .order_by(Student.pseudonym)
        ).all()
    signed = np.array([status == "present" for _, status in rows])
    names = [name for name, _ in rows]
    rng = np.random.default_rng(14)
    photo = make_photo(signed, names, ATTENDANCE_WEEKS + 1, "combined", rng, title, stray=3)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(cv2.imencode(".jpg", photo, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes())
