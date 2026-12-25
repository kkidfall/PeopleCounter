"""Timing sensitivity on cached CAVIAR detections. No new inference or capture."""
from collections import Counter
from functools import partial
from visits import Visits
import csv
import json

from benchmark_map_pairs import BENCH, CACHE, COLUMNS, FPS, STEP, clusters, match, project, replay, seconds, windows

SCENARIOS = {'aligned': (0, 0)}
for frames in (3, 6):
    ms = round(1000 * frames / FPS)
    SCENARIOS.update({f'front-{ms}': (frames, 0), f'corridor-{ms}': (0, frames),
                      f'buffer-{ms}': (frames, frames)})


def delayed(views, delays):
    """Causal delay, with no frame copies across the start or end of a window."""
    return [[[] for _ in range(d)] + view + [[] for _ in range(max(delays) - d)]
            for view, d in zip(views, delays, strict=True)]


def records(cache,factory=partial(Visits,crowd=False)):
    for row, start, end, lag in windows():
        clip = row['clip']
        views, maps = project(cache[f'{clip}-{start}'])
        assert len(views) == 2 and all(len(view) == end-start for view in views)
        for case, delays in SCENARIOS.items():
            data = delayed(views, delays), maps
            for phase in range(STEP):
                outputs = replay(data, start, end + max(delays), 'both', phase, factory)
                for direction, hits in outputs.items():
                    ref = sorted(n for n in map(int, row[direction].split()) if start <= n < end)
                    groups = clusters(ref)
                    pairs = dict(match(ref, hits, 20))
                    left = [clip, start, end, lag, phase, case, direction]
                    for i, frame in enumerate(ref):
                        hit = hits[pairs[i]] if i in pairs else None
                        yield left + [int(i in groups), frame, seconds(frame), hit, seconds(hit),
                                      'miss' if hit is None else 'matched']
                    for i, hit in enumerate(hits):
                        if i not in pairs.values():
                            yield left + ['', None, '', hit, seconds(hit), 'extra']


if __name__ == '__main__':
    rows = list(records(json.loads(CACHE.read_text())))
    with (BENCH/'timing-99.csv').open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(COLUMNS)
        writer.writerows(rows)
    for case in SCENARIOS:
        selected = [r for r in rows if r[5] == case]
        scores = Counter(r[-1] for r in selected)
        print(case, scores, '3+', sum(r[7] == 1 and r[-1] == 'matched' for r in selected),
              'F1', round(200*scores['matched']/(len(selected)+scores['matched']), 1))
