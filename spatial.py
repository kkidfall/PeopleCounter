"""Session-only floor alignment using anonymous offsets, never image data."""
from collections import deque
from math import dist
from statistics import median


def residuals(reference, other, a, b, visible):
    """One unambiguous neighbour in both directions, in the shared floor area."""
    for p, _ in reference:
        candidates = [(dist(p, q), q) for q, _ in other]
        if not candidates:
            continue
        gap, q = min(candidates)
        if gap > 34 or sum(d < gap + 30 for d, _ in candidates) != 1:
            continue
        if sum(dist(q, r) < gap + 30 for r, _ in reference) != 1:
            continue
        if visible(a, q) and visible(b, p):
            # Bin the location. Only the offset needs sub-cell precision.
            yield (round(p[0]/20), round(p[1]/20)), (p[0] - q[0], p[1] - q[1])


class FloorOffsets:
    """A small translation relative to the first camera. Never chain uncertain fits."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.anchor = None
        self.history = {}
        self.shift = {}
        self.status = {}

    @staticmethod
    def estimate(rows):
        # Several locations and several updates. One stationary pair, or
        # people moving together down just one narrow lane, are insufficient.
        if len(rows) < 36 or len({at for at, _, _ in rows}) < 6:
            return None
        sites = {p for _, p, _ in rows}
        x, y = zip(*sites)
        if min(max(x)-min(x), max(y)-min(y)) < 3:
            return None
        a = min(sites)
        b = max(sites, key=lambda p: (dist(p, a), p))
        if all(abs((u-a[0])*(b[1]-a[1]) - (v-a[1])*(b[0]-a[0])) < 2*dist(a, b)
               for u, v in sites):
            return None
        offsets = [r for _, _, r in rows]
        dx, dy = center = tuple(map(median, zip(*offsets)))
        spread = median(dist(r, center) for r in offsets)
        raw = median(dist(r, (0, 0)) for r in offsets)
        # Reject inconsistent motion, scale and perspective errors. Limit
        # the adjustment to half the discrepancy and one boundary margin.
        length = dist(center, (0, 0))
        if spread > 7 or not 5 < length < 20:
            return raw, None
        gain = min(.5, 8 / length)
        move = (gain * dx, gain * dy)
        if any(median(dist(r, move) for r in batch) >= median(dist(r, (0, 0)) for r in batch)
               for batch in (offsets, offsets[-12:])):
            return raw, None
        return raw, move

    def expire(self, now):
        for rows in self.history.values():
            while rows and now - rows[0][0] > 8:
                rows.popleft()

    def correct(self, now, views, visible, train=True):
        self.expire(now)
        if self.anchor is None:
            if not train:
                return views
            self.anchor = min(views)
        a = self.anchor
        result = dict(views)
        for i, points in views.items():
            if i == a:
                continue
            if train and i not in self.shift and a in views:
                rows = self.history.setdefault(i, deque(maxlen=64))
                rows.extend((now, p, r) for p, r in residuals(views[a], points, a, i, visible))
                fit = self.estimate(rows)
                if fit:
                    raw, move = fit
                    self.status[i] = round(raw, 1)
                    if move:
                        self.shift[i] = move
                        rows.clear()
            if i in self.shift:
                dx, dy = self.shift[i]
                result[i] = [((x+dx, y+dy), flag) for (x, y), flag in points]
        return result

    def summary(self):
        return [dict(camera=i, anchor=self.anchor, median=d,
                     correction=round(dist(self.shift.get(i, (0, 0)), (0, 0)), 1))
                for i, d in sorted(self.status.items())]
