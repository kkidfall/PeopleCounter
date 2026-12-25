"""Replay the same EXCON people detections through the floor counter.

These are single-view recordings. Extra views are controlled copies with
known alignment errors, latency and missing samples. No real calibration.
"""
from collections import Counter
import argparse
import csv
from pathlib import Path
import sys
import json
import benchmark_excon as ex
from counter import Polygon
from health import foot_samples
from visits import Visits

STEP=4  # 7.5 map updates per second at 30 fps
CM=2    # illustrative scale for this development replay
SCENARIOS=('single','identical','staggered','partial')
ROOT=Path(__file__).resolve().parent
CACHE=ROOT/'.local/floor-94.json'


def detect():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    import detector
    ex.verify(media=True)
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Expected disabled telemetry')
    model=detector.load()
    frames={}
    for w in ex.inputs()[0]:
        rows=[]
        for n,image in ex.aligned(w):
            boxes,_=detector.analyse(model,image,image,'standard',tuple(w['region']),True,'steady')
            feet=foot_samples(image,boxes,'')
            rows.append([n,[(x,y) for x,y,_ in feet]])
        frames[w['name']]=rows
        print(w['name'],len(rows),'frames',flush=True)
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Unexpected telemetry status')
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(frames))


def sample(frames,i,case):
    # Reuse one set of measurements. Even in the identical case the same
    # person must never contribute three crossings merely because of overlap.
    def view(k,dx=0,dy=0,side=0):
        if k<0:
            return []
        return [((x*CM+dx,y*CM+dy),False) for x,y in frames[k][1]
                if not side or (side<0 and x<600) or (side>0 and x>500)]
    if case=='single':
        return {1:view(i)}
    if case=='identical':
        return {1:view(i),2:view(i),3:view(i)}
    if case=='staggered':
        return {1:view(i),2:view(i-2,-9,8),3:view(i-4,9,-8)}
    if case=='partial':
        return {1:view(i,side=-1),2:view(i-2,-9,8,1),3:view(i-4,9,-8) if i%60>=16 else []}
    raise ValueError(case)


def replay(w,frames,case,phase,factory=Visits,calibrated=False):
    polygon=Polygon(tuple((x*CM,y*CM) for x,y in w['polygon']),8)
    tracker=factory([960*CM,540*CM],polygon,[])
    if calibrated:
        def visible(camera,p):
            x,y=p[0]/CM,p[1]/CM
            if case=='partial' and (camera==1 and x>=600 or camera==2 and x<=500):
                return False
            return 0<=x<960 and 0<=y<540
        tracker.visible=visible
    hits={'enter':[],'leave':[]}
    for i in range(phase,len(frames),STEP):
        n=frames[i][0]
        tracker.update(n/ex.FPS,sample(frames,i,case))
        for stamp,inside in tracker.crossings:
            hits['enter' if inside else 'leave'].append(round(stamp*ex.FPS))
    return {d:sorted(values) for d,values in hits.items()}


def score(label,factory=Visits):
    from functools import partial
    if label in ('97','98'):
        from benchmark_map_pairs import RecoveryReplay
        factory=partial(RecoveryReplay,crowd=False,guard=label=='98')
    elif factory is Visits:
        factory=partial(Visits,crowd=False,refine=label in ('96','98-standard'),guard=label=='98-standard')
    windows,refs=ex.inputs()
    frames=json.loads(CACHE.read_text())
    summary=Counter()
    with (ROOT/'benchmark/excon'/('floor-'+label+'.csv')).open('w',newline='') as f:
        log=csv.writer(f,lineterminator='\n')
        log.writerow('zone case phase direction visual_frame visual_seconds model_frame model_seconds result'.split())
        def seconds(n):
            return '' if n is None else f'{n/ex.FPS:.3f}'
        for w in windows:
            zone=w['name']
            assert [r[0] for r in frames[zone]]==list(range(w['start'],w['stop']))
            for case in SCENARIOS:
                for phase in range(STEP):
                    actual=replay(w,frames[zone],case,phase,factory,calibrated=label in ('95','96','97','98','98-standard'))
                    for direction in ex.DIRECTIONS:
                        ref=[int(r['frame']) for r in refs if r['zone']==zone and r['direction']==direction]
                        for a,b,status in ex.compare(ref,actual[direction],24):
                            log.writerow([zone,case,phase,direction,a,seconds(a),b,seconds(b),status])
                            for key in [case,case+'/'+zone]:
                                summary[key,status]+=1
    for case in SCENARIOS:
        for key in [case,*(case+'/'+w['name'] for w in windows)]:
            hit,miss,extra=(summary[key,s] for s in ['matched','miss','extra'])
            print(key,hit,miss,extra,round(200*hit/(2*hit+miss+extra),1))


