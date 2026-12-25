"""Leave a local record of unexpected engine errors.

Each entry has the time, the step that failed, the error's own message cut to
300 characters and the code locations of the traceback. Nothing else is
written: no local variables, pictures or staff samples. Recording never
raises, so a full disk cannot turn one error into another.
"""
import os
import sys
import threading
import time
import traceback
from collections import deque
from pathlib import Path

NAME='engine.log'
ENV='PEOPLE_COUNTER_FAULT_LOG'
LIMIT=256*1024
# Seconds before the same fault is written again.
REPEAT=60

_lock=threading.Lock()
_path=Path(os.environ[ENV]) if os.environ.get(ENV) else None
_seen={}
recent=deque(maxlen=20)


def start(folder):
    """Choose the folder. Camera workers started later inherit the choice."""
    global _path
    with _lock:
        _path=Path(folder)/NAME
        os.environ[ENV]=str(_path)
    return _path


def stop():
    global _path
    with _lock:
        _path=None
        os.environ.pop(ENV,None)
        _seen.clear()
        recent.clear()


def record(where,error=None,clock=time.monotonic):
    """Note the exception being handled. Return whether it was written."""
    try:
        if error is None:
            error=sys.exc_info()[1]
        if error is None:
            return False
        frames=traceback.extract_tb(error.__traceback__)
        place=(frames[-1].filename,frames[-1].lineno) if frames else None
        summary=f'{type(error).__name__}: {error}'[:300]
        key=(where,type(error).__name__,place)
        now=clock()
        with _lock:
            last,skipped=_seen.get(key,(None,0))
            if last is not None and now-last<REPEAT:
                _seen[key]=(last,skipped+1)
                return False
            if len(_seen)>=64:
                _seen.clear()
            _seen[key]=(now,0)
            recent.append(dict(at=time.time(),where=where,error=summary))
            if _path is None:
                return True
            repeated=f'  (and {skipped} more since the last entry)' if skipped else ''
            text=''.join([time.strftime('%Y-%m-%d %H:%M:%S'),'  ',where,'  ',summary,repeated,'\n',
                          *traceback.format_list(frames),'\n'])
            try:
                if _path.is_file() and _path.stat().st_size>LIMIT:
                    os.replace(_path,_path.with_name(NAME+'.1'))
                with open(_path,'a',encoding='utf-8') as file:
                    file.write(text)
            except OSError:
                return False
            return True
    except Exception:
        return False


class Guard:
    """Carry on after an isolated error. Give up when a step keeps failing.

    A step that has failed on every attempt for `patience` seconds raises, so
    the engine stops as it did before rather than run on in a broken state.
    """
    def __init__(self,clock=time.monotonic,patience=10):
        self.clock=clock
        self.patience=patience
        self.since={}

    def run(self,name,step):
        try:
            step()
        except Exception:
            record(name)
            now=self.clock()
            if now-self.since.setdefault(name,now)>=self.patience:
                raise
            return False
        self.since.pop(name,None)
        return True


def install():
    """Also record errors that end a thread or the engine itself."""
    def thread_hook(args,previous=threading.excepthook):
        if args.exc_type is not SystemExit:
            record(f'thread {args.thread.name if args.thread else "unknown"}',args.exc_value)
        previous(args)

    def main_hook(kind,error,trace,previous=sys.excepthook):
        if not issubclass(kind,KeyboardInterrupt):
            record('engine stopped',error)
        previous(kind,error,trace)

    threading.excepthook=thread_hook
    sys.excepthook=main_hook
