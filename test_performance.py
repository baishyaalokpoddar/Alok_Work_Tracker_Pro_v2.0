import tracker as t
import tempfile,sqlite3,time,statistics
from datetime import date,timedelta
with tempfile.TemporaryDirectory() as folder:
    home=t.Path(folder)
    db=sqlite3.connect(home/'test.sqlite')
    db.executescript('create table log(day,kind,a,b,label);create index idx on log(day,kind);create table journal(day primary key,notes,draft,status);')
    t.setup(db)
    d=date(2026,12,18)
    for offset in range(10):
        day=str(d-timedelta(days=offset))
        db.executemany("insert into log values(?,?,?,?,?)",((day,'Focus',3*i,3*i+3,'Brave / Sales | mail.google.com' if i%2 else 'notepad') for i in range(10000)))
    db.execute('insert into journal values(?,?,?,?)',(str(d),'Pending: Reply','',''));db.commit()
    assert t.stats(db,d,d)[0][1]==30000
    assert len(t.page_rows(db,d))==61 and t.page_rows(db,d,page=1)[0][2]==9939*3
    assert all('Sales' in x[-1] for x in t.page_rows(db,d,search='sales'))
    assert not t.page_rows(db,d,'Idle')
    assert 'Pending: Reply' in t.week_text(db,d) and '58h 20m' in t.week_text(db,d)
    copy=sqlite3.connect(t.backup_db(db,home))
    assert copy.execute('select count(*) from log').fetchone()[0]==100000
    copy.close()
    def measure(fn):
        times=[]
        for _ in range(10):
            start=time.perf_counter();fn();times.append(1000*(time.perf_counter()-start))
        return round(statistics.median(times),2)
    print('Median ms old full summary vs new page and stats',measure(lambda:t.summary(db.execute('select * from log where day=? order by a',(str(d),)).fetchall(),'',d)),measure(lambda:(t.stats(db,d,d),t.page_rows(db,d))))
    db.close()
    print('PASS 100k rows, paging, search, seven days and backup')
