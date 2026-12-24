"""Counts-only reports. No database paths, source addresses, geometry or track data."""
import csv
from datetime import datetime, timedelta
import io
import json
from operating import calendar_day

FIELDS=('type','location_id','location','other_camera_id','area_id','area','session_id',
        'start_local','end_local','in','out','status','paired_in','paired_out',
        'uncertain_in','uncertain_out','held','skipped','pending')
MAX_ROWS=20000


def iso(ts):
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec='seconds') if ts is not None else ''


def safe(value):
    if isinstance(value,str) and value.lstrip().startswith(('=','+','-','@','＝','＋','－','＠')):
        return "'"+value
    return value


def report(s,multi,msg,demo_only=False):
    fmt=msg.get('format')
    period=msg.get('period')
    i=msg.get('location')
    if fmt not in ('csv','json') or type(period)!=int or period not in (0,15,60,1440):
        raise ValueError('Choose a format and interval.')
    first,last=msg.get('first',''),msg.get('last','')
    def midnight(day):
        return datetime.combine(day,datetime.min.time()).timestamp()
    a=midnight(calendar_day(first)) if first!='' else 0
    b=midnight(calendar_day(last)+timedelta(days=1)) if last!='' else 10**12
    if a>=b:
        raise ValueError('Check the report date range.')
    rows=[]
    def add(kind,loc,area_id,area,run,start,end,entered,left,status='',other='',pair=None):
        if len(rows)>=MAX_ROWS:
            raise ValueError('Choose fewer dates or a longer interval. Limit is 20,000 rows.')
        values=[kind,loc,names[loc],other,area_id,area,run,iso(start),iso(end),entered,left,status]
        if pair:
            values.extend([pair['enter']['paired'],pair['leave']['paired'],pair['enter']['ambiguous'],
                           pair['leave']['ambiguous'],pair['held'],pair['skipped'],pair['pending']])
        rows.append(dict(zip(FIELDS,values)))
    with s.lock:
        db=s.db
        if multi:
            names={k:v['name'] for k,v in s.feeds.items()}
            simulated=set(names) if s.simulated else set()
        else:
            names={r[0]:r[1] for r in db.execute('SELECT id,name FROM locations')}
            simulated={r[0] for r in db.execute('SELECT id FROM locations WHERE camera IS NULL')}
        if type(i)!=int or i and i not in names or demo_only and i not in simulated:
            raise ValueError('Choose a location.')
        ids=[i] if i else list(names)
        for loc in ids:
            table='runs' if multi else 'sessions'
            prefix='sample_' if loc in simulated else ''
            openings={r[0] for r in db.execute('SELECT spot FROM openings WHERE location=?',(loc,))}
            if not period:
                for r in db.execute(f'''SELECT * FROM {table} WHERE location=? AND started>=?
                                    AND started<? ORDER BY id''',(loc,a,b)):
                    add(prefix+'camera',loc,1,'Primary',r['id'],r['started'],r['ended'],r['entered'],r['departed'],r['result'])
                    for spot in db.execute('SELECT * FROM spot_counts WHERE location=? AND run=?',(loc,r['id'])):
                        add(prefix+('opening' if spot['spot'] in openings else 'spot'),loc,spot['spot'],spot['name'],r['id'],spot['started'],r['ended'],
                            spot['entered'],spot['departed'],r['result'])
                continue
            # Use absolute time for repeated local hours. Daily buckets use civil midnights.
            buckets={}
            def include(key,stamp,enter,leave):
                if not (enter or leave):
                    return
                wall=datetime.fromtimestamp(stamp)
                start=(midnight(wall.date()) if period==1440 else
                       wall.replace(minute=wall.minute//period*period,second=0,microsecond=0).timestamp())
                if len(buckets)>=MAX_ROWS and (key,start) not in buckets:
                    raise ValueError('Choose fewer dates or a longer interval.')
                count=buckets.setdefault((key,start),[0,0])
                count[0]+=enter
                count[1]+=leave
            query=('SELECT stamp,entered,departed FROM increments WHERE location=?' if multi else
                   '''SELECT c.stamp,c.entered,c.departed FROM changes c JOIN sessions r
                      ON c.session=r.id WHERE r.location=?''')
            for row in db.execute(query+' AND stamp>=? AND stamp<?',(loc,a,b)):
                include(1,*row)
            labels={1:'Primary'}
            labels.update(db.execute('SELECT DISTINCT spot,name FROM spot_counts WHERE location=?',(loc,)))
            for row in db.execute('''SELECT spot,stamp,entered,departed FROM spot_minutes
                                    WHERE location=? AND stamp>=? AND stamp<?''',(loc,a,b)):
                include(*row)
            others={}
            if multi:
                for area,name,first_id,second_id in db.execute(
                        'SELECT * FROM shared_areas WHERE first=? OR second=?',(loc,loc)):
                    if first_id!=loc and not i:
                        continue
                    labels[-area]=name
                    others[-area]=second_id if first_id==loc else first_id
                    for row in db.execute('''SELECT stamp,entered,departed FROM shared_minutes
                            WHERE area=? AND stamp>=? AND stamp<?''',(area,a,b)):
                        include(-area,*row)
            for (key,start),counts in sorted(buckets.items()):
                end=(midnight(datetime.fromtimestamp(start).date()+timedelta(days=1))
                     if period==1440 else start+period*60)
                if key<0:
                    add('shared_estimate',loc,-key,labels[key],'',start,end,*counts,other=others[key])
                else:
                    add(prefix+('camera' if key==1 else 'opening' if key in openings else 'spot'),loc,key,labels[key],'',start,end,*counts)
        if multi and not i and not s.simulated:
            names[0]='Whole booth'
            if period:
                buckets={}
                for row in db.execute('SELECT stamp,entered,departed FROM booth_minutes WHERE stamp>=? AND stamp<?',(a,b)):
                    include(0,*row)
                for (_,start),counts in sorted(buckets.items()):
                    end=midnight(datetime.fromtimestamp(start).date()+timedelta(days=1)) if period==1440 else start+period*60
                    add('booth_total',0,'','Booth total','',start,end,*counts,'estimate')
            else:
                for row in db.execute('''SELECT p.*,sum(entered) AS inc,sum(departed) AS leaves
                    FROM booth_plans p LEFT JOIN booth_minutes m ON p.id=m.plan
                    WHERE p.started>=? AND p.started<? GROUP BY p.id ORDER BY p.id''',(a,b)):
                    add('booth_total',0,'',row['source']+' '+row['ids'],row['id'],row['started'],row['ended'],
                        row['inc'] or 0,row['leaves'] or 0,'estimate')
        if multi and not period:
            active={p.key:p for p in s.pairs+s.alignment.pairs if p.key}
            for r in db.execute('''SELECT c.*,a.area FROM comparisons c LEFT JOIN shared_sessions a
                                    ON a.run=c.id WHERE c.started>=? AND c.started<?
                                    AND c.summary IS NOT NULL ORDER BY c.id''',(a,b)):
                if r['first'] not in names or i and i not in (r['first'],r['second']):
                    continue
                p=active[r['id']].summary() if r['id'] in active else json.loads(r['summary'])
                add('shared_estimate',r['first'],r['area'] or '',r['booth'],r['id'],r['started'],r['ended'],
                    p['enter']['estimate'],p['leave']['estimate'],p['policy'],r['second'],p)
    if fmt=='csv':
        buf=io.StringIO(newline='')
        out=csv.DictWriter(buf,fieldnames=FIELDS,quoting=csv.QUOTE_ALL)
        out.writeheader()
        out.writerows({k:safe(v) for k,v in row.items()} for row in rows)
        content=buf.getvalue()
    else:
        content=json.dumps(dict(interval_minutes=period,rows=rows),ensure_ascii=False,indent=2)
    return dict(content=content,count=len(rows),format=fmt)
