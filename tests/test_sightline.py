"""Camera pairs matched by details on any objects, with no shared surface."""
from collections import deque
from math import dist, hypot, inf
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

import numpy as np

from app import Panel
from booth import Event, Maps, boundary_events, groups, project
from dashboard import booth_profiles
from fleet import Fleet
import projection
import sightline
from sightline import Heads, apart, fit_any, fit_objects, sight, trail_gap


SIZE=(960,540)
FOCAL=572.


class Camera:
    """An ideal camera in a 4 m wide room. z is up."""
    def __init__(self,position,target):
        self.c=np.array(position,float)
        z=np.array(target,float)-self.c
        z/=np.linalg.norm(z)
        right=np.cross(z,(0,0,1))
        right/=np.linalg.norm(right)
        self.R=np.array([right,np.cross(z,right),z])

    def pixels(self,points):
        local=(np.atleast_2d(points)-self.c)@self.R.T
        return local[:,:2]/local[:,2:3]*FOCAL+np.array(SIZE)/2

    def sees(self,points):
        p=self.pixels(points)
        return (p[:,0]>20)&(p[:,0]<SIZE[0]-20)&(p[:,1]>20)&(p[:,1]<SIZE[1]-20)


A=Camera((0,0,2.4),(2,1.9,.9))
B=Camera((4,0,2.4),(2,1.9,.9))
C=Camera((2,3.9,2.4),(2,1.2,.9))


def objects(count,seed,low=.4,high=2.2,cameras=(A,B)):
    """Details on fixed objects anywhere in the room, well apart, seen by both cameras."""
    rng=np.random.default_rng(seed)
    found=[]
    while len(found)<count:
        p=np.array([rng.uniform(.2,3.8),rng.uniform(.4,3.4),rng.uniform(low,high)])
        if all(c.sees(p)[0] for c in cameras) and all(np.linalg.norm(p-q)>=.35 for q in found):
            found.append(p)
    return np.array(found)


def clicked(points,seed,noise=2.,cameras=(A,B)):
    rng=np.random.default_rng(seed)
    return [dict(size=SIZE,marks=[tuple(map(float,p)) for p in c.pixels(points)+rng.normal(0,noise,(len(points),2))])
            for c in cameras]


def heads():
    grid=np.array([(x,y,z) for x in np.arange(.4,3.8,.5) for y in np.arange(.5,3.4,.5) for z in (1.5,1.8)])
    return grid[A.sees(grid)&B.sees(grid)]


def walk(start,velocity,times,camera,shift=0.):
    """Head positions of one person as a camera reports them, optionally read a little later."""
    return tuple((round(float(t),3),*map(float,camera.pixels(np.array(start)+np.array(velocity)*(t+shift))[0]))
                 for t in times)


