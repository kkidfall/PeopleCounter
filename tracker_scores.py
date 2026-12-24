"""Regenerate the local comparison from timestamped events alone."""
import csv

from benchmark_videos import BENCH
from overlap_scores import scores
from benchmark_videos import CAVIAR_MODES as MODES


def readings(prefix,variant):
    with (BENCH/f'{prefix}-events.csv').open() as f:
        return [(r['clip'],r['start'],r['direction'],r['visual_frame'],r['model_frame'])
                for r in csv.DictReader(f) if r['variant']==variant]


def report():
    methods=[k+suffix for suffix in ('','_heads') for k in MODES]
    lines=['# Same-frame tracking comparison','',
           'A match is a crossing with the correct direction and timing. Grouped columns are subsets of all crossings. The 3+ subset comprises 20 events in three previously inspected clips. These are visual estimates without independent human review.',
           '', 'The classic row is the existing overlap counter. The heads suffix adds projected heads using the previous 0.55 setting. All rows use identical strong person boxes. Only ByteTrack and hybrid can maintain a track from a weak box.',
           '']
    for variant,prior,tag in [('classic','split','split'),('classic_heads','head','combined55')]:
        if readings('tracker',variant)!=readings(prior,tag):
            raise ValueError('Baseline changed for '+variant)
    for tolerance in (20,10):
        summary=scores(tolerance,'tracker')
        lines.extend([f'## Within {tolerance/25:.1f} seconds','',
                      '| Tracker | 3+ | 2+ | Enter | Leave | Matched | Miss | Extra | Precision | Recall | F1 |',
                      '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|'])
        for key in methods:
            m,n,x,p,q,g,h=summary['all',key]
            a,b=summary['enter',key][:2]
            c,d=summary['leave',key][:2]
            if (n,h)!=(96,20):
                raise ValueError('Incomplete replay')
            lines.append(f'| {key} | {g}/{h} | {p}/{q} | {a}/{b} | {c}/{d} | {m}/{n} | {n-m} | {x} | {m/max(m+x,1):.1%} | {m/n:.1%} | {2*m/(n+m+x):.1%} |')
        lines.append('')
        if tolerance==20:
            lines.extend(['### Clustered crossings, three or more','',
                          '| Tracker | ThreePastShop1 | ThreePastShop2 | OneStopMoveEnter1 |',
                          '|---|---:|---:|---:|'])
            for key in methods:
                cells=[key]
                for clip in ('ThreePastShop1','ThreePastShop2','OneStopMoveEnter1'):
                    m,n=summary[clip,key][-2:]
                    cells.append(f'{m}/{n}')
                lines.append('| '+' | '.join(cells)+' |')
            lines.append('')
    lines+=['Both baselines reproduced their previous timestamps. [Event evidence](tracker-events.csv) · [Method](../TRACKING.md)']
    (BENCH/'tracker-results.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('\n'.join(lines))


if __name__=='__main__':
    report()
