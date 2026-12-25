"""Offline 0.9.9 vs 0.9.10 audit from the same two public detector caches."""
import argparse
import csv
from functools import partial
from hashlib import sha256
import json

import benchmark_floor as floor
import benchmark_map_pairs as pairs
import benchmark_map_audit as audit
import benchmark_timing as timing
from benchmark_videos import BENCH
from visits import Visits

DIGESTS = {
    pairs.CACHE: '34a1a8603f9af74c5e24924c287ed1035207c9c183e51242c89bd2df0229fc8b',
    floor.CACHE: 'b92712957172f8c24b3d86b1481de407bf011ded676404758317583018f57838',
}
AUDIT = 'mode fps tolerance case marks before after gained lost extras_before extras_after'.split()


def excon(factory):
    windows, refs = floor.ex.inputs()
    cache = json.loads(floor.CACHE.read_text())
    for w in windows:
        zone = w['name']
        for case in floor.SCENARIOS:
            for phase in range(floor.STEP):
                runs = floor.replay(w,cache[zone],case,phase,factory,calibrated=True)
                for direction in floor.ex.DIRECTIONS:
                    ref = [int(r['frame']) for r in refs if r['zone']==zone and r['direction']==direction]
                    for a,b,status in floor.ex.compare(ref,runs[direction],24):
                        yield [zone,case,phase,direction,a,floor.ex.seconds(a),b,floor.ex.seconds(b),status]


def table(columns,rows):
    return [dict(zip(columns,('' if x is None else str(x) for x in row),strict=True)) for row in rows]


def save(path,rows):
    with (BENCH/path).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def summarize(mode,before,after,fps,suffix=''):
    for row in audit.compare(before,after,fps):
        row[2]+=suffix
        print(mode,*row,flush=True)
        yield dict(zip(AUDIT,[mode,*row],strict=True))


def replay(mode,cache,stress,isolate=False):
    tracker = Visits if mode=='standard' else pairs.RecoveryReplay
    suffix = '-standard' if mode=='standard' else ''
    left,right=partial(tracker,crowd=False),partial(tracker,crowd=True,timed=False)
    jobs=[
        ('map-pairs',25,pairs.COLUMNS,lambda factory:pairs.score(cache,factory)),
        ('excon/floor',30,'zone case phase direction visual_frame visual_seconds model_frame model_seconds result'.split(),excon)]
    for prefix,fps,columns,run in jobs:
        if isolate:
            # Switch off only the last repeat check. All other 0.9.10
            # association, timing and boundary rules stay enabled.
            from unittest.mock import patch
            with patch('visits.echo', new=lambda *args: False):
                unfiltered=table(columns,run(right))
            filtered=table(columns,run(right))
            if filtered!=audit.read(f'{prefix}-910{suffix}.csv'):
                raise ValueError(f'0.9.10 tracker changed for {prefix} {mode}')
            yield from summarize(mode,unfiltered,filtered,fps)
            continue
        baseline=table(columns,run(left))
        if baseline!=audit.read(f'{prefix}-98{suffix}.csv'):
            raise ValueError(f'0.9.9 baseline changed for {prefix} {mode}')
        current=table(columns,run(right))
        save(f'{prefix}-910{suffix}.csv',current)
        yield from summarize(mode,baseline,current,fps)
    if mode=='recovery' and not isolate:
        (BENCH/'excon/floor-910-review.html').write_text(floor.review('910'),encoding='utf-8')
    if stress:
        for step,hz in [(5,None),(4,None),(3,7),(3,8),(3,9),(3,10)]:
            def generate(factory):
                return table(pairs.COLUMNS,pairs.score(cache,factory,step=step,cases=['both'],rate=hz))
            yield from summarize(mode,generate(left),generate(right),25,f' at {hz or 25/step} Hz')
        if mode=='standard':
            baseline=table(pairs.COLUMNS,timing.records(cache,left))
            if baseline!=audit.read('timing-99.csv'):
                raise ValueError('Original timing log changed')
            current=table(pairs.COLUMNS,timing.records(cache,right))
            save('timing-910.csv',current)
            yield from summarize(mode,baseline,current,25,' timing')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['standard','recovery'])
    options=parser.add_mutually_exclusive_group()
    options.add_argument('--isolate-duplicates',action='store_true',help='compare 0.9.10 with repeat check off and on')
    options.add_argument('--stress',action='store_true',help='additional sample rates and injected delays')
    args=parser.parse_args()
    for path,digest in DIGESTS.items():
        if sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('Unexpected detector cache '+path.name)
    rows=list(replay(args.mode,json.loads(pairs.CACHE.read_text()),args.stress,args.isolate_duplicates))
    if args.isolate_duplicates:
        save('groups-duplicates-'+args.mode+'.csv',rows)
    if args.stress:
        save('groups-audit-'+args.mode+'.csv',rows)
