"""Local calendar-day reports and portable, data-only event copies."""
import base64
from datetime import datetime, timedelta
import json
import zlib

from event_report import pdf

MAX_PACKED=15_000_000
MAX_RAW=64_000_000
FORMAT='people-counter-event-1'
FIELDS=set(('entered departed staff_in staff_out auto_in auto_out passers complete seconds bounce '
            'qualified engaged incomplete merged uncertain dropped recovered_in recovered_out').split())


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS show_coverage(event INTEGER, stamp INTEGER, mask TEXT,
            PRIMARY KEY(event,stamp));
        CREATE TABLE IF NOT EXISTS show_reports(event INTEGER, day TEXT, generated INTEGER, document BLOB,
            PRIMARY KEY(event,day));
        CREATE TABLE IF NOT EXISTS report_migration(id INTEGER PRIMARY KEY);
    """)
    if not db.execute('SELECT 1 FROM report_migration').fetchone():
        with db:
            db.execute("""INSERT OR IGNORE INTO show_reports(event,day)
                SELECT event,date(stamp,'unixepoch','localtime') FROM show_minutes""")
            db.execute('INSERT INTO report_migration VALUES(1)')


def dirty(db,event,stamp):
    day=datetime.fromtimestamp(stamp).date().isoformat()
    db.execute('''INSERT INTO show_reports(event,day) VALUES(?,?)
        ON CONFLICT(event,day) DO UPDATE SET generated=NULL,document=NULL
        WHERE show_reports.generated IS NOT NULL''',(event,day))


def closed(day,hours,now):
    if day!=now.date().isoformat():
        return day<now.date().isoformat()
    if not hours:
        return False
    window=hours['days'][now.weekday()]
    # Reports use the same local calendar days as the charts. Split overnight
    # shifts at midnight and keep today's page open for any later shift.
    return bool(window and window[1]>window[0] and now.strftime('%H:%M')>=window[1])


def generate(v,now):
    db=v.f.db
    pending=db.execute('''SELECT event,day,plan FROM show_reports JOIN shows ON shows.id=event
        WHERE generated IS NULL AND day<=? ORDER BY day,event''',(now.date().isoformat(),))
    for event,day,raw in pending:
        plan=json.loads(raw)
        if not closed(day,plan['hours'],now):
            continue
        start=datetime.fromisoformat(day)
        totals={}
        for _,counts,_,_ in v.adjusted(event,start.timestamp(),(start+timedelta(days=1)).timestamp()):
            for k,n in counts.items():
                totals[k]=totals.get(k,0)+n
        from venue import STATS
        data=pdf(plan,dict(days={day:{**dict.fromkeys(STATS,0),**totals}}))
        with db:
            db.execute('UPDATE show_reports SET generated=?, document=? WHERE event=? AND day=?',
                       (int(now.timestamp()),data,event,day))
        return True
    return False


def dates(db,event):
    return [r[0] for r in db.execute('SELECT day FROM show_reports WHERE event=? AND generated IS NOT NULL ORDER BY day DESC',(event,))]


def document(db,event,day):
    if not isinstance(day,str):
        raise ValueError('Choose a completed day.')
    row=db.execute('SELECT document FROM show_reports WHERE event=? AND day=?',(event,day)).fetchone()
    if not row or not row[0]:
        raise ValueError('This report is pending. Refresh after closing.')
    return dict(format='pdf',content=base64.b64encode(row[0]).decode('ascii'))


def encode(v,event=None):
    db=v.f.db
    event=v.key if event is None else event
    plan=v.plan if event==v.key else json.loads(db.execute('SELECT plan FROM shows WHERE id=?',(event,)).fetchone()[0])
    image=db.execute('SELECT data FROM show_background WHERE event=?',(event,)).fetchone()
    data=dict(plan=plan,image=image[0] if image else '',minutes=[],checks=[])
    for stamp,counts,heat,products,mi,mo,ri,ro,mask in db.execute('''
        SELECT stamp,totals,heat,products,moved_in,moved_out,restored_in,restored_out,mask
        FROM show_minutes LEFT JOIN show_adjustments USING(event,stamp)
        LEFT JOIN show_restored USING(event,stamp) LEFT JOIN show_coverage USING(event,stamp)
        WHERE event=? ORDER BY stamp''',(event,)):
        data['minutes'].append([stamp,json.loads(counts),json.loads(heat),json.loads(products),
                                mi or 0,mo or 0,ri or 0,ro or 0,mask])
    for stamp,raw in db.execute('SELECT stamp,result FROM show_checks WHERE event=? ORDER BY rowid',(event,)):
        result=json.loads(raw)
        result.pop('_setup',None)  # never claim a restored check verifies a new installation
        data['checks'].append([stamp,result])
    raw=json.dumps(data,separators=(',',':'),allow_nan=False).encode()
    payload=base64.b64encode(zlib.compress(raw,3)).decode('ascii')
    if len(raw)>MAX_RAW or len(payload)>MAX_PACKED:
        raise ValueError('Event exceeds the archive size limit. Save a setup copy and export reports separately.')
    return dict(format=FORMAT,payload=payload)


def require(valid):
    if not valid:
        raise ValueError('Invalid event archive. No event was replaced.')


def number(x,signed=False):
    return type(x) in (int,float) and (-1e12 if signed else 0)<=x<=1e12


def validate_minute(row):
    from visits import GRID
    from venue import label
    require(type(row)==list and len(row)==9)
    stamp,counts,heat,products,mi,mo,ri,ro,mask=row
    require(type(stamp)==int and 0<=stamp<=253402214399 and not stamp%60)
    require(type(counts)==dict and counts.keys()<=FIELDS)
    require(all(number(n) and (k=='seconds' or int(n)==n) for k,n in counts.items()))
    require(all(type(n)==int and 0<=n<=1e12 for n in (mi,mo,ri,ro)))
    for key,moved,restored,staff,auto in [('entered',mi,ri,'staff_in','auto_in'),('departed',mo,ro,'staff_out','auto_out')]:
        require(moved<=counts.get(key,0) and restored<=counts.get(auto,0)<=counts.get(staff,0))
    size=GRID[0]*GRID[1]
    require(mask is None or type(mask)==str and len(mask)==size and set(mask)<={'0','1'})
    require(type(heat)==dict and len(heat)<=size and type(products)==dict)
    for key,a in heat.items():
        require(key.isdecimal() and len(key)<=4 and str(int(key))==key and int(key)<size)
        require(type(a)==list and len(a)==4 and all(number(n,i>1) for i,n in enumerate(a)))
    for key,a in products.items():
        require(label(key)==key and key not in ('__proto__','constructor','prototype'))
        require(type(a)==list and len(a)==2 and all(number(n) for n in a))


def validate_check(stamp,result):
    require(type(stamp)==int and 0<=stamp<=253402214399 and type(result)==dict)
    require(len(json.dumps(result))<=24000 and '_setup' not in result)
    fields={'manual','detected','matched','extra','missed','f1'}
    parts=fields|{'incoming','outgoing'}
    def count(n):
        return type(n)==int and number(n)
    def text(x):
        return type(x)==str and len(x)<256 and x.isprintable()
    def score(r,allowed):
        require(type(r)==dict and fields<=r.keys()<=allowed)
        require(all(count(r[k]) for k in fields-{'f1'}))
        require(r['matched']+r['missed']==r['manual'] and r['matched']+r['extra']==r['detected'])
        require(r['f1'] is None or number(r['f1']) and r['f1']<=100)
        for name in ('gained','lost'):
            require(name not in r or count(r[name]))
    def breakdown(r,allowed):
        score(r,allowed)
        for name in ('incoming','outgoing'):
            score(r.get(name),fields|{'gained','lost'})
    breakdown(result,parts|{'staff','comparisons','classification','trial','alternative'})
    if 'staff' in result:
        breakdown(result['staff'],parts)
    refs=result.get('comparisons',[])
    require(type(refs)==list and len(refs)<=9)
    if refs or 'alternative' in result:
        require(type(result.get('trial'))==dict)
    for row in refs:
        breakdown(row,parts|{'camera','tracker'})
        require('camera' in row and (row['camera'] is None or count(row['camera'])))
        require(text(row.get('tracker')))
    if 'alternative' in result:
        alt=result['alternative']
        breakdown(alt,parts|{'camera','tracker'})
        require(alt.get('camera')=='alternative' and text(alt.get('tracker')))
        require(type(result['trial'].get('recovery'))==bool)
    if 'classification' in result:
        c=result['classification']
        require(type(c)==dict and {'guest_as_staff','staff_as_guest','ambiguous'}<=c.keys()
                <= {'guest_as_staff','staff_as_guest','ambiguous','isolated'})
        require(all(count(x) for x in c.values()))
    if 'trial' in result:
        t=result['trial']
        names={'scenario','mode','reason','tracker'}
        nums={'cameras','duration','paired','eligible','complete','late','worst'}
        require(type(t)==dict and t.keys()<=names|nums|{'recovery'})
        require(all(text(t.get(k)) for k in names-{'tracker'}))
        require(text(t.get('tracker','')) and type(t.get('recovery',False))==bool)
        require(all(t.get(k) is None or count(t[k]) for k in nums))


def restore(v,payload):
    from venue import validate
    try:
        require(len(payload)<=MAX_PACKED)
        reader=zlib.decompressobj()
        raw=reader.decompress(base64.b64decode(payload,validate=True),MAX_RAW+1)
        require(len(raw)<=MAX_RAW and reader.eof and not reader.unused_data)
        data=json.loads(raw)
        require(type(data)==dict and set(data)=={'plan','minutes','image','checks'})
        plan=validate(data['plan'],v.f.feeds)
        image=data['image']
        require(type(image)==str and len(image)<=1500000)
        require(not image or base64.b64decode(image,validate=True).startswith(b'\xff\xd8\xff'))
        rows=data['minutes']
        require(type(rows)==list and type(data['checks'])==list)
        last=-1
        for row in rows:
            validate_minute(row)
            require(row[0]>last)
            last=row[0]
        for stamp,result in data['checks']:
            validate_check(stamp,result)
    except (TypeError,KeyError,IndexError,ValueError,OverflowError,RecursionError,zlib.error) as exc:
        raise ValueError('Invalid event archive or missing camera profile. Check your camera slots and backup file.') from exc
    with v.f.db as db:
        db.execute('UPDATE shows SET selected=0')
        key=db.execute('INSERT INTO shows(name,plan,selected) VALUES(?,?,1)',(plan['name'],json.dumps(plan))).lastrowid
        if image:
            db.execute('INSERT INTO show_background VALUES(?,?)',(key,image))
        days=set()
        for stamp,counts,heat,products,mi,mo,ri,ro,mask in rows:
            db.execute('INSERT INTO show_minutes VALUES(?,?,?,?,?)',(key,stamp,*map(json.dumps,(counts,heat,products))))
            if mask is not None:
                db.execute('INSERT INTO show_coverage VALUES(?,?,?)',(key,stamp,mask))
            if mi or mo:
                db.execute('INSERT INTO show_adjustments VALUES(?,?,?,?)',(key,stamp,mi,mo))
            if ri or ro:
                db.execute('INSERT INTO show_restored VALUES(?,?,?,?)',(key,stamp,ri,ro))
            day=datetime.fromtimestamp(stamp).date()
            if day not in days:
                dirty(db,key,stamp)
                days.add(day)
        for stamp,result in data['checks']:
            db.execute('INSERT INTO show_checks VALUES(?,?,?)',(key,stamp,json.dumps(result)))
    v.plan,v.key=plan,key
    v.refresh()
    return True
