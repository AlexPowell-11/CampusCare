from domain import appointment_transition,slot_end

def test_slot_end(): assert slot_end('2026-09-01T10:00',20)=='2026-09-01T10:20'
def test_normal_transition(): assert appointment_transition('SCHEDULED','CHECKED_IN')
def test_reverse_transition(): assert not appointment_transition('COMPLETED','CHECKED_IN')
