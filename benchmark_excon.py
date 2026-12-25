"""Local EXCON footage benchmark. No download, network sources or camera paths."""
import argparse
import csv
import hashlib
import json
from bisect import bisect_right
from pathlib import Path

from benchmark_videos import match
from counter import Polygon, configured_counter

ROOT = Path(__file__).resolve().parent
BENCH = ROOT / 'benchmark' / 'excon'
MEDIA = ROOT / '.local' / 'expo'
FPS = 30
MODES = ('full', 'crop')
DIRECTIONS = ('enter', 'leave')
TOLERANCES = (24, 12)
# Live presets first. Separately test the foot position and a lower processing
# rate. A phase of 0 or 1 takes just even or odd frames on the original clock.
VARIANTS = {
    'classic': ('classic', None, None),
    'steady': ('steady', None, None),
    'classic-2.5': ('classic', .025, None),
    'steady-5': ('steady', .05, None),
    'classic-even': ('classic', None, 0),
    'steady-even': ('steady', None, 0),
    'classic-odd': ('classic', None, 1),
    'steady-odd': ('steady', None, 1),
}
FIELDS = ['zone', 'mode', 'direction', 'frame', 'seconds']


def verify(media=False):
    for line in (BENCH / 'inputs.sha256').read_text().splitlines():
        digest, file = line.split()
        if not media and file.startswith('.local/'):
            continue
        if hashlib.sha256((ROOT / file).read_bytes()).hexdigest() != digest:
            raise ValueError('Unexpected input file ' + file)


def inputs():
    verify()
    windows = json.loads((BENCH / 'windows.json').read_text())
    with (BENCH / 'visual.csv').open() as file:
        refs = list(csv.DictReader(file))
    index = {w['name']: w for w in windows}
    for row in refs:
        w = index[row['zone']]
        if not (w['start'] <= int(row['frame']) < w['stop'] and row['direction'] in DIRECTIONS):
            raise ValueError('Invalid reference ' + str(row))
    return windows, refs


def geometry(window):
    return Polygon(tuple(map(tuple, window['polygon'])))


def transforms(window):
    """Interpolate the saved camera maps at each scored frame in time order."""
    with (BENCH / f"ex{window['clip']}-align.csv").open() as file:
        keys = [list(map(float, row)) for row in csv.reader(file)]
    times = [k[0] for k in keys]
    stride = 3 if window['clip'] == 18 else 6
    if (times[0] > window['start'] or times[-1] + stride < window['stop']
            or any(not 0 < b-a <= stride for a, b in zip(times, times[1:]))):
        raise ValueError('Registration does not cover window')
    for frame in range(window['start'], window['stop']):
        right = bisect_right(times, frame)
        left = keys[right-1]
        if right == len(keys):
            # Hold the last key for the partial sampling interval at EOF.
            yield left[1:]
        else:
            span = times[right] - left[0]
            yield [a + (b-a)/span * (frame-left[0]) for a, b in zip(left[1:], keys[right][1:])]


def project_to_source(point, matrix):
    """Solve for the source position of a registered pixel for local playback."""
    u, v = point
    a, b, c, d, e, f, g, h, i = matrix
    a, b, c = a-u*g, b-u*h, u*i-c
    d, e, f = d-v*g, e-v*h, v*i-f
    det = a*e - b*d
    return (c*e - b*f)/det, (a*f - c*d)/det


def aligned(window):
    """Yield the exact same resampling for visual review and for inference."""
    import cv2 as cv
    import numpy as np
    clip = window['clip']
    matrices = transforms(window)
    poly = np.float32([window['polygon']])
    cap = cv.VideoCapture(str(MEDIA / f'ex{clip}.webm'), cv.CAP_FFMPEG)
    try:
        if not cap.isOpened() or cap.get(cv.CAP_PROP_FPS) != FPS:
            raise ValueError('Expected a local 30 fps WebM')
        for f in range(window['stop']):
            if not cap.grab():
                raise ValueError('Short recording')
            if f < window['start']:
                continue
            ok, image = cap.retrieve()
            if not ok or image.shape[:2] != (1080, 1920) or abs(cap.get(cv.CAP_PROP_POS_MSEC)-1000*f/FPS)>1:
                raise ValueError('Unexpected dimensions or timebase')
            mat = np.array(next(matrices)).reshape(3,3)
            corners = cv.perspectiveTransform(poly, np.linalg.inv(mat))[0]
            if not (np.all(corners >= 0) and np.all(corners < [960,540])):
                raise ValueError('A booth corner left the image')
            yield f, cv.warpPerspective(cv.resize(image, (960,540)), mat, (960,540))
    finally:
        cap.release()


