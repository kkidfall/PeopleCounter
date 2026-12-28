"""Camera pairs: a common floor plane, matched points or matched objects. Clicks stay on local IPC."""
import json
import time
from dataclasses import dataclass
from walk_align import Walk,WINDOW,five_points

from booth import fit_points, project as map_point
from sightline import LIMIT as POINT_LIMIT, fit_any, sight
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


@dataclass
class Link:
    layout: dict
    pairs: list
    generation: int | None = None
    warning: str = ''


class Alignment:
    """Edit one pair at a time. Saved pairs keep their own counters and sessions."""
    def __init__(self,fleet):
        self.f=fleet
        self.links={}
        self.selected=self.draft=self.walk=None
        self.warning=''
        self.revision=str(time.monotonic_ns())
        db=fleet.db
        db.execute('CREATE TABLE IF NOT EXISTS alignment(id INTEGER PRIMARY KEY, layout TEXT)')
        for key,entry in db.execute('SELECT id,layout FROM alignment ORDER BY id'):
            layout=json.loads(entry)
            if set(layout['ids'])<=set(self.eligible()):
                pairs=pairs_for(layout)
                for pair,area in zip(pairs,layout['areas']):
                    pair.area_id=area['id']
                self.links[key]=Link(layout,pairs)
        self.selected=next(iter(self.links),None)

    @property
    def layout(self):
        return self.links[self.selected].layout if self.selected is not None else None

    @property
    def generation(self):
        return self.links[self.selected].generation if self.selected is not None else None

    @generation.setter
    def generation(self,value):
        self.links[self.selected].generation=value

    @property
    def pairs(self):
        return [pair for link in self.links.values() for pair in link.pairs]

    def eligible(self):
        return [i for i in self.f.feeds if i not in self.f.floors and self.f.edit and not self.f.simulated]

    def live_link(self,link):
        if not link.layout.get('landmarks'):
            return bool(link.generation)
        return all(self.ready(i) and tuple(self.f.running[i]['dims'])==tuple(view['size'])
                   for i,view in zip(link.layout['ids'],link.layout['views']))

    def locked(self,i):
        return bool(self.draft and i in self.draft['ids'] or
                    (not self.f.booth.includes(i) and any(link.generation and i in link.layout['ids'] for link in self.links.values())))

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
                  active=bool(self.selected and self.live_link(self.links[self.selected])),draft=None,plan=None,selected=self.selected,
                  plans=[dict(key=k,ids=l.layout['ids'],active=self.live_link(l),landmarks=bool(l.layout.get('landmarks')),
                              objects=bool(l.layout.get('objects')),warning=l.warning)
                         for k,l in self.links.items()])
        if self.selected and not self.draft:
            data['warning']=self.warning or self.links[self.selected].warning
        if self.draft:
            if self.walk:
                self.check_walk()
            if self.automatic and self.samples is not None and self.f.clock()-self.started>10:
                self.samples=None
                self.warning='The scan timed out. Check both live views and try again.'
                self.hints=['Scan timed out']*2
            views=self.draft['views']
            data['warning']=self.warning
            issue=self.issue()
            data['draft']=dict(ids=self.draft['ids'],assist=self.assist,automatic=self.automatic,method=self.method,
                               walking=bool(self.walk),testing=self.testing,
                               hints=self.hints,fit=self.fit,issue=issue,counts=[len(v['marks']) for v in views])
        if self.layout:
            data['plan']={k:v for k,v in self.layout.items() if k not in ('views','matrices','fundamental')}
        return data

    def issue(self):
        if self.method=='landmarks':
            return self.point_issue
        if self.method=='points':
            self.fit=None
            try:
                self.fit=five_points(self.draft['views'])
            except ValueError as error:
                return str(error)
            return ''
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
            self.draft=self.samples=self.walk=None
            self.warning=''
            self.revision=str(time.monotonic_ns())

    def message(self,i,kind,*values):
        if kind=='size':
            self.f.running[i]['dims']=values[0]
            self.activate()
            self.f.projections.refresh()
            self.f.booth.attach(i)
            self.f.venue.attach()
        elif kind in ('marks','features','probe','step'):
            token,item=values
            if not self.draft or token!=self.revision or i not in self.draft['ids']:
                return
            index=self.draft['ids'].index(i)
            if kind=='marks' and not self.automatic:
                self.draft['views'][index]['marks']=item
                if self.method=='points':
                    self.issue()
                elif self.method=='landmarks':
                    self.fit=self.matrices=self.fundamental=None
                    self.point_issue=''
                    counts=[len(v['marks']) for v in self.draft['views']]
                    if counts[0]==counts[1] and counts[0]>=3:
                        try:
                            self.matrices,self.fundamental,self.fit=fit_any(self.draft['views'])
                        except ValueError as exc:
                            self.point_issue=str(exc)
                    # Five points on one surface keep the earlier behaviour: the next click tests the mapping.
                    self.set_testing(bool(self.matrices) and counts==[5,5])
            elif kind=='step' and self.walk:
                self.walk.add(index,*item)
            elif kind=='features' and self.automatic and self.samples is not None:
                self.samples[index]=item
                self.hints[index]='Comparing views…'
                if len(self.samples)==2:
                    self.propose()
            elif kind=='probe' and self.method=='landmarks' and self.fit and self.fundamental:
                other=self.draft['ids'][1-index]
                ends=sight(self.fundamental,item,self.draft['views'][1-index]['size'],reverse=index==1)
                if ends:
                    self.warning=''
                    self.send(i,'dot',(token,item))
                    self.send(other,'ray',(token,ends))
                else:
                    self.warning='That detail lies outside the other view.'
            elif kind=='probe' and self.method=='landmarks' and self.fit:
                mapped=map_point(self.matrices[index],item)
                w,h=self.draft['views'][1-index]['size']
                if mapped and 0<=mapped[0]<w and 0<=mapped[1]<h:
                    self.warning=''
                    self.send(i,'dot',(token,item))
                    self.send(self.draft['ids'][1-index],'dot',(token,tuple(map(round,mapped))))
                else:
                    self.warning='That detail maps outside the other view. Check the point numbers.'
            elif kind=='probe' and self.automatic and self.fit:
                self.compare(index,item)
        elif kind=='projected':
            key,stamp,batch=values
            link=next((l for l in self.links.values() if l.generation and l.generation==key),None)
            if link and i in link.layout['ids'] and len(batch)==len(link.pairs):
                for pair,(events,proof) in zip(link.pairs,batch):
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
        self.preview(marks)

    def preview(self,marks):
        for i,view,quad in zip(self.draft['ids'],self.draft['views'],marks):
            view['marks']=quad
            self.send(i,'suggest',(self.revision,quad))
        self.hints=['Check the outline on the floor']*2

    def check_walk(self,finish=False):
        import cv2 as cv
        import numpy as np
        elapsed=self.f.clock()-self.walk.started
        count=len(self.walk.matches())
        self.hints=[f'{count} matched positions · {max(0,WINDOW-int(elapsed))} s left']*2
        if not finish and elapsed<WINDOW and (count<24 or count<=self.last_attempt+3):
            return
        self.last_attempt=count
        try:
            marks,self.fit=self.walk.solve([v['size'] for v in self.draft['views']])
        except (ValueError,cv.error,np.linalg.LinAlgError) as err:
            self.warning=str(err) if isinstance(err,ValueError) else 'Could not fit the walking path.'
            if not finish and elapsed<WINDOW:
                return
            self.hints=['No reliable walking match']*2
        else:
            self.warning=''
            self.preview(marks)
        for i in self.draft['ids']:
            self.send(i,'stop-walk',self.revision)
        self.walk=None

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

    def set_testing(self,enabled):
        """In test mode a click shows where a detail lands in the other view instead of adding a point."""
        if enabled!=self.testing:
            self.testing=enabled
            for i in self.draft['ids']:
                self.send(i,'probe-mode',(self.revision,enabled))

    def start_draft(self,method,assist=False):
        self.method=method
        self.point_issue=''
        self.matrices=self.fundamental=None
        self.testing=False
        automatic=method in ('walk','features')
        self.warning=''
        self.automatic,self.assist=automatic,assist
        self.hints=['Finding stationary details…']*2 if automatic else ['','']
        self.samples={} if method=='features' else None
        self.started=self.f.clock()
        self.walk=Walk(self.started) if method=='walk' else None
        self.last_attempt=0
        self.fit=None
        self.revision=str(time.monotonic_ns())
        for i,view in zip(self.draft['ids'],self.draft['views']):
            view['marks']=[]
            command={'landmarks':'landmarks','features':'find-overlap','walk':'walk','points':'five',
                     'manual':'mark-assisted' if assist else 'mark'}[method]
            self.send(i,command,self.revision)
            if method=='landmarks':
                self.send(i,'mark-limit',(self.revision,POINT_LIMIT))

    def apply(self,msg):
        with self.f.lock:
            if msg.get('revision')!=self.revision:
                raise ValueError('The layout changed. Check the current plan and try again.')
            action=msg.get('action')
            if self.f.venue.mark or self.f.venue.enabled and action in ('begin','reuse','unlink'):
                raise ValueError('Finish the floor marks or pause map counting before changing links.')
            if action=='project-boundary' and not self.draft:
                self.f.projections.toggle(msg)
                self.revision=str(time.monotonic_ns())
                return
            if action in ('booth-start','booth-stop') and not self.draft:
                if action=='booth-start':
                    self.f.booth.configure(msg)
                else:
                    self.f.booth.stop()
                self.revision=str(time.monotonic_ns())
                return
            if action=='choose' and not self.draft:
                key=msg.get('key')
                if type(key)!=int or key!=0 and key not in self.links:
                    raise ValueError('Choose a saved camera pair.')
                self.selected=key or None
                self.warning=''
                self.revision=str(time.monotonic_ns())
                return
            if action=='begin' and not self.draft:
                if self.f.booth.key:
                    raise ValueError('Pause the booth total before changing alignment.')
                ids=msg.get('ids')
                if (not isinstance(ids,list) or len(ids)!=2 or ids[0]==ids[1]
                        or not all(type(i)==int and i in self.eligible() for i in ids)):
                    raise ValueError('Choose two different editable cameras.')
                if any(set(ids)==set(l.layout['ids']) for l in self.links.values()):
                    raise ValueError('This pair is already aligned. Unlink it before matching again.')
                assist=msg.get('assist',False)
                automatic=msg.get('automatic',False)
                if type(assist) is not bool or type(automatic) is not bool or (automatic and assist):
                    raise ValueError('Invalid corner assistance option.')
                method=msg.get('method','features' if automatic else 'manual')
                if method not in ('walk','points','features','manual','landmarks') or (assist and method!='manual'):
                    raise ValueError('Choose a supported alignment method.')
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
                self.selected=None
                self.draft=dict(ids=ids,views=views)
                if not self.f.display:
                    for index,i in enumerate(ids):
                        self.send(i,'arrange',index)
                self.start_draft(method,assist)
                return
            if self.draft:
                if action=='cancel':
                    self.cancel()
                    return
                if action=='finish-walk' and self.walk:
                    self.check_walk(True)
                    return
                if action in ('manual','points','landmarks','walk','retry') and self.automatic:
                    self.start_draft(self.method if action=='retry' else action,action=='manual')
                    return
                if action=='test' and self.method=='landmarks':
                    enabled=msg.get('enabled')
                    if type(enabled) is not bool or enabled and not self.fit:
                        raise ValueError('Match the points first, then test a detail.')
                    self.set_testing(enabled)
                    return
                if action=='undo' and not self.automatic:
                    i=msg.get('camera')
                    if type(i)!=int or i not in self.draft['ids']:
                        raise ValueError('Unknown camera.')
                    self.send(i,'unmark',self.revision)
                    return
                if action=='apply':
                    w,h=msg.get('width'),msg.get('depth')
                    relative=self.method!='manual'
                    if not relative and not all(type(n)==int and 50<=n<=10000 for n in (w,h)):
                        raise ValueError('Enter dimensions in whole centimetres from 50 to 10,000.')
                    if not all(self.ready(i) for i in self.draft['ids']):
                        raise ValueError('Wait for both cameras to resume before saving.')
                    if self.method=='landmarks':
                        if (not self.fit or msg.get('confirmed') is not True or
                                msg.get('count')!=self.fit['matches']):
                            raise ValueError(self.point_issue or 'Check the matching numbers and confirm again.')
                        model=(dict(matrices=self.matrices) if self.matrices else
                               dict(fundamental=self.fundamental,objects=True))
                        # Details the match left out are not saved, so the rest keep one numbering.
                        left=set(self.fit.get('left',()))
                        views=[dict(v,marks=[p for k,p in enumerate(v['marks'],1) if k not in left])
                               for v in self.draft['views']]
                        fit={k:v for k,v in self.fit.items() if k!='left'}
                        self.save(dict(**{**self.draft,'views':views},landmarks=True,fit=fit,areas=[],**model))
                        return
                    needed=5 if self.method=='points' else 4
                    if any(len(v['marks'])!=needed for v in self.draft['views']):
                        raise ValueError(f'Both views need {needed} floor points.')
                    warning=self.issue()
                    if warning:
                        raise ValueError(warning)
                    if relative:
                        if not self.fit or msg.get('confirmed') is not True:
                            raise ValueError('Check both outlines and confirm they cover the same floor.')
                        # Rectify the patch to a relative grid. These are approximate
                        # preview units, never a measured physical distance.
                        a,b,c,d=self.draft['views'][0]['marks'][:4]
                        w=round((dist(a,b)+dist(c,d))/2)
                        h=round((dist(a,d)+dist(b,c))/2)
                    area=dict(name='Shared overlap' if relative else 'Whole booth',
                              vertices=[[0,0],[w,0],[w,h],[0,h]])
                    views=[dict(size=v['size'],marks=v['marks'][:4]) for v in self.draft['views']]
                    self.save(dict(ids=self.draft['ids'],views=views,width=w,depth=h,relative=relative,areas=[area]))
                    return
            if self.layout:
                if action=='unlink':
                    if self.f.booth.key:
                        raise ValueError('Pause the booth total before removing alignment.')
                    self.save(None)
                    return
                if action=='reuse' and not self.layout.get('landmarks'):
                    if self.f.booth.key or msg.get('confirmed') is not True:
                        raise ValueError('Pause the booth total and confirm the switch to individual points.')
                    views=self.layout['views']
                    matrices,fit=fit_points(views)
                    self.save(dict(ids=self.layout['ids'],views=views,areas=[],landmarks=True,
                                   matrices=matrices,fit=fit))
                    return
                if self.layout.get('landmarks'):
                    raise ValueError('This pair matches points only. Set counting boundaries under the previews.')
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
        key=self.selected
        # Adding an area to a saved match is not a new look at the cameras.
        known=self.links[key].layout['views'] if key is not None else None
        matched=layout['ids'] if layout and layout['views']!=known else []
        pairs=pairs_for(layout) if layout else []
        if layout:
            for i in layout['ids']:
                count=sum(len(l.pairs) for k,l in self.links.items() if k!=key and i in l.layout['ids'])
                if count+len(pairs)>12:
                    raise ValueError(f'Camera {i} supports 12 shared areas across its saved pairs.')
        self.cancel()
        if key is not None:
            self.deactivate(self.links[key])
        with self.f.db as db:
            if layout:
                for area,pair in zip(layout['areas'],pairs):
                    if 'id' not in area:
                        area['id']=db.execute('INSERT INTO shared_areas(name,first,second) VALUES(?,?,?)',
                                              (area['name'],*layout['ids'])).lastrowid
                    pair.area_id=area['id']
                key=db.execute('INSERT OR REPLACE INTO alignment(id,layout) VALUES(?,?)',
                               (key,json.dumps(layout))).lastrowid
                self.links[key]=Link(layout,pairs)
                self.selected=key
            elif key is not None:
                db.execute('DELETE FROM alignment WHERE id=?',(key,))
                del self.links[key]
                self.selected=next(iter(self.links),None)
        self.revision=str(time.monotonic_ns())
        self.warning=''
        self.activate()
        self.renew(matched)
        self.f.projections.refresh()
        self.f.venue.refresh()

    def renew(self,ids):
        for i in ids:
            moved=((self.f.running.get(i) or {}).get('quality') or {}).get('moved')
            others=[link.layout['ids'] for k,link in self.links.items() if k!=self.selected and i in link.layout['ids']]
            if moved and others:
                self.warning=(f'Camera {i} had moved. Match it again with camera '
                              +' and '.join(str(j) for ids in others for j in ids if j!=i)+' too.')
            self.f.views.renew(i)

    def activate(self):
        for link in self.links.values():
            if not link.generation:
                self.start_link(link)

    def start_link(self,link):
        layout=link.layout
        views=list(zip(layout['ids'],layout['views']))
        for i,v in views:
            job=self.f.running.get(i)
            if not job or not job.get('dims') or job['stop'] is not None:
                return
            if tuple(job['dims'])!=tuple(v['size']):
                link.warning='Preview size changed. Unlink and align this pair again.'
                if self.links.get(self.selected) is link and not self.draft:
                    self.warning=link.warning
                return
        if self.warning==link.warning:
            self.warning=''
        link.warning=''
        if layout.get('landmarks'):
            return
        for pair in link.pairs:
            self.f.begin_pair(pair)
        link.generation=link.pairs[0].key
        for i,v in views:
            specs=[(a['name'],project(layout,v,a)) for a in layout['areas']]
            self.send(i,'project',(link.generation,i==layout['ids'][1],specs,layout['ids']))

    def deactivate(self,link=None):
        if link is None:
            link=self.links.get(self.selected)
        if link and link.generation:
            generation=link.generation
            link.generation=None
            for pair in link.pairs:
                if pair.key:
                    self.f.end_pair(pair)
            for i in link.layout['ids']:
                self.send(i,'unproject',generation)

    def finish(self,i):
        if self.draft and i in self.draft['ids']:
            self.cancel()
            self.warning='Alignment cancelled because a camera stopped.'
        for link in self.links.values():
            if i in link.layout['ids']:
                self.deactivate(link)
