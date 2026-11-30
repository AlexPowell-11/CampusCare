
from pathlib import Path
from urllib import response

import pytest
import db as database
import app as application


# Create fresh temporary database for each test
@pytest.fixture
def qa_client(tmp_path, monkeypatch):
    test_db = tmp_path / "campuscare_test.db"

    monkeypatch.setattr(database, "DB_PATH", str(test_db))
    monkeypatch.setattr(application, "init_db", lambda: None)

    application.app.config.update(
        TESTING=True,
        SECRET_KEY="test-secret"
    )

    with application.app.app_context():
        connection = database.get_db()

        for filename in ("schema.sql", "seed.sql"):
            file_path = Path(database.BASE_DIR) / filename
            connection.executescript(
                file_path.read_text(encoding="utf-8")
            )

        connection.commit()

    yield application.app.test_client(), test_db


# A-01: Valid authentication across roles
@pytest.mark.parametrize("email,password,role", [
    ("pat@example.com", "student", "patient"),
    ("drlee@example.com", "provider", "provider"),
    ("frontdesk@example.com", "staff", "frontdesk"),
    ("nurse@example.com", "nurse", "nurse"),
    ("admin@example.com", "admin", "admin"),
])
def test_a01_valid_login(qa_client, email, password, role):
    client, _ = qa_client

    response = client.post("/login", data={
        "email": email,
        "password": password
    })

    assert response.status_code == 302

    with client.session_transaction() as session:
        assert session.get("user_id") is not None
        assert session.get("role") == role

    assert client.get("/").status_code == 200


# A-02: Invalid credentials mustn't authenticate
@pytest.mark.parametrize("email,password", [
    ("pat@example.com", "wrong"),
    ("unknown@example.com", "student"),
    ("", "student"),
    ("pat@example.com", ""),
])
def test_a02_invalid_login(qa_client, email, password):
    client, _ = qa_client

    response = client.post("/login", data={
        "email": email,
        "password": password
    })

    assert response.status_code == 200

    with client.session_transaction() as session:
        assert session.get("user_id") is None

    assert client.get("/").status_code == 302


# A-05: Inactive accounts must be denied authentication
def test_a05_inactive_account(qa_client):
    client, _ = qa_client

    with application.app.app_context():
        connection = database.get_db()
        connection.execute(
            "UPDATE users SET active = 0 WHERE email = ?",
            ("pat@example.com",)
        )
        connection.commit()

    response = client.post("/login", data={
        "email": "pat@example.com",
        "password": "student"
    })

    assert response.status_code == 200

    with client.session_transaction() as session:
        assert session.get("user_id") is None


# A-06: Logout invalidate access
def test_a06_logout(qa_client):
    client, _ = qa_client

    client.post("/login", data={
        "email": "pat@example.com",
        "password": "student"
    })

    response = client.get("/logout")
    assert response.status_code == 302

    with client.session_transaction() as session:
        assert session.get("user_id") is None

    assert client.get("/appointments/1").status_code == 302

# A-09: Patients appointment ownership
def test_a09_patient_appointment_access(qa_client):
    client, _ = qa_client

    client.post("/login", data={
        "email": "pat@example.com",
        "password": "student"
    })

    own_response = client.get("/appointments/1")
    other_response = client.get("/appointments/2")

    assert own_response.status_code == 200
    assert other_response.status_code in (403, 404)


# A-11: Provider ownership: assigned vs unassigned
def test_a11_provider_appointment_access(qa_client):
    client, _ = qa_client

    client.post("/login", data={
        "email": "drlee@example.com",
        "password": "provider"
    })

    own_response = client.get("/appointments/1")
    other_response = client.get("/appointments/2")

    assert own_response.status_code == 200
    assert other_response.status_code in (403, 404)


# A-12: Anonymous appointment access
def test_a12_anonymous_appointment_access(qa_client):
    client, _ = qa_client

    response = client.get("/appointments/1")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


# A-13: Administrator report permissions
@pytest.mark.parametrize("email,password,expected", [
    ("pat@example.com", "student", 403),
    ("drlee@example.com", "provider", 403),
    ("nurse@example.com", "nurse", 403),
    ("frontdesk@example.com", "staff", 403),
    ("admin@example.com", "admin", 200),
])
def test_a13_admin_report_access(qa_client, email, password, expected):
    client, _ = qa_client

    client.post("/login", data={
        "email": email,
        "password": password
    })

    response = client.get("/admin/data-quality")

    assert response.status_code == expected


