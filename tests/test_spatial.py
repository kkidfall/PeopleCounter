"""Only synthetic foot positions, no device, images or staff records."""
from collections import Counter
from math import dist
import unittest

from counter import Polygon
from spatial import FloorOffsets
from staff_review import Vote
from visits import Visits

SITES = ((120,120),(120,280),(480,120),(480,280),(700,120),(700,280))


class Alignment(unittest.TestCase):
    def train(self, offset=(12,0), points=SITES, visible=lambda i,p:True):
        alignment=FloorOffsets()
        for tick in range(6):
            views={1:[(p,False) for p in points],
                   3:[((x+offset[0],y+offset[1]),False) for x,y in reversed(points)]}
            raw=repr(views)
            aligned=alignment.correct(tick/8,views,visible)
            self.assertEqual(repr(views),raw)
            if tick<5:
                self.assertEqual(aligned,views)
        return alignment,aligned

    def test_stable_offset_only_after_repeated_spatial_evidence(self):
        a,views=self.train()
        self.assertEqual(a.summary(),[dict(camera=3,anchor=1,median=12,correction=6)])
        self.assertEqual(views[3][-1],((126,120),False))
        self.assertFalse(a.history[3])
        self.assertEqual(a.correct(1,{3:[((132,120),False)]},None,False)[3], [((126,120),False)])
        a.clear()
        self.assertEqual(a.summary(),[])
        self.assertIsNone(a.anchor)
        self.assertEqual(dist(self.train((0,19))[0].shift[3],(0,0)),8)

    def test_wrong_scale_duplicates_and_insufficient_area(self):
        for args in [dict(offset=(0,0)),dict(offset=(22,0)),dict(visible=lambda i,p:i==3),
                     dict(points=SITES*2),dict(points=[(k*90,k*90) for k in range(6)])]:
            a,_=self.train(**args)
            self.assertFalse(a.shift)
            a.expire(10)
            self.assertFalse(any(a.history.values()))

    def test_inconsistent_or_stationary_pair_does_not_shift(self):
        a=FloorOffsets()
        for n in range(80):
            points=SITES if n<8 else [(30,50)]
            rows={1:[(p,False) for p in points],2:[((x+(-1)**n*15,y),False) for x,y in points]}
            a.correct(n/8,rows,lambda i,p:True)
        self.assertFalse(a.shift)
        self.assertLessEqual(len(a.history[2]),64)

    def test_no_shift_from_single_or_repeated_view(self):
        t=booth()
        for n in range(10):
            a=[(p,False) for p in SITES]
            t.update(n/8,{1:a,2:a[::-1]})
        self.assertFalse(t.offsets.shift)
        self.assertEqual(t.rejoined,0)


def booth(**kwargs):
    return Visits([1200,900],Polygon(((500,10),(1100,10),(1100,870),(500,870)),8),[],
                  visible=lambda i,p:True,**kwargs)


def obstruct(t, gap, lanes=(200,), outbound=False, after=3, second=True):
    # Constant velocity 96 cm/s. At tick zero the feet cross the left edge.
    # The gap is the time between the last and first observed samples.
    last=after-round(gap*8)
    events=[]
    for tick in range(last-7,after+int(second)+1):
        xs=[((500+(-12 if outbound else 12)*tick,y),False) for y in lanes] if tick<=last or tick>=after else []
        views={i:[((x+i,y),v) for (x,y),v in xs] for i in (-1,0,1)}
        t.update(10+tick/8,views)
        events.extend(t.crossings)
    return events


