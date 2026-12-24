import json
from pathlib import Path
import unittest

from agreement import Agreement
from benchmark_pairs import setup
from counter import configured_counter
from fleet import Fleet
from passage import confirmations


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.floors = setup()
        self.begin()

    def begin(self, policy='guarded'):
        self.p = Agreement(dict(name='Booth',cameras=[1,2],policy=policy,
                                radius_cm=75,seconds=.8,boundary_match=True),self.floors)
        self.p.begin(1,0)

    def add(self, cam, stamp, xs=(), inside=True, proof=()):
        points = [self.floors[cam].reverse(x,4) for x in xs]
        self.p.add(cam,stamp,[(inside,u/720,v/540) for u,v in points],stamp,proof)

    def finish(self):
        for i in (1,2):
            self.add(i,3)
        return self.p.advance(3)

    def test_correspondence_prioritizes_nearby_walker(self):
        self.add(2,.6,[45])
        self.add(1,1,[45])
        self.add(2,1,[125,160])
        self.assertEqual(len(self.finish()),3)
        self.assertEqual(self.p.added,2)
        self.assertEqual(self.p.counts['enter']['paired'],1)

    def test_repeat_near_either_of_two_matched_walkers(self):
        for policy,expected in [('assist',3),('guarded',2)]:
            self.begin(policy)
            self.add(1,1,[50,130])
            self.add(2,1,[50,130])
            self.add(2,1.15,[54])
            self.assertEqual(len(self.finish()),expected)

    def test_second_supplement_cannot_reuse_the_first(self):
        self.add(1,1,[50])
        self.add(2,1,[50,115,119])
        self.assertEqual(len(self.finish()),2)
        self.assertEqual((self.p.added,self.p.held),(1,1))

    def test_reversal_and_unrelated_edge(self):
        self.add(1,1,[50])
        self.add(2,1,[50,115,275])
        self.add(2,1.2,[110],False)
        self.assertEqual(len(self.finish()),1)
        self.assertEqual(self.p.held,3)

    def test_crossing_must_have_support_from_the_right_camera_and_event(self):
        self.add(2,1,[50,110,175])
        self.add(1,1.4,proof=[(1,0)])
        self.add(2,1.45,proof=[(1,1),(1,1)])
        self.add(2,1.9,proof=[(1,2)])
        self.assertEqual(self.p.advance(1.9),[])
        [(event,tag)]=self.finish()
        self.assertEqual((tag,event.index),('sustained',1))
        self.assertEqual((self.p.recovered,self.p.held),(1,2))
        self.assertFalse(self.p.advance(3.1))

    def test_primary_crossing_cannot_be_counted_again_by_strong_confirmation(self):
        self.add(2,1,[50])
        self.add(2,1.5,proof=[(1,0)])
        self.add(1,1.7,[260])
        self.assertEqual(len(self.finish()),1)
        self.assertEqual(self.p.added,0)

    def test_fresh_session_forgets_confirmations(self):
        self.add(2,1,[50])
        self.p.begin(2,1.1)
        self.add(2,1.2,[50],proof=[(1,0)])
        self.assertEqual(self.finish(),[])
        self.assertEqual(self.p.held,1)

    def test_two_actual_travellers_at_same_position_after_window(self):
        self.add(2,.5,[50])
        self.add(2,1,proof=[(.5,0)])
        self.add(2,1.5,[50])
        self.add(2,2,proof=[(1.5,0)])
        self.assertEqual(len(self.finish()),2)

    def passage(self,positions,dt=.04):
        floor=self.floors[2]
        c=configured_counter(floor.preview,True,True)
        c.floor=floor
        proof=[]
        for f,x in enumerate(positions):
            c.update([floor.reverse(x,75)] if x is not None else [])
            proof.extend(confirmations(c,f*dt))
        return c,proof

    def test_actual_observations_on_both_sides(self):
        positions=list(range(-65,70,5))
        for path in [positions,positions[::-1]]:
            c,proof=self.passage(path)
            self.assertEqual(c.entered+c.left,1)
            self.assertEqual(len(proof),1)
            self.assertEqual(proof[0][1],0)

    def test_shallow_track_fast_samples_or_missing_observations(self):
        for path,dt in [([-12]*10+[12]*12,.04),([-30]*12+[30]*12,.005),
                        ([-35]*12+[15,25]+[None]*15,.04)]:
            c,proof=self.passage(path,dt)
            self.assertEqual(c.entered,1)
            self.assertFalse(proof)

    def test_isolated_late_copy_on_either_camera(self):
        for first,second in ((.8,1.7),(1.7,.8)):
            self.begin()
            self.add(1,first,[50])
            self.add(2,second,[80])
            self.add(2,second+.4,proof=[(second,0)])
            self.assertEqual(len(self.finish()),1)
            self.assertEqual(self.p.held,1)

    def test_repeated_observation_does_not_consume_another_match(self):
        self.add(1,1,[20,90])
        self.add(2,1,[20,90,170])
        self.add(2,1.12,[20,90,170])
        self.assertEqual(len(self.finish()),3)
        self.assertEqual((self.p.added,self.p.held),(1,3))

    def test_no_optimistic_count_at_stop(self):
        self.add(1,1,[20])
        self.add(2,1,[20])
        self.add(1,1.6)
        self.add(2,1.6)
        self.assertFalse(self.p.advance(1.6,closing=True))
        self.assertEqual(self.p.skipped,2)
        self.assertFalse(self.p.pending)


    def test_delayed_report_after_primary_has_already_settled(self):
        self.add(1,1,[50])
        self.add(1,1.82)
        self.add(2,1.82)
        self.assertEqual(len(self.p.advance(1.82)),1)
        self.add(2,1.9,[52])
        self.add(2,2.4,proof=[(1.9,0)])
        for cam in (1,2):
            self.add(cam,3.2)
        self.assertFalse(self.p.advance(3.2))
        self.assertEqual(self.p.held,1)

    def test_lagging_primary_already_accounts_for_both_people(self):
        self.add(2,.5,[20])
        self.add(2,.7,[95])
        self.add(1,1,[95])
        self.add(1,1.6,[20])
        self.assertEqual(len(self.finish()),2)
        self.assertEqual(self.p.added,0)

    def test_repeats_cannot_bridge_disjoint_groups(self):
        self.add(2,.5,[20])
        self.add(2,.62,[22])
        self.assertEqual(len(self.p.pending),1)
        self.add(2,.9,[23],False)
        self.assertFalse(any(e.reversal for e in self.p.pending))

    def test_opposite_walkers_in_one_frame_are_not_a_reversal(self):
        self.p.add(2,1,[(True,.3,.5),(False,.3,.5)],1)
        self.assertFalse(any(e.reversal for e in self.p.pending))

    def test_fleet_defaults_and_explicit_legacy_choices(self):
        for policy in (None,'assist','union'):
            config=json.loads(Path('benchmark/agreement-example.json').read_text())
            for i,feed in enumerate(config['feeds']):
                feed['source']=i
            pair=config['agreement'][0]
            del pair['policy']
            if policy:
                pair['policy']=policy
            fleet=Fleet(':memory:',config)
            try:
                self.assertEqual(fleet.pairs[0].policy,policy or 'guarded')
            finally:
                fleet.close()


class ReplayTests(unittest.TestCase):
    def test_original_predictions_and_annotations_are_preserved(self):
        from compare import check_replay, guard_scores
        check_replay()
        guard_scores(20)
        guard_scores(10)

    def test_secondary_echoes_leave_guarded_events_unchanged(self):
        from compare import SETS, event_rows
        for name in SETS:
            source='guard-'+name
            self.assertEqual(event_rows(source,'classic_guarded'),
                             event_rows(source,'classic_guarded_echo'))
