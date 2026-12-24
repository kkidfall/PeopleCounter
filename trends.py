"""Recent fixed-duration intervals and calendar days in station local time."""
from datetime import datetime, timedelta
from bisect import bisect_right
import time


def series(db, location, period, fleet, now=None, page=0, spot=None):
    now=time.time() if now is None else now
    if period not in (15,60,1440) or not 0<=page<=365:
        raise ValueError('Unsupported period')
    n={15:16,60:24,1440:14}[period]
    if period==1440:
        midnight=datetime.fromtimestamp(now).replace(hour=0,minute=0,second=0,microsecond=0)
        edges=[(midnight+timedelta(days=k+1-n*(1+page))).timestamp() for k in range(n+1)]
    else:
        step=period*60
        dt=datetime.fromtimestamp(now)
        # Subtracting the rounded microseconds from a float could leave an
        # edge just below an exact hour and shift the displayed label by 1 s.
        current=dt.replace(minute=dt.minute//period*period,second=0,microsecond=0).timestamp()
        edges=[current+step*(k+1-n*(1+page)) for k in range(n+1)]
    buckets=[[int(t),0,0] for t in edges[:-1]]
    args=(location,edges[0],edges[-1])
    if fleet and spot==1:
        query='SELECT stamp,entered,departed FROM booth_minutes WHERE stamp>=? AND stamp<?'
        args=(edges[0],edges[-1])
    elif fleet and spot is not None and spot<0:
        query='SELECT stamp,entered,departed FROM shared_minutes WHERE area=? AND stamp>=? AND stamp<?'
        args=(-spot,edges[0],edges[-1])
    elif spot is not None:
        query='SELECT stamp,entered,departed FROM spot_minutes WHERE location=? AND stamp>=? AND stamp<? AND spot=?'
        args=(*args,spot)
    elif fleet:
        query='SELECT stamp,entered,departed FROM increments WHERE location=? AND stamp>=? AND stamp<?'
    else:
        query='''SELECT c.stamp,c.entered,c.departed FROM changes c
                 JOIN sessions s ON s.id=c.session WHERE s.location=? AND c.stamp>=? AND c.stamp<?'''
    for stamp,inc,out in db.execute(query,args):
        bucket=buckets[bisect_right(edges,stamp)-1]
        bucket[1]+=inc
        bucket[2]+=out
    return buckets