class Obstruction(unittest.TestCase):
    def test_one_or_three_return_after_obstruction_in_both_directions(self):
        for delay in (1.5,2,2.5,3):
            for outbound in (True,False):
                for lanes in [(180,),(180,300,420)]:
                    t=booth()
                    self.assertEqual(obstruct(booth(spatial=False),delay,lanes,outbound),[])
                    self.assertEqual(obstruct(t,delay,lanes,outbound),[(10.5,not outbound)]*len(lanes))
                    self.assertEqual(t.rejoined,len(lanes))
                    self.assertEqual(t.serial,len(lanes))
                    if not outbound:
                        self.assertAlmostEqual(sum(row[1] for row in t.heat.values()),len(lanes)/8)

    def test_ambiguous_return_late_return_and_single_flash_do_not_count(self):
        for gap,lanes,confirm in [(2,(180,222,263),True),(3.25,(180,),True),(2,(180,),False)]:
            self.assertFalse(obstruct(booth(),gap,lanes,second=confirm))

    def test_no_credit_for_invisible_time_and_no_link_to_staff(self):
        for flag in [False,True,'review','manual','automatic']:
            t=booth()
            auto=flag=='automatic'
            for n in range(22):
                marker=Vote(1,n/8) if auto else False if flag=='manual' else flag
                views={i:[((570+i,200),marker if n<=5 else False)] if n<=5 or n==21 else []
                       for i in [1,2]}
                t.update(n/8,views,automatic=auto)
                if n==5 and flag=='manual':
                    t.mark_staff(1)
            self.assertEqual(t.rejoined,int(flag is False))
            self.assertEqual(t.serial,1 if flag is False else 2)
            self.assertFalse(t.items[-1].staff or t.items[-1].excluded)
            self.assertFalse(sum(v[1] for v in t.heat.values()))

    def test_no_transfer_to_person_far_from_prediction_or_single_view(self):
        for x,ids in [(870,[1,2]),(612,[1])]:
            t=booth()
            for n in range(23):
                views={i:[((360+12*n+i,180),False)] if n<=5 else
                       [((x+i,180),False)] if n>=21 and i in ids else [] for i in (1,2)}
                t.update(n/8,views)
                self.assertFalse(t.crossings)
            self.assertEqual(t.rejoined,0)

    def test_interrupted_approach_in_a_crowd(self):
        # After a gap a different camera sees an unrelated walker inside.
        def walk(enabled):
            t=booth(spatial=enabled)
            events=[]
            for tick in range(12):
                views={1:[((470,180),False)] if tick<=5 else [],
                       2:[((810,240),False)]+([((565,180),False)] if tick>=9 else [])}
                t.update(tick/8,views)
                events.extend(t.crossings)
            return events
        self.assertEqual(walk(False),[(1.25,True)])
        self.assertFalse(walk(True))


