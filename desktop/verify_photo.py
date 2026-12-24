"""Check the bundled Mac detector against the project's existing positive control."""
import runpy
import sys
from pathlib import Path

root=Path(__file__).resolve().parents[1]
runtime=Path(sys.executable).resolve()
resources=runtime.parents[2]
if resources.name != 'Resources' or not runtime.is_relative_to(root):
    raise SystemExit('Use the private interpreter in a project-local Mac test bundle')
entry=runpy.run_path(str(resources/'app/entry.py'))
entry['disable_telemetry']()
import detector, openvino, cv2, numpy
for mod in [detector, openvino, cv2, numpy]:
    if not Path(mod.__file__).resolve().is_relative_to(resources):
        raise RuntimeError('Imported an external dependency')
runpy.run_path(str(root/'verify_photo.py'),run_name='__main__')
entry['disable_telemetry']()
print('Only packaged inference modules used. Telemetry declined.')