def infer(windows):
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    import detector
    verify(media=True)
    def telemetry_check():
        state = OptInChecker().check(False).name
        if state != 'DECLINED':
            raise RuntimeError('Decline telemetry before testing')
        print('Telemetry', state)
    telemetry_check()
    detect = detector.load()
    rows = {name: [] for name in VARIANTS}
    for w in windows:
        counters = {(mode, name): configured_counter(geometry(w), True, True)
                    for mode in MODES for name in VARIANTS}
        for f, image in aligned(w):
            for mode in MODES:
                region = w['region'] if mode == 'crop' else None
                boxes = detector.detect_region(detect, image, region, overlap=True)
                for name, (tracker, override, phase) in VARIANTS.items():
                    if phase is not None and f % 2 != phase:
                        continue
                    counter = counters[mode, name]
                    inset = counter.booth_inset(tracker) if override is None else override
                    counter.update_boxes(boxes, (), tracker, inset)
                    for inside, _, _ in counter.events:
                        rows[name].append([w['name'], mode, 'enter' if inside else 'leave',
                                           str(f), f'{f/FPS:.3f}'])
        print(w['name'], {m:(c.entered, c.left) for m,c in counters.items()
                          if m[1] in ('classic', 'steady')})
    telemetry_check()
    original = [[row[k] for k in FIELDS] for row in read_predictions(windows)]
    if rows['classic'] != original:
        raise ValueError('Classic predictions differ from original EXCON run. Comparison not replaced.')
    print('All original event times and directions reproduced.')
    with (BENCH / 'tracker-predictions.csv').open('w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(['variant', *FIELDS])
        for name, events in rows.items():
            writer.writerows([name, *row] for row in events)


def compare(ref, actual, tol):
    ref, actual = sorted(ref), sorted(actual)
    pairs = dict(match(ref, actual, tol))
    for i, f in enumerate(ref):
        if i in pairs:
            yield f, actual[pairs[i]], 'matched'
        else:
            yield f, None, 'miss'
    for j, f in enumerate(actual):
        if j not in pairs.values():
            yield None, f, 'extra'


def evidence(windows, refs, predictions, tolerance):
    for w in windows:
        zone = w['name']
        for direction in DIRECTIONS:
            def relevant(row):
                return row['zone'] == zone and row['direction'] == direction
            ref = [int(r['frame']) for r in refs if relevant(r)]
            for mode in MODES:
                actual = [int(r['frame']) for r in predictions if relevant(r) and r['mode']==mode]
                for a,b,result in compare(ref, actual, tolerance):
                    yield zone, mode, direction, a, b, result


def read_predictions(windows):
    with (BENCH / 'predictions.csv').open() as file:
        predictions = list(csv.DictReader(file))
    validate(windows, predictions)
    return predictions


def validate(windows, predictions):
    index = {w['name']: w for w in windows}
    for row in predictions:
        w = index[row['zone']]
        if not (row['mode'] in MODES and row['direction'] in DIRECTIONS
                and w['start'] <= int(row['frame']) < w['stop']):
            raise ValueError('Invalid prediction ' + str(row))


def comparison(windows, refs):
    grouped = {name: [] for name in VARIANTS}
    with (BENCH / 'tracker-predictions.csv').open() as file:
        for row in csv.DictReader(file):
            grouped[row.pop('variant')].append(row)
    if grouped['classic'] != read_predictions(windows):
        raise ValueError('Saved baseline no longer agrees with original event log')
    results = {}
    for name, predictions in grouped.items():
        validate(windows, predictions)
        results[name] = {str(tol/FPS): list(evidence(windows, refs, predictions, tol))
                         for tol in TOLERANCES}
    return results


def report(windows, refs, results, *, floor=False):
    # Only polygon coordinates, timestamps and notes go in the report. The browser
    # plays the unmodified originals from disk without a server or external calls.
    scenes = []
    for w in windows:
        outlines = []
        for matrix in transforms(w):
            points = [project_to_source(p, matrix) for p in w['polygon']]
            outlines.append(' '.join(f'{x:.1f},{y:.1f}' for x, y in points))
        scenes.append(dict(w, outlines=outlines))
    payload = json.dumps(dict(fps=FPS, scenes=scenes, refs=refs, results=results, floor=floor),
                         separators=(',', ':')).replace('<', r'\u003c')
    template = (BENCH / 'review.template.html').read_text(encoding='utf-8')
    return template.replace('/*EXCON_DATA*/', payload)


def seconds(frame):
    return '' if frame is None else f'{frame/FPS:.3f}'


def event_log(results):
    yield 'variant tolerance_s zone mode direction visual_frame visual_s model_frame model_s result'.split()
    for name, scores in results.items():
        for tol, rows in scores.items():
            for zone, mode, d, a, b, result in rows:
                yield [name, tol, zone, mode, d, a, seconds(a), b, seconds(b), result]


def score(windows, refs):
    results = comparison(windows, refs)
    with (BENCH / 'tracker-events.csv').open('w', newline='') as file:
        csv.writer(file).writerows(event_log(results))
    for name, scores in results.items():
        for tol, rows in scores.items():
            for mode in MODES:
                statuses = [r[-1] for r in rows if r[1] == mode]
                m, miss, extra = (statuses.count(k) for k in ('matched','miss','extra'))
                print(f'{name} ±{tol} s {mode}: {m} matched, {miss} missed, {extra} extra, '
                      f'F1 {2*m/(2*m+miss+extra):.1%}')
    (BENCH / 'review.html').write_text(report(windows, refs, results), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--infer', action='store_true', help='Run offline inference before scoring')
    args = parser.parse_args()
    windows, refs = inputs()
    if args.infer:
        infer(windows)
    score(windows, refs)
