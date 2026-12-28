"""Local-only worker IPC. Each child owns its decoder, inference runtime and zone."""
from pathlib import Path
from queue import Queue,Empty
import threading
from types import SimpleNamespace
from quality import Rate
import time
from urllib.parse import urlsplit


def check_source(source):
    if type(source) is int and 0 <= source <= 99:
        return
    if isinstance(source,str):
        url = urlsplit(source)
        if url.scheme in ('rtsp','http','https') and url.hostname and not url.username and not url.password:
            return
        if Path(source).suffix.lower() in ('.avi','.mp4','.mov','.mpg') and Path(source).is_file():
            return
    raise ValueError('Use a local camera index, direct stream without credentials, or existing video file.')


def run_feed(pipe, name, source, boundary, edit, region=None, booth=False, crowd=False, overlap=False, tracker="classic", calibration=None, verify_passages=False, spots=None, native=False, settings=None):
    import faults
    faults.trace(f'camera worker {name}')
    from passage import confirmations
    import app
    import detector
    from monitor import jpeg
    from counter import encode_zone, decode_zone, Polygon
    cap = reader = panel = None
    stop=threading.Event()
    rate=Rate()
    settings=settings or dict(capture='auto',analysis='standard')
    result = 'Stopped'
    try:
        app.require_display(native)
        from floor import Floor
        floor=Floor(calibration) if calibration is not None else None
        import cv2 as cv
        from health import Processing,foot_samples,detection_region
        processing=Processing(settings)
        detect = detector.load(settings.get('processor','CPU'))
        foot_at=0
        extractor=enrollment=None
        review_at=offset=0
        file_input = isinstance(source,str) and urlsplit(source).scheme not in ('rtsp','http','https')
        if file_input:
            cap = cv.VideoCapture(source,cv.CAP_FFMPEG)
            if not cap.isOpened():
                raise RuntimeError('Cannot open input')
        else:
            # Decode live sources continuously. Never build a queue of old 4K
            # frames during expensive passes. Preserve acquisition timestamps.
            frames=Queue(1)
            args=SimpleNamespace(camera=source,stream=source if isinstance(source,str) else None,
                                 capture=settings['capture'],device_key=settings.get('device_key'))
            reader=threading.Thread(target=app.capture,args=(cv,args,frames,stop),daemon=True)
            reader.start()
        interval = 1/max(1,min(60,cap.get(cv.CAP_PROP_FPS) or 25)) if file_input else 0
        panel = previous = None
        totals = [0,0]
        last = next_frame = sent = 0
        title = 'People Counter - '+name
        app.TITLE = title
        last_spots = None
        preview_at = 0
        marks_sent = None
        heads = None
        sample=sample_key=None
        renewed=0
        while True:
            if pipe.poll(max(0, next_frame-time.monotonic())):
                command = pipe.recv()
                if command=='stop':
                    break
                if command[0]=='cancel-enroll':
                    enrollment=None
                elif command[0]=='enroll':
                    if native and type(source)==int:
                        enrollment=command[1]
                elif command[0]=='renew-view':
                    processing.renew()
                    renewed+=1
                elif command[0]=='arrange' and edit and not native:
                    try:
                        cv.resizeWindow(title,610,round((app.HEADER+panel.height)*610/app.W))
                        cv.moveWindow(title,10+630*command[1],50)
                    except cv.error:
                        # Some window managers require the operator to position windows.
                        pass
                elif panel is not None:
                    panel.command(command)
                    if sample_key!=panel.marking:
                        sample=sample_key=None
                continue
            if file_input:
                ok, frame = cap.read()
                now = time.monotonic()
            else:
                try:
                    item=frames.get(timeout=.03)
                except Empty:
                    if edit and not native and panel and app.quit_requested(cv,panel):
                        break
                    continue
                ok=item is not None
                if ok:
                    now,frame=item
            if not ok:
                result = 'Finished' if file_input and panel else 'Failed: input lost'
                break
            next_frame = now+interval
            frame=processing.correct(frame)
            h,w = frame.shape[:2]
            scale = min(app.W/w,app.H/h)
            dims = (round(w*scale),round(h*scale))
            view = cv.resize(frame,dims)
            if panel is None:
                zone = decode_zone(boundary,*dims) if boundary and not floor else None
                panel = app.Panel(cv,*dims,zone,booth,crowd,tracker,floor,spots)
                region=detection_region(dims,settings,region)
                panel.focus=region
                if edit and not native:
                    app.preview_window(cv,title)
                    cv.setMouseCallback(title,panel.mouse)
                if edit and not floor:
                    pipe.send(('size',dims))
            if dims != (panel.width,panel.height):
                raise ValueError('Input size changed')
            if now-last>1:
                panel.counter.tracks.clear()
                for _,other in panel.spots.items.values():
                    other.tracks.clear()
                for other in panel.mirrors.values():
                    other.tracks.clear()
                for _,other in panel.shared:
                    other.tracks.clear()
            last = now
            active=overlap and (isinstance(panel.counter.zone,Polygon) or bool(panel.spots.items) or bool(panel.shared) or bool(panel.mirrors))
            boxes,weak=detector.analyse(detect,frame,view,processing.level,region,active,tracker)
            if edit:
                processing.movement(now,view,boxes)
                if processing.fresh:
                    pipe.send(('view',processing.fresh))
                    processing.fresh=None
            if enrollment and now>=enrollment[1]:
                token,requested=enrollment
                enrollment=None
                feature=None
                if panel.venue and panel.venue['enabled'] and not processing.moved and now-requested<4:
                    from staff_review import Extractor
                    extractor=extractor or Extractor()
                    feature=extractor.extract(frame,enroll=True)
                try:
                    pipe.send(('enrolled',token,now,feature))
                finally:
                    if feature is not None:
                        feature.fill(0)
                    del feature
            if panel.venue and panel.venue['enabled'] and not processing.moved and now>=foot_at:
                samples=foot_samples(view,boxes,panel.venue['marker'],panel.venue.get('heads'))
                epoch=panel.venue.get('compare')
                if (epoch is not None and native and type(source)==int and review_at<=now<panel.venue['review_until']
                        and time.time()<panel.venue.get('wall_end',float('inf'))):
                    from staff_review import Extractor
                    extractor=extractor or Extractor()
                    queries=[]
                    try:
                        queries.extend(extractor.queries(frame,dims,boxes,offset))
                        pipe.send(('feet',panel.venue['revision'],now,samples,epoch,queries))
                    finally:
                        for _,feature in queries:
                            feature.fill(0)
                    offset+=6
                    review_at=now+.28
                else:
                    pipe.send(('feet',panel.venue['revision'],now,samples))
                foot_at=now+.08
            if panel.automatic:
                from auto_align import features,stable
                if panel.motion:
                    point=panel.motion.observe(now,boxes,dims)
                    if now-panel.last_step>=.1:
                        pipe.send(('step',panel.marking,(now,point)))
                        panel.last_step=now
                elif not panel.walking and (panel.marking!=sample_key or (sample and now-sample[0]>=.55)):
                    sample_key=panel.marking
                    try:
                        local=features(cv,view,[*boxes,*weak])
                        if sample is None:
                            sample=(now,local)
                        else:
                            pipe.send(('features',sample_key,stable(cv,sample[1],local)))
                            sample=None
                        del local
                    except (AttributeError,cv.error,ValueError):
                        pipe.send(('features',sample_key,None))
                        sample=None
            if panel.probe:
                pipe.send(('probe',panel.marking,panel.probe))
                panel.probe=None
            stats=rate.observe(frame)
            if stats:
                stats.update(processor=detect.processor,available=detect.available,level=processing.level,
                             moved=processing.moved,obstructed=processing.obstructed,background=bool(processing.reference),view=processing.view,renewed=renewed)
                processing.tune(stats['fps'])
                pipe.send(('quality',stats))
            rendered = panel.draw(view,boxes,name,weak,embedded=native)
            if panel.marking and not panel.automatic:
                marks=(panel.marking,panel.marks.copy())
                if marks!=marks_sent:
                    pipe.send(('marks',*marks))
                    marks_sent=marks
            if panel.booth_total:
                from booth import boundary_events
                if heads is None:
                    from sightline import Heads
                    heads=Heads()
                heads.observe(now,boxes)
                key,boundary_source=panel.booth_total
                observed=boundary_events(panel,boundary_source,heads.trail)
                if observed:
                    pipe.send(('booth-events',key,now,observed))
            for gen,(secondary,areas,_) in panel.projections.items():
                batch=[]
                for _,c in areas:
                    events=[(inside,x/dims[0],y/dims[1]) for inside,x,y in c.events]
                    batch.append((events,confirmations(c,now) if secondary else ()))
                pipe.send(('projected',gen,now,batch))
            counter = panel.active_counter
            changed = previous is not panel.counter
            previous = panel.counter
            events = [(inside,x/dims[0],y/dims[1]) for inside,x,y in counter.events]
            for inside,_,_ in events:
                totals[0 if inside else 1] += 1
            proof = confirmations(counter,now) if verify_passages else ()
            if proof or events or changed or now-sent>=1:
                pipe.send(('frame',now,tuple(totals),encode_zone(panel.counter.zone,*dims),events,proof,panel.primary_edited))
                panel.primary_edited=False
                sent = now
            if not floor and (edit or spots):
                drawing=panel.drawing
                current=(panel.spots.snapshot(),drawing)
                if last_spots!=current:
                    pipe.send(('spots',*current))
                    last_spots=current
            if edit and native:
                if now>=preview_at:
                    pipe.send(('preview',jpeg(cv,view,panel),panel.spots.badges(totals)))
                    preview_at=now+.085
            elif edit:
                panel.spots.annotate(rendered[app.HEADER:,:panel.width],totals)
                cv.imshow(title,rendered)
                if app.quit_requested(cv,panel):
                    break
    except Exception as exc:
        if isinstance(exc,ValueError) and str(exc).startswith(('Saved area resolution changed','Recalibrate after changing')):
            result='Failed: saved layout has a different aspect ratio. Restore the previous resolution.'
        else:
            result = 'Failed: '+type(exc).__name__
            faults.record(f'camera worker {name}',exc)
    finally:
        stop.set()
        if reader is not None:
            reader.join(timeout=1)
        if cap is not None:
            cap.release()
        if edit and not native and panel is not None:
            import cv2
            cv2.destroyAllWindows()
        try:
            pipe.send(('end',result))
        except (EOFError,BrokenPipeError):
            pass
        pipe.close()
