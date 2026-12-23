"""The advisor follows everyone; the lecturer sees only the students referred by an advisor."""

import pytest


@pytest.fixture
def course(app):
    return f"/api/courses/{app.state.course_id}"


def risky(advisor, course, count=2):
    return [s["id"] for s in advisor.get(f"{course}/students?week=12").json()[:count]]


def test_lecturer_sees_a_student_only_after_the_referral(login, course):
    advisor, lecturer = login("danisman"), login("ogretim")
    student, other = risky(advisor, course)
    contact = {"contacted_on": "2026-11-10", "channel": "meeting", "note": "Konuşuldu"}
    assert lecturer.get(f"{course}/students?week=12").status_code == 403
    assert lecturer.get(f"{course}/referrals?week=12").json() == []
    assert lecturer.get(f"/api/students/{student}?week=12").status_code == 404
    assert lecturer.post(f"/api/students/{student}/interventions", json=contact).status_code == 404

    note = {"note": "Ödevleri eksik, konu tekrarı gerekebilir."}
    assert advisor.post(f"/api/students/{student}/referrals", json=note).status_code == 201
    listed = lecturer.get(f"{course}/referrals?week=12").json()
    assert [(r["enrollment_id"], r["note"], r["by"]) for r in listed] == [(student, note["note"], "danisman")]
    assert listed[0]["level"] in ("medium", "high") and listed[0]["last_contact"] is None
    detail = lecturer.get(f"/api/students/{student}?week=12").json()
    assert detail["referrals"][0]["note"] == note["note"]
    assert lecturer.post(f"/api/students/{student}/interventions", json=contact).status_code == 201
    assert lecturer.get(f"{course}/referrals?week=12").json()[0]["last_contact"] == "2026-11-10"
    assert lecturer.get(f"/api/students/{other}?week=12").status_code == 404


def test_lecturer_closes_and_the_advisor_can_refer_again(login, course):
    advisor, lecturer = login("danisman"), login("ogretim")
    student = risky(advisor, course)[0]
    url = f"/api/students/{student}/referrals"
    first = advisor.post(url, json={"note": "ilk"}).json()["id"]
    assert advisor.post(url, json={"note": "iki kez"}).status_code == 409
    row = next(s for s in advisor.get(f"{course}/students?week=12").json() if s["id"] == student)
    assert row["referral"] == "open"
    assert lecturer.post(f"/api/referrals/{first}/close").status_code == 204
    row = next(s for s in advisor.get(f"{course}/students?week=12").json() if s["id"] == student)
    assert row["referral"] == "closed"
    assert lecturer.get(f"/api/students/{student}?week=12").status_code == 200
    assert advisor.post(url, json={"note": "yeniden"}).status_code == 201
    listed = lecturer.get(f"{course}/referrals?week=12").json()
    assert [r["closed_at"] is None for r in listed] == [True, False]


def test_the_lecturer_writes_the_advisor_reads_and_suggests_again(login, course):
    """The scenario: refer with advice, act and write it down, read it, refer again with new advice."""
    advisor, lecturer = login("danisman"), login("ogretim")
    student = risky(advisor, course)[0]
    refer, write = f"/api/students/{student}/referrals", f"/api/students/{student}/interventions"
    contact = {"contacted_on": "2026-11-10", "channel": "extra_lesson", "note": "Ek ders verildi"}
    assert advisor.post(refer, json={"note": "Hocam, ek ders iyi olabilir."}).status_code == 201
    assert advisor.post(write, json=contact).status_code == 403
    assert lecturer.post(write, json=contact).status_code == 201

    detail = advisor.get(f"/api/students/{student}?week=12").json()
    assert [(c["note"], c["by"]) for c in detail["interventions"]] == [("Ek ders verildi", "ogretim")]
    assert detail["referrals"][0]["closed_at"]  # writing the note closes the referral
    assert advisor.get(f"{course}/contacts?week=12").json()[0]["id"] == student
    assert advisor.post(refer, json={"note": "Bu sefer birebir görüşme deneyebilirsiniz."}).status_code == 201


def test_roles_and_limits(login, course):
    advisor, lecturer, admin = login("danisman"), login("ogretim"), login("yonetici")
    student = risky(advisor, course)[0]
    url = f"/api/students/{student}/referrals"
    assert lecturer.post(url, json={"note": "x"}).status_code == 403
    assert admin.get(f"{course}/referrals?week=12").status_code == 403
    for note in ("  ", "x" * 501):
        assert advisor.post(url, json={"note": note}).status_code == 422
    referral = advisor.post(url, json={"note": "x"}).json()["id"]
    assert advisor.post(f"/api/referrals/{referral}/close").status_code == 403
    assert lecturer.post("/api/referrals/999/close").status_code == 404
    assert advisor.post("/api/students/999999/referrals", json={"note": "x"}).status_code == 404
