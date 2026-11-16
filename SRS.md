# Project 2 - CampusCare 2.0: Clinical Appointment, Intake, and Communication System

## 1. Purpose and Product Context
CampusCare is a synthetic-data outpatient clinic application that coordinates provider schedules, appointment types, patient booking, cancellations/rescheduling, waitlists, pre-visit intake and consent, check-in status, secure messaging, reminder notifications, API access, and administrative data-quality review. No real health information is included; the project is designed to exercise scheduling logic, authorization, privacy-oriented quality requirements, temporal boundaries, and stateful workflows.

## 2. Intended Users and Roles
- **Patient:** Book and manage appointments, complete intake/consent, join waitlists, and exchange secure messages.
- **Provider:** View assigned schedule, progress visits through clinical states, and communicate with assigned patients.
- **Front Desk:** Book on behalf of patients, manage waitlists/offers, check patients in, and resolve scheduling issues.
- **Nurse:** Support check-in/rooming workflows and participate in authorized patient communication.
- **Administrator:** Configure reference data, run reminder/data-quality operations, and review audit evidence.

## 3. Scope
### 3.1 In Scope
- Recurring provider availability with date-range applicability and schedule exceptions.
- Multiple appointment types with different durations and intake requirements.
- Patient/staff booking, cancellation, rescheduling, idempotency, and overlap controls.
- Waitlist entries and expiring slot offers.
- Pre-visit intake, consent capture, and visit status workflow.
- Secure patient/provider messaging with staff-only content support.
- Reminder-notification job and scheduling/status APIs.
- Administrative audit and data-quality reporting using synthetic data only.
### 3.2 Out of Scope
- Diagnosis, prescribing, medical billing, insurance adjudication, laboratory results, or clinical decision support.
- Real HIPAA-regulated production deployment or real patient information.
- Video telehealth, e-prescribing, or EHR integration.
- Real SMS/email provider accounts.

## 4. Functional Requirements
| ID | Requirement |
|---|---|
| FR-01 | The system shall maintain active/inactive users with patient, provider, front-desk, nurse, and administrator roles. |
| FR-02 | Each provider shall have a specialty, primary location, timezone, and active status. |
| FR-03 | Administrators shall be able to configure appointment types with code, display name, duration, intake requirement, and active status. |
| FR-04 | Provider availability shall support recurring weekday rules with start/end times, location, and effective date range. |
| FR-05 | Provider schedule exceptions shall support closures and bounded blocked intervals that override recurring availability. |
| FR-06 | A slot-search operation shall return only times that fit entirely within provider availability and do not overlap blocking exceptions. |
| FR-07 | Slot availability shall consider the requested appointment-type duration rather than assuming a single fixed duration. |
| FR-08 | Patients shall be able to book an available appointment for themselves. |
| FR-09 | Authorized front-desk staff shall be able to book an available appointment on behalf of a patient. |
| FR-10 | A booking request shall reject any interval that overlaps a non-cancelled appointment for the same provider. |
| FR-11 | A booking request shall reject any interval that overlaps a non-cancelled appointment for the same patient. |
| FR-12 | Booking shall support a client idempotency key so a retry creates at most one appointment. |
| FR-13 | Stored appointment times shall preserve an unambiguous instant and the provider/location timezone context needed for display. |
| FR-14 | A successful booking shall record patient, provider, type, start, end, location, reason, status, version, and creation time. |
| FR-15 | Patients shall be able to view only their own appointments and patient-visible appointment data. |
| FR-16 | Providers shall be able to view only appointments assigned to them unless granted a broader administrative role. |
| FR-17 | A patient or authorized staff member shall be able to cancel an eligible scheduled appointment and the released interval shall become bookable. |
| FR-18 | Rescheduling shall validate the new complete interval using the same conflict, availability, exception, and authorization rules as initial booking. |
| FR-19 | Rescheduling shall preserve an auditable history of the prior schedule and actor responsible for the change. |
| FR-20 | Patients shall be able to create a waitlist entry specifying appointment type, optional provider, acceptable date window, and preference/priority inputs. |
| FR-21 | Waitlist candidate ordering shall be deterministic and based on documented priority and request time. |
| FR-22 | Authorized staff shall be able to offer a matching released slot to an eligible waitlist entry for a configured expiration period. |
| FR-23 | Accepting a valid waitlist offer shall atomically create the appointment and close the offer/entry; an expired offer shall not be accepted. |
| FR-24 | Appointment types marked as requiring intake shall expose an intake workflow before the visit. |
| FR-25 | Patients shall be able to enter allergies, medications, symptoms/reason detail, and other synthetic intake information. |
| FR-26 | The system shall validate required intake fields and distinguish draft data from a completed submission. |
| FR-27 | The system shall capture required consent responses, signer name, consent type, and signing time. |
| FR-28 | An intake package shall not be considered complete when a required consent response is negative or missing. |
| FR-29 | Patients shall be able to update eligible intake information before the documented intake-lock point. |
| FR-30 | The visit state model shall support SCHEDULED, CHECKED_IN, IN_ROOM, COMPLETED, CANCELLED, and NO_SHOW states. |
| FR-31 | Visit-state changes shall enforce permitted transitions and reject skipped, reversed, or terminal-state changes. |
| FR-32 | Check-in shall be permitted only within the configured arrival window around the appointment start time and at an authorized location/workflow. |
| FR-33 | A no-show state shall not be assigned before the configured grace period has elapsed. |
| FR-34 | Providers and nurses shall only modify visit workflow state for appointments they are authorized to support. |
| FR-35 | Patients and providers shall be able to create secure message threads associated with the participating patient/provider relationship. |
| FR-36 | Message-thread access shall be restricted to participating users and explicitly authorized staff roles. |
| FR-37 | Staff-only message content shall never be returned to a patient-facing browser view or patient API. |
| FR-38 | Message body length and allowed content shall be validated on the server. |
| FR-39 | The system shall generate reminder notifications for eligible upcoming appointments using configured timing and patient communication preference. |
| FR-40 | A reminder job retry shall not create multiple reminder deliveries for the same appointment, reminder type, and scheduled reminder window. |
| FR-41 | The system shall expose provider-slot and patient-appointment JSON APIs with the same authorization and data-minimization rules as browser workflows. |
| FR-42 | Patient APIs shall not expose staff-only notes, unrelated patient data, or internal-only scheduling metadata. |
| FR-43 | Administrators shall be able to run a data-quality report that detects true interval overlaps, invalid state combinations, and incomplete required intake/consent. |
| FR-44 | Security- and workflow-significant actions shall be recorded in an audit log with actor, object, action, time, and correlation information. |
| FR-45 | Appointment updates that can race shall use a version or equivalent concurrency mechanism so one stale update does not silently overwrite a later valid update. |

