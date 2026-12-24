import json
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from app import ControlServer, Controller, Handler, to_angles


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class ControlTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'poses.json'
        self.ctrl = Controller(None, self.path, to_angles)
        self.addCleanup(self.ctrl.bridge.close)
        self.server = ControlServer(('127.0.0.1', 0), QuietHandler)
        self.server.controller = self.ctrl
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def request(self, data=None, client='one', expected=200):
        conn = HTTPConnection(*self.server.server_address, timeout=2)
        headers = {'X-Tab': client, 'Content-Type': 'application/json', 'X-Robot': '1'}
        if data is None:
            conn.request('GET', '/api/status', headers=headers)
        else:
            conn.request('POST', '/api/command', json.dumps(data), headers)
        response = conn.getresponse()
        result = json.loads(response.read())
        conn.close()
        self.assertEqual(response.status, expected, result)
        return result

    def run_cmd(self, cmd, **params):
        data = dict(cmd=cmd, revision=self.request()['revision'], **params)
        status = self.request(data)
        deadline = time.monotonic() + 4
        while status['busy']:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)
            status = self.request()
        self.assertFalse(status['error'], status)
        return status

    def test_http_cycle_and_persistence(self):
        self.run_cmd('connect')
        self.run_cmd('zero')
        with patch('serial_bridge._MOCK_SPEEDUP', 500):
            for n, name in enumerate(('A_top', 'A', 'via', 'B_top', 'B'), 1):
                self.run_cmd('move', joint=1, deg=n, speed=3)
                self.run_cmd('teach', name=name)
            with patch.object(self.ctrl.bridge, 'execute', wraps=self.ctrl.bridge.execute) as dispatch:
                final = self.run_cmd('cycle', speeds=[1, 2, 3], order='312', close_angle=100)
                calls = dispatch.call_args_list
                self.assertEqual([c.kwargs['angle'] for c in calls if c.args[0] == 'grip'], [0, 100, 0])
                self.assertEqual([c.kwargs['joint'] for c in calls if c.args[0] == 'move'], [3, 1, 2]*7)
        self.assertEqual(final['angles'], final['poses']['B_top'])
        self.assertEqual(Controller(None, self.path, to_angles).poses, final['poses'])
        self.assertEqual(Controller('different', self.path, to_angles).poses, {})
        self.assertEqual(self.run_cmd('clear')['poses'], {})

    def test_old_direction_poses_not_loaded(self):
        old = {'profile': {'cfg': 1, 'port': None}, 'poses': {'A': [45, 0, 0]}}
        self.path.write_text(json.dumps(old), encoding='utf-8')
        self.assertEqual(Controller(None, self.path, to_angles).poses, {})
        self.assertEqual(json.loads(self.path.read_text()), old)

    def test_reject_stale_and_unreferenced(self):
        before = self.request()
        after = self.run_cmd('connect')
        self.request(dict(cmd='zero', revision=before['revision']), expected=409)
        self.request(dict(cmd='grip', angle=0, revision=after['revision']), expected=409)
        rev = self.run_cmd('zero')['revision']
        self.request(dict(cmd='move', joint=3, deg=-91, speed=1, revision=rev), expected=400)
        self.request(dict(cmd='cycle', speeds=[1]*3, order='123', close_angle=100, revision=rev), expected=400)

    def test_stop_cycle_and_reset(self):
        self.run_cmd('connect')
        self.run_cmd('zero')
        for name in ('A', 'B', 'A_top', 'B_top'):
            self.run_cmd('teach', name=name)
        with patch('serial_bridge._MOCK_SPEEDUP', 0.1):
            self.request(dict(cmd='cycle', speeds=[1]*3, order='123', close_angle=100,
                              revision=self.request()['revision']))
            self.request(dict(cmd='stop'), client='two')
            time.sleep(0.05)
            status = self.request()
            self.assertFalse(status['busy'])
            self.assertEqual(status['state'], 'FAULT')
        self.assertEqual(self.run_cmd('reset')['state'], 'UNREFERENCED')

    def test_another_tab_cannot_keep_motion_alive(self):
        self.run_cmd('connect')
        rev = self.run_cmd('zero')['revision']
        self.request(dict(cmd='move', joint=1, deg=90, speed=1, revision=rev))
        with self.ctrl.lock:
            self.ctrl.last_poll -= 3
        self.request(client='two')
        self.ctrl.watchdog()
        time.sleep(0.05)
        self.assertEqual(self.request()['state'], 'FAULT')
