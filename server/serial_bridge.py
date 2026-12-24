"""Synchronous motion v1 client. Only connect() with an explicit port opens serial."""

import ctypes as C
import json
import secrets
import threading
from bisect import bisect_right
from concurrent.futures import Future
from dataclasses import dataclass, field
from math import ceil
from pathlib import Path
from time import monotonic, sleep


class _Scale(C.Structure):
    _fields_ = [(name, C.c_int32) for name in ('steps_90', 'min_deg', 'max_deg')]


_arm = C.CDLL(str(Path(__file__).with_name('arm.so')))
_arm.arm_target.argtypes = [_Scale, C.c_double, C.POINTER(C.c_int32)]
_arm.arm_target.restype = C.c_int
_scales = (_Scale * 3).in_dll(_arm, 'arm_defaults')
_FIELDS = {'status': set(), 'stop': set(), 'reset': set(), 'zero': set(),
           'move': {'joint', 'deg', 'speed'}, 'grip': {'angle'}}
_MOTION = ('move', 'grip')
_FINAL_STATE = {'reset': 'UNREFERENCED', 'stop': 'FAULT',
                'zero': 'READY', 'move': 'READY', 'grip': 'READY'}
_BOOT_WAIT = 2.0
_HEARTBEAT = 0.250
_REPLY_TIMEOUT = 0.8
_MOCK_SPEEDUP = 10


def _validate(cmd, params):
    if not isinstance(cmd, str) or _FIELDS.get(cmd) != params.keys():
        raise ValueError('invalid command or parameters')
    if cmd == 'grip':
        if type(params['angle']) is not int or not 0 <= params['angle'] <= 180:
            raise ValueError('invalid angle')
    if cmd == 'move':
        joint, deg, speed = params['joint'], params['deg'], params['speed']
        if type(joint) is not int or not 1 <= joint <= 3:
            raise ValueError('invalid joint')
        if type(speed) not in (int, float) or not 1 <= speed <= 5:
            raise ValueError('invalid speed')
        target_steps = C.c_int32()
        scale = _scales[joint - 1]
        if (type(deg) not in (int, float) or not scale.min_deg <= deg <= scale.max_deg
                or not _arm.arm_target(scale, deg, C.byref(target_steps))):
            raise ValueError('invalid deg')
        return target_steps.value


@dataclass
class _Request:
    cmd: str
    deadline: float
    duration: float = 0
    expected_steps: list = None
    ack: bool = False
    result: Future = field(default_factory=Future)


