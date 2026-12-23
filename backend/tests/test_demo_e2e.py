"""The demo from start to finish: find and refer a student, print, sign, scan, save, contact, look again."""

import cv2
import numpy as np

from app.demo import write_demo_photo


def test_demo_story(app, login, tmp_path):
    course = f"/api/courses/{app.state.course_id}"
    client, advisor = login("ogretim"), login("danisman")

    # Replay the term: more students need attention in week 12 than in week 4.
    def flagged(week):
        levels = client.get(f"{course}/overview?week={week}").json()["levels"]
        return levels["medium"] + levels["high"]

    assert flagged(12) > flagged(4)
    student = advisor.get(f"{course}/students?week=14").json()[0]
    assert student["reasons"]
    # The advisor passes the student on; only then can the lecturer open the student.
    referral = {"note": "Eksik çalışmaları birlikte planlamak iyi olur."}
    assert advisor.post(f"/api/students/{student['id']}/referrals", json=referral).status_code == 201

    # Week 14 has no attendance yet. Print the roster, then upload the generated photo.
    assert not client.get(f"{course}/overview?week=14").json()["attendance_recorded"]
    assert client.get(f"{course}/roster.pdf?week=14").content.startswith(b"%PDF")
    photo = tmp_path / "sheet.jpg"
    write_demo_photo(app.state.engine, photo)
    answer = client.post(
        f"{course}/scan?week=14", files={"file": ("sheet.jpg", photo.read_bytes(), "image/jpeg")}
    )
    boxes = answer.json()["boxes"]
    assert len(boxes) == 60
    assert any(box["status"] == "uncertain" for box in boxes)
    assert all((box["crop"] is not None) == (box["status"] == "uncertain") for box in boxes)
    assert not client.get(f"{course}/overview?week=14").json()["attendance_recorded"]  # nothing saved yet

    # The lecturer decides the uncertain boxes, then saves.
    status = {"signed": "present", "empty": "absent", "uncertain": "absent"}
    entries = [{"enrollment_id": b["enrollment_id"], "status": status[b["status"]]} for b in boxes]
    body = {"recorded_by": "scanner", "entries": entries}
    assert client.put(f"{course}/attendance?week=14", json=body).json() == {"saved": 60}
    overview = client.get(f"{course}/overview?week=14").json()
    present = sum(entry["status"] == "present" for entry in entries)
    assert overview["weeks"][-1]["attendance_rate"] == present / 60

    # Record a contact and see it next to the trend.
    contact = {
        "contacted_on": "2026-12-21",
        "channel": "extra_lesson",
        "note": "Destek seçenekleri konuşuldu.",
    }
    assert client.post(f"/api/students/{student['id']}/interventions", json=contact).status_code == 201
    detail = client.get(f"/api/students/{student['id']}?week=14").json()
    assert detail["interventions"][0]["by"] == "ogretim"
    assert detail["weeks"][-1]["attendance"] in ("present", "absent")
    assert detail["weeks"][-1]["probability"] is not None

    # A photo of the wrong week is refused with a clear message.
    data = cv2.imencode(".jpg", np.full((900, 700), 255, np.uint8))[1].tobytes()
    refused = client.post(f"{course}/scan?week=14", files={"file": ("x.jpg", data, "image/jpeg")})
    assert refused.status_code == 422 and "Köşe işaretleri" in refused.json()["detail"]