class Evidence(unittest.TestCase):
    def test_primary_scores_preserve_in_out_split(self):
        from benchmark_map_audit import read
        from benchmark_spatial import pooled
        for mode,suffix in [('standard','-standard'),('recovery','')]:
            totals=read(f'spatial-totals-{mode}.csv')
            expected=[]
            for version in ('911','912'):
                events=read(f'map-pairs-{version}{suffix}.csv')+read(f'excon/floor-{version}{suffix}.csv')
                rows=list(pooled(version,events))
                self.assertEqual([r['marks'] for r in rows],[161,173,334])
                self.assertEqual(sum(r['predicted'] for r in rows[:2]),rows[2]['predicted'])
                expected.extend({k:str(v) for k,v in r.items()} for r in rows)
            self.assertEqual(expected,totals)

    def test_fixed_patch_hides_only_selected_area_and_views(self):
        from benchmark_spatial import DisplayMask
        from benchmark_map_audit import read
        for reverse in (True,False):
            t=booth()
            if reverse:
                t.boundary=Polygon(t.boundary.vertices[::-1],8)
            points=[(p,False) for p in [(400,450),(470,450),(510,450),(540,450),(480,20)]]
            for shared in [False,True]:
                mask=DisplayMask(3,shared)
                observed=mask(t,['clip',0,'both',1],0,{1:points,2:points},'912')
                self.assertEqual(observed[1],points[:1]+points[3:])
                self.assertEqual(observed[2],observed[1] if shared else points)
        rows=read('display-audit.csv')
        self.assertEqual(len(rows),4*2*2*3*2)
        for row in rows:
            self.assertEqual(int(row['marks']),234 if row['case']=='both' else 100)
            self.assertEqual(int(row['before'])+int(row['gained'])-int(row['lost']),int(row['after']))

    def test_repeatable_crossing_results_both_clocks(self):
        from benchmark_map_audit import read,compare
        for mode,suffix in [('standard','-standard'),('recovery','')]:
            summary=read('spatial-audit-'+mode+'.csv')
            clock=read('spatial-clock-'+mode+'.csv')
            self.assertTrue(all(int(r['event_frame'])<=int(r['confirmation_frame']) for r in clock))
            for prefix,fps in [('map-pairs',25),('excon/floor',30)]:
                events,confirmations=[],[]
                for version in ('911','912'):
                    rows=read(f'{prefix}-{version}{suffix}.csv')
                    cases={r['case'] for r in rows}
                    actual=[r for r in clock if r['version']==version and r['case'] in cases]
                    def keys(group,field):
                        return Counter((r.get('clip',r.get('zone')),r.get('start') if fps==25 else None,
                                        r['phase'],r['case'],r['direction'],r[field]) for r in group if r[field])
                    self.assertEqual(keys(rows,'model_frame'),keys(actual,'event_frame'))
                    events.append(rows)
                    confirmations.append([dict(r,model_frame='') for r in rows if r['visual_frame']]+[
                        dict(r,visual_frame='',model_frame=r['confirmation_frame'],start=r['start'] if fps==25 else None)
                        for r in actual])
                for logs,extra in [(events,''),(confirmations,' confirmed')]:
                    for row in compare(*logs,fps):
                        if row[1]==.8 and row[2] in ('both','partial'):
                            self.assertEqual(row[7],0)
                            self.assertLess(row[9],row[8])
                        row[2]+=extra
                        self.assertIn([mode,*map(str,row)],[list(r.values()) for r in summary])
            for r in summary:
                if r['tolerance']=='0.8' and r['fps']=='25' and 'confirmed' not in r['case']:
                    self.assertEqual(r['lost'],'0',r)
                    self.assertLessEqual(int(r['extras_after']),int(r['extras_before']),r)

    def test_masked_trials_are_separate_and_rescore_from_frames(self):
        from benchmark_map_audit import read,compare
        summary=read('occlusion-audit.csv')
        events=read('occlusion-events.csv')
        fits=read('occlusion-fits.csv')
        self.assertTrue(any(int(r['rejoined']) for r in fits))
        self.assertFalse(any(int(r['rejoined']) for r in fits if r['version']=='911'))
        self.assertFalse(any(int(r['rejoined']) for r in read('spatial-fits-standard.csv')))
        for gap in ['1.6','2.4']:
            for fps in [25,30]:
                logs=[[dict(r,clip=r['scene']) for r in events if r['version']==v and
                       r['masked_seconds']==gap and r['fps']==str(fps)] for v in ['911','912']]
                for row in compare(*logs,fps):
                    row[2]+=f' mask {gap} s'
                    self.assertIn(['standard',*map(str,row)],[list(r.values()) for r in summary])
        for row in read('spatial-components.csv'):
            if row['mode']=='extended':
                self.assertEqual(row['before'],row['after'])
                self.assertEqual(row['extras_before'],row['extras_after'])

    def test_three_and_five_person_windows(self):
        from benchmark_map_audit import read
        for suffix in ['','-standard']:
            rows=read('excon/floor-912'+suffix+'.csv')
            for view in ['staggered','partial']:
                for zone,matched,missed in [('aisle-west',24,0),('aisle-east',36,4)]:
                    counts=Counter(r['result'] for r in rows if r['zone']==zone and r['case']==view)
                    self.assertEqual(counts,Counter(matched=matched,miss=missed))
