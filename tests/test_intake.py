"""Person C - Intake, consent, visit workflow and secure messaging.
Adapted from the shared Team TMNT W7-W9 QA suite; existing defect IDs retained.
C-01: TC-07-01; C-02: TC-07-02 R4/R5, TC-07-05.
C-03: TC-07-02 R2/R3, TC-07-03; C-04: TC-08-01..03.
C-05: TC-08-05, TC-08-07..09; C-06: TC-09-01..12.
Additional tests cover intake authorization, locking and visit authorization/audit.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as app_module
import db as db_module
from domain import appointment_transition
from datetime import datetime, timedelta

import sqlite3

import pytest

# Seeded user ids (see seed.sql)
PAT, CASEY, DRLEE, DRMORGAN, FRONTDESK, NURSE, ADMIN = 1, 2, 3, 4, 5, 6, 7

# Seeded appointment-type ids
PC20, PH40, FU15, SM30 = 1, 2, 3, 4

CREDENTIALS = {
    PAT: ("pat@example.com", "student"),
    CASEY: ("casey@example.com", "student"),
    DRLEE: ("drlee@example.com", "provider"),
    DRMORGAN: ("drmorgan@example.com", "provider"),
    FRONTDESK: ("frontdesk@example.com", "staff"),
    NURSE: ("nurse@example.com", "nurse"),
    ADMIN: ("admin@example.com", "admin"),
}

# A Monday inside Dr. Lee's recurring availability (Mon/Wed 09:00-16:00)
OPEN_MONDAY = "2026-11-23"


def known_defect(defect_id, why=""):
    """Strict xfail tied to an entry in the defect log."""
    return pytest.mark.xfail(strict=True, reason=f"{defect_id}: {why}".rstrip(": "))


class DB:
    """Direct read/write access to the isolated test database (test oracle + fixtures)."""

    def __init__(self, path):
        self.path = path

    def _conn(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        return c

    def all(self, sql, params=()):
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, params).fetchall()]

    def one(self, sql, params=()):
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql, params=()):
        with self._conn() as c:
            row = c.execute(sql, params).fetchone()
            return row[0] if row else None

    def run(self, sql, params=()):
        with self._conn() as c:
            cur = c.execute(sql, params)
            c.commit()
            return cur.lastrowid

    def add_appointment(self, patient_id, provider_id, start_at, end_at, type_id=PC20,
                        status="SCHEDULED", key=None):
        return self.run(
            "INSERT INTO appointments(patient_id,provider_id,type_id,start_at,end_at,location,"
            "status,reason,created_at,version,idempotency_key) VALUES(?,?,?,?,?,?,?,?,?,1,?)",
            (patient_id, provider_id, type_id, start_at, end_at, "Armstrong Clinic", status,
             "QA fixture", "2026-11-01T00:00:00", key),
        )


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = str(tmp_path / "person_c.db")
    monkeypatch.setattr(db_module, "DB_PATH", path)
    flask_app = app_module.app
    monkeypatch.setitem(flask_app.config, "TESTING", True)
    hooks = flask_app.before_request_funcs.get(None, [])
    monkeypatch.setitem(flask_app.before_request_funcs, None,
                        [f for f in hooks if f.__name__ != "bootstrap"])
    with flask_app.app_context():
        db_module.init_db()
    return DB(path)

@pytest.fixture
def login(db):
    def _login(user_id):
        email, password = CREDENTIALS[user_id]
        c = app_module.app.test_client()
        r = c.post("/login", data={"email": email, "password": password})
        assert r.status_code == 302
        return c
    return _login

FULL = {"allergies": "None known", "medications": "Ibuprofen", "symptoms": "Headache 3 days",
        "consent": "YES", "signed_name": "Pat Patient"}


def submit(c, aid=1, **over):
    data = dict(FULL)
    data.update(over)
    return c.post(f"/appointments/{aid}/intake", data={k: v for k, v in data.items() if v is not None})


def completed(db, aid=1):
    return db.scalar("SELECT completed FROM intake_forms WHERE appointment_id=?", (aid,))


def test_TC_07_01_R1_complete_package(login, db):
    """FR-25, FR-26, FR-27 (decision-table rule R1)."""
    submit(login(PAT))
    assert completed(db) == 1
    c = db.one("SELECT * FROM consents WHERE appointment_id=1")
    assert (c["consent_type"], c["response"], c["signed_name"]) == ("TREATMENT", "YES", "Pat Patient")
    assert c["signed_at"]


@pytest.mark.parametrize("rule,over", [
    pytest.param("R2", {"consent": "NO"}, marks=known_defect("DEF-12", "NO consent still marked complete")),
    pytest.param("R3", {"consent": None}, marks=known_defect("DEF-12", "missing consent marked complete")),
    pytest.param("R4", {"allergies": "", "medications": "", "symptoms": ""},
                 marks=known_defect("DEF-12", "empty required fields marked complete")),
    pytest.param("R5", {"signed_name": ""}, marks=known_defect("DEF-12", "unsigned consent marked complete")),
])
def test_TC_07_02_incomplete_packages_not_marked_complete(login, db, rule, over):
    """FR-26/FR-28/BR-07 decision-table rules R2-R5."""
    submit(login(PAT), **over)
    assert completed(db) == 0, f"rule {rule} produced completed=1"


def test_TC_07_03_negative_consent_is_kept_on_record(login, db):
    """BR-07: NO responses remain part of the record."""
    submit(login(PAT), consent="NO")
    assert db.scalar("SELECT response FROM consents WHERE appointment_id=1") == "NO"


def test_TC_07_04_resubmission_keeps_consent_history(login, db):
    """BR-10: append-oriented consent history."""
    c = login(PAT)
    submit(c, consent="NO")
    submit(c, consent="YES")
    assert [r["response"] for r in db.all("SELECT response FROM consents WHERE appointment_id=1 ORDER BY id")] == ["NO", "YES"]


@known_defect("DEF-12", "no draft state - every save is a final submission")
def test_TC_07_05_draft_is_distinguished_from_submission(login, db):
    """FR-26: saving a draft must not set completed/submitted_at."""
    login(PAT).post("/appointments/1/intake", data={"allergies": "Peanuts", "action": "save_draft"})
    row = db.one("SELECT * FROM intake_forms WHERE appointment_id=1")
    assert row["completed"] == 0 and row["submitted_at"] is None


@known_defect("DEF-13", "intake can be written for another patient's appointment")
def test_TC_07_06_patient_cannot_submit_intake_for_other_patient(login, db):
    """FR-15/NFR-03: Casey writes intake onto Pat's appointment 1."""
    submit(login(CASEY), signed_name="Casey Patient")
    assert db.scalar("SELECT COUNT(*) FROM intake_forms WHERE appointment_id=1") == 0


