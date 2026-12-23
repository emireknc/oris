"""Basic security checks of our own local application. Roles and logins are covered in test_api.py."""

import io
from datetime import date

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import make_engine
from app.main import create_app
from app.models import Intervention, Student

INJECTION = "1; DROP TABLE students; --"


def test_injection_in_addresses_is_refused(app, login):
    client = login("danisman")
    course = f"/api/courses/{app.state.course_id}"
    assert client.get(f"/api/students/{INJECTION}?week=5").status_code == 422
    assert client.get(f"{course}/students", params={"week": INJECTION}).status_code == 422


def test_injection_in_a_note_is_stored_as_plain_text(app, login):
    advisor, client = login("danisman"), login("ogretim")
    student = advisor.get(f"/api/courses/{app.state.course_id}/students?week=8").json()[0]["id"]
    assert advisor.post(f"/api/students/{student}/referrals", json={"note": "x"}).status_code == 201
    note = "'); DROP TABLE students; -- <script>alert(1)</script>"
    body = {"contacted_on": date.today().isoformat(), "channel": "email", "note": note}
    assert client.post(f"/api/students/{student}/interventions", json=body).status_code == 201
    with Session(app.state.engine) as db:
        assert db.scalar(select(Intervention.note)) == note
        assert db.scalar(select(func.count()).select_from(Student)) == 60


def test_only_jpeg_and_png_are_opened(app, login):
    """TIFF is refused by content, whatever the file name says."""
    tiff = io.BytesIO()
    Image.new("I", (50, 50)).save(tiff, "TIFF")
    files = {"file": ("sheet.jpg", tiff.getvalue(), "image/jpeg")}
    answer = login("ogretim").post(f"/api/courses/{app.state.course_id}/scan?week=14", files=files)
    assert answer.status_code == 422


@pytest.mark.parametrize("path", ["../secret.txt", "..%2fsecret.txt", "..%5csecret.txt", "%2e%2e/secret.txt"])
def test_files_outside_the_interface_are_not_served(tmp_path, path):
    (tmp_path / "secret.txt").write_text("secret")
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("page")
    engine = make_engine(f"sqlite:///{(tmp_path / 's.db').as_posix()}")
    answer = TestClient(create_app(engine, frontend=dist)).get(f"/{path}")
    engine.dispose()
    assert answer.text == "page"
    assert answer.headers["Cache-Control"] == "no-cache"


def test_security_headers_and_hidden_schema(app, login):
    answer = login("ogretim").get("/api/me")
    assert "default-src 'self'" in answer.headers["Content-Security-Policy"]
    assert answer.headers["X-Content-Type-Options"] == "nosniff"
    assert answer.headers["Cache-Control"] == "no-store"
    assert login(None).get("/openapi.json").status_code == 404
