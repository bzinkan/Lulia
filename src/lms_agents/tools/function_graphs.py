"""Closed numeric function families for printable coordinate grids. No expression parser."""

import math


def number(value):
    if isinstance(value, bool):
        raise ValueError("expected a finite number")
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError("expected a finite number") from None
    if not math.isfinite(result) or abs(result) > 10_000:
        raise ValueError("coordinate or parameter outside ±10000")
    return result


def sequence(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError(f"expected a list with at most {limit} items")
    return value


def point(value):
    if isinstance(value, dict):
        return number(value.get("x")), number(value.get("y"))
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return number(value[0]), number(value[1])
    raise ValueError("expected [x,y]")


def grid_point(value):
    """A stored point on a grid defaults an omitted x or y to zero."""
    if isinstance(value, dict):
        return number(value.get("x", 0)), number(value.get("y", 0))
    return point(value)


def bounds(grid):
    result = tuple(
        number(grid.get(name, fallback))
        for name, fallback in (("x_min", -10), ("x_max", 10), ("y_min", -10), ("y_max", 10))
    )
    xmin, xmax, ymin, ymax = result
    if not all(n.is_integer() for n in result) or xmax <= xmin or ymax <= ymin:
        raise ValueError("grid bounds need increasing integer ranges")
    return tuple(map(int, result))


def ticks(low, high, max_intervals):
    width = (high - low) / max(1, max_intervals)
    unit = 10 ** max(0, math.floor(math.log10(width)))
    step = next(mult * unit for mult in (1, 2, 5, 10) if mult * unit >= width)
    return range(math.ceil(low / step) * step, high + 1, step)


def function_spec(spec):
    if not isinstance(spec, dict):
        raise ValueError("expected a function object")
    family = spec.get("family")
    fields = {
        "linear": ("m", "b"),
        "quadratic": ("a", "h", "k"),
        "absolute": ("a", "h", "k"),
        "exponential": ("a", "base", "h", "k"),
        "square_root": ("a", "h", "k"),
    }
    if family not in fields:
        raise ValueError("use a supported numeric function family")
    params = {key: number(spec.get(key)) for key in fields[family]}
    if params.get("a") == 0:
        raise ValueError("a non-linear family needs a nonzero scale")
    if family == "exponential" and (params["base"] <= 0 or params["base"] == 1):
        raise ValueError("exponential base must be positive and different from 1")
    relation = spec.get("relation", "=")
    if relation not in ("=", ">", "<", ">=", "<="):
        raise ValueError("unknown inequality relation")
    features = sequence(spec.get("features", []), 5)
    for feature in features:
        if feature not in ("vertex", "axis", "x_intercepts", "y_intercept", "endpoint"):
            raise ValueError("unknown graph feature")
        if feature in ("vertex", "axis") and family not in ("quadratic", "absolute"):
            raise ValueError("this family has no vertex or axis of symmetry")
        if feature == "endpoint" and family != "square_root":
            raise ValueError("endpoint applies to square roots")
    domain = None
    if "domain" in spec:
        domain = point(spec["domain"])
        if not isinstance(spec["domain"], list) or domain[0] >= domain[1]:
            raise ValueError("domain must be an increasing [minimum x, maximum x] interval")
    return family, params, relation, features, domain


def value_at(family, p, x):
    if family == "linear":
        return p["m"] * x + p["b"]
    dx = x - p["h"]
    if family == "quadratic":
        y = dx**2
    elif family == "absolute":
        y = abs(dx)
    elif family == "exponential":
        # Once beyond exp(100), even the visible viewport is many orders smaller.
        y = math.exp(min(100, dx * math.log(p["base"])))
    else:
        if dx < 0:
            return None
        y = math.sqrt(dx)
    return p["a"] * y + p["k"]


def xs_at(family, p, y):
    """Find the actual intersections with horizontal lines, including the viewport edges."""
    if family == "linear":
        return [(y - p["b"]) / p["m"]] if p["m"] else []
    level = (y - p["k"]) / p["a"]
    if family == "exponential":
        return [p["h"] + math.log(level) / math.log(p["base"])] if level > 0 else []
    if level < 0:
        return []
    if family == "square_root":
        return [p["h"] + level * level]
    distance = math.sqrt(level) if family == "quadratic" else level
    return sorted({p["h"] - distance, p["h"] + distance})


INK = "var(--t-text, #1C1917)"
PEN = "var(--t-primary, #F97316)"


def _point_label(x, y):
    def fmt(n):
        return f"{n if abs(n) > 1e-10 else 0:.4g}"

    return f"({fmt(x)}, {fmt(y)})"


def draw_function(spec, window, to_px):
    family, params, relation, features, domain = function_spec(spec)
    xmin, xmax, ymin, ymax = window
    if domain:
        xmin, xmax = max(xmin, domain[0]), min(xmax, domain[1])
    start = max(xmin, params["h"]) if family == "square_root" else xmin
    if start > xmax:
        return ""
    xs = {start + (xmax - start) * i / 160 for i in range(161)}
    xs.update((start, xmax))
    if "h" in params and start <= params["h"] <= xmax:
        xs.add(params["h"])
    for level in (0, ymin, ymax):
        xs.update(x for x in xs_at(family, params, level) if start <= x <= xmax)
    values = [(x, value_at(family, params, x)) for x in sorted(xs)]
    above = relation.startswith(">")
    # Clip in data space; interpolating an edge is unnecessary because the
    # exact domain roots at ymin/ymax were inserted in the sorted sample.
    lines, run = [], []
    shade = []
    for x, y in values:
        clipped = min(ymax, max(ymin, y))
        sx, sy = to_px(x, clipped)
        pos = f"{sx:.2f},{sy:.2f}"
        shade.append(pos)
        if ymin - 1e-7 <= y <= ymax + 1e-7:
            run.append(pos)
        elif run:
            lines.append(run)
            run = []
    if run:
        lines.append(run)
    svg = []
    if relation != "=":
        top = ymax if above else ymin
        right, sy = to_px(xmax, top)
        left, _ = to_px(start, top)
        contour = " ".join([*shade, f"{right:.2f},{sy:.2f}", f"{left:.2f},{sy:.2f}"])
        svg.append(f'<polygon points="{contour}" fill="{PEN}" fill-opacity=".16" stroke="none"/>')
    dashed = ' stroke-dasharray="5 3"' if relation in (">", "<") else ""
    for run in lines:
        if len(run) >= 2:
            svg.append(
                f'<polyline points="{" ".join(run)}" fill="none" stroke="{PEN}" stroke-width="2.1"{dashed}/>'
            )
    if "axis" in features and xmin <= params["h"] <= xmax:
        sx, top = to_px(params["h"], ymax)
        _, bottom = to_px(params["h"], ymin)
        svg.append(
            f'<line x1="{sx:.2f}" x2="{sx:.2f}" y1="{top:.2f}" y2="{bottom:.2f}" '
            f'stroke="{INK}" stroke-width="1" stroke-dasharray="4 3"/>'
        )
    marks = []
    if "vertex" in features or "endpoint" in features:
        marks.append((params["h"], params["k"]))
    if "x_intercepts" in features:
        marks.extend((x, 0) for x in xs_at(family, params, 0))
    if "y_intercept" in features and (y := value_at(family, params, 0)) is not None:
        marks.append((0, y))
    for x, y in dict.fromkeys(marks):
        if xmin <= x <= xmax and ymin <= y <= ymax:
            sx, sy = to_px(x, y)
            right_side = x > xmin + 0.72 * (xmax - xmin)
            dx, anchor = (-5, "end") if right_side else (5, "start")
            dy = 13 if y > ymin + 0.88 * (ymax - ymin) else -6
            svg.append(
                f'<circle cx="{sx:.2f}" cy="{sy:.2f}" r="3" fill="{PEN}"/>'
                f'<text x="{sx + dx:.2f}" y="{sy + dy:.2f}" text-anchor="{anchor}" font-size="11" '
                f'fill="{INK}">{_point_label(x, y)}</text>'
            )
    return "".join(svg)
