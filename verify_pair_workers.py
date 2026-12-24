"""Exercise guarded counting with two worker processes and aligned public extracts."""
import argparse
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from benchmark_videos import BENCH,verify_video
from benchmark_pairs import WINDOWS,IMAGES
from calibrate import run
from fleet import Fleet
from verify_workers import wait


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Decline telemetry before testing')
    parser=argparse.ArgumentParser()
    parser.add_argument('--mask-primary',action='store_true',
                        help='Test sustained-track confirmations with a black primary input')
    mask=parser.parse_args().mask_primary
    import cv2 as cv
    with tempfile.TemporaryDirectory(dir='.') as folder:
        root=Path(folder).resolve()
        cfg=json.loads((BENCH/'agreement-example.json').read_text())
        clip='ThreePastShop1'
        start,end,offset=WINDOWS[clip]
        for i,feed in enumerate(cfg['feeds']):
            path=root/f'cam{i}.avi'
            feed['source']=str(path)
            del feed['floor']
            cap=cv.VideoCapture(str(verify_video(clip+('cor' if i else ''))),cv.CAP_FFMPEG)
            writer=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),25,(384,288))
            try:
                assert writer.isOpened()
                for _ in range(start-i*offset):
                    assert cap.grab()
                for _ in range(end-start):
                    ok,img=cap.read()
                    assert ok
                    if mask and i==0:
                        img[:]=0
                    writer.write(img)
            finally:
                writer.release()
                cap.release()
        original=root/'initial.json'
        original.write_text(json.dumps(cfg))
        for i in (1,2):
            output=root/f'calibrated{i}.json'
            def clicks(title,callback):
                for x,y in IMAGES[i]:
                    callback(cv.EVENT_LBUTTONDOWN,x,y,0,None)
            # Use real frame decoding and drawing. Stub only interactive window I/O.
            with patch.multiple(cv,namedWindow=lambda *a:None,setMouseCallback=clicks,
                                imshow=lambda *a:None,waitKey=lambda ms:13,
                                getWindowProperty=lambda *a:1,destroyAllWindows=lambda:None):
                run(original,[600+i,300,150,output])
            assert original.exists()
            original=output
        cfg=json.loads(original.read_text())
        fleet=Fleet(root/'session.db',cfg)
        try:
            fleet.start(601)
            fleet.start(602)
            wait(fleet,lambda:len(fleet.running)==2 and all(j['last'] for j in fleet.running.values()))
            wait(fleet,lambda:not fleet.running,timeout=45)
            for i in (601,602):
                row=fleet.state(i)['history'][0]
                print(row)
                assert row['result']=='Finished'
            saved=fleet.state(601)['agreement'][0]['history'][0]
            print(saved)
            assert saved['policy']=='guarded' and saved['enter']['estimate']>0
            assert 'recovered' in saved and saved['added']>=saved['recovered']
            assert not saved['pending']
            if mask:
                assert saved['recovered']==saved['added']>0
                assert saved['enter']['paired']==saved['leave']['paired']==0
        finally:
            fleet.close()
        fleet=Fleet(root/'session.db',cfg)
        try:
            assert fleet.state(602)['agreement'][0]['history'][0]==saved
        finally:
            fleet.close()


if __name__=='__main__':
    main()
