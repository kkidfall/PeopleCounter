"""Local comparison report. No video or external dependencies needed for rescoring."""
import argparse
import csv
from html import escape
import subprocess
import sys

from benchmark_videos import BENCH,ROOT
from overlap_scores import scores
from tracker_scores import report
from benchmark_videos import CAVIAR_MODES as MODES

SETS={'pair':('Crowded windows',24),'remaining':('Other shared footage',22),'check':('Five additional pairs',32)}
VIEWS={'front':'Front only','corridor':'Corridor only','both':'Union','boundary':'Union at boundary','assist':'Group assistance'}


def collect(tol):
    parts={}
    for name,(_,expected) in SETS.items():
        s=scores(tol,name)
        for tracker in MODES:
            for v in VIEWS:
                if s['all',tracker+'_'+v][1]!=expected:
                    raise ValueError('Incomplete '+name)
        parts[name]=s
    return parts


def total(parts,key,case='all'):
    return [sum(col) for col in zip(*(p[case,key] for p in parts.values()))]


def ratio(a,b):
    return f'{a}/{b}' if b else '—'


def table(rows):
    output=['<div class="scroll"><table><thead><tr><th>Method</th><th>Matched</th><th>3+</th><th>In</th><th>Out</th><th>Misses</th><th>Extras</th><th>Precision</th><th>Recall</th><th>F1</th></tr></thead><tbody>']
    for label,key,p in rows:
        m,n,x,_,_,g,h=total(p,key)
        a,b=total(p,key,'enter')[:2]
        c,d=total(p,key,'leave')[:2]
        cells=[label,ratio(m,n),ratio(g,h),ratio(a,b),ratio(c,d),n-m,x,
               f'{m/max(1,m+x):.1%}',f'{m/n:.1%}',f'{2*m/(m+n+x):.1%}']
        output.append('<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in cells)+'</tr>')
    return ''.join(output)+'</tbody></table></div>'



def event_rows(prefix,variant):
    with (BENCH/f'{prefix}-events.csv').open() as source:
        return sorted((r['clip'],r['start'],r['direction'],r['visual_frame'],
                       r['model_frame'],r['result']) for r in csv.DictReader(source)
                      if r['variant']==variant)


def guard_scores(tol):
    parts={}
    for name,(_,expected) in SETS.items():
        prefix='guard-'+name
        s=scores(tol,prefix)
        for variant in ('classic_assist','classic_guarded','classic_assist_echo','classic_guarded_echo'):
            if s['all',variant][1]!=expected:
                raise ValueError('Incomplete replay for '+prefix+' '+variant)
        parts[name]=s
    return parts


def check_replay():
    for name in SETS:
        prefix='guard-'+name
        for variant in ('classic_front','classic_corridor','classic_assist'):
            if event_rows(name,variant)!=event_rows(prefix,variant):
                raise ValueError('Replay differs from baseline at '+name+' '+variant)
        def references(key):
            return [r[:4] for r in event_rows(prefix,key) if r[3]]
        for variant in ('classic_guarded','classic_assist_echo','classic_guarded_echo'):
            if references(variant)!=references('classic_assist'):
                raise ValueError('Annotations changed for '+variant)


def guarded_report():
    check_replay()
    before='classic_assist'
    after='classic_guarded'
    def rows(data,suffix=''):
        return [('Before · Assist',before+suffix,data),('After · Guarded',after+suffix,data)]
    parts=guard_scores(20)
    out=['''<article class="lead"><small>BEFORE AND AFTER &nbsp; / &nbsp; CLASSIC TRACKER</small>
<h2>Can two cameras reach 95%?</h2>
<p>Each match needs the right direction and a unique reference crossing within ±0.8 seconds. Precision measures how many reported crossings matched. Recall measures how many reference crossings were found. F1 balances both.</p>''']
    def metrics(key):
        m,n,x=total(parts,key)[:3]
        return m/(m+x),m/n,2*m/(m+n+x)
    for label,old,new in zip(('Precision','Recall','F1'),metrics(before),metrics(after)):
        out.append(f'<section>{label}<i class="score"><b style="width:{100*new}%"></b><u style="left:{100*old}%"></u></i><strong>{old:.1%} → {new:.1%}</strong></section>')
    old=total(parts,before)
    new=total(parts,after)
    out.extend(['<p class="key">Green shows the new score. The dark tick marks the old score and the dashed line marks 95%.</p>',
                f'<p><b>{new[0]} of {new[1]} matched</b>, up from {old[0]}. Unmatched predictions moved from {old[2]} to {new[2]}. Each run emitted {new[0]+new[2]} predictions.</p>' if new[0]+new[2]==old[0]+old[2] else '',
                table(rows(parts)),
                '''<p>All 20 crossings in the 3+ column come from the development recordings. An extra prediction can be a duplicate, a timing mismatch, an annotation error or a false crossing. These recordings have no independently verified person IDs.</p>
<details><summary>Stricter timing · ±0.4 seconds</summary>''',
                table(rows(guard_scores(10))),'</details></article>',
                '<article><h2>Where did the counts change?</h2>',
                '<p>The first two sets informed the initial rule. The final version also uses findings from the last five pairs. All results are development results. The reference events are assistant visual estimates without independent human review.</p>'])
    for name,(label,n) in SETS.items():
        out.append(f'<h3>{label} · {n} crossings</h3>')
        variants=rows({name:parts[name]})
        if name=='check':
            variants.insert(1,('First check · Guarded',after,{name:scores(20,'initial-guard-check')}))
            out.append('<p>The <a href="initial-guard-check-events.csv">first check</a> preceded fixes to event grouping and repeat handling. The final row reruns the same recordings.</p>')
        out.append(table(variants))
        out.append(f'<a href="guard-{name}-events.csv">Time-stamped results</a> · <a href="guard-{name}-audit.csv">Pair summaries</a>')
    copies=sum(bool(r[4]) for name in SETS for r in event_rows('guard-'+name,'classic_corridor'))
    def impact(key):
        normal=total(parts,key)
        repeated=total(parts,key+'_echo')
        change=(repeated[0]+repeated[2])-(normal[0]+normal[2])
        return f'{change:+d}' if change else '0'
    same=all(event_rows('guard-'+name,after)==event_rows('guard-'+name,after+'_echo') for name in SETS)
    timing='All guarded crossing timestamps stayed the same.' if same else 'Some guarded event timestamps changed.'
    out.extend(['''</article><article><h2>Controlled duplicate test</h2>
<p>A separate simulation repeats each second-camera observation three frames later at the same position. The original detections come from the same videos. The artificial copies test resistance to repeated events, and are excluded from the scores above.</p>''',
                f'<p>With {copies} injected repeats, the change in reported crossings was {impact(before)} before and {impact(after)} after. {timing}</p>',
                table(rows(parts,'_echo')),
                '<p><a href="GUARDED.md">Method, limitations and replay commands</a></p></article>'])
    return '\n'.join(out)


def html():
    parts=collect(20)
    page=['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Booth accuracy · Offline comparison</title>
<style>
body{background:#f2f6f5;color:#16343b;font:16px/1.5 system-ui;margin:4vw auto;max-width:1100px;padding:0 3vw}
h1,h2{line-height:1.15;letter-spacing:-.035em}h1{font-size:clamp(31px,5vw,50px)}
p{max-width:78ch}article{background:white;padding:18px;border-radius:16px;margin:20px 0;border:1px solid #d8e4e2}
section{display:grid;grid-template-columns:minmax(7em,24%) 1fr 64px;align-items:center;gap:12px;margin:12px 0}
i{display:flex;background:#e3e9e9;border-radius:4px;height:18px}
i b{background:#067666}em{background:#d37d28}strong{text-align:right}small{color:#15685b;font-weight:700;letter-spacing:.07em}
.scroll{overflow:auto}table{border-collapse:collapse;white-space:nowrap;width:100%;font-variant-numeric:tabular-nums}
td,th{padding:8px;font-size:14px;border-bottom:1px solid #e0eae8;text-align:right}td:first-child,th:first-child{text-align:left}
th{background:#eaf3f0}summary{cursor:pointer;padding:10px 0;font-weight:600}
a{color:#085d57}details{margin:10px 0}footer{font-size:14px;color:#415d63}
.lead section{grid-template-columns:5em 1fr 8em;font-variant-numeric:tabular-nums}
.score{position:relative;height:16px}.score:after,.score u{position:absolute;top:-4px;height:24px}
.score:after{content:"";left:95%;border-left:2px dashed #c46c14}.score u{width:3px;background:#15222f;outline:1px solid white}
.key{font-size:14px;color:#415d63}.lead{border-top:5px solid #067666}
@media(max-width:600px){.lead section{font-size:13px;gap:6px}.lead{padding:12px}}
</style><small>LOCAL REPLAY &nbsp; / &nbsp; CAVIAR</small>
<h1>Counting a booth from two angles</h1>
<p>Eight pairs of cameras, 78 visually estimated crossings. The front camera looks across the walkway. The corridor camera looks along it. The same floor area is approximated in both views.</p>
''',guarded_report(),'''<article><h2>Earlier comparison methods</h2>
<p>Green shows matches and orange shows extra predictions. Labels give matched + extra. The longest bar can include many mistakes.</p>''']
    peak=max(sum(total(parts,'classic_'+v)[::2][:2]) for v in VIEWS)
    for v,label in VIEWS.items():
        m,n,x=total(parts,'classic_'+v)[:3]
        page.append(f'<section>{label}<i><b style="width:{100*m/peak}%"></b><em style="width:{100*x/peak}%"></em></i><strong>{m} + {x}</strong></section>')
    page.append(table([(label,'classic_'+v,parts) for v,label in VIEWS.items()]))
    page.append('''<p>The 3+ column includes crossings in same-direction bursts of at least three within 0.8 seconds. All 20 of them come from the three development scenes. Extra predictions are counted across the full sample.</p></article>
<article><h2>How well did this transfer?</h2>
<p>The assistance rule was designed after reviewing the first three pairs. The last five pairs were checked separately after fixing the rule. Their front views had been used previously.</p>''')
    for name,(label,expected) in SETS.items():
        page.append(f'<h3>{label} · {expected} crossings</h3>')
        page.append(table([(VIEWS[v],'classic_'+v,{name:parts[name]}) for v in ('front','corridor','assist')]))
        page.append(f'<a href="{name}-events.csv">Crossing times</a> · <a href="{name}-audit.csv">Agreement details</a>')
    page.append('</article><article><h2>Tracker comparisons</h2>')
    for tol in (20,10):
        p=collect(tol)
        page.append(f'<details><summary>Two views · ±{tol/25} seconds</summary>')
        for mode in MODES:
            page.append('<h3>'+mode+'</h3>'+table([(label,mode+'_'+v,p) for v,label in VIEWS.items()]))
        page.append('</details>')
        t={'single':scores(tol,'tracker')}
        page.append(f'<details><summary>Single view · 96 crossings · ±{tol/25} seconds</summary>')
        page.append(table([(k+suffix,k+suffix,t) for suffix in ('','_heads') for k in MODES]))
        page.append('</details>')
    page.append('''<p>Single-view trials use a different set of windows. Head rows use an approximate floor projection specific to this test. Each match requires the same direction, one reference event and one prediction.</p>
<a href="tracker-events.csv">Single-view timestamps</a></article>
<footer>EC-funded CAVIAR project, IST 2001 37540, CC BY-SA. Assistant visual annotations without independent human review. These are shopping-centre recordings and the floor geometry is estimated. No trade show accuracy guarantee.</footer></html>''')
    (BENCH/'comparison.html').write_text('\n'.join(page),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--replay',action='store_true',help='Replay single-camera, paired and guarded comparisons before reporting')
    parser.add_argument('--replay-guarded',action='store_true',help='Replay the three paired sets with duplicate checks')
    options=parser.parse_args()
    if options.replay:
        for args in (['benchmark_trackers.py'],['benchmark_pairs.py'],['benchmark_pairs.py','--remaining'],['benchmark_pairs.py','--check']):
            subprocess.run([sys.executable,'-B',*args],check=True,cwd=ROOT)
    if options.replay or options.replay_guarded:
        for args in ([],['--remaining'],['--check']):
            subprocess.run([sys.executable,'-B','benchmark_pairs.py','--guarded',*args],check=True,cwd=ROOT)
    report()
    html()


if __name__=='__main__':
    main()
