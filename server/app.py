"""Local preview and control; simulation unless explicitly configured."""
import argparse
import json
import ctypes as c
import math
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from controller import Controller
from station import LAYOUT
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, urlsplit


class Scale(c.Structure):
    _fields_ = [('steps_90', c.c_int32), ('min_deg', c.c_int32), ('max_deg', c.c_int32)]


geometry_labels = {
    'height_mm': 'Mặt gỗ → tâm vai (mm)', 'upper_mm': 'Vai → khuỷu (mm)',
    'forearm_mm': 'Khuỷu → mặt gá (mm)', 'tool_mm': 'Mặt gá → tâm kẹp (mm)',
    'shoulder_zero_deg': 'J2 tại mốc, so với đứng (°)',
    'elbow_zero_deg': 'J3 tại mốc, so với tay trên (°)',
}


class Geometry(c.Structure):
    _fields_ = [(name, c.c_double) for name in geometry_labels]


class Vector(c.Structure):
    _fields_ = [(name, c.c_double) for name in 'xyz']


class Pose(c.Structure):
    _fields_ = [(name, Vector) for name in ('elbow_mm', 'mount_mm', 'tcp_mm', 'tool_axis')]


root = Path(__file__).resolve().parent
lib = c.CDLL(str(root / 'arm.so'))
lib.arm_target.argtypes = [Scale, c.c_double, c.POINTER(c.c_int32)]
lib.arm_target.restype = c.c_int
lib.arm_degrees.argtypes = [Scale, c.c_int32]
lib.arm_degrees.restype = c.c_double
defaults = (Scale * 3).in_dll(lib, 'arm_defaults')
geometry = Geometry.in_dll(lib, 'arm_geometry')
lib.arm_forward.argtypes = [c.POINTER(Geometry), c.POINTER(c.c_double), c.POINTER(Pose)]
lib.arm_forward.restype = c.c_int
page = Template((root / 'index.html').read_text(encoding='utf-8'))
joints = [('Đế', 'phải', 'trái'), ('Vai', 'tiến', 'lùi'), ('Khuỷu', 'tiến', 'lùi')]


def preview(index, pulses, a, b):
    base = defaults[index]
    n = int(pulses)
    if not 1 <= n <= 1_000_000:
        raise ValueError
    scale = Scale(n, base.min_deg, base.max_deg)
    targets = []
    for angle in (a, b):
        steps = c.c_int32()
        if not lib.arm_target(scale, float(angle), c.byref(steps)):
            raise ValueError
        targets.append((steps.value, lib.arm_degrees(scale, steps.value)))
    return targets


def forward(angles, model=geometry):
    pose = Pose()
    if len(angles) != 3 or not lib.arm_forward(c.byref(model), (c.c_double * 3)(*angles), c.byref(pose)):
        raise ValueError('Góc hoặc kích thước không hợp lệ')
    return pose


def coordinates(poses):
    a, b = (p.tcp_mm for p in poses)
    distance = math.dist((a.x, a.y, a.z), (b.x, b.y, b.z))
    rows = []
    for name, pose in zip('AB', poses):
        for label, v in [('Tâm kẹp', pose.tcp_mm), ('Mặt gá', pose.mount_mm),
                         ('Khuỷu', pose.elbow_mm), ('Hướng kẹp¹', pose.tool_axis)]:
            rows.append(f'<tr><th>{name} · {label}</th><td>{v.x:.3f}</td>'
                        f'<td>{v.y:.3f}</td><td>{v.z:.3f}</td></tr>')
    warning = '<p role="alert">Tâm kẹp dưới mặt gỗ theo mô hình.</p>' if min(a.z, b.z) < 0 else ''
    return ('<h2>Động học thuận · mm</h2><table><tr><th>Điểm</th><th>X · phải</th>'
            '<th>Y · trước</th><th>Z · lên</th></tr>' + ''.join(rows) + '</table>'
            '<small>¹ Vectơ đơn vị, không có đơn vị mm.</small>' + warning +
            f'<p>Khoảng cách thẳng giữa hai tâm kẹp: <b>{distance:.2f} mm</b></p>')


