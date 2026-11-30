# Person D - Jaylen Monroe
# Area: Waitlist, APIs, reminders, retries, data consistency
#
# Risk ranking: 1 = most harmful, 3 = least harmful
#
# TC-D01  Run reminder job twice -> no duplicate reminders     FR-40, NFR-12   Risk 1
# TC-D02  Reminder uses the patient's preferred contact        FR-39           Risk 2
# TC-D03  Slot API gives a JSON error for a bad date           NFR-08, NFR-06  Risk 3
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


# TC-D02 (Risk 2)
@pytest.mark.xfail(reason="DEF-D02: reminders always go by email, patient preference is ignored")
def test_reminder_uses_patient_preferred_contact(client):
    # Casey (patient 2) has preferred_contact = 'sms' in the seed data
    login(client, "admin@example.com", "admin")
    client.post("/jobs/reminders")

    rows = run_sql(client, "SELECT channel FROM notifications WHERE user_id = 2")
    assert rows[0][0] == "sms"


# TC-D03 (Risk 3)
@pytest.mark.xfail(reason="DEF-D03: bad date crashes the slot API with a 500 error")
def test_slot_api_bad_date_gives_json_error(client):
    # turn off test mode crashing so we can see what a real user would get
    app_module.app.config["PROPAGATE_EXCEPTIONS"] = False
    response = client.get("/api/providers/3/slots?date=abc")
    app_module.app.config["PROPAGATE_EXCEPTIONS"] = None

    # should be a 400 "bad request" with a JSON error message
    assert response.status_code == 400
    assert response.is_json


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