# A-14: Unauthorized appointment modifications
@pytest.mark.parametrize("email,password,url,data", [
    (
        "pat@example.com", "student",
        "/appointments/2/cancel", {}
    ),
    (
        "pat@example.com", "student",
        "/appointments/2/reschedule",
        {"start_at": "2026-10-05T15:00"}
    ),
    (
        "drlee@example.com", "provider",
        "/appointments/2/status",
        {"status": "CHECKED_IN"}
    ),
])
def test_a14_unauthorized_changes(qa_client, email, password, url, data):
    client, _ = qa_client

    client.post("/login", data={
        "email": email,
        "password": password
    })

    with application.app.app_context():
        connection = database.get_db()
        before = connection.execute(
            "SELECT status, start_at, end_at, version "
            "FROM appointments WHERE id = 2"
        ).fetchone()
        original = tuple(before)

    response = client.post(url, data=data)

    with application.app.app_context():
        connection = database.get_db()
        after = connection.execute(
            "SELECT status, start_at, end_at, version "
            "FROM appointments WHERE id = 2"
        ).fetchone()

    assert tuple(after) == original, "Unauthorized request changed the appointment"
    assert response.status_code in (403, 404)

# A-17: Patient API authorization
@pytest.mark.parametrize("patient_id,expected", [
    (1, 200),
    (2, 403),
])
def test_a17_patient_api_access(qa_client, patient_id, expected):
    client, _ = qa_client

    client.post("/login", data={
        "email": "pat@example.com",
        "password": "student"
    })

    response = client.get(f"/api/patient/{patient_id}/appointments")

    if patient_id == 1:
        assert response.status_code == 200
        assert any(a["patient_id"] == 1 for a in response.get_json())
    else:
        assert response.status_code in (403, 404)
        assert b"Knee pain" not in response.data


# A-19: Patient-facing staff-only data exclusion
def test_a19_staff_only_data(qa_client):
    client, _ = qa_client
    private_note = "Private staff note for testing"

    with application.app.app_context():
        connection = database.get_db()

        connection.execute(
            "INSERT INTO message_threads "
            "(patient_id, provider_id, subject, status, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (1, 3, "Test thread", "OPEN", "2026-09-01")
        )

        connection.execute(
            "INSERT INTO messages "
            "(thread_id, sender_id, body, created_at, staff_only) "
            "VALUES (?, ?, ?, ?, ?)",
            (1, 3, private_note, "2026-09-01", 1)
        )
        connection.commit()

    client.post("/login", data={
        "email": "pat@example.com",
        "password": "student"
    })

    response = client.get("/api/patient/1/appointments")

    assert response.status_code == 200
    assert private_note not in response.get_data(as_text=True)
    assert all("staff_note" not in a for a in response.get_json())


# A-20: Adaptive password hashing
def test_a20_password_hashing(qa_client):
    _, _ = qa_client

    with application.app.app_context():
        connection = database.get_db()
        user = connection.execute(
            "SELECT password FROM users WHERE email = ?",
            ("pat@example.com",)
        ).fetchone()

    assert user["password"] != "student", "Password stored as plain text"


# A-21: CSRF protection
def test_a21_csrf_protection(qa_client):
    client, _ = qa_client

    client.post("/login", data={
        "email": "pat@example.com",
        "password": "student"
    })

    response = client.post("/appointments/1/cancel")

    with application.app.app_context():
        connection = database.get_db()
        appointment = connection.execute(
            "SELECT status FROM appointments WHERE id = 1"
        ).fetchone()

    assert appointment["status"] == "SCHEDULED"
    assert response.status_code in (400, 403)


# A-23: Identifier validation and SQL review
@pytest.mark.parametrize("url", [
    "/appointments/999999",
    "/appointments/not-an-id",
])
def test_a23_invalid_appointment_id(qa_client, url):
    client, _ = qa_client

    client.post("/login", data={
        "email": "pat@example.com",
        "password": "student"
    })

    response = client.get(url)

    assert response.status_code == 404
    assert b"Traceback" not in response.data
