import os,time,json,secrets,threading,sqlite3,csv,subprocess,re,ctypes as c
from datetime import datetime,date,timedelta
from pathlib import Path
from collections import Counter
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

import tkinter as tk
from tkinter import ttk,messagebox,filedialog

def stamp(t):return datetime.fromtimestamp(t).strftime('%H:%M:%S')
def duration(s):
    m,s=divmod(int(s),60)
    return f'{m//60}h {m%60:02}m {s:02}s' if m>=60 else f'{m}m {s:02}s'
def observe():
    u,k=c.windll.user32,c.windll.kernel32
    info=(c.c_uint32*2)(8,0)
    if not u.GetLastInputInfo(c.byref(info)):return 'Unavailable',True
    idle=((k.GetTickCount()-info[1])&0xffffffff)>=180000
    if idle:return 'Idle',True
    pid=c.c_ulong()
    u.GetForegroundWindow.restype=c.c_void_p
    u.GetWindowThreadProcessId(c.c_void_p(u.GetForegroundWindow()),c.byref(pid))
    k.OpenProcess.restype=c.c_void_p
    h=c.c_void_p(k.OpenProcess(4096,0,pid.value))
    if not h:return 'Windows',False
    try:
        buf=c.create_unicode_buffer(1024)
        if k.QueryFullProcessImageNameW(h,0,buf,c.byref(c.c_ulong(1024))):
            return Path(buf.value).stem,False
        return 'Windows',False
    finally:k.CloseHandle(h)

clients={}
guard=threading.Lock()
browsers={'brave':'Brave','chrome':'Chrome','msedge':'Edge','vivaldi':'Vivaldi','opera':'Opera'}
def receive(data,domain,meeting,now):
    uid=data.get('uid','legacy')
    browser=data.get('browser','brave')
    if browser not in browsers or not re.fullmatch('[a-zA-Z0-9-]{1,64}',uid):raise ValueError()
    def clean(key):
        return ' '.join(str(data.get(key,'')).replace('|',' ').split())[:35]
    label=browsers[browser]+' / '+(clean('profile') or uid[:6])
    account=clean('account')
    with guard:
        clients[uid]=(now,browser,label,account if running else '',domain if running else '',meeting if running else '',running and bool(data.get('focused',domain)))
def live(now):
    with guard:
        for uid in list(clients):
            if now-clients[uid][0]>42:del clients[uid]
        return list(clients.values())
def resolve(name,items):
    matches=[x for x in items if x[1]==name.lower() and x[6]]
    if matches:
        _,_,label,account,domain,_,_=max(matches,key=lambda x:x[0])
        if domain:name=label+(' / '+account if account else '')+' | '+domain
    return name,[x[2]+' | '+x[5] for x in items if x[5]]

