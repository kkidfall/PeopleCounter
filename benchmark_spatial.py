"""Reproduce the 0.9.11 logs first, then replay 0.9.12 on the same observations."""
import argparse
from collections import Counter
from functools import partial
from hashlib import sha256
import json
from math import dist
from unittest.mock import patch

import visits
from counter import cross
from spatial import FloorOffsets

import benchmark_floor as floor
import benchmark_map_pairs as pairs
import benchmark_map_audit as audit
from benchmark_groups import DIGESTS, save, table, summarize
from benchmark_sync import BENCH, CLOCK, corridor, tradeshow
from visits import Visits


class ObservationCheck:
    """Hide every observation for a fixed period, without changing the source clock."""
    def __init__(self, duration=0):
        self.duration = duration
        self.runs = {}

    def __call__(self, tracker, identity, at, views, version):
        start, _ = self.runs.setdefault((version, *identity), (at, tracker))
        if self.duration and 1.5 <= round(at-start, 6) % 7 < 1.5+self.duration:
            return dict.fromkeys(views, ())
        return views

    def details(self):
        for (version, clip, start, case, phase), (_, tracker) in self.runs.items():
            if case in ('both','partial','staggered'):
                yield dict(version=version, clip=clip, start=start, case=case, phase=phase,
                           masked_seconds=self.duration, rejoined=tracker.rejoined,
                           adjustments=len(tracker.offsets.shift),
                           fit=json.dumps(tracker.offsets.summary(), separators=(',',':')))


def inputs():
    for path, expected in DIGESTS.items():
        if sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError('Unexpected input '+path.name)
    return json.loads(pairs.CACHE.read_text()), json.loads(floor.CACHE.read_text())


def pooled(version, events):
    """Only combine the real pair with one simulation of each EXCON crossing."""
    primary = [row for row in events if row['case'] in ('both','partial')]
    for direction in ['enter','leave','overall']:
        counts = Counter(r['result'] for r in primary
                         if direction=='overall' or r['direction']==direction)
        matched = counts['matched']
        marks, predictions = matched+counts['miss'], matched+counts['extra']
        yield dict(version=version,direction=direction,marks=marks,predicted=predictions,
                   matched=matched,missed=counts['miss'],extra=counts['extra'],
                   precision=round(100*matched/predictions,2),recall=round(100*matched/marks,2),
                   f1=round(200*matched/(marks+predictions),2))


def compare(mode, stress):
    real, expo = inputs()
    recover = mode=='recovery'
    suffix = '' if recover else '-standard'
    clocks, summary = [], []
    inspect = ObservationCheck()
    jobs = [('map-pairs',corridor,real,25,suffix),('excon/floor',tradeshow,expo,30,suffix)]
    if stress and not recover:
        delays = {f'{name}-{k*40}':delay for k in (4,5) for name,delay in
                  (('front',(k,0)),('corridor',(0,k)))}
        jobs.extend([('timing',partial(corridor,delay=True),real,25,''),
                     ('timing-offsets',partial(corridor,offsets=delays),real,25,'')])
    primary = {'911':[], '912':[]}
    for prefix, generate, cache, fps, ending in jobs:
        before, old_time = generate(cache,'911',recover,clocks,experiment=inspect)
        if before!=audit.read(f'{prefix}-911{ending}.csv'):
            raise ValueError(f'Did not reproduce {prefix} baseline')
        after, new_time = generate(cache,'912',recover,clocks,experiment=inspect)
        if prefix in ('map-pairs','excon/floor'):
            primary['911'].extend(before)
            primary['912'].extend(after)
        save(f'{prefix}-912{ending}.csv',after)
        summary.extend(summarize(mode,before,after,fps))
        summary.extend(summarize(mode,old_time,new_time,fps,' confirmed'))
    save('spatial-totals-'+mode+'.csv',[row for v,events in primary.items() for row in pooled(v,events)])
    save('spatial-clock-'+mode+'.csv',table(CLOCK,clocks))
    save('spatial-fits-'+mode+'.csv',list(inspect.details()))
    if stress:
        tracker = pairs.RecoveryReplay if recover else Visits
        for step,hz in [(5,None),(4,None),(3,7),(3,8),(3,9),(3,10)]:
            def samples(enabled):
                factory = partial(tracker,spatial=enabled,linger=False)
                return table(pairs.COLUMNS,pairs.score(real,factory,step=step,cases=['both'],rate=hz))
            summary.extend(summarize(mode,samples(False),samples(True),25,f' at {hz or 25/step} Hz'))
    save('spatial-audit-'+mode+'.csv',summary)
    if recover:
        (BENCH/'excon/floor-912-review.html').write_text(floor.review('912'),encoding='utf-8')


def isolated():
    """Check individual contributions, with all other changes left enabled."""
    real,expo=inputs()
    results=[]
    for duration in (0,1.6,2.4):
        for run,cache,fps in [(corridor,real,25),(tradeshow,expo,30)]:
            def trial():
                records,_=run(cache,'912',False,[],experiment=ObservationCheck(duration))
                return [r for r in records if r['case'] in ('both','partial','staggered')]
            full=trial()
            if not duration:
                with patch.object(FloorOffsets,'correct',lambda self,now,views,*a,**kw:views):
                    raw=trial()
                results.extend(summarize('translation',raw,full,fps))
            with patch.object(visits,'OCCLUSION',visits.GAP):
                short=trial()
            results.extend(summarize('extended',short,full,fps,f' mask {duration} s'))
    save('spatial-components.csv',results)


def obscured():
    real, expo = inputs()
    audit_rows, fits, evidence = [], [], []
    for seconds in (1.6,2.4):
        check = ObservationCheck(seconds)
        for generate, cache, fps in [(corridor,real,25),(tradeshow,expo,30)]:
            results = []
            for version in ('911','912'):
                events,_ = generate(cache,version,False,[],experiment=check)
                main = [r for r in events if r['case'] in ('both','partial','staggered')]
                results.append(main)
                for row in main:
                    evidence.append(dict(masked_seconds=seconds,version=version,fps=fps,
                        scene=row.get('clip',row.get('zone')),start=row.get('start',''),
                        **{k:row[k] for k in ('phase','case','direction','visual_frame','model_frame','result')}))
            audit_rows.extend(summarize('standard',*results,fps,f' mask {seconds} s'))
        fits.extend(check.details())
    save('occlusion-events.csv',evidence)
    save('occlusion-fits.csv',fits)
    save('occlusion-audit.csv',audit_rows)


class DisplayMask:
    """Fixed blind patch across the middle of one edge, independent of marks."""
    def __init__(self, edge, all_views):
        self.edge = edge
        self.all_views = all_views
        self.removed = Counter()
        self.tracks = {}

    def __call__(self, tracker, identity, at, views, version):
        case = identity[2]
        if case not in ('both','staggered','partial'):
            return views
        self.tracks[tuple(identity)] = tracker
        edges = tracker.boundary.edges
        a,b = edges[self.edge]
        length = dist(a,b)
        sign = 1 if sum(cross((0,0),u,v) for u,v in edges)>0 else -1
        def blocked(p):
            along = sum((x-r)*(s-r) for x,r,s in zip(p,a,b))/length**2
            return .2 <= along <= .8 and -80 <= sign*cross(a,b,p)/length <= 20
        result = {i:[row for row in points if not blocked(row[0])]
                  if i==1 or self.all_views else points for i,points in views.items()}
        self.removed[case] += sum(len(views[i])-len(result[i]) for i in views)
        return result


def displays():
    real, expo = inputs()
    results = []
    for edge in range(4):
        for all_views in (False, True):
            for run,cache,fps in [(corridor,real,25),(tradeshow,expo,30)]:
                def trial(version):
                    mask = DisplayMask(edge,all_views)
                    events,_ = run(cache,version,False,[],experiment=mask)
                    return [r for r in events if r['case'] in mask.removed],mask
                original,baseline = trial('911')
                with patch.object(visits,'OCCLUSION',visits.GAP):
                    short,_ = trial('912')
                current,mask = trial('912')
                assert baseline.removed == mask.removed
                for mode,before in [('standard',original),('extended',short)]:
                    for row in summarize(mode,before,current,fps):
                        case = row['case']
                        joined = sum(t.rejoined for key,t in mask.tracks.items() if key[2]==case)
                        results.append(dict(edge=edge+1,blocked='all' if all_views else 'first',
                                            removed=mask.removed[case],rejoined=joined,**row))
    save('display-audit.csv',results)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['standard','recovery','obstructions','components','displays'])
    parser.add_argument('--stress',action='store_true')
    args=parser.parse_args()
    if args.mode=='displays':
        displays()
    elif args.mode=='components':
        isolated()
    elif args.mode=='obstructions':
        obscured()
    else:
        compare(args.mode,args.stress)
