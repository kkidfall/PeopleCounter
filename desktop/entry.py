"""Entry point for a private embedded interpreter, including spawned workers."""
import multiprocessing
import os
from pathlib import Path
import sys

APP = Path(__file__).resolve().parent
PAYLOAD = APP.parent
sys.path[:0] = [str(APP), str(PAYLOAD / 'packages')]


def disable_telemetry():
    # Never edit or trust an existing user-wide Intel preference. The bundle
    # carries its own opt-out, used by every process before importing OpenVINO.
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    OptInChecker.consent_file_base_dir = staticmethod(lambda: str(APP / 'policy'))
    if OptInChecker().check(False).name != 'DECLINED':
        raise RuntimeError('Local telemetry policy is missing or damaged.')


def data_directory():
    if sys.platform == 'win32':
        parent = Path(os.environ['LOCALAPPDATA'])
    elif sys.platform == 'darwin':
        parent = Path.home() / 'Library' / 'Application Support'
    else:
        parent = Path(os.environ.get('XDG_STATE_HOME') or Path.home()/'.local/state')
    return parent / 'PeopleCounter'


def check_worker(connection):
    import cv2
    import numpy as np
    import openvino
    import detector
    from openvino_telemetry.utils.opt_in_checker import OptInChecker
    detect = detector.load()
    result = detect(np.zeros((360,640,3),np.uint8))
    connection.send((cv2.__version__, openvino.__version__, len(result),
                     OptInChecker().check(False).name))
    connection.close()


def self_test():
    import dashboard
    import steady
    import sqlite3
    for name in ('index.html', 'panel.css', 'panel.js'):
        if not (dashboard.BASE/'web'/name).is_file():
            raise RuntimeError('Missing dashboard files')
    ctx = multiprocessing.get_context('spawn')
    receiver, sender = ctx.Pipe(duplex=False)
    child = ctx.Process(target=check_worker, args=(sender,))
    child.start()
    sender.close()
    try:
        if not receiver.poll(90):
            raise TimeoutError('CPU worker timed out')
        result = receiver.recv()
        child.join(5)
        if child.exitcode != 0 or result[2:] != (0, 'DECLINED'):
            raise RuntimeError(f'Unexpected CPU self-test result {result}')
        print('CPU self-test passed', sys.version.split()[0], 'SQLite', sqlite3.sqlite_version,
              'OpenCV', result[0], 'OpenVINO', result[1], 'telemetry', result[-1])
    finally:
        if child.is_alive():
            child.terminate()
            child.join()
        receiver.close()


def check_data_available(home):
    """Avoid resetting a running legacy session in the shared SQLite files.

    An older desktop can keep its engine running after its tab is closed.
    Use a read-only, zero-sharing handle probe. Never terminate old processes.
    """
    import ctypes as ct
    kernel=ct.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateFileW
    create.argtypes=[ct.c_wchar_p,ct.c_uint,ct.c_uint,ct.c_void_p,ct.c_uint,ct.c_uint,ct.c_void_p]
    create.restype=ct.c_void_p
    kernel.CloseHandle.argtypes=[ct.c_void_p]
    for file in ('counts.sqlite3','booths.sqlite3'):
        handle=create(str(home/file),0x80000000,0,None,3,0,None)
        if handle==ct.c_void_p(-1).value:
            error=ct.get_last_error()
            if error in (32,33):
                raise SystemExit(49)
            if error not in (2,3):
                raise ct.WinError(error)
        else:
            kernel.CloseHandle(handle)


def main():
    if sys.argv[1:] == ['--self-test']:
        self_test()
        return
    import dashboard
    import webbrowser
    pipes=None
    electron = sys.platform=='win32' and '--electron-window' in sys.argv
    if sys.platform=='win32' and not electron:
        # Launching the packaged Python entry directly must never open a legacy
        # browser dashboard or an OpenCV window.
        os.startfile(str(PAYLOAD/'People Counter.exe'))
        return
    native = electron or (sys.platform == 'darwin' and '--native-window' in sys.argv)
    if electron:
        os.environ['PEOPLE_COUNTER_WINDOWS_DESKTOP']='1'
        # Reserve stdout for framed bytes. Keep native library diagnostics out.
        import msvcrt
        msvcrt.setmode(0,os.O_BINARY)
        msvcrt.setmode(1,os.O_BINARY)
        pipes=(os.fdopen(os.dup(0),'rb',buffering=0),os.fdopen(os.dup(1),'wb'))
        os.dup2(2,1)
        sys.argv.remove('--electron-window')
        sys.argv.append('--no-browser')
    elif native:
        sys.argv.remove('--native-window')
        sys.argv.append('--no-browser')
    home = data_directory()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if electron:
        check_data_available(home)
    try:
        dashboard.main(desktop_data=home, native=native,pipes=pipes)
    except OSError as exc:
        import errno
        if exc.errno in (errno.EADDRINUSE, 10048):
            if native:
                raise SystemExit(48) from exc
            if '--no-browser' not in sys.argv:
                webbrowser.open((APP/'port-busy.html').as_uri())
            raise SystemExit('Port 8766 is already in use.') from exc
        raise


if __name__ in ('__main__', '__mp_main__'):
    disable_telemetry()
if __name__ == '__main__':
    multiprocessing.freeze_support()
    main()
