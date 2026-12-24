"""Offline CAVIAR evaluation. No camera access, networking or automatic downloads."""
import argparse
import csv
import hashlib
from pathlib import Path

from counter import Zone, Counter, Gate, Polygon, footpoint, configured_counter
import detector

ROOT=Path(__file__).resolve().parent
BENCH=ROOT/'benchmark'
FPS=25
TOL=20
# These four trackers have frozen single and paired CAVIAR event logs.
CAVIAR_MODES = ('classic', 'bytetrack', 'ocsort', 'hybrid')


def annotations(booth=False):
    with (BENCH/('booth.csv' if booth else 'annotations.csv')).open() as file:
        return list(csv.DictReader(file))


def match(ref, actual, tolerance=TOL):
    """Ordered maximum-cardinality one-to-one matching, then minimum timing error."""
    from functools import lru_cache
    @lru_cache(None)
    def best(i,j):
        if i==len(ref) or j==len(actual):
            return ()
        options=[best(i+1,j),best(i,j+1)]
        if abs(ref[i]-actual[j])<=tolerance:
            options.append(((i,j),)+best(i+1,j+1))
        return max(options,key=lambda pairs:(len(pairs),-sum(abs(ref[a]-actual[b]) for a,b in pairs)))
    return best(0,0)


def verify_video(name):
    filename='.local/caviar/'+name+'.mpg'
    path=ROOT/filename
    hashes={s.split()[1]:s.split()[0] for s in (BENCH/'videos.sha256').read_text().splitlines()}
    if hashlib.sha256(path.read_bytes()).hexdigest()!=hashes[filename]:
        raise ValueError(filename)
    return path


def run(row,detect,variant):
    import cv2
    cap=cv2.VideoCapture(str(verify_video(row['clip'])),cv2.CAP_FFMPEG)
    assert cap.get(cv2.CAP_PROP_FPS)==FPS
    c=Counter(Zone(394,75,619,278)) if variant=='baseline' else Counter(Gate((619,278),(394,278)))
    if variant.startswith('booth'):
        c=Counter(Polygon(((197,266),(326,266),(334,326),(189,326))))
    if variant=='booth-inset':
        c=configured_counter(c.zone,True)
    events={'enter':[],'leave':[]}
    frame=0
    while True:
        ok,im=cap.read()
        if not ok:break
        im=cv2.resize(im,(720,540))
        region={'door':(270,56,720,388),'booth-focus':(0,30,435,405)}.get(variant)
        boxes=detector.detect_region(detect,im,region)
        c.update([footpoint(box,.05 if variant=='booth-inset' else 0) for box in boxes])
        for inside,x,y in c.events:
            events['enter' if inside else 'leave'].append(frame)
        frame+=1
    cap.release()
    if frame!=int(row['frames']):
        raise ValueError(f'Incomplete decode: {frame}')
    return events


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--split',choices=['dev','test','validation','all'],default='dev')
    parser.add_argument('--variant',choices=['baseline','door','booth','booth-focus','booth-inset'],required=True)
    args=parser.parse_args()
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Decline telemetry before testing')
    detect=detector.load()
    records=[]
    for row in annotations(args.variant.startswith('booth')):
        if row['split']=='validation' and args.split!='validation':
            continue
        if args.split not in ('all',row['split']):continue
        events=run(row,detect,args.variant)
        print(row['clip'],events,flush=True)
        for direction,actual in events.items():
            ref=list(map(int,row[direction].split()))
            pairs=dict(match(ref,actual))
            def add(a,b,status):
                def seconds(t):
                    return '' if t is None else f'{t/FPS:.2f}'
                records.append([row['split'],row['clip'],direction,a,seconds(a),b,seconds(b),status])
            for i,a in enumerate(ref):
                add(a,actual[pairs[i]] if i in pairs else None,'matched' if i in pairs else 'miss')
            for j,b in enumerate(actual):
                if j not in pairs.values():
                    add(None,b,'extra')
            if not ref and not actual:
                add(None,None,'quiet')
    with (BENCH/f'{args.variant}-{args.split}.csv').open('w',newline='') as output:
        writer=csv.writer(output)
        writer.writerow(['split','clip','direction','visual_frame','visual_seconds','model_frame','model_seconds','result'])
        writer.writerows(records)

if __name__=='__main__':
    main()