class _MockMotion:
    def __init__(self, steps, params, target_steps):
        self.cancel = threading.Event()
        self.due_us = []
        duration_us = 700000
        if target_steps is not None:
            self.axis = params['joint'] - 1
            self.start_steps = steps[self.axis]
            self.sign = 1 if target_steps > self.start_steps else -1
            count = abs(target_steps - self.start_steps)
            cruise_us = ceil(45000000 / (_scales[self.axis].steps_90 * params['speed']))
            duration_us = 200
            # motion.c counts each step at the start of its two half-periods.
            for traveled in range(count):
                self.due_us.append(duration_us)
                ramp = min(traveled, count - traveled - 1, 120)
                duration_us += 2 * (cruise_us + cruise_us * (120 - ramp) // 120)
        self.rate = 1e6 * _MOCK_SPEEDUP
        self.start = monotonic()
        self.deadline = self.start + duration_us / self.rate

    def update(self, steps):
        if self.due_us:
            elapsed_us = (monotonic() - self.start) * self.rate
            steps[self.axis] = self.start_steps + self.sign * bisect_right(self.due_us, elapsed_us)


class Bridge:
    def __init__(self, port=None):
        self._port = port
        self._lock = threading.Lock()
        self._serial = None
        self._session = None
        self._id = 0
        self._pending = {}
        self._state = 'UNREFERENCED'
        self._steps = [0, 0, 0]
        self._error = ''
        self._motion = None

    def snapshot(self):
        with self._lock:
            if self._motion:
                self._motion.update(self._steps)
            return dict(connected=self._session is not None, state=self._state,
                        steps=self._steps.copy(), error=self._error,
                        mode='mock' if self._port is None else 'serial')

    def connect(self, cancel_event=None):
        with self._lock:
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError('connect cancelled')
            if self._serial is not None or self._session is not None:
                raise RuntimeError('already connected')
            self._error = ''
            if self._port is None:
                self._session = secrets.randbelow(0x7fffffff) + 1
                self._id += 1
                return self._mock_reply(self._id)
            try:
                import serial
                device = self._serial = serial.Serial(self._port, 115200, timeout=0.02,
                                                      write_timeout=0.2, exclusive=True)
            except (ImportError, OSError, ValueError) as exc:
                self._error = str(exc)
                raise RuntimeError(self._error) from exc
        # Opening USB serial can reset the ESP32. Discard boot output, not replies.
        interrupted = False
        if cancel_event is None:
            sleep(_BOOT_WAIT)
        else:
            interrupted = cancel_event.wait(_BOOT_WAIT)
        with self._lock:
            if device is not self._serial:
                raise RuntimeError('closed during boot')
            try:
                if not interrupted:
                    device.reset_input_buffer()
            except OSError as exc:
                self._disconnect(str(exc))
                raise RuntimeError(str(exc)) from exc
            if (cancel_event is not None and cancel_event.is_set()) or interrupted:
                self._disconnect('connect cancelled')
                raise RuntimeError(self._error)
            hello = self._send('hello', {})
            threading.Thread(target=self._read, args=(device,), daemon=True).start()
        return hello.result()

    def close(self):
        with self._lock:
            self._disconnect('')

    def _disconnect(self, error):
        self._session = None
        if self._port is not None or self._state != 'FAULT':
            self._state = 'UNREFERENCED'
        self._error = error
        for request in self._pending.values():
            request.result.set_exception(RuntimeError(error or 'closed'))
        self._pending.clear()
        if self._motion is not None:
            self._motion.update(self._steps)
            self._motion.cancel.set()
            self._motion = None
        device, self._serial = self._serial, None
        if device is not None:
            device.close()

    def stop(self):
        return self.execute('stop')

    def execute(self, cmd, *, cancel_event=None, **params):
        target_steps = _validate(cmd, params)
        with self._lock:
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError('command cancelled')
            if self._session is None:
                raise RuntimeError('not connected')
            if cmd not in ('stop', 'status'):
                if self._motion or any(r.cmd != 'status' for r in self._pending.values()):
                    raise RuntimeError('busy')
                if cmd in _MOTION and self._state != 'READY':
                    raise RuntimeError('not ready')
                if cmd == 'zero' and self._state not in ('UNREFERENCED', 'READY'):
                    raise RuntimeError('reset required')
            if self._serial is not None:
                duration = 0.7 if cmd == 'grip' else 0
                expected_steps = None
                if cmd == 'zero':
                    expected_steps = [0, 0, 0]
                elif cmd in _MOTION:
                    expected_steps = self._steps.copy()
                if cmd == 'move':
                    axis = params['joint'] - 1
                    expected_steps[axis] = target_steps
                    delta_steps = abs(target_steps - self._steps[axis])
                    cruise_us = ceil(45000000 / (_scales[axis].steps_90 * params['speed']))
                    # motion.c: two 120-step linear ramps add at most 121 cruise
                    # periods in total, and no individual period more than doubles.
                    periods = delta_steps + min(delta_steps, 121)
                    duration = (200 + 2 * cruise_us * periods) / 1e6
                result = self._send(cmd, params, duration, expected_steps)
            else:
                self._id += 1
                ident = self._id
                if self._motion:
                    self._motion.update(self._steps)
                if cmd == 'stop':
                    if self._motion:
                        self._motion.cancel.set()
                        self._motion = None
                    self._state = 'FAULT'
                    self._error = 'stopped'
                elif cmd == 'reset':
                    self._state, self._error = 'UNREFERENCED', ''
                elif cmd == 'zero':
                    self._steps = [0, 0, 0]
                    self._state = 'READY'
                if cmd not in _MOTION:
                    return self._mock_reply(ident)
                self._state = 'MOVING'
                motion = self._motion = _MockMotion(self._steps, params, target_steps)

        if self._port is not None:
            return result.result()
        motion.cancel.wait(max(0, motion.deadline - monotonic()))
        with self._lock:
            if motion.cancel.is_set():
                raise RuntimeError('motion cancelled')
            self._motion = None
            if cmd == 'move':
                self._steps[params['joint'] - 1] = target_steps
            self._state = 'READY'
            return self._mock_reply(ident)

    def _mock_reply(self, ident):
        return dict(id=ident, session=self._session, cfg=2, event='done',
                    state=self._state, steps=self._steps.copy())

    # All writes and ID allocation share the lock. Never wait for a reply under it.
    def _send(self, cmd, params, duration=0, expected_steps=None):
        self._id += 1
        frame = dict(id=self._id, cmd=cmd, **params)
        if cmd != 'hello':
            frame.update(session=self._session, cfg=2)
        line = json.dumps(frame, separators=(',', ':'), allow_nan=False).encode() + b'\n'
        if len(line) > 257:
            raise ValueError('frame too long')
        request = _Request(cmd, monotonic() + _REPLY_TIMEOUT, duration, expected_steps)
        self._pending[self._id] = request
        try:
            if self._serial.write(line) != len(line):
                raise OSError('short serial write')
        except OSError as exc:
            self._disconnect(str(exc))
            raise RuntimeError(str(exc)) from exc
        return request.result

    def _read(self, device):
        buffer = bytearray()
        heartbeat = monotonic() + _HEARTBEAT
        try:
            while True:
                buffer.extend(device.read_until(b'\n', 257 - len(buffer)))
                with self._lock:
                    if device is not self._serial:
                        return
                    now = monotonic()
                    for request in self._pending.values():
                        if now >= request.deadline:
                            raise RuntimeError(f'{request.cmd} timeout')
                    if buffer.endswith(b'\n'):
                        self._receive(json.loads(buffer))
                        buffer.clear()
                    elif len(buffer) > 256:
                        raise RuntimeError('frame too long')
                    if self._session and now >= heartbeat:
                        self._send('status', {})
                        heartbeat += _HEARTBEAT
                        if heartbeat <= now:
                            heartbeat = now + _HEARTBEAT
        except (OSError, ValueError, RuntimeError, TypeError) as exc:
            with self._lock:
                if device is self._serial:
                    self._disconnect(str(exc))

    def _receive(self, reply):
        if not isinstance(reply, dict) or type(reply.get('id')) is not int:
            raise RuntimeError('invalid reply')
        request = self._pending.get(reply['id'])
        if request is None:
            return  # Completed or stale ID, never roll the snapshot back.
        session, steps = reply.get('session'), reply.get('steps')
        event, state = reply.get('event'), reply.get('state')
        if (type(session) is not int or not 1 <= session <= 0x7fffffff
                or (self._session is not None and session != self._session)
                or type(reply.get('cfg')) is not int or reply['cfg'] != 2
                or state not in ('UNREFERENCED', 'READY', 'MOVING', 'FAULT')
                or not isinstance(steps, list) or len(steps) != 3
                or any(type(n) is not int for n in steps)):
            raise RuntimeError('invalid session, config or state')
        cmd = request.cmd
        if event == 'ack' and cmd in _MOTION:
            if request.ack:
                return
            if state != 'MOVING':
                raise RuntimeError('invalid ack state')
            request.ack = True
            request.deadline = monotonic() + 2 + 1.5 * request.duration
        elif event == 'error' and isinstance(reply.get('error'), str):
            if cmd in ('hello', 'status', 'stop'):
                raise RuntimeError(reply['error'])
            self._error = reply['error']
        elif event == 'done':
            if cmd in _MOTION and not request.ack:
                raise RuntimeError('missing ack')
            if request.expected_steps is not None and steps != request.expected_steps:
                raise RuntimeError(f'unexpected {cmd} steps')
            if cmd in _FINAL_STATE and state != _FINAL_STATE[cmd]:
                raise RuntimeError(f'invalid {cmd} state')
            if cmd == 'hello':
                if state not in ('UNREFERENCED', 'FAULT'):
                    raise RuntimeError('invalid hello state')
                self._session = session
            if cmd != 'status':
                self._error = ''
        else:
            raise RuntimeError('invalid event')
        self._state, self._steps = state, steps.copy()
        if event != 'ack':
            del self._pending[reply['id']]
            if event == 'error':
                request.result.set_exception(RuntimeError(self._error))
            else:
                request.result.set_result(reply)
        if state == 'FAULT':
            for ident, pending in list(self._pending.items()):
                if pending.cmd in _MOTION:
                    del self._pending[ident]
                    pending.result.set_exception(RuntimeError('motion cancelled'))
