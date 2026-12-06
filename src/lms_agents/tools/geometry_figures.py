"""Construct Euclidean classroom figures from named points and numeric givens."""

import html
import math
import re

from src.lms_agents.tools.function_graphs import INK, PEN, number, point, sequence


def _name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Z]", value):
        raise ValueError("use a single capital letter for each vertex")
    return value


def _names(value, n):
    names = list(value) if isinstance(value, str) else sequence(value, n)
    if len(names) != n or len({_name(a) for a in names}) != n:
        raise ValueError(f"expected {n} distinct named vertices")
    return names


def _triangle(tri):
    names = _names(tri.get("vertices"), 3)
    if "sides" in tri:
        lengths = sequence(tri["sides"], 3)
        if len(lengths) != 3:
            raise ValueError("triangle sides are AB, BC, CA")
        ab, bc, ca = map(number, lengths)
        if min(ab, bc, ca) <= 0 or 2 * max(ab, bc, ca) >= ab + bc + ca:
            raise ValueError("triangle sides must satisfy the triangle inequality")
        cx = (ab * ab + ca * ca - bc * bc) / (2 * ab)
        cy = math.sqrt(max(0, ca * ca - cx * cx))
    else:
        ab = number(tri.get("base"))
        angles = sequence(tri.get("base_angles"), 2)
        if ab <= 0 or len(angles) != 2:
            raise ValueError("provide a positive AB and its two base angles")
        a, b = map(number, angles)
        if min(a, b) <= 0 or a + b >= 180:
            raise ValueError("base angles must form a triangle")
        a, b = map(math.radians, (a, b))
        ca = ab * math.sin(b) / math.sin(a + b)
        cx, cy = ca * math.cos(a), ca * math.sin(a)
    if cy <= 0 or not math.isfinite(cy):
        raise ValueError("degenerate triangle")
    return dict(zip(names, ((0.0, 0.0), (ab, 0.0), (cx, cy))))


