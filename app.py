import os, uuid
from datetime import datetime, timedelta
from flask import Flask,render_template,request,redirect,url_for,session,flash,abort,jsonify
from db import get_db,close_db,init_db
from auth import login_required,roles_required
from domain import overlaps,patient_conflict,slot_end,appointment_transition
from integrations import NotificationGateway
app=Flask(__name__); app.secret_key='qa-course-secret'; app.config['APP_NAME']='CampusCare 2.0 - Appointment & Intake'; app.teardown_appcontext(close_db); notifier=NotificationGateway()
def now(): return datetime.utcnow().isoformat(timespec='seconds')
def audit(db,action,typ,obj,details=''): db.execute('INSERT INTO audit_log(actor_user_id,action,object_type,object_id,details,created_at,correlation_id) VALUES(?,?,?,?,?,?,?)',(session.get('user_id'),action,typ,str(obj),details,now(),request.headers.get('X-Correlation-ID','web')))
@app.before_request
def bootstrap():
    if not os.path.exists(os.path.join(os.path.dirname(__file__),'app.db')): init_db()
@app.context_processor
def inject(): return {'app_name':app.config['APP_NAME'],'session':session}
@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        u=get_db().execute('SELECT * FROM users WHERE lower(email)=lower(?) AND password=? AND active=1',(request.form.get('email',''),request.form.get('password',''))).fetchone()
        if u: session.update(user_id=u['id'],name=u['name'],role=u['role']); return redirect(url_for('dashboard'))
        flash('Invalid credentials','error')
    return render_template('login.html',title='Login')
@app.get('/logout')
def logout(): session.clear(); return redirect(url_for('login'))
@app.get('/')
@login_required
def dashboard():
    db=get_db(); role=session['role']; uid=session['user_id']
    if role=='patient': rows=db.execute('SELECT a.*,u.name provider,t.name type_name FROM appointments a JOIN users u ON u.id=a.provider_id JOIN appointment_types t ON t.id=a.type_id WHERE a.patient_id=? ORDER BY a.start_at',(uid,)).fetchall()
    elif role=='provider': rows=db.execute('SELECT a.*,u.name patient,t.name type_name FROM appointments a JOIN users u ON u.id=a.patient_id JOIN appointment_types t ON t.id=a.type_id WHERE a.provider_id=? ORDER BY a.start_at',(uid,)).fetchall()
    else: rows=db.execute('SELECT a.*,p.name patient,pr.name provider,t.name type_name FROM appointments a JOIN users p ON p.id=a.patient_id JOIN users pr ON pr.id=a.provider_id JOIN appointment_types t ON t.id=a.type_id ORDER BY a.start_at LIMIT 200').fetchall()
    return render_template('dashboard.html',rows=rows,role=role,title='Dashboard')
@app.get('/book')
@login_required
def book_form():
    db=get_db(); providers=db.execute("SELECT u.id,u.name,p.specialty,p.location FROM users u JOIN provider_profiles p ON p.user_id=u.id WHERE p.active=1").fetchall(); types=db.execute('SELECT * FROM appointment_types WHERE active=1').fetchall()
    return render_template('book.html',providers=providers,types=types,title='Book Appointment')
@app.post('/book')
@login_required
def book():
    db=get_db(); patient_id=session['user_id'] if session['role']=='patient' else int(request.form['patient_id']); provider_id=int(request.form['provider_id']); type_id=int(request.form['type_id']); start=request.form['start_at']; typ=db.execute('SELECT * FROM appointment_types WHERE id=?',(type_id,)).fetchone(); end=slot_end(start,typ['duration_min']); key=request.form.get('idempotency_key') or str(uuid.uuid4())
    same=db.execute('SELECT id FROM appointments WHERE patient_id=? AND idempotency_key=?',(patient_id,key)).fetchone()
    if same: return redirect(url_for('appointment',aid=same['id']))
    if overlaps(db,provider_id,start,end) or patient_conflict(db,patient_id,start): flash('Selected time is unavailable','error'); return redirect(url_for('book_form'))
    prof=db.execute('SELECT location FROM provider_profiles WHERE user_id=?',(provider_id,)).fetchone(); cur=db.execute('INSERT INTO appointments(patient_id,provider_id,type_id,start_at,end_at,location,status,reason,created_at,version,idempotency_key) VALUES(?,?,?,?,?,?,?,?,?,1,?)',(patient_id,provider_id,type_id,start,end,prof['location'],'SCHEDULED',request.form.get('reason',''),now(),key)); aid=cur.lastrowid; audit(db,'BOOK','appointment',aid); db.commit(); return redirect(url_for('appointment',aid=aid))
