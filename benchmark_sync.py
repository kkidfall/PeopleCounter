"""Offline timing and confirmation audit. Uses only the two frozen position caches."""
import argparse
from collections import defaultdict
from functools import partial
from hashlib import sha256
import json

import benchmark_floor as floor
import benchmark_map_pairs as pairs
import benchmark_map_audit as audit
import benchmark_timing as timing
from benchmark_groups import DIGESTS, save, table, summarize
from benchmark_videos import BENCH, match
from health import SampleSync
from visits import Visits, OverlapRecovery

FLOOR='zone case phase direction visual_frame visual_seconds model_frame model_seconds result'.split()
CLOCK='version clip start case phase direction event_frame confirmation_frame fps recovered'.split()


def replay(tracker,stream,cameras,fps,version,recover,clocks,identity,experiment=None):
    """Only offer a sample when it arrives. Do not expose the injected delay to the selector."""
    sync=SampleSync()
    previous=-1
    backup=OverlapRecovery(tracker,cameras) if recover else None
    hits=defaultdict(list)
    for frame,arrivals in stream:
        now=frame/fps
        if version in ('911','912'):
            for i,(read,rows) in arrivals.items():
                sync.add(i,read/fps,rows)
            batch=sync.take(now,len(cameras),previous)
            if batch is None or not batch[0]:
                continue
            selected=batch[0]
            stamps=[s for s,_ in selected.values()]
            at=max(stamps)
            aligned=at-min(stamps)<=.15+1e-9
        else:
            selected=arrivals
            at=now
            aligned=True
        previous=now
        views={i:rows for i,(_,rows) in selected.items()}
        if experiment:
            views=experiment(tracker,identity,at,views,version)
        tracker.update(at,views,aligned=aligned and len(views)==len(cameras))
        regular=len(tracker.crossings)
        if backup:
            backup.apply(tracker,backup.observe(at,views,tracker,aligned=aligned))
        for index,(event,inside) in enumerate(tracker.crossings):
            direction='enter' if inside else 'leave'
            when=round(event*fps)
            assert when<=frame
            hits[direction].append((when,frame))
            clocks.append([version,*identity,direction,when,frame,fps,int(index>=regular)])
    return hits


def records(hits,ref,fps,delivered,paired):
    actual=sorted(row[int(delivered)] for row in hits)
    paired_indices=dict(match(ref,actual,round(.8*fps)))
    groups=pairs.clusters(ref,span=round(.8*fps))
    sec=pairs.seconds if paired else floor.ex.seconds
    for i,a in enumerate(ref):
        b=actual[paired_indices[i]] if i in paired_indices else None
        yield ([int(i in groups)] if paired else [])+[a,sec(a),b,sec(b),'matched' if b is not None else 'miss']
    for j,b in enumerate(actual):
        if j not in paired_indices.values():
            yield ([''] if paired else [])+[None,'',b,sec(b),'extra']


def corridor(cache,version,recover,clocks,delay=False,offsets=None,experiment=None):
    events=[[],[]]
    cases={k:v for k,v in timing.SCENARIOS.items() if not k.startswith('buffer')} if delay else pairs.CASES
    if offsets is not None:
        cases=offsets
        delay=True
    for row,start,end,lag in pairs.windows():
        clip=row['clip']
        views,maps=pairs.project(cache[f'{clip}-{start}'])
        for case,settings in cases.items():
            delays=dict(enumerate(settings,1)) if delay else dict.fromkeys(settings,0)
            for phase in range(pairs.STEP):
                def stream():
                    for n in range(start+phase,end+max(delays.values()),pairs.STEP):
                        yield n,{i:(n-d,views[i-1][n-d-start]) for i,d in delays.items() if start<=n-d<end}
                tracker=Visits([300,150],pairs.Polygon(tuple(map(tuple,pairs.PLANE)),8),[],
                               visible=lambda i,p:maps[i].visible(p),timed=version!='910',spatial=version=='912',linger=False)
                hits=replay(tracker,stream(),delays,25,version,recover,clocks,[clip,start,case,phase],experiment)
                for direction in ['enter','leave']:
                    ref=sorted(n for n in map(int,row[direction].split()) if start<=n<end)
                    for delivered,out in enumerate(events):
                        for r in records(hits[direction],ref,25,delivered,True):
                            out.append([clip,start,end,lag,phase,case,direction,*r])
    return [table(pairs.COLUMNS,rows) for rows in events]


