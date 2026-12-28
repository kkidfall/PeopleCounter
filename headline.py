"""One visitor total for today, and the other totals it was chosen from.

The floor map, the booth total and the cameras count in different ways, so their
totals can differ. The map leaves out staff and follows people between cameras.
The booth total merges crossings seen twice. Camera totals do neither.
"""
from datetime import datetime, timedelta


def camera_totals(db,now=None):
    start=(now or datetime.now()).replace(hour=0,minute=0,second=0,microsecond=0)
    return [tuple(row) for row in db.execute(
        '''SELECT location,sum(entered),sum(departed) FROM increments
           WHERE stamp>=? AND stamp<? GROUP BY location ORDER BY location''',
        (start.timestamp(),(start+timedelta(days=1)).timestamp()))]


def choose(venue,booth,openings,cameras):
    """The best total in use. One that is running wins over one that has stopped."""
    rows=[]
    if venue:
        t=venue['today']
        rows.append(dict(source='map',label='Floor map',on=bool(venue['enabled']),
                         entered=t['entered'],departed=t['departed'],
                         note='From the floor map. Someone seen by two cameras counts once'
                              +(' and matched staff are left out.' if t['staff_in'] or t['staff_out']
                                or (venue.get('review') or {}).get('automatic') else '.')))
    if booth:
        rows.append(dict(source='booth',label='Booth total',on=bool(booth['enabled']),
                         entered=booth['entered'],departed=booth['departed'],
                         note='From the booth total. Someone seen by two cameras counts once. Staff are included.'))
    if openings:
        rows.append(dict(source='lines',label='Opening lines added together',on=openings['running']>0,
                         entered=openings['entered'],departed=openings['departed'],
                         note='All opening lines added together. Someone crossing in view of two cameras counts twice.'))
    if cameras:
        several=len(cameras)>1
        rows.append(dict(source='cameras',label='Cameras added together' if several else f'Camera {cameras[0][0]}',on=False,
                         entered=sum(r[1] for r in cameras),departed=sum(r[2] for r in cameras),
                         note='All cameras added together. Someone seen by two cameras counts twice.'
                              if several else f'From camera {cameras[0][0]}.'))
    used=[r for r in rows if r['on'] or r['entered'] or r['departed']]
    if not used:
        return dict(source=None,entered=0,departed=0,note='Nothing counted yet today.',paused=False,others=[])
    # Within each group the list runs from the most to the least complete way of counting.
    best=next((r for r in used if r['on'] and r['source'] in ('map','booth')),None) or used[0]
    paused=best['source'] in ('map','booth') and not best['on']
    return dict(source=best['source'],entered=best['entered'],departed=best['departed'],
                note=best['note']+(' Paused now.' if paused else ''),paused=paused,
                others=[{k:r[k] for k in ('label','entered','departed','note')} for r in used if r is not best])
