import json
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from app import ControlServer, Controller, Handler, to_angles


PICKS = ('Q1C', 'Q1NW', 'Q1NE', 'Q1SW', 'Q1SE')
ORDERS = ('312', '231', '123', '321', '213')


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class StationTests(unittest.TestCase):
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

    def request(self, endpoint='status', body=None, tab='one', expected=200):
        headers = {'X-Robot': '1', 'Content-Type': 'application/json'}
        if tab is not None:
            headers['X-Tab'] = tab
        conn = HTTPConnection(*self.server.server_address, timeout=2)
        try:
            data = None if body is None else json.dumps(body)
            conn.request('GET' if body is None else 'POST', '/api/' + endpoint, data, headers)
            response = conn.getresponse()
            result = json.loads(response.read())
        finally:
            conn.close()
        codes = expected if isinstance(expected, tuple) else (expected,)
        self.assertIn(response.status, codes, result)
        if response.status != 200:
            self.assertTrue(result['error'])
        return result

    def idle(self):
        deadline = time.monotonic() + 4
        status = self.request()
        while status['busy']:
            self.assertLess(time.monotonic(), deadline, status)
            time.sleep(0.01)
            status = self.request()
        return status

    def command(self, cmd, **params):
        self.request('command', dict(cmd=cmd, revision=self.request()['revision'], **params))
        status = self.idle()
        self.assertFalse(status['error'], status)
        return status

    def ready(self):
        self.command('connect')
        self.assertEqual(self.command('zero')['state'], 'READY')

    def plan(self, count=1):
        routes = [dict(pick=pick, drop='BIN', order=order)
                  for pick, order in zip(PICKS[:count], ORDERS)]
        return dict(cmd='station', revision=self.request()['revision'], routes=routes,
                    speeds=[2, 5, 3], close_angle=97)

    def test_geometry(self):
        station = self.request('station')
        self.assertEqual((station['size'], station['height']), (300, 50))
        points = {p['id']: (p['x'], p['z']) for p in station['points']}
        self.assertEqual(len(station['points']), 36)
        self.assertEqual(len(set(points.values())), 36)
        self.assertNotIn('BIN', points)
        left, top = points['Q1C']
        self.assertEqual((left, top), (-75, -75))
        self.assertEqual(points['Q1NW'], (-110.35534, -110.35534))
        self.assertEqual([points['E'+str(i)][0] for i in range(1, 5)], [37.5, 75, 112.5, 142.5])
        right, bottom = points['Q4C']
        for x, z in points.values():
            self.assertLessEqual(abs(x - (left + right) / 2), 150)
            self.assertLessEqual(abs(z - (top + bottom) / 2), 150)
        self.assertLess(left, right)
        self.assertLess(top, bottom)
        self.assertEqual(points['Q2C'], (right, top))
        self.assertEqual(points['Q3C'], (left, bottom))
        for q in ('Q1', 'Q2', 'Q3', 'Q4'):
            cx, cz = points[q + 'C']
            for corner in ('NW', 'NE', 'SW', 'SE'):
                x, z = points[q + corner]
                self.assertGreater((x - cx) * (1 if 'E' in corner else -1), 0)
                self.assertGreater((z - cz) * (1 if 'S' in corner else -1), 0)
        for direction, dx, dz in [('N', 0, -1), ('E', 1, 0), ('S', 0, 1), ('W', -1, 0)]:
            x, z = (left + right) / 2, (top + bottom) / 2
            for n in range(1, 5):
                nx, nz = points[direction + str(n)]
                self.assertGreater((nx - x) * dx + (nz - z) * dz, 0)
                self.assertAlmostEqual((nx - x) * dz, (nz - z) * dx)
                x, z = nx, nz

    def test_teach_forget_and_persistence(self):
        self.ready()
        self.command('teach', name='A')
        angles = self.command('move', joint=2, deg=-2, speed=5)['angles']
        for name in ('N1', 'N1_top', 'N1_via', 'Q4SE', 'BIN_top', 'BIN'):
            poses = self.command('teach', name=name)['poses']
            self.assertEqual(poses[name], angles)
        for cmd, name in [('teach', 'Q5C'), ('teach', 'BIN_via'), ('forget', 'A')]:
            self.request('command', dict(cmd=cmd, name=name, revision=self.request()['revision']),
                         expected=400)
        del poses['N1_top']
        self.assertEqual(self.command('forget', name='N1_top')['poses'], poses)
        restored = Controller(None, self.path, to_angles)
        self.addCleanup(restored.bridge.close)
        self.assertEqual(restored.status()['poses'], poses)

    def test_demo_preserves_existing_poses(self):
        self.ready()
        old = self.command('teach', name='A')['poses']
        poses = self.command('station_demo')['poses']
        names = {p + suffix for p in PICKS + ('BIN',) for suffix in ('', '_top')}
        self.assertEqual(set(poses), names | {'A'})
        self.assertEqual(poses['A'], old['A'])
        status = self.command('forget', name='Q1NE')
        self.request('command', dict(cmd='station_demo', revision=status['revision']),
                     expected=(400, 409))
        self.assertEqual(self.request()['poses'], status['poses'])

    def check_execution(self, body):
        before = self.request()
        poses, angles = before['poses'], before['angles'][:]
        expected = []
        for n, route in enumerate(body['routes'], 1):
            pick, drop = route['pick'], route['drop']
            source, target = pick + '_top', drop + '_top'
            sequence = [0, source, pick, body['close_angle'], source]
            if pick + '_via' in poses:
                sequence.append(pick + '_via')
            sequence.extend([target, drop, 0, target])
            for item in sequence:
                if isinstance(item, int):
                    expected.append((n, 'grip', angles[:], dict(angle=item)))
                    continue
                for digit in route['order']:
                    j = int(digit) - 1
                    angles[j] = poses[item][j]
                    params = dict(joint=j+1, deg=angles[j], speed=body['speeds'][j])
                    expected.append((n, 'move', angles[:], params))

        with patch.object(self.ctrl.bridge, 'execute') as dispatch:
            preview = self.request('preview', body)
            dispatch.assert_not_called()
            self.assertEqual(preview['revision'], body['revision'])
            self.assertEqual(preview['total'], len(body['routes']))
            self.assertEqual(len(preview['steps']), len(expected))
            for step, (route, cmd, position, _) in zip(preview['steps'], expected):
                self.assertTrue(step['label'])
                self.assertEqual((step['route'], step['cmd'], step['angles']),
                                 (route, cmd, position))
            self.request('command', body)
            final = self.idle()
            self.assertFalse(final['error'], final)
            self.assertEqual((final['completed'], final['total']), (preview['total'],)*2)
            actual = [(c.args[0], {k: v for k, v in c.kwargs.items() if k != 'cancel_event'})
                      for c in dispatch.call_args_list]
            self.assertEqual(actual, [(cmd, params) for _, cmd, _, params in expected])

    def test_one_route_with_source_via(self):
        self.ready()
        self.command('station_demo')
        self.command('teach', name='Q1C_via')
        self.command('teach', name='Q1NW_via')
        body = self.plan()
        body['routes'][0]['drop'] = 'Q1NW'
        self.check_execution(body)

    def test_five_routes_to_bin(self):
        self.ready()
        self.command('station_demo')
        self.check_execution(self.plan(5))

    def test_five_independent_destinations_after_ab_clear(self):
        self.ready()
        self.command('station_demo')
        self.command('teach', name='A')
        for pick in PICKS:
            for suffix in ('', '_top'):
                self.command('teach', name=pick.replace('Q1', 'Q4') + suffix)
        self.assertNotIn('A', self.command('clear')['poses'])
        body = self.plan(5)
        for route in body['routes']:
            route['drop'] = route['pick'].replace('Q1', 'Q4')
        self.check_execution(body)

    def test_preview_requires_ready_revision_and_tab(self):
        self.request('preview', self.plan(), expected=409)
        self.command('connect')
        self.request('preview', self.plan(), expected=409)
        self.command('zero')
        self.command('station_demo')
        body = self.plan()
        self.request('preview', body, tab=None, expected=400)
        self.request('preview', dict(body, revision=body['revision']-1), expected=409)
        del body['revision']
        self.request('preview', body, expected=(400, 409))

    def test_only_latest_matching_preview_authorizes_execution(self):
        self.ready()
        self.command('station_demo')
        body = self.plan()
        with patch.object(self.ctrl.bridge, 'execute') as dispatch:
            self.request('command', body, expected=409)
            self.request('preview', body)
            for changed in (dict(body, speeds=[1, 1, 1]), dict(body, close_angle=90),
                            dict(body, routes=[dict(body['routes'][0], order='123')]),
                            self.plan(5)):
                self.request('preview', changed)
                self.request('command', body, expected=409)
            self.request('preview', body)
            self.request('command', body, tab='two', expected=409)
            self.request('preview', body)
            self.command('teach', name='Q1C')
            self.request('command', body, expected=409)
            self.request('command', self.plan(), expected=409)
            dispatch.assert_not_called()

    def test_missing_last_pose_rejects_entire_plan(self):
        self.ready()
        self.command('station_demo')
        self.request('preview', self.plan(5))
        self.command('forget', name='Q1SE_top')
        body = self.plan(5)
        with patch.object(self.ctrl.bridge, 'execute') as dispatch:
            self.request('preview', body, expected=400)
            self.request('command', body, expected=(400, 409))
            self.assertFalse(self.request()['busy'])
            dispatch.assert_not_called()

    def test_malformed_routes(self):
        self.ready()
        self.command('station_demo')
        for name in ('N1', 'N1_top'):
            self.command('teach', name=name)
        body = self.plan(5)
        routes = body['routes']
        first = routes[0]
        invalid = [None, 'Q1C', {}, [], routes[:2], routes + [first], [None], [{}],
                   [dict(first, order='112')], [dict(first, order=123)],
                   [dict(first, pick=[])], [dict(first, drop={})],
                   [dict(first, pick='BIN', drop='Q1C')], [dict(first, drop='Q1C')],
                   [first, first] + routes[2:], [dict(first, drop='Q1SE')] + routes[1:],
                   [dict(r, drop='N1') for r in routes]]
        with patch.object(self.ctrl.bridge, 'execute') as dispatch:
            for bad in invalid:
                with self.subTest(routes=bad):
                    self.request('preview', dict(body, routes=bad), expected=400)
            dispatch.assert_not_called()

    def test_stop_cancels_remaining_routes(self):
        self.ready()
        self.command('station_demo')
        body = self.plan(5)
        self.request('preview', body)
        started = threading.Event()
        cancelled = threading.Event()
        execute = self.ctrl.bridge.execute

        def block(cmd, *, cancel_event=None, **params):
            if cmd == 'stop':
                return execute(cmd, **params)
            started.set()
            if cancel_event.wait(2):
                cancelled.set()

        with patch.object(self.ctrl.bridge, 'execute', side_effect=block) as dispatch:
            self.request('command', body)
            self.assertTrue(started.wait(1))
            self.request('command', dict(cmd='stop'), tab='two')
            self.assertTrue(cancelled.wait(1))
            status = self.idle()
            self.assertEqual(status['state'], 'FAULT')
            self.assertEqual(status['completed'], 0)
            self.assertEqual([c.args[0] for c in dispatch.call_args_list], ['grip', 'stop'])

    def test_serial_rejects_station_actions_without_hardware(self):
        serial = Controller('unused', self.path, to_angles)
        self.addCleanup(serial.bridge.close)
        self.server.controller = serial
        ready = dict(serial.bridge.snapshot(), connected=True, state='READY')
        with patch.object(serial.bridge, 'snapshot', return_value=ready), \
                patch.object(serial.bridge, 'execute') as dispatch:
            self.request('command', dict(cmd='station_demo', revision=self.request()['revision']),
                         expected=409)
            for name in ('Q1C', 'Q1C_top', 'BIN', 'BIN_top'):
                self.command('teach', name=name)
            body = self.plan()
            self.request('preview', body)
            self.request('command', body, expected=409)
            dispatch.assert_not_called()
