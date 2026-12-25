"""Measured floor coordinates and temporary anonymous tracks, no frames."""
from collections import Counter
from math import sin
import unittest

from counter import Polygon
from staff_review import Vote
from visits import Visits


def simulate(group,opposing=False,stops=False,staff=False):
    # Walk across the left side, then return. In the opposing case, a
    # second group starts inside, leaves and returns through separate lanes.
    tracker=Visits([900,980],Polygon(((300,25),(815,25),(815,955),(300,955)),8),[],
                   visible=lambda camera,p: True)
    events=Counter()
    for tick in range(110):
        now=tick/8
        views={}
        for i in range(3):
            # One camera covers each half, the centre view sees both.
            points=views[i]=[]
            if i==1 and 21<=tick<=29:
                continue
            for k in range(group*(2 if opposing else 1)):
                if (i==0 and k>=group) or (i==2 and k<group):
                    continue
                if (tick+3*i+5*k)%19==0 or (stops and k==0 and 36<=tick<=39):
                    continue
                t=tick-i*.45
                progress=max(0,min(32,t-5,93-t))
                if stops and 19<progress<23:
                    progress=19
                x=70+progress*15
                if k>=group:
                    x=600-x
                y=95+74*k
                # Each view has a different small alignment error.
                pos=(x+5*sin(i+tick*.61+k),y+6*sin(tick*.45+k+2*i))
                mark=Vote(0,now) if staff and k==1 and tick%3==0 else False
                points.append((pos,mark))
            if tick%2:
                points.reverse()
        tracker.update(now,views,staff)
        events.update(tracker.delta)
    tracker.flush()
    events.update(tracker.delta)
    return events


class FloorStress(unittest.TestCase):
    def test_groups_stop_and_return(self):
        for size in (3,4,5):
            with self.subTest(size=size):
                result=simulate(size,stops=True)
                self.assertEqual((result['entered'],result['departed'],result['complete']),(size,)*3)
                self.assertGreater(result['merged'],0)

    def test_three_feeds_and_two_way_groups(self):
        for size in (3,4,5):
            result=simulate(size,opposing=True)
            self.assertEqual((result['entered'],result['departed']),(2*size,2*size))
            self.assertEqual(result['dropped'],0)

    def test_generated_staff_votes_do_not_exclude_neighbours(self):
        result=simulate(5,opposing=True,staff=True)
        self.assertEqual((result['auto_in'],result['auto_out']),(1,1))
        self.assertEqual((result['entered'],result['departed']),(9,9))

    def test_stale_position_does_not_take_a_recent_walker(self):
        tracker=Visits([800,480],Polygon(((300,0),(600,0),(600,470),(300,470)),8),[])
        def step(t,*xs):
            tracker.update(t,{1:[((x,120),False) for x in xs]})
        step(0,285,230)
        step(.15,285,245)
        step(.3,260)
        step(.45,274)
        step(.6,285)
        self.assertEqual(tracker.items[1].seen,.6)
        step(.75,310)
        step(.90,332)
        self.assertEqual(tracker.delta['entered'],1)


class OverlapTest(unittest.TestCase):
    @staticmethod
    def pair(xs,ys,visible=lambda i,p:True):
        from visits import fuse
        return fuse({1:[((x,100),Vote(1,1)) for x in xs],2:[((y,100),Vote(1,1)) for y in ys]},visible)

    def test_isolated_delayed_pair_cannot_transfer_a_staff_vote(self):
        hits,uncertain=self.pair([50],[120])
        self.assertEqual(hits,[((85,100),'uncertain')])
        self.assertEqual(uncertain,1)

    def test_each_camera_must_cover_the_other_observation(self):
        for i in (1,2):
            self.assertEqual(len(self.pair([50],[120],lambda cam,p:cam!=i)[0]),2)
        self.assertEqual(len(self.pair([50],[130])[0]),2)

    def test_competing_matches_stay_separate(self):
        self.assertEqual(len(self.pair([50,160],[105])[0]),3)
        self.assertEqual(len(self.pair([105],[50,160])[0]),3)
        self.assertEqual(len(self.pair([10,62,114],[12,64,116])[0]),3)

    def test_partial_coverage_and_interrupted_centre_camera(self):
        from visits import fuse
        self.assertEqual(len(fuse({1:[((40,80),False)],2:[],3:[((110,80),False)]},
                                  lambda i,p: p[0]<75 if i==1 else p[0]>=75)[0]),2)
        self.assertEqual(len(fuse({1:[((40,80),False)],2:[],3:[((110,80),False)]},
                                  lambda i,p:True)[0]),1)


