"""Account management by the administrator."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Course, User


def sign_in(app, username, password):
    client = TestClient(app)
    return client, client.post("/api/login", json={"username": username, "password": password}).status_code


def account(admin, name):
    return next(u for u in admin.get("/api/users").json()["users"] if u["username"] == name)


def create(admin, **body):
    account = {"username": "ayse.yilmaz", "role": "lecturer", "course_ids": []}
    return admin.post("/api/users", json=account | body)


def test_new_lecturer_signs_in_and_sees_only_the_assigned_course(app, login):
    admin = login("yonetici")
    answer = create(admin, course_ids=[app.state.course_id])
    assert answer.status_code == 201
    client, status = sign_in(app, "ayse.yilmaz", answer.json()["password"])
    assert status == 200
    assert [c["id"] for c in client.get("/api/courses").json()] == [app.state.course_id]
    body = {"role": "lecturer", "course_ids": []}
    assert admin.put(f"/api/users/{account(admin, 'ayse.yilmaz')['id']}", json=body).status_code == 204
    assert client.get("/api/courses").json() == []
    assert client.get(f"/api/courses/{app.state.course_id}/students?week=8").status_code == 404


@pytest.mark.parametrize("name", ["ogretim", "danisman", None])
def test_only_administrators_manage_accounts(login, name):
    client = login(name)
    expected = 403 if name else 401
    assert client.get("/api/users").status_code == expected
    assert create(client).status_code == expected
    assert client.put("/api/users/1", json={"role": "admin"}).status_code == expected
    assert client.post("/api/users/1/password").status_code == expected
    assert client.post("/api/users/1/close").status_code == expected


def test_closed_account_cannot_sign_in_until_it_gets_a_new_password(app, login):
    admin, lecturer = login("yonetici"), login("ogretim")
    user_id = account(admin, "ogretim")["id"]
    assert admin.post(f"/api/users/{user_id}/close").status_code == 204
    assert lecturer.get("/api/me").status_code == 401
    assert sign_in(app, "ogretim", "test-ogretim")[1] == 401
    assert not account(admin, "ogretim")["active"]
    password = admin.post(f"/api/users/{user_id}/password").json()["password"]
    assert sign_in(app, "ogretim", password)[1] == 200
    assert sign_in(app, "ogretim", "test-ogretim")[1] == 401


def test_role_change_ends_the_session_and_administrators_get_no_course(app, login):
    admin, advisor = login("yonetici"), login("danisman")
    user_id = account(admin, "danisman")["id"]
    body = {"role": "admin", "course_ids": [app.state.course_id]}
    assert admin.put(f"/api/users/{user_id}", json=body).status_code == 204
    assert advisor.get("/api/me").status_code == 401
    assert account(admin, "danisman")["course_ids"] == []


def test_administrator_cannot_change_the_own_account(login):
    admin = login("yonetici")
    own = account(admin, "yonetici")["id"]
    assert admin.post(f"/api/users/{own}/close").status_code == 409
    assert admin.put(f"/api/users/{own}", json={"role": "lecturer"}).status_code == 409
    assert admin.post(f"/api/users/{own}/password").status_code == 409


def test_invalid_accounts_are_refused(app, login):
    admin = login("yonetici")
    assert create(admin, username="ogretim").status_code == 409
    assert create(admin, username="Ayşe Yılmaz").status_code == 422
    assert create(admin, role="owner").status_code == 422
    assert create(admin, course_ids=[999]).status_code == 422
    with Session(app.state.engine) as db:
        db.add(Course(source="oulad", code="AAA", term="2014J", title="OULAD", length_days=98))
        db.commit()
        research = db.scalar(select(Course.id).where(Course.source == "oulad"))
        assert db.scalar(select(User).where(User.username == "ayse.yilmaz")) is None
    assert create(admin, course_ids=[research]).status_code == 422
    assert admin.post("/api/users/999/close").status_code == 404


def test_own_password_change_keeps_only_this_session(app, login):
    here, elsewhere = login("ogretim"), login("ogretim")
    change = {"current": "test-ogretim", "new": "yeni-parolam-1"}
    assert here.post("/api/me/password", json=change | {"current": "wrong"}).status_code == 422
    assert here.post("/api/me/password", json=change | {"new": "short"}).status_code == 422
    assert here.post("/api/me/password", json=change).status_code == 204
    assert here.get("/api/me").status_code == 200
    assert elsewhere.get("/api/me").status_code == 401
    assert sign_in(app, "ogretim", "yeni-parolam-1")[1] == 200


def test_account_changes_are_logged_without_the_password(app, login):
    admin = login("yonetici")
    password = create(admin).json()["password"]
    with Session(app.state.engine) as db:
        entry = db.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()
        stored = db.scalar(select(User.password_hash).where(User.username == "ayse.yilmaz"))
    assert (entry.action, entry.target) == ("create_user", "user:ayse.yilmaz")
    assert password not in stored
