# tests/test_booking_conflicts.py

from datetime import datetime


BOOKING_DATE = "2026-11-23"


def booking_data(
    start_at="2026-11-23T09:00",
    provider_id=3,
    type_id=1,
    idempotency_key="test-key"
):
    return {
        "provider_id": str(provider_id),
        "type_id": str(type_id),
        "start_at": start_at,
        "reason": "Test appointment",
        "idempotency_key": idempotency_key
    }


def appointment_count(db_connection):
    return db_connection.execute(
        "SELECT COUNT(*) FROM appointments"
    ).fetchone()[0]


def test_BC_001_successful_booking(
    patient_client, db_connection
):
    """Valid booking creates a scheduled appointment."""

    response = patient_client.post(
        "/book",
        data=booking_data()
    )

    assert response.status_code in (200, 302)

    appointment = db_connection.execute(
        "SELECT * FROM appointments WHERE patient_id=1"
    ).fetchone()

    assert appointment is not None
    assert appointment["status"] == "SCHEDULED"
    assert appointment["start_at"] == "2026-11-23T09:00"
    assert appointment["end_at"] == "2026-11-23T09:20"
    assert appointment["location"] == "Room 101"
    assert appointment["version"] == 1

    audit = db_connection.execute(
        "SELECT * FROM audit_log WHERE action='BOOK'"
    ).fetchone()

    assert audit is not None


def test_BC_002_reject_provider_double_booking(
    patient_client, helpers, db_connection
):
    """Provider cannot have two overlapping appointments."""

    helpers["add_appointment"](
        start_at="2026-11-23T09:00",
        end_at="2026-11-23T09:20"
    )

    patient_client.post(
        "/book",
        data=booking_data(
            start_at="2026-11-23T09:00",
            idempotency_key="second-booking"
        )
    )

    assert appointment_count(db_connection) == 1


def test_BC_003_reject_patient_conflict(
    patient_client, helpers, db_connection
):
    """Patient cannot book another appointment at the same time."""

    helpers["add_appointment"](
        provider_id=4,
        start_at="2026-11-23T09:00",
        end_at="2026-11-23T09:20"
    )

    patient_client.post(
        "/book",
        data=booking_data(
            provider_id=3,
            idempotency_key="patient-conflict"
        )
    )

    assert appointment_count(db_connection) == 1


def test_BC_004_allow_different_patients_non_overlapping(
    patient_client, db_connection
):
    """Different patients can book non-overlapping appointments."""

    patient_client.post(
        "/book",
        data=booking_data(
            start_at="2026-11-23T09:00",
            idempotency_key="patient-one"
        )
    )

    with patient_client.session_transaction() as session:
        session["user_id"] = 2
        session["patient_id"] = 2

    patient_client.post(
        "/book",
        data=booking_data(
            start_at="2026-11-23T09:20",
            idempotency_key="patient-two"
        )
    )

    assert appointment_count(db_connection) == 2


def test_BC_005_same_patient_same_time_different_providers(
    patient_client, db_connection
):
    """Patient conflict rule is checked across different providers."""

    patient_client.post(
        "/book",
        data=booking_data(
            provider_id=3,
            start_at="2026-11-23T09:00",
            idempotency_key="provider-one"
        )
    )

    patient_client.post(
        "/book",
        data=booking_data(
            provider_id=4,
            start_at="2026-11-23T09:00",
            idempotency_key="provider-two"
        )
    )

    # Your patient_conflict function checks the patient and exact start time.
    assert appointment_count(db_connection) == 1


def test_BC_006_idempotency_key_prevents_duplicate_booking(
    patient_client, db_connection
):
    """Same patient and key should not create duplicate appointments."""

    data = booking_data(idempotency_key="same-key")

    patient_client.post("/book", data=data)
    patient_client.post("/book", data=data)

    assert appointment_count(db_connection) == 1


def test_BC_007_idempotency_key_scoped_to_patient(
    patient_client, db_connection
):
    """Different patients can use the same idempotency key."""

    data = booking_data(idempotency_key="shared-key")

    patient_client.post("/book", data=data)

    with patient_client.session_transaction() as session:
        session["user_id"] = 2
        session["patient_id"] = 2

    patient_client.post(
        "/book",
        data=booking_data(
            start_at="2026-11-23T09:20",
            idempotency_key="shared-key"
        )
    )

    assert appointment_count(db_connection) == 2


def test_BC_008_appointment_type_controls_duration(
    patient_client, db_connection
):
    """Appointment type determines the end time."""

    patient_client.post(
        "/book",
        data=booking_data(
            type_id=2,
            idempotency_key="forty-minute"
        )
    )

    appointment = db_connection.execute(
        "SELECT * FROM appointments"
    ).fetchone()

    assert appointment is not None
    assert appointment["end_at"] == "2026-11-23T09:40"


def test_BC_009_adjacent_appointments_are_allowed(
    patient_client, helpers, db_connection
):
    """Appointments meeting at the boundary should be allowed."""

    helpers["add_appointment"](
        start_at="2026-11-23T09:00",
        end_at="2026-11-23T09:20"
    )

    patient_client.post(
        "/book",
        data=booking_data(
            start_at="2026-11-23T09:20",
            idempotency_key="adjacent"
        )
    )

    assert appointment_count(db_connection) == 2


def test_BC_010_partial_overlap_is_rejected(
    patient_client, helpers, db_connection
):
    """Partially overlapping appointments should be rejected."""

    helpers["add_appointment"](
        start_at="2026-11-23T09:00",
        end_at="2026-11-23T09:20"
    )

    patient_client.post(
        "/book",
        data=booking_data(
            start_at="2026-11-23T09:10",
            idempotency_key="partial-overlap"
        )
    )

    assert appointment_count(db_connection) == 1


def test_BC_011_booking_contains_existing_appointment(
    patient_client, helpers, db_connection
):
    """A new booking that contains an existing appointment is rejected."""

    helpers["add_appointment"](
        start_at="2026-11-23T09:20",
        end_at="2026-11-23T09:40"
    )

    patient_client.post(
        "/book",
        data=booking_data(
            start_at="2026-11-23T09:00",
            type_id=2,
            idempotency_key="contains-existing"
        )
    )

    # This assertion may expose a bug in overlaps().
    assert appointment_count(db_connection) == 1


def test_BC_012_invalid_appointment_type(
    patient_client, db_connection
):
    """Invalid appointment type should not create a booking."""

    patient_client.post(
        "/book",
        data=booking_data(
            type_id=999,
            idempotency_key="invalid-type"
        )
    )

    assert appointment_count(db_connection) == 0