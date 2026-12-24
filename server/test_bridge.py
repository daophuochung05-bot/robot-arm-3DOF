import json
import queue
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock, patch

import serial_bridge as bridge


class FakeSerial:
    def __init__(self):
        self.sent = []
        self.lines = queue.Queue()
        self.lines.put(b'ESP32 boot log\n')
        self.state = 'UNREFERENCED'
        self.steps = [0, 0, 0]
        self.closed = False
        self.drop = set()

    def reset_input_buffer(self):
        assert not self.sent
        self.lines.get_nowait()

    def reply(self, frame, event='done', **fields):
        response = dict(id=frame['id'], session=42, cfg=2, event=event,
                        state=self.state, steps=self.steps)
        response.update(fields)
        self.lines.put(json.dumps(response).encode() + b'\n')

    def write(self, line):
        assert line.endswith(b'\n') and len(line) <= 257
        frame = json.loads(line)
        self.sent.append(frame)
        cmd = frame['cmd']
        if cmd == 'zero':
            self.state = 'READY'
        elif cmd in ('move', 'grip'):
            self.state = 'MOVING'
        elif cmd == 'stop':
            self.state = 'FAULT'
        if cmd not in self.drop:
            self.reply(frame, 'ack' if cmd in ('move', 'grip') else 'done')
        return len(line)

    def read_until(self, delimiter, size):
        try:
            return self.lines.get(timeout=0.01)
        except queue.Empty:
            return b''

    def close(self):
        self.closed = True