class CrossingContinuity(unittest.TestCase):
    def tracker(self,**kwargs):
        return Visits([700,500],Polygon(((300,10),(600,10),(600,490),(300,490)),8),[],
                      visible=lambda i,p:True,**kwargs)

    def play(self,tracker,steps):
        events=[]
        for now,xs,ys in steps:
            tracker.update(now,{1:[((x,120),False) for x in xs],2:[((x,240),False) for x in ys]})
            events.extend(tracker.crossings)
        return events

    def test_slow_crossing_requires_same_view_and_full_clearance(self):
        def trace(xs):
            return [(n/8,[x],[500]) for n,x in enumerate(xs)]
        path=trace([276,282,291,297,303,309])
        self.assertEqual(self.play(self.tracker(),path),[(.625,True)])
        self.assertFalse(self.play(self.tracker(refine=False),path))
        for interval in (.16,.2):
            self.assertFalse(self.play(self.tracker(),[(n*interval,x,y) for n,(_,x,y) in enumerate(path)]))
        self.assertFalse(self.play(self.tracker(),trace([276,282,294,303,306,296,305,293,285])))
        self.assertFalse(self.play(self.tracker(),trace([276,282,291,297,301,309])))
        self.assertFalse(self.play(self.tracker(),trace([276,282,291,297,303,329])))
        t=self.tracker()
        self.play(t,path[:-1])
        t.update(.625,{1:[],2:[((309,120),False),((500,240),False)]})
        self.assertFalse(t.crossings)

    def test_straight_motion_across_furniture_keeps_entry(self):
        steps=[(n/8,[190+n*12],[455]) for n in range(8)]
        steps.extend([(1.625,[346],[455]),(1.75,[358],[455])])
        self.assertEqual(self.play(self.tracker(),steps),[(1.75,True)])

    def test_discontinuous_jump_needs_reestablished_side(self):
        steps=[(n/8,[265] if n<3 else [],[500]) for n in range(8)]
        steps.extend([(1,[354],[500]),(1.125,[360],[500])])
        self.assertEqual(self.play(self.tracker(refine=False),steps),[(1.125,True)])
        self.assertFalse(self.play(self.tracker(),steps))
        # A low frame rate gives too few observations to reject the jump.
        self.assertEqual(self.play(self.tracker(),steps[:3]+steps[-2:]),[(1.125,True)])
        tracker=self.tracker()
        tracker.visible=lambda i,p:i==1 or p[0]>300
        self.assertEqual(self.play(tracker,steps),[(1.125,True)])
        self.assertEqual(self.play(self.tracker(),[(n,x,[]) for n,x,_ in steps]),[(1.125,True)])

    def test_stale_single_sample_does_not_take_a_moving_track(self):
        trace=[(0,[306,190],[500]),(.125,[210],[500]),(.25,[230],[500]),
               (.375,[250],[500]),(.5,[270],[500]),(.625,[306],[500])]
        legacy=self.tracker(refine=False)
        self.play(legacy,trace)
        self.assertEqual(legacy.items[1].seen,.5)
        tracker=self.tracker()
        self.play(tracker,trace)
        self.assertEqual(tracker.items[1].seen,.625)
        self.assertEqual(tracker.items[1].p,(306,120))