def tradeshow(cache,version,recover,clocks,experiment=None):
    events=[[],[]]
    windows,refs=floor.ex.inputs()
    for window in windows:
        zone=window['name']
        frames=cache[zone]
        polygon=floor.Polygon(tuple((x*floor.CM,y*floor.CM) for x,y in window['polygon']),8)
        for case in floor.SCENARIOS:
            def visible(camera,p):
                x,y=p[0]/floor.CM,p[1]/floor.CM
                if case=='partial' and (camera==1 and x>=600 or camera==2 and x<=500):
                    return False
                return 0<=x<960 and 0<=y<540
            for phase in range(floor.STEP):
                def stream():
                    for i in range(phase,len(frames),floor.STEP):
                        n=frames[i][0]
                        rows=floor.sample(frames,i,case)
                        yield n,{cam:(n-(cam-1)*2 if case in ('staggered','partial') else n,points)
                                 for cam,points in rows.items()}
                cameras=[1] if case=='single' else [1,2,3]
                tracker=Visits([960*floor.CM,540*floor.CM],polygon,[],visible=visible,timed=version!='910',spatial=version=='912',linger=False)
                hits=replay(tracker,stream(),cameras,30,version,recover,clocks,[zone,window['start'],case,phase],experiment)
                for direction in floor.ex.DIRECTIONS:
                    ref=[int(r['frame']) for r in refs if r['zone']==zone and r['direction']==direction]
                    for delivered,out in enumerate(events):
                        for r in records(hits[direction],ref,30,delivered,False):
                            out.append([zone,case,phase,direction,*r])
    return [table(FLOOR,rows) for rows in events]


def run(mode,stress):
    for path,digest in DIGESTS.items():
        if sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('Unexpected input '+path.name)
    recover=mode=='recovery'
    suffix='' if recover else '-standard'
    data=json.loads(pairs.CACHE.read_text())
    trades=json.loads(floor.CACHE.read_text())
    clocks=[]
    summary=[]
    jobs=[('map-pairs',corridor,data,25,suffix),('excon/floor',tradeshow,trades,30,suffix)]
    if not recover:
        jobs.append(('timing',partial(corridor,delay=True),data,25,''))
    for prefix,generate,cache,fps,ending in jobs:
        before,old_time=generate(cache,'910',recover,clocks)
        logged=audit.read(f'{prefix}-910{ending}.csv')
        if prefix=='timing':
            logged=[r for r in logged if not r['case'].startswith('buffer')]
        if before!=logged:
            raise ValueError(f'Did not reproduce {prefix} baseline')
        after,new_time=generate(cache,'911',recover,clocks)
        save(f'{prefix}-911{ending}.csv',after)
        summary.extend(summarize(mode,before,after,fps))
        summary.extend(summarize(mode,old_time,new_time,fps,' confirmed'))
    save('sync-clock-'+mode+'.csv',table(CLOCK,clocks))
    if stress:
        tracker=pairs.RecoveryReplay if recover else Visits
        for step,hz in [(5,None),(4,None),(3,7),(3,8),(3,9),(3,10)]:
            def samples(enabled):
                factory=partial(tracker,timed=enabled,spatial=False)
                return table(pairs.COLUMNS,pairs.score(data,factory,step=step,cases=['both'],rate=hz))
            summary.extend(summarize(mode,samples(False),samples(True),25,f' at {hz or 25/step} Hz'))
    save('sync-audit-'+mode+'.csv',summary)
    if recover:
        (BENCH/'excon/floor-911-review.html').write_text(floor.review('911'),encoding='utf-8')


def offbeat():
    # 4 and 5 frames at 25 fps fall between the 3-frame sampling ticks.
    raw=pairs.CACHE.read_bytes()
    if sha256(raw).hexdigest()!=DIGESTS[pairs.CACHE]:
        raise ValueError('Unexpected detector cache')
    data=json.loads(raw)
    cases={f'{name}-{delta*40}':delay for delta in (4,5) for name,delay in
           [('front',(delta,0)),('corridor',(0,delta))]}
    clocks=[]
    views=[]
    for version in ('910','911'):
        events,confirmed=corridor(data,version,False,clocks,offsets=cases)
        save(f'timing-offsets-{version}.csv',events)
        views.append((events,confirmed))
    rows=[]
    for idx,label in enumerate(['',' confirmed']):
        rows.extend(summarize('standard',views[0][idx],views[1][idx],25,label))
    save('sync-offsets.csv',rows)
    save('sync-clock-offsets.csv',table(CLOCK,clocks))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['standard','recovery','offsets'])
    parser.add_argument('--stress',action='store_true')
    args=parser.parse_args()
    if args.mode=='offsets':
        offbeat()
    else:
        run(args.mode,args.stress)
