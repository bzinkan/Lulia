"""The printed math visual contract, shared by generation, revision and deterministic QA."""

import re

from src.lms_agents.tools import function_graphs as graphs
from src.lms_agents.tools.geometry_figures import render_figure


MATH_VISUAL_GUIDE = """
coordinate_grid: integer x_min,x_max,y_min,y_max, square numbered axes. Put givens in points/lines/functions;
put ONLY the solution to a graph-it-yourself task in answer_points/answer_lines/answer_functions.
A point is [x,y] or {"x":2,"y":3,"label":"P"}; a line segment is {"from":[-2,-1],"to":[3,4]}.
For two finite data series, distinguish the second segment with "style":"dashed". Identify each
solid or dashed series in the question and give both axis units. Never rely on color alone.
For projected coordinate grids include "show_axis_labels":true and "tick_size":"large" for spaced, readable numbers.
Use a function for a full line or curve: {"family":"linear","m":1,"b":2},
{"family":"quadratic","a":-2,"h":3,"k":8}, absolute (a,h,k), exponential (a,base,h,k), square_root (a,h,k).
These are mx+b, a(x-h)^2+k, a|x-h|+k, a*base^(x-h)+k and a*sqrt(x-h)+k. No expressions.
Optional features list chooses only requested vertex, axis, endpoint, x_intercepts, y_intercept;
relation ">", "<", ">=", "<=" shades the indicated side. For systems give both functions and answer_points for intersections.
For a restricted path supply domain:[minimum_x, maximum_x] on its function, e.g. [0,8] on a projectile.
Use a window containing the relevant features. For an equation students must graph, omit solution marks on the student copy.
polygon: vertices [[x,y],...] use positive y upward. vertex_labels names the corners in order; angle_labels are measures;
side_labels contain only the given edge measures or unknowns. Lettered edges derive their names from the endpoints.
geometry_figure: supply a figure on named triangle proofs and inscribed-angle/arc tasks. Use one of three kinds:
* triangles: triangles:[{"vertices":"ABC","sides":[3,4,5],"ticks":{"AB":1},"angles":[{"at":"B","right":true}]}].
  Supply one or two triangles. Sides in AB,BC,CA order determine shape; alternatively base:3 and base_angles:[60,45]
  give AB and angles A,B in degrees. Numeric construction inputs do not print. Print only givens in side_labels:{"AB":"3 cm"};
  ticks 1..3 group congruent segments and angle marks 1..3 group congruent angles. Mark only true relationships.
* circle: {"type":"geometry_figure","kind":"circle","center":"O","points":{"A":0,"B":90,"C":180},
  "segments":["AB","OA","BC"],"tangents":["A"],"arcs":[{"from":"A","to":"B"}],
  "angles":[{"from":"A","at":"B","to":"C","label":"x"}]}. Circumference points are degrees counterclockwise from the right.
  Segments join named vertices (chords/radii); arcs follow the minor arc unless major:true. Angle arms must be drawn.
* lines: {"type":"geometry_figure","kind":"lines","points":{"A":[0,0],"B":[4,0],"C":[2,-2],"D":[2,2],"E":[2,0]},
  "segments":["AB","CD"]}. Use named points on two lines and on their transversal, or on intersecting segments.
  Mark angles with from,at,to and optional label/marks/right. Use ticks and side_labels as above.
Use uppercase single letters for geometric point names. Keep shared vertices in a single lines figure.
"""

MATH_QA_GUIDE = """Check the printed diagram against every named given and the key. On coordinate grids points, lines and
functions appear on both copies; answer_points, answer_lines and answer_functions appear only on the key.
A graph-it-yourself task needs a complete key; a graph-reading task needs the givens on the student figure.
In geometry_figure only vertex names, explicitly supplied side/angle labels, and geometric marks are printed;
construction lengths/positions stay hidden. Check that the marks, positions, point order, angle arms and arc agree
with the stem and solution. In a polygon corner names, angle measures and side lengths are different things."""