def review(current=False):
    # Re-score the recorded frames for both tolerances, independently of the
    # detector cache. Never allow a mark to match across sampling phases.
    windows,refs=ex.inputs()
    results={}
    labels=('911','912') if current=='912' else ('910','911') if current=='911' else ('98','910') if current=='910' else ('97','98') if current=='98' else ('96','97') if current=='97' else ('95','96') if current=='96' else ('94','95') if current else ('93','94')
    for key,label in zip(('before','after'),labels):
        with (ex.BENCH/f'floor-{label}.csv').open() as f:
            rows=list(csv.DictReader(f))
        scores={str(t/ex.FPS):[] for t in ex.TOLERANCES}
        seen=0
        for w in windows:
            z=w['name']
            for case in SCENARIOS:
                for phase in range(STEP):
                    for d in ex.DIRECTIONS:
                        group=[r for r in rows if (r['case'],r['zone'],r['phase'],r['direction'])
                               ==(case,z,str(phase),d)]
                        seen+=len(group)
                        ref=[int(r['frame']) for r in refs if r['zone']==z and r['direction']==d]
                        hits=[int(r['model_frame']) for r in group if r['model_frame']]
                        if any(n not in range(w['start']+phase,w['stop'],STEP) for n in hits):
                            raise ValueError('Unexpected model frame')
                        for tol in ex.TOLERANCES:
                            events=list(ex.compare(ref,hits,tol))
                            if tol==24:
                                logged=[(int(r['visual_frame']) if r['visual_frame'] else None,
                                         int(r['model_frame']) if r['model_frame'] else None,
                                         r['result']) for r in group]
                                if events!=logged:
                                    raise ValueError('Crossing log disagrees with visual marks')
                            scores[str(tol/ex.FPS)].extend([z,case,d,a,b,s,phase] for a,b,s in events)
        if seen!=len(rows):
            raise ValueError('Unexpected case or phase')
        results[key]=scores
    html=ex.report(windows,refs,results,floor=labels[1] if current else True)
    if current in ('911','912'):
        old,new=labels
        html=html.replace("const versions = data.floor", f"const versions = data.floor==='{new}'?['{old}','{new}']:data.floor")
        html=html.replace("key=>'0.9.'+key[1]", "key=>'0.9.'+key.slice(1)")
        names=f"before:'Recovery on · 0.9.{old[1:]}',after:'Recovery on · 0.9.{new[1:]}'"
        html=html.replace("const trackers = data.floor",f"const trackers = data.floor==='{new}'?{{{names}}}:data.floor")
        report='sync' if current=='911' else 'spatial'
        html=html.replace("'../CORNERS.md'",f"'../{report.upper()}.md'").replace("links.push([data.floor==='98'",f"links.push([data.floor==='{new}'")
        html=html.replace("No independent human tally is available.", "Times show estimated crossings. A confirmed count can appear later. No independent human tally is available.")
        html=html.replace("  for (const [file,label] of links)", f"  links.push(['../{report}-clock-recovery.csv','Confirmation times']);\n  for (const [file,label] of links)")
    if current=='910':
        # Preserve earlier reports byte for byte with their original template.
        html=html.replace("const versions = data.floor", "const versions = data.floor==='910'?['98','910']:data.floor")
        html=html.replace("key=>'0.9.'+key[1]", "key=>key==='98'?'0.9.9':'0.9.10'")
        html=html.replace("const trackers = data.floor", "const trackers = data.floor==='910'?{before:'Recovery on · 0.9.9',after:'Recovery on · 0.9.10'}:data.floor")
        html=html.replace("'../CORNERS.md'","'../GROUPS.md'").replace("links.push([data.floor==='98'", "links.push([data.floor==='910'")
    return html


def reports():
    for current,name in [(False,'floor-review.html'),(True,'floor-95-review.html'),('96','floor-96-review.html'),('97','floor-97-review.html'),('98','floor-98-review.html')]:
        (ex.BENCH/name).write_text(review(current),encoding='utf-8')


def previous():
    # Only compare against the reviewed local 0.9.3 implementation.
    import hashlib
    from types import ModuleType
    path=ROOT/'dist/0.9.3/People Counter.app/Contents/Resources/app/visits.py'
    code=path.read_bytes()
    if hashlib.sha256(code).hexdigest()!='f56bc4d37c8e8a620a09684fae33b43c7d79cd4e1e8ee3202e92dfa103214755':
        raise RuntimeError('Unexpected 0.9.3 tracker')
    old=ModuleType('visits93')
    sys.modules[old.__name__]=old
    exec(compile(code,str(path),'exec'),old.__dict__)
    return old.Visits


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay',action='store_true',help='reuse locally cached foot positions')
    parser.add_argument('--previous',action='store_true',help='also score the local 0.9.3 package')
    parser.add_argument('--report',action='store_true',help='rebuild only the review from the two CSV files')
    args=parser.parse_args()
    if args.report:
        reports()
        sys.exit()
    if not args.replay:
        detect()
    if args.previous:
        score('93',previous())
    score('94')
    score('95')
    score('96')
    score('97')
    score('98-standard')
    score('98')
    reports()
