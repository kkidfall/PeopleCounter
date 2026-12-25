"""Camera-free checks of the clock, the crossing decision and the saved replays."""
from collections import Counter
import unittest

from counter import Polygon
from health import SampleSync
from visits import Visits


class CameraTiming(unittest.TestCase):
    def test_three_views_join_by_read_time_without_reusing_a_sample(self):
        sync=SampleSync()
        last=-1
        reads=[]
        for n in range(26):
            now=10+n*.12
            for i,delay in enumerate((2,0,1)):
                if 0<=n-delay<24:
                    sync.add(i,10+(n-delay)*.12,[n-delay])
            batch=sync.take(now,3,last)
            if n<2:
                self.assertIsNone(batch)
                continue
            paired,raw=batch
            self.assertEqual(len(paired),3)
            self.assertEqual({rows[0] for _,rows in paired.values()},{n-2})
            reads.append(paired[0][0])
            if n<24:
                self.assertAlmostEqual(max(raw.values())-min(raw.values()),.24)
            last=now
        self.assertEqual(reads,[10+n*.12 for n in range(24)])
        self.assertFalse(sync.take(last+.2,3,last)[0])

    def test_recovers_a_persistent_one_frame_offset(self):
        sync=SampleSync()
        for n in range(5):
            now=2+n*.125
            sync.add(1,now,[n])
            sync.add(2,now-.125,[n-1])
            batch=sync.take(now,2,now-.125)
            if n==1:
                self.assertIsNone(batch)
            if n>=2:
                self.assertEqual([x[1] for x in batch[0].values()],[[n-1],[n-1]])

    def test_jitter_close_pair_and_missing_third(self):
        sync=SampleSync()
        for i,stamp in [(1,10),(1,10.125),(2,10.035),(2,10.16),(3,10.012)]:
            sync.add(i,stamp,[])
        paired,raw=sync.take(10.17,3,10.04)
        self.assertEqual([r[0] for r in paired.values()],[10,10.035,10.012])
        self.assertEqual(raw,{1:10.125,2:10.16,3:10.012})
        self.assertIsNone(sync.take(10.28,3,10.17))
        self.assertEqual(set(sync.take(10.36,3,10.17)[0]),{1,2})
        sync.add(3,10.012,[])
        self.assertFalse(sync.take(10.50,3,10.36)[0])

    def test_wait_is_bounded_and_old_or_disordered_input_is_discarded(self):
        sync=SampleSync()
        sync.add(2,5,[])
        self.assertIsNone(sync.take(5,3,-1))
        self.assertEqual(sync.take(5.27,3,-1)[0],{2:(5,[])})
        for n in range(20):
            sync.add(1,6+.01*n,[n])
        sync.add(1,6.18,[99])
        self.assertEqual(len(sync.queues[1]),8)
        self.assertEqual(sync.queues[1][-1][1],[19])
        self.assertFalse(sync.take(7,3,5.27)[0])
        sync.add(2,7.1,[1])
        sync.clear()
        self.assertFalse(sync.take(7.15,3,7)[0])

    def test_multiple_close_people_survive_three_staggered_streams(self):
        sync=SampleSync()
        t=tracker()
        total=Counter()
        positions=list(range(200,480,14))+list(range(480,205,-14))
        for n in range(len(positions)+2):
            for i,delay in enumerate((0,1,2)):
                k=n-delay
                if 0<=k<len(positions):
                    sync.add(i,1+k*.12,[((positions[k]+i,100+45*j),False) for j in range(3)
                                       if not (i==1 and 5<k<12)])
            batch=sync.take(1+n*.12,3,-1 if n<3 else 1+(n-1)*.12)
            if batch:
                chosen=batch[0]
                t.update(max(row[0] for row in chosen.values()),{i:row for i,(_,row) in chosen.items()})
                total.update(d for _,d in t.crossings)
        self.assertEqual(total,{True:3,False:3})


def tracker(**options):
    return Visits([800,600],Polygon(((300,10),(700,10),(700,590),(300,590)),8),[],
                  visible=lambda i,p:True,**options)


