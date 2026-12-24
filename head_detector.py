"""Local benchmark only. TinyLens D-FINE nano, Apache-2.0."""
from pathlib import Path
import hashlib

MODEL=Path(__file__).resolve().parent/'.local'/'tinylens-head-small.onnx'
SHA256='8dffb3ac35dbad63bb6eabb574baab29b46ab2af7c526d4583d15975fe39cee7'


def load():
    if hashlib.sha256(MODEL.read_bytes()).hexdigest()!=SHA256:
        raise ValueError('Unexpected TinyLens weights')
    import openvino as ov
    import cv2
    net=ov.Core().compile_model(str(MODEL),'CPU')
    print(net.inputs,net.outputs)
    def detect(frame):
        h,w=frame.shape[:2]
        data=cv2.dnn.blobFromImage(frame,1/255,(640,640),swapRB=True)
        result=net([data])
        scores=result[net.output('scores')].reshape(-1)
        boxes=result[net.output('boxes')].reshape(-1,4)
        return [(round(float(x*w)),round(float(y*h)),round(float(a*w)),round(float(b*h)),round(float(s),4))
                for (x,y,a,b),s in zip(boxes,scores) if s>.4]
    return detect