## 5. Business and State Rules
| ID | Rule |
|---|---|
| BR-01 | A provider appointment cannot overlap any other active appointment for that provider, including partial containment and boundary cases defined by half-open intervals. |
| BR-02 | A patient cannot have overlapping active appointments even when appointments involve different providers or locations. |
| BR-03 | Recurring availability is subordinate to a matching closure/block exception. |
| BR-04 | Waitlist offers expire 24 hours after creation unless a different value is explicitly configured. |
| BR-05 | The default patient check-in window begins 30 minutes before start and ends 15 minutes after start. |
| BR-06 | NO_SHOW may be assigned only after the 15-minute post-start grace period. |
| BR-07 | Required treatment consent must be YES for intake completion; captured NO responses remain part of the record but do not satisfy completion. |
| BR-08 | COMPLETED, CANCELLED, and NO_SHOW are terminal visit states for normal workflows. |
| BR-09 | Patient-facing responses use minimum necessary data; staff-only messages and internal operational notes are excluded. |
| BR-10 | Appointment and consent histories are append/audit oriented; rescheduling or correction must not erase the fact that prior values existed. |

## 6. Nonfunctional and Quality Requirements
| ID | Requirement |
|---|---|
| NFR-01 | under the supplied reference workload, 95% of normal interactive requests shall complete within 2.0 seconds excluding intentionally simulated third-party latency. |
| NFR-02 | simultaneous operations against the same scarce or stateful resource shall preserve business invariants and shall not create duplicate or impossible records. |
| NFR-03 | authorization shall be enforced on the server for every protected web route and API operation; hiding navigation controls is not sufficient. |
| NFR-04 | stored user passwords shall use an adaptive password-hashing scheme and inactive accounts shall be unable to authenticate. |
| NFR-05 | SQL statements shall be parameterized and externally supplied identifiers shall be validated before they are used. |
| NFR-06 | expected validation, conflict, and integration failures shall produce controlled responses and shall not expose raw stack traces or database details. |
| NFR-07 | state-changing browser operations shall be protected against cross-site request forgery and session cookies shall use secure production settings. |
| NFR-08 | JSON endpoints shall use documented status codes and a consistent error object containing a machine-readable code and human-readable message. |
| NFR-09 | security- and business-significant changes shall record actor, action, object, timestamp, and correlation information sufficient to reconstruct the event. |
| NFR-10 | validation errors shall identify the invalid field and, where practical, preserve other valid user input rather than silently discarding the request. |
| NFR-11 | primary workflows shall be keyboard-operable, form controls shall have programmatically associated labels, and status shall not be communicated by color alone. |
| NFR-12 | retryable integration failures shall not cause duplicate business effects; retries shall be safe or protected by an idempotency mechanism. |
| NFR-13 | operational failures shall be logged with enough context to diagnose them without logging passwords, authentication tokens, payment tokens, or other secrets. |
| NFR-14 | database backup and restore procedures shall be documented and a restored environment shall preserve core records and referential integrity. |
| NFR-15 | appointment scheduling, consent, messaging, notification, and patient-workflow reconciliation or health checks shall identify internally inconsistent records without silently modifying them. |

