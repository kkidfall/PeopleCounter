"""Observer checks. Raw taps, worker metadata and crossing times stay in RAM."""
import csv
from datetime import datetime
import hashlib
import io
import json

from reports import safe
from visits import Visits,OverlapRecovery

SCENARIOS={'mixed':'Mixed traffic','groups':'Groups of 3+','overlap':'Camera overlap','turns':'Stops and turns',
           'opposing':'Opposing traffic','staff':'Staff re-entry','empty':'Empty perimeter'}
LIMIT=600


def setup(v):
    # Compare geometry and processing between checks without publishing device
    # keys, floor points, source addresses or team information in the report.
    f=v.f
    views=[]
    for i,m in sorted(v.maps.items()):
        device=f.cameras.bound.get(i,('',))[0] if f.cameras else ''
        views.append([i,m.size,m.forward,device,f.quality.options(i),f.health.options.get(i)])
    settings=[v.plan[k] for k in ('size','boundary','areas','marker','cameras')]
    return hashlib.sha256(json.dumps(['map-912',views,settings,bool(v.recovery)],sort_keys=True).encode()).hexdigest()


def mode(v):
    if v.staff.automatic:
        return 'Auto-exclusion'
    if v.staff.scanning:
        return 'Review only'
    if v.plan['marker'] or any(a['kind']=='staff' for a in v.plan['areas']):
        return 'Zone or color'
    return 'Off'


def begin(v,scenario,serial):
    if not isinstance(scenario,str) or scenario not in SCENARIOS:
        raise ValueError('Choose a check type.')
    if not v.maps or not all(v.ready(i) for i in v.maps):
        raise ValueError('Wait until all mapped cameras are ready.')
    comparison=backup=None
    if scenario=='overlap':
        if len(v.maps)<2:
            raise ValueError('Start at least two mapped cameras for an overlap check.')
        if mode(v)!='Off':
            raise ValueError('Use a visitor-only event with staff matching, zones and colors off for this check.')
        # One detector pass. Each tracker sees the exact same clock and
        # assigned floor samples as the live map, without any staff signals.
        backup=OverlapRecovery(v.visits,v.maps)
        comparison={None:(Visits(v.visits.size,v.visits.boundary,[],visible=v.visits.visible,spatial=False),[])}
        comparison.update({i:(tracker,[]) for i,tracker in backup.solo.items()})
    return dict(comparison=comparison,backup=backup,alternative=[],eligible=0,paired=0,complete=0,late=0,worst=None,seen=set(),id=serial,start=v.f.clock(),scenario=scenario,setup=setup(v),mode=mode(v),
                manual=[],actual=[],staff_taps=[],staff_actual=[],undo=[],sequence=0)


def compare_views(t,now,views,combined,recover,spread,late):
    if not t['comparison']:
        return
    if len(views)>1:
        t['paired']+=1
        t['seen'].update(views)
    clean={i:[(p,False) for p,_ in rows] for i,rows in views.items()}
    if spread is not None:
        t['complete']+=1
        t['late']+=int(late)
        t['worst']=max(t['worst'] or 0,round(1000*spread))
    added=t['backup'].observe(now,clean,combined,aligned=not late)
    t['eligible']+=int(t['backup'].ready)
    for i,(tracker,events) in t['comparison'].items():
        if i is None:
            tracker.update(now,clean)
        events.extend(tracker.crossings)
    t['alternative'].extend(combined.crossings)
    if recover:
        OverlapRecovery.apply(combined,added)
    else:
        t['alternative'].extend((stamp,d) for stamp,d,_ in added)


def add(t,msg,now):
    if now-t['start']>=LIMIT:
        raise ValueError('This check has ended.')
    if msg['action']=='undo-tap':
        if not t['undo']:
            raise ValueError('No manual tap to undo.')
        name,n=t['undo'].pop()
        del t[name][-n:]
    else:
        staff=msg.get('staff',False)
        inside=msg.get('inside')
        n=msg.get('count',1)
        if staff and t['comparison']:
            raise ValueError('Use visitor taps for the overlap walk.')
        if type(inside)!=bool or type(staff)!=bool or type(n)!=int or not 1<=n<=5:
            raise ValueError('Choose one to five crossings of the same type.')
        if len(t['manual'])+len(t['staff_taps'])+n>2000:
            raise ValueError('Tap limit reached. Finish this check.')
        name='staff_taps' if staff else 'manual'
        t[name].extend([(now,inside)]*n)
        t['undo'].append((name,n))
    t['sequence']+=1


