"""Login, model performance, data sources, settings and audit log."""

import json
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import COOKIE, Admin, CurrentUser, Db, audit, read_midterm_week
from app.models import AuditLog, Course, Enrollment, Setting, User
from app.retention import read_retention_days
from app.rules import AttendanceRule
from app.scoring import read_rule, score_source
from app.security import SESSION_HOURS, authenticate, close_session, open_session

router = APIRouter()


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


def _user(user: User) -> dict:
    return {"username": user.username, "role": user.role}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Db):
    throttle = request.app.state.throttle
    if throttle.blocked(body.username):
        raise HTTPException(429, "Çok fazla hatalı deneme yapıldı. Lütfen 5 dakika sonra yeniden deneyin.")
    user = authenticate(db, body.username, body.password)
    if user is None:
        throttle.failed(body.username)
        audit(db, None, "login_failed")
        db.commit()
        raise HTTPException(401, "Kullanıcı adı veya parola hatalı.")
    token = open_session(db, user)
    audit(db, user, "login")
    db.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_HOURS * 3600,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return _user(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Db):
    close_session(db, request.cookies.get(COOKIE))
    db.commit()
    response.delete_cookie(COOKIE)


@router.get("/me")
def me(user: CurrentUser):
    return _user(user)


def _report(request: Request, name: str) -> dict | None:
    path = request.app.state.report_dir / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


@router.get("/model-performance")
def model_performance(request: Request, _: CurrentUser):
    """Real OULAD results and, kept apart from them, the synthetic scanner test and the simulated conversations."""
    return {
        "model": _report(request, "model_metrics.json"),
        "scanner": _report(request, "scanner_synthetic.json"),
        "contacts": _report(request, "contact_simulation.json"),
    }


@router.get("/data-sources")
def data_sources(db: Db, _: CurrentUser):
    """Row counts per source. The descriptions belong to the interface."""
    rows = db.execute(
        select(Course.source, func.count(func.distinct(Course.id)), func.count(Enrollment.id))
        .join(Enrollment, Enrollment.course_id == Course.id, isouter=True)
        .group_by(Course.source)
    )
    return {source: {"courses": c, "enrollments": e} for source, c, e in rows}


class SettingsIn(BaseModel):
    attendance_rule: AttendanceRule
    retention_days: int = Field(ge=30, le=3650)
    midterm_week: int = Field(ge=1, le=13)


@router.get("/settings")
def read_settings(db: Db, _: Admin):
    return {
        "attendance_rule": read_rule(db.connection()),
        "retention_days": read_retention_days(db.connection()),
        "midterm_week": read_midterm_week(db),
    }


@router.put("/settings")
def write_settings(body: SettingsIn, request: Request, db: Db, user: Admin):
    db.merge(Setting(key="attendance_rule", value=body.attendance_rule.model_dump()))
    db.merge(Setting(key="retention", value={"days": body.retention_days}))
    db.merge(Setting(key="midterm", value={"week": body.midterm_week}))
    db.flush()
    for source in db.scalars(select(Course.source).where(Course.source != "oulad").distinct()).all():
        score_source(db.connection(), source, request.app.state.model_path)
    audit(db, user, "change_settings")
    db.commit()
    return body


@router.get("/audit-log")
def audit_log(db: Db, _: Admin, limit: Annotated[int, Query(ge=1, le=200)] = 50):
    rows = db.execute(
        select(AuditLog, User.username)
        .join(User, User.id == AuditLog.user_id, isouter=True)
        .order_by(AuditLog.id.desc())
        .limit(limit)
    )
    return [
        {"id": a.id, "at": f"{a.at:%Y-%m-%dT%H:%M:%S}Z", "user": name, "action": a.action, "target": a.target}
        for a, name in rows
    ]
