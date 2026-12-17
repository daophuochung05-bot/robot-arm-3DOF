"""Xem trước A và B trên localhost, không truy cập Serial."""
import ctypes as c
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, urlsplit


class Scale(c.Structure):
    _fields_ = [('steps_90', c.c_int32), ('min_deg', c.c_int32), ('max_deg', c.c_int32)]


root = Path(__file__).resolve().parent
lib = c.CDLL(str(root / 'arm.so'))
lib.arm_target.argtypes = [Scale, c.c_double, c.POINTER(c.c_int32)]
lib.arm_target.restype = c.c_int
lib.arm_degrees.argtypes = [Scale, c.c_int32]
lib.arm_degrees.restype = c.c_double
defaults = (Scale * 3).in_dll(lib, 'arm_defaults')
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


def render(query):
    fields, results = [], []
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
            diff = sb - sa
            direction = f'w · {positive}' if diff > 0 else f's · {negative}' if diff < 0 else 'giữ'
            results.append(f'<tr><th>J{i+1}<small>{int(values[0])/90:.4f} xung/°</small></th>'
                           f'<td>{sa}<small>{da:.4f}°</small></td><td>{sb}<small>{db:.4f}°</small></td>'
                           f'<td>{diff:+d}<small>{direction}</small></td></tr>')
        except ValueError:
            error += f'J{i+1}: kiểm tra thang đo và giới hạn góc. '
    output = error or ('<table><tr><th>Khớp</th><th>A</th><th>B</th><th>Δ A → B</th></tr>'
                       + ''.join(results) + '</table>' if results else '')
    return page.substitute(fields=''.join(fields), output=output)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path != '/':
            return self.send_error(404)
        body = render(parse_qs(url.query, keep_blank_values=True)).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    with HTTPServer(('127.0.0.1', 8000), Handler) as server:
        print('http://127.0.0.1:8000/')
        server.serve_forever()