def live(t,now):
    def count(rows,inside):
        return sum(direction==inside for _,direction in t[rows])
    return dict(visitorOnly=bool(t['comparison']),id=t['id'],sequence=t['sequence'],scenario=SCENARIOS[t['scenario']],
                remaining=max(0,LIMIT-int(now-t['start'])),mode=t['mode'],
                totals=[count(k,d) for k in ('manual','staff_taps') for d in (True,False)])


def meta(t,v,reason):
    if not reason and t['mode']!=mode(v):
        reason='Staff settings changed'
    return dict(scenario=SCENARIOS[t['scenario']],mode=t['mode'],cameras=len(v.maps),
                tracker='0.9.12',complete=t['complete'] if t['comparison'] else None,
                late=t['late'] if t['comparison'] else None,worst=t['worst'],
                recovery=bool(v.recovery),eligible=t['eligible'] if t['comparison'] else None,
                paired=t['paired'] if t['comparison'] else None,duration=min(LIMIT,max(0,round(v.f.clock()-t['start']))),reason=reason)


def summarize(record):
    result=json.loads(record[1])
    result.pop('_setup',None)
    return dict(result,stamp=record[0])


def history(v,export=False):
    query='SELECT stamp,result FROM show_checks WHERE event=? ORDER BY rowid DESC'
    if not export:
        query+=' LIMIT 12'
    rows=v.f.db.execute(query,(v.key,))
    if not export:
        return [summarize(r) for r in rows]
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(['Event','Ended local','Check','Status','Seconds','Cameras','Staff setting',
                     'Role','Direction','Observer','App','Matched','Missed','Extra','F1 percent',
                     'Visitor as staff (check)','Staff as visitor (check)','Ambiguous (check)',
                     'Tracker','View','Recall percent','Precision percent','Combined only','Other only','Paired updates','Recovery enabled for map','Updates eligible for recovery',
                     'All cameras updated','Updates over 150 ms apart','Max camera spread ms'])
    for record in rows:
        result=summarize(record)
        info=result.get('trial',{})
        head=[v.plan['name'],datetime.fromtimestamp(result['stamp']).isoformat(timespec='seconds'),
              info.get('scenario','Legacy'),info.get('reason') or ('Complete' if info else 'Unknown'),
              info.get('duration',''),info.get('cameras',''),info.get('mode','')]
        mix=result.get('classification',{})
        # Check-level totals appear only once, to avoid multiplying them in a pivot table.
        errors=[mix.get(k,'') for k in ('guest_as_staff','staff_as_guest','ambiguous')]
        views=[('Visitor','Combined',result),('Staff','Combined',result.get('staff'))]
        if 'alternative' in result:
            views.append(('Visitor','Recovery off' if info['recovery'] else 'Recovery on',result['alternative']))
        for ref in result.get('comparisons',[]):
            views.append(('Visitor','Camera '+str(ref['camera']) if ref['camera'] else 'Previous combined',ref))
        for role,view,stats in views:
            for d,name in [('incoming','In'),('outgoing','Out')]:
                if stats and d in stats:
                    part=stats[d]
                    row=head+[role,name]+[part[k] for k in ('manual','detected','matched','missed','extra','f1')]
                    row+=errors+[stats.get('tracker',info.get('tracker','')),view]
                    for k in ('manual','detected'):
                        row.append(round(100*part['matched']/part[k],2) if part[k] else '')
                    row.extend(part.get(k,'') for k in ('gained','lost'))
                    for field in ('paired','recovery','eligible','complete','late','worst'):
                        row.append(info[field] if info.get(field) is not None else '')
                    writer.writerow([safe(x) for x in row])
                    errors=['']*3
        if out.tell()>3000000:
            raise ValueError('Check history is too large for this export.')
    return dict(format='csv',content=out.getvalue())