def _direction(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    size = math.hypot(dx, dy)
    if size < 1e-8:
        raise ValueError("two different figure points occupy the same position")
    return dx / size, dy / size


def _line(p, q, color=INK, width=1.8):
    return (
        f'<line x1="{p[0]:.2f}" y1="{p[1]:.2f}" x2="{q[0]:.2f}" y2="{q[1]:.2f}" '
        f'stroke="{color}" stroke-width="{width}"/>'
    )


def _xy(p):
    return f"{p[0]:.2f},{p[1]:.2f}"


def _text(x, y, label, color=INK):
    return (
        f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="middle" font-size="12" '
        f'fill="{color}">{html.escape(str(label)[:32])}</text>'
    )


def _edges(points, edge):
    a, b = _names(edge, 2)
    if a not in points or b not in points:
        raise ValueError(f"unknown segment {a}{b}")
    return points[a], points[b]


def _mapping(value, limit=12):
    if not isinstance(value, dict) or len(value) > limit:
        raise ValueError("expected a short named mapping")
    return value


def _congruent(groups, mark, value, subject):
    if not math.isclose(groups.setdefault(mark, value), value, rel_tol=0.01, abs_tol=1e-7):
        raise ValueError(f"matching {subject} marks contradict the constructed geometry")


def _draw_marks(points, spec, default_arms=None, length_groups=None, angle_groups=None):
    length_groups = {} if length_groups is None else length_groups
    angle_groups = {} if angle_groups is None else angle_groups
    parts = []
    for edge, count in _mapping(spec.get("ticks", {})).items():
        a, b = _edges(points, edge)
        ux, uy = _direction(a, b)
        if count not in (1, 2, 3) or isinstance(count, bool):
            raise ValueError("tick group must be 1, 2 or 3")
        _congruent(length_groups, count, math.dist(a, b), "side")
        for n in range(count):
            offset = (n - (count - 1) / 2) * 4
            x, y = (a[0] + b[0]) / 2 + ux * offset, (a[1] + b[1]) / 2 + uy * offset
            parts.append(_line((x - uy * 4, y + ux * 4), (x + uy * 4, y - ux * 4), PEN, 1.4))
    for edge, label in _mapping(spec.get("side_labels", {})).items():
        a, b = _edges(points, edge)
        ux, uy = _direction(a, b)
        if re.fullmatch("[A-Z]{2}", str(label)) and set(label) != set(edge):
            raise ValueError(f"edge label {label} contradicts its endpoints {edge}")
        parts.append(_text((a[0] + b[0]) / 2 - uy * 9, (a[1] + b[1]) / 2 + ux * 9, label))
    for angle in sequence(spec.get("angles", []), 12):
        if not isinstance(angle, dict):
            raise ValueError("expected an angle object")
        at = _name(angle.get("at"))
        if at not in points:
            raise ValueError(f"unknown angle vertex {at}")
        if default_arms and "from" not in angle and "to" not in angle:
            arms = [name for name in default_arms if name != at]
        else:
            arms = [angle.get("from"), angle.get("to")]
        if len(arms) != 2 or arms[0] == arms[1] or any(v not in points or v == at for v in arms):
            raise ValueError("angle needs two distinct arms")
        x, y = p = points[at]
        ux, uy = _direction(p, points[arms[0]])
        vx, vy = _direction(p, points[arms[1]])
        bis = math.hypot(ux + vx, uy + vy)
        if bis < 1e-7:
            raise ValueError("straight angle needs a separate construction")
        if angle.get("right"):
            if abs(ux * vx + uy * vy) > 0.015:
                raise ValueError("right-angle mark contradicts the supplied geometry")
            coords = [_xy((x + 9 * dx, y + 9 * dy)) for dx, dy in [(ux, uy), (ux + vx, uy + vy), (vx, vy)]]
            parts.append(
                f'<polyline points="{" ".join(coords)}" fill="none" stroke="{PEN}" stroke-width="1.5"/>'
            )
        else:
            count = angle.get("marks", 1)
            if count not in (1, 2, 3) or isinstance(count, bool):
                raise ValueError("angle marks must be from 1 to 3")
            if "marks" in angle:
                theta = math.acos(min(1, max(-1, ux * vx + uy * vy)))
                _congruent(angle_groups, count, theta, "angle")
            sweep = int(ux * vy - uy * vx > 0)
            for n in range(count):
                r = 10 + 3 * n
                parts.append(
                    f'<path d="M {_xy((x + r * ux, y + r * uy))} A {r} {r} 0 0 {sweep} {_xy((x + r * vx, y + r * vy))}" '
                    f'fill="none" stroke="{PEN}" stroke-width="1.4"/>'
                )
        if angle.get("label"):
            parts.append(_text(x + 24 * (ux + vx) / bis, y + 24 * (uy + vy) / bis + 4, angle["label"]))
    return parts


def _fit(points, width, height, margin=22):
    xs, ys = zip(*points)
    spanx, spany = max(xs) - min(xs), max(ys) - min(ys)
    sx = (width - 2 * margin) / spanx if spanx else math.inf
    sy = (height - 2 * margin) / spany if spany else math.inf
    scale = min(sx, sy)
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("figure has no extent")
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return lambda p: ((p[0] - cx) * scale + width / 2, (cy - p[1]) * scale + height / 2)


def _vertices(points):
    cx = sum(p[0] for p in points.values()) / len(points)
    cy = sum(p[1] for p in points.values()) / len(points)
    parts = []
    for name, (x, y) in points.items():
        norm = math.hypot(x - cx, y - cy)
        dx, dy = ((x - cx) / norm, (y - cy) / norm) if norm > 1e-8 else (0, -1)
        parts.append(_text(x + 11 * dx, y + 12 * dy + 4, name))
    return parts


def _triangles(v):
    specs = sequence(v.get("triangles"), 2)
    if not specs or any(not isinstance(s, dict) for s in specs):
        raise ValueError("supply one or two triangles")
    triangles = [_triangle(s) for s in specs]
    widths = [max(x for x, y in tri.values()) - min(x for x, y in tri.values()) for tri in triangles]
    gap = max(widths) * 0.38
    offset, positioned = 0, []
    for tri, width in zip(triangles, widths):
        left = min(x for x, y in tri.values())
        positioned.append({n: (x - left + offset, y) for n, (x, y) in tri.items()})
        offset += gap + width
    width, height = (320 if len(triangles) == 2 else 210), 160
    fit = _fit([p for tri in positioned for p in tri.values()], width, height)
    parts = []
    length_groups, angle_groups = {}, {}
    for tri, spec in zip(positioned, specs):
        points = {name: fit(p) for name, p in tri.items()}
        coords = " ".join(_xy(p) for p in points.values())
        parts.append(f'<polygon points="{coords}" fill="none" stroke="{INK}" stroke-width="1.8"/>')
        parts.extend(_draw_marks(points, spec, points, length_groups, angle_groups))
        parts.extend(_vertices(points))
    return width, height, parts


def _circle(v):
    center = _name(v.get("center", "O"))
    angles = {_name(n): math.radians(number(a)) % math.tau for n, a in _mapping(v.get("points")).items()}
    if not angles or center in angles or len(set(round(a, 10) for a in angles.values())) != len(angles):
        raise ValueError("give each point a distinct angle and name")
    r, cx, cy = 64, 106, 88
    points = {n: (cx + r * math.cos(a), cy - r * math.sin(a)) for n, a in angles.items()}
    points[center] = (cx, cy)
    parts = [f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{INK}" stroke-width="1.8"/>']
    for edge in sequence(v.get("segments", []), 32):
        parts.append(_line(*_edges(points, edge)))
    for name in sequence(v.get("tangents", []), 8):
        if name not in angles:
            raise ValueError("tangent requires a circumference point")
        x, y = points[name]
        ux, uy = math.sin(angles[name]), math.cos(angles[name])
        parts.append(_line((x - 24 * ux, y - 24 * uy), (x + 24 * ux, y + 24 * uy)))
    for arc in sequence(v.get("arcs", []), 12):
        if not isinstance(arc, dict):
            raise ValueError("expected an arc object")
        a, b = _names([arc.get("from"), arc.get("to")], 2)
        if a not in angles or b not in angles:
            raise ValueError("arc ends must lie on the circle")
        ccw = (angles[b] - angles[a]) % math.tau
        major = bool(arc.get("major"))
        sweep = int((ccw > math.pi) != major)
        parts.append(
            f'<path d="M {_xy(points[a])} A {r} {r} 0 {int(major)} {sweep} {_xy(points[b])}" '
            f'fill="none" stroke="{PEN}" stroke-width="3.5"/>'
        )
    parts.extend(_draw_marks(points, v))
    for name, a in angles.items():
        parts.append(_text(cx + (r + 12) * math.cos(a), cy - (r + 12) * math.sin(a) + 4, name))
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="2" fill="{INK}"/>')
    parts.append(_text(cx - 8, cy + 12, center))
    return 212, 176, parts


def _lines(v):
    coords = {_name(n): point(p) for n, p in _mapping(v.get("points")).items()}
    segments = sequence(v.get("segments"), 32)
    if len(coords) < 2 or not segments:
        raise ValueError("give at least two points and a segment")
    fit = _fit(list(coords.values()), 246, 160)
    points = {n: fit(p) for n, p in coords.items()}
    parts = [_line(*_edges(points, edge)) for edge in segments]
    parts.extend(_draw_marks(points, v))
    parts.extend(_vertices(points))
    return 246, 160, parts


def render_figure(visual):
    builders = {"triangles": _triangles, "circle": _circle, "lines": _lines}
    builder = builders.get(visual.get("kind"))
    if builder is None:
        raise ValueError("unknown geometry figure kind")
    width, height, parts = builder(visual)
    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'xmlns="http://www.w3.org/2000/svg">{"".join(parts)}</svg>'
    )
