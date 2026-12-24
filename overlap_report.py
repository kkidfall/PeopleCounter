"""Build a standalone local comparison without video, images, scripts or network calls."""
import csv
from html import escape
from benchmark_videos import BENCH
from overlap_scores import clusters,scores


def main():
    totals=scores()
    if totals['all','split'][1]!=96 or totals['all','gap12'][1]!=96:
        raise ValueError('Run both settings across the full comparison first')
    page=['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Booth crossing comparison</title>
<style>
body{font:16px/1.5 system-ui;color:#16354a;background:#f6f9fa;margin:4vw auto;padding:0 4vw;max-width:860px}
h1,h2{line-height:1.2;letter-spacing:-.03em}h1{font-size:clamp(30px,5vw,44px)}
article{background:white;padding:1em 1.3em;border:1px solid #d5e2e6;border-radius:12px;margin:16px 0}
section{display:grid;grid-template-columns:70px 1fr 65px;align-items:center;gap:10px;margin:6px 0}
i{background:#edf2f5;border-radius:4px}b{display:block;background:#697b95;height:14px;border-radius:4px}
.after{background:#00866d}strong{text-align:right}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:6px;text-align:left;border-bottom:1px solid #d5e2e6}
small{font-weight:700;letter-spacing:.07em;color:#007462}p{max-width:74ch}
</style><small>OFFLINE TEST &nbsp; / &nbsp; ANGLED CAMERA</small>
<h1>When people cross together</h1>
<p>Matched crossings out of visual estimates across 14 CAVIAR recordings.
Before uses crowd mode. After adds a second pass with local contrast enhancement.
A group of 3+ means at least three entries or three exits within 0.8 seconds.
The groups can include unrelated walkers.</p><article>''']
    for title,key,index in [('Groups of 3+','all',5),('Tight trio in ThreePastShop1','ThreePastShop1',5),
                            ('All entries','enter',0),('All exits','leave',0),('All crossings','all',0)]:
        page.append(f'<h2>{title}</h2>')
        for k,label in [('gap12','Before'),('split','After')]:
            n,d=totals[key,k][index:index+2]
            page.append(f'<section>{label}<i><b class="{label.lower()}" style="width:{100*n/d:.2f}%"></b></i><strong>{n}/{d}</strong></section>')
    page.append('</article><h2>Timing sensitivity</h2><table><tr><th>Allowance</th><th>Matched</th><th>Extra</th></tr>')
    for tol in (20,10):
        t=scores(tol)
        before,after=t['all','gap12'],t['all','split']
        page.append(f'<tr><td>±{tol/25} s</td><td>{before[0]} → {after[0]}</td><td>{before[2]} → {after[2]}</td></tr>')
    page.append('</table><h2>Groups of 3+ in detail</h2><p>Seconds from the start of each file. A dash marks a miss at the 0.8-second allowance.</p>')
    events={}
    with (BENCH/'split-events.csv').open() as f:
        for r in csv.DictReader(f):
            if r['visual_frame']:
                events.setdefault((r['clip'],r['start'],r['direction']),{}).setdefault(r['variant'],[]).append(r)
    for (clip,start,direction),rows in events.items():
        group=clusters([int(r['visual_frame']) for r in rows['gap12']])
        if not group:
            continue
        page.append(f'<details open><summary>{escape(clip)} · {escape(direction)}</summary><table><tr><th>Visual estimate</th><th>Before</th><th>After</th></tr>')
        for i in sorted(group):
            a,b=rows['gap12'][i],rows['split'][i]
            page.append('<tr>'+''.join('<td>'+escape(v or '—')+'</td>' for v in [a['visual_seconds'],a['model_seconds'],b['model_seconds']])+'</tr>')
        page.append('</table></details>')
    page.append('<p>Assistant annotations without independent human review. The clips were used in development. Performance at a trade show is unverified. Source footage credit goes to the EC-funded CAVIAR project, IST 2001 37540, CC BY-SA.</p></html>')
    (BENCH/'overlap-report.html').write_text('\n'.join(page),encoding='utf-8')


if __name__=='__main__':
    main()
