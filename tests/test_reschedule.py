# tests/test_reschedule.py


def get_appointment(db_connection, appointment_id):
    return db_connection.execute(
        "SELECT * FROM appointments WHERE id=?",
        (appointment_id,)
    ).fetchone()


def test_RS_001_reschedule_to_available_time(
    patient_client, helpers, db_connection
):
    """Reschedule appointment to an available time."""

    appointment_id = helpers["add_appointment"]()

    response = patient_client.post(
        f"/appointments/{appointment_id}/reschedule",
        data={"start_at": "2026-11-23T10:00"}
    )

    assert response.status_code in (200, 302)

    appointment = get_appointment(db_connection, appointment_id)

    assert appointment["start_at"] == "2026-11-23T10:00"
    assert appointment["end_at"] == "2026-11-23T10:20"
    assert appointment["version"] == 2
    assert appointment["status"] == "SCHEDULED"


def test_RS_002_reject_provider_conflict(
    patient_client, helpers, db_connection
):
    """Rescheduling into an occupied provider time is rejected."""

    appointment_id = helpers["add_appointment"](
        start_at="2026-11-23T09:00",
        end_at="2026-11-23T09:20"
    )

    helpers["add_appointment"](
        patient_id=2,
        start_at="2026-11-23T10:00",
        end_at="2026-11-23T10:20"
    )

    patient_client.post(
        f"/appointments/{appointment_id}/reschedule",
        data={"start_at": "2026-11-23T10:00"}
    )

    appointment = get_appointment(db_connection, appointment_id)

    assert appointment["start_at"] == "2026-11-23T09:00"
    assert appointment["version"] == 1


def test_RS_003_adjacent_appointment_boundary(
    patient_client, helpers, db_connection
):
    """Rescheduling to a time adjacent to another appointment is allowed."""

    appointment_id = helpers["add_appointment"](
        start_at="2026-11-23T09:00",
        end_at="2026-11-23T09:20"
    )

    helpers["add_appointment"](
        patient_id=2,
        start_at="2026-11-23T10:00",
        end_at="2026-11-23T10:20"
    )

    patient_client.post(
        f"/appointments/{appointment_id}/reschedule",
        data={"start_at": "2026-11-23T09:40"}
    )

    appointment = get_appointment(db_connection, appointment_id)

    assert appointment["start_at"] == "2026-11-23T09:40"


def test_RS_004_reschedule_to_same_start_time(
    patient_client, helpers, db_connection
):
    """Rescheduling to the same start time leaves the time unchanged."""

    appointment_id = helpers["add_appointment"]()

    patient_client.post(
        f"/appointments/{appointment_id}/reschedule",
        data={"start_at": "2026-11-23T09:00"}
    )

    appointment = get_appointment(db_connection, appointment_id)

    assert appointment["start_at"] == "2026-11-23T09:00"
    assert appointment["end_at"] == "2026-11-23T09:20"


def test_RS_005_current_appointment_excluded_from_overlap(
    patient_client, helpers, db_connection
):
    """The appointment being rescheduled should not conflict with itself."""

    appointment_id = helpers["add_appointment"]()

    patient_client.post(
        f"/appointments/{appointment_id}/reschedule",
        data={"start_at": "2026-11-23T09:40"}
    )

    appointment = get_appointment(db_connection, appointment_id)

    assert appointment["start_at"] == "2026-11-23T09:40"
    assert appointment["version"] == 2


def test_RS_006_reject_patient_conflict(
    patient_client, helpers, db_connection
):
    """Rescheduling should reject another appointment for the same patient."""

    appointment_id = helpers["add_appointment"](
        provider_id=3,
        start_at="2026-11-23T09:00",
        end_at="2026-11-23T09:20"
    )

    # Same patient, different provider, requested start time.
    helpers["add_appointment"](
        patient_id=1,
        provider_id=4,
        start_at="2026-11-23T10:00",
        end_at="2026-11-23T10:20"
    )

    patient_client.post(
        f"/appointments/{appointment_id}/reschedule",
        data={"start_at": "2026-11-23T10:00"}
    )

    appointment = get_appointment(db_connection, appointment_id)

    # This test is expected to expose the missing patient-conflict check
    # in the current reschedule route.
    assert appointment["start_at"] == "2026-11-23T09:00"


def test_RS_007_reschedule_recalculates_end_time(
    patient_client, helpers, db_connection
):
    """Rescheduling recalculates end time using appointment duration."""

    appointment_id = helpers["add_appointment"](
        type_id=2,
        start_at="2026-11-23T09:00",
        end_at="2026-11-23T09:40"
    )

    patient_client.post(
        f"/appointments/{appointment_id}/reschedule",
        data={"start_at": "2026-11-23T10:00"}
    )

    appointment = get_appointment(db_connection, appointment_id)

    assert appointment["start_at"] == "2026-11-23T10:00"
    assert appointment["end_at"] == "2026-11-23T10:40"


def test_RS_008_reschedule_cancelled_appointment(
    patient_client, helpers, db_connection
):
    """A cancelled appointment should not be rescheduled."""

    appointment_id = helpers["add_appointment"](
        status="CANCELLED"
    )

    patient_client.post(
        f"/appointments/{appointment_id}/reschedule",
        data={"start_at": "2026-11-23T10:00"}
    )

    appointment = get_appointment(db_connection, appointment_id)

    # Expected business rule: cancelled appointments cannot be rescheduled.
    assert appointment["start_at"] == "2026-11-23T09:00"
    assert appointment["status"] == "CANCELLED"


def test_RS_009_reschedule_nonexistent_appointment(patient_client):
    """Rescheduling an appointment that does not exist returns 404."""

    response = patient_client.post(
        "/appointments/99999/reschedule",
        data={"start_at": "2026-11-23T10:00"}
    )

    assert response.status_code == 404