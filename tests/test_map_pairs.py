"""Check the map event logs without loading any video or ML runtime."""
from collections import Counter, defaultdict
import csv
import unittest

from benchmark_map_pairs import BENCH, CASES, STEP, clusters, match, seconds, windows


class PairEvidence(unittest.TestCase):
    def test_no_lost_reference_marks_in_both_main_replays(self):
        from benchmark_map_audit import audit
        rows=list(audit())
        with (BENCH/'overlap-audit.csv').open() as f:
            output=list(csv.reader(f))[1:]
        self.assertEqual([list(map(str,r)) for r in rows],output[:len(rows)])
        self.assertEqual(len(rows),14)
        for row in rows:
            self.assertEqual(row[7],0,row)
        self.assertEqual([r[6] for r in rows if r[1]==.8 and r[2] in ('both','staggered','partial')],[6,6,4])

    def test_single_view_losses_are_visible_separately(self):
        from benchmark_map_audit import view_disagreements
        rows=list(view_disagreements())
        with (BENCH/'overlap-views.csv').open() as f:
            self.assertEqual(list(csv.reader(f))[1:],[list(map(str,r)) for r in rows])
        self.assertEqual([r[-2] for r in rows if r[2]=='either'],[25,19])
        self.assertEqual([r[-2] for r in rows if r[2]=='both individually'],[9,9])

    def test_recovery_never_loses_a_mark_or_adds_an_extra_in_replay(self):
        from benchmark_map_audit import audit,view_disagreements
        rows=list(audit(recovery=True))
        with (BENCH/'recovery-audit.csv').open() as f:
            output=list(csv.reader(f))[1:]
        self.assertEqual([list(map(str,r)) for r in rows],output[:len(rows)])
        self.assertEqual(len(output),18)
        for row in output:
            self.assertEqual(row[7],'0',row)
            self.assertEqual(row[8],row[9],row)
        self.assertEqual([r[6] for r in rows if r[1]==.8 and r[2] in ('both','staggered','partial')],[5,1,0])
        with (BENCH/'recovery-views.csv').open() as f:
            self.assertEqual(list(csv.reader(f))[1:],[list(map(str,r)) for r in view_disagreements(True)])

    def test_corners_keep_previous_marks_at_both_tolerances(self):
        from benchmark_map_audit import audit
        for enabled,label in ((False,'off'),(True,'on')):
            rows=list(audit(recovery=enabled,corners=True))
            with (BENCH/f'corner-audit-{label}.csv').open() as f:
                output=list(csv.reader(f))[1:]
            self.assertEqual(len(rows),14)
            self.assertEqual(len(output),26)
            self.assertEqual([list(map(str,r)) for r in rows],output[:len(rows)])
            self.assertTrue(all(r[7]=='0' for r in output))
            self.assertEqual([r[6] for r in rows if r[1]==.8 and r[2]=='both'],[5])
            self.assertEqual([r[2] for r in output if r[1]=='0.8' and int(r[9])>int(r[8])],
                             ['both at 8 Hz','both at 9 Hz','both at 10 Hz'])

    def test_every_timestamp_and_direction(self):
        segments=list(windows())
        self.assertEqual((len(segments),sum(b-a for r,a,b,lag in segments)),(15,5744))
        for name,score in [('map-pairs-94.csv',(195,39,60,51)),('map-pairs.csv',(193,41,47,52)),
                           ('map-pairs-96.csv',(199,35,44,53)),('map-pairs-97.csv',(204,30,44,53)),
                           ('map-pairs-98-standard.csv',(204,30,43,57)),('map-pairs-98.csv',(209,25,43,57)),
                           ('map-pairs-910-standard.csv',(206,28,38,59)),('map-pairs-910.csv',(211,23,38,59)),
                           ('map-pairs-911-standard.csv',(206,28,36,59)),('map-pairs-911.csv',(211,23,36,59)),
                           ('map-pairs-912-standard.csv',(206,28,29,59)),('map-pairs-912.csv',(211,23,29,59))]:
            rows=defaultdict(list)
            totals=Counter()
            with (BENCH/name).open() as f:
                for row in csv.DictReader(f):
                    rows[row['clip'],int(row['start']),row['case'],int(row['phase']),row['direction']].append(row)
            for r,a,b,lag in segments:
                for case in CASES:
                    for phase in range(STEP):
                        for d in ('enter','leave'):
                            marks=[int(n) for n in r[d].split() if a<=int(n)<b]
                            lines=rows.pop((r['clip'],a,case,phase,d),[])
                            detected=sorted(int(x['model_frame']) for x in lines if x['model_frame'])
                            self.assertTrue(all(n in range(a+phase,b,STEP) for n in detected))
                            pairs=dict(match(marks,detected,20))
                            group=clusters(marks)
                            expected=[]
                            for j,n in enumerate(marks):
                                k=pairs.get(j)
                                expected.append((n,detected[k] if k is not None else None,
                                                 'matched' if k is not None else 'miss',str(int(j in group))))
                            expected.extend((None,n,'extra','') for k,n in enumerate(detected) if k not in pairs.values())
                            self.assertEqual(len(lines),len(expected))
                            for x,(ref,hit,label,member) in zip(lines,expected):
                                self.assertEqual((int(x['lag']),int(x['end'])),(lag,b))
                                for k,n in [('visual',ref),('model',hit)]:
                                    self.assertEqual(x[k+'_time'],seconds(n))
                                    self.assertEqual(x[k+'_frame'],str(n) if n is not None else '')
                                self.assertEqual((x['result'],x['group3']),(label,member))
                                totals[case,label]+=1
                                if label=='matched' and member=='1':
                                    totals[case,'group']+=1
            self.assertFalse(rows)
            for case,values in [('both',score),('front',(145,89,0,24)),('corridor',(177,57,23,50))]:
                self.assertEqual(tuple(totals[case,k] for k in ('matched','miss','extra','group')),values)
