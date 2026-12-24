"""Exercise the packaged Mac window using two temporary local test clips only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import cv2
import numpy as np

root=Path(__file__).resolve().parents[1]
executable=Path(sys.argv[1]).resolve()
if executable.name!='PeopleCounter' or not executable.is_relative_to(root):
    raise SystemExit('Use a Mac bundle extracted inside this project')
image=cv2.imread(str(root/'tests/oval-office.jpg'))
assert image.shape==(435,655,3)
with tempfile.TemporaryDirectory(dir=root/'.local/packaging') as directory:
    home=Path(directory)
    feeds=[]
    for i in [1,2]:
        name=home/f'input-{i}.avi'
        output=cv2.VideoWriter(str(name),cv2.VideoWriter_fourcc(*'MJPG'),10,(960,540))
        assert output.isOpened()
        for n in range(900):
            frame=np.zeros((540,960,3),np.uint8)
            position=min(290,max(0,abs((n%100)-50)*8-50))
            x=position if i==1 else 290-position
            frame[45:480,x:x+655]=image
            output.write(frame)
        output.release()
        feeds.append(dict(id=i,name=f'Test file {i}',source=str(name),zone=[960,540,380,60,850,500,6]))
    config=home/'sources.json'
    config.write_text(json.dumps(dict(feeds=feeds)))
    subprocess.run([str(executable),'--feeds',str(config),'--view'],cwd=home,check=True,
                   env=dict(os.environ,HOME=directory,TMPDIR=directory))