def wait_for(predicate):
    deadline = time.monotonic() + 1
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError('condition timed out')
        time.sleep(0.003)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        boot = patch.object(bridge, 'sleep')
        self.boot_wait = boot.start()
        self.addCleanup(boot.stop)
        self.device = FakeSerial()
        self.open = Mock(return_value=self.device)
        modules = patch.dict(sys.modules, serial=SimpleNamespace(Serial=self.open))
        modules.start()
        self.addCleanup(modules.stop)
        self.pool = ThreadPoolExecutor(1)
        self.addCleanup(self.pool.shutdown)

    def connect(self, port='fake'):
        self.client = bridge.Bridge(port)
        self.addCleanup(self.client.close)
        self.assertFalse(self.client.snapshot()['connected'])
        self.open.assert_not_called()
        self.client.connect()
        return self.client

    def test_cancel_before_open_and_during_boot(self):
        client = bridge.Bridge('fake')
        self.addCleanup(client.close)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaisesRegex(RuntimeError, 'cancelled'):
            client.connect(cancel_event=cancel)
        self.open.assert_not_called()
        cancel.clear()
        connecting = self.pool.submit(client.connect, cancel_event=cancel)
        wait_for(lambda: self.open.called)
        cancel.set()
        with self.assertRaisesRegex(RuntimeError, 'cancelled'):
            connecting.result(timeout=0.5)
        self.assertTrue(self.device.closed)
        self.assertFalse(client.snapshot()['connected'])
        self.assertEqual(self.device.sent, [])

    def test_cancel_checked_under_lock_after_stop(self):
        client = self.connect()
        client.stop()
        cancel = threading.Event()
        cancel.set()
        with patch.object(cancel, 'is_set', side_effect=lambda: client._lock.locked()):
            with self.assertRaisesRegex(RuntimeError, 'cancelled'):
                client.execute('reset', cancel_event=cancel)
        self.assertNotIn('reset', [r['cmd'] for r in self.device.sent])
        self.assertEqual(client.snapshot()['state'], 'FAULT')

    @patch.object(bridge, '_MOCK_SPEEDUP', 100000)
    def test_mock_limits_rounding_and_reference(self):
        client = self.connect(None)
        self.assertEqual(client.snapshot()['mode'], 'mock')
        with self.assertRaises(RuntimeError):
            client.execute('grip', angle=1)
        client.execute('zero')
        for joint, deg in enumerate((90, -1.0125, -90), 1):
            result = client.execute('move', joint=joint, deg=deg, speed=1.5)
        self.assertEqual(result['steps'], [2750, -23, -8100])
        result['steps'][0] = 0
        self.assertEqual(client.snapshot()['steps'][0], 2750)
        for joint, deg, speed in [(True, 0, 1), (2, 101, 2), (1, -1, 3),
                                  (3, float('nan'), 1), (1, 1, 6)]:
            with self.assertRaises(ValueError):
                client.execute('move', joint=joint, deg=deg, speed=speed)
        for angle in (-1, 181, 1.5, True):
            with self.assertRaises(ValueError):
                client.execute('grip', angle=angle)
        self.assertEqual(client.execute('grip', angle=180)['event'], 'done')
        self.open.assert_not_called()

    def test_mock_stop_and_reset(self):
        client = self.connect(None)
        client.execute('zero')
        with patch.object(bridge, 'monotonic', return_value=0) as clock:
            motion = self.pool.submit(client.execute, 'move', joint=2, deg=-10.8, speed=1)
            wait_for(lambda: client.snapshot()['state'] == 'MOVING')
            self.assertEqual(client.snapshot()['steps'], [0, 0, 0])
            # J2 first period = 90 ms simulated, or 9 ms at 10x.
            clock.return_value = 0.009
            self.assertEqual(client.execute('status')['steps'], [0, -1, 0])
            clock.return_value = 0.0091
            self.assertEqual(client.snapshot()['steps'], [0, -2, 0])
            clock.return_value = 0.8
            stopped = client.stop()
            self.assertEqual(stopped['state'], 'FAULT')
            self.assertEqual(stopped['steps'], [0, -118, 0])
            with self.assertRaises(RuntimeError):
                motion.result(timeout=0.5)
        client.close()
        self.assertEqual(client.connect()['state'], 'FAULT')
        self.assertEqual(client.snapshot()['steps'], stopped['steps'])
        with self.assertRaises(RuntimeError):
            client.execute('zero')
        cancel = threading.Event()
        cancel.set()
        with self.assertRaisesRegex(RuntimeError, 'cancelled'):
            client.execute('reset', cancel_event=cancel)
        self.assertEqual(client.execute('reset')['state'], 'UNREFERENCED')
        with self.assertRaises(RuntimeError):
            client.execute('grip', angle=0)
        self.assertEqual(client.execute('zero')['steps'], [0, 0, 0])

    def test_mock_scaled_grip(self):
        client = self.connect(None)
        client.execute('zero')
        with patch.object(bridge, 'monotonic', return_value=0), \
                patch.object(threading.Event, 'wait', autospec=True) as wait:
            self.assertEqual(client.execute('grip', angle=30)['state'], 'READY')
            self.assertAlmostEqual(wait.call_args.args[1], 0.07)

    def test_serial_heartbeat_and_duplicates(self):
        client = self.connect()
        self.boot_wait.assert_called_once_with(2.0)
        self.assertEqual(self.open.call_args.args, ('fake', 115200))
        client.execute('zero')
        motion = self.pool.submit(client.execute, 'move', joint=2, deg=-9, speed=3)
        sent = self.device.sent
        wait_for(lambda: any(frame['cmd'] == 'status' for frame in sent))
        move = next(frame for frame in sent if frame['cmd'] == 'move')
        self.device.reply(move, 'ack')
        self.device.reply(sent[0], state='UNREFERENCED')
        self.assertFalse(motion.done())
        self.device.steps = [0, -200, 0]
        self.device.state = 'READY'
        self.device.reply(move)
        self.assertEqual(motion.result(timeout=1)['id'], move['id'])
        self.device.reply(move, state='FAULT')
        self.assertEqual(client.execute('status')['steps'], [0, -200, 0])
        self.assertEqual(client.snapshot()['state'], 'READY')
        self.assertEqual(sent[0], {'id': 1, 'cmd': 'hello'})
        for ident, frame in enumerate(sent[1:], 2):
            self.assertEqual((frame['id'], frame['session'], frame['cfg']), (ident, 42, 2))

    def test_serial_stop_during_grip(self):
        client = self.connect()
        client.execute('zero')
        grip = self.pool.submit(client.execute, 'grip', angle=10)
        wait_for(lambda: client.snapshot()['state'] == 'MOVING')
        with self.assertRaises(RuntimeError):
            client.execute('zero')
        self.assertEqual(client.stop()['state'], 'FAULT')
        with self.assertRaises(RuntimeError):
            grip.result(timeout=0.5)

    def test_move_done_checks_uncommanded_axes_and_ramp_budget(self):
        client = self.connect()
        client.execute('zero')
        motion = self.pool.submit(client.execute, 'move', joint=2, deg=10.8, speed=1)
        wait_for(lambda: client.snapshot()['state'] == 'MOVING')
        move = next(r for r in self.device.sent if r['cmd'] == 'move')
        # 240 steps at 45 ms/step plus two 120-step ramps.
        self.assertGreaterEqual(client._pending[move['id']].duration, 16.245)
        self.device.reply(move, state='READY', steps=[1, 240, 0])
        with self.assertRaisesRegex(RuntimeError, 'unexpected move steps'):
            motion.result(timeout=1)
        self.assertFalse(client.snapshot()['connected'])

    def test_zero_must_clear_all_counters(self):
        client = self.connect()
        self.device.steps[2] = 1
        with self.assertRaisesRegex(RuntimeError, 'unexpected zero steps'):
            client.execute('zero')
        self.assertFalse(client.snapshot()['connected'])

    @patch.object(bridge, '_REPLY_TIMEOUT', 0.12)
    def test_missing_ack_disconnects_without_retry(self):
        client = self.connect()
        client.execute('zero')
        self.device.drop.add('move')
        with self.assertRaisesRegex(RuntimeError, 'move timeout'):
            client.execute('move', joint=1, deg=10, speed=1)
        self.assertFalse(client.snapshot()['connected'])
        self.assertTrue(self.device.closed)
        with self.assertRaises(RuntimeError):
            client.execute('zero')
        self.open.assert_called_once()
        self.assertEqual([r['cmd'] for r in self.device.sent].count('move'), 1)

    @patch.object(bridge, '_REPLY_TIMEOUT', 0.12)
    def test_missing_heartbeat_interrupts_acknowledged_motion(self):
        client = self.connect()
        client.execute('zero')
        self.device.drop.add('status')
        with self.assertRaisesRegex(RuntimeError, 'status timeout'):
            client.execute('grip', angle=0)
        self.assertFalse(client.snapshot()['connected'])

    def test_wrong_session_fails_closed(self):
        client = self.connect()
        self.device.drop.add('zero')
        pending = self.pool.submit(client.execute, 'zero')
        wait_for(lambda: len(self.device.sent) >= 2)
        self.device.reply(self.device.sent[1], session=43)
        with self.assertRaisesRegex(RuntimeError, 'session'):
            pending.result(timeout=1)
        self.assertFalse(client.snapshot()['connected'])

    def test_old_firmware_configuration_rejected(self):
        self.device.drop.add('hello')
        client = bridge.Bridge('fake')
        self.addCleanup(client.close)
        pending = self.pool.submit(client.connect)
        wait_for(lambda: bool(self.device.sent))
        self.device.reply(self.device.sent[0], cfg=1)
        with self.assertRaisesRegex(RuntimeError, 'config'):
            pending.result(timeout=1)
        self.assertFalse(client.snapshot()['connected'])

    def test_stop_requires_fault_confirmation(self):
        client = self.connect()
        self.device.drop.add('stop')
        pending = self.pool.submit(client.stop)
        wait_for(lambda: any(r['cmd'] == 'stop' for r in self.device.sent))
        frame = next(r for r in self.device.sent if r['cmd'] == 'stop')
        self.device.reply(frame, state='MOVING')
        with self.assertRaisesRegex(RuntimeError, 'invalid stop state'):
            pending.result(timeout=1)
        self.assertFalse(client.snapshot()['connected'])

    def test_device_rejection_does_not_retry(self):
        client = self.connect()
        client.execute('zero')
        self.device.drop.add('grip')
        pending = self.pool.submit(client.execute, 'grip', angle=90)
        wait_for(lambda: any(r['cmd'] == 'grip' for r in self.device.sent))
        frame = next(r for r in self.device.sent if r['cmd'] == 'grip')
        self.device.reply(frame, 'error', state='FAULT', error='button')
        with self.assertRaisesRegex(RuntimeError, 'button'):
            pending.result(timeout=1)
        self.assertEqual(client.snapshot()['error'], 'button')
        self.assertEqual([r['cmd'] for r in self.device.sent].count('grip'), 1)
