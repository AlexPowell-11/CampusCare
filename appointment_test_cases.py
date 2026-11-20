"""
CampusCare 2.0 — Appointment Workflow Test Cases
================================================
This file is a Python/pytest test-case catalog based on the supplied Flask routes.

IMPORTANT:
- These are documented test specifications, not verified passing automated tests.
- The supplied source excerpt does not include db.py, domain.py, auth.py, schema,
  or the test fixtures needed to execute database-backed tests.
- Each case includes the requested fields: ID, technique, precondition, steps,
  expected, actual, evidence, and pass/fail.
- Actual/evidence/status remain NOT RUN until the application is executed.

Usage:
    python campuscare_test_cases.py
    pytest -q campuscare_test_cases.py

The pytest test is intentionally a specification check. To turn these into
end-to-end tests, connect each case to a seeded test database and Flask test client.
"""

from dataclasses import dataclass, asdict
from typing import List
import json


@dataclass
class TestCase:
    test_case_id: str
    title: str
    testing_technique: str
    precondition: str
    test_data: str
    steps: str
    expected: str
    actual: str = "NOT RUN — record observed result after execution."
    evidence: str = "TO CAPTURE — screenshot, HTTP response, logs, and/or database query."
    pass_fail: str = "NOT RUN"


TEST_CASES: List[TestCase] = [
    TestCase(
        test_case_id="PA-001",
        title="Return slots for matching weekday rule",
        testing_technique="Integration / Positive",
        precondition="Provider has a matching weekday availability rule (09:00–10:00) and no conflicting appointments.",
        test_data="Provider ID and matching date",
        steps="GET /api/providers/{provider_id}/slots?date={date}; inspect JSON slots.",
        expected="HTTP 200; slots are returned in 20-minute increments within the rule, excluding conflicts.",
    ),
    TestCase(
        test_case_id="PA-002",
        title="No slots when date has no matching weekday rule",
        testing_technique="ECP / Negative",
        precondition="Provider has rules on other weekdays but none for selected date.",
        test_data="Provider ID; date with unmatched weekday",
        steps="GET slots for selected date; inspect slots array.",
        expected="Successful JSON response with an empty slots array.",
    ),
    TestCase(
        test_case_id="PA-003",
        title="Availability interval exactly 20 minutes",
        testing_technique="BVA",
        precondition="Provider has a 09:00–09:20 rule and no conflicts.",
        test_data="Start 09:00; end 09:20",
        steps="GET slots for the rule date; inspect returned values.",
        expected="Exactly one candidate slot at 09:00.",
    ),
    TestCase(
        test_case_id="PA-004",
        title="Availability interval shorter than 20 minutes",
        testing_technique="BVA / Negative",
        precondition="Provider has a 09:00–09:19 rule.",
        test_data="Start 09:00; end 09:19",
        steps="GET slots for the rule date; inspect slots.",
        expected="No candidate slot is returned.",
    ),
    TestCase(
        test_case_id="PA-005",
        title="Exclude slot overlapping provider appointment",
        testing_technique="Integration / ECP",
        precondition="Provider has 09:00–10:00 rule and an active appointment overlapping one candidate slot.",
        test_data="Existing appointment 09:20–09:40",
        steps="GET slots; verify 09:20 is absent and unaffected slots remain.",
        expected="Overlapping slot is omitted; unaffected slots remain.",
    ),
    TestCase(
        test_case_id="PA-006",
        title="Cancelled appointment does not block availability",
        testing_technique="Decision Table / Integration",
        precondition="Provider has 09:00–10:00 rule and a CANCELLED appointment at 09:20–09:40.",
        test_data="Cancelled appointment at 09:20–09:40",
        steps="GET slots; inspect whether 09:20 is returned.",
        expected="Cancelled appointment should not block slot if overlaps() excludes CANCELLED records; verify domain.py.",
    ),
    TestCase(
        test_case_id="PA-007",
        title="Provider with no availability rules",
        testing_technique="ECP / Negative",
        precondition="Provider exists but has no availability_rules rows.",
        test_data="Provider ID; valid date",
        steps="GET slots for provider and date.",
        expected="Successful JSON response with empty slots array.",
    ),
    TestCase(
        test_case_id="PA-008",
        title="Availability request missing date",
        testing_technique="Negative",
        precondition="Provider exists and has availability rules.",
        test_data="GET /api/providers/{provider_id}/slots without date",
        steps="Send request without date; inspect response.",
        expected="Supplied code returns JSON with date=null and empty slots; verify intended API contract.",
    ),
    TestCase(
        test_case_id="BC-001",
        title="Book an available provider time",
        testing_technique="Integration / Positive",
        precondition="Patient is logged in or staff supplies patient_id; provider/type valid; no provider or patient conflict.",
        test_data="Provider ID; active type ID; free start time; unique key",
        steps="POST /book with provider_id, type_id, start_at, optional reason and idempotency_key; inspect appointment and DB.",
        expected="Appointment created as SCHEDULED with calculated end_at, provider location, version 1, and BOOK audit event.",
    ),
    TestCase(
        test_case_id="BC-002",
        title="Reject provider double-booking",
        testing_technique="ECP / Integration",
        precondition="Provider has a non-cancelled appointment overlapping requested interval; patient has no conflict.",
        test_data="Existing provider appointment; overlapping new interval",
        steps="POST /book for same provider/time; inspect redirect/flash and DB.",
        expected="Booking rejected with 'Selected time is unavailable'; no new appointment.",
    ),
    TestCase(
        test_case_id="BC-003",
        title="Reject patient scheduling conflict",
        testing_technique="ECP / Integration",
        precondition="Patient has an appointment conflicting with requested time; selected provider is free.",
        test_data="Patient's existing appointment; conflicting requested time",
        steps="POST /book for same patient and free provider; inspect DB.",
        expected="Booking rejected; no new appointment inserted.",
    ),
    TestCase(
        test_case_id="BC-004",
        title="Allow different patients at non-overlapping times",
        testing_technique="ECP / Positive",
        precondition="Provider is free in two separate intervals; both patients valid.",
        test_data="Patient A at 09:00; Patient B at 09:40",
        steps="Book each patient in a non-overlapping interval; query both records.",
        expected="Both bookings succeed.",
    ),
    TestCase(
        test_case_id="BC-005",
        title="Same time with different providers",
        testing_technique="ECP / Business-rule validation",
        precondition="Providers P and Q are free; patient has no existing appointment.",
        test_data="Same patient and start time; different providers",
        steps="Book with P, then Q at same time; inspect both records.",
        expected="Acceptance depends on patient_conflict() business rule; confirm helper implementation.",
    ),
    TestCase(
        test_case_id="BC-006",
        title="Repeated submission with same idempotency key",
        testing_technique="Integration / Decision Table",
        precondition="First booking for patient/key succeeded.",
        test_data="Same patient ID and idempotency key",
        steps="Submit identical POST /book twice; query records for patient/key.",
        expected="Second request redirects to existing appointment; only one row exists.",
    ),
    TestCase(
        test_case_id="BC-007",
        title="Same idempotency key for different patients",
        testing_technique="ECP / Negative",
        precondition="Patient A has appointment using key K; Patient B is valid.",
        test_data="Same key K; different patient IDs",
        steps="Book for Patient A then Patient B using K; query both patients.",
        expected="Patient B is not redirected to Patient A's appointment; normal conflict checks apply.",
    ),
    TestCase(
        test_case_id="BC-008",
        title="End time uses appointment type duration",
        testing_technique="BVA / Integration",
        precondition="Two active appointment types have known different durations; no conflicts.",
        test_data="Type A 20 minutes; Type B 40 minutes",
        steps="Book each type at known start times; inspect stored start_at/end_at.",
        expected="end_at equals start_at plus selected type duration.",
    ),
    TestCase(
        test_case_id="BC-009",
        title="Booking adjacent to existing appointment",
        testing_technique="BVA",
        precondition="Existing provider appointment ends at 10:00; patient has no conflict.",
        test_data="New appointment starts exactly 10:00",
        steps="POST /book with start_at 10:00; inspect result.",
        expected="If overlap uses half-open intervals, adjacent appointments are allowed; verify overlaps() boundary behavior.",
    ),
    TestCase(
        test_case_id="BC-010",
        title="Partial overlap with existing appointment",
        testing_technique="BVA / Negative",
        precondition="Provider has appointment 10:00–10:40; requested interval is 09:40–10:20.",
        test_data="Requested interval 09:40–10:20",
        steps="POST /book; inspect response and DB.",
        expected="Booking rejected because intervals overlap.",
    ),
    TestCase(
        test_case_id="BC-011",
        title="Requested booking fully contains existing appointment",
        testing_technique="BVA / Negative",
        precondition="Provider has appointment 10:00–10:20; requested duration covers 09:40–10:40.",
        test_data="Requested interval 09:40–10:40",
        steps="POST /book; inspect response and DB.",
        expected="Booking rejected because requested interval contains/overlaps existing appointment.",
    ),
    TestCase(
        test_case_id="BC-012",
        title="Invalid or missing appointment type",
        testing_technique="Negative / ECP",
        precondition="Patient is logged in; submit nonexistent or missing type_id.",
        test_data="Invalid type_id or omitted type_id",
        steps="POST /book; record status, response, logs, and DB state.",
        expected="Controlled validation error and no appointment. Code currently dereferences typ['duration_min']; unhandled error would be a defect.",
    ),
    TestCase(
        test_case_id="CA-001",
        title="Cancel a scheduled appointment",
        testing_technique="Integration / Positive",
        precondition="A SCHEDULED appointment exists; user is logged in.",
        test_data="Appointment ID",
        steps="POST /appointments/{aid}/cancel; inspect appointment and audit_log.",
        expected="Status CANCELLED; version +1; CANCEL audit event inserted and committed.",
    ),
    TestCase(
        test_case_id="CA-002",
        title="Cancel already-cancelled appointment",
        testing_technique="Decision Table / State testing",
        precondition="Appointment exists with status CANCELLED and known version.",
        test_data="Already-cancelled appointment ID",
        steps="Record version/audit; POST cancel again; query status, version, audit.",
        expected="Current route increments version and writes another CANCEL audit event. Confirm whether repeat cancellation is allowed.",
    ),
    TestCase(
        test_case_id="CA-003",
        title="Cancel nonexistent appointment ID",
        testing_technique="Negative / ECP",
        precondition="User is logged in; appointment ID does not exist.",
        test_data="Nonexistent appointment ID",
        steps="POST cancel; record response and DB state.",
        expected="Expected controlled not-found response and no audit event. Code does not visibly check affected row.",
    ),
    TestCase(
        test_case_id="CA-004",
        title="Cancelled appointment releases provider slot",
        testing_technique="Integration",
        precondition="Scheduled appointment blocks a generated slot; record slots before cancellation.",
        test_data="Appointment ID, provider ID, date",
        steps="GET slots; cancel appointment; GET slots again; compare.",
        expected="Slot becomes available if overlaps() ignores CANCELLED appointments.",
    ),
    TestCase(
        test_case_id="CA-005",
        title="Verify cancellation audit and version",
        testing_technique="Database Integration",
        precondition="Scheduled appointment has known version and audit baseline.",
        test_data="Appointment ID and prior version",
        steps="POST cancel; query appointment status/version and matching audit_log record.",
        expected="Status CANCELLED; version prior+1; CANCEL audit row has actor and timestamp.",
    ),
    TestCase(
        test_case_id="RS-001",
        title="Reschedule to available time",
        testing_technique="Integration / Positive",
        precondition="Scheduled appointment exists; same provider has no conflict at new time.",
        test_data="Appointment ID; free new start time",
        steps="Record original values; POST reschedule; query appointment.",
        expected="start_at updated; end_at recalculated; version +1; other appointment fields/status unchanged.",
    ),
    TestCase(
        test_case_id="RS-002",
        title="Reject reschedule into provider conflict",
        testing_technique="ECP / Integration",
        precondition="Appointment A and another non-cancelled appointment occupy conflicting time for same provider.",
        test_data="Appointment A ID; conflicting new start",
        steps="POST reschedule; inspect message and DB values.",
        expected="'Unavailable' flash; Appointment A start/end/version unchanged.",
    ),
    TestCase(
        test_case_id="RS-003",
        title="Reschedule adjacent to another appointment",
        testing_technique="BVA",
        precondition="Another provider appointment ends exactly at proposed new start.",
        test_data="Existing end 10:00; proposed start 10:00",
        steps="POST reschedule to 10:00; inspect stored values.",
        expected="If half-open intervals are used, adjacent appointments do not conflict; verify overlaps().",
    ),
    TestCase(
        test_case_id="RS-004",
        title="Reschedule to same start time",
        testing_technique="BVA / State testing",
        precondition="Appointment exists and no other appointment conflicts.",
        test_data="New start equals current start",
        steps="Record values; POST reschedule with same start; query row.",
        expected="Time remains the same; current route increments version if no overlap. Confirm whether this is intended.",
    ),
    TestCase(
        test_case_id="RS-005",
        title="Exclude appointment being moved from overlap check",
        testing_technique="Integration",
        precondition="Appointment A is the only appointment for provider in its current interval.",
        test_data="Appointment A ID; free new time",
        steps="Reschedule A; verify its old interval does not block operation; query row.",
        expected="Reschedule succeeds because overlaps() receives aid as exclusion argument.",
    ),
    TestCase(
        test_case_id="RS-006",
        title="Reject patient conflict during reschedule",
        testing_technique="Integration / Negative",
        precondition="Patient has another appointment at proposed time with Provider Q; moved appointment uses Provider P, which is free.",
        test_data="Appointment A ID; patient's other appointment; conflicting start",
        steps="POST reschedule; inspect response and DB.",
        expected="Expected business rule is reject patient conflict. Supplied route checks provider overlap only; success indicates likely defect.",
    ),
    TestCase(
        test_case_id="RS-007",
        title="Recalculate end time after rescheduling",
        testing_technique="BVA / Integration",
        precondition="Appointment has known type duration.",
        test_data="Known duration, e.g. 40 minutes; new start",
        steps="POST reschedule; query start/end; calculate expected end.",
        expected="end_at equals new start plus appointment type duration.",
    ),
    TestCase(
        test_case_id="RS-008",
        title="Reschedule an already-cancelled appointment",
        testing_technique="Decision Table / State testing",
        precondition="Appointment exists with status CANCELLED.",
        test_data="Cancelled appointment ID; free proposed time",
        steps="POST reschedule; query status/start/end/version.",
        expected="Current route does not check status and may update cancelled appointment. Confirm intended rule; if disallowed, status guard is missing.",
    ),
    TestCase(
        test_case_id="RS-009",
        title="Reschedule nonexistent appointment ID",
        testing_technique="Negative / ECP",
        precondition="No appointment exists with selected ID.",
        test_data="Nonexistent appointment ID; valid start time",
        steps="POST reschedule; record response and logs.",
        expected="Expected controlled 404/not-found and no DB changes. Code dereferences a['type_id'] without checking a.",
    ),
]


def print_test_cases() -> None:
    """Print all cases in a readable format."""
    for case in TEST_CASES:
        print("=" * 88)
        print(f"{case.test_case_id}: {case.title}")
        print(f"Technique: {case.testing_technique}")
        print(f"Precondition: {case.precondition}")
        print(f"Test data: {case.test_data}")
        print(f"Steps: {case.steps}")
        print(f"Expected: {case.expected}")
        print(f"Actual: {case.actual}")
        print(f"Evidence: {case.evidence}")
        print(f"Pass/Fail: {case.pass_fail}")
    print("=" * 88)
    print(f"Total test cases: {len(TEST_CASES)}")
    print(f"Not run: {sum(case.pass_fail == 'NOT RUN' for case in TEST_CASES)}")


def export_json(filename: str = "campuscare_test_cases.json") -> None:
    """Export the test-case catalog to JSON for tracking/reporting."""
    with open(filename, "w", encoding="utf-8") as output:
        json.dump([asdict(case) for case in TEST_CASES], output, indent=2, ensure_ascii=False)
    print(f"Exported {len(TEST_CASES)} test cases to {filename}")


# Pytest checks that protect the completeness and traceability of the catalog.
# These do not execute the Flask application or prove that a workflow passes.
def test_catalog_contains_34_cases():
    assert len(TEST_CASES) == 34


def test_all_test_case_ids_are_unique():
    ids = [case.test_case_id for case in TEST_CASES]
    assert len(ids) == len(set(ids))


def test_all_cases_have_required_fields():
    for case in TEST_CASES:
        assert case.test_case_id
        assert case.title
        assert case.testing_technique
        assert case.precondition
        assert case.steps
        assert case.expected
        assert case.actual
        assert case.evidence
        assert case.pass_fail in {"NOT RUN", "PASS", "FAIL"}


def test_all_four_requested_workflows_are_covered():
    prefixes = {case.test_case_id.split("-")[0] for case in TEST_CASES}
    assert prefixes == {"PA", "BC", "CA", "RS"}


if __name__ == "__main__":
    print_test_cases()
    export_json()
