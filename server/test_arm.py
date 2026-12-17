import unittest
from http.client import HTTPConnection
from threading import Thread

from app import HTTPServer, Handler, defaults, preview


class ArmTests(unittest.TestCase):
    def test_scales(self):
        for i, n in enumerate((2750, 2000, 8100)):
            self.assertEqual(defaults[i].steps_90, n)
            self.assertEqual(preview(i, n, 0, 90), [(0, 0), (n, 90)])
        self.assertEqual(preview(0, 3600, -45, 45), [(-1800, -45), (1800, 45)])

    def test_limits(self):
        for i, (low, high, left, right) in enumerate([
            (-80, 160, -2444, 4888), (-100, 100, -2222, 2222), (-90, 90, -8100, 8100)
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
            client.close()
            worker.join(3)
            for expected in ('-1375<small>s · trái', '+2000<small>w · tiến', '+0<small>giữ'):
                self.assertIn(expected, body)