running=False
class Bridge(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_POST(self):

        try:
            if self.path!='/event' or self.headers.get('X-Alok')!=token or not re.fullmatch('chrome-extension://[a-p]{32}',self.headers.get('Origin','')):raise ValueError()
            n=int(self.headers['Content-Length'])
            if not 0<n<2048:raise ValueError()
            data=json.loads(self.rfile.read(n))
            domain=data['domain']
            if not re.fullmatch('[a-zA-Z0-9.-]{0,253}',domain):raise ValueError()
            meeting=' '.join(str(data.get('meeting','')).split())[:100]
            receive(data,domain,meeting,time.time())
            self.send_response(200);self.end_headers();self.wfile.write(b'on' if running else b'paused')
        except Exception:self.send_error(403)

def record(db,start,end,name,meeting):
    if not 0<end-start<=10:return
    day=str(date.fromtimestamp(start))
    if str(date.fromtimestamp(end-1))!=day:
        mid=int(datetime.combine(date.fromtimestamp(end),datetime.min.time()).timestamp())
        record(db,start,mid,name,meeting);record(db,mid,end,name,meeting);return
    calls=meeting if isinstance(meeting,list) else [meeting]
    for kind,label in [('Focus',name)]+[('Meet',m) for m in calls]:
        if not label:continue
        if kind=='Focus':row=db.execute('select rowid,b,label from log where day=? and kind=? order by rowid desc limit 1',(day,kind)).fetchone()
        if kind=='Meet':
            row=db.execute('select rowid,b,label from log where day=? and kind=? and label=? order by rowid desc limit 1',(day,kind,label)).fetchone()
        if row and row[1:]==(start,label):db.execute('update log set b=? where rowid=?',(end,row[0]))
        else:db.execute('insert into log values(?,?,?,?,?)',(day,kind,start,end,label))
    db.commit()
def category(name):
    n=name.lower()
    for group,apps in [
        ('Email',('mail.google.com','outlook','outlook.office.com')),
        ('Messaging',('whatsapp','web.whatsapp.com','chatwoot.com','discord','teams','ms-teams')),
        ('Documents and notes',('notepad','notepad++','winword','docs.google.com','onenote','wordpad')),
        ('Spreadsheets and records',('excel','airtable.com','sheets.google.com')),
        ('Design',('canva','canva.com','photoshop','illustrator','figma.com')),
        ('Planning',('calendar.google.com','trello.com','notion.so')),
        ('Meet browser tab',('meet.google.com',))]:
        if any(n==app or ('.' in app and n.endswith('.'+app)) for app in apps):return group
    if 'chatwoot' in n.split('.'):return 'Messaging'
    return name

def summary(rows,notes,day):
    profiles=Counter();counts=Counter();meet=[];active=idle=0
    for d,k,a,b,name in rows:
        if k=='Meet':meet.append(f'{name} ({stamp(a)} – {stamp(b)}, {duration(b-a)})')
        elif name in ('Idle','Unavailable'):idle+=b-a
        else:
            profile,sep,activity=name.partition(' | ')
            if sep:profiles[profile]+=b-a
            counts[category(activity if sep else name)]+=b-a;active+=b-a
    parts=[f'Regent | Daily check-out • {day}\nAlok Poddar Baishya']
    done=[];pending=[]
    for line in notes.splitlines():
        line=line.strip().lstrip('-• ').strip()
        if not line:continue
        m=re.match(r'^(pending|follow[ -]?up|todo|done)\s*:\s*(.+)',line,re.I)
        if m and m[1].lower()!='done':pending.append(m[2])
        else:done.append(m[2] if m else line)
    def section(title,items):
        if items:parts.append(title+'\n'+'\n'.join('- '+x for x in items))
    section('Work notes',done)
    section('Google Meet sessions detected',meet)
    section('Pending and follow-ups',pending)
    if rows:
        parts.append(f'Active computer time {duration(active)}\nIdle or unavailable {duration(idle)}')
        section('Activity by app or category',[f'{n} · {duration(t)}' for n,t in counts.most_common()])
        section('Browser time by profile and account (included above)',[f'{n} · {duration(t)}' for n,t in profiles.most_common()])
        if meet:parts.append('Meeting sessions may overlap active or idle time.')
    return active,idle,len(meet),'\n\n'.join(parts)

def snapshot(home,day,text):
    folder=home/'Reports'
    folder.mkdir(exist_ok=True)
    base=f'Regent-{day}'
    for i in range(10000):
        path=folder/(base+('' if not i else f'-{i+1}')+'.txt')
        try:
            with path.open('x',encoding='utf-8-sig') as f:f.write(text+'\n')
            return path
        except FileExistsError:continue
    raise OSError('Too many snapshots for this date')

def load_text(path):
    raw=Path(path).read_bytes()
    if len(raw)>250000:raise ValueError('Choose a notes file smaller than 250 KB.')
    return raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig').replace('\r\n','\n').strip()

def report_due(now):return (now.hour,now.minute)>=(16,30)

PAGE=60
def setup(db):
    db.executescript("""
    PRAGMA journal_mode=WAL;
    PRAGMA synchronous=NORMAL;
    CREATE INDEX IF NOT EXISTS recent ON log(day,a DESC);
    CREATE INDEX IF NOT EXISTS sessions ON log(day,kind,label);
    """)
def page_rows(db,d,kind='All',search='',page=0):
    where=['day=?'];args=[str(d)]
    if kind in ('Meet','Focus'):where.append('kind=?');args.append(kind)
    if kind=='Idle':where.append("kind='Focus' and label in ('Idle','Unavailable')")
    if search.strip():where.append("instr(lower(label), lower(?))>0");args.append(search.strip())
    return db.execute('select rowid,kind,a,b,label from log where '+' and '.join(where)+' order by a desc limit ? offset ?',args+[PAGE+1,page*PAGE]).fetchall()
def stats(db,start,end):
    return db.execute("""select day,
    sum(case when kind='Focus' and label not in ('Idle','Unavailable') then b-a else 0 end),
    sum(case when kind='Focus' and label in ('Idle','Unavailable') then b-a else 0 end),
    sum(case when kind='Meet' then 1 else 0 end),
    sum(case when kind='Meet' then b-a else 0 end)
    from log where day between ? and ? group by day order by day""",(str(start),str(end))).fetchall()
def week_text(db,end):
    start=end-timedelta(days=6)
    data=stats(db,start,end)
    lines=[f'Regent | Seven-day review   {start} to {end}', 'Alok Poddar Baishya','',
           f'Active time  {duration(sum(x[1] for x in data))}',
           f'Meeting sessions  {sum(x[3] for x in data)}','']
    days={r[0]:r[1:] for r in data}
    notes=dict(db.execute('select day,notes from journal where day between ? and ?',(str(start),str(end))))
    for i in range(7):
        day=str(start+timedelta(days=i))
        if day not in days and not notes.get(day):continue
        active,idle,m,mt=days.get(day,(0,0,0,0))
        lines.append(f'{day}   •   {duration(active)} active   •   {m} meetings')
        if notes.get(day):lines.append(notes[day])
        lines.append('')
    if not data and not any(notes.values()):lines.append('No activity recorded for these dates.')
    return '\n'.join(lines).strip()
def backup_db(db,home):
    target=home/'Backups'
    target.mkdir(exist_ok=True)
    path=target/('Alok-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.sqlite')
    dest=sqlite3.connect(path)
    try:db.backup(dest)
    finally:dest.close()
    return path

def main():
    global token,running
    home=Path(os.environ['LOCALAPPDATA'])/'AlokWorkTracker'
    home.mkdir(exist_ok=True)
    key=home/'pair.txt'
    if not key.exists():key.write_text(secrets.token_hex(16))
    token=key.read_text().strip()
    root=tk.Tk();root.title('Alok Work Tracker Pro 2.0 | Local edition');root.geometry('1160x760');root.minsize(960,620)
    try:server=ThreadingHTTPServer(('127.0.0.1',47632),Bridge)
    except OSError:messagebox.showerror('Cannot start','Close the other tracker instance or free port 47632.');return
    threading.Thread(target=server.serve_forever,daemon=True).start()
    db=sqlite3.connect(home/'work.sqlite')
    db.executescript('create table if not exists log(day,kind,a,b,label);create index if not exists idx on log(day,kind);create table if not exists journal(day primary key,notes,draft,status);')
    setup(db)
    bg='#edf2f5';ink='#152e38';green='#086a5c'
    root.configure(bg=bg);root.option_add('*Font','{Segoe UI} 10')
    def frame(p,color=bg,**kw):
        f=tk.Frame(p,bg=color);f.pack(**kw);return f
    def label(p,s,size=10,color=ink):
        w=tk.Label(p,text=s,bg=p['bg'],fg=color,font=('Segoe UI',size,'bold' if size>10 else 'normal'));w.pack(side='left',padx=8,pady=8);return w
    def button(p,s,fn,color=green):
        w=tk.Button(p,text=s,command=fn,bg=color,fg='white',relief='flat',padx=8,pady=5,cursor='hand2',activebackground='#164f51',activeforeground='white');w.pack(side='right',padx=4,pady=6);return w
    def copy(s):root.clipboard_clear();root.clipboard_append(s)
    bar=frame(root,ink,fill='x')
    label(bar,'  Alok Work Tracker Pro',16,'white')
    state=label(bar,'Paused',10,'#a9efdc')
    last=int(time.time())
    def toggle():
        global running
        nonlocal last
        with guard:
            running=not running;clients.clear()
        last=int(time.time())
        switch.config(text='Pause tracking' if running else 'Start tracking')
        state.config(text='● Tracking' if running else 'Paused')
        refresh()
        
    switch=button(bar,'Start tracking',toggle)
    button(bar,'Pair browser',lambda:pair(),'#385361')
    def pair():
        copy(token);messagebox.showinfo('Pair a profile','Pairing code copied. Paste it in the tracker extension for each browser profile, choose a unique profile name, then save.')
    link=label(bar,'0 profiles',10,'white')
    def show_profiles(event=None):
        items=live(time.time())
        lines=[x[2]+(' / '+x[3] if x[3] else '')+('   •   '+x[4] if x[6] and x[4] else '')+('   •   Meet' if x[5] else '') for x in items]
        messagebox.showinfo('Connected browser profiles','\n'.join(lines) or 'Pair each browser profile and allow 30 seconds for updates.')
    link.config(cursor='hand2',text='0 linked')
    link.bind('<Button-1>',show_profiles)
    nav=frame(root,fill='x',padx=14)
    current=date.today()
    when=label(nav,'',12)
    button(nav,'7-day review',lambda:week(),'#385361')
    button(nav,'Today',lambda:change(date.today()))
    button(nav,'Next day',lambda:change(min(date.today(),current+timedelta(days=1))))
    button(nav,'Previous day',lambda:change(current-timedelta(days=1)))
    metrics=frame(root,bg,fill='x',padx=14)
    cards=[]
    for title in ('Active time','Idle / unavailable','Meet sessions','Meeting time'):
        tile=frame(metrics,'white',side='left',fill='x',expand=True,padx=4)
        label(tile,title,10,'#496675')
        cards.append(label(tile,'–',13,green))
    bottom=frame(root,side='bottom',fill='x',padx=10)
    body=frame(root,fill='both',expand=True,padx=18,pady=12)
    left=frame(body,'white',side='left',fill='both',expand=True)
    right=frame(body,'white',side='right',fill='both',expand=True,padx=(12,0))
    top=frame(left,'white',fill='x');label(top,'Timeline',12)
    search=tk.StringVar()
    field=ttk.Entry(top,textvariable=search,width=17)
    field.pack(side='left',padx=4)
    label(top,'Search',9)
    page=0;pending=None
    def browse(n=0):
        nonlocal page
        page=max(0,n);refresh();tree.yview_moveto(0)
    def delayed(*args):
        nonlocal pending
        if pending:root.after_cancel(pending)
        pending=root.after(200,browse)
    search.trace_add('write',delayed)
    root.bind('<Control-f>',lambda e:field.focus_set())
    field.bind('<Escape>',lambda e:search.set(''))

    filt=tk.StringVar(value='All')
    pick=ttk.Combobox(top,values=['All','Meet','Focus','Idle'],textvariable=filt,width=8,state='readonly');pick.pack(side='right',padx=10)
    foot=frame(left,'white',side='bottom',fill='x')
    pages=frame(left,'white',side='bottom',fill='x')
    counter=label(pages,'',9)
    older=button(pages,'Older',lambda:browse(page+1),'#385361')
    newer=button(pages,'Newer',lambda:browse(page-1),'#385361')
    tree=ttk.Treeview(left,columns=('Start','End','Activity','Duration'),show='headings',height=6)
    for col,w in zip(tree['columns'],[70,70,175,92]):tree.heading(col,text=col);tree.column(col,width=w,stretch=col=='Activity')
    scroll=ttk.Scrollbar(left,command=tree.yview);scroll.pack(side='right',fill='y');tree.config(yscrollcommand=scroll.set);tree.pack(fill='both',expand=True)
    tree.tag_configure('Meet',foreground=green,background='#e3f7f0')
    style=ttk.Style()
    style.configure('Treeview',rowheight=30,foreground=ink,borderwidth=0)
    style.configure('Treeview.Heading',font=('Segoe UI',9,'bold'))
    tree.tag_configure('stripe',background='#f3f7fa')
    tree.tag_configure('Idle',foreground='#697f8a')
    def area(title,h,expand):
        label(frame(right,'white',fill='x'),title,12)
        t=tk.Text(right,height=h,width=40,wrap='word',bg=bg,fg=ink,bd=0,padx=10,pady=8,undo=True);t.pack(fill='both',expand=expand,padx=10);return t
    shortcuts=frame(right,'white',fill='x')
    label(shortcuts,'Quick notes',12)
    def quick(prefix):
        notes.insert('end',('\n' if read(notes) else '')+prefix+' ')
        notes.mark_set('insert','end-1c');notes.see('end');notes.focus_set()
    button(shortcuts,'+ Pending',lambda:quick('Pending:'),'#385361')
    button(shortcuts,'+ Done',lambda:quick('Done:'))
    notes=tk.Text(right,height=4,width=38,wrap='word',bg=bg,fg=ink,bd=0,padx=10,pady=8,undo=True)
    notes.pack(fill='x',padx=10)

    draft=area('Daily check-out · review before sharing',5,True)
    actions=frame(right,'white',fill='x')
    status=label(frame(right,'white',fill='x'),'')
    def read(w):return w.get('1.0','end-1c').strip()
    def put(w,s):w.delete('1.0','end');w.insert('1.0',s);w.edit_reset();w.edit_modified(False)
    def rows(d):return db.execute('select * from log where day=? order by a',(str(d),)).fetchall()
    def save():
        if not (notes.edit_modified() or draft.edit_modified()):return
        db.execute('insert or replace into journal values(?,?,?,?)',(str(current),read(notes),read(draft),status['text']));db.commit()
        notes.edit_modified(False);draft.edit_modified(False)
    cache={}
    def refresh():
        when.config(text=current.strftime('%a, %d %b %Y'))
        values=stats(db,current,current)
        a,i,m,mt=values[0][1:] if values else (0,0,0,0)
        for widget,value in zip(cards,[duration(a),duration(i),str(m),duration(mt)]):widget.config(text=value)
        data=page_rows(db,current,filt.get(),search.get(),page)
        counter.config(text=f'Page {page+1}   ·   {min(PAGE,len(data))} entries' if data else 'No matching activity')
        newer.config(state='normal' if page else 'disabled')
        older.config(state='normal' if len(data)>PAGE else 'disabled')
        visible={str(r[0]) for r in data[:PAGE]}
        for key in cache.keys()-visible:tree.delete(key);del cache[key]
        prev=tree.get_children()
        for pos,(row,k,s,e,n) in enumerate(data[:PAGE]):
            key=str(row)
            tag='Meet' if k=='Meet' else 'Idle' if n in ('Idle','Unavailable') else 'stripe' if row%2 else 'Focus'
            if cache.get(key)!=(s,e,n,k):
                vals=(stamp(s),stamp(e),('Meet · ' if k=='Meet' else '')+n,duration(e-s))
                if key in cache:tree.item(key,values=vals,tags=(tag,))
                else:tree.insert('',pos,iid=key,values=vals,tags=(tag,))
                cache[key]=(s,e,n,k)
        ordered=tuple(str(r[0]) for r in data[:PAGE])
        if ordered!=tree.get_children():tree.set_children('',*ordered)
        if prev!=ordered and not set(prev).intersection(ordered):tree.yview_moveto(0)
    def week():
        save();text=week_text(db,current)
        win=tk.Toplevel(root);win.title('Seven-day review');win.geometry('610x480')
        menu=frame(win,ink,fill='x')
        label(menu,'Seven-day review',13,'white')
        view=tk.Text(win,wrap='word',padx=16,pady=14,bd=0,fg=ink)
        view.pack(fill='both',expand=True);put(view,text)
        button(menu,'Copy',lambda:copy(read(view)))
        def write():
            path=filedialog.asksaveasfilename(parent=win,defaultextension='.txt',initialfile=f'Regent-week-{current}.txt')
            if path:Path(path).write_text(read(view),encoding='utf-8-sig')
        button(menu,'Save TXT',write)
    def backup():
        save()
        try:path=backup_db(db,home);messagebox.showinfo('Backup saved',str(path))
        except (OSError,sqlite3.Error) as e:messagebox.showerror('Backup failed',str(e))
    tree.bind('<Double-1>',lambda e:messagebox.showinfo('Activity details',tree.item(tree.focus(),'values')[2]) if tree.focus() else None)
    pick.bind('<<ComboboxSelected>>',lambda e:browse())
    def change(d):
        nonlocal current,page
        save();current=d;page=0;load()
    def load():
        n,r,s=db.execute('select notes,draft,status from journal where day=?',(str(current),)).fetchone() or ('','','Automatic draft at 4:30 PM while open')
        put(notes,n);put(draft,r);status.config(text=s.replace('18:00','4:30 PM'));refresh()
    def generate(d,auto=False):
        save()
        n,old=db.execute('select notes,draft from journal where day=?',(str(d),)).fetchone() or ('','')
        if auto and old:return
        data=rows(d)
        if not data and not n:
            if not auto:messagebox.showinfo('Empty day','Add work notes or start tracking first.')
            return
        if old and not messagebox.askyesno('Regenerate','Replace the edited draft? Saved text files will stay unchanged.'):return
        out=summary(data,n,d)[3]
        try:msg='Saved in Reports / '+snapshot(home,d,out).name
        except OSError:msg='Draft saved in app only · TXT save failed'
        db.execute('insert or replace into journal values(?,?,?,?)',(str(d),n,out,msg));db.commit()
        if current==d:put(draft,out);status.config(text=msg)
    def import_notes():
        path=filedialog.askopenfilename(filetypes=[('Text notes','*.txt')])
        if not path:return
        try:
            text=load_text(path)
            if text:notes.insert('end',('\n' if read(notes) else '')+text);save()
        except (OSError,ValueError) as e:messagebox.showerror('Cannot read notes',str(e))
    def open_txt():
        if not read(draft):generate(current)
        if not read(draft):return
        try:
            folder=home/'Reports'
            matches=sorted(folder.glob(f'Regent-{current}*.txt'),key=lambda p:p.stat().st_mtime,reverse=True)
            path=matches[0] if matches and load_text(matches[0])==read(draft) else snapshot(home,current,read(draft))
            subprocess.Popen([str(Path(os.environ['SystemRoot'])/'System32'/'notepad.exe'),str(path)])
            status.config(text='Notepad copy · edits stay in the file')
        except (OSError,ValueError) as e:messagebox.showerror('Cannot open text file',str(e))
    def folder_open():
        try:
            (home/'Reports').mkdir(exist_ok=True);os.startfile(str(home/'Reports'))
        except OSError as e:messagebox.showerror('Reports folder',str(e))
    def copy_report():
        if not read(draft):generate(current)
        if read(draft):copy(read(draft));status.config(text='Report copied')
    button(actions,'Copy',copy_report)
    button(actions,'Open in Notepad',open_txt)
    button(actions,'Generate report',lambda:generate(current))
    button(foot,'Import notes',import_notes)
    button(foot,'Reports',folder_open)
    def export():
        path=filedialog.asksaveasfilename(defaultextension='.csv',initialfile=f'Alok-{current}.csv')
        if path:
            with open(path,'w',newline='',encoding='utf-8-sig') as f:
                w=csv.writer(f);w.writerow(['Day','Type','Start','End','Seconds','Activity'])
                for d,k,a,b,n in rows(current):w.writerow([d,k,stamp(a),stamp(b),b-a,("'"+n if n.startswith(('=','+','-','@')) else n)])
    def clear():
        if messagebox.askyesno('Delete day',f'Delete app data for {current}? Saved TXT and CSV copies will remain.'):
            if running:toggle()
            db.execute('delete from log where day=?',(str(current),));db.execute('delete from journal where day=?',(str(current),));db.commit();load()
    button(foot,'Export CSV',export);button(foot,'Delete day',clear,'#903b44')
    button(bottom,'Backup',backup,'#385361')
    label(bottom,'4:30 PM auto-report   •   Meeting time can overlap activity   •   Minimize to keep tracking',9)
    def shortcut(event):generate(current);return 'break'
    root.bind('<Control-Return>',shortcut)
    for box in (notes,draft):box.bind('<Control-Return>',shortcut)
    root.bind('<Control-s>',lambda e:save())
    attempted=set()
    previous=date.today()
    def sample():
        nonlocal last,previous
        if date.today()!=previous:
            if current==previous:change(date.today())
            previous=date.today()
        now=int(time.time());today=date.today()
        items=live(time.time())
        if running:
            name,idle=observe()
            name,calls=resolve(name,items)
            record(db,last,now,name,calls)
        last=now
        link.config(text=f'{len(items)} linked')
        save()
        if report_due(datetime.now()) and today not in attempted:
            saved=db.execute('select notes,draft from journal where day=?',(str(today),)).fetchone()
            if (saved and any(saved)) or db.execute("select coalesce(sum(b-a),0) from log where day=? and kind='Focus'",(str(today),)).fetchone()[0]>=60:
                attempted.add(today);generate(today,True)
        if running and current==today and root.state()!='iconic':refresh()
    def tick():
        try:sample()
        except (OSError,sqlite3.Error) as exc:
            db.rollback();state.config(text='Check storage');status.config(text=str(exc)[:55])
        finally:root.after(3000,tick)
    root.bind('<Map>',lambda e:refresh() if e.widget==root else None)
    def close():save();db.close();root.destroy()
    root.protocol('WM_DELETE_WINDOW',close);load();tick();root.mainloop()
if __name__=='__main__':main()
