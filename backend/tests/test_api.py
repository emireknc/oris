from datetime import date, timedelta

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.models import AuditLog, Course, Enrollment, Intervention, LoginSession, Student, User
from app.retention import purge
from app.sources.simulated import SimulatedSource


@pytest.fixture
def course(app):
    return f"/api/courses/{app.state.course_id}"


def first_student(client, course, week=8):
    return client.get(f"{course}/students?week={week}").json()[0]


def test_every_endpoint_needs_a_login(app, login):
    open_paths = {"/api/login", "/api/logout"}
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in open_paths:
            continue
        for method in methods:
            url = path.replace("{course_id}", str(app.state.course_id)).replace("{enrollment_id}", "1")
            assert login(None).request(method, url).status_code == 401, path
            checked += 1
    assert checked >= 12


@pytest.mark.parametrize(
    ("user", "method", "path", "status"),
    [
        ("yonetici", "GET", "/api/courses", 403),
        ("yonetici", "GET", "{course}/students?week=5", 403),
        ("danisman", "GET", "{course}/students?week=5", 200),
        ("danisman", "GET", "{course}/roster.pdf?week=5", 403),
        ("danisman", "PUT", "{course}/attendance?week=5", 403),
        ("ogretim", "GET", "{course}/students?week=5", 403),
        ("ogretim", "GET", "/api/settings", 403),
        ("ogretim", "GET", "/api/audit-log", 403),
        ("yonetici", "GET", "/api/audit-log", 200),
        ("yonetici", "GET", "{course}/contacts?week=5", 403),
        ("yonetici", "GET", "/api/model-performance", 200),
        ("yonetici", "GET", "/api/data-sources", 200),
        ("ogretim", "GET", "/api/model-performance", 403),
        ("danisman", "GET", "/api/data-sources", 403),
    ],
)
def test_roles(login, course, user, method, path, status):
    assert login(user).request(method, path.format(course=course)).status_code == status


def test_other_courses_are_hidden(app, login):
    with app.state.engine.begin() as con:
        other = con.execute(
            insert(Course).values(source="csv", code="X", term="T", title="Başka ders", length_days=98)
        ).inserted_primary_key[0]
        student = con.execute(insert(Student).values(source="csv", pseudonym="X1")).inserted_primary_key[0]
        enrollment = con.execute(
            insert(Enrollment).values(course_id=other, student_id=student)
        ).inserted_primary_key[0]
    client = login("ogretim")
    assert [c["id"] for c in client.get("/api/courses").json()] == [app.state.course_id]
    assert client.get(f"/api/courses/{other}/overview?week=5").status_code == 404
    assert client.get(f"/api/students/{enrollment}?week=5").status_code == 404
    entry = {"enrollment_id": enrollment, "status": "absent"}
    body = {"recorded_by": "manual", "entries": [entry]}
    assert client.put(f"/api/courses/{app.state.course_id}/attendance?week=5", json=body).status_code == 422


def test_login_failures_logout_and_expiry(app, login):
    client = login("ogretim")
    cookie = client.post("/api/login", json={"username": "ogretim", "password": "test-ogretim"}).headers[
        "set-cookie"
    ]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    client.post("/api/logout")
    assert client.get("/api/me").status_code == 401

    client = login("danisman")
    with app.state.engine.begin() as con:
        con.execute(update(LoginSession).values(expires_at=1))
    assert client.get("/api/me").status_code == 401

    wrong = {"username": "ogretim", "password": "' OR 1=1 --"}
    assert [login(None).post("/api/login", json=wrong).status_code for _ in range(6)] == [401] * 5 + [429]


def test_overview_counts_every_student_once(login, course):
    data = login("ogretim").get(f"{course}/overview?week=10").json()
    assert sum(data["levels"].values()) == data["students"] == 60
    assert [w["week"] for w in data["weeks"]] == list(range(1, 11))
    assert data["weeks"][1]["levels"] is None
    assert data["week_end"] == "2026-11-29"


def test_demo_term_follows_the_university_calendar(login, course):
    """Week 8 is the general midterm week, 9 to 15 November. Teaching ends on 27 December."""
    client = login("ogretim")
    ends = [client.get(f"{course}/overview?week={week}").json()["week_end"] for week in (8, 14)]
    assert ends == ["2026-11-15", "2026-12-27"]
    assert set(client.get("/api/courses").json()[0]["week_notes"]) == {"8", "14"}


def test_administrator_moves_the_midterm_week(login):
    admin, client = login("yonetici"), login("ogretim")
    settings = admin.get("/api/settings").json()
    assert settings["midterm_week"] == 8
    assert admin.put("/api/settings", json=settings | {"midterm_week": 7}).status_code == 200
    assert client.get("/api/courses").json()[0]["week_notes"]["7"] == "Vize haftası"
    assert admin.put("/api/settings", json=settings | {"midterm_week": 14}).status_code == 422


