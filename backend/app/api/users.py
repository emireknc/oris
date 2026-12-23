"""Accounts: the administrator opens them and assigns role and courses; everyone changes their own password.

There is no self-registration. An account without a password hash is closed. Accounts are closed and
not deleted, because contact notes and the audit log refer to them.
"""

import secrets
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import COOKIE, Admin, CurrentUser, Db, audit
from app.models import Course, CourseAccess, User
from app.security import authenticate, close_all_sessions, hash_password

router = APIRouter()


class AccountIn(BaseModel):
    role: Literal["lecturer", "advisor", "admin"]
    course_ids: list[int] = Field(default=[], max_length=200)


class NewAccountIn(AccountIn):
    username: str = Field(pattern=r"^[a-z0-9._-]{3,50}$")


class PasswordIn(BaseModel):
    current: str = Field(min_length=1, max_length=200)
    new: str = Field(min_length=10, max_length=200)


# OULAD is anonymous research data for training, so nobody is assigned to its courses.
ASSIGNABLE = select(Course).where(Course.source != "oulad").order_by(Course.code, Course.term)


def _assign(db: Session, user: User, body: AccountIn) -> None:
    """Administrators get no courses: they do not see students (data minimisation)."""
    wanted = set() if body.role == "admin" else set(body.course_ids)
    if wanted - {course.id for course in db.scalars(ASSIGNABLE)}:
        raise HTTPException(422, "Seçilen derslerden biri bulunamadı.")
    user.role = body.role
    db.execute(delete(CourseAccess).where(CourseAccess.user_id == user.id))
    db.add_all(CourseAccess(user_id=user.id, course_id=course_id) for course_id in wanted)


def _give_password(user: User) -> dict:
    """A random first password. It is returned once and only its hash is stored."""
    password = secrets.token_urlsafe(9)
    user.password_hash = hash_password(password)
    return {"username": user.username, "password": password}


def _other_account(db: Session, admin: User, user_id: int) -> User:
    """Refusing the own account means that an administrator always remains."""
    if user_id == admin.id:
        raise HTTPException(409, "Kendi hesabınızı buradan değiştiremezsiniz.")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Kullanıcı bulunamadı.")
    return user


@router.get("/users")
def list_users(db: Db, _: Admin):
    courses: dict[int, list[int]] = {}
    for access in db.scalars(select(CourseAccess)):
        courses.setdefault(access.user_id, []).append(access.course_id)
    return {
        "users": [
            {
                "id": user.id,
                "username": user.username,
                "role": user.role,
                "active": bool(user.password_hash),
                "course_ids": sorted(courses.get(user.id, [])),
            }
            for user in db.scalars(select(User).order_by(User.username))
        ],
        "courses": [
            {"id": c.id, "code": c.code, "term": c.term, "title": c.title} for c in db.scalars(ASSIGNABLE)
        ],
    }


@router.post("/users", status_code=201)
def create_user(body: NewAccountIn, db: Db, admin: Admin):
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(409, "Bu kullanıcı adı zaten var.")
    user = User(username=body.username, role=body.role)
    answer = _give_password(user)
    db.add(user)
    db.flush()
    _assign(db, user, body)
    audit(db, admin, "create_user", f"user:{user.username}")
    db.commit()
    return answer


@router.put("/users/{user_id}", status_code=204)
def update_user(user_id: int, body: AccountIn, db: Db, admin: Admin):
    user = _other_account(db, admin, user_id)
    if user.role != body.role:
        close_all_sessions(db, user)
    _assign(db, user, body)
    audit(db, admin, "update_user", f"user:{user.username}")
    db.commit()


@router.post("/users/{user_id}/password")
def reset_password(user_id: int, db: Db, admin: Admin):
    """Also reopens a closed account."""
    user = _other_account(db, admin, user_id)
    answer = _give_password(user)
    close_all_sessions(db, user)
    audit(db, admin, "reset_password", f"user:{user.username}")
    db.commit()
    return answer


@router.post("/users/{user_id}/close", status_code=204)
def close_user(user_id: int, db: Db, admin: Admin):
    user = _other_account(db, admin, user_id)
    user.password_hash = ""
    close_all_sessions(db, user)
    audit(db, admin, "close_user", f"user:{user.username}")
    db.commit()


@router.post("/me/password", status_code=204)
def change_own_password(body: PasswordIn, request: Request, db: Db, user: CurrentUser):
    throttle = request.app.state.throttle
    if throttle.blocked(user.username):
        raise HTTPException(429, "Çok fazla hatalı deneme yapıldı. Lütfen 5 dakika sonra yeniden deneyin.")
    if authenticate(db, user.username, body.current) is None:
        throttle.failed(user.username)
        raise HTTPException(422, "Şimdiki parola hatalı.")
    user.password_hash = hash_password(body.new)
    close_all_sessions(db, user, keep=request.cookies.get(COOKIE))
    audit(db, user, "change_password", f"user:{user.username}")
    db.commit()
