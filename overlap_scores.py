"""Rescore crossing events, including the three-or-more temporal subset."""
import csv
from collections import defaultdict
from benchmark_videos import BENCH,match


def clusters(frames,size=3,span=20):
    """Every index belonging to a window of at least size same-direction events."""
    return {i for j in range(len(frames)-size+1)
            if frames[j+size-1]-frames[j]<=span for i in range(j,j+size)}


def scores(tolerance=20,prefix="split"):
    events=defaultdict(lambda:([],[]))
    with (BENCH/f'{prefix}-events.csv').open() as f:
        for row in csv.DictReader(f):
            ref,actual=events[row['variant'],row['split'],row['clip'],row['start'],row['direction']]
            if row['visual_frame']:
                ref.append(int(row['visual_frame']))
            if row['model_frame']:
                actual.append(int(row['model_frame']))
    totals=defaultdict(lambda:[0]*7)
    for (variant,split,clip,start,direction),(ref,actual) in events.items():
        paired=dict(match(ref,sorted(actual),tolerance))
        values=[len(paired),len(ref),len(actual)-len(paired)]
        for size in (2,3):
            group=clusters(ref,size)
            values.extend([len(group.intersection(paired)),len(group)])
        sample='windows' if split in ('fresh','reuse') else split
        for key in {'all',sample,clip,direction}:
            t=totals[key,variant]
            for i,n in enumerate(values):
                t[i]+=n
    return totals


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--trials',action='store_true')
    prefix='overlap' if parser.parse_args().trials else 'split'
    for tol in (20,10):
        print('Tolerance',tol,'| matched reference extra 2+matched 2+ref 3+matched 3+ref')
        for k,t in sorted(scores(tol,prefix).items()):
            print(*k,*t)
