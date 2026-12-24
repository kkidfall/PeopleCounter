"""Local, blind-by-default video review. Does not write over reference annotations."""
import argparse
import csv
from pathlib import Path
from benchmark_videos import BENCH, FPS, annotations, verify_video


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('clip')
    parser.add_argument('--door',action='store_true')
    parser.add_argument('--marks',action='store_true',help='Show reference frames while reviewing')
    parser.add_argument('--frame',type=int,default=0)
    args=parser.parse_args()
    row=next((r for r in annotations(not args.door) if r['clip']==args.clip),None)
    if not row and not args.door:
        from benchmark_crowds import windows
        rows=[r for r in windows() if r['clip']==args.clip]
        if rows:
            row={d:' '.join(r[d] for r in rows) for d in ('enter','leave')}
            row['end']=max(int(r['end']) for r in rows)
    if not row:
        parser.error('Choose a clip name from the corresponding annotation CSV')
    import cv2 as cv
    import numpy as np
    cap=cv.VideoCapture(str(verify_video(args.clip)),cv.CAP_FFMPEG)
    frames=[]
    while True:
        ok,frame=cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    if 'frames' in row:
        assert len(frames)==int(row['frames'])
    else:
        assert len(frames)>=row['end']
    idx=args.frame
    marks=[]
    playing=False
    while True:
        idx=min(max(0,idx),len(frames)-1)
        view=cv.resize(frames[idx],(720,540))
        if args.door:
            cv.line(view,(394,278),(619,278),(0,255,255),1)
        else:
            cv.polylines(view,[np.array([[197,266],[326,266],[334,326],[189,326]])],True,(0,255,255),1)
        labels=[f'{idx}   {idx/FPS:.2f}s    E entry   L leave   U undo   S save   Q quit',
                'Space play/pause    A/D frame    J/K second    Marks '+str(len(marks))]
        if args.marks:
            labels.append('Reference near frame: '+', '.join(f'{d} {n}' for d in ('enter','leave')
                          for n in row[d].split() if abs(int(n)-idx)<=20))
        for j,line in enumerate(labels):
            cv.putText(view,line,(10,448+j*32),0,.51,(0,255,255),1,cv.LINE_AA)
        cv.imshow('Local review',view)
        k=cv.waitKey(40 if playing else 60)&255
        if k in (27,113) or cv.getWindowProperty('Local review',cv.WND_PROP_VISIBLE)<1:
            break
        if k==32:
            playing=not playing
        elif k in (101,108):
            marks.append((idx,idx/FPS,'enter' if k==101 else 'leave'))
            playing=False
        elif k==117 and marks:
            marks.pop()
        elif k==115:
            import time
            target=Path('.local')/f'review-{args.clip}-{time.time_ns()}.csv'
            with target.open('x',newline='') as out:
                writer=csv.writer(out)
                writer.writerow(('frame','seconds','direction'))
                writer.writerows(sorted(marks))
            print('Saved',target)
        elif k in (97,100,106,107):
            playing=False
            idx+={97:-1,100:1,106:-25,107:25}[k]
        elif playing:
            idx+=1
            if idx>=len(frames)-1:
                playing=False
    cv.destroyAllWindows()

if __name__=='__main__':
    main()
