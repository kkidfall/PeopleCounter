"""Group association checks using only synthetic floor measurements."""
from collections import Counter
import unittest

from counter import Polygon
from visits import Visit, Visits, echo


def booth(**options):
    return Visits([800,600],Polygon(((300,10),(700,10),(700,590),(300,590)),8),[],
                  visible=lambda i,p:True,**options)


def walk(steps,*,start=0,crowd=True,hz=8):
    t=booth(crowd=crowd)
    events=[]
    for n,views in enumerate(steps,start):
        t.update(n/hz,{i:[(p,False) for p in rows] for i,rows in views.items()})
        events.extend(t.crossings)
    return events


class GroupCrossings(unittest.TestCase):
    @staticmethod
    def emerge(xs,peer=True,second=True):
        steps=[]
        for n,x in enumerate(xs):
            a=[(378,270),(385,330)] if peer else [(378,270)]
            b=[(390,270)]
            if x is not None:
                a.append((x,220))
                if second:b.append((x+1,220))
            steps.append({1:a,2:b})
        return steps

    def test_two_view_short_approach_still_needs_full_crossing(self):
        steps=self.emerge([None]*5+[295,294,299,301,318,331])
        self.assertEqual(walk(steps),[(8/8,True)])  # observed crossing, after confirmation at 10/8
        self.assertFalse(walk(steps[:-1]))
        self.assertFalse(walk(steps,crowd=False))
        self.assertFalse(walk(steps,hz=5))
        self.assertFalse(walk(steps[:-2]))
        self.assertFalse(walk(self.emerge([None]*5+[295,294,299,301,318,331],peer=False)))
        self.assertFalse(walk(self.emerge([None]*5+[295,294,299,301,318,331],second=False)))

    def test_single_view_among_peers_needs_one_clear_exterior_sample(self):
        for middle,expected in ((287,1),(295,0),(301,0)):
            steps=self.emerge([None]*5+[295,middle,295,300,317,330],second=False)
            self.assertEqual(len(walk(steps)),expected)
        self.assertFalse(walk(self.emerge([None]*5+[301,302,304,305,312,321])))

    def test_walker_along_edge_and_turn_into_booth(self):
        def run(end,crowd=True):
            xs=[270,272,275,277,278,282,286,294,310,314]+end
            return walk([{1:[(x,40+n*16)],2:[(525,410)]} for n,x in enumerate(xs)],crowd=crowd)
        self.assertEqual(len(run([294,285,281],False)),2)
        self.assertFalse(run([294,285,281]))
        self.assertEqual(run([328,342]),[(10/8,True)])

    def test_partial_crossing_cannot_be_confirmed_across_long_occlusion(self):
        xs=[240,254,269,284,319]+[None]*5+[369,380,395]
        steps=[{1:[] if x is None else [(x,120)],2:[(520,350)]} for x in xs]
        self.assertEqual(len(walk(steps,crowd=False)),1)
        self.assertFalse(walk(steps))

    def test_three_close_walkers_across_partial_views_stay_distinct(self):
        steps=[]
        for i in range(32):
            points=[(130+i*14,160+34*k) for k in range(3)]
            steps.append({1:points[:2],2:[(x+3,y+2) for x,y in points],
                          3:[] if 10<=i<=16 else points[1:]})
        self.assertEqual(Counter(d for _,d in walk(steps)),{True:3})

    def test_echo_requires_disjoint_views_and_one_explanation(self):
        def sample(key,stamp,x,camera):
            v=Visit(key,(x,150),stamp,0,velocity=(150,0),cameras=frozenset([camera]))
            v.trail.append((1.,(x,150),v.cameras))
            return v
        prior=sample(1,1.,333,1)
        prior.last_cross=(1.,True,prior.p,prior.cameras)
        current=sample(2,1.25,317,2)
        def check(items=(prior,),when=1.25,visible=lambda i,p:True):
            return echo(current,items,when,True,visible)
        self.assertTrue(check())
        self.assertFalse(check(when=1.))
        self.assertFalse(check(when=1.5))
        self.assertFalse(check(visible=lambda i,p:i==1))
        self.assertFalse(echo(current,[prior],1.25,False,lambda i,p:True))
        other=sample(3,1.,334,3)
        other.last_cross=(1.,True,other.p,other.cameras)
        self.assertFalse(check([prior,other]))
        current.velocity=(-150,0)
        self.assertFalse(check())
        current.velocity=(150,0)
        current.staff=True
        self.assertFalse(check())
        current.staff=False
        current.trail.append((.875,(276,150),frozenset([1,2])))
        prior.trail.append((.875,(292,150),frozenset([1])))
        self.assertFalse(check())
        current.trail.clear()
        self.assertFalse(check())


class GroupResults(unittest.TestCase):
    def test_retention_audits_match_both_logs(self):
        from benchmark_map_audit import read,compare
        from benchmark_groups import AUDIT
        for mode,suffix in [('standard','-standard'),('recovery','')]:
            saved=read(f'groups-audit-{mode}.csv')
            self.assertEqual(len(saved),40 if mode=='standard' else 26)
            for row in saved:
                self.assertEqual(row['lost'],'0',row)
                self.assertLessEqual(int(row['extras_after']),int(row['extras_before']),row)
            expected=[]
            for name,fps in [('map-pairs',25),('excon/floor',30)]:
                before=read(f'{name}-98{suffix}.csv')
                after=read(f'{name}-910{suffix}.csv')
                for row in compare(before,after,fps):
                    expected.append(dict(zip(AUDIT,[mode,*map(str,row)])))
            self.assertEqual(expected,saved[:len(expected)])
            isolated=read(f'groups-duplicates-{mode}.csv')
            self.assertEqual(len(isolated),len(expected))
            for control,row in zip(isolated,expected,strict=True):
                self.assertEqual(control,{**row, 'before':row['after'], 'gained':'0',
                    'extras_before':str(int(row['extras_after'])+(2 if row['case']=='both' else 0))})
            if mode=='standard':
                for row,record in zip(compare(read('timing-99.csv'),read('timing-910.csv'),25),
                                      saved[26:],strict=True):
                    row[2]+=' timing'
                    self.assertEqual(dict(zip(AUDIT,[mode,*map(str,row)])),record)

    def test_tradeshow_trio_and_five_person_windows(self):
        from benchmark_map_audit import read
        from overlap_scores import clusters
        for v,groups in [('98',[(42,58,0),(38,54,1)]),('910',[(43,59,0),(41,57,0)])]:
            rows=read(f'excon/floor-{v}.csv')
            for case,expected in zip(['staggered','partial'],groups):
                subset=[r for r in rows if r['case']==case and r['zone'].startswith('aisle-')]
                grouped=[]
                for phase in range(4):
                    for zone in ('aisle-west','aisle-east'):
                        for d in ('enter','leave'):
                            refs=sorted((int(r['visual_frame']),r['result']) for r in subset
                                        if r['zone']==zone and r['direction']==d and r['phase']==str(phase)
                                        and r['visual_frame'])
                            grouped.extend(refs[i][1] for i in clusters([n for n,_ in refs],span=24))
                self.assertEqual(len(grouped),48)
                self.assertEqual((grouped.count('matched'),sum(r['result']=='matched' for r in subset),
                                  sum(r['result']=='extra' for r in subset)),expected)