class RecoveryTest(unittest.TestCase):
    first=(1.,True,(302,120),1,60)
    second=(1.25,True,(317,120),2,120)

    def setup_map(self,cameras=(1,2),visible=lambda i,p:True):
        from visits import OverlapRecovery
        tracker=Visits([800,800],Polygon(((300,25),(715,25),(715,755),(300,755)),8),[],visible=visible)
        return tracker,OverlapRecovery(tracker,cameras)

    def test_wait_and_veto_on_either_side(self):
        for stamp in [.22,1.2,2.04]:
            _,backup=self.setup_map()
            backup.events.extend([self.first,self.second])
            self.assertFalse(backup.confirm(2.29,[(stamp,True,(330,200))]))
            self.assertFalse(backup.confirm(2.31,[]))
        _,backup=self.setup_map()
        backup.events.extend([self.first,self.second])
        self.assertEqual(backup.confirm(2.31,[(1.2,False,(330,200)),(1.5,True,(410,500))]),[(1.,True,60)])
        self.assertFalse(backup.confirm(2.8,[]))

    def test_minute_rollover_and_no_synthetic_dwell(self):
        tracker,backup=self.setup_map()
        tracker.clear_delta(120)
        backup.events.extend([self.first,self.second])
        backup.apply(tracker,backup.confirm(2.31,[])+[(2.,False,120)])
        self.assertEqual(dict(tracker.deferred[60].delta),dict(entered=1,recovered_in=1))
        self.assertEqual(dict(tracker.delta),dict(departed=1,recovered_out=1))
        self.assertEqual(tracker.deferred[60].crossings,[(1.,True)])
        self.assertEqual(tracker.crossings,[(2.,False)])

    def test_unanimity_visibility_and_ambiguity(self):
        near=(1.1,True,(310,120),1,60)
        third=(1.4,True,(315,130),3,120)
        for rows in [[self.first],[self.first,(1.,True,(302,120),2,60)],
                     [self.first,(1.1,False,(303,120),2,60)],
                     [self.first,(1.3,True,(344,120),2,60)],
                     [self.first,(1.51,True,(315,120),2,60)],
                     [self.first,near,self.second]]:
            _,backup=self.setup_map()
            backup.events.extend(rows)
            self.assertFalse(backup.confirm(3.,[]),rows)
        for visible,rows,count in [
            (lambda i,p:True,[self.first,self.second],0),
            (lambda i,p:True,[self.first,self.second,third],1),
            (lambda i,p:i!=3,[self.first,self.second],1),
            (lambda i,p:i==2 or i==1 and p[0]<315,[self.first,self.second],0)]:
            _,backup=self.setup_map((1,2,3),visible)
            backup.events.extend(rows)
            self.assertEqual(len(backup.confirm(3.,[])),count)

    def test_out_of_sync_cancels_pending_and_requires_four_fresh_sets(self):
        tracker,backup=self.setup_map()
        for n in range(9):
            views={1:[],2:[]}
            tracker.update(n/8,views)
            backup.observe(n/8,views,tracker,aligned=n!=4)
            self.assertEqual(backup.ready,n in (3,8))
            if n==3:
                backup.events.extend([self.first,self.second])
            if n>=4:
                self.assertFalse(backup.events)

    def test_rate_missing_camera_and_reset(self):
        t,b=self.setup_map((1,2,3))
        all_views={1:[],2:[],3:[]}
        def step(at,views=all_views):
            t.update(at,views)
            self.assertFalse(b.observe(at,views,t))
        for n in range(6):
            step(n*.16)
        self.assertFalse(b.ready)
        for n in range(5):
            step(1+n*.125)
        self.assertTrue(b.ready)
        b.events.extend([self.first,self.second])
        step(1.625,{1:[],2:[]})
        self.assertFalse(b.ready)
        self.assertFalse(b.events)
        step(1.75)
        self.assertFalse(b.ready)
        b.events.extend([self.first,self.second])
        step(2.5)
        self.assertFalse(b.events)
        self.assertFalse(b.ready)
        b.clear()
        self.assertFalse(b.full)
        self.assertIsNone(b.last)

    def test_crowd_with_multiple_views_does_not_inflate_counts(self):
        t,b=self.setup_map((1,2,3))
        total=Counter()
        for tick in range(72):
            now=tick/8
            x=155+min(tick,50-tick)*14
            views={i:[((x+i*3,115+70*k),False) for k in range(4)] for i in range(1,4)}
            t.update(now,views)
            b.apply(t,b.observe(now,views,t))
            total.update(t.delta)
        self.assertEqual([total[k] for k in ('entered','departed','recovered_in','recovered_out')],[4,4,0,0])


