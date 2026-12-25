"""Two isolated, aggregate-only station simulations. No I/O or capture references."""
from collections import deque


class StationLab:
    def __init__(self,now):
        self.last=now
        self.minute=0
        self.rows={}
        for i,name in enumerate(('East hall · Booth PC','West hall · Laptop'),1):
            self.rows[f'sim-{i}']=dict(name=name,connected=True,running=i==1,revision=0,
                                      inside=0,entered=0,departed=0,bars=deque(maxlen=96))
        self.advance(now+90)
        self.last=now

    def advance(self,now):
        # One simulated minute per second. Bound work after a suspended app.
        elapsed=int(now-self.last)
        if elapsed<=0:
            return
        self.last+=elapsed
        for _ in range(min(1440,elapsed)):
            self.minute+=1
            for i,s in enumerate(self.rows.values(),1):
                if not s['running']:
                    continue
                incoming=(self.minute*3+i)%5
                outgoing=min(s['inside'],(self.minute*7+i)%5)
                s['inside']+=incoming-outgoing
                s['entered']+=incoming
                s['departed']+=outgoing
                bucket=(self.minute-1)//15
                if not s['bars'] or s['bars'][-1][0]!=bucket:
                    s['bars'].append([bucket,0,0])
                s['bars'][-1][1]+=incoming
                s['bars'][-1][2]+=outgoing

    def act(self,now,key,command,revision):
        self.advance(now)
        s=self.rows.get(key) if isinstance(key,str) else None
        if not s or type(revision)!=int or revision!=s['revision']:
            raise ValueError('Simulation changed. Refresh and retry.')
        if command=='disconnect' and s['connected']:
            s['frozen']=self.info(key,s)
            s['connected']=False
        elif command=='reconnect' and not s['connected']:
            s['connected']=True
            del s['frozen']
        elif s['connected'] and command==('stop' if s['running'] else 'start'):
            s['running']=not s['running']
        else:
            raise ValueError('Unavailable simulated command.')
        s['revision']+=1

    def info(self,key,s):
        if not s['connected']:
            return dict(s['frozen'],online=False,revision=s['revision'])
        return dict(id=key,name=s['name'],online=True,revision=s['revision'],running=s['running'],
                    entered=s['entered'],departed=s['departed'],inside=s['inside'] if s['running'] else None,
                    minute=self.minute,bars=[[f'+{15*t} min',a,b] for t,a,b in s['bars']])

    def snapshot(self,now):
        self.advance(now)
        return [self.info(k,s) for k,s in self.rows.items()]