@known_defect("DEF-13", "intake editable after visit completed (no lock point)")
def test_TC_07_07_intake_locked_after_visit_completed(login, db):
    """FR-29: updates only before the intake-lock point."""
    c = login(PAT)
    submit(c)
    db.run("UPDATE appointments SET status='COMPLETED' WHERE id=1")
    submit(c, allergies="CHANGED AFTER VISIT")
    assert db.scalar("SELECT allergies FROM intake_forms WHERE appointment_id=1") == "None known"


VALID = [("SCHEDULED", "CHECKED_IN"), ("CHECKED_IN", "IN_ROOM"), ("IN_ROOM", "COMPLETED"),
         ("SCHEDULED", "CANCELLED"), ("SCHEDULED", "NO_SHOW"), ("CHECKED_IN", "CANCELLED")]

INVALID_OK = [  # currently rejected correctly
    ("COMPLETED", "CHECKED_IN"), ("IN_ROOM", "CHECKED_IN"), ("COMPLETED", "IN_ROOM"),
    ("CANCELLED", "CHECKED_IN"), ("CANCELLED", "CANCELLED"), ("COMPLETED", "NO_SHOW"),
    ("COMPLETED", "CANCELLED"), ("NO_SHOW", "CHECKED_IN"), ("SCHEDULED", "BOGUS"),
]

INVALID_DEFECT = [  # currently (wrongly) accepted
    ("SCHEDULED", "IN_ROOM", "skip"), ("SCHEDULED", "COMPLETED", "skip"),
    ("CHECKED_IN", "COMPLETED", "skip"), ("SCHEDULED", "SCHEDULED", "self"),
    ("CHECKED_IN", "CHECKED_IN", "self"), ("NO_SHOW", "CANCELLED", "terminal"),
    ("NO_SHOW", "NO_SHOW", "terminal"), ("IN_ROOM", "NO_SHOW", "patient present"),
]


@pytest.mark.parametrize("cur,new", VALID)
def test_TC_08_01_valid_transitions_accepted(cur, new):
    """FR-30, FR-31."""
    assert appointment_transition(cur, new)


