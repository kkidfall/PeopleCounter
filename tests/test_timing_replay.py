import csv
import unittest
from collections import Counter

from benchmark_timing import BENCH, SCENARIOS, delayed, match


class TimingEvidence(unittest.TestCase):
    def test_delay_does_not_loop_or_discard_frames(self):
        self.assertEqual(delayed([['a','b'],['c','d']],(0,2)),
                         [['a','b',[],[]],[[],[],'c','d']])

    def test_identical_baseline_and_delayed_detections(self):
        def read(path):
            with (BENCH/path).open() as f:
                return list(csv.DictReader(f))
        rows=read('timing-99.csv')
        standard=read('map-pairs-98-standard.csv')
        aligned=[r for r in rows if r['case']=='aligned']
        self.assertEqual(aligned,[dict(r,case='aligned') for r in standard if r['case']=='both'])
        totals={}
        for name,(a,b) in SCENARIOS.items():
            runs={}
            for r in rows:
                if r['case']!=name:
                    continue
                k=(r['clip'],r['start'],r['phase'],r['direction'])
                ref,hits,pairs=runs.setdefault(k,([],[],[]))
                if r['visual_frame']:
                    ref.append(int(r['visual_frame']))
                if r['model_frame']:
                    hits.append(int(r['model_frame']))
                if r['result']=='matched':
                    pairs.append((ref[-1],hits[-1]))
            for ref,hits,pairs in runs.values():
                hits.sort()
                self.assertEqual(pairs,[(ref[i],hits[j]) for i,j in match(ref,hits,20)])
            def times(group,key,delta=0):
                return Counter((r['clip'],r['start'],r['phase'],r['direction'],int(r[key])+delta)
                               for r in group if r[key])
            selected=[r for r in rows if r['case']==name]
            self.assertEqual(times(selected,'visual_frame'),times(aligned,'visual_frame'))
            if a==b:
                self.assertEqual(times(selected,'model_frame'),times(aligned,'model_frame',a))
            totals[name]=tuple(sum(r['result']==result for r in selected)
                               for result in ('matched','miss','extra'))
        self.assertEqual(totals,{'aligned':(204,30,43),'front-120':(186,48,38),
            'corridor-120':(183,51,58),'buffer-120':(199,35,48),
            'front-240':(197,37,34),'corridor-240':(179,55,60),'buffer-240':(187,47,60)})
