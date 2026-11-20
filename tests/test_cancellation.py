# tests/test_cancellation.py


def get_appointment(db_connection, appointment_id):
    return db_connection.execute(
        "SELECT * FROM appointments WHERE id=?",
        (appointment_id,)
    ).fetchone()


def test_CA_001_cancel_scheduled_appointment(
    patient_client, helpers, db_connection
):
    """Cancelling a scheduled appointment changes its status."""

    appointment_id = helpers["add_appointment"]()

    response = patient_client.post(
        f"/appointments/{appointment_id}/cancel"
    )

    assert response.status_code in (200, 302)

    appointment = get_appointment(db_connection, appointment_id)

    assert appointment["status"] == "CANCELLED"
    assert appointment["version"] == 2

    audit = db_connection.execute(
        """SELECT * FROM audit_log
           WHERE action='CANCEL' AND object_id=?""",
        (str(appointment_id),)
    ).fetchone()

    assert audit is not None


def test_CA_002_cancel_already_cancelled_appointment(
    patient_client, helpers, db_connection
):
    """Test cancelling an appointment that is already cancelled."""

    appointment_id = helpers["add_appointment"](
        status="CANCELLED"
    )

    patient_client.post(
        f"/appointments/{appointment_id}/cancel"
    )

    appointment = get_appointment(db_connection, appointment_id)

    # Current route increments the version even when already cancelled.
    assert appointment["status"] == "CANCELLED"
    assert appointment["version"] == 2


def test_CA_003_cancel_nonexistent_appointment(
    patient_client, db_connection
):
    """Cancelling a nonexistent appointment should return not found."""

    response = patient_client.post(
        "/appointments/99999/cancel"
    )

    assert response.status_code == 404

    audit = db_connection.execute(
        """SELECT * FROM audit_log
           WHERE action='CANCEL' AND object_id='99999'"""
    ).fetchone()

    assert audit is None


def test_CA_004_cancellation_releases_provider_slot(
    patient_client, helpers, client
):
    """Cancelling an appointment should release its time slot."""

    helpers["add_rule"](
        weekday=0,
        start_time="09:00",
        end_time="10:00"
    )

    appointment_id = helpers["add_appointment"](
        start_at="2026-11-23T09:20",
        end_at="2026-11-23T09:40"
    )

    patient_client.post(
        f"/appointments/{appointment_id}/cancel"
    )

    response = client.get(
        "/api/providers/3/slots?date=2026-11-23"
    )

    assert response.status_code == 200
    assert "09:20" in str(response.get_json()["slots"])


def test_CA_005_cancellation_audit_and_version(
    patient_client, helpers, db_connection
):
    """Cancellation records the version and audit information."""

    appointment_id = helpers["add_appointment"]()

    patient_client.post(
        f"/appointments/{appointment_id}/cancel"
    )

    appointment = get_appointment(db_connection, appointment_id)

    assert appointment["version"] == 2
    assert appointment["status"] == "CANCELLED"

    audit = db_connection.execute(
        """SELECT * FROM audit_log
           WHERE action='CANCEL' AND object_id=?""",
        (str(appointment_id),)
    ).fetchone()

    assert audit is not None
    assert audit["actor_user_id"] == 1
    assert audit["created_at"] is not None