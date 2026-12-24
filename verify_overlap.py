"""Replay one verified public file via the real feed worker, without a preview."""
import json
from benchmark_videos import BENCH,verify_video
from fleet import Fleet
from verify_workers import wait


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Decline telemetry first')
    config=json.loads((BENCH/'overlap-example.json').read_text())
    config['feeds'][0]['source']=str(verify_video('ThreePastShop1'))
    fleet=Fleet(':memory:',config)
    try:
        fleet.start(503)
        wait(fleet,lambda:not fleet.running,timeout=180)
        row=fleet.state(503)['history'][0]
        print(row)
        assert row['result']=='Finished'
        assert (row['entered'],row['departed'])==(2,5)
    finally:
        fleet.close()


if __name__=='__main__':
    main()
