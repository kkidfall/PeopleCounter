"""Exercise guarded counting with two worker processes and aligned public extracts."""
import argparse
import json
import tempfile
from pathlib import Path


from benchmark_videos import BENCH,verify_video
from benchmark_pairs import WINDOWS,IMAGES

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
                for j in range(end-start):
                    ok,img=cap.read()
                    assert ok
                    if mask and i==0:
                        img[:]=0
                    if j==0:
                        for _ in range(35):
                            writer.write(img)
                    writer.write(img)
            finally:
                writer.release()
                cap.release()
        del cfg['agreement']
        fleet=Fleet(root/'session.db',cfg,True)
        class Preview:
            def __init__(self):
                self.labels={}
            def push(self,i,key,jpg,labels=()):
                if jpg:
                    self.labels[i]=[x['name'] for x in labels]
        preview=fleet.display=Preview()
        try:
            runs=[fleet.start(i) for i in (601,602)]
            wait(fleet,lambda:len(preview.labels)==2)
            wizard=fleet.alignment
            wizard.apply(dict(action='begin',ids=[601,602],revision=wizard.revision))
            for idx,run_id in enumerate(runs):
                for x,y in IMAGES[idx+1]:
                    fleet.edit_spot(601+idx,run_id,('mouse',[x/719,y/539]*2))
            wait(fleet,lambda:wizard.state()['draft']['counts']==[4,4])
            wizard.apply(dict(action='apply',width=300,depth=150,revision=wizard.revision))
            wizard.apply(dict(action='add',name='Inside',vertices=[[30,10],[270,10],[270,145],[30,145]],revision=wizard.revision))
            wait(fleet,lambda:all(v==['Whole booth','Inside'] for v in preview.labels.values()))
            print('Both views projected',preview.labels)
            wait(fleet,lambda:not fleet.running,timeout=45)
            for i in (601,602):
                row=fleet.state(i)['history'][0]
                print(row)
                assert row['result']=='Finished'
            saved=[p['history'][0] for p in fleet.state(601)['agreement']]
            print(saved)
            assert all(not r['pending'] for r in saved)
            assert saved[0]['enter']['estimate']>0
            from reports import report
            rows=json.loads(report(fleet,True,dict(period=0,location=0,format='json'))['content'])['rows']
            assert any(r['type']=='shared_estimate' and r['in']==saved[0]['enter']['estimate'] for r in rows)
        finally:
            fleet.close()
        fleet=Fleet(root/'session.db',cfg,True)
        try:
            assert [p['history'][0] for p in fleet.state(602)['agreement']]==saved
            print('Stored layout, report and sessions verified')
        finally:
            fleet.close()


if __name__=='__main__':
    main()
