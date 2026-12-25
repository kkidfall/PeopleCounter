"""One local station. HTTP commands reserve a session, the main thread runs video."""
import json
import sqlite3
import threading
import time
from collections import deque
from operating import Weekly
from quality import Quality
from monitor import SpotStore, send_command
import faults
from types import SimpleNamespace

from counter import encode_zone, decode_zone


class Session:
    def __init__(self, station, profile, key):
        self.station, self.profile, self.key = station, profile, key
        self.stop = threading.Event()
        self.started = time.monotonic()
        self.last = None
        self.demo_time = None
        self.saved = station.spots.load(profile['id'])
        self.snapshot = None
        self.drawing = None
        self.commands = deque()
        self.previous = None
        self.quality = None
        self.counts = (0, 0)
        self.totals = (0, 0)

    def zone(self, width, height):
        if self.profile['boundary']:
            return decode_zone(json.loads(self.profile['boundary']), width, height)

    def observe(self, panel, demo_time=None):
        c = panel.counter
        with self.station.lock:
            values = (c.entered, c.left)
            new_segment = c is not self.previous
            old = (0, 0) if new_segment else self.counts
            inc, out = (v-p for v, p in zip(values, old))
            if new_segment or inc or out:
                now = time.time()
                with self.station.db as db:
                    if new_segment:
                        area = json.dumps(encode_zone(c.zone, panel.width, panel.height))
                        db.execute('UPDATE locations SET boundary=? WHERE id=?',
                                   (area, self.profile['id']))
                    db.execute('UPDATE sessions SET entered=entered+?,departed=departed+? WHERE id=?',
                               (inc, out, self.key))
                    db.execute('INSERT INTO changes VALUES(?,?,?,?,?)',
                               (self.key, now, inc, out, int(new_segment)))
            self.totals = (self.totals[0]+inc,self.totals[1]+out)
            self.previous, self.counts = c, values
            snapshot = panel.spots.snapshot()
            if snapshot != self.snapshot:
                self.station.spots.record(self.profile['id'],self.key,snapshot)
                self.snapshot = snapshot
            self.drawing = panel.drawing
            if self.profile['camera'] is None:
                self.demo_time = demo_time
            self.last = time.monotonic()


