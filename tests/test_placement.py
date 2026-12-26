"""People placed on the booth map from two cameras matched by objects. Nothing at ground level is used."""
from collections import deque
import json
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

import numpy as np

from app import Panel
from dashboard import booth_profiles
from fleet import Fleet
from health import foot_samples
import placement
from placement import Placement, build, fingerprint
from test_sightline import A, B, SIZE, clicked, layout, objects
from venue import DEFAULT, PairMap, registrations, validate


ROOM=[400,400]      # the simulated room in cm


def spot(x,y):
    """Where a position in the room, in metres, is on a plan drawn as seen from above."""
    return x*100,ROOM[1]-y*100
BOOTH=[[150,60],[390,60],[390,340],[150,340]]


def marked(details,numbers,shift=None):
    """Map positions of some numbered details, as a person would click them."""
    shift=shift or {}
    return {str(n):[round(float(details[n-1][0])*100+shift.get(n,0),1),round(ROOM[1]-float(details[n-1][1])*100,1)]
            for n in numbers}


def tops(people,order=None):
    """Box tops of the same people in both cameras."""
    people=np.atleast_2d(people)
    second=people if order is None else people[list(order)]
    return ([(float(x),float(y),False) for x,y in A.pixels(people)],
            [(float(x),float(y),False) for x,y in B.pixels(second)])


