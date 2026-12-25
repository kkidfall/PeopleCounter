"""CPU throughput on three generated 4K MJPEG files. No device or stream."""
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import time

from fleet import Fleet
from verify_endurance import Display
from verify_workers import wait


def files(folder):
    import cv2 as cv
    import numpy as np
    from shutil import copyfile
    subject=cv.imread('tests/oval-office.jpg')[65:395,125:395]
    first=folder/'one.avi'
    writer=cv.VideoWriter(str(first),cv.VideoWriter_fourcc(*'MJPG'),12,(3840,2160))
    assert writer.isOpened()
    try:
        frame=np.zeros((540,960,3),np.uint8)
        for n in range(168):
            frame.fill(24)
            x=110+min(500,max(0,min(n-32,129-n)*14))
            frame[80:410,x:x+270]=subject
            writer.write(cv.resize(frame,(3840,2160)))
    finally:
        writer.release()
    for i in range(1,4):
        dest=folder/f'{i}.avi'
        copyfile(first,dest)
        yield dict(id=i,name=f'4K file {i}',source=str(dest),tracker='steady',crowd=True,booth=True)


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    assert OptInChecker().check(False).name=='DECLINED'
    os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
    with TemporaryDirectory(dir='.') as work:
        folder=Path(work).resolve()
        feeds=list(files(folder))
        assert all(Path(row['source']).is_file() for row in feeds)
        for mode in ('standard','native'):
            fleet=Fleet(folder/(mode+'.db'),dict(feeds=[dict(f,analysis=mode) for f in feeds]),True)
            fleet.display=Display()
            rates={i:[] for i in fleet.feeds}
            try:
                for i in rates:
                    fleet.start(i)
                wait(fleet,lambda:len(fleet.running)==3 and all(j.get('quality') for j in fleet.running.values()))
                start=sample=time.monotonic()
                while fleet.running:
                    fleet.tick()
                    now=time.monotonic()
                    if now-start>600:raise RuntimeError('4K test timed out')
                    if now>=sample and len(fleet.running)==3:
                        for i,job in fleet.running.items():
                            q=job['quality']
                            assert (q['width'],q['height'],q['level'])==(3840,2160,mode)
                            if q['fps'] is not None:rates[i].append(q['fps'])
                        sample=now+1
                    time.sleep(.01)
                for i in rates:
                    assert fleet.state(i)['history'][0]['result']=='Finished'
                    assert fleet.display.frames[i]>0 and rates[i]
                print(mode,'3 simultaneous 3840 x 2160 file workers, CPU, 12 fps input',
                      'median processed fps',[round(median(r),1) for r in rates.values()],
                      'previews',dict(fleet.display.frames),'elapsed',round(time.monotonic()-start,1),flush=True)
            finally:
                fleet.close()
        assert OptInChecker().check(False).name=='DECLINED'


if __name__=='__main__':
    main()
