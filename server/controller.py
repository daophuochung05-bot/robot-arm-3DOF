"""Single-owner sequential joint motion. No Cartesian commands."""
import json
import secrets
from threading import Event, Lock, Thread
from time import monotonic

from serial_bridge import Bridge, _validate
import station


NAMES = ('A_top', 'A', 'via', 'B_top', 'B')


def cycle(poses, speeds, order, close_angle, pick='A', drop='B', via='via'):
    if not isinstance(order, str) or sorted(order) != list('123'):
        raise ValueError('Sai thứ tự khớp')
    if not isinstance(speeds, list) or len(speeds) != 3:
        raise ValueError('Cần tốc độ cho cả ba khớp')
    if type(close_angle) is not int or not 1 <= close_angle <= 180:
        raise ValueError('Góc đóng không hợp lệ')
    plan = [('Mở 0°', 'grip', dict(angle=0))]
    for name in (pick+'_top', pick, pick+'_top', via, drop+'_top', drop, drop+'_top'):
        if name not in poses:
            if name == via:
                continue
            raise ValueError('Thiếu điểm ' + name)
        for digit in order:
            i = int(digit) - 1
            params = dict(joint=i+1, deg=poses[name][i], speed=speeds[i])
            _validate('move', params)
            plan.append((f'{name} J{i+1}', 'move', params))
        if name == pick:
            plan.append((f'Đóng {close_angle}°', 'grip', dict(angle=close_angle)))
        if name == drop:
            plan.append(('Mở 0°', 'grip', dict(angle=0)))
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
        self.review = None
        self.completed = self.total = 0
        self.last_poll = monotonic()
        self.poses = {}
        if store.exists():
            data = json.loads(store.read_text(encoding='utf-8'))
            if data['profile'] == self.profile:
                for name, angles in data['poses'].items():
                    if (name not in NAMES and name not in station.POSES) or not isinstance(angles, list) or len(angles) != 3:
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
                        completed=self.completed, total=self.total,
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

    def submit(self, body, client, preview=False):
        if not isinstance(body, dict):
            raise ValueError('JSON object required')
        params = body.copy()
        cmd = params.pop('cmd', None)
        if preview and cmd != 'station':
            raise ValueError('Chỉ xem trước tuyến trạm')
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
            ends = []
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
            elif cmd == 'station' and params.keys() == {'routes', 'speeds', 'close_angle'}:
                if preview:
                    self.review = None
                station.validate_routes(params['routes'])
                angles = self.to_angles(info['steps'])
                steps, plan = [], []
                for number, route in enumerate(params['routes'], 1):
                    actions = cycle(self.poses, params['speeds'], route['order'], params['close_angle'],
                                    route['pick'], route['drop'], route['pick'] + '_via')
                    for label, action, args in actions:
                        if action == 'move':
                            angles[args['joint'] - 1] = args['deg']
                        steps.append(dict(route=number, label=label, cmd=action, angles=angles.copy()))
                        plan.append((f'Lượt {number} · {label}', action, args))
                    ends.append(len(plan))
                signature = (client, revision, info['steps'], plan)
                if preview:
                    self.review = signature
                    return dict(revision=revision, steps=steps, total=len(ends))
                if info['mode'] != 'mock' or self.review != signature:
                    raise RuntimeError('Chỉ chạy mô phỏng sau khi xem trước đúng tuyến trên tab này')
            elif cmd == 'station_demo' and not params:
                if info['mode'] != 'mock' or station.POSES.intersection(self.poses):
                    raise RuntimeError('Demo chỉ dành cho mô phỏng chưa có điểm trạm')
                self._save({**self.poses, **station.demo(self.to_angles)})
                plan = []
            elif cmd == 'forget' and params.keys() == {'name'} and isinstance(params['name'], str) and params['name'] in station.POSES:
                self._save({k: v for k, v in self.poses.items() if k != params['name']})
                plan = []
            elif (cmd == 'teach' and params.keys() == {'name'} and isinstance(params['name'], str)
                  and (params['name'] in NAMES or params['name'] in station.POSES)):
                self._save({**self.poses, params['name']: self.to_angles(info['steps'])})
                plan = []
            elif cmd == 'clear' and not params:
                self._save({k: v for k, v in self.poses.items() if k not in NAMES})
                plan = []
            else:
                raise ValueError('Lệnh không hợp lệ')
            self.revision += 1
            self.review = None
            self.completed, self.total = 0, len(ends)
            self.error = ''
            self.last_poll = monotonic()
            if plan:
                self.busy = True
                self.owner = client if cmd in ('cycle', 'station', 'move', 'grip') else None
                self.cancel = Event()
                self.activity = cmd
                Thread(target=self._run, args=(plan, self.revision, ends), daemon=True).start()

    def _run(self, plan, revision, ends):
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
                if n in ends:
                    with self.lock:
                        if self.revision == revision:
                            self.completed += 1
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
