
# tests/conftest.py

import os
import pytest
import db as database
import app as application


@pytest.fixture
def app(tmp_path, monkeypatch):
    # Give each test its own SQLite database.
    test_db = tmp_path / "test_campuscare.db"
    monkeypatch.setattr(database, "DB_PATH", str(test_db))

    application.app.config.update(
        TESTING=True,
        PROPAGATE_EXCEPTIONS=True,
        SECRET_KEY="test-secret"
    )

    # Prevent the application's startup check from reinitializing
    # the database during a request.
    monkeypatch.setattr(application, "init_db", lambda: None)

    with application.app.app_context():

        # Open the temporary database.
        connection = database.get_db()

        # Load schema.sql WITHOUT loading seed.sql.
        schema_path = os.path.join(
            database.BASE_DIR,
            "schema.sql"
        )

        with open(schema_path, encoding="utf-8") as schema_file:
            connection.executescript(schema_file.read())

        # Test patient 1
        connection.execute("""
            INSERT INTO users
            (id, email, password, name, role, active)
            VALUES (1, 'patient@test.com', 'test', 'Test Patient', 'patient', 1)
        """)

        # Test patient 2
        connection.execute("""
            INSERT INTO users
            (id, email, password, name, role, active)
            VALUES (2, 'patient2@test.com', 'test', 'Second Patient', 'patient', 1)
        """)

        # Provider 1
        connection.execute("""
            INSERT INTO users
            (id, email, password, name, role, active)
            VALUES (3, 'provider@test.com', 'test', 'Test Provider', 'provider', 1)
        """)

        # Provider 2
        connection.execute("""
            INSERT INTO users
            (id, email, password, name, role, active)
            VALUES (4, 'provider2@test.com', 'test', 'Second Provider', 'provider', 1)
        """)

        connection.execute("""
            INSERT INTO patient_profiles (user_id)
            VALUES (1), (2)
        """)

        connection.execute("""
            INSERT INTO provider_profiles
            (user_id, specialty, location, timezone, active)
            VALUES
            (3, 'General Medicine', 'Room 101', 'America/New_York', 1),
            (4, 'General Medicine', 'Room 102', 'America/New_York', 1)
        """)

        # Appointment types: 20-minute and 40-minute appointments.
        connection.execute("""
            INSERT INTO appointment_types
            (id, code, name, duration_min, requires_intake, active)
            VALUES
            (1, 'CONSULT', 'Consultation', 20, 0, 1),
            (2, 'EXTENDED', 'Extended Consultation', 40, 0, 1)
        """)

        connection.commit()

    yield application.app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def patient_client(client):
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["role"] = "patient"
        session["patient_id"] = 1

    return client


@pytest.fixture
def provider_client(client):
    with client.session_transaction() as session:
        session["user_id"] = 3
        session["role"] = "provider"

    return client


@pytest.fixture
def db_connection(app):
    with app.app_context():
        yield database.get_db()


@pytest.fixture
def helpers(db_connection):
    """Shared functions for creating availability rules and appointments."""

    def add_rule(
        provider_id=3,
        weekday=0,
        start_time="09:00",
        end_time="11:00"
    ):
        db_connection.execute(
            """
            INSERT INTO availability_rules
            (provider_id, weekday, start_time, end_time,
             effective_start, effective_end, location)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                provider_id,
                weekday,
                start_time,
                end_time,
                "2026-01-01",
                "2027-12-31",
                "Room 101"
            )
        )
        db_connection.commit()

    def add_appointment(
        patient_id=1,
        provider_id=3,
        type_id=1,
        start_at="2026-11-23T09:00",
        end_at="2026-11-23T09:20",
        status="SCHEDULED",
        idempotency_key=None
    ):
        cursor = db_connection.execute(
            """
            INSERT INTO appointments
            (patient_id, provider_id, type_id, start_at, end_at,
             location, status, reason, created_at, version, idempotency_key)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                patient_id,
                provider_id,
                type_id,
                start_at,
                end_at,
                "Room 101",
                status,
                "Test appointment",
                "2026-11-20T09:00",
                1,
                idempotency_key
            )
        )
        db_connection.commit()
        return cursor.lastrowid

    return {
        "add_rule": add_rule,
        "add_appointment": add_appointment
    }
