"""Loopback-only control panel. No video endpoints or remote connections."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from contextlib import nullcontext
import json
import os
import argparse
import multiprocessing
import socket
import time
from fleet import Fleet
from trends import series
from reports import report
import sys
import threading
from urllib.parse import urlsplit, parse_qs
import webbrowser

import app
from devices import CameraMap, inventory, resolve
from station import Station
from monitor import Display, validate_command
import faults
from awake import Awake
from alerts import Alerts
import problems

BASE = Path(__file__).resolve().parent
PORT = 8765


class Runtime:
    """Desktop state and shutdown, independent of HTTP."""
    def __init__(self):
        self.booths = None
        self.desktop = False
        self.native = False
        self.demo_only = False
        self.electron = False
        self.closing = threading.Event()
        self.commands = threading.Lock()
        self.awake = Awake()
        self.alerts = None

    def request_close(self):
        # Caller owns commands. A close during a pending Start must cancel it.
        if not isinstance(self.station, Fleet):
            with self.station.lock:
                if self.station.active:
                    self.station.active.stop.set()
        self.closing.set()

    def window_command(self, slot, run, command):
        with self.commands:
            if self.closing.is_set():
                return
            if command[0]=='backup-folder':
                if slot==0 and self.native and self.desktop and self.booths and not self.demo_only:
                    with self.booths.lock:
                        self.booths.backups.choose(command[1])
                return
            if command[0] in ('enroll','compare','automatic','show-enroll','show-compare','show-automatic','show-delete','daily-enable','storage-check'):
                if self.native and self.desktop and self.booths and not self.demo_only:
                    with self.booths.lock:
                        daily=self.booths.daily
                        if command[0]=='storage-check' and slot==0:
                            self.booths.venue.staff.check_storage(run,command[1])
                        elif command[0]=='daily-enable' and slot==0:
                            if self.station.active or self.station.schedule.armed:
                                daily.message='Stop the single camera and its schedule first.'
                            else:
                                daily.enable(run,*command[1:])
                        elif not daily.armed or command[0]=='show-delete':
                            self.booths.venue.staff.request(slot,run,*command)
                return
            if isinstance(self.station, Fleet):
                self.station.edit_spot(slot,run,command)
            elif slot and self.booths:
                self.booths.edit_spot(slot,run,command)
            else:
                with self.station.lock:
                    if self.station.active:
                        self.station.edit_spot(self.station.active.profile['id'],run,command)

    def scheduler(self):
        # A single-camera preview may occupy the main thread for an entire shift.
        guard=faults.Guard()
        try:
            while not self.closing.wait(.5):
                with self.commands:
                    if self.closing.is_set():
                        return
                    try:
                        guard.run('schedules',self.tick_schedules)
                    except Exception:
                        # Schedules that cannot run must not leave cameras on.
                        self.request_close()
                        return
                try:
                    self.awake.update(self.busy())
                except Exception as exc:
                    # Sleep is a convenience. It must not end the schedules.
                    faults.record('computer sleep',exc)
                try:
                    if self.alerts:
                        self.alerts.tick()
                except Exception as exc:
                    # Neither may a missing alert.
                    faults.record('phone alerts',exc)
        finally:
            self.awake.update(False)

    def busy(self):
        """Whether sleep would stop a camera or make a schedule miss its opening time."""
        for station in (self.station,self.booths):
            if not station or getattr(station,'simulated',False):
                continue
            if station.schedule.armed:
                return True
            if isinstance(station,Fleet):
                if station.running or station.daily.armed or station.health.pending:
                    return True
            else:
                active=station.active
                if active and active.profile['camera'] is not None:
                    return True
        return False

    def tick_schedules(self):
        for station in (self.station,self.booths):
            if station and station.schedule.armed:
                station.schedule.tick()

    def check_mode(self,station):
        if self.booths is None:
            return
        if station is self.booths:
            if self.station.active or self.station.schedule.armed:
                raise ValueError('Stop the single session and disable its schedule first.')
        elif self.booths.daily.armed or self.booths.running or self.booths.schedule.armed or self.booths.health.pending:
            raise ValueError('Stop booth cameras and disable their schedules first.')

    def watch_window(self):
        # Only the desktop window owns the write end. EOF also covers a host crash.
        try:
            if self.electron:
                self.station.display.read(self.safe_command, self.pipe_request)
            else:
                self.station.display.read(self.safe_command)
        except OSError:
            pass
        finally:
            with self.commands:
                self.request_close()


    def safe_command(self, slot, run, command):
        # One failed window command must not close the app and its cameras.
        try:
            self.window_command(slot, run, command)
        except Exception:
            faults.record('window command')

    def pipe_request(self, message):
        # Invoked only by the inherited private channel. No socket, local web
        # server, browser navigation, or untrusted choice of destination.
        try:
            return DesktopRequest(self).execute(message)
        except Exception:
            faults.record('desktop request')
            return DesktopRequest.respond(500,{'error':'The engine recorded an unexpected error.'})


class LoopbackServer(Runtime, ThreadingHTTPServer):
    allow_reuse_address = sys.platform != 'win32'

    def __init__(self, port=PORT):
        Runtime.__init__(self)
        ThreadingHTTPServer.__init__(self, ('127.0.0.1',port), Handler)

    def handle_error(self, request, client_address):
        # A browser closing its connection is routine.
        if not isinstance(sys.exc_info()[1],OSError):
            faults.record('local page request')

    def server_bind(self):
        if self.server_address[0] != '127.0.0.1':
            raise ValueError('Only IPv4 loopback is permitted.')
        if sys.platform == 'win32':
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()


class Actions:
    def read_data(self, url):
        if url.path == '/devices' and self.server.booths is not None and not self.server.demo_only:
            try:
                self.controller()
                booths=self.server.booths
                if booths.cameras is None:
                    return self.respond(404,{})
                rows=booths.cameras.scan()
                with booths.lock:
                    devices=booths.cameras.describe(rows)
                return self.respond(200,{'devices':devices,'report':getattr(rows,'report',None)})
            except ValueError as exc:
                return self.respond(400,{'error':str(exc)})
        if url.path != '/state':
            return self.respond(404, {})
        try:
            args = parse_qs(url.query, max_num_fields=5)
            station = self.controller()
            default = next(iter(station.feeds)) if isinstance(station,Fleet) else 1
            location = int(args.get('location', [default])[0])
            offset = int(args.get('offset', ['0'])[0])
            if not 0 <= offset <= 2**31:
                raise ValueError
            with station.lock:
                data=station.state(location, offset)
                if isinstance(station, Station):
                    scene = station.demo_scene(location)
                    if scene is not None:
                        data['demoScene'] = {**app.DEMO, **scene}
                else:
                    data['editor'] = station.edit
                if self.server.demo_only and station.demo_scene(location) is None:
                    raise ValueError
                if data.get('mode')!='simulation':
                    data['schedule']=station.schedule.state(location)
                    data['quality']=station.quality.state(location)
                data['desktop'] = self.server.desktop
                data['devicePicker']=bool(self.server.booths and self.server.booths.cameras and not self.server.demo_only)
                data['embedded']=self.server.electron
                data['native'] = self.server.native
                data['awake'] = self.server.awake.state
                if self.server.alerts and station is self.server.booths:
                    data['alerts'] = self.server.alerts.state()
                if self.server.demo_only:
                    data['locations']=[p for p in data['locations'] if p['camera'] is None]
                    data['demoOnly']=True
                data['boothSwitch'] = self.server.booths is not None
                data['canAddCamera'] = bool(station is self.server.booths and station.expandable)
                if data['canAddCamera']:
                    for item in data['locations']:
                        item['device']=station.feeds[item['id']]['source']
                spot = int(args.get('spot',['0'])[0])
                choices = (data.get('spots') or {}).get('items',[])
                shared={-p['area'] for p in data.get('agreement',[]) if p.get('area')}
                if data.get('booth'):
                    shared.add(1)
                if spot not in shared and not any(item['id']==spot for item in choices):
                    spot=0
                data['chartSpot']=spot
                data['trend']=series(station.db,location,int(args.get('period',['60'])[0]),
                                     isinstance(station,Fleet),page=int(args.get('page',['0'])[0]),spot=spot or None)
        except ValueError:
            return self.respond(400, {'error':'Invalid location or page.'})
        return self.respond(200, data)

    def apply_command(self, station, data):
        if self.server.closing.is_set():
            raise ValueError('App is closing.')
        if (self.path=='/prepare-update' and self.server.desktop and not self.server.demo_only
                and (self.server.native or self.server.electron)):
            if data!={'confirm':'update'} or self.server.station.active or self.server.station.schedule.armed or (
                self.server.booths and (self.server.booths.daily.armed or self.server.booths.running or self.server.booths.schedule.armed or self.server.booths.health.pending)):
                raise ValueError('Stop every session and disable schedules before updating.')
            self.server.request_close()
            return True
        if isinstance(station,Fleet) and station.daily.armed and (
                self.path in ('/start','/start-selected','/quality','/alignment','/profile-name','/locations')
                or self.path=='/schedule' and data.get('action')=='enable'
                or self.path=='/venue' and data.get('action') in ('processing','accept-view')):
            raise ValueError('Disable daily startup in Events before changing camera setup.')
        if self.path=='/profile-name' and station is self.server.booths and station.expandable:
            station.rename_camera(data.get('id'),data.get('name'))
            return True
        if self.path=='/start-selected' and station is self.server.booths and station.cameras and not self.server.demo_only:
            self.server.check_mode(station)
            return station.cameras.start_selected(data.get('keys'))
        if self.path == '/quit' and self.server.desktop:
            if data != {'confirm': 'quit'}:
                raise ValueError('Confirm app exit.')
            self.server.request_close()
            return True
        if self.path=='/venue' and isinstance(station,Fleet) and station.edit and not station.simulated and not self.server.demo_only:
            with station.lock:
                if data.get('action') in ('processing','cancel-retry','accept-view'):
                    station.health.save(data)
                    return True
                return station.venue.command(data)
        if self.path=='/alerts' and self.server.alerts and station is self.server.booths:
            with station.lock:
                return self.server.alerts.command(data)
        if self.path=='/problem-report' and self.server.booths and not self.server.demo_only:
            return problems.build(self.server)
        if self.path=='/report':
            return report(station,isinstance(station,Fleet),data,self.server.demo_only)
        if self.path=='/alignment' and isinstance(station,Fleet):
            station.alignment.apply(data)
            return True
        if self.path=='/quality':
            if self.server.demo_only:
                raise ValueError('Demo only')
            station.quality.save(data)
            return True
        if self.path=='/schedule':
            if isinstance(station,Fleet) and station.simulated:
                raise ValueError('Scheduling is disabled in station simulation.')
            if self.server.demo_only and data.get('location')!=1:
                raise ValueError('Demo only')
            if data.get('action')=='enable':
                self.server.check_mode(station)
            station.schedule.change(data)
            return True
        if self.path == '/edit':
            key,location=data.get('id'),data.get('location')
            if any(type(x) is not int or not 0<x<2**63 for x in (key,location)):
                raise ValueError('Invalid session')
            station.edit_spot(location,key,validate_command(data))
            return True
        if self.path == '/link' and isinstance(station,Fleet):
            value = station.link(data.get('location'),data.get('connected'))
        elif self.path == '/locations' and station is self.server.booths:
            if station.cameras:
                return station.cameras.add_selected(data.get('name'),data.get('device'))
            value = station.add_camera(data.get('name'),data.get('camera'))
        elif self.path == '/locations' and not isinstance(station,Fleet):
            if self.server.demo_only:
                raise ValueError('Demo only')
            value = station.add(data.get('name'), data.get('camera'))
        elif self.path in ('/start','/stop'):
            key = data.get('id')
            if type(key) is not int or not 0 < key < 2**63:
                raise ValueError('Invalid ID.')
            if self.path == '/start':
                if self.server.demo_only and station.demo_scene(key) is None:
                    raise ValueError('Demo only')
                self.server.check_mode(station)
                if (key in station.schedule.armed or
                        not isinstance(station,Fleet) and station.schedule.armed):
                    raise ValueError('Disable the schedule before starting manually.')
                if station is self.server.booths and station.cameras:
                    if not isinstance(data.get('device'),str):
                        raise ValueError('Choose a connected camera first.')
                    value=station.start(key,selection=data['device'])
                elif self.server.booths and self.server.booths.cameras and isinstance(station,Station) and station.demo_scene(key) is None:
                    device=resolve(data.get('device'))
                    with station.lock:
                        profile=station.db.execute('SELECT camera FROM locations WHERE id=?',(key,)).fetchone()
                        if not profile or device['index']!=profile[0]:
                            raise ValueError('Device changed. Refresh cameras before starting.')
                    value=station.start(key,device_key=device['key'])
                else:
                    value = station.start(key)
            elif isinstance(station,Fleet):
                with station.lock:
                    i=data.get('location')
                    if type(i)==int and station.daily.jobs.get(i)==key:
                        station.daily.stop_today()
                        return True
                    value = station.stop(key,i)
            else:
                value = station.stop(key)
        else:
            return NotImplemented
        return value


class DesktopRequest(Actions):
    """One private command. Only the shell can send the update shutdown request."""
    def __init__(self,server):
        self.server=server

    def controller(self):
        return self.target

    @staticmethod
    def respond(code,data):
        return dict(status=code,data=data)

    def execute(self,message):
        try:
            self.path=message.get('path')
            mode=message.get('mode')
            if (not isinstance(self.path,str) or len(self.path)>2048 or not self.path.startswith('/')
                    or self.path.startswith('//') or '#' in self.path or chr(92) in self.path
                    or mode not in ('booths','single') or self.server.closing.is_set()):
                raise ValueError('Invalid desktop request.')
            self.target=self.server.booths if mode=='booths' else self.server.station
            if self.target is None:
                raise ValueError('Unavailable mode.')
            body=message.get('body')
            if body is None:
                return self.read_data(urlsplit(self.path))
            if not isinstance(body,dict):
                raise ValueError('Invalid command.')
            if len(json.dumps(body,ensure_ascii=False).encode())>(14000 if self.path=='/venue' else 4096 if self.path=='/alignment' else 1024):
                raise ValueError('Invalid body length.')
            with self.server.commands:
                value=self.apply_command(self.target,body)
            if value is NotImplemented:
                return self.respond(404,{})
            return self.respond(200,{'id':value})
        except (ValueError,OverflowError,RecursionError) as exc:
            return self.respond(400,{'error':str(exc)})


class Handler(Actions, BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def respond(self, code, value, mime='application/json'):
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(code)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Cross-Origin-Opener-Policy', 'same-origin')
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self, write=False):
        host = f'127.0.0.1:{self.server.server_port}'
        origins = self.headers.get_all('Origin', [])
        sites = self.headers.get_all('Sec-Fetch-Site', [])
        target = self.requestline.split()[1]
        if (self.client_address[0] != '127.0.0.1'
                or self.headers.get_all('Host') != [host]
                or self.headers.defects or 'Transfer-Encoding' in self.headers
                or not target.startswith('/') or target.startswith('//')
                or '#' in target or chr(92) in target
                or (origins != ['http://' + host] and (write or origins))
                or sites not in ([], ['same-origin'], ['none'])):
            return False
        if write:
            return (sites != ['none'] and len(self.headers.get_all('Content-Length', [])) == 1
                    and self.headers.get_all('Content-Type') == ['application/json'])
        if 'Content-Length' in self.headers:
            return False
        # A custom header forces browser preflight for a cross-origin API read.
        if target.partition('?')[0] in ('/state','/devices'):
            return sites != ['none'] and self.headers.get_all('X-Station-Read') == ['1']
        return True

    def do_OPTIONS(self):
        self.respond(403, {})

    def controller(self):
        modes = self.headers.get_all('X-Station-Mode', [])
        if not modes:
            return self.server.station
        if modes == ['booths'] and self.server.booths is not None:
            return self.server.booths
        raise ValueError('Unknown station mode.')

    def do_GET(self):
        if not self.allowed():
            return self.respond(403, {})
        url = urlsplit(self.path)
        files = {'/': ('index.html','text/html'), '/panel.js': ('panel.js','text/javascript'),
                 '/studio.js': ('studio.js','text/javascript'), '/panel.css': ('panel.css','text/css')}
        if url.path in files:
            name, mime = files[url.path]
            return self.respond(200, (BASE/'web'/name).read_bytes(), mime)
        return self.read_data(url)

    def do_POST(self):
        if not self.allowed(True):
            return self.respond(403, {})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= (14000 if self.path=='/venue' else 4096 if self.path=='/alignment' else 1024):
                raise ValueError('Invalid body length.')
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError('Expected object.')
            with self.server.commands:
                value = self.apply_command(self.controller(), data)
        except (ValueError, OverflowError, RecursionError) as error:
            return self.respond(400, {'error':str(error)})
        if value is NotImplemented:
            return self.respond(404, {})
        self.respond(200, {'id':value})


def booth_profiles():
    return {'feeds': [dict(id=n+1, name=f'Booth camera {n+1}', source=n,
                           booth=True, crowd=True, overlap=True, tracker='steady')
                      for n in range(2)]}


def main(desktop_data=None, native=False, pipes=None):
    if desktop_data is not None and sys.platform=='win32' and not (native and pipes):
        raise RuntimeError('The Windows desktop needs its private preview channel. Open People Counter.exe.')
    parser=argparse.ArgumentParser()
    parser.add_argument('--no-browser',action='store_true')
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--demo',action='store_true')
    modes.add_argument('--demo-only',action='store_true',help='Isolated synthetic preview with cameras disabled')
    modes.add_argument('--feeds',type=Path)
    parser.add_argument('--edit','--view',action='store_true')
    parser.add_argument('--calibrate',nargs=4,metavar=('ID','WIDTH_CM','DEPTH_CM','NEW_JSON'))
    args=parser.parse_args()
    if args.calibrate:
        if not args.feeds:
            parser.error('Use --calibrate with --feeds')
        import calibrate
        try:
            calibrate.run(args.feeds,args.calibrate)
        except (ValueError,OSError) as exc:
            parser.error(str(exc))
        return
    # Windows Electron never creates an HTTP listener. The other launch modes
    # bind before opening data so a second launch cannot interrupt a session.
    port = PORT+2 if args.demo_only else PORT if desktop_data is None else PORT+1
    with (nullcontext(Runtime()) if pipes else LoopbackServer(port)) as server:
        server.desktop = desktop_data is not None
        server.native = native
        server.electron = pipes is not None
        server.demo_only = args.demo_only
        data = desktop_data or BASE / '.local'
        if getattr(sys, 'frozen', False):
            parent = Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_STATE_HOME')
                          or Path.home()/'.local/state')
            data = parent / 'PeopleCounter'
        data.mkdir(parents=True, exist_ok=True)
        if not args.demo_only:
            faults.start(data)
            faults.install()
            faults.trace('engine')
        if args.demo:
            station=Fleet(data/'simulated.sqlite3')
            station.start(1)
            station.start(2)
            station.start(3)
            station.link(3,False)
        elif args.feeds:
            station=Fleet(data/'feeds.sqlite3',json.loads(args.feeds.read_text(encoding='utf-8')),args.edit)
        else:
            station=Station(':memory:' if args.demo_only else data/'counts.sqlite3')
            if server.desktop and not args.demo_only:
                server.booths = Fleet(data/'booths.sqlite3', booth_profiles(), True, expandable=True)
                server.booths.cameras=CameraMap(server.booths)
                if native:
                    from show_staff import native_store
                    staff=server.booths.venue.staff
                    try:
                        staff.enable_storage(native_store(data))
                    except (OSError,AttributeError):
                        staff.message='Protected storage unavailable. Whole tradeshow enrollment is disabled.'
        server.station=station
        if server.booths:
            server.alerts=Alerts(server.booths)
        if pipes:
            from monitor import PipeDisplay
            station.display=PipeDisplay(*pipes)
            if server.booths:
                server.booths.display=station.display
        elif native:
            station.display = Display(socket.socket(fileno=os.dup(0)))
            if server.booths:
                server.booths.display=station.display
        if not pipes:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
        scheduler=threading.Thread(target=server.scheduler,daemon=True)
        scheduler.start()
        url = f'http://127.0.0.1:{port}/'
        if native:
            if pipes:
                pipes[1].write(b'PC_DESKTOP_2\n')
                pipes[1].flush()
            else:
                print('PC_READY', flush=True)
            window_reader=threading.Thread(target=server.watch_window,daemon=True)
            window_reader.start()
        else:
            print(f'People Counter   {url}   |   Ctrl+C to quit', flush=True)
        try:
            if not native and not args.no_browser:
                webbrowser.open(url)
            while not server.closing.is_set():
                if isinstance(station,Fleet):
                    station.tick()
                    time.sleep(.035)
                else:
                    if server.booths:
                        server.booths.tick()
                    if station.pending.wait(.035 if server.booths else .2):
                        station.run_pending(app.run)
        except KeyboardInterrupt:
            pass
        finally:
            server.closing.set()
            scheduler.join()
            if server.alerts:
                server.alerts.close()
            if pipes:
                # In particular, let the update or quit reply flush before exit.
                window_reader.join(timeout=3)
            else:
                server.shutdown()
            if server.booths:
                server.booths.close()
            if native:
                station.display.close()
            with station.lock:
                if isinstance(station,Fleet):
                    station.close()
                else:
                    station.db.close()
            if server.alerts:
                server.alerts.finish()


if __name__ == '__main__':
    multiprocessing.freeze_support()
    main()