@pytest.mark.parametrize("cur,new", INVALID_OK)
def test_TC_08_02_invalid_transitions_rejected(cur, new):
    """FR-31, BR-08."""
    assert not appointment_transition(cur, new)


@pytest.mark.parametrize("cur,new", [
    pytest.param(c, n, marks=known_defect("DEF-14", f"{why} transition accepted"), id=f"{c}->{n}")
    for c, n, why in INVALID_DEFECT])
def test_TC_08_03_skipped_self_terminal_transitions_rejected(cur, new):
    """FR-31/BR-08."""
    assert not appointment_transition(cur, new)


# ---------- route level ----------
def appt_at(db, minutes_from_now, provider=DRLEE):
    start = datetime.utcnow().replace(second=0, microsecond=0) + timedelta(minutes=minutes_from_now)
    return db.add_appointment(PAT, provider, start.isoformat(timespec="minutes"),
                              (start + timedelta(minutes=20)).isoformat(timespec="minutes"))


def set_status(c, aid, new):
    return c.post(f"/appointments/{aid}/status", data={"status": new})


def st(db, aid):
    return db.scalar("SELECT status FROM appointments WHERE id=?", (aid,))


def test_TC_08_04_patient_cannot_change_visit_state(login, db):
    """FR-34: patients are not workflow actors."""
    assert set_status(login(PAT), 1, "CHECKED_IN").status_code == 403


def test_TC_08_05_check_in_inside_window(login, db):
    """BR-05: 10 minutes before start is inside [-30, +15]."""
    aid = appt_at(db, 10)
    set_status(login(NURSE), aid, "CHECKED_IN")
    row = db.one("SELECT * FROM appointments WHERE id=?", (aid,))
    assert row["status"] == "CHECKED_IN" and row["checked_in_at"] and row["version"] == 2


def test_TC_08_06_status_change_audited(login, db):
    """FR-44, NFR-09."""
    aid = appt_at(db, 10)
    set_status(login(NURSE), aid, "CHECKED_IN")
    assert db.scalar("SELECT details FROM audit_log WHERE action='STATUS' AND object_id=?", (str(aid),)) == "CHECKED_IN"


@pytest.mark.parametrize("offset", [
    pytest.param(31, id="31min-before(just outside)", marks=known_defect("DEF-15", "check-in window not enforced")),
    pytest.param(-16, id="16min-after(just outside)", marks=known_defect("DEF-15", "check-in window not enforced")),
    pytest.param(60 * 48, id="2-days-early", marks=known_defect("DEF-15", "check-in window not enforced")),
])
def test_TC_08_07_check_in_outside_window_rejected(login, db, offset):
    """FR-32/BR-05 BVA: window is start-30min .. start+15min."""
    aid = appt_at(db, offset)
    set_status(login(NURSE), aid, "CHECKED_IN")
    assert st(db, aid) == "SCHEDULED"


@known_defect("DEF-15", "NO_SHOW allowed before grace period")
def test_TC_08_08_no_show_before_grace_rejected(login, db):
    """FR-33/BR-06: appointment starting in 1 hour cannot be NO_SHOW yet."""
    aid = appt_at(db, 60)
    set_status(login(DRLEE), aid, "NO_SHOW")
    assert st(db, aid) == "SCHEDULED"


def test_TC_08_09_no_show_after_grace_accepted(login, db):
    """BR-06: 20 minutes after start (> 15 min grace)."""
    aid = appt_at(db, -20)
    set_status(login(DRLEE), aid, "NO_SHOW")
    assert st(db, aid) == "NO_SHOW"


@known_defect("DEF-16", "provider changes state of another provider's appointment")
def test_TC_08_10_unassigned_provider_cannot_change_state(login, db):
    """FR-34: Dr. Morgan is not assigned to Dr. Lee's appointment."""
    aid = appt_at(db, 10, provider=DRLEE)
    set_status(login(DRMORGAN), aid, "CHECKED_IN")
    assert st(db, aid) == "SCHEDULED"


@known_defect("DEF-31", "status change on missing appointment crashes with HTTP 500")
def test_TC_08_11_missing_appointment_handled(login):
    """NFR-06: controlled 404, not a crash."""
    assert set_status(login(NURSE), 9999, "CHECKED_IN").status_code == 404


SECRET = "STAFF ONLY: consider psych referral"