class Station:
    def __init__(self, path):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.active = None
        self.display = None
        self.pending = threading.Event()
        self.blocked = False
        with self.db as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS locations(
              id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, camera INTEGER, boundary TEXT);
            CREATE TABLE IF NOT EXISTS sessions(
              id INTEGER PRIMARY KEY, location INTEGER, started REAL, ended REAL,
              entered INTEGER DEFAULT 0, departed INTEGER DEFAULT 0, result TEXT DEFAULT 'Running');
            CREATE TABLE IF NOT EXISTS changes(
              session INTEGER, stamp REAL, entered INTEGER, departed INTEGER, reset INTEGER);
            CREATE INDEX IF NOT EXISTS recent ON sessions(location,id);
            CREATE INDEX IF NOT EXISTS timeline ON changes(session,stamp);
            INSERT OR IGNORE INTO locations(name,camera) VALUES('Demo',NULL),('Local camera',0);
            UPDATE sessions SET result='Interrupted' WHERE result='Running';
            """)
        self.spots=SpotStore(self.db)
        self.schedule=Weekly(self,False)
        self.quality=Quality(self,False)

    def edit_spot(self, location, run, command):
        with self.lock:
            s = self.active
            if not s or s.stop.is_set() or run!=s.key or s.profile['id']!=location:
                raise ValueError('Select the running session to edit it.')
            send_command(s.commands,command)

    def add(self, name, camera):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60 or not name.isprintable():
            raise ValueError('Use a location name of 1 to 60 printable characters.')
        if type(camera) is not int or not 0 <= camera <= 99:
            raise ValueError('Camera index must be 0–99.')
        with self.lock, self.db as db:
            try:
                return db.execute('INSERT INTO locations(name,camera) VALUES(?,?)',
                                  (name.strip(), camera)).lastrowid
            except sqlite3.IntegrityError:
                raise ValueError('Location already exists.') from None

    def start(self, location, device_key=None):
        with self.lock, self.db as db:
            if self.blocked:
                raise ValueError('Restart the station to release the camera driver.')
            if self.active:
                raise ValueError('Stop the active location first.')
            profile = db.execute('SELECT * FROM locations WHERE id=?', (location,)).fetchone()
            if not profile:
                raise ValueError('Unknown location.')
            key = db.execute('INSERT INTO sessions(location,started) VALUES(?,?)',
                             (location, time.time())).lastrowid
            self.active = Session(self, profile, key)
            self.active.settings=self.quality.options(location) or {}
            if device_key and profile['camera'] is not None:
                self.active.settings['device_key']=device_key
            self.pending.set()
            return key

    def stop(self, key):
        with self.lock:
            if not self.active or self.active.key != key:
                raise ValueError('Session already ended.')
            self.active.stop.set()

    def run_pending(self, runner):
        with self.lock:
            if not self.pending.is_set():
                return
            self.pending.clear()
            session = self.active
        camera = session.profile['camera']
        result = 'Stopped'
        try:
            if not session.stop.is_set():
                runner(SimpleNamespace(camera=camera, demo=camera is None, stream=None, **session.settings), session)
        except ValueError as exc:
            if str(exc).startswith(('Saved area resolution changed','Recalibrate after changing')):
                result='Failed: saved area has a different aspect ratio. Restore the previous resolution or use another location.'
            else:
                result='Failed: check the source size and saved areas.'
        except Exception as exc:
            print(f'Capture failed: {exc}', flush=True)
            faults.record('single camera',exc)
            if isinstance(exc, TimeoutError):
                self.blocked = True
            result = ('Failed: detector unavailable' if isinstance(exc, ImportError)
                      else 'Failed: preview could not open' if camera is None
                      else 'Failed: camera did not close. Reopen the app' if isinstance(exc, TimeoutError)
                      else 'Failed: check camera index, permissions and availability')
        finally:
            with self.lock, self.db as db:
                if self.display:
                    self.display.push(0,session.key,b'')
                db.execute('UPDATE sessions SET ended=?,result=? WHERE id=?',
                           (time.time(), result, session.key))
                self.active = None

    def state(self, location, offset=0):
        with self.lock:
            profiles = [dict(r) for r in self.db.execute('SELECT id,name,camera FROM locations ORDER BY id')]
            if location not in [p['id'] for p in profiles]:
                raise ValueError('Unknown location.')
            history = [dict(r) for r in self.db.execute(
                'SELECT * FROM sessions WHERE location=? ORDER BY id DESC LIMIT 21 OFFSET ?',
                (location, offset))]
            active = None
            s = self.active
            if s:
                age = time.monotonic() - (s.last or s.started)
                status = ('Stopping' if s.stop.is_set() else 'Offline' if age > 5
                          else 'Online' if s.last else 'Starting')
                active = dict(self.db.execute('SELECT * FROM sessions WHERE id=?', (s.key,)).fetchone())
                active.update(name=s.profile['name'], status=status)
            spots=self.spots.state(location,s.key if s and s.profile['id']==location else None,history)
            spots['drawing']=s.drawing if s and s.profile['id']==location else None
            return dict(locations=profiles, active=active, history=history[:20], more=len(history)>20,spots=spots)

    def demo_scene(self, location):
        # Only synthetic geometry. Never export a camera boundary, image or track.
        with self.lock:
            profile = self.db.execute('SELECT boundary FROM locations WHERE id=? AND camera IS NULL',
                                      (location,)).fetchone()
            if profile is None:
                return None
            current = self.active
            running = current and current.profile['id'] == location
            return dict(zone=json.loads(profile[0]) if profile[0] else None,
                        elapsed=current.demo_time if running else None)
