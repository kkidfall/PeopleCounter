"""CAVIAR across/along views aligned by burned-in timecodes, no file seeking."""
import csv
from agreement import Agreement
from passage import confirmations
from benchmark_videos import BENCH,FPS,annotations,verify_video
from benchmark_crowds import write_events
from counter import configured_counter
from floor import Floor
import detector
from benchmark_videos import CAVIAR_MODES as MODES
from overlap_scores import scores

# Front frame start, exclusive end, front frame minus corresponding corridor frame.
WINDOWS={'ThreePastShop1':(1100,1250,78),'ThreePastShop2':(480,640,77),
         'OneStopMoveEnter1':(870,1090,77)}
CHECK={'ShopAssistant1':76,'ShopAssistant2':78,'TwoEnterShop1':78,
       'TwoEnterShop2':78,'TwoLeaveShop2':77}
# Approximate shared plane in nominal units, not physical survey measurements.
PLANE=[[0,0],[300,0],[300,150],[0,150]]
IMAGES={1:[[197,266],[326,266],[334,326],[189,326]],
        2:[[88,435],[99,377],[441,377],[456,435]]}


def setup():
    return {i:Floor(dict(image=marks,cm=PLANE,boundary_cm=PLANE,
                         size=[720,540],margin_cm=8)) for i,marks in IMAGES.items()}


