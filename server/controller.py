"""Single-owner sequential joint motion. No Cartesian commands."""
import json
import secrets
from threading import Event, Lock, Thread
from time import monotonic

from serial_bridge import Bridge, _validate


NAMES = ('A_top', 'A', 'via', 'B_top', 'B')
ROUTE = ('A_top', 'A', 'A_top', 'via', 'B_top', 'B', 'B_top')


def cycle(poses, speeds, order, close_angle):
    if not isinstance(order, str) or sorted(order) != list('123'):
        raise ValueError('Sai thứ tự khớp')
    if not isinstance(speeds, list) or len(speeds) != 3:
        raise ValueError('Cần tốc độ cho cả ba khớp')
    if type(close_angle) is not int or not 1 <= close_angle <= 180:
        raise ValueError('Góc đóng không hợp lệ')
    plan = [('Mở', 'grip', dict(angle=0))]
    for name in ROUTE:
        if name not in poses:
            if name == 'via':
                continue
            raise ValueError('Thiếu điểm ' + name)
        for digit in order:
            i = int(digit) - 1
            params = dict(joint=i+1, deg=poses[name][i], speed=speeds[i])
            _validate('move', params)
            plan.append((f'{name} J{i+1}', 'move', params))
        if name == 'A':
            plan.append(('Đóng', 'grip', dict(angle=close_angle)))
        if name == 'B':
            plan.append(('Mở', 'grip', dict(angle=0)))
    return plan


class Controller:
    def __init__(self, port, store, to_angles):
        self.bridge = Bridge(port)
        self.to_angles = to_angles
        self.store = store
        self.profile = {'cfg': 2, 'port': port}
        self.lock = Lock()
        self.revision = secrets.randbits(48)
        self.busy = self.stopping = False
        self.owner = None
        self.cancel = Event()
        self.activity = self.error = ''
        self.last_poll = monotonic()
        self.poses = {}
        if store.exists():
            data = json.loads(store.read_text(encoding='utf-8'))
            if data['profile'] == self.profile:
                for name, angles in data['poses'].items():
                    if name not in NAMES or not isinstance(angles, list) or len(angles) != 3:
                        raise ValueError('Invalid pose file')
                    for j, deg in enumerate(angles, 1):
                        _validate('move', dict(joint=j, deg=deg, speed=1))
                    self.poses[name] = angles

    def _save(self, poses):
        tmp = self.store.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(profile=self.profile, poses=poses), indent=2), encoding='utf-8')
        tmp.replace(self.store)
        self.poses = poses

    def status(self, client=None):
        with self.lock:
            if client and client == self.owner:
                self.last_poll = monotonic()
            info = self.bridge.snapshot()
            info.update(angles=self.to_angles(info['steps']), busy=self.busy or self.stopping,
                        activity=self.activity, poses=self.poses, revision=self.revision,
                        error=self.error or info['error'])
            return info

    def watchdog(self):
        with self.lock:
            expired = self.owner and not self.stopping and monotonic() - self.last_poll > 2
        if expired:
            self.stop('Mất liên lạc trình duyệt')

    def stop(self, reason='Đã yêu cầu dừng'):
        with self.lock:
            if self.stopping:
                return
            self.stopping = True
            self.cancel.set()
            self.revision += 1
            self.error = reason
        try:
            if self.bridge.snapshot()['connected']:
                self.bridge.stop()
        except (RuntimeError, OSError) as exc:
            self.bridge.close()
            with self.lock:
                self.error = f'{reason}: {exc}'
        finally:
            with self.lock:
                self.stopping = False

    def submit(self, body, client):
        if not isinstance(body, dict):
            raise ValueError('JSON object required')
        params = body.copy()
        cmd = params.pop('cmd', None)
        if cmd == 'stop':
            self.stop()
            return
        if not client or len(client) > 64:
            raise ValueError('Thiếu mã tab điều khiển')
        revision = params.pop('revision', None)
        with self.lock:
            if self.busy or self.stopping or type(revision) is not int or revision != self.revision:
                raise RuntimeError('Đang bận hoặc trang đã cũ, kiểm tra lại trạng thái')
            info = self.bridge.snapshot()
            plan = [(cmd, cmd, params)]
            if cmd == 'connect' and not params:
                if info['connected']:
                    raise RuntimeError('Đã kết nối')
            elif not info['connected']:
                raise RuntimeError('Chưa kết nối')
            elif cmd == 'disconnect' and not params:
                pass
            elif cmd in ('zero', 'reset') and not params:
                if info['state'] != ('FAULT' if cmd == 'reset' else 'UNREFERENCED'):
                    raise RuntimeError('Sai trạng thái đặt mốc hoặc xóa lỗi')
            elif info['state'] != 'READY':
                raise RuntimeError('Chưa sẵn sàng')
            elif cmd in ('move', 'grip'):
                _validate(cmd, params)
            elif cmd == 'cycle' and params.keys() == {'speeds', 'order', 'close_angle'}:
                plan = cycle(self.poses, **params)
            elif cmd == 'teach' and params.keys() == {'name'} and params['name'] in NAMES:
                self._save({**self.poses, params['name']: self.to_angles(info['steps'])})
                plan = []
            elif cmd == 'clear' and not params:
                self._save({})
                plan = []
            else:
                raise ValueError('Lệnh không hợp lệ')
            self.revision += 1
            self.error = ''
            self.last_poll = monotonic()
            if plan:
                self.busy = True
                self.owner = client if cmd in ('cycle', 'move', 'grip') else None
                self.cancel = Event()
                self.activity = cmd
                Thread(target=self._run, args=(plan, self.revision), daemon=True).start()

    def _run(self, plan, revision):
        try:
            for n, (label, cmd, params) in enumerate(plan, 1):
                with self.lock:
                    if self.revision != revision:
                        return
                    self.activity = f'{n}/{len(plan)} · {label}'
                if cmd == 'connect':
                    self.bridge.connect(cancel_event=self.cancel)
                elif cmd == 'disconnect':
                    self.bridge.close()
                else:
                    self.bridge.execute(cmd, cancel_event=self.cancel, **params)
        except Exception as exc:
            with self.lock:
                if self.revision == revision:
                    self.error = str(exc)
        finally:
            with self.lock:
                self.busy = False
                self.owner = None
                self.activity = ''
                self.revision += 1
