"""User-defined common floor plane. Clicks and projection commands stay on local IPC."""
import json
import time

from agreement import Agreement
from floor import Floor, points, transform
from auto_align import check_marks, suggest, UNIT
from math import dist
from monitor import validate_command


def project(layout,view,spot):
    w,h=layout['width'],layout['depth']
    return dict(size=view['size'],image=view['marks'],cm=[[0,0],[w,0],[w,h],[0,h]],
                boundary_cm=spot['vertices'],margin_cm=6 if layout.get('relative') else 8)


def pairs_for(layout):
    return [Agreement(dict(name=area['name'],cameras=layout['ids'],policy='guarded',
                           seconds=.8,radius_cm=55 if layout.get('relative') else 75,boundary_match=True),
                      {i:Floor(project(layout,view,area))
                       for i,view in zip(layout['ids'],layout['views'])})
            for area in layout['areas']]


class Alignment:
    """One editable pair per local fleet. A different generation rejects delayed worker events."""
    def __init__(self,fleet):
        self.f=fleet
        self.draft=self.layout=self.generation=None
        self.pairs=[]
        self.warning=''
        self.revision=str(time.monotonic_ns())
        db=fleet.db
        db.execute('CREATE TABLE IF NOT EXISTS alignment(id INTEGER PRIMARY KEY, layout TEXT)')
        row=db.execute('SELECT layout FROM alignment WHERE id=1').fetchone()
        if row:
            layout=json.loads(row[0])
            if set(layout['ids'])<=set(self.eligible()):
                self.layout=layout
                self.pairs=pairs_for(layout)
                for pair,area in zip(self.pairs,layout['areas']):
                    pair.area_id=area['id']

    def eligible(self):
        return [i for i in self.f.feeds if i not in self.f.floors and self.f.edit and not self.f.simulated]

    def locked(self,i):
        return bool(self.draft and i in self.draft['ids'] or
                    self.generation and i in self.layout['ids'])

    def ready(self,i):
        job=self.f.running.get(i)
        return bool(job and job['stop'] is None and job.get('dims') and not job['drawing']
                    and job['last'] is not None and self.f.clock()-job['last']<=5
                    and self.f._online(i))

    def state(self):
        eligible=self.eligible()
        if len(eligible)<2:
            return None
        data=dict(revision=self.revision,choices=[i for i in eligible if self.ready(i)],warning=self.warning,
                  active=bool(self.generation),draft=None,plan=None)
        if self.draft:
            if self.automatic and self.samples is not None and self.f.clock()-self.started>10:
                self.samples=None
                self.warning='The scan timed out. Check both live views and try again.'
                self.hints=['Scan timed out']*2
            views=self.draft['views']
            data['draft']=dict(ids=self.draft['ids'],assist=self.assist,automatic=self.automatic,
                               hints=self.hints,fit=self.fit,issue=self.issue(),counts=[len(v['marks']) for v in views])
        if self.layout:
            data['plan']={k:v for k,v in self.layout.items() if k!='views'}
        return data

    def issue(self):
        for index,view in enumerate(self.draft['views']):
            if len(view['marks'])==4:
                warning=check_marks(view['marks'])
                if warning:
                    return ('Primary camera' if index==0 else 'Second camera')+' · '+warning
        return ''

    def send(self,i,action,value=None):
        job=self.f.running.get(i)
        if job and job['stop'] is None:
            job['commands'].append((action,value))

    def cancel(self):
        if self.draft:
            for i in self.draft['ids']:
                self.send(i,'mark',None)
            self.draft=self.samples=None
            self.revision=str(time.monotonic_ns())

    def message(self,i,kind,*values):
        if kind=='size':
            self.f.running[i]['dims']=values[0]
            self.activate()
        elif kind in ('marks','features','probe'):
            token,item=values
            if not self.draft or token!=self.revision or i not in self.draft['ids']:
                return
            index=self.draft['ids'].index(i)
            if kind=='marks' and not self.automatic:
                self.draft['views'][index]['marks']=item
            elif kind=='features' and self.automatic and self.samples is not None:
                self.samples[index]=item
                self.hints[index]='Comparing views…'
                if len(self.samples)==2:
                    self.propose()
            elif kind=='probe' and self.automatic and self.fit:
                self.compare(index,item)
        elif kind=='projected':
            key,stamp,batch=values
            if self.generation and key==self.generation:
                for pair,(events,proof) in zip(self.pairs,batch):
                    pair.add(i,stamp,events,self.f.clock(),proof)

    def propose(self):
        import cv2 as cv
        import numpy as np
        views=self.draft['views']
        samples,self.samples=self.samples,None
        try:
            if any(x is None for x in samples.values()):
                raise ValueError('Feature detection unavailable. Use manual alignment.')
            marks,self.fit=suggest(samples[0],samples[1],[v['size'] for v in views])
        except (ValueError,cv.error,np.linalg.LinAlgError) as error:
            self.warning=str(error) if isinstance(error,ValueError) else 'The views could not be matched. Try manual alignment.'
            self.hints=['No reliable fit']*2
            return
        for i,view,quad in zip(self.draft['ids'],views,marks):
            view['marks']=quad
            self.send(i,'suggest',(self.revision,quad))
        self.hints=['Check the outline on the floor']*2

    def compare(self,index,point):
        views=self.draft['views']
        location=transform(views[index]['marks'],UNIT)(*point)
        if location is None or not all(0<=v<=1 for v in location):
            self.warning='Click a floor detail inside the suggested outline.'
            return
        self.warning=''
        for i,view in zip(self.draft['ids'],views):
            xy=transform(UNIT,view['marks'])(*location)
            self.send(i,'dot',(self.revision,tuple(map(round,xy))))
        self.hints=['Check the same floor point in both views']*2

    def start_draft(self,automatic,assist):
        self.warning=''
        self.automatic,self.assist=automatic,assist
        self.hints=['Finding stationary details…']*2 if automatic else ['','']
        self.samples={} if automatic else None
        self.started=self.f.clock()
        self.fit=None
        self.revision=str(time.monotonic_ns())
        for i,view in zip(self.draft['ids'],self.draft['views']):
            view['marks']=[]
            self.send(i,'find-overlap' if automatic else 'mark-assisted' if assist else 'mark',self.revision)

    def apply(self,msg):
        with self.f.lock:
            if msg.get('revision')!=self.revision:
                raise ValueError('The layout changed. Check the current plan and try again.')
            action=msg.get('action')
            if action=='begin' and not self.layout and not self.draft:
                ids=msg.get('ids')
                if (not isinstance(ids,list) or len(ids)!=2 or ids[0]==ids[1]
                        or not all(type(i)==int and i in self.eligible() for i in ids)):
                    raise ValueError('Choose two different editable cameras.')
                assist=msg.get('assist',False)
                automatic=msg.get('automatic',False)
                if type(assist) is not bool or type(automatic) is not bool or (automatic and assist):
                    raise ValueError('Invalid corner assistance option.')
                runs=msg.get('runs')
                if runs is not None and (not isinstance(runs,list) or len(runs)!=2 or
                                         any(type(r) is not int for r in runs)):
                    raise ValueError('Invalid camera sessions.')
                views=[]
                for i in ids:
                    job=self.f.running.get(i)
                    if not self.ready(i):
                        raise ValueError('Start both cameras and finish any open spot drawings.')
                    if runs is not None and job['id']!=runs[len(views)]:
                        raise ValueError('A camera restarted. Check the selected views again.')
                    views.append(dict(size=job['dims'],marks=[]))
                self.draft=dict(ids=ids,views=views)
                if not self.f.display:
                    for index,i in enumerate(ids):
                        self.send(i,'arrange',index)
                self.start_draft(automatic,assist)
                return
            if self.draft:
                if action=='cancel':
                    self.cancel()
                    return
                if action in ('manual','retry') and self.automatic:
                    self.start_draft(action=='retry',action=='manual')
                    return
                if action=='undo' and not self.automatic:
                    i=msg.get('camera')
                    if type(i)!=int or i not in self.draft['ids']:
                        raise ValueError('Unknown camera.')
                    self.send(i,'unmark',self.revision)
                    return
                if action=='apply':
                    w,h=msg.get('width'),msg.get('depth')
                    if not self.automatic and not all(type(n)==int and 50<=n<=10000 for n in (w,h)):
                        raise ValueError('Enter dimensions in whole centimetres from 50 to 10,000.')
                    if not all(self.ready(i) for i in self.draft['ids']):
                        raise ValueError('Wait for both cameras to resume before saving.')
                    if any(len(v['marks'])!=4 for v in self.draft['views']):
                        raise ValueError('Both views need all four floor marks.')
                    warning=self.issue()
                    if warning:
                        raise ValueError(warning)
                    if self.automatic:
                        if not self.fit or msg.get('confirmed') is not True:
                            raise ValueError('Check both outlines and confirm they cover the same floor.')
                        # Rectify the patch to a relative grid. These are approximate
                        # preview units, never a measured physical distance.
                        a,b,c,d=self.draft['views'][0]['marks']
                        w=round((dist(a,b)+dist(c,d))/2)
                        h=round((dist(a,d)+dist(b,c))/2)
                    area=dict(name='Shared overlap' if self.automatic else 'Whole booth',
                              vertices=[[0,0],[w,0],[w,h],[0,h]])
                    self.save(dict(**self.draft,width=w,depth=h,relative=self.automatic,areas=[area]))
                    return
            if self.layout:
                if action=='unlink':
                    self.save(None)
                    return
                areas=self.layout['areas'].copy()
                if action=='add':
                    _,name=validate_command(msg)
                    if len(areas)>=12 or any(a['name'].casefold()==name.casefold() for a in areas):
                        raise ValueError('Use a unique name. Up to 12 shared areas including the booth.')
                    corners=points(msg.get('vertices'))
                    if any(not (0<=x<=self.layout['width'] and 0<=y<=self.layout['depth']) for x,y in corners):
                        raise ValueError('Keep every corner within the booth.')
                    areas.append(dict(name=name,vertices=corners))
                elif action=='remove':
                    idx=msg.get('index')
                    if type(idx)!=int or not 0<idx<len(areas):
                        raise ValueError('Select a shared spot to remove.')
                    areas.pop(idx)
                else:
                    raise ValueError('Choose an available floor plan action.')
                self.save(dict(self.layout,areas=areas))
                return
            raise ValueError('Begin alignment first.')

    def save(self,layout):
        pairs=pairs_for(layout) if layout else []
        self.cancel()
        self.deactivate()
        with self.f.db as db:
            db.execute('DELETE FROM alignment')
            if layout:
                for area,pair in zip(layout['areas'],pairs):
                    if 'id' not in area:
                        area['id']=db.execute('INSERT INTO shared_areas(name,first,second) VALUES(?,?,?)',
                                              (area['name'],*layout['ids'])).lastrowid
                    pair.area_id=area['id']
                db.execute('INSERT INTO alignment VALUES(1,?)',(json.dumps(layout),))
        self.revision=str(time.monotonic_ns())
        self.layout,self.pairs=layout,pairs
        self.warning=''
        self.activate()

    def activate(self):
        if not self.layout or self.generation:
            return
        views=list(zip(self.layout['ids'],self.layout['views']))
        for i,v in views:
            job=self.f.running.get(i)
            if not job or not job.get('dims') or job['stop'] is not None:
                return
            if tuple(job['dims'])!=tuple(v['size']):
                self.warning='Preview size changed. Unlink and align the cameras again.'
                return
        self.warning=''
        for pair in self.pairs:
            self.f.begin_pair(pair)
        self.generation=self.pairs[0].key
        for i,v in views:
            specs=[(a['name'],project(self.layout,v,a)) for a in self.layout['areas']]
            self.send(i,'project',(self.generation,i==self.layout['ids'][1],specs))

    def deactivate(self):
        if self.generation:
            self.generation=None
            for pair in self.pairs:
                self.f.end_pair(pair)
            for i in self.layout['ids']:
                self.send(i,'project',None)

    def finish(self,i):
        if self.draft and i in self.draft['ids']:
            self.cancel()
            self.warning='Alignment cancelled because a camera stopped.'
        if self.layout and i in self.layout['ids']:
            self.deactivate()