def render(query):
    fields, results = [], []
    angles = [[], []]
    params, controls = [], []
    for name, label in geometry_labels.items():
        value = query.get(name, [str(getattr(geometry, name))])[0]
        params.append(value)
        low, high = (-180, 180) if name.endswith('_deg') else (0, 5000)
        controls.append(f'<label>{label}<input name="{name}" type="number" required '
                        f'step="any" min="{low}" max="{high}" value="{escape(value)}"></label>')
    error = ''
    for i, (name, positive, negative) in enumerate(joints):
        base = defaults[i]
        inputs = []
        values = []
        for key, label in [('n', 'Xung / 90°'), ('a', 'Gắp A (°)'), ('b', 'Thả B (°)')]:
            field = f'{key}{i+1}'
            value = query.get(field, ['' if query else str(base.steps_90 if key == 'n' else 0)])[0]
            values.append(value)
            limits = ('min="1" max="1000000" step="1"' if key == 'n' else
                      f'min="{base.min_deg}" max="{base.max_deg}" step="any"')
            inputs.append(f'<label>{label}<input type="number" required {limits} '
                          f'name="{field}" value="{escape(value)}"></label>')
        fields.append(f'<fieldset><legend>J{i+1} · {name}</legend>'
                      f'<p>{base.min_deg}° … +{base.max_deg}° · w {positive} / s {negative}</p>'
                      + ''.join(inputs) + '</fieldset>')
        if not query:
            continue
        try:
            (sa, da), (sb, db) = preview(i, *values)
            angles[0].append(da)
            angles[1].append(db)
            diff = sb - sa
            direction = f'w · {positive}' if diff > 0 else f's · {negative}' if diff < 0 else 'giữ'
            results.append(f'<tr><th>J{i+1}<small>{int(values[0])/90:.4f} xung/°</small></th>'
                           f'<td>{sa}<small>{da:.4f}°</small></td><td>{sb}<small>{db:.4f}°</small></td>'
                           f'<td>{diff:+d}<small>{direction}</small></td></tr>')
        except ValueError:
            error += f'J{i+1}: kiểm tra thang đo và giới hạn góc. '
    output = error
    if query and not error:
        try:
            model = Geometry(*map(float, params))
            output = coordinates([forward(q, model) for q in angles])
            output += ('<h2>Xung và góc quy đổi</h2><table><tr><th>Khớp</th><th>A</th>'
                       '<th>B</th><th>Δ A → B</th></tr>' + ''.join(results) + '</table>')
        except ValueError:
            output = 'Kiểm tra kích thước và góc mốc. Hai đoạn tay phải dài hơn 0 mm.'
    return page.substitute(fields=''.join(fields), controls=''.join(controls), output=output)


def to_angles(steps):
    return [round(lib.arm_degrees(defaults[i], n), 6) for i, n in enumerate(steps)]


class ControlServer(ThreadingHTTPServer):
    def service_actions(self):
        self.controller.watchdog()


class Handler(BaseHTTPRequestHandler):
    def _json(self, result, code=200):
        body = json.dumps(result, allow_nan=False).encode()
        self._reply(body, 'application/json', code)

    def _reply(self, body, content_type, code=200):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _local(self):
        host = self.headers.get('Host')
        port = self.server.server_port
        return (host in (f'127.0.0.1:{port}', f'localhost:{port}') and
                self.headers.get('Origin', 'http://' + host) == 'http://' + host)

    def do_POST(self):
        if (self.path not in ('/api/command', '/api/preview') or not self._local() or self.headers.get('X-Robot') != '1'
                or self.headers.get_content_type() != 'application/json'):
            return self._json({'error': 'Forbidden'}, 403)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 1024:
                raise ValueError('Invalid request size')
            result = self.server.controller.submit(json.loads(self.rfile.read(length)), self.headers.get('X-Tab'),
                                                   preview=self.path == '/api/preview')
        except (ValueError, RecursionError) as exc:
            return self._json({'error': str(exc)}, 400)
        except (RuntimeError, OSError) as exc:
            return self._json({'error': str(exc)}, 409)
        self._json(result or self.server.controller.status())

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == '/api/station':
            return self._json(LAYOUT)
        if url.path == '/station':
            return self._reply((root / 'station.html').read_bytes(), 'text/html; charset=utf-8')
        if url.path == '/api/status':
            if not self._local():
                return self.send_error(403)
            return self._json(self.server.controller.status(self.headers.get('X-Tab')))
        if url.path == '/control':
            return self._reply((root / 'control.html').read_bytes(), 'text/html; charset=utf-8')
        if url.path != '/':
            return self.send_error(404)
        body = render(parse_qs(url.query, keep_blank_values=True)).encode()
        self._reply(body, 'text/html; charset=utf-8')


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--port', help='Serial device, default is simulation')
    cli.add_argument('--hardware-approved', action='store_true', help='Requires completed P01 and site supervision')
    args = cli.parse_args()
    if args.port is not None and (not args.port or not args.hardware_approved):
        cli.error('Serial requires explicit --port and --hardware-approved')
    with ControlServer(('127.0.0.1', 8000), Handler) as server:
        store = root / ('poses-serial.json' if args.port else 'poses-mock.json')
        server.controller = Controller(args.port, store, to_angles)
        print('http://127.0.0.1:8000/control', server.controller.status()['mode'])
        try:
            server.serve_forever(poll_interval=0.1)
        except KeyboardInterrupt:
            pass
        finally:
            server.controller.stop()
            server.controller.bridge.close()