class CornerTest(unittest.TestCase):
    def tracker(self,guard=True,visible=lambda i,p:True):
        return Visits([700,500],Polygon(((300,10),(600,10),(600,490),(300,490)),8),
                      [],visible=visible,guard=guard)

    def near_corner(self,guard=True,y=15,followers=2,interval=.125):
        tracker=self.tracker(guard)
        events=[]
        path=[220,240,260,280,299,320,340]
        for n,x in enumerate(path+[357,375,386]):
            pos=(x,y)
            tracker.update(n*interval,{1:[(pos,False)],2:[((340,k),False) for k in (100,160)[:followers]]})
            events.extend(tracker.crossings)
        return events

    def test_crowded_entry_along_adjacent_edge(self):
        self.assertEqual(self.near_corner(),[(.75,True)])
        self.assertFalse(self.near_corner(guard=False))
        self.assertFalse(self.near_corner(followers=1))
        self.assertFalse(self.near_corner(interval=.2))
        self.assertFalse(self.near_corner(y=11))
        self.assertFalse(self.near_corner(y=9))

    def test_pass_a_stationary_person_70_cm_away(self):
        self.assertFalse(self.near_corner(y=30,guard=False))
        self.assertEqual(self.near_corner(y=30),[(.75,True)])

    def test_equal_motion_does_not_release_a_delayed_duplicate(self):
        t=self.tracker()
        for n in range(9):
            p=180+20*n
            t.update(n/8,{1:[((p,70),False)],2:[((p,151 if n<5 else 148),False)]})
            self.assertEqual(t.delta['merged'],int(n>=5))

    def test_uncertain_pass_suppresses_both_staff_votes(self):
        from visits import fuse
        views={1:[((60,70),Vote(1,1))],2:[((60,140),Vote(2,1))]}
        support=[]
        points,uncertain=fuse(views,lambda i,p:True,support,lambda *args:True)
        self.assertEqual(uncertain,1)
        self.assertEqual([flag for p,flag in points],['uncertain','uncertain'])
        self.assertEqual(support,[{1},{2}])
        self.assertTrue(all(isinstance(row[0][1],Vote) for row in views.values()))

    def test_shallow_crossing_of_same_edge_requires_clearance(self):
        tracker=self.tracker()
        for n,y in enumerate([-20,-15,-10,-4,3,9,14,15,15,15]):
            tracker.update(n*.125,{1:[((330+15*n,y),False)],2:[((430,k),False) for k in (100,160)]})
            self.assertFalse(tracker.crossings)

    def handoff(self,guard=True,source=2,visible=lambda i,p:True,mark=False,y=250):
        tracker=self.tracker(guard,visible)
        events=[]
        for n,x in enumerate([350]*4+[None,None,250,238]):
            views={1:[],2:[((500,390),False)]}
            if x:
                views[source if n>=6 else 1].append(((x,y),False))
            tracker.update(n/8,views)
            events.extend(tracker.crossings)
            if n==3:
                before=next(t for t in tracker.items if t.p==(350,y))
                if mark:
                    tracker.mark_staff(before.key)
                    self.assertTrue(before.staff)
        after=next(t for t in tracker.items if t.p==(238,y))
        return events,before,after

    def test_abrupt_camera_switch_cannot_carry_a_crossing_or_staff_mark(self):
        for mark in (False,True):
            events,before,after=self.handoff(mark=mark)
            self.assertFalse(events)
            self.assertNotEqual(before.key,after.key)
            self.assertFalse(after.staff)
            self.assertFalse(after.excluded)

    def test_keep_same_camera_partial_coverage_and_corner_crossings(self):
        for case in (dict(guard=False),dict(source=1),dict(visible=lambda i,p:i==1 or p[0]<300),dict(y=29)):
            events,before,after=self.handoff(**case)
            self.assertEqual(events,[(.875,False)],case)
            self.assertEqual(before.key,after.key)