class CrossingClock(unittest.TestCase):
    def test_earlier_confirmation_requires_two_consistent_views(self):
        for timed,second,expected in [(True,True,6),(False,True,7),(True,False,7)]:
            t=tracker(timed=timed)
            decisions=[]
            for n,x in enumerate((240,260,280,295,301,304,325,344)):
                t.update(n/8,{1:[((x,80),False)],2:[((x+1,80),False)] if second else []})
                decisions.extend([n]*len(t.crossings))
            self.assertEqual(decisions,[expected])

    def test_in_band_turns_are_never_counted(self):
        t=tracker()
        for n,x in enumerate((240,260,280,295,301,304,305,301,290,280)):
            t.update(n/8,{1:[((x,70),False)],2:[((x+1,70),False)]})
            self.assertFalse(t.crossings)

    def test_previous_minute_and_deferred_staff_flush(self):
        for automatic in (False,True):
            t=tracker()
            for n,x in enumerate((240,260,280,295,301,304,325)):
                t.update(n/8,{1:[((x,70),False)],2:[((x+1,70),False)]},
                         automatic=automatic,minute=60 if n<5 else 120)
                self.assertFalse(t.crossings)
            if automatic:
                self.assertFalse(t.deferred)
                t.flush()
            self.assertEqual(t.deferred[60].crossings,[(.5,True)])
            self.assertEqual(t.deferred[60].delta['entered'],1)
            self.assertFalse(t.delta['entered'])
            t.flush()
            self.assertFalse(t.deferred)

    def test_close_same_direction_confirmation_keeps_order(self):
        t=tracker()
        events=[]
        for n,x in enumerate((240,260,280,295,301,304,325)):
            t.update(n/8,{i:[((x+i,100),False),((x+i+25,160),False)] for i in (0,1)})
            events.extend(t.crossings)
        self.assertEqual(len(events),2)
        self.assertEqual(events[-1],(.75,True))
        self.assertEqual(events,sorted(events))


class ReplayAudit(unittest.TestCase):
    def test_alignment_restores_same_event_sequence_after_injected_delay(self):
        from benchmark_map_audit import read
        rows=read('timing-911.csv')
        aligned=[r for r in rows if r['case']=='aligned']
        for case in ('front-120','front-240','corridor-120','corridor-240'):
            self.assertEqual([r for r in rows if r['case']==case],
                             [dict(r,case=case) for r in aligned])

    def test_confirmation_clock_is_causal_and_logs_match(self):
        from benchmark_map_audit import read,compare
        for mode,suffix in [('standard','-standard'),('recovery','')]:
            log=read('sync-clock-'+mode+'.csv')
            summary=read('sync-audit-'+mode+'.csv')
            self.assertTrue(all(int(r['confirmation_frame'])>=int(r['event_frame']) for r in log))
            self.assertTrue(any(int(r['confirmation_frame'])>int(r['event_frame']) and
                                not int(r['recovered']) and r['case']=='partial' for r in log))
            for prefix,fps in [('map-pairs',25),('excon/floor',30)]:
                versions=[]
                for v in ('910','911'):
                    rows=read(f'{prefix}-{v}{suffix}.csv')
                    versions.append(rows)
                    keys={r['case'] for r in rows}
                    actual=Counter((r['clip'],r['phase'],r['case'],r['direction'],r['event_frame'])
                                   for r in log if r['case'] in keys and r['version']==v)
                    expected=Counter((r.get('clip',r.get('zone')),r['phase'],r['case'],r['direction'],r['model_frame'])
                                     for r in rows if r['model_frame'])
                    self.assertEqual(actual,expected)
                for values in compare(*versions,fps):
                    self.assertIn([mode,*map(str,values)],[list(r.values()) for r in summary])
                    if values[1]==.8:
                        self.assertEqual(values[7],0)
                        self.assertLessEqual(values[-1],values[-2])

    def test_delay_trials_and_both_clocks_rescore_from_frames(self):
        from benchmark_map_audit import read,compare
        totals=Counter()
        for label in ('standard','offsets'):
            suffix='-' + label if label=='offsets' else ''
            cases=({'front-120','front-240','corridor-120','corridor-240'} if not suffix
                   else {'front-160','front-200','corridor-160','corridor-200'})
            log=read(f'sync-clock-{label}.csv')
            audit=read('sync-offsets.csv' if suffix else 'sync-audit-standard.csv')
            clocks=[[],[]]
            for version in ('910','911'):
                refs=[r for r in read(f'timing{suffix}-{version}.csv') if r['case'] in cases]
                timeline=[r for r in log if r['case'] in cases and r['version']==version]
                def keys(rows,field):
                    return Counter((r['clip'],r['start'],r['phase'],r['case'],r['direction'],r[field])
                                   for r in rows if r[field])
                self.assertEqual(keys(refs,'model_frame'),keys(timeline,'event_frame'))
                clocks[0].append(refs)
                clocks[1].append([dict(r,model_frame='') for r in refs if r['visual_frame']]+
                                 [dict(r,model_frame=r['confirmation_frame'],visual_frame='') for r in timeline])
            for i,records in enumerate(clocks):
                for row in compare(*records,25):
                    if i:
                        row[2]+=' confirmed'
                    self.assertIn(['standard',*map(str,row)],[list(v.values()) for v in audit])
                    if row[1]==.8:
                        totals[i,'marks']+=row[3]
                        totals[i,'matches']+=row[5]
                        totals[i,'extras']+=row[9]
        self.assertEqual([totals[i,name] for i in (0,1) for name in ('marks','matches','extras')],
                         [1872,1592,324,1872,1520,396])
