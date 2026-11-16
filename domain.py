from datetime import datetime, timedelta

def overlaps(db, provider_id, start_at, end_at, exclude_id=None):
    sql="SELECT * FROM appointments WHERE provider_id=? AND status NOT IN ('CANCELLED','NO_SHOW') AND start_at>=? AND start_at<?"
    params=[provider_id,start_at,end_at]
    if exclude_id: sql+=' AND id<>?'; params.append(exclude_id)
    return db.execute(sql,params).fetchall()

def patient_conflict(db, patient_id, start_at):
    return db.execute("SELECT * FROM appointments WHERE patient_id=? AND start_at=? AND status!='CANCELLED'",(patient_id,start_at)).fetchone()

def slot_end(start_at, minutes):
    return (datetime.fromisoformat(start_at)+timedelta(minutes=int(minutes))).isoformat(timespec='minutes')

def appointment_transition(current,new):
    order=['SCHEDULED','CHECKED_IN','IN_ROOM','COMPLETED']
    if new in ('CANCELLED','NO_SHOW'): return current not in ('COMPLETED','CANCELLED')
    try: return order.index(new)>=order.index(current)
    except ValueError: return False