@app.get('/appointments/<int:aid>')
@login_required
def appointment(aid):
    db=get_db(); a=db.execute('SELECT a.*,p.name patient,pr.name provider,t.name type_name,t.requires_intake FROM appointments a JOIN users p ON p.id=a.patient_id JOIN users pr ON pr.id=a.provider_id JOIN appointment_types t ON t.id=a.type_id WHERE a.id=?',(aid,)).fetchone()
    if not a: abort(404)
    intake=db.execute('SELECT * FROM intake_forms WHERE appointment_id=?',(aid,)).fetchone(); consents=db.execute('SELECT * FROM consents WHERE appointment_id=?',(aid,)).fetchall()
    return render_template('appointment.html',a=a,intake=intake,consents=consents,title=f'Appointment {aid}')
@app.post('/appointments/<int:aid>/cancel')
@login_required
def cancel(aid):
    db=get_db(); db.execute("UPDATE appointments SET status='CANCELLED',version=version+1 WHERE id=?",(aid,)); audit(db,'CANCEL','appointment',aid); db.commit(); return redirect(url_for('dashboard'))
@app.post('/appointments/<int:aid>/reschedule')
@login_required
def reschedule(aid):
    db=get_db(); a=db.execute('SELECT * FROM appointments WHERE id=?',(aid,)).fetchone(); typ=db.execute('SELECT * FROM appointment_types WHERE id=?',(a['type_id'],)).fetchone(); start=request.form['start_at']; end=slot_end(start,typ['duration_min'])
    if overlaps(db,a['provider_id'],start,end,aid): flash('Unavailable','error')
    else: db.execute('UPDATE appointments SET start_at=?,end_at=?,version=version+1 WHERE id=?',(start,end,aid)); db.commit()
    return redirect(url_for('appointment',aid=aid))
@app.post('/appointments/<int:aid>/intake')
@login_required
def intake(aid):
    db=get_db(); existing=db.execute('SELECT id FROM intake_forms WHERE appointment_id=?',(aid,)).fetchone(); values=(request.form.get('allergies',''),request.form.get('medications',''),request.form.get('symptoms',''),1,now(),now())
    if existing: db.execute('UPDATE intake_forms SET allergies=?,medications=?,symptoms=?,completed=?,submitted_at=?,updated_at=? WHERE id=?',values+(existing['id'],))
    else: db.execute('INSERT INTO intake_forms(appointment_id,patient_id,allergies,medications,symptoms,completed,submitted_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',(aid,session['user_id'])+values)
    db.execute('INSERT INTO consents(appointment_id,patient_id,consent_type,response,signed_name,signed_at) VALUES(?,?,?,?,?,?)',(aid,session['user_id'],'TREATMENT',request.form.get('consent','NO'),request.form.get('signed_name',''),now())); db.commit(); return redirect(url_for('appointment',aid=aid))
@app.post('/appointments/<int:aid>/status')
@roles_required('provider','nurse','frontdesk','admin')
def status(aid):
    db=get_db(); a=db.execute('SELECT * FROM appointments WHERE id=?',(aid,)).fetchone(); new=request.form['status']
    if appointment_transition(a['status'],new): db.execute('UPDATE appointments SET status=?,checked_in_at=CASE WHEN ?="CHECKED_IN" THEN ? ELSE checked_in_at END,version=version+1 WHERE id=?',(new,new,now(),aid)); audit(db,'STATUS','appointment',aid,new); db.commit()
    return redirect(url_for('appointment',aid=aid))
@app.get('/waitlist')
@login_required
def waitlist():
    db=get_db(); entries=db.execute('SELECT w.*,u.name patient,t.name type_name,p.name provider FROM waitlist_entries w JOIN users u ON u.id=w.patient_id JOIN appointment_types t ON t.id=w.type_id LEFT JOIN users p ON p.id=w.provider_id ORDER BY w.priority,w.created_at').fetchall(); return render_template('waitlist.html',entries=entries,title='Waitlist')
@app.post('/waitlist')
@login_required
def waitlist_add():
    db=get_db(); pid=session['user_id'] if session['role']=='patient' else int(request.form.get('patient_id',session['user_id'])); db.execute('INSERT INTO waitlist_entries(patient_id,type_id,provider_id,earliest,latest,priority,status,created_at) VALUES(?,?,?,?,?,?,?,?)',(pid,int(request.form['type_id']),int(request.form['provider_id']),request.form['earliest'],request.form['latest'],int(request.form.get('priority',0)),'WAITING',now())); db.commit(); return redirect(url_for('waitlist'))
