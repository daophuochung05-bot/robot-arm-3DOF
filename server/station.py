"""TRAM_DE_THI: local CAD markers, not robot coordinates."""
from math import sqrt


def layout():
    points = []
    offset = 50 / sqrt(2)
    for q, (cx, cz) in enumerate([(-75, -75), (75, -75), (-75, 75), (75, 75)], 1):
        for suffix in ('C', 'NW', 'NE', 'SW', 'SE'):
            dx = int('E' in suffix) - int('W' in suffix)
            dz = int('S' in suffix) - int('N' in suffix)
            points.append(dict(id=f'Q{q}{suffix}', x=round(cx + dx*offset, 5),
                               z=round(cz + dz*offset, 5)))
    for side, dx, dz in [('N', 0, -1), ('E', 1, 0), ('S', 0, 1), ('W', -1, 0)]:
        for index, distance in enumerate((37.5, 75, 112.5, 142.5), 1):
            points.append(dict(id=f'{side}{index}', x=dx*distance, z=dz*distance))
    return dict(size=300, height=50, points=points)


LAYOUT = layout()
POINTS = {p['id'] for p in LAYOUT['points']}
POSES = {p + suffix for p in POINTS for suffix in ('', '_top', '_via')} | {'BIN', 'BIN_top'}


def demo(to_angles):
    # Synthetic integer steps only. Never derived from station XY or used on serial.
    poses = {}
    for i, name in enumerate(('Q1C', 'Q1NW', 'Q1NE', 'Q1SW', 'Q1SE', 'BIN')):
        poses[name + '_top'] = to_angles([90 + 110*i, 200, 720])
        poses[name] = to_angles([90 + 110*i, 260 + 15*i, 900])
    return poses


def validate_routes(routes):
    if not isinstance(routes, list) or len(routes) not in (1, 5):
        raise ValueError('Chọn một hoặc năm lượt')
    used = set()
    for route in routes:
        if not isinstance(route, dict) or route.keys() != {'pick', 'drop', 'order'}:
            raise ValueError('Sai cấu trúc tuyến')
        for field in ('pick', 'drop'):
            point = route[field]
            if field == 'drop' and point == 'BIN':
                continue
            if not isinstance(point, str) or point not in POINTS or point in used:
                raise ValueError('Ô không hợp lệ hoặc trùng. Chỉ BIN được dùng lại.')
            used.add(point)
