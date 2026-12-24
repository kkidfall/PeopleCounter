"""Drive the same local preview callback on a real public clip. No camera access."""
from benchmark_videos import verify_video
from app import Panel,HEADER
from counter import Gate
from detector import load,detect_region


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name!='DECLINED':
        raise RuntimeError('Test telemetry must be declined')
    import cv2 as cv
    import numpy as np
    v=cv.VideoCapture(str(verify_video('OneLeaveShopReenter1')),cv.CAP_FFMPEG)
    panel=Panel(cv,720,540,Gate((619,278),(394,278)))
    detect=load()
    selected=None
    followed=0
    for n in range(230):
        ok,im=v.read()
        assert ok
        if n<155:continue
        im=cv.resize(im,(720,540))
        boxes=detect_region(detect,im,(270,56,720,388))
        panel.draw(im,boxes,'Test')
        if selected is None:
            for l,t,r,b in boxes:
                x=(l+r)//2
                if 400<x<515 and 218<b<305:
                    for action in (cv.EVENT_LBUTTONDOWN,cv.EVENT_LBUTTONUP):
                        panel.mouse(action,x,HEADER+(t+b)//2,0,None)
                    selected=panel.selected
                    if selected is not None:
                        print('Selected at frame',n)
                        break
        elif panel.selected is selected and not selected.missed:
            followed+=1
    v.release()
    print('Visible follow frames',followed)
    assert followed>=5
    for _ in range(10):
        panel.draw(np.zeros((540,720,3),np.uint8),[],'Test')
    assert panel.selected is None and not panel.trail
    print('Lost track cleared')

if __name__=='__main__':
    main()
