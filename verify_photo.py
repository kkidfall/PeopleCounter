"""Optional positive-control integration check. No video device or network input."""
import hashlib
from pathlib import Path
from unittest.mock import patch

import detector


def main():
    path = Path(__file__).resolve().parent / 'tests' / 'oval-office.jpg'
    if hashlib.sha256(path.read_bytes()).hexdigest() != '121ca663461a2e67ae8a6f41e594cc6699395f6579e784dcb1791c81af8e9a0a':
        raise ValueError('Unexpected test image')
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name != 'DECLINED':
        raise RuntimeError('Set telemetry consent to declined in the test home')
    import cv2
    import openvino
    print('CPU', openvino.__version__)
    detect = detector.load()
    image = cv2.imread(str(path))
    with patch.object(detector, 'boxes', wraps=detector.boxes) as parsed:
        found = detect(image)
        rows = parsed.call_args.args[0]
        print('Shape', image.shape, 'detections',found)
        print('Peak person score',max((float(r[2]) for r in rows if r[0]>=0 and r[1]==1),default=0))
    # The manually checked point is inside the standing person's torso.
    if not any(l < 245 < r and t < 215 < b for l,t,r,b in found):
        raise AssertionError('No accepted person box over the expected torso')


if __name__ == '__main__':
    main()
