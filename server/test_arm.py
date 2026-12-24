import unittest
from itertools import product
from math import cos, sin, radians, hypot
from urllib.parse import parse_qs
from http.client import HTTPConnection
from threading import Thread

from app import HTTPServer, Handler, defaults, preview, Geometry, forward, render


class ArmTests(unittest.TestCase):
    def test_cad_poses(self):
        for q, expected in [((0, 0, 0), (0, 0, 703.398)),
                            ((0, 0, 90), (0, 250.774, 452.624)),
                            ((90, 90, 0), (471.898, 0, 231.5)),
                            ((0, 90, -90), (0, 221.124, 482.274))]:
            tcp = forward(q).tcp_mm
            for value, ref in zip((tcp.x, tcp.y, tcp.z), expected):
                self.assertAlmostEqual(value, ref)

    def test_zero_pose_from_assembly(self):
        pose = forward((0, 0, 0))
        shoulder = 182.643719 - (-64.856281 + 16)
        self.assertAlmostEqual(shoulder, 58.5 + 8 + 25 + 140)
        self.assertAlmostEqual(pose.elbow_mm.z, shoulder + 221.1237928, places=3)
        self.assertAlmostEqual(pose.mount_mm.z, 580.124)
        self.assertAlmostEqual(pose.tcp_mm.z, pose.mount_mm.z + 60 + (64.6019 + 61.9467) / 2, places=3)

    def test_reference_rotations(self):
        model = Geometry(210, 200, 130, 65, -10, 20)
        for j1, j2, j3 in product((0, 31, 90), (-100, -42, 0, 90, 100), (-90, 0, 58, 90)):
            pose = forward((j1, j2, j3), model)
            yaw, a, e = map(radians, (j1, j2 - 10, j3 + 20))
            # Rotate the local YZ coordinates first at the elbow, then at the shoulder.
            for length, point in [(0, pose.elbow_mm), (130, pose.mount_mm), (195, pose.tcp_mm)]:
                y, z = length * sin(e), 200 + length * cos(e)
                r = cos(a) * y + sin(a) * z
                self.assertAlmostEqual(point.x, sin(yaw) * r)
                self.assertAlmostEqual(point.y, cos(yaw) * r)
                self.assertAlmostEqual(point.z, 210 - sin(a) * y + cos(a) * z)
            v = pose.tool_axis
            self.assertAlmostEqual(hypot(v.x, v.y, v.z), 1)
            for axis in 'xyz':
                delta = getattr(pose.tcp_mm, axis) - getattr(pose.mount_mm, axis)
                self.assertAlmostEqual(delta, 65 * getattr(v, axis))

    def test_fk_rejects_invalid_data(self):
        for q in [(0, 0), (-1, 0, 0), (91, 0, 0), (0, 101, 0), (0, 0, -91), (0, float('nan'), 0)]:
            with self.assertRaises(ValueError):
                forward(q)
        for i, bad in enumerate([-1, 0, 0, float('inf'), 181, float('nan')]):
            params = [200, 200, 120, 60, 0, 0]
            params[i] = bad
            with self.assertRaises(ValueError):
                forward((0, 0, 0), Geometry(*params))

    def test_web_quantization_and_geometry(self):
        query = parse_qs('n1=2750&a1=0&b1=0&n2=1&a2=44&b2=46&n3=8100&a3=0&b3=0&height_mm=200')
        body = render(query)
        self.assertIn('671.898', body)
        self.assertIn('471.898', body)
        query['height_mm'] = ['nan']
        self.assertNotIn('A · Tâm kẹp', render(query))

    def test_scales(self):
        for i, n in enumerate((2750, 2000, 8100)):
            self.assertEqual(defaults[i].steps_90, n)
            self.assertEqual(preview(i, n, 0, 90), [(0, 0), (n, 90)])
        self.assertEqual(preview(0, 3600, 0, 45), [(0, 0), (1800, 45)])
        self.assertEqual(preview(1, 3600, -45, 45), [(-1800, -45), (1800, 45)])

    def test_limits(self):
        for i, (low, high, left, right) in enumerate([
            (0, 90, 0, 2750), (-100, 100, -2222, 2222), (-90, 90, -8100, 8100)
        ]):
            n = defaults[i].steps_90
            a, b = preview(i, n, low, high)
            self.assertEqual((a[0], b[0]), (left, right))
            self.assertGreaterEqual(a[1], low)
            self.assertLessEqual(b[1], high)
            for angle in (low - 0.001, high + 0.001, 'nan', 'inf'):
                with self.assertRaises(ValueError):
                    preview(i, n, 0, angle)

    def test_invalid_scale(self):
        for n in ('', '1.5', '0', '-1', '1000001'):
            with self.assertRaises(ValueError):
                preview(0, n, 0, 0)

    def test_http(self):
        with HTTPServer(('127.0.0.1', 0), Handler) as server:
            worker = Thread(target=server.handle_request, daemon=True)
            worker.start()
            client = HTTPConnection(*server.server_address, timeout=3)
            client.request('GET', '/?n1=2750&a1=90&b1=45&n2=2000&a2=-90&b2=0&n3=8100&a3=0&b3=0')
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            body = response.read().decode()
            self.assertIn('B · Tâm kẹp', body)
            client.close()
            worker.join(3)
            for expected in ('-1375<small>s · trái', '+2000<small>w · tiến', '+0<small>giữ'):
                self.assertIn(expected, body)
