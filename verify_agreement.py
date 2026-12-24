"""Two local MJPEG test streams derived from a single licensed public video.

This exercises simultaneous decoding and inference, not independent viewpoints.
"""
import json
import tempfile
from pathlib import Path

from benchmark_videos import verify_video
from fleet import Fleet
from verify_workers import wait


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Decline telemetry before testing')
    import cv2
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        folder=Path(tmp).resolve()
        cfg=json.loads(Path('benchmark/agreement-example.json').read_text())
        cfg['agreement'][0].update(policy='union',boundary_match=False,radius_cm=65)
        cfg['feeds'][0]['tracker']='ocsort'
        cfg['feeds'][1]['tracker']='bytetrack'
        writers=[]
        for i,feed in enumerate(cfg['feeds']):
            feed['source']=str(folder/f'test{i}.avi')
            out=cv2.VideoWriter(feed['source'],cv2.VideoWriter_fourcc(*'MJPG'),15,(720,540))
            assert out.isOpened()
            writers.append(out)
        cap=cv2.VideoCapture(str(verify_video('TwoLeaveShop1')),cv2.CAP_FFMPEG)
        try:
            for f in range(190):
                ok,frame=cap.read()
                assert ok
                view=cv2.resize(frame,(720,540))
                writers[0].write(view)
                view2=cv2.flip(view,1)
                if 95<f<150:
                    view2[:]=0
                writers[1].write(view2)
        finally:
            cap.release()
            for out in writers:
                out.release()
        db=folder/'pair.sqlite3'
        fleet=Fleet(db,cfg)
        try:
            fleet.start(601)
            fleet.start(602)
            wait(fleet,lambda:len(fleet.running)==2 and all(j['last'] for j in fleet.running.values()))
            wait(fleet,lambda:not fleet.running,timeout=45)
            for i in (601,602):
                row=fleet.state(i)['history'][0]
                print(row)
                assert row['result']=='Finished'
            print(fleet.state(601)['agreement'])
        finally:
            fleet.close()
        fleet=Fleet(db,cfg)
        try:
            pair=fleet.state(602)['agreement'][0]['history'][0]
            assert pair['enter']['paired']==1 and pair['enter']['estimate']==1
            assert pair['leave']['single']==1 and pair['leave']['estimate']==1
        finally:
            fleet.close()


if __name__=='__main__':
    main()
