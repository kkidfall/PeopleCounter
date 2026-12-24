"""Summarize matched direction and time separately from aggregate totals."""
from collections import Counter
import csv
from pathlib import Path

for file in sorted(Path(__file__).parent.glob('*-*.csv')):
    with file.open() as source:
        rows=list(csv.DictReader(source))
    print(file.name)
    for split in ('dev','test','validation','all'):
        data=[r for r in rows if split in ('all',r['split'])]
        if not data: continue
        for direction in ('enter','leave','both'):
            totals=Counter(r['result'] for r in data if direction in ('both',r['direction']))
            tp,fp,fn=[totals[k] for k in ('matched','extra','miss')]
            print(split,direction,'visual',tp+fn,'predicted',tp+fp,'matched',tp,'extra',fp,'missed',fn,
                'P/R/F1',*(round(100*a/b,1) if b else None for a,b in [(tp,tp+fp),(tp,tp+fn),(2*tp,2*tp+fp+fn)]))