## 7. External Interfaces
- Browser interfaces for patient, provider, front-desk/nurse, waitlist, intake, consent, messaging, and administration.
- JSON GET /api/providers/{id}/slots?date=YYYY-MM-DD for provider slot search.
- JSON GET /api/patient/{id}/appointments for authenticated patient appointment data.
- POST /jobs/reminders for controlled reminder-batch execution.
- Administrative data-quality JSON endpoint.
- Simulated NotificationGateway for email/SMS delivery outcomes.

## 8. Core Data Entities
- **User:** Authentication identity and global role.
- **Patient Profile:** Synthetic demographics/contact preferences.
- **Provider Profile:** Specialty, location, timezone, active state.
- **Appointment Type:** Duration and intake requirements.
- **Availability Rule:** Recurring provider schedule.
- **Schedule Exception:** Closure/block override.
- **Appointment:** Booked interval and visit workflow state.
- **Waitlist Entry / Offer:** Demand queue and expiring slot offer.
- **Intake Form / Consent:** Pre-visit information and signed responses.
- **Message Thread / Message:** Secure communications and staff-only content.
- **Notification:** Scheduled/sent reminder ledger.
- **Audit Log:** Workflow/security history.

## 9. Primary Use Cases
### UC-01 Book an Appointment
1. Patient or front-desk user selects provider, type, and desired time.
2. System verifies recurring availability, exceptions, patient/provider conflicts, duration, and idempotency.
3. System creates SCHEDULED appointment with exact start/end and version.
4. Patient sees confirmation and the new booking in their authorized view.
### UC-02 Complete Pre-Visit Intake
1. Patient opens eligible appointment.
2. Patient enters required synthetic intake fields and consent.
3. System validates required fields and consent response.
4. System records submission/signature and marks the package complete only when all required conditions are met.
### UC-03 Fill a Cancelled Slot from Waitlist
1. Cancellation releases a slot.
2. Staff identifies eligible waitlist candidates in deterministic order.
3. System creates an expiring offer.
4. Patient accepts before expiration.
5. System atomically books the slot and closes the offer/entry.
### UC-04 Conduct Visit Workflow
1. Authorized staff checks patient in within allowed window.
2. Provider/nurse advances visit through in-room and completed states.
3. System rejects invalid or unauthorized transitions and records audit events.

## 10. Acceptance and Verification Expectations
- All scheduling tests include containment, touching-boundary, cross-day/timezone, exception, patient-conflict, and provider-conflict cases.
- Authorization testing verifies both browser and API paths for patient, provider, nurse, front desk, and administrator roles.
- The test suite explicitly addresses race conditions in simultaneous booking/rescheduling and duplicate reminder execution.
- The final release recommendation separately addresses privacy/data minimization, scheduling correctness, consent integrity, temporal edge cases, and message authorization.

## 11. Student QA Deliverables
The supplied implementation is an existing system under test. Teams are responsible for independently assessing the requirements and implementation; the package does not assert that either is defect-free.
- Requirements review and issue log, including ambiguity, inconsistency, incompleteness, and testability findings.
- Requirements-to-test traceability matrix covering all testable FR, BR, and NFR items.
- Risk-based test strategy and environment/configuration description.
- Manual and automated tests using black-box and white-box techniques as appropriate.
- API and integration tests where the system exposes or consumes interfaces.
- Nonfunctional testing selected from security, performance, reliability, accessibility, usability, compatibility, and data integrity based on project risk.
- Defect reports containing reproducible steps, expected/actual results, evidence, severity, priority, and requirements linkage.
- Regression evidence and a final Go / Conditional Go / No-Go recommendation supported by objective quality evidence.