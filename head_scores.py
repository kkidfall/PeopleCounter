"""Build a reviewable report and test event fusion without rerunning inference."""
import csv
from collections import defaultdict

from benchmark_crowds import write_events
from benchmark_overlap import cases
from benchmark_videos import BENCH,match
from overlap_scores import scores

VARIANTS={'split':'Current overlap mode','heads':'Only heads','combined':'Body plus unmatched heads',
          'paired':'Body plus nearby unmatched heads','heads55':'Only heads at 0.55',
          'combined55':'Body plus unmatched heads at 0.55','paired55':'Body plus nearby heads at 0.55',
          'late':'Independent counters merged by time','late55':'Independent counters merged at 0.55'}


def merge_events(body,head):
    # Compare sorted events within a direction without consulting annotations.
    used={j for _,j in match(body,head,20)}
    return sorted(body+[n for j,n in enumerate(head) if j not in used])


def rescore():
    data=defaultdict(list)
    with (BENCH/'head-events.csv').open() as f:
        for r in csv.DictReader(f):
            li=data[r['clip'],int(r['start']),r['variant'],r['direction']]
            if r['model_frame']:
                li.append(int(r['model_frame']))
    records=[]
    for row in cases():
        def events(k,d):
            key=(row['clip'],int(row['start']),k,d)
            if key not in data:
                raise ValueError('Missing results for '+str(key))
            return sorted(data[key])
        for suffix in ('','55'):
            merged={d:merge_events(events('split',d),events('heads'+suffix,d)) for d in ('enter','leave')}
            records.append((row,'late'+suffix,merged))
    with (BENCH/'head-merged-events.csv').open('w',newline='') as out:
        writer=csv.writer(out)
        writer.writerow('split clip start variant direction grouped visual_frame visual_seconds model_frame model_seconds result'.split())
        for r,k,e in records:
            write_events(writer,r,k,e)


def main():
    rescore()
    lines=['# Same footage with a head detector','',
           'Fourteen CAVIAR recordings, 9,541 frames, 96 visually estimated crossings. See [method and limitations](HEADS.md).',
           '', 'The 3+ column is a subset of the 2+ column. Extra predictions are reported over all crossings. F1 accounts for extra and missed events.']
    for tol in (20,10):
        totals={**scores(tol,'head'),**scores(tol,'head-merged')}
        lines+=['',f'## Within {tol/25:.1f} seconds','',
                '| Method | 3+ | 2+ | Entries | Exits | All | Extra | F1 |',
                '|---|---:|---:|---:|---:|---:|---:|---:|']
        for k,label in VARIANTS.items():
            m,n,x,p,q,g,h=totals['all',k]
            a,b=totals['enter',k][:2]
            c,d=totals['leave',k][:2]
            if (n,h)!=(96,20):
                raise ValueError('Unexpected totals')
            lines.append(f'| {label} | {g}/{h} | {p}/{q} | {a}/{b} | {c}/{d} | {m}/{n} | {x} | {200*m/(n+m+x):.1f}% |')
        if tol==20:
            lines+=['','### Groups of three or more by clip','','| Method | ThreePastShop1 | ThreePastShop2 | OneStopMoveEnter1 |','|---|---:|---:|---:|']
            for k,label in VARIANTS.items():
                cells=[label]
                for clip in ['ThreePastShop1','ThreePastShop2','OneStopMoveEnter1']:
                    m,n=totals[clip,k][-2:]
                    cells.append(f'{m}/{n}')
                lines.append('| '+' | '.join(cells)+' |')
    print('\n'.join(lines))
    (BENCH/'head-results.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