def test_list_is_ranked_and_explained(login, course):
    rows = login("danisman").get(f"{course}/students?week=12").json()
    order = [("high", "medium", "low").index(r["level"]) for r in rows]
    assert len(rows) == 60 and order == sorted(order)
    assert all(len(r["reasons"]) <= 3 for r in rows)
    assert rows[0]["reasons"]
    # The low activity of "sudden drop" students is named.
    patterns = SimulatedSource().patterns()
    sudden = [r for r in rows if patterns[r["pseudonym"]] == "sudden"]
    assert sum(any("sisteme gir" in reason for reason in r["reasons"]) for r in sudden) >= 6


def test_detail_never_shows_later_weeks(login, course):
    client = login("danisman")
    student = first_student(client, course)["id"]
    early = client.get(f"/api/students/{student}?week=5").json()
    late = client.get(f"/api/students/{student}?week=14").json()
    assert len(early["weeks"]) == 5
    assert early["weeks"] == late["weeks"][:5]
    assert all(s["due_week"] <= 5 for s in early["submissions"])


@pytest.mark.parametrize("week", ["2", "15", "abc", "5;DROP TABLE users"])
def test_invalid_weeks_are_refused(login, course, week):
    assert login("danisman").get(f"{course}/students", params={"week": week}).status_code == 422


def test_intervention_log(app, login, course):
    advisor, client = login("danisman"), login("ogretim")
    student = f"/api/students/{first_student(advisor, course)['id']}"
    assert advisor.post(f"{student}/referrals", json={"note": "x"}).status_code == 201
    url = f"{student}/interventions"
    note = "Görüşüldü'); DROP TABLE interventions;-- <b>İ</b>"
    body = {"contacted_on": "2026-11-10", "channel": "email", "note": note}
    assert client.post(url, json=body).json()[0]["note"] == note
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    for bad in (
        {"note": "  "},
        {"channel": "sms"},
        {"contacted_on": tomorrow},
        {"contacted_on": "2020-01-01"},
    ):
        assert client.post(url, json=body | bad).status_code == 422
    with app.state.engine.connect() as con:
        assert len(con.execute(select(Intervention)).all()) == 1


def test_settings_change_levels_and_are_logged(login, course):
    admin, advisor = login("yonetici"), login("danisman")
    before = advisor.get(f"{course}/students?week=10").json()
    settings = admin.get("/api/settings").json()
    settings["attendance_rule"] |= {"row_medium": 1, "row_high": 1}
    assert admin.put("/api/settings", json=settings).status_code == 200
    after = advisor.get(f"{course}/students?week=10").json()
    high = [sum(r["attendance_level"] == "high" for r in rows) for rows in (before, after)]
    assert high[1] > high[0]
    assert "change_settings" in {row["action"] for row in admin.get("/api/audit-log").json()}
    settings["attendance_rule"]["row_medium"] = 9
    assert admin.put("/api/settings", json=settings).status_code == 422


def test_upload_limits(login, course):
    client = login("ogretim")
    for name, data in (
        ("a.png", b"not an image"),
        ("../../a.jpg", b""),
        ("big.jpg", b"0" * (11 * 1024 * 1024)),
    ):
        answer = client.post(f"{course}/scan?week=14", files={"file": (name, data, "image/jpeg")})
        assert answer.status_code == 422


def test_retention(app):
    with Session(app.state.engine) as db:
        user = db.scalar(select(User.id))
        enrollment = db.scalar(select(Enrollment.id))
        for day in (date(2025, 1, 5), date(2026, 12, 1)):
            db.add(
                Intervention(
                    enrollment_id=enrollment, user_id=user, contacted_on=day, channel="email", note="x"
                )
            )
        db.commit()
    with app.state.engine.begin() as con:
        expected = {"courses": 0, "interventions": 1, "referrals": 0, "audit_entries": 0}
        assert purge(con, date(2026, 12, 24)) == expected
    with app.state.engine.begin() as con:
        removed = purge(con, date(2028, 12, 24))
        assert (removed["courses"], removed["students"]) == (1, 60)
        assert not con.execute(select(AuditLog)).all()


def test_contact_list_groups_by_student_with_the_latest_first(app, login):
    lecturer, advisor = login("ogretim"), login("danisman")
    course = f"/api/courses/{app.state.course_id}"
    first, second = (s["id"] for s in advisor.get(f"{course}/students?week=8").json()[:2])
    for student in (first, second):
        assert advisor.post(f"/api/students/{student}/referrals", json={"note": "x"}).status_code == 201
    assert lecturer.get(f"{course}/contacts?week=8").json() == []
    for client, student, day, note in (
        (lecturer, first, "2026-10-05", "ilk"),
        (lecturer, second, "2026-10-12", "ikinci"),
        (lecturer, first, "2026-10-20", "son"),
    ):
        body = {"contacted_on": day, "channel": "phone", "note": note}
        assert client.post(f"/api/students/{student}/interventions", json=body).status_code == 201
    listed = lecturer.get(f"{course}/contacts?week=8").json()
    assert [s["id"] for s in listed] == [first, second]
    assert [(c["note"], c["by"]) for c in listed[0]["contacts"]] == [("son", "ogretim"), ("ilk", "ogretim")]
    assert listed[0]["level"] in ("low", "medium", "high")
    assert lecturer.get("/api/courses/999/contacts?week=8").status_code == 404
