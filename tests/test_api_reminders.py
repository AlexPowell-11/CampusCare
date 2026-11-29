# Person D - Jaylen Monroe
# Area: Waitlist, APIs, reminders, retries, data consistency
#
# Risk ranking: 1 = most harmful, 3 = least harmful
#
# TC-D01  Run reminder job twice -> no duplicate reminders     FR-40, NFR-12   Risk 1
# TC-D02  Patient can't see another patient's appointments     FR-41, FR-15    Risk 1
# TC-D03  Patient API doesn't show staff-only messages         FR-42, BR-09    Risk 1
# TC-D04  Reminders only go out for upcoming appointments      FR-39           Risk 2
# TC-D05  Slot API doesn't offer a time that's already booked  FR-06, BR-01    Risk 2
# TC-D06  Data-quality report catches overlapping appointments FR-43           Risk 2
# TC-D07  Waitlist offer can't be for an already-booked slot   FR-22, BR-01    Risk 2
#
# The tests check what the SRS says SHOULD happen. Tests marked xfail are
# failing because of a defect we found (see evidence/person-d/README.md).
# To see the actual failures run:  pytest tests/test_api_reminders.py -v --runxfail

import os
import sys
import sqlite3

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
import app as app_module
import db as db_module


@pytest.fixture
def client(tmp_path, monkeypatch):
    # use a fresh test database for each test so we don't mess up app.db
    test_db = str(tmp_path / "test.db")
    monkeypatch.setattr(db_module, "DB_PATH", test_db)
    with app_module.app.app_context():
        db_module.init_db()
    # stop the app from resetting the database in the middle of a test
    monkeypatch.setattr(app_module, "init_db", lambda: None)

    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        c.db_path = test_db
        yield c


def run_sql(client, query, params=()):
    con = sqlite3.connect(client.db_path)
    cur = con.execute(query, params)
    rows = cur.fetchall()
    con.commit()
    con.close()
    return rows


def login(client, email, password):
    client.post("/login", data={"email": email, "password": password})


def add_appointment(client, patient_id, provider_id, start, end):
    run_sql(client,
            "INSERT INTO appointments(patient_id, provider_id, type_id, start_at, end_at, status) "
            "VALUES(?, ?, 1, ?, ?, 'SCHEDULED')",
            (patient_id, provider_id, start, end))


# TC-D01 (Risk 1)
@pytest.mark.xfail(reason="DEF-D01: reminder job makes duplicates every time it runs")
def test_reminder_job_twice_no_duplicates(client):
    login(client, "admin@example.com", "admin")
    client.post("/jobs/reminders")
    client.post("/jobs/reminders")  # pretend the job got retried

    # each appointment should only have 1 reminder
    rows = run_sql(client, "SELECT appointment_id, COUNT(*) FROM notifications GROUP BY appointment_id")
    for appointment_id, count in rows:
        assert count == 1, f"appointment {appointment_id} got {count} reminders"


# TC-D02 (Risk 1)
@pytest.mark.xfail(reason="DEF-D02: patient API doesn't check who is asking")
def test_patient_cannot_see_other_patient_appointments(client):
    login(client, "pat@example.com", "student")  # Pat is patient 1
    response = client.get("/api/patient/2/appointments")  # Casey is patient 2
    assert response.status_code == 403


# TC-D03 (Risk 1)
@pytest.mark.xfail(reason="DEF-D03: staff-only message shows up in patient API")
def test_patient_api_hides_staff_only_messages(client):
    # Dr. Lee (user 3) writes a staff-only note in Casey's (user 2) thread
    run_sql(client, "INSERT INTO message_threads(id, patient_id, provider_id, subject) VALUES(1, 2, 3, 'Follow up')")
    run_sql(client, "INSERT INTO messages(thread_id, sender_id, body, staff_only) VALUES(1, 3, 'STAFF ONLY note about Casey', 1)")

    login(client, "pat@example.com", "student")
    response = client.get("/api/patient/1/appointments")
    assert "STAFF ONLY note about Casey" not in response.get_data(as_text=True)


# TC-D04 (Risk 2)
@pytest.mark.xfail(reason="DEF-D04: reminders are sent for appointments that already happened")
def test_reminders_only_for_upcoming_appointments(client):
    # the seed appointments are in September 2026, which already passed
    login(client, "admin@example.com", "admin")
    client.post("/jobs/reminders")

    rows = run_sql(client, "SELECT COUNT(*) FROM notifications WHERE scheduled_at < '2026-11-18'")
    assert rows[0][0] == 0


# TC-D05 (Risk 2)
@pytest.mark.xfail(reason="DEF-D05: overlap check misses appointments that started earlier")
def test_slots_do_not_include_booked_time(client):
    # Casey is booked with Dr. Morgan (user 4) on 2026-09-21 from 13:30 to 14:00
    response = client.get("/api/providers/4/slots?date=2026-09-21")
    slots = response.get_json()["slots"]
    # a 13:40 slot would be in the middle of Casey's appointment
    assert "2026-09-21T13:40" not in slots


# TC-D06 (Risk 2)
@pytest.mark.xfail(reason="DEF-D06: data-quality report only finds exact same start times")
def test_data_quality_finds_overlapping_appointments(client):
    # two Dr. Lee appointments that overlap by 20 minutes
    add_appointment(client, 1, 3, "2026-12-07T10:00", "2026-12-07T10:40")
    add_appointment(client, 2, 3, "2026-12-07T10:20", "2026-12-07T10:40")

    login(client, "admin@example.com", "admin")
    response = client.get("/admin/data-quality")
    assert len(response.get_json()["issues"]) > 0


# TC-D07 (Risk 2)
@pytest.mark.xfail(reason="DEF-D07: staff can offer a waitlist patient a slot that's already booked")
def test_waitlist_offer_rejects_booked_slot(client):
    # waitlist entry 1 is Pat waiting for Dr. Morgan (seed data)
    # Casey already has Dr. Morgan at 2026-09-21 13:30, so that slot is not free
    login(client, "frontdesk@example.com", "staff")
    client.post("/waitlist/1/offer", data={"slot_start": "2026-09-21T13:30"})

    rows = run_sql(client, "SELECT COUNT(*) FROM waitlist_offers")
    assert rows[0][0] == 0