def polygon_points(vertices):
    points = [graphs.point(vertex) for vertex in graphs.sequence(vertices, 32)]
    if len(points) < 3:
        raise ValueError("polygon needs at least three vertices")
    # A common corrupt model output is a triangle with all three points on a line.
    # Use cross products so a self-intersecting polygon with signed area zero can still draw.
    origin = points[0]
    edges = [(x - origin[0], y - origin[1]) for x, y in points[1:]]
    direction = next(((dx, dy) for dx, dy in edges if dx or dy), (0, 0))
    if all(direction[0] * dy == direction[1] * dx for dx, dy in edges):
        raise ValueError("polygon vertices cannot all be collinear")
    return points


def polygon_labels(v, n):
    """Read old mixed angle labels without treating a measure as a vertex name."""
    angles = list(v.get("angle_labels") or [])[:n]
    sides = list(v.get("side_labels") or [])[:n]
    supplied = v.get("vertex_labels")
    if supplied is not None:
        if not isinstance(supplied, list) or len(supplied) != n:
            raise ValueError("supply one vertex name per corner")
        names = list(supplied)
        if any(not isinstance(a, str) or not re.fullmatch("[A-Z]", a) for a in names) or len(set(names)) != n:
            raise ValueError("vertex labels must be distinct capital letters")
    else:
        names = [""] * n
        for i, a in enumerate(angles):
            if isinstance(a, str) and re.fullmatch("[A-Z]", a):
                names[i] = a
                angles[i] = ""
        # In the saved trig question, one vertex carries "90°"; the three
        # edge names and the other two vertex names uniquely recover B.
        letters = {c for a in sides if isinstance(a, str) and re.fullmatch("[A-Z]{2}", a) for c in a}
        missing = letters - set(names)
        if names.count("") == 1 and len(letters) == n and len(missing) == 1:
            names[names.index("")] = missing.pop()
    errors = []
    for i in range(n):
        a, b = names[i], names[(i + 1) % n]
        if not (a and b):
            continue
        original = sides[i] if i < len(sides) else None
        if original and not re.fullmatch("[A-Z]{2}", str(original)):
            continue
        correct = "".join(sorted((a, b)))
        if original and set(str(original)) != {a, b}:
            errors.append(f"edge {original} joins {a} and {b}; expected {correct}")
        if len(sides) <= i:
            sides.extend([""] * (i + 1 - len(sides)))
        sides[i] = correct
    return names, sides, angles, errors


_PROOF = re.compile(
    r"(?i:\b(?:prove|justify|show)\b).{0,60}?(?:△|Δ|(?i:\btriangles?)\s+)[A-Z]{3}\b", re.DOTALL
)
_CIRCLE = re.compile(
    r"(?i:\b(?:inscribed angle|central angle|intercepted arc)\b)"
    r"|(?i:\b(?:chord|tangent|arc))\s+[A-Z]{2,3}\b"
    r"|(?i:\bcircle\b).{0,180}(?:m?∠[A-Z]{3}|\b[A-Z]{2}\b)"
    r"|\b[A-Z]{2}\s+(?i:is a diameter\b)"
)
_GRAPH_TASK = re.compile(r"\bgraph\s+(?:the (?:system|function)\b|y\s*=|[fg]\(x\)\s*=)", re.IGNORECASE)


# Only an unambiguous closed numeric interval on a single graph-to-draw
# qualifies as a legacy drawing hint. Never evaluate a stem or an expression.
_INTERVAL = re.compile(
    r"(?<![\w./])(-?\d+(?:\.\d+)?)\s*(?:≤|<=)\s*x\s*(?:≤|<=)\s*(-?\d+(?:\.\d+)?)(?![\w/]|\.\d)"
)


def _stated_domain(stem, visual):
    functions = visual.get("answer_functions")
    if not isinstance(functions, list) or len(functions) != 1 or not isinstance(functions[0], dict):
        return None
    intervals = _INTERVAL.findall(stem.replace("−", "-"))
    if len(intervals) == 1 and re.search(r"\bgraph\b", stem, re.IGNORECASE):
        low, high = map(float, intervals[0])
        if -10000 <= low < high <= 10000:
            return low, high
    return None