class PlacementTests(TestCase):
    def setUp(self):
        placement.LEVELS.clear()
        placement.BUILT.clear()
        self.details=objects(12,2)
        self.layout=layout(1,2,(A,B))
        self.place=Placement(self.layout,marked(self.details,(1,3,5,7,9,11)),ROOM)

    def together(self,first,second,now=0.):
        """Positions for heads both cameras see. Each camera reports the same ones."""
        a,b=self.place.locate(first,second,now)
        self.assertEqual(sorted(a),sorted(b))
        return a

    def learn(self):
        for k in range(placement.LEARN+3):
            self.together(*tops((1.+.1*k,1.6+.05*k,1.7)),now=k*.1)
        self.assertIsNotNone(self.place.level())

    def test_heads_seen_by_both_cameras_land_on_the_map(self):
        errors=[]
        for x in np.arange(.6,3.5,.4):
            for y in np.arange(.8,3.2,.4):
                for height in (1.55,1.8):
                    person=(x,y,height)
                    if A.sees(person)[0] and B.sees(person)[0]:
                        found=self.together(*tops(person))
                        self.assertEqual(len(found),1)
                        errors.append(dist(found[0][0],spot(x,y)))
        errors.sort()
        self.assertGreater(len(errors),40)
        self.assertLess(errors[len(errors)//2],15)
        self.assertLess(errors[-1],60)
        self.assertEqual((self.place.quality['model'],self.place.quality['matches']),('Objects',6))

    def test_details_at_similar_heights_or_stacked_still_place_people(self):
        low=sorted(range(1,13),key=lambda n:self.details[n-1][2])[:5]
        place=Placement(self.layout,marked(self.details,low),ROOM)
        found=place.locate(*tops((2.2,2.,1.7)))
        self.assertLess(dist(found[0][0][0],(220,200)),35)
        # Two details may share one map position, one above the other.
        floor=marked(self.details,(1,3,5,7,9))
        floor['11']=floor['1']
        with self.assertRaisesRegex(ValueError,'Detail (1|11) is'):
            Placement(self.layout,floor,ROOM)

    def test_two_people_reported_in_a_different_order(self):
        people=np.array([(1.2,1.4,1.7),(2.6,2.4,1.62)])
        found=self.together(*tops(people,(1,0)))
        self.assertEqual(len(found),2)
        for person in people:
            self.assertLess(min(dist(p,spot(*person[:2])) for p,_ in found),30)

    def test_nobody_is_placed_from_one_camera_before_head_level_is_known(self):
        first,second=tops((1.5,1.8,1.7))
        self.assertEqual(self.place.locate(first,[]),[[],[]])
        self.assertEqual(self.place.locate(None,second),[[],[]])
        other=tops((2.9,1.,1.2))[1]
        self.assertEqual(self.place.locate(first,other),[[],[]])

    def test_one_camera_places_a_person_once_head_level_is_known(self):
        self.learn()
        errors=[]
        for x in np.arange(.8,3.3,.5):
            for y in np.arange(1.,2.8,.4):
                first,second=tops((x,y,1.7))
                for which,rows in enumerate((self.place.locate(first,None,9.),self.place.locate(None,second,9.))):
                    self.assertEqual(rows[1-which],[])
                    errors.extend(dist(p,spot(x,y)) for p,_ in rows[which])
        errors.sort()
        self.assertGreater(len(errors),30)
        self.assertLess(errors[len(errors)//2],20)
        self.assertLess(errors[-1],70)
        # Different people in the two views: each camera places its own.
        first,other=tops((1.5,1.8,1.7))[0],tops((2.9,1.,1.7))[1]
        a,b=self.place.locate(first,other,9.)
        self.assertLess(dist(a[0][0],spot(1.5,1.8)),40)
        self.assertLess(dist(b[0][0],spot(2.9,1.)),40)

    def test_a_line_of_sight_that_runs_nearly_level_is_not_used(self):
        self.learn()
        far=(3.6,3.4,1.7)       # about 5 m from the first camera, 3.4 m from the second
        first,second=tops(far)
        self.assertEqual(self.place.locate(first,None,9.),[[],[]])
        self.assertEqual(len(self.place.locate(None,second,9.)[1]),1)
        self.assertFalse(self.place.alone(spot(3.6,3.4),0))
        self.assertTrue(self.place.alone(spot(3.6,3.4),1))

    def test_a_short_person_keeps_their_own_height_after_leaving_the_shared_view(self):
        self.learn()
        child=1.3
        # Seen by both cameras, then only by the first one as they walk on.
        for k in range(4):
            self.together(*tops((1.2+.1*k,1.8,child)),now=20+k*.1)
        errors=[]
        for k in range(4,14):
            x=1.2+.1*k
            rows=self.place.locate(tops((x,1.8,child))[0],[],20+k*.1)[0]
            self.assertEqual(len(rows),1)
            errors.append(dist(rows[0][0],spot(x,1.8)))
        self.assertLess(max(errors),25)
        # A stranger of the same height who was never measured is placed at the usual level, further off.
        rows=self.place.locate(tops((2.6,1.8,child))[0],[],40.)[0]
        self.assertGreater(dist(rows[0][0],spot(2.6,1.8)),40)

    def test_a_wrong_first_head_height_is_corrected_by_later_people(self):
        # A small child is the first person through, then adults far taller than the range around them.
        for k in range(placement.LEARN+3):
            self.together(*tops((1.+.1*k,1.8,.9)),now=k*.1)
        child=self.place.level()
        first=self.place.locate(*tops((2.,1.8,1.85)),now=5.)[0]
        self.assertFalse(first and dist(first[0][0],spot(2.,1.8))<25)     # not yet trusted as one person
        for k in range(40):
            self.place.locate(*tops((1.+.05*k,1.9,1.85)),now=6+k*.1)
        self.assertLess(self.place.level(),child-80)        # the usual level moved up to the adults
        found=self.together(*tops((2.,1.8,1.85)),now=20.)
        self.assertEqual(len(found),1)
        self.assertLess(dist(found[0][0],spot(2.,1.8)),25)

    def test_a_wrong_saved_head_height_is_replaced_once_people_are_seen(self):
        self.learn()
        true=self.place.level()
        placement.LEVELS.clear()
        again=Placement(self.layout,marked(self.details,(1,3,5,7,9,11)),ROOM)
        again.seed=true+200
        self.assertEqual(again.locate(*tops((2.,1.8,1.7)),now=1.),[[],[]])
        for k in range(placement.LEARN):
            again.locate(*tops((1.+.1*k,1.6+.05*k,1.7)),now=2+k*.1)
        self.assertAlmostEqual(again.level(),true,delta=8)
        self.assertEqual(len(again.locate(*tops((2.,1.8,1.7)),now=9.)[0]),1)

    def test_occasional_wrong_pairings_do_not_move_the_usual_head_height(self):
        self.learn()
        usual=self.place.level()
        for k in range(8):
            self.place.heights.append(usual+150+20*k)       # stray levels from two different people paired by chance
        for k in range(20):
            self.together(*tops((1.+.1*k,1.7,1.72)),now=30+k*.1)
        self.assertAlmostEqual(self.place.level(),usual,delta=8)

    def test_staff_flag_follows_the_person(self):
        first,second=tops((1.5,1.8,1.7))
        second=[(*second[0][:2],True)]
        self.assertEqual([flag for _,flag in self.together(first,second)],[True])
        self.learn()
        self.assertEqual([flag for _,flag in self.place.locate(None,second,9.)[1]],[True])

    def test_usual_head_level_settles_side_by_side_people(self):
        # Two people level with each other along the line between the cameras sit on each
        # other's lines. Earlier single sightings teach the usual head level, which tells them apart.
        self.learn()
        people=np.array([(1.3,2.,1.7),(2.5,2.,1.7)])
        for order in ((0,1),(1,0)):
            found=self.together(*tops(people,order),now=30.)
            self.assertEqual(len(found),2)
            for person in people:
                self.assertLess(min(dist(p,spot(*person[:2])) for p,_ in found),30)

    def test_map_position_appears_at_head_level_in_each_camera(self):
        self.learn()
        for which,camera in enumerate((A,B)):
            self.assertLess(dist(self.place.pixel(spot(2.,1.8),which),camera.pixels((2.,1.8,1.7))[0]),25)

    def test_wrong_or_too_few_map_marks_are_refused(self):
        with self.assertRaisesRegex(ValueError,'Detail 5 is \\d+ cm'):
            Placement(self.layout,marked(self.details,(1,3,5,7,9,11),{5:170}),ROOM)
        with self.assertRaisesRegex(ValueError,'at least 4'):
            Placement(self.layout,marked(self.details,(1,3,5)),ROOM)
        with self.assertRaisesRegex(ValueError,'Spread'):
            Placement(self.layout,{str(n):[100+n,100] for n in (1,3,5,7)},ROOM)
        with self.assertRaisesRegex(ValueError,'changed'):
            Placement(self.layout,{**marked(self.details,(1,3,5,7)),'14':[10,10]},ROOM)

    def test_a_plan_seen_from_above_puts_heads_above_the_details(self):
        # Along the plan's downward direction a head at 1.7 m sits higher than the typical detail.
        self.learn()
        self.assertTrue(self.place.Rm[2]@np.array([0,1.,0])>0)
        self.assertLess(self.place.level(),self.place.base)

    def test_matching_the_pair_again_changes_its_fingerprint(self):
        again=dict(self.layout,views=[dict(v,marks=[(x+1,y) for x,y in v['marks']]) for v in self.layout['views']])
        self.assertNotEqual(fingerprint(self.layout),fingerprint(again))
        stored=dict(self.layout,views=[dict(size=list(v['size']),marks=[list(p) for p in v['marks']])
                                         for v in self.layout['views']])
        self.assertEqual(fingerprint(self.layout),fingerprint(stored))
        floor=marked(self.details,(1,3,5,7))
        self.assertIs(build(self.layout,floor,ROOM),build(stored,floor,ROOM))


class RegistrationTests(TestCase):
    def setUp(self):
        placement.LEVELS.clear()
        placement.BUILT.clear()
        self.details=objects(12,2)
        self.layout=layout(1,2,(A,B))
        entry=dict(match=fingerprint(self.layout),floor=marked(self.details,(1,3,5,7,9,11)))
        self.plan=validate(dict(DEFAULT,size=ROOM,boundary=BOOTH,cameras=[1,2],objects={'1-2':entry}),{1:{},2:{}})

    def test_both_cameras_of_the_pair_report_to_the_map(self):
        maps=registrations(self.plan,[Mock(layout=self.layout)])
        self.assertEqual(set(maps),{1,2})
        self.assertTrue(all(isinstance(m,PairMap) for m in maps.values()))
        self.assertIs(maps[1].place,maps[2].place)
        self.assertEqual((maps[1].partner,maps[2].partner),(2,1))
        self.assertEqual(maps[1].size,list(SIZE))
        for i in (1,2):
            self.assertTrue(maps[i].visible((230,200)))
            self.assertFalse(maps[i].visible((230,-900)))
            self.assertIsNone(maps[i].at((400,300)))
            # The booth outline is drawn in both previews at head level.
            self.assertTrue(any(kind=='boundary' for kind,_,_ in maps[i].overlay(self.plan)))
            low,high=maps[i].span(BOOTH[3],BOOTH[2])
            self.assertLess(low,high)

    def test_single_camera_coverage_appears_once_head_level_is_known(self):
        maps=registrations(self.plan,[Mock(layout=self.layout)])
        # Shown to the first camera only: its partner's region is shrunk to nothing here.
        maps[1].other=(0,0,1,1)
        self.assertFalse(maps[1].visible(spot(1.5,1.8)))
        for k in range(placement.LEARN+3):
            maps[1].place.locate(*tops((1.+.1*k,1.6+.05*k,1.7)),now=k*.1)
        self.assertTrue(maps[1].visible(spot(1.5,1.8)))

    def test_a_camera_with_its_own_map_keeps_it(self):
        own=dict(size=list(SIZE),image=[[100,100],[800,120],[820,480],[90,460]],floor=[[20,20],[380,20],[380,380],[20,380]])
        maps=registrations(dict(self.plan,anchors={'1':own}),[Mock(layout=self.layout)])
        self.assertNotIsInstance(maps[1],PairMap)
        self.assertIsInstance(maps[2],PairMap)

    def test_a_pair_matched_again_or_removed_is_no_longer_placed(self):
        again=dict(self.layout,views=[dict(v,marks=[(x+1,y) for x,y in v['marks']]) for v in self.layout['views']])
        self.assertEqual(registrations(self.plan,[Mock(layout=again)]),{})
        self.assertEqual(registrations(self.plan,[]),{})
        flat=dict(self.layout,objects=False)
        self.assertEqual(registrations(self.plan,[Mock(layout=flat)]),{})

    def test_saved_plans_from_before_and_removed_cameras(self):
        old={k:v for k,v in DEFAULT.items() if k!='objects'}
        self.assertEqual(validate(old,{})['objects'],{})
        self.assertEqual(validate(dict(self.plan,cameras=[1]),{1:{},2:{}})['objects'],{})
        for bad in ({'2-1':self.plan['objects']['1-2']},{'1-2':dict(match='x',floor={})},
                    {'1-2':dict(self.plan['objects']['1-2'],floor={'1':[10,10]})},
                    {'1-2':dict(self.plan['objects']['1-2'],floor={str(n):[9999,10] for n in range(1,6)})}):
            with self.assertRaises(ValueError):
                validate(dict(self.plan,objects=bad),{1:{},2:{}})

    def test_box_tops_are_reported_only_when_asked(self):
        boxes=[(100,50,160,300)]
        self.assertEqual(len(foot_samples(None,boxes,'')[0]),3)
        sample=foot_samples(None,boxes,'',True)[0]
        self.assertEqual(sample[:3],foot_samples(None,boxes,'')[0])
        self.assertEqual(sample[3:],(130,50))

    def test_saved_details_show_by_number_and_cannot_be_edited(self):
        cv=Mock(EVENT_LBUTTONDOWN=1,EVENT_LBUTTONUP=4)
        panel=Panel(cv,*SIZE)
        panel.command(('landmarks','t'))
        panel.command(('pinned',('other',[[10,10]])))
        self.assertEqual(panel.marks,[])
        panel.command(('pinned',('t',[[100,120],[300,200],[500,90]])))
        self.assertEqual(panel.marks,[(100,120),(300,200),(500,90)])
        panel.command(('mouse',[.5,.5,.5,.5]))
        panel.command(('unmark','t'))
        self.assertEqual(len(panel.marks),3)
        self.assertIsNone(panel.probe)
        panel.draw(Mock(),[],'test')
        self.assertIn('booth map',panel.message)
        panel.command(('landmarks','u'))
        self.assertFalse(panel.pinned)


class LiveMapTests(TestCase):
    def setUp(self):
        placement.LEVELS.clear()
        placement.BUILT.clear()
        folder=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'map.db'
        self.now=10.
        self.f=f=Fleet(self.path,booth_profiles(),True,clock=lambda:self.now)
        self.addCleanup(f.close)
        f.display=Mock()
        for i in (1,2):
            f.db.execute('INSERT INTO runs(id,location,started) VALUES(?,?,100)',(i,i))
            f.running[i]=dict(id=i,dims=SIZE,drawing=None,commands=deque(),stop=None,last=10,process=None)
        self.v=f.venue
        self.details=objects(10,2)
        self.views=clicked(self.details,2)
        a=f.alignment
        a.apply(dict(revision=a.revision,action='begin',ids=[1,2],runs=[1,2],method='landmarks'))
        for camera,view in zip((1,2),self.views):
            a.message(camera,'marks',a.revision,view['marks'])
        a.apply(dict(revision=a.revision,action='apply',confirmed=True,count=10))
        self.event('save',plan=dict(self.v.plan,size=ROOM,boundary=BOOTH,cameras=[1,2]))

    def event(self,action,**fields):
        return self.v.command(dict(action=action,event=self.v.key,revision=self.v.revision,**fields))

    def sent(self,camera,name):
        return [value for action,value in self.f.running[camera]['commands'] if action==name]

    def place(self,numbers=(1,2,4,6,8,10),shift=None):
        self.event('place',pair=[1,2],runs=[1,2])
        mark=self.v.mark
        self.event('register',camera=mark['camera'],run=mark['run'],floor=marked(self.details,numbers,shift))

    def walk(self,xs,y=2.,height=1.7,only=None):
        """One person seen by both cameras, or by one of them while the other sees nobody."""
        for n,x in enumerate(xs):
            self.now+=.18
            for i,camera in ((1,A),(2,B)):
                self.f.running[i]['last']=self.now
                rows=[(float(u),float(v)+200,False,float(u),float(v)) for u,v in camera.pixels(np.array([(x,y,height)]))]
                self.v.observe(i,self.v.revision,self.now-.1,rows if only in (None,i) else [])
            self.v.tick()

    def test_marking_details_on_the_map_places_both_cameras(self):
        state=self.v.state()
        self.assertEqual(state['pairs'],[dict(ids=[1,2],count=10,marked=0,stale=False,placed=False,level=False)])
        self.assertEqual(state['maps'],{})
        with self.assertRaises(ValueError):
            self.event('start')
        self.event('place',pair=[1,2],runs=[1,2])
        mark=self.v.mark
        self.assertEqual(mark['objects']['count'],10)
        for camera,view in zip((1,2),self.views):
            self.assertEqual(self.sent(camera,'landmarks')[-1],mark['token'])
            token,dots=self.sent(camera,'pinned')[0]
            self.assertEqual((token,len(dots)),(mark['token'],10))
            self.assertLess(dist(dots[3],view['marks'][3]),1)
            with self.assertRaises(ValueError):
                self.f.edit_spot(camera,camera,('primary',None))
        token=dict(camera=mark['camera'],run=mark['run'])
        with self.assertRaisesRegex(ValueError,'at least 4'):
            self.event('register',**token,floor=marked(self.details,(1,2,4)))
        with self.assertRaisesRegex(ValueError,'Detail 4 is'):
            self.event('register',**token,floor=marked(self.details,(1,2,4,6,8,10),{4:180}))
        with self.assertRaises(ValueError):
            self.event('register',**token,floor=marked(self.details,(1,2,4,6))|{'11':[10,10]})
        self.assertIsNotNone(self.v.mark)
        self.event('register',**token,floor=marked(self.details,(1,2,4,6,8,10)))
        self.assertIsNone(self.v.mark)
        self.assertEqual([self.sent(i,'mark')[-1] for i in (1,2)],[None,None])
        state=self.v.state()
        self.assertEqual(state['pairs'],[dict(ids=[1,2],count=10,marked=6,stale=False,placed=True,level=False)])
        self.assertEqual({i:(m['fit']['model'],m['fit']['partner'],m['ready'],m['visible']) for i,m in state['maps'].items()},
                         {1:('Objects',2,True,True),2:('Objects',1,True,True)})
        self.assertTrue(all(self.f.running[i]['venue']['heads'] for i in (1,2)))
        self.assertTrue(all(any(i in cell for cell in state['grid']) for i in (1,2)))

    def test_setup_fingerprints_cover_a_placed_pair(self):
        # The observer check and daily startup fingerprint every camera's map, pairs included.
        import rehearsal
        self.place()
        first=rehearsal.setup(self.v)
        self.assertEqual(first,rehearsal.setup(self.v))
        self.assertTrue(all(isinstance(m.forward,str) and m.forward for m in self.v.maps.values()))
        # A check on record makes every state read compare against the current setup.
        self.f.db.execute('INSERT INTO show_checks VALUES(?,?,?)',(self.v.key,1,json.dumps({'_setup':first})))
        self.assertEqual([p['placed'] for p in self.v.state()['pairs']],[True])
        self.place(numbers=(1,2,3,5,7,9))
        self.assertNotEqual(rehearsal.setup(self.v),first)

    def test_cancel_and_a_stopped_camera_end_marking(self):
        self.event('place',pair=[1,2],runs=[1,2])
        self.event('cancel',camera=1,run=1)
        self.assertIsNone(self.v.mark)
        self.event('place',pair=[2,1],runs=[1,2])
        self.v.finish(2)
        self.assertIsNone(self.v.mark)
        self.f.running[2]['dims']=(640,480)
        with self.assertRaisesRegex(ValueError,'changed size'):
            self.event('place',pair=[1,2],runs=[1,2])

    def test_a_walk_into_and_out_of_the_booth_counts_once(self):
        self.place()
        self.event('start')
        with self.assertRaisesRegex(ValueError,'not available'):
            self.v.start_map(True)
        xs=[.7+.08*n for n in range(26)]
        self.assertTrue(all(A.sees((x,2.,1.7))[0] and B.sees((x,2.,1.7))[0] for x in xs))
        self.walk(xs)
        dots=self.v.state()['dots']
        self.assertEqual(len(dots),1)
        self.walk(xs[::-1])
        self.walk([.7]*4)
        totals=self.v.today()
        self.assertEqual((totals['entered'],totals['departed']),(1,1))

    def test_a_person_only_one_camera_sees_is_counted_once_head_height_is_known(self):
        self.place()
        self.event('start')
        xs=[.7+.08*n for n in range(26)]
        # Before anyone has been seen by both cameras there is no head height to go by.
        self.walk(xs[:8],only=1)
        self.assertEqual(self.v.state()['dots'],[])
        self.assertFalse(self.v.state()['pairs'][0]['level'])
        # One person through the shared view teaches it.
        self.walk(xs)
        self.walk(xs[::-1])
        self.walk([.7]*4)
        self.now+=6
        self.v.tick()
        self.assertTrue(self.v.state()['pairs'][0]['level'])
        self.assertEqual(self.v.today()['entered'],1)
        # The next visitor is only ever seen by the first camera.
        self.walk(xs,only=1)
        dots=self.v.state()['dots']
        self.assertEqual(len(dots),1)
        self.assertLess(dist((dots[0]['x'],dots[0]['y']),(xs[-1]*100,200)),40)
        self.walk(xs[::-1],only=1)
        self.walk([.7]*4,only=1)
        totals=self.v.today()
        self.assertEqual((totals['entered'],totals['departed']),(2,2))

    def test_learned_head_height_is_kept_for_the_next_start(self):
        self.place()
        self.event('start')
        xs=[.7+.08*n for n in range(26)]
        self.walk(xs)
        self.now+=6
        self.walk(xs[::-1])
        level=next(iter(self.v.pairs.values())).place.level()
        self.assertIsNotNone(level)
        self.assertEqual(self.f.db.execute('SELECT count(*) FROM head_levels').fetchone()[0],1)
        self.event('pause')
        placement.LEVELS.clear()
        placement.BUILT.clear()
        other=Fleet(self.path,booth_profiles(),True)
        try:
            place=next(iter(other.venue.pairs.values())).place
            self.assertEqual(len(place.heights),0)
            self.assertAlmostEqual(place.level(),level,delta=3)
            self.assertTrue(other.venue.state()['pairs'][0]['level'])
        finally:
            other.close()

    def test_placement_survives_a_restart_and_ends_when_the_pair_is_matched_again(self):
        self.place()
        other=Fleet(self.path,booth_profiles(),True)
        try:
            self.assertEqual(set(other.venue.maps),{1,2})
            self.assertTrue(other.venue.pairs)
        finally:
            other.close()
        a=self.f.alignment
        key=next(iter(a.links))
        a.links[key].layout['views'][0]['marks'][0]=(5,5)
        self.v.refresh()
        self.assertEqual(self.v.maps,{})
        self.assertEqual(self.v.state()['pairs'],[dict(ids=[1,2],count=10,marked=0,stale=True,placed=False,level=False)])