def run(row,detect,guarded=False):
    import cv2
    clip=row['clip']
    start,end,offset=row['start'],row['end'],CHECK[clip] if clip in CHECK else WINDOWS[clip][2]
    floors=setup()
    caps={i:cv2.VideoCapture(str(verify_video(clip+suffix)),cv2.CAP_FFMPEG)
          for i,suffix in [(1,''),(2,'cor')]}
    counters={}
    groups={}
    repeats={}
    events={}
    modes=('classic',) if guarded else MODES
    for mode in modes:
        pair=Agreement(dict(name='Booth',cameras=[1,2],radius_cm=75,seconds=.6),floors)
        groups[mode]=pair
        pair.begin(1,0)
        aligned=Agreement(dict(name='Boundary',cameras=[1,2],radius_cm=75,seconds=.6,boundary_match=True),floors)
        groups[mode+'_boundary']=aligned
        aligned.begin(1,0)
        assist=Agreement(dict(name='Assist',cameras=[1,2],radius_cm=75,seconds=.8,
                              policy='assist',boundary_match=True),floors)
        groups[mode+'_assist']=assist
        assist.begin(1,0)
        if guarded:
            guard=Agreement(dict(name='Guarded',cameras=[1,2],radius_cm=75,seconds=.8,
                                 policy='guarded',boundary_match=True),floors)
            groups[mode+'_guarded']=guard
            guard.begin(1,0)
            events[mode+'_guarded']={'enter':[],'leave':[]}
            for policy in ('assist','guarded'):
                test=Agreement(dict(name='Repeat',cameras=[1,2],radius_cm=75,seconds=.8,
                                    policy=policy,boundary_match=True),floors)
                test.begin(1,0)
                key=mode+'_'+policy+'_echo'
                repeats[key]=test
                groups[key]=test
                events[key]={'enter':[],'leave':[]}
        for i,cal in floors.items():
            c=configured_counter(cal.preview,True,True)
            c.floor=cal
            counters[mode,i]=c
        for k in ('front','corridor','both','boundary','assist'):
            events[mode+'_'+k]={'enter':[],'leave':[]}
    echoes={}
    try:
        for i,cap in caps.items():
            if cap.get(cv2.CAP_PROP_FPS)!=FPS:
                raise ValueError('Unexpected FPS')
            for _ in range(start-(offset if i==2 else 0)):
                if not cap.grab():
                    raise ValueError('Incomplete recording')
        for f in range(start,end):
            now=f/FPS
            for i,cap in caps.items():
                ok,frame=cap.read()
                if not ok:
                    raise ValueError('Incomplete window')
                strong,low=detector.tracking_boxes(detect,cv2.resize(frame,(720,540)),overlap=True)
                for mode in modes:
                    c=counters[mode,i]
                    c.update_boxes(strong,low,mode,.05)
                    observations=[(d,x/720,y/540) for d,x,y in c.events]
                    for group in (groups[mode],groups[mode+"_boundary"],groups[mode+"_assist"]):
                        group.add(i,now,observations,now)
                    if guarded:
                        proof=confirmations(c,now) if i==2 else ()
                        guard.add(i,now,observations,now,proof)
                        # Separate fault injection. Repeat every secondary event
                        # after three frames with no additional track evidence.
                        noisy=observations
                        if i==2:
                            if observations:
                                echoes[f+3]=observations
                            noisy=observations+echoes.pop(f,[])
                        for repeat in repeats.values():
                            repeat.add(i,now,noisy,now,proof)
                    for inside,*_ in c.events:
                        events[mode+('_front' if i==1 else '_corridor')]['enter' if inside else 'leave'].append(f)
            for mode,group in groups.items():
                for e,tag in group.advance(now,closing=f==end-1):
                    events[mode+'_both' if mode in MODES else mode]['enter' if e.inside else 'leave'].append(round(e.stamp*FPS))
    finally:
        for cap in caps.values():
            cap.release()
    for result in events.values():
        for hits in result.values():
            hits.sort()
    return events,groups


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Decline telemetry before testing')
    import argparse
    parser=argparse.ArgumentParser()
    options=parser.add_mutually_exclusive_group()
    options.add_argument('--remaining',action='store_true')
    options.add_argument('--check',action='store_true')
    parser.add_argument('--guarded',action='store_true',help='Compare classic assistance and guarded fusion in separate logs')
    args=parser.parse_args()
    prefix='check' if args.check else 'remaining' if args.remaining else 'pair'
    if args.guarded:
        prefix='guard-'+prefix
    sources=annotations(True)
    if args.check:
        with (BENCH/'crowds.csv').open() as file:
            sources=[r for r in csv.DictReader(file) if r['clip'] in CHECK]
    detect=detector.load()
    with (BENCH/f'{prefix}-events.csv').open('w',newline='') as out,(BENCH/f'{prefix}-audit.csv').open('w',newline='') as audit:
        writer=csv.writer(out)
        stats=csv.writer(audit)
        writer.writerow('split clip start variant direction grouped visual_frame visual_seconds model_frame model_seconds result'.split())
        stats.writerow('clip start tracker direction estimate upper paired single ambiguous skipped_both_directions held_both_directions added_both_directions'.split())
        for source in sources:
            if args.check:
                windows=[(int(source['start']),int(source['end']))]
            elif source['clip'] in WINDOWS:
                left,right,offset=WINDOWS[source['clip']]
                windows=[(offset,left),(right,int(source['frames']))] if args.remaining else [(left,right)]
            else:
                continue
            for start,end in windows:
                row=dict(source,split=prefix,start=start,end=end)
                for d in ('enter','leave'):
                    row[d]=' '.join(x for x in source[d].split() if start<=int(x)<end)
                events,groups=run(row,detect,args.guarded)
                for variant,result in events.items():
                    write_events(writer,row,variant,result)
                for mode,group in groups.items():
                    for d in ('enter','leave'):
                        stats.writerow([row['clip'],start,mode,d,*group.counts[d].values(),group.skipped,group.held,group.added])
                print(row['clip'],start,groups['classic_guarded' if args.guarded else 'classic'].summary())
                out.flush()
    for tol in (20,10):
        print('Tolerance',tol,'| matched reference extra 2+matched 2+ref 3+matched 3+ref')
        for (case,variant),values in scores(tol,prefix).items():
            if case=='all':
                print(variant,*values)


if __name__=='__main__':
    main()
