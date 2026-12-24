"""Offline fixed-region evaluation. Candidate boxes use crop-local pixels."""
from pathlib import Path
from unittest.mock import patch
import hashlib
import detector

# Freeze regions and manual counts before scoring. Ignore edge-only fragments.
CASES = [
    (4, (1340,1540,1980,1828), 3),  # three walkers in front of signs
    (5, (220,1924,1260,2524), 5),   # three at doorway and two walking away
    (6, (1630,0,2480,432), 2),     # two pedestrians at curb
    (7, (300,0,1660,680), 1),      # lone walker
]


def main():
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    if OptInChecker().check(False).name != 'DECLINED':
        raise RuntimeError('Decline test telemetry first')
    import cv2
    root = Path(__file__).resolve().parent
    for line in (root/'tests/overhead.sha256').read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((root/name).read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    detect = detector.load()
    original = detector.boxes
    for index,(x,y,r,b),expected in CASES:
        image = cv2.imread(str(root/f'tests/overhead-{index}.jpg'))[y:b,x:r]
        with patch.object(detector,'boxes',wraps=original) as parsed:
            found = detect(image)
        print(index, 'expected',expected,'accepted',len(found),found)
        for row in parsed.call_args.args[0]:
            if row[0]<0:
                break
            if row[1]==1:
                print('  score %.6f'%row[2],tuple(int(a*z) for a,z in zip(row[3:],(r-x,b-y,r-x,b-y))))

if __name__ == '__main__':
    main()