def secondary_math_question(question):
    """Add secondary print conventions and recover a missing domain on an old key."""
    visual = question.get("visual")
    if not isinstance(visual, dict):
        return question
    kind = str(visual.get("type") or "").lower().strip()
    if kind in ("polygon", "shape") and isinstance(visual.get("vertices"), list):
        return {**question, "visual": {"cartesian": True, **visual}}
    if kind not in ("coordinate_grid", "coordinate_plane"):
        return question
    visual = {"show_axis_labels": True, **visual}
    interval = _stated_domain(str(question.get("question_text") or ""), visual)
    if interval and "domain" not in visual["answer_functions"][0]:
        function = {**visual["answer_functions"][0], "domain": list(interval)}
        visual["answer_functions"] = [function]
    return {**question, "visual": visual}


def _grid_issues(v, stem, require_key):
    window = graphs.bounds(v)
    for key in ("points", "answer_points"):
        for pt in graphs.sequence(v.get(key) or [], 64):
            x, y = graphs.grid_point(pt) if key == "points" else graphs.point(pt)
            if key == "answer_points" and not (window[0] <= x <= window[1] and window[2] <= y <= window[3]):
                raise ValueError("key point lies outside the grid")
    for key in ("lines", "answer_lines"):
        for line in graphs.sequence(v.get(key) or [], 32):
            if not isinstance(line, dict):
                raise ValueError("line needs from and to endpoints")
            if line.get("style", "solid") not in ("solid", "dashed"):
                raise ValueError("use solid or dashed for a segment style")
            for end in ("from", "to"):
                x, y = graphs.point(line.get(end))
                if key == "answer_lines" and not (
                    window[0] <= x <= window[1] and window[2] <= y <= window[3]
                ):
                    raise ValueError(
                        "key line endpoint lies outside the grid; use a function for an infinite line"
                    )
    for key in ("functions", "answer_functions"):
        for spec in graphs.sequence(v.get(key) or [], 8):
            *_, domain = graphs.function_spec(spec)
            expected = _stated_domain(stem, v) if key == "answer_functions" else None
            if expected and domain != expected and (domain or window[:2]) != expected:
                raise ValueError(f"key function needs the stated x-domain {list(expected)}")
    if (
        require_key
        and _GRAPH_TASK.search(stem)
        and not any(v.get(k) for k in ("answer_functions", "answer_lines"))
    ):
        raise ValueError("supply the graph of the equation(s) on the key")


def math_visual_issues(content_output, *, require_geometry=False):
    """Validate actual supplied figures at every grade. Infer missing figures only for a high-school math assignment."""
    issues = []
    for q in content_output.get("questions", []) or []:
        if not isinstance(q, dict):
            continue
        stem = str(q.get("question_text") or "")
        v = q.get("visual")
        v = v if isinstance(v, dict) else {}
        kind = v.get("type")
        if kind in ("geometry_figure", "coordinate_grid", "coordinate_plane") and v.get("reveal"):
            issues.append(f"Q{q.get('question_number', '?')}: remove reveal from stored student content")
        try:
            if kind in ("coordinate_grid", "coordinate_plane"):
                _grid_issues(v, stem, require_geometry)
            elif kind == "geometry_figure":
                render_figure(v)
            elif kind in ("polygon", "shape") and isinstance(v.get("vertices"), list):
                errors = polygon_labels(v, len(polygon_points(v["vertices"])))[3]
                if errors:
                    raise ValueError(", ".join(errors))
            circle_task = _CIRCLE.search(stem) and not re.search(
                r"(?i)\b(?:define|definition of|in your own words)\b", stem
            )
            if (
                require_geometry
                and (_PROOF.search(stem) or circle_task)
                and kind not in ("geometry_figure", "polygon", "shape", "file_picture", "angle")
            ):
                raise ValueError("named geometry problem needs a matching figure")
        except (ValueError, TypeError, KeyError, IndexError, OverflowError) as error:
            issues.append(f"Q{q.get('question_number', '?')}: {error}")
    return issues
