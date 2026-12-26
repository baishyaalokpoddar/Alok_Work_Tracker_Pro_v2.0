import tracker as t
import tempfile
import json,sqlite3,threading,urllib.request as net
from datetime import datetime
db=sqlite3.connect(':memory:')
db.execute('create table log(day,kind,a,b,label)')
a=int(datetime(2026,12,17,23,59,54).timestamp())
for i in range(3):t.record(db,a+i*3,a+i*3+3,'mail.google.com','Review')
t.record(db,a+9,a+12,'Idle','Review')
t.record(db,a+12,a+500,'Idle','')
rows=db.execute('select * from log').fetchall()
assert len(rows)==5 and t.summary(rows,'','test')[:3]==(9,3,2)
assert t.summary(rows[:2],'','test')[:3]==(6,0,1)
print('PASS merge, overlap, midnight, idle, suspend')
server=t.ThreadingHTTPServer(('127.0.0.1',0),t.Bridge)
threading.Thread(target=server.serve_forever,daemon=True).start()
t.token='abc'
def send(key):
 req=net.Request('http://127.0.0.1:%d/event'%server.server_port,b'{"domain":"mail.google.com","meeting":"Review"}',{'Origin':'chrome-extension://'+'a'*32,'X-Alok':key})
 return net.urlopen(req).read()
assert send('abc')==b'paused' and not t.live(t.time.time())[0][4]
try:send('wrong');raise AssertionError
except net.HTTPError as e:assert e.code==403
t.running=True
assert send('abc')==b'on' and t.live(t.time.time())[0][5]=='Review'
server.shutdown()
print('PASS pairing, pause and meeting payload')
report=t.summary(rows,'Done: Prepared Greece materials.\nPending: Contact partners.','2026-12-17')[3]
assert 'Email · 0m 09s' in report and 'Pending and follow-ups\n- Contact partners.' in report
assert t.category('notepad')=='Documents and notes'
with tempfile.TemporaryDirectory() as tmp:
 home=t.Path(tmp)
 first=t.snapshot(home,'2026-12-17',report)
 first.write_text('My edits',encoding='utf-8')
 second=t.snapshot(home,'2026-12-17',report)
 assert first!=second and t.load_text(first)=='My edits' and t.load_text(second)==report
 first.write_text('नेपाल',encoding='utf-16')
 assert t.load_text(first)=='नेपाल'
print('PASS offline reporting, categories, notes, UTF-16 and edit preservation')
for h,m,s,due in [(16,29,59,False),(16,30,0,True),(18,0,0,True),(0,0,0,False)]:
 assert t.report_due(datetime(2026,12,18,h,m,s))==due
print('PASS 4:30 PM boundary and midnight')
t.clients.clear()
def connect(uid,browser,focused,meeting,now):
 t.receive(dict(uid=uid,browser=browser,profile=uid,focused=focused,account='Office' if uid=='Sales' else ''),'mail.google.com' if focused else '',meeting,now)
connect('Sales','brave',True,'Sun',100)
connect('Admin','brave',False,'RMIT',101)
connect('HR','chrome',False,'',102)
n,m=t.resolve('brave',t.live(103))
assert n=='Brave / Sales / Office | mail.google.com' and len(m)==2
t.record(db,a+600,a+603,n,m)
connect('Sales','brave',False,'Sun',104)
connect('HR','chrome',True,'',105)
n,m=t.resolve('chrome',t.live(106))
assert n=='Chrome / HR | mail.google.com' and len(m)==2
t.record(db,a+603,a+606,n,m)
connect('Admin','brave',True,'RMIT',107)
n,m=t.resolve('Brave',t.live(108))
assert n=='Brave / Admin | mail.google.com'
t.record(db,a+606,a+609,n,m)
r=t.summary(db.execute('select * from log where a>=?',(a+600,)).fetchall(),'','test')
assert r[:3]==(9,0,2) and 'Chrome / HR' in r[3] and 'Brave / Sales / Office' in r[3]
assert not t.live(151)
print('PASS profile switching, simultaneous meetings, totals and timeout')
