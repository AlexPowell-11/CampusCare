INSERT INTO users(email,password,name,role) VALUES
('pat@example.com','student','Pat Patient','patient'),('casey@example.com','student','Casey Patient','patient'),
('drlee@example.com','provider','Dr. Lee','provider'),('drmorgan@example.com','provider','Dr. Morgan','provider'),
('frontdesk@example.com','staff','Fran Front Desk','frontdesk'),('nurse@example.com','nurse','Nora Nurse','nurse'),('admin@example.com','admin','Avery Admin','admin');
INSERT INTO patient_profiles VALUES(1,'2002-06-15','912-555-0101','email','Jordan 912-555-0199');
INSERT INTO patient_profiles VALUES(2,'2000-11-02','912-555-0102','sms','Taylor 912-555-0188');
INSERT INTO provider_profiles VALUES(3,'Primary Care','Armstrong Clinic','America/New_York',1),(4,'Sports Medicine','Statesboro Clinic','America/New_York',1);
INSERT INTO appointment_types(code,name,duration_min,requires_intake) VALUES('PC20','Primary Care Visit',20,1),('PH40','Annual Physical',40,1),('FU15','Follow-up',15,0),('SM30','Sports Medicine',30,1);
INSERT INTO availability_rules(provider_id,weekday,start_time,end_time,effective_start,effective_end,location) VALUES
(3,0,'09:00','16:00','2026-08-01','2026-12-31','Armstrong Clinic'),(3,2,'09:00','16:00','2026-08-01','2026-12-31','Armstrong Clinic'),
(4,0,'13:00','18:00','2026-08-01','2026-12-31','Statesboro Clinic'),(4,3,'09:00','14:00','2026-08-01','2026-12-31','Statesboro Clinic');
INSERT INTO schedule_exceptions(provider_id,start_at,end_at,kind,reason) VALUES(3,'2026-09-07T00:00','2026-09-08T00:00','CLOSED','Holiday'),(4,'2026-10-12T13:00','2026-10-12T15:00','BLOCK','Conference call');
INSERT INTO appointments(patient_id,provider_id,type_id,start_at,end_at,location,status,reason,created_at,version,idempotency_key) VALUES
(1,3,1,'2026-09-14T10:00','2026-09-14T10:20','Armstrong Clinic','SCHEDULED','Headache','2026-08-20T10:00',1,'seed-1'),
(2,4,4,'2026-09-21T13:30','2026-09-21T14:00','Statesboro Clinic','SCHEDULED','Knee pain','2026-08-20T11:00',1,'seed-2');
INSERT INTO waitlist_entries(patient_id,type_id,provider_id,earliest,latest,priority,status,created_at) VALUES(1,4,4,'2026-09-01','2026-10-30',2,'WAITING','2026-08-20T12:00'),(2,1,3,'2026-09-01','2026-09-30',1,'WAITING','2026-08-21T12:00');
