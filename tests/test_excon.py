"""Offline evaluation regressions. No media, model or third-party imports."""
import csv
import unittest

import benchmark_excon as bench


class ExconTest(unittest.TestCase):
    def test_allowance_and_duplicates(self):
        self.assertEqual(list(bench.compare([100], [124, 124], 24)),
                         [(100, 124, 'matched'), (None, 124, 'extra')])
        self.assertEqual(list(bench.compare([100], [125], 24)),
                         [(100, None, 'miss'), (None, 125, 'extra')])
        self.assertEqual(list(bench.compare([100, 102], [102], 24)),
                         [(100, None, 'miss'), (102, 102, 'matched')])

    def test_disjoint_counts_even_in_same_frame(self):
        windows = [dict(name='left'), dict(name='right')]
        refs = [dict(zone='left', direction='enter', frame=123)]
        pred = [dict(zone='right', direction='enter', mode='crop', frame=123),
                dict(zone='left', direction='leave', mode='crop', frame=123),
                dict(zone='left', direction='enter', mode='full', frame=123)]
        self.assertCountEqual(list(bench.evidence(windows, refs, pred, 24)), [
            ('left', 'full', 'enter', 123, 123, 'matched'),
            ('left', 'crop', 'enter', 123, None, 'miss'),
            ('left', 'crop', 'leave', None, 123, 'extra'),
            ('right', 'crop', 'enter', None, 123, 'extra')])

    def test_all_overlay_vertices_round_trip_and_stay_visible(self):
        windows, _ = bench.inputs()
        for w in windows:
            matrices = list(bench.transforms(w))
            self.assertEqual(len(matrices), w['stop'] - w['start'])
            for matrix in matrices:
                a,b,c,d,e,f,g,h,i = matrix
                for point in w['polygon']:
                    x,y = bench.project_to_source(point, matrix)
                    self.assertTrue(0 <= x < 960 and 0 <= y < 540)
                    self.assertAlmostEqual((a*x+b*y+c)/(g*x+h*y+i), point[0])
                    self.assertAlmostEqual((d*x+e*y+f)/(g*x+h*y+i), point[1])
        with self.assertRaises(ValueError):
            list(bench.transforms(dict(windows[-1], stop=769)))

    def test_frozen_inputs_and_event_log(self):
        windows, refs = bench.inputs()
        self.assertEqual(len(refs), 25)
        self.assertEqual(sum(int(r['uncertain']) for r in refs), 6)
        pred = bench.read_predictions(windows)
        with (bench.BENCH / 'events.csv').open() as file:
            records = list(csv.DictReader(file))
        results = {}
        for tolerance in bench.TOLERANCES:
            key = str(tolerance/bench.FPS)
            rows = list(bench.evidence(windows, refs, pred, tolerance))
            results[key] = rows
            expected = [r for r in records if r['tolerance_s'] == key]
            self.assertEqual(len(rows), len(expected))
            for row, item in zip(rows, expected):
                zone, mode, direction, visual, actual, outcome = row
                self.assertEqual([zone, mode, direction, outcome],
                                 [item[k] for k in ('zone', 'mode', 'direction', 'result')])
                for event, field in ((visual, 'visual'), (actual, 'model')):
                    self.assertEqual(item[field+'_frame'], '' if event is None else str(event))
                    self.assertEqual(item[field+'_s'], '' if event is None else f'{event/bench.FPS:.3f}')
            for mode in bench.MODES:
                subset = [r for r in rows if r[1] == mode]
                self.assertEqual(sum(r[3] is not None for r in subset), len(refs))
                self.assertEqual(sum(r[4] is not None for r in subset),
                                 sum(r['mode'] == mode for r in pred))
        comparison = bench.comparison(windows, refs)
        self.assertEqual(results, comparison['classic'])
        with (bench.BENCH / 'tracker-events.csv').open() as file:
            self.assertEqual(list(csv.reader(file)),
                             [['' if x is None else str(x) for x in row]
                              for row in bench.event_log(comparison)])
        self.assertEqual(bench.report(windows, refs, comparison),
                         (bench.BENCH / 'review.html').read_text(encoding='utf-8'))

    def test_steady_replay_preserves_all_reference_marks(self):
        windows, refs = bench.inputs()
        results = bench.comparison(windows, refs)
        for name in bench.VARIANTS:
            for tol in ('0.8', '0.4'):
                for mode in bench.MODES:
                    events = results[name][tol]
                    self.assertCountEqual([(z,d,a) for z,m,d,a,b,r in events
                                           if m == mode and a is not None],
                                          [(r['zone'], r['direction'], int(r['frame'])) for r in refs])
        for tol, expected in [('0.8', (23,2,0)), ('0.4', (18,7,5))]:
            labels = [r[-1] for r in results['steady'][tol] if r[1] == 'crop']
            self.assertEqual(tuple(labels.count(k) for k in ('matched','miss','extra')), expected)