@app.post('/waitlist/<int:eid>/offer')
@roles_required('frontdesk','admin')
def make_offer(eid):
    db=get_db(); db.execute('INSERT INTO waitlist_offers(entry_id,slot_start,expires_at,status,created_at) VALUES(?,?,?,?,?)',(eid,request.form['slot_start'],(datetime.utcnow()+timedelta(hours=24)).isoformat(timespec='seconds'),'OFFERED',now())); db.execute("UPDATE waitlist_entries SET status='OFFERED' WHERE id=?",(eid,)); db.commit(); return redirect(url_for('waitlist'))
@app.get('/messages')
@login_required
def messages():
    db=get_db(); threads=db.execute('SELECT t.*,p.name patient,pr.name provider FROM message_threads t JOIN users p ON p.id=t.patient_id JOIN users pr ON pr.id=t.provider_id WHERE t.patient_id=? OR t.provider_id=? OR ? IN (SELECT id FROM users WHERE role IN ("nurse","admin")) ORDER BY t.id DESC',(session['user_id'],session['user_id'],session['user_id'])).fetchall(); return render_template('messages.html',threads=threads,title='Messages')
@app.route('/messages/<int:tid>',methods=['GET','POST'])
@login_required
def thread(tid):
    db=get_db()
    if request.method=='POST': db.execute('INSERT INTO messages(thread_id,sender_id,body,created_at,staff_only) VALUES(?,?,?,?,?)',(tid,session['user_id'],request.form.get('body',''),now(),1 if request.form.get('staff_only') else 0)); db.commit()
    rows=db.execute('SELECT m.*,u.name FROM messages m JOIN users u ON u.id=m.sender_id WHERE m.thread_id=? ORDER BY m.id',(tid,)).fetchall(); return render_template('thread.html',rows=rows,tid=tid,title='Secure Message')
@app.post('/jobs/reminders')
@roles_required('admin')
def reminders():
    db=get_db(); upcoming=db.execute("SELECT a.*,u.email FROM appointments a JOIN users u ON u.id=a.patient_id WHERE a.status='SCHEDULED'").fetchall(); count=0
    for a in upcoming:
        result=notifier.send('email',a['email'],f"Reminder: appointment {a['start_at']}"); db.execute('INSERT INTO notifications(user_id,appointment_id,kind,channel,status,scheduled_at,sent_at,dedup_key) VALUES(?,?,?,?,?,?,?,?)',(a['patient_id'],a['id'],'REMINDER','email',result['status'],a['start_at'],now(),f"reminder-{a['id']}")); count+=1
    db.commit(); return jsonify(sent=count)
@app.get('/api/providers/<int:pid>/slots')
def slots(pid):
    db=get_db(); date=request.args.get('date'); rules=db.execute('SELECT * FROM availability_rules WHERE provider_id=?',(pid,)).fetchall(); slots=[]
    if date:
        d=datetime.fromisoformat(date); weekday=d.weekday()
        for r in rules:
            if r['weekday']==weekday:
                start=datetime.fromisoformat(date+'T'+r['start_time']); end=datetime.fromisoformat(date+'T'+r['end_time'])
                while start+timedelta(minutes=20)<=end:
                    s=start.isoformat(timespec='minutes'); e=(start+timedelta(minutes=20)).isoformat(timespec='minutes')
                    if not overlaps(db,pid,s,e): slots.append(s)
                    start+=timedelta(minutes=20)
    return jsonify(provider_id=pid,date=date,slots=slots)
@app.get('/api/patient/<int:patient_id>/appointments')
@login_required
def patient_api(patient_id):
    rows=get_db().execute('SELECT a.*,m.body staff_note FROM appointments a LEFT JOIN messages m ON m.id=(SELECT MAX(id) FROM messages WHERE sender_id=a.provider_id) WHERE a.patient_id=?',(patient_id,)).fetchall(); return jsonify([dict(r) for r in rows])
@app.get('/admin/data-quality')
@roles_required('admin')
def data_quality():
    db=get_db(); issues=[]; rows=db.execute("SELECT a1.id a,a2.id b FROM appointments a1 JOIN appointments a2 ON a1.provider_id=a2.provider_id AND a1.id<a2.id AND a1.start_at=a2.start_at WHERE a1.status!='CANCELLED' AND a2.status!='CANCELLED'").fetchall(); issues += [{'type':'PROVIDER_DOUBLE_BOOK','a':r['a'],'b':r['b']} for r in rows]; return jsonify(issues=issues)
if __name__=='__main__':
    with app.app_context(): init_db()
    app.run(debug=True)