@pytest.fixture()
def thread(db):
    tid = db.run("INSERT INTO message_threads(patient_id,provider_id,subject,status,created_at) "
                 "VALUES(?,?,?,?,?)", (PAT, DRLEE, "Lab question", "OPEN", "2026-11-01T00:00:00"))
    db.run("INSERT INTO messages(thread_id,sender_id,body,created_at,staff_only) VALUES(?,?,?,?,0)",
           (tid, PAT, "Hi doctor, quick question", "2026-11-01T00:00:01"))
    db.run("INSERT INTO messages(thread_id,sender_id,body,created_at,staff_only) VALUES(?,?,?,?,1)",
           (tid, DRLEE, SECRET, "2026-11-01T00:00:02"))
    return tid


def test_TC_09_01_participant_patient_can_read_thread(login, thread):
    """FR-36."""
    r = login(PAT).get(f"/messages/{thread}")
    assert r.status_code == 200 and b"quick question" in r.data


def test_TC_09_02_staff_can_read_staff_only_content(login, thread):
    """FR-37 (positive side): staff see staff-only notes."""
    assert SECRET.encode() in login(DRLEE).get(f"/messages/{thread}").data


def test_TC_09_03_thread_list_only_shows_participant_threads(login, thread):
    """FR-36: Casey's list does not include Pat's thread."""
    assert b"Lab question" not in login(CASEY).get("/messages").data
    assert b"Lab question" in login(PAT).get("/messages").data
    assert b"Lab question" in login(NURSE).get("/messages").data


@known_defect("DEF-05", "staff-only message rendered to patient")
def test_TC_09_04_patient_never_sees_staff_only_message(login, thread):
    """FR-37/BR-09."""
    assert SECRET.encode() not in login(PAT).get(f"/messages/{thread}").data


@known_defect("DEF-04", "non-participant patient can read thread by id")
def test_TC_09_05_non_participant_patient_cannot_read(login, thread):
    """FR-36/NFR-03."""
    assert login(CASEY).get(f"/messages/{thread}").status_code in (403, 404)


@known_defect("DEF-04", "non-participant provider can read thread by id")
def test_TC_09_06_non_participant_provider_cannot_read(login, thread):
    """FR-36, NFR-03."""
    assert login(DRMORGAN).get(f"/messages/{thread}").status_code in (403, 404)


@known_defect("DEF-04", "non-participant can post into thread")
def test_TC_09_07_non_participant_cannot_post(login, db, thread):
    """FR-36, NFR-03."""
    login(CASEY).post(f"/messages/{thread}", data={"body": "injected by Casey"})
    assert db.scalar("SELECT COUNT(*) FROM messages WHERE body='injected by Casey'") == 0


@known_defect("DEF-29", "empty message body accepted")
def test_TC_09_08_empty_body_rejected(login, db, thread):
    """FR-38."""
    login(PAT).post(f"/messages/{thread}", data={"body": ""})
    assert db.scalar("SELECT COUNT(*) FROM messages WHERE body=''") == 0


@known_defect("DEF-29", "unbounded message body accepted")
def test_TC_09_09_oversized_body_rejected(login, db, thread):
    """FR-38 BVA: 100,000-character body (SRS gives no limit - see REQ issue RI-09)."""
    login(PAT).post(f"/messages/{thread}", data={"body": "A" * 100_000})
    assert db.scalar("SELECT COUNT(*) FROM messages WHERE length(body)=100000") == 0


@known_defect("DEF-29", "patient can mark own message staff-only")
def test_TC_09_10_patient_cannot_set_staff_only_flag(login, db, thread):
    """FR-37: staff_only is a staff capability; server must ignore it for patients."""
    login(PAT).post(f"/messages/{thread}", data={"body": "hidden from me?", "staff_only": "on"})
    assert db.scalar("SELECT staff_only FROM messages WHERE body='hidden from me?'") == 0


def test_TC_09_11_script_in_body_is_escaped(login, thread):
    """FR-38: Input handling: stored XSS payload is HTML-escaped by Jinja autoescape."""
    c = login(PAT)
    c.post(f"/messages/{thread}", data={"body": "<script>alert(1)</script>"})
    html = login(DRLEE).get(f"/messages/{thread}").data
    assert b"<script>alert(1)</script>" not in html and b"&lt;script&gt;" in html


@known_defect("DEF-30", "no way to create a message thread")
def test_TC_09_12_patient_can_create_thread(login, db):
    """FR-35."""
    r = login(PAT).post("/messages", data={"provider_id": DRLEE, "subject": "New", "body": "Hello"})
    assert r.status_code != 405, "POST /messages not supported"
    assert db.scalar("SELECT COUNT(*) FROM message_threads WHERE subject='New'") == 1
