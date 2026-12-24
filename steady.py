"""Anonymous short-lived box tracks for walking, stopping and turning in a booth."""
from collections import deque
from math import hypot
from statistics import median

from counter import Polygon, Track
from tracking import assignment, iou


class SteadyTrack(Track):
    def __init__(self, box, point):
        super().__init__(*point)
        self.box = box
        self.hits = 1
        self.heights = deque([box[3]-box[1]], maxlen=9)
        self.hidden = 0
        # Half a second of measured sides at 30 processed frames/s.
        self.recent = deque(maxlen=15)

    def similarity(self, box, point, radius):
        # A short motion forecast and the last observation compete. The latter
        # is important when a person stops or turns while hidden.
        l, top, r, bottom = self.box
        horizon = min(self.missed+1, 4)
        dx, dy = self.vx*horizon, self.vy*horizon
        x, y = point
        distance = min(hypot(x-self.x, y-self.y), hypot(x-self.x-dx, y-self.y-dy))
        height = bottom-top
        new_height = box[3]-box[1]
        scale = new_height/height
        # If the lower body vanished (or returned), both box overlap and
        # bottom-center distance can be poor. Permit only tight alignment of
        # the visible upper portion. Prefer a normal full box when available.
        if (min(height, new_height) < .65*max(height, new_height)
                and min(height, new_height) >= .3*max(height, new_height)
                and abs(box[1]-top) <= .08*min(height, new_height)
                and abs(x-self.x) <= .2*min(r-l, box[2]-box[0])):
            return .35 - .04*self.missed
        if not .45 <= scale <= 2.2:
            return 0
        forecast = l+dx, top+dy, r+dx, bottom+dy
        overlap = max(iou(box, self.box), iou(box, forecast))
        if overlap < .12 or (distance > radius and overlap < .4):
            return 0
        # Squaring overlap favors one close match over two dubious partial
        # matches. A mature track gets priority over a transient duplicate.
        maturity = min(1, (self.hits-1)/4)
        return (overlap**2 + .35*maturity - .04*self.missed
                - (abs(box[1]-top) + .5*distance)/height)

    def uncertain(self, limit):
        self.hidden += 1
        self.streak = 0
        self.recent.clear()
        if self.hidden > limit:
            # Reacquire a baseline after a long obstruction. Do not let a
            # sustained partial box redefine the expected full height.
            self.inside = None

    def observe_box(self, c, box, point, covered):
        x, y = point
        dt = self.missed+1
        self.vx = .5*(self.vx+(x-self.x)/dt)
        self.vy = .5*(self.vy+(y-self.y)/dt)
        old_top = self.box[1]
        self.box, self.x, self.y = box, x, y
        self.hits += 1
        self.missed = 0
        height = box[3]-box[1]
        typical = median(self.heights)
        if covered or (height < .8*typical and abs(box[1]-old_top) < .15*typical):
            # A suddenly shorter box with a stable top suggests legs hidden
            # behind an object. Never count from an extrapolated foot.
            self.uncertain(c.max_missed)
            return
        self.hidden = 0
        self.heights.append(height)
        return self.confirm(c, height)

    def confirm(self, c, height):
        # Calibrated margins are in cm. Only adapt pixel margins on polygons.
        adaptive = not c.floor and isinstance(c.zone, Polygon)
        if adaptive:
            margin = min(c.zone.margin, max(1.5, .035*height))
            side = c.zone.side(self.x, self.y, margin)
            raw = c.zone.side(self.x, self.y, 0)
            # Do not bank alternating neutral observations while someone
            # stands on the line. Require new evidence after a wobble.
            if len(self.recent) >= 2 and self.recent[-2] == raw != self.recent[-1]:
                self.recent.clear()
            self.recent.append(raw)
        else:
            side = c.observed_side(self)
        if side is None or side == self.inside:
            self.streak = 0
            return
        if self.candidate != side:
            self.streak = 0
        self.candidate = side
        self.streak += 1
        if self.streak < 2:
            return
        # Require two consecutive clear observations even when the recent
        # history favors a crossing. Bigger boxes have larger foot jitter.
        required = max(3, min(8, round(height/15)))
        if adaptive and self.inside is not None and self.recent.count(side) < required:
            return
        old, self.inside = self.inside, side
        self.streak = 0
        self.recent.clear()
        return side if old is not None else None


def obscured(box, point, boxes):
    """A much larger foreground box covers the measured footpoint."""
    x, y = point
    height = box[3]-box[1]
    return any(left <= x <= right and top < y and bottom-y > height*.3
               and bottom-top > height*1.3 for left, top, right, bottom in boxes)


def update(counter, boxes, points):
    counter.events = []
    counter.visible = [None]*len(boxes)
    scores = [[track.similarity(box, point, counter.radius)
               for box, point in zip(boxes, points)] for track in counter.tracks]
    used = set()
    for i, j in assignment(scores):
        track = counter.tracks[i]
        used.add(i)
        counter.visible[j] = track
        event = track.observe_box(counter, boxes[j], points[j], obscured(boxes[j], points[j], boxes))
        if event is not None:
            counter.events.append((event, track.x, track.y))
            counter.entered += int(event)
            counter.left += int(not event)
    for i, track in enumerate(counter.tracks):
        if i not in used:
            track.missed += 1
            track.uncertain(counter.max_missed)
    counter.tracks = [t for t in counter.tracks if t.missed <= counter.max_missed]
    for j, box in enumerate(boxes):
        if counter.visible[j] is None:
            track = SteadyTrack(box, points[j])
            if obscured(box, points[j], boxes):
                track.uncertain(counter.max_missed)
            else:
                track.confirm(counter, box[3]-box[1])
            counter.tracks.append(track)
            counter.visible[j] = track
