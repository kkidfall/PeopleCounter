"""Short-lived support for crossings on a calibrated secondary feed."""
from collections import deque
from math import hypot


def sustained(samples, side):
    times = [t for t, inside, depth in samples if inside is side]
    return (len(times) >= 8 and times[-1]-times[0] >= .24
            and any(inside is side and depth >= 25 for _, inside, depth in samples))


def confirmations(counter, now):
    """Report (frame timestamp, event index) after observed travel on both sides.

    Keep only recent side/depth samples on the worker's own transient tracks.
    Never use predicted, missing or weak observations. Do not guess the source
    track when two observations have identical footpoints.
    """
    floor = counter.floor
    by_point = {}
    for index, (inside,x,y) in enumerate(counter.events):
        by_point.setdefault((x,y),[]).append((index,inside))
    visible = {}
    for tr in counter.visible:
        visible.setdefault((tr.x,tr.y),[]).append(tr)
    confirmed = []
    for point,tracks in visible.items():
        if any(getattr(tr, 'hidden', 0) for tr in tracks):
            # An observed torso with a covered foot cannot prove a crossing.
            for tr in tracks:
                if hasattr(tr, 'samples'):
                    tr.samples.clear()
                    tr.verifying = None
            continue
        xy = floor.project(*point)
        if xy is None:
            continue
        side = floor.boundary.side(*xy)
        near = floor.nearest(xy)
        depth = hypot(xy[0]-near[0],xy[1]-near[1])
        events = by_point.get(point,())
        for tr in tracks:
            if not hasattr(tr,'samples'):
                tr.samples = deque(maxlen=64)
                tr.verifying = None
            samples = tr.samples
            while samples and now-samples[0][0] > .8:
                samples.popleft()
            if events:
                tr.verifying = None
                if len(tracks)==len(events)==1:
                    index, inside = events[0]
                    if sustained(samples,not inside):
                        tr.verifying = (now,index,inside)
                samples.clear()
            samples.append((now,side,depth))
            if tr.verifying:
                stamp,index,inside = tr.verifying
                if now-stamp > .8:
                    tr.verifying = None
                elif sustained(samples,inside):
                    confirmed.append((stamp,index))
                    tr.verifying = None
    return confirmed
