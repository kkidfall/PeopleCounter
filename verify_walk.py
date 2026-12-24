"""Offline walk alignment evaluation on the three CAVIAR pairs. Never records frames."""
from contextlib import ExitStack
from collections import Counter
from walk_align import Motion,Walk
from benchmark_pairs import WINDOWS
from benchmark_videos import FPS,verify_video


def stream(clip,detect,overlap=False,window=None):
    import cv2 as cv
    import detector
    start,stop,offset=window or WINDOWS[clip]
    with ExitStack() as resources:
        caps=[]
        for suffix,skip in [('',start),('cor',start-offset)]:
            cap=cv.VideoCapture(str(verify_video(clip+suffix)),cv.CAP_FFMPEG)
            resources.callback(cap.release)
            assert cap.isOpened() and cap.get(cv.CAP_PROP_FPS)==FPS
            for _ in range(skip):
                assert cap.grab()
            caps.append(cap)
        for n in range(stop-start):
            pair=[]
            for cap in caps:
                ok,image=cap.read()
                assert ok
                strong,_=detector.analyse(detect,image,cv.resize(image,(720,540)),
                                          'standard',None,overlap,'steady')
                pair.append(strong)
            yield n/FPS,pair


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    import detector
    detect=detector.load()
    for clip in WINDOWS:
        freq=Counter()
        motion=[Motion(),Motion()]
        walk=Walk(0)
        eligible=paired=0
        sizes=[(720,540)]*2
        for stamp,boxes in stream(clip,detect):
            freq[tuple(map(len,boxes))]+=1
            points=[m.observe(stamp,b,size) for m,b,size in zip(motion,boxes,sizes)]
            eligible+=int(all(points))
            for i,p in enumerate(points):
                if not walk.series[i] or stamp-walk.series[i][-1][0]>=.1:
                    walk.add(i,stamp,p)
                    if i==1 and all(points):
                        paired+=1
        print(clip,'frames',sum(freq.values()),'one detection each',freq[1,1],
              'one motion candidate each',eligible,'sampled',paired,
              'distinct pairs',len(walk.matches()),flush=True)
        try:
            print('Review required',walk.solve(sizes))
        except ValueError as error:
            print('Declined',error,flush=True)


if __name__=='__main__':
    main()