class SolverTests(TestCase):
    def test_details_at_any_depth_predict_where_a_head_can_be(self):
        for count,seed,limit in ((8,1,12),(12,2,7)):
            F,fit=fit_objects(clicked(objects(count,seed),seed))
            self.assertEqual((fit['matches'],fit['model']),(count,'Objects'))
            people=heads()
            gaps=sorted(max(apart(F,p,q)) for p,q in zip(A.pixels(people).tolist(),B.pixels(people).tolist()))
            self.assertLess(gaps[len(gaps)//2],limit)

    def test_same_clicks_give_the_same_answer(self):
        views=clicked(objects(9,3),3)
        self.assertEqual(fit_objects(views),fit_objects(views))

    def wrong(self,count,seed,index):
        """Honest clicks with one detail moved well away from the line it belongs on."""
        views=clicked(objects(count,seed),seed)
        F,_=fit_objects(views)
        x,y=views[1]['marks'][index]
        (a,b,c),(d,e,f),_=F
        u,v=views[0]['marks'][index]
        nx,ny=a*u+b*v+c,d*u+e*v+f
        scale=90/hypot(nx,ny)
        views[1]['marks'][index]=(x+nx*scale,y+ny*scale)
        return views,F

    def test_a_click_on_the_wrong_object_is_left_out_of_a_larger_set(self):
        views,clean=self.wrong(12,4,6)
        F,fit=fit_objects(views)
        self.assertEqual((fit['matches'],fit['left']),(11,[7]))
        people=heads()
        gaps=sorted(max(apart(F,p,q)) for p,q in zip(A.pixels(people).tolist(),B.pixels(people).tolist()))
        self.assertLess(gaps[len(gaps)//2],7)
        self.assertLess(fit['error'],20)

    def test_a_wrong_click_among_eight_asks_for_one_more_detail(self):
        views,_=self.wrong(8,1,2)
        with self.assertRaisesRegex(ValueError,'Point 3 does not line up.*Click one more matching detail'):
            fit_objects(views)
        # The ninth detail is enough. Nothing has to be undone.
        extra=clicked(objects(9,1),1)
        for view,more in zip(views,extra):
            view['marks']=list(view['marks'])+[more['marks'][8]]
        F,fit=fit_objects(views)
        self.assertEqual((fit['matches'],fit['left']),(8,[3]))

    def test_honest_clicks_a_few_pixels_off_are_accepted(self):
        accepted=0
        for seed in range(20):
            points=objects(10,seed)
            rng=np.random.default_rng(100+seed)
            views=[dict(size=SIZE,marks=[tuple(map(float,p)) for p in camera.pixels(points)+rng.normal(0,6,(10,2))])
                   for camera in (A,B)]
            try:
                fit_any(views)
                accepted+=1
            except ValueError:
                pass
        self.assertGreaterEqual(accepted,19)

    def test_mixed_up_numbers_are_rejected(self):
        views=clicked(objects(10,5),5)
        views[1]['marks']=views[1]['marks'][3:]+views[1]['marks'][:3]
        with self.assertRaisesRegex(ValueError,'disagree|line up'):
            fit_objects(views)

    def test_count_limits(self):
        for count in (7,17):
            with self.assertRaises(ValueError):
                fit_objects(clicked(objects(count,6),6))


class ChoiceTests(TestCase):
    def test_few_details_on_one_surface_keep_the_flat_mapping(self):
        wall=np.array([(x,3.4,z) for x,z in ((.6,.5),(3.2,.6),(3.,2.),(.9,1.9),(2.,1.2))])
        matrices,F,fit=fit_any(clicked(wall,1,0))
        self.assertIsNone(F)
        self.assertEqual(fit['model'],'Perspective')
        target=B.pixels((1.5,3.4,1.5))[0]
        self.assertLess(dist(project(matrices[0],A.pixels((1.5,3.4,1.5))[0]),target),1)

    def test_details_at_different_depths_ask_for_more_instead_of_failing(self):
        points=objects(8,7)
        for count in (5,6,7):
            with self.assertRaisesRegex(ValueError,f'Match {8-count} more .*{count} of 8'):
                fit_any(clicked(points[:count],7))
        matrices,F,fit=fit_any(clicked(points,7))
        self.assertIsNone(matrices)
        self.assertEqual(fit['model'],'Objects')
        self.assertEqual(np.array(F).shape,(3,3))

    def test_many_details_on_one_surface_use_all_of_them(self):
        wall=np.array([(x,3.4,z) for x in (.6,1.5,2.4,3.3) for z in (.5,1.2,2.)])[:10]
        matrices,F,fit=fit_any(clicked(wall,2,0))
        self.assertIsNone(F)
        self.assertEqual((fit['matches'],fit['model']),(10,'Perspective'))

    def test_repeated_or_missing_points(self):
        views=clicked(objects(8,8),8)
        for view in views:
            view['marks'][3]=tuple(v+2 for v in view['marks'][2])
        with self.assertRaisesRegex(ValueError,'Spread'):
            fit_any(views)
        with self.assertRaises(ValueError):
            fit_any([dict(size=SIZE,marks=[(1,1),(50,50)])]*2)

    def test_details_that_line_up_in_one_view_only_are_not_refused(self):
        # One detail directly behind another as the first camera sees it.
        points=objects(9,8)
        ray=points[2]-A.c
        points[3]=A.c+ray*1.35
        self.assertTrue(B.sees(points[3])[0])
        views=clicked(points,8,1.)
        self.assertLess(dist(views[0]['marks'][2],views[0]['marks'][3]),10)
        self.assertGreater(dist(views[1]['marks'][2],views[1]['marks'][3]),30)
        matrices,F,fit=fit_any(views)
        self.assertEqual((fit['matches'],fit['model']),(9,'Objects'))
        with self.assertRaisesRegex(ValueError,'Match 3 more .*5 of 8'):
            fit_any([dict(v,marks=v['marks'][:5]) for v in views])

    def test_a_tested_detail_lies_on_the_line_drawn_in_the_other_view(self):
        F,_=fit_objects(clicked(objects(12,2),2,0))
        detail=(1.4,2.1,1.1)
        a,b=A.pixels(detail)[0],B.pixels(detail)[0]
        for ends,target in ((sight(F,a,SIZE),b),(sight(F,b,SIZE,reverse=True),a)):
            (x0,y0),(x1,y1)=ends
            gap=abs((x1-x0)*(target[1]-y0)-(y1-y0)*(target[0]-x0))/dist(*ends)
            self.assertLess(gap,3)
            self.assertTrue(all(0<=x<SIZE[0] and 0<=y<SIZE[1] for x,y in ends))


class TrailTests(TestCase):
    def test_follows_one_person_back_from_the_crossing(self):
        seen=Heads()
        for k in range(20):
            t=5+k*.08
            seen.observe(t,[(300+6*k,200,340+6*k,330),(600-5*k,180,650-5*k,340)])
        trail=seen.trail(320+6*19,330)
        self.assertEqual(len(trail),20)
        self.assertEqual(trail[-1],(round(5+19*.08,3),434.0,200.0))
        self.assertTrue(all(b[1]-a[1]==6 for a,b in zip(trail,trail[1:])))
        self.assertEqual(seen.trail(100,100),())

    def test_forgets_old_frames_and_stops_at_a_long_gap(self):
        seen=Heads()
        seen.observe(1,[(100,100,140,220)])
        seen.observe(1.9,[(104,100,144,220)])
        seen.observe(2.0,[(106,100,146,220)])
        self.assertEqual(len(seen.trail(126,220)),2)
        seen.observe(9,[(106,100,146,220)])
        self.assertEqual(len(seen.frames),1)

    def test_the_same_person_stays_on_the_line_and_another_does_not(self):
        F,_=fit_objects(clicked(objects(12,2),2))
        times=np.arange(10,11.2,.08)
        first=walk((1.,1.2,1.7),(.9,.5,0),times-10,A)
        # The second camera reads its frames 40 ms later and at its own moments.
        same=walk((1.,1.2,1.7),(.9,.5,0),times-10+.03,B)
        same=tuple((round(t+.03,3),x,y) for t,x,y in same)
        other=walk((2.6,2.6,1.6),(-.8,-.3,0),times-10,B)
        self.assertLess(trail_gap(F,first,same,(SIZE,SIZE)),1)
        self.assertGreater(trail_gap(F,first,other,(SIZE,SIZE)),1)
        late=tuple((t+5,x,y) for t,x,y in same)
        self.assertEqual(trail_gap(F,first,late,(SIZE,SIZE)),inf)
        self.assertEqual(trail_gap(F,first,(),(SIZE,SIZE)),inf)


def layout(i,j,cameras,seed=2):
    views=clicked(objects(12,seed,cameras=cameras),seed,cameras=cameras)
    F,fit=fit_objects(views)
    return dict(ids=[i,j],views=views,landmarks=True,objects=True,fundamental=F,fit=fit,areas=[])


def crossing(camera,view,start,velocity,stamp=10.9,inside=True,shift=0.):
    times=np.arange(stamp-1.2,stamp+.001,.08)
    trail=tuple((round(float(t),3),x,y) for (t,x,y) in walk(start,velocity,times-times[0]+shift,view))
    trail=tuple((round(float(t),3),x,y) for t,(_,x,y) in zip(times,trail))
    return Event(camera,stamp,inside,(0,0),trail)


class TotalTests(TestCase):
    def setUp(self):
        self.maps=Maps([1,2],[layout(1,2,(A,B))])

    def test_one_person_seen_by_two_cameras_counts_once(self):
        a=crossing(1,A,(1.,1.2,1.7),(.9,.5,0))
        b=crossing(2,B,(1.,1.2,1.7),(.9,.5,0),stamp=11.1,shift=.2)
        found=groups([a,b],self.maps)
        self.assertEqual(len(found),1)
        self.assertEqual(len(found[0][0]),2)

    def test_different_people_directions_or_missing_trails_stay_apart(self):
        a=crossing(1,A,(1.,1.2,1.7),(.9,.5,0))
        for b in (crossing(2,B,(2.8,2.7,1.6),(-.8,-.3,0)),
                  crossing(2,B,(1.,1.2,1.7),(.9,.5,0),inside=False),
                  Event(2,10.9,True,(0,0))):
            self.assertEqual(len(groups([a,b],self.maps)),2)

    def test_two_people_and_two_cameras_give_two(self):
        events=[crossing(1,A,(1.,1.2,1.7),(.9,.5,0)),crossing(2,B,(1.,1.2,1.7),(.9,.5,0)),
                crossing(1,A,(3.,2.8,1.75),(-.7,-.6,0)),crossing(2,B,(3.,2.8,1.75),(-.7,-.6,0))]
        found=groups(events,self.maps)
        self.assertEqual(sorted(len(g) for g,_ in found),[2,2])

    def test_three_cameras_without_a_middle_shortcut(self):
        maps=Maps([1,2,3],[layout(1,2,(A,B)),layout(2,3,(B,C),seed=3)])
        self.assertEqual(maps.apart,[(1,3)])
        a=crossing(1,A,(1.,1.2,1.7),(.9,.5,0))
        c=crossing(3,C,(1.,1.2,1.7),(.9,.5,0))
        self.assertEqual(len(groups([a,c],maps)),2)
        b=crossing(2,B,(1.,1.2,1.7),(.9,.5,0))
        self.assertEqual(sorted(len(g) for g,_ in groups([a,b],maps)),[2])
        with self.assertRaises(ValueError):
            Maps([1,2,3],[layout(1,2,(A,B))])

    def test_drawings_are_not_copied_across_an_object_match(self):
        self.assertEqual(projection.routes([Mock(layout=layout(1,2,(A,B)))]),{})


class PanelTests(TestCase):
    def panel(self):
        cv=Mock(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4)
        panel=Panel(cv,*SIZE)
        panel.command(('landmarks','t'))
        return panel,cv

    def click(self,panel,x,y):
        panel.command(('mouse',[x/959,y/539]*2))

    def test_default_limit_is_still_five_and_can_be_raised(self):
        panel,_=self.panel()
        for k in range(7):
            self.click(panel,100+80*k,200)
        self.assertEqual(len(panel.marks),5)
        panel.command(('landmarks','t'))
        panel.command(('mark-limit',('other',16)))
        self.assertEqual(panel.mark_limit,5)
        panel.command(('mark-limit',('t',16)))
        for k in range(9):
            self.click(panel,100+80*k,200)
        self.assertEqual(len(panel.marks),9)
        self.assertIsNone(panel.probe)

    def test_test_mode_shows_a_line_instead_of_adding_a_point(self):
        panel,cv=self.panel()
        panel.command(('mark-limit',('t',16)))
        for k in range(8):
            self.click(panel,100+80*k,200)
        panel.command(('probe-mode',('t',True)))
        self.click(panel,400,300)
        self.assertEqual(len(panel.marks),8)
        self.assertEqual(panel.probe,(400,300))
        panel.command(('ray',('t',((0,10),(959,400)))))
        panel.draw(Mock(),[],'test')
        self.assertIn(((0,10),(959,400)),[call.args[1:3] for call in cv.line.call_args_list])
        panel.command(('dot',('t',(5,5))))
        self.assertIsNone(panel.ray)
        panel.command(('probe-mode',('t',False)))
        self.click(panel,500,300)
        self.assertEqual(len(panel.marks),9)

    def test_crossings_carry_a_head_trail_only_when_asked(self):
        panel=Panel(Mock(),*SIZE)
        panel.counter.events=[(True,500,150)]
        plain=boundary_events(panel,'primary')
        self.assertEqual(len(plain[0]),2)
        seen=Heads()
        seen.observe(3,[(480,40,520,150)])
        rich=boundary_events(panel,'primary',seen.trail)
        self.assertEqual(rich[0][:2],plain[0])
        self.assertEqual(rich[0][2],((3,500.0,40.0),))


class WizardTests(TestCase):
    def setUp(self):
        folder=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.now=10
        self.path=Path(folder.name)/'objects.db'
        self.f=f=Fleet(self.path,booth_profiles(),True,clock=lambda:self.now)
        self.addCleanup(f.close)
        self.a=f.alignment
        f.display=Mock()
        for i in (1,2):
            f.db.execute('INSERT INTO runs(id,location,started) VALUES(?,?,100)',(i,i))
            f.running[i]=dict(id=i,dims=SIZE,drawing=None,commands=deque(),stop=None,last=10,process=None)
        self.views=clicked(objects(10,2),2)

    def action(self,action,**values):
        self.a.apply(dict(revision=self.a.revision,action=action,**values))

    def mark(self,count):
        for camera,view in zip((1,2),self.views):
            self.a.message(camera,'marks',self.a.revision,view['marks'][:count])

    def sent(self,camera,name):
        return [value for action,value in self.f.running[camera]['commands'] if action==name]

    def test_any_objects_can_be_matched_tested_and_saved(self):
        self.action('begin',ids=[1,2],runs=[1,2],method='landmarks')
        self.assertEqual(self.sent(1,'mark-limit'),[(self.a.revision,16)])
        self.mark(5)
        draft=self.a.state()['draft']
        self.assertIsNone(draft['fit'])
        self.assertIn('Match 3 more',draft['issue'])
        with self.assertRaises(ValueError):
            self.action('test',enabled=True)
        with self.assertRaises(ValueError):
            self.action('apply',confirmed=True,count=5)
        self.mark(10)
        draft=self.a.state()['draft']
        self.assertEqual((draft['fit']['model'],draft['fit']['matches'],draft['issue']),('Objects',10,''))
        self.assertFalse(draft['testing'])
        self.action('test',enabled=True)
        self.assertTrue(self.a.state()['draft']['testing'])
        self.assertEqual(self.sent(2,'probe-mode'),[(self.a.revision,True)])
        detail=(1.4,2.1,1.1)
        point=tuple(map(round,A.pixels(detail)[0]))
        self.a.message(1,'probe',self.a.revision,point)
        self.assertEqual(self.sent(1,'dot'),[(self.a.revision,point)])
        (x0,y0),(x1,y1)=self.sent(2,'ray')[0][1]
        target=B.pixels(detail)[0]
        self.assertLess(abs((x1-x0)*(target[1]-y0)-(y1-y0)*(target[0]-x0))/dist((x0,y0),(x1,y1)),12)
        self.action('apply',confirmed=True,count=10)
        plan=self.a.state()['plan']
        self.assertTrue(plan['objects'] and plan['landmarks'])
        self.assertNotIn('fundamental',plan)
        self.assertTrue(self.a.state()['plans'][0]['objects'])
        self.assertFalse(self.f.projections.targets)

    def test_one_imprecise_click_is_left_out_and_does_not_block_saving(self):
        self.action('begin',ids=[1,2],runs=[1,2],method='landmarks')
        x,y=self.views[1]['marks'][3]
        self.views[1]['marks'][3]=(x+70,y+90)
        self.mark(8)
        draft=self.a.state()['draft']
        self.assertIsNone(draft['fit'])
        self.assertRegex(draft['issue'],'Point 4 does not line up.*Click one more matching detail')
        self.mark(10)
        draft=self.a.state()['draft']
        self.assertEqual((draft['fit']['matches'],draft['fit']['left'],draft['issue']),(9,[4],''))
        with self.assertRaises(ValueError):
            self.action('apply',confirmed=True,count=10)
        self.action('apply',confirmed=True,count=9)
        layout=self.a.layout
        expected=[[p for k,p in enumerate(view['marks']) if k!=3] for view in self.views]
        self.assertEqual([[tuple(p) for p in view['marks']] for view in layout['views']],
                         [[tuple(p) for p in marks] for marks in expected])
        self.assertEqual((layout['fit']['matches'],'left' in layout['fit']),(9,False))
        # The saved pair is the one the remaining nine details describe.
        F,fit=fit_objects(layout['views'])
        self.assertEqual(fit['matches'],9)
        self.assertNotIn('left',fit)

    def test_saved_object_match_merges_the_combined_total_after_a_restart(self):
        self.action('begin',ids=[1,2],runs=[1,2],method='landmarks')
        self.mark(10)
        self.action('apply',confirmed=True,count=10)
        self.action('booth-start',ids=[1,2],runs=[1,2],source='primary',confirmed=True)
        booth=self.f.booth
        self.assertTrue(self.f.state(1)['booth']['objects'])
        a=crossing(1,A,(1.,1.2,1.7),(.9,.5,0),stamp=9.9)
        b=crossing(2,B,(1.,1.2,1.7),(.9,.5,0),stamp=9.9)
        stranger=crossing(2,B,(2.8,2.7,1.6),(-.8,-.3,0),stamp=9.95)
        booth.receive(1,booth.key,9.9,[(True,(10,10),a.trail)])
        booth.receive(2,booth.key,9.95,[(True,(700,90),b.trail),(True,(300,90),stranger.trail)])
        self.now=12.4
        booth.advance()
        state=self.f.state(1)['booth']
        self.assertEqual((state['entered'],state['merged']),(2,1))
        again=Fleet(self.path,booth_profiles(),True)
        try:
            self.assertTrue(again.booth.maps.lines)
            self.assertTrue(again.state(1)['booth']['objects'])
        finally:
            again.close()
