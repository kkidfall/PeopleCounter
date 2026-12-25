"""Audit event retention between map versions, with no media or network access."""
import argparse
from collections import defaultdict
import csv
from functools import partial
import json
import sys

import benchmark_map_pairs as paired
from benchmark_videos import BENCH,match
from visits import Visits


def read(name):
    with (BENCH/name).open() as f:
        return list(csv.DictReader(f))


def index(rows,fps,tolerance):
    series=defaultdict(lambda:([],[]))
    for row in rows:
        key=(row.get('clip',row.get('zone')),row.get('start'),row['case'],row['phase'],row['direction'])
        ref,model=series[key]
        for name,dest in [('visual_frame',ref),('model_frame',model)]:
            if row[name] not in (None,''):
                dest.append(int(row[name]))
    result=defaultdict(lambda:[set(),set(),0])
    for key,(ref,model) in series.items():
        ref.sort()
        model.sort()
        marks,hits,_=result[key[2]]
        # Include the ordinal in case two people crossed in one frame.
        ids=[(*key,i,n) for i,n in enumerate(ref)]
        marks.update(ids)
        matched=match(ref,model,round(tolerance*fps))
        hits.update(ids[i] for i,_ in matched)
        result[key[2]][2]+=len(model)-len(matched)
    return result


def compare(rows,updated,fps):
    for tol in (.8,.4):
        before=index(rows,fps,tol)
        after=index(updated,fps,tol)
        if before.keys()!=after.keys():
            raise ValueError('Cases changed')
        for case,(ref,hits,extra) in before.items():
            ref2,hits2,extra2=after[case]
            if ref!=ref2:
                raise ValueError('Visual references changed')
            yield [fps,tol,case,len(ref),len(hits),len(hits2),len(hits2-hits),len(hits-hits2),extra,extra2]



def versions(recovery,corners):
    if corners:
        return ('97','98') if recovery else ('96','98-standard')
    return ('96','97') if recovery else ('95','96')


def view_disagreements(recovery=False,corners=False):
    # Remove only the case label from each reference key. Preserve phase,
    # direction and ordinal even for a group with identical crossing times.
    paths=[(v,src.format(v).replace('map-pairs-95','map-pairs')+'.csv')
           for src in ('map-pairs-{}','excon/floor-{}') for v in versions(recovery,corners)]
    for label,path in paths:
        paired_views='excon' not in path
        cases=index(read(path),25 if paired_views else 30,.8)
        def hits(name):
            return {key[:2]+key[3:] for key in cases[name][1]}
        if paired_views:
            base={'front':hits('front'),'corridor':hits('corridor'),
                  'either':hits('front')|hits('corridor'),'both individually':hits('front')&hits('corridor')}
            tests=['both']
        else:
            base={'original':hits('single')}
            tests=['staggered','partial']
        for test in tests:
            combined=hits(test)
            for name,solo in base.items():
                yield [label,test,name,len(solo),len(combined),len(solo-combined),len(combined-solo)]


def audit(slower=False,recovery=False,corners=False):
    prev,current=versions(recovery,corners)
    source='map-pairs.csv' if prev=='95' else f'map-pairs-{prev}.csv'
    yield from compare(read(source),read(f'map-pairs-{current}.csv'),25)
    yield from compare(read(f'excon/floor-{prev}.csv'),read(f'excon/floor-{current}.csv'),30)
    if slower:
        cache=json.loads(paired.CACHE.read_text())
        def generate(version,step,rate):
            tracker=paired.RecoveryReplay if version in ('97','98') else Visits
            factory=partial(tracker,crowd=False,refine=version!='95',guard=version.startswith('98'))
            return [dict(zip(paired.COLUMNS,r)) for r in
                    paired.score(cache,factory,step=step,cases=['both'],rate=rate)]
        samples=[(4,None),(5,None)]
        if corners:
            samples.extend((3,hz) for hz in (7,8,9,10))
        for step,rate in samples:
            for row in compare(generate(prev,step,rate),generate(current,step,rate),25):
                row[2]+=f' at {rate} Hz' if rate else f' every {step}'
                yield row


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slower',action='store_true',help='also test slower updates from the local CAVIAR cache')
    parser.add_argument('--views',action='store_true',help='compare individual and combined reference matches')
    parser.add_argument('--recovery',action='store_true',help='compare standard with optional recovery')
    parser.add_argument('--corners',action='store_true',help='compare 0.9.7 and 0.9.8 with the same recovery setting')
    args=parser.parse_args()
    out=csv.writer(sys.stdout,lineterminator='\n')
    if args.views:
        out.writerow('version case reference other_hits combined_hits other_only combined_only'.split())
        out.writerows(view_disagreements(args.recovery,args.corners))
        sys.exit()
    out.writerow('fps tolerance case marks previous_hits hits gained lost previous_extra extra'.split())
    out.writerows(audit(args.slower,args.recovery,args.corners))
