"""Save each event's history to a chosen folder once its day has closed.

Each event is saved as the same copy that Events → Back up event & history makes,
so it restores the same way. That holds floor map history only, so the day's
camera, opening line and booth totals are saved beside it as a spreadsheet.
Nothing holds staff samples. A file this app did not write itself is never replaced.
"""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import threading

import event_archive
from reports import report
import faults

RETRY=600
COUNTS=0    # stands for the day's spreadsheet where others have an event number


def safe_name(text):
    text=re.sub(r'[^\w .-]+','',text,flags=re.UNICODE).strip(' .')
    return text[:40] or 'Event'


def write(folder,name,content,ours):
    """Returns the file name used. Written beside the target first, then checked and renamed."""
    folder=Path(folder)
    if not folder.is_dir():
        raise OSError('missing folder')
    stem,suffix=os.path.splitext(name)
    target=folder/name
    n=1
    # Another computer may use the same stick for an event with the same name.
    while target.exists() and target.name!=ours:
        n+=1
        if n>99:
            raise OSError('too many copies')
        target=folder/f'{stem} ({n}){suffix}'
    part=folder/(target.name+'.part')
    data=content.encode()
    try:
        with open(part,'wb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if hashlib.sha256(part.read_bytes()).digest()!=hashlib.sha256(data).digest():
            raise OSError('the copy differs')
        os.replace(part,target)
    finally:
        part.unlink(missing_ok=True)
    return target.name


class Backups:
    def __init__(self,venue):
        self.v=venue
        self.f=venue.f
        self.due=0
        self.job=None
        self.all=False
        self.error=''
        self.f.db.executescript("""
        CREATE TABLE IF NOT EXISTS backup_folder(id INTEGER PRIMARY KEY CHECK(id=1), folder TEXT);
        CREATE TABLE IF NOT EXISTS backup_files(event INTEGER PRIMARY KEY, day TEXT, digest TEXT,
            file TEXT, stamp INTEGER);
        """)
        row=self.f.db.execute('SELECT folder FROM backup_folder').fetchone()
        self.folder=row[0] if row else ''

    def choose(self,folder):
        """Only the private window command calls this, after the system's own folder dialog."""
        path=Path(folder)
        if not path.is_absolute() or not path.is_dir():
            self.error='That folder is not available. Choose another one.'
            return
        with self.f.db as db:
            db.execute('INSERT OR REPLACE INTO backup_folder VALUES(1,?)',(str(path),))
            # A new folder starts with a full set.
            db.execute('DELETE FROM backup_files')
        self.folder=str(path)
        self.error=''
        self.all=True
        self.due=0
        self.tick()

    def off(self):
        with self.f.db as db:
            db.execute('DELETE FROM backup_folder')
        self.folder=self.error=''
        self.all=False

    def ended(self,day,plan):
        return event_archive.closed(day,plan.get('hours'),datetime.now())

    def pending(self,everything=False):
        """Events with history that is not in the folder yet: (event, plan, last day)."""
        done={r[0]:r[1] for r in self.f.db.execute('SELECT event,day FROM backup_files')}
        for event,raw,stamp in self.f.db.execute('''SELECT shows.id,plan,max(stamp) FROM shows
                JOIN show_minutes ON event=shows.id GROUP BY shows.id''').fetchall():
            plan=json.loads(raw)
            day=datetime.fromtimestamp(stamp).date().isoformat()
            if everything or self.ended(day,plan) and done.get(event)!=day:
                yield event,plan,day

    def counts_day(self,everything):
        stamp=self.f.db.execute('''SELECT max(stamp) FROM (SELECT max(stamp) AS stamp FROM increments
            UNION ALL SELECT max(stamp) FROM spot_minutes UNION ALL SELECT max(stamp) FROM booth_minutes)''').fetchone()[0]
        if stamp is None:
            return None
        day=datetime.fromtimestamp(stamp).date().isoformat()
        row=self.f.db.execute('SELECT day FROM backup_files WHERE event=?',(COUNTS,)).fetchone()
        if everything or self.ended(day,self.v.plan) and (not row or row[0]!=day):
            return day

    def sources(self,everything):
        """(event, day, title, file name, content). The day is empty while it can still gain counts,
        so that it is saved again once it has closed."""
        for event,plan,day in self.pending(everything):
            yield (event,day if self.ended(day,plan) else '',plan['name'],f'People Counter - {safe_name(plan["name"])} #{event} - {day}.json',
                   lambda event=event:json.dumps(event_archive.encode(self.v,event)))
        day=self.counts_day(everything)
        if day:
            yield (COUNTS,day if self.ended(day,self.v.plan) else '','Counts',f'People Counter - Counts - {day}.csv',
                   lambda:report(self.f,True,dict(format='csv',period=15,location=0,first=day,last=day))['content'])

    def collect(self,everything=False):
        files,problem=[],''
        saved={r[0]:(r[1],r[2]) for r in self.f.db.execute('SELECT event,digest,file FROM backup_files')}
        for event,day,title,name,build in self.sources(everything):
            try:
                content=build()
            except ValueError as exc:
                problem=f'"{title}" could not be backed up. {exc}'
                continue
            digest=hashlib.sha256(content.encode()).hexdigest()
            before,file=saved.get(event,(None,None))
            if digest==before:
                with self.f.db as db:
                    db.execute('UPDATE backup_files SET day=? WHERE event=?',(day,event))
                continue
            files.append((event,day,digest,name,file,content))
        return files,problem

    def run(self,everything=False):
        files,problem=self.collect(everything)
        if files:
            self.start(files,problem)
        else:
            self.error=problem

    def start(self,files,problem=''):
        # A USB stick can stall for seconds. Counting must not wait for it.
        folder=self.folder
        job=dict(done=[],error=problem,folder=folder)
        def copy():
            for event,day,digest,name,ours,content in files:
                try:
                    job['done'].append((event,day,digest,write(folder,name,content,ours)))
                except OSError as exc:
                    faults.note('automatic backup',type(exc).__name__+(f' {exc.errno}' if exc.errno else ''))
                    job['error']='The backup could not be saved. Check that the folder or USB stick is connected and has space.'
                    return
        job['thread']=threading.Thread(target=copy,daemon=True)
        self.job=job
        job['thread'].start()

    def settle(self,wait=0):
        job=self.job
        if not job:
            return
        job['thread'].join(wait)
        if job['thread'].is_alive():
            return
        self.job=None
        if job['folder']!=self.folder:
            # Another folder was chosen meanwhile. It needs the full set.
            self.due=0
            return
        self.error=job['error']
        with self.f.db as db:
            for event,day,digest,file in job['done']:
                db.execute('INSERT OR REPLACE INTO backup_files VALUES(?,?,?,?,?)',
                           (event,day,digest,file,int(datetime.now().timestamp())))
        self.due=self.f.clock()+(RETRY if self.error else 30)

    def now(self):
        if not self.folder:
            raise ValueError('Choose a backup folder first.')
        if self.job:
            raise ValueError('A backup is already running.')
        # Asked for by hand, so write the files again even if nothing changed. One may be gone.
        with self.f.db as db:
            db.execute("UPDATE backup_files SET digest=''")
        self.run(True)

    def tick(self):
        self.settle()
        if self.job or not self.folder or self.f.clock()<self.due:
            return
        self.due=self.f.clock()+(RETRY if self.error else 30)
        everything,self.all=self.all,False
        self.run(everything)

    def close(self):
        """The computer may be packed away now, so do not wait for the day to end."""
        if not self.folder:
            return
        self.settle(3)
        if not self.job:
            self.run(True)
            self.settle(5)

    def state(self):
        last=self.f.db.execute('SELECT max(stamp),count(*) FROM backup_files').fetchone()
        return dict(folder=self.folder,error=self.error,busy=bool(self.job),last=last[0])
