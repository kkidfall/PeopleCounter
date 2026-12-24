"""Re-score saved event logs without video, inference or third-party packages."""
import csv
from collections import defaultdict

from benchmark_crowds import grouped
from benchmark_videos import BENCH, match


def summarize(path,splits,tolerance):
    events=defaultdict(lambda:([],[]))
    with path.open() as f:
        for row in csv.DictReader(f):
            if row['split'] not in splits:
                continue
            a,b=events[row['variant'],row['clip'],row['start'],row['direction']]
            if row['visual_frame']:
                a.append(int(row['visual_frame']))
            if row['model_frame']:
                b.append(int(row['model_frame']))
    totals=defaultdict(lambda:[0]*5)
    for (variant,clip,start,direction),(a,b) in events.items():
        pairs=dict(match(a,sorted(b),tolerance))
        group={i for i in range(len(a)) if grouped(a,i)}
        for key in (direction,'both'):
            t=totals[variant,key]
            values=[len(pairs),len(a),len(b)-len(pairs),len(group.intersection(pairs)),len(group)]
            for i,v in enumerate(values):
                t[i]+=v
    return totals


if __name__=='__main__':
    for splits in [('fresh',),('reuse',),('fresh','reuse'),('development',),('test',)]:
        path=BENCH/('crowd-regression.csv' if 'test' in splits else 'crowd-events.csv')
        for tol in (20,10):
            print(*splits,tol,'frames | matched, reference, extra, group matched, group reference')
            for k,v in summarize(path,splits,tol).items():
                print(*k,*v)
