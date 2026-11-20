# tests/test_provider_availability.py

from datetime import date


TEST_DATE = "2026-11-23"  # Monday


def get_slots(client, provider_id=3, test_date=TEST_DATE):
    response = client.get(
        f"/api/providers/{provider_id}/slots?date={test_date}"
    )
    assert response.status_code == 200
    return response.get_json()


def test_PA_001_matching_weekday_rule(client, helpers):
    """Matching weekday rule returns 20-minute appointment slots."""

    helpers["add_rule"](
        weekday=0,
        start_time="09:00",
        end_time="10:00"
    )

    data = get_slots(client)

    assert data["slots"]
    assert "09:00" in str(data["slots"])
    assert "09:20" in str(data["slots"])
    assert "09:40" in str(data["slots"])


def test_PA_002_no_matching_weekday(client, helpers):
    """No rule for the requested weekday returns no slots."""

    helpers["add_rule"](
        weekday=0,
        start_time="09:00",
        end_time="10:00"
    )

    data = get_slots(client, test_date="2026-11-24")

    assert data["slots"] == []


def test_PA_003_exactly_20_minute_rule(client, helpers):
    """A 20-minute rule should return exactly one slot."""

    helpers["add_rule"](
        weekday=0,
        start_time="09:00",
        end_time="09:20"
    )

    data = get_slots(client)

    assert len(data["slots"]) == 1
    assert "09:00" in str(data["slots"][0])


def test_PA_004_rule_shorter_than_20_minutes(client, helpers):
    """A rule shorter than 20 minutes should return no slots."""

    helpers["add_rule"](
        weekday=0,
        start_time="09:00",
        end_time="09:19"
    )

    data = get_slots(client)

    assert data["slots"] == []


def test_PA_005_existing_appointment_blocks_slot(
    client, helpers
):
    """An existing appointment should block its provider's slot."""

    helpers["add_rule"](
        weekday=0,
        start_time="09:00",
        end_time="10:00"
    )

    helpers["add_appointment"](
        start_at="2026-11-23T09:20",
        end_at="2026-11-23T09:40"
    )

    data = get_slots(client)

    assert "09:20" not in str(data["slots"])
    assert "09:00" in str(data["slots"])


def test_PA_006_cancelled_appointment_does_not_block_slot(
    client, helpers
):
    """Cancelled appointments should not block provider availability."""

    helpers["add_rule"](
        weekday=0,
        start_time="09:00",
        end_time="10:00"
    )

    helpers["add_appointment"](
        start_at="2026-11-23T09:20",
        end_at="2026-11-23T09:40",
        status="CANCELLED"
    )

    data = get_slots(client)

    assert "09:20" in str(data["slots"])


def test_PA_007_provider_without_availability_rules(client):
    """A provider without rules should have no available slots."""

    data = get_slots(client)

    assert data["slots"] == []


def test_PA_008_missing_date(client):
    """Missing date returns an empty slot list."""

    response = client.get("/api/providers/3/slots")

    assert response.status_code == 200

    data = response.get_json()

    assert data["date"] is None
    assert data["slots"] == []