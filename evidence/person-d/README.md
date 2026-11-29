# Person D - Jaylen Monroe

**Area:** Waitlist, APIs, reminders, retries, data consistency
**Test file:** tests/test_api_reminders.py
**Date run:** 11/20/2026
**Setup:** Python 3.12, pytest, a fresh copy of the seed data for each test

Risk: 1 = most harmful, 3 = least harmful

## Evidence
- `00-baseline-starter-suite.txt` - ran the provided tests first. 4 passed, 1 failed (`login.html` not found, because the templates aren't in a `templates/` folder after the upload).
- `01-test-run.txt` - my 7 tests (all show as xfail = expected failure because of a defect)
- `02-failure-details.txt` - same tests with `--runxfail`, which shows what actually happened
- `03-regression-run.txt` - re-ran everything on 11/29 after `main` was updated with the `templates/` folder. All 5 starter tests pass now (the login page loads), and my 7 tests still find the same defects since the app code didn't change.

## Summary
| ID | What I tested | Requirement | Technique | Risk | Status |
|---|---|---|---|---|---|
| TC-D01 | Reminder job run twice | FR-40, NFR-12 | Negative / retry | 1 | Fail |
| TC-D02 | Pat tries to see Casey's appointments | FR-41, FR-15 | Negative / authorization | 1 | Fail |
| TC-D03 | Staff-only message in patient API | FR-42, BR-09 | Negative / data privacy | 1 | Fail |
| TC-D04 | Reminders for past appointments | FR-39 | ECP (past vs upcoming) | 2 | Fail |
| TC-D05 | Slot API offers a booked time | FR-06, BR-01 | BVA / interval | 2 | Fail |
| TC-D06 | Data-quality report finds overlaps | FR-43 | Integration | 2 | Fail |
| TC-D07 | Waitlist offer for a booked slot | FR-22, BR-01 | Negative / integration | 2 | Fail |

## Test Cases

### TC-D01 - Reminder job run twice (Risk 1)
- **Requirement:** FR-40, NFR-12 | **Technique:** Negative / retry
- **Precondition:** Seed data (2 SCHEDULED appointments). Logged in as admin.
- **Steps:** `POST /jobs/reminders`, then `POST /jobs/reminders` again to act like a retry.
- **Expected:** 1 reminder per appointment.
- **Actual:** 2 reminders per appointment. A new one is added every time the job runs.
- **Status:** Fail -> DEF-D01

### TC-D02 - Pat tries to see Casey's appointments (Risk 1)
- **Requirement:** FR-41, FR-15 | **Technique:** Negative / authorization
- **Precondition:** Logged in as Pat (patient 1). Casey is patient 2.
- **Steps:** `GET /api/patient/2/appointments`
- **Expected:** 403 Forbidden.
- **Actual:** 200 OK with Casey's appointment (Dr. Morgan, 9/21 13:30, reason "Knee pain").
- **Status:** Fail -> DEF-D02

### TC-D03 - Staff-only message in patient API (Risk 1)
- **Requirement:** FR-42, BR-09 | **Technique:** Negative / data privacy
- **Precondition:** Dr. Lee writes a staff-only message ("STAFF ONLY note about Casey") in Casey's thread. Logged in as Pat.
- **Steps:** `GET /api/patient/1/appointments`
- **Expected:** The staff-only message is not in the response.
- **Actual:** The message shows up in a `staff_note` field on Pat's appointment.
- **Status:** Fail -> DEF-D03

### TC-D04 - Reminders for past appointments (Risk 2)
- **Requirement:** FR-39 | **Technique:** ECP (past vs upcoming appointments)
- **Precondition:** The seed appointments are in September 2026, which has already passed. Logged in as admin.
- **Steps:** `POST /jobs/reminders`
- **Expected:** No reminders for past appointments.
- **Actual:** 2 reminders sent for the September appointments.
- **Status:** Fail -> DEF-D04

### TC-D05 - Slot API offers a booked time (Risk 2)
- **Requirement:** FR-06, BR-01 | **Technique:** BVA / interval
- **Precondition:** Casey is booked with Dr. Morgan 9/21/2026 13:30-14:00.
- **Steps:** `GET /api/providers/4/slots?date=2026-09-21`
- **Expected:** 13:40 is not offered (it's inside Casey's appointment).
- **Actual:** 13:40 is offered.
- **Status:** Fail -> DEF-D05

### TC-D06 - Data-quality report finds overlaps (Risk 2)
- **Requirement:** FR-43 | **Technique:** Integration
- **Precondition:** Two Dr. Lee appointments, 12/7 10:00-10:40 and 10:20-10:40. Logged in as admin.
- **Steps:** `GET /admin/data-quality`
- **Expected:** The overlap is listed as an issue.
- **Actual:** No issues reported.
- **Status:** Fail -> DEF-D06

### TC-D07 - Waitlist offer for a booked slot (Risk 2)
- **Requirement:** FR-22, BR-01 | **Technique:** Negative / integration
- **Precondition:** Waitlist entry 1 is Pat waiting for Dr. Morgan. Casey already has Dr. Morgan 9/21 13:30. Logged in as front desk.
- **Steps:** `POST /waitlist/1/offer` with `slot_start=2026-09-21T13:30`
- **Expected:** The offer is rejected because the slot isn't free.
- **Actual:** The offer is created.
- **Status:** Fail -> DEF-D07

## Defects

| ID | Defect | Severity | Requirement |
|---|---|---|---|
| DEF-D01 | Reminder job makes duplicates every time it runs. It saves a `dedup_key` but never checks it. | High | FR-40, NFR-12 |
| DEF-D02 | Patient API only checks that you're logged in, not that it's your own data. Any patient can see anyone's appointments. | Critical | FR-41, FR-15 |
| DEF-D03 | Patient API grabs the provider's latest message from any thread, even staff-only ones about other patients. | Critical | FR-42, BR-09 |
| DEF-D04 | Reminder job sends to every SCHEDULED appointment, even past ones. | Medium | FR-39 |
| DEF-D05 | The overlap check in `domain.py` only looks at when other appointments start, so it misses one that started earlier. Booking uses the same check, so double-booking can happen (also Person B's area). | High | FR-06, FR-10, BR-01 |
| DEF-D06 | Data-quality report only checks for the exact same start time. | Medium | FR-43 |
| DEF-D07 | Waitlist offer doesn't check whether the slot is actually free. | Medium | FR-22 |

## Other things I noticed (not tested)
- There's no way for a patient to accept a waitlist offer (FR-23). The route doesn't exist, so it's **blocked**.
- Reminders always go by email, even though Casey's preference is SMS (FR-39).
- The slot API ignores blocked times and closed days (FR-06, BR-03).
- A bad date like `?date=abc` crashes with a 500 error instead of a JSON error (NFR-08).
- Reschedule and cancel don't check the version number, so one update could overwrite another (FR-45). This is more Person B's area.

## Why some things weren't tested
I focused on privacy and duplicate/overlap problems because those cause the most harm. Lower-risk items like performance (NFR-01), logging (NFR-13) and backups (NFR-14) were skipped because of time and because they don't directly affect patient data or scheduling.

## SRS problems
- FR-39 says "configured timing" for reminders, but it never says what the timing is.
- FR-40 says "reminder window" but doesn't define it.
