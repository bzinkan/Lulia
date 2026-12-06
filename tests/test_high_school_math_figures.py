"""Regression examples from the high-school Algebra 1 and Geometry print packets."""

import math
import unittest
from xml.etree import ElementTree as ET

from src.lms_agents.tools import visual_renderer as vr


def svg(visual, key=False):
    doc = ET.fromstring(vr.render_visual(vr.for_answer_key(visual) if key else visual))
    node = doc.find("{*}svg")
    assert node is not None, ET.tostring(doc)
    return node


def texts(node):
    return [item.text for item in node.findall(".//{*}text")]


class MathFiguresTest(unittest.TestCase):
    def test_student_solves_system_and_only_key_plots_it(self):
        grid = {
            "type": "coordinate_grid",
            "x_min": -3,
            "x_max": 5,
            "y_min": -3,
            "y_max": 5,
            "answer_points": [{"x": 2, "y": 3, "label": "(2, 3)"}],
            "answer_lines": [{"from": [-3, -2], "to": [4, 5]}, {"from": [0, 5], "to": [5, 0]}],
        }
        student, key = svg(grid), svg(grid, key=True)
        self.assertTrue({"x", "y", "-2", "0", "2"}.issubset(texts(student)))
        self.assertNotIn("(2, 3)", texts(student))
        self.assertIn("(2, 3)", texts(key))
        self.assertEqual(len(key.findall(".//{*}line")) - len(student.findall(".//{*}line")), 2)
        self.assertNotIn("reveal", grid)

    def test_stored_reveal_never_selects_the_teacher_copy(self):
        stored = {
            "type": "coordinate_plane",
            "reveal": True,
            "answer_points": [{"x": 1, "y": 2, "label": "KEY_ONLY"}],
        }
        self.assertNotIn("KEY_ONLY", texts(svg(stored)))
        self.assertIn("KEY_ONLY", texts(svg(stored, key=True)))
        for kind in ("shape", "polygon"):
            drawing = {"type": kind, "shape": "triangle", "reveal": True}
            self.assertFalse(any("triangle" in str(t).lower() for t in texts(svg(drawing))))
            self.assertTrue(any("triangle" in str(t).lower() for t in texts(svg(drawing, key=True))))
        square = {"type": "punnett_square", "parents": ["Aa", "Aa"], "reveal": True}
        self.assertNotIn("Aa", texts(svg(square)))
        self.assertIn("Aa", texts(svg(square, key=True)))

    def test_legacy_grid_polygon_and_malformed_optional_fields(self):
        from src.lms_agents.tools.sheet_text import display_content

        old_grid = {"type": "coordinate_plane", "x_min": 0, "x_max": 6, "points": None, "lines": None}
        old_triangle = {"type": "polygon", "vertices": [[0, 0], [3, 0], [0, 4]], "angle_labels": ["90°"]}
        content = {"questions": [{"visual": old_grid}, {"visual": old_triangle}]}
        for grade in ("K", "5"):
            grid, triangle = [q["visual"] for q in display_content(content, grade)["questions"]]
            self.assertEqual(texts(svg(grid)), [])
            self.assertIn("90°", texts(svg(triangle)))
            pts = [
                tuple(map(float, s.split(",")))
                for s in svg(triangle).find("{*}polygon").get("points").split()
            ]
            self.assertGreater(pts[2][1], pts[0][1])
        secondary = display_content(content, "9")["questions"]
        self.assertIn("x", texts(svg(secondary[0]["visual"])))
        self.assertTrue(svg(secondary[1]["visual"]).findall(".//{*}polyline"))
        self.assertNotIn("show_axis_labels", old_grid)
        self.assertEqual(vr.render_visual({"type": None}), "")
        self.assertEqual(vr.off_grid({"type": "coordinate_grid", "points": 42, "lines": 42}), [])

    def test_stored_point_defaults_and_unrenderable_polygon_validation(self):
        from src.lms_agents.tools.math_figures import math_visual_issues

        grid = {"type": "coordinate_grid", "points": [{"x": 2, "label": "A"}]}
        self.assertIn("A", texts(svg(grid)))
        self.assertEqual(
            vr.render_visual(grid), vr.render_visual({**grid, "points": [{"x": 2, "y": 0, "label": "A"}]})
        )
        for vertices in ([[0, 0], [1, 1]], [[0, 0], [1, 1], [float("nan"), 2]], [[0, 0], [1, 1], [2, 2]]):
            bad = {"type": "polygon", "vertices": vertices}
            self.assertTrue(math_visual_issues({"questions": [{"visual": bad}]}))
            self.assertIn("visual-placeholder", vr.render_visual(bad))

    def test_quadratic_geometry_and_reveal(self):
        spec = {
            "family": "quadratic",
            "a": -2,
            "h": 3,
            "k": 8,
            "features": ["vertex", "x_intercepts", "axis"],
        }
        grid = {
            "type": "coordinate_grid",
            "x_min": -3,
            "x_max": 7,
            "y_min": -2,
            "y_max": 10,
            "answer_functions": [spec],
        }
        student, key = svg(grid), svg(grid, key=True)
        self.assertFalse(student.findall(".//{*}polyline"))
        self.assertTrue(key.findall(".//{*}polyline"))
        self.assertTrue({"(3, 8)", "(1, 0)", "(5, 0)"}.issubset(texts(key)))
        self.assertTrue(any(n.get("stroke-dasharray") for n in key.findall(".//{*}line")))
        w, h = (float(key.get(attr)) for attr in ("width", "height"))
        coords = [(float(n.get("cx")), float(n.get("cy"))) for n in key.findall(".//{*}circle")]
        for x, y in [(3, 8), (1, 0), (5, 0)]:
            self.assertTrue(
                any(
                    math.dist(p, (18 + (x + 3) * (w - 36) / 10, 18 + (10 - y) * (h - 36) / 12)) < 0.2
                    for p in coords
                )
            )

    def test_restricted_projectile_graph_stops_at_ground(self):
        from src.lms_agents.tools.math_figures import math_visual_issues

        spec = {"family": "quadratic", "a": -0.5, "h": 4, "k": 8}
        grid = {"type": "coordinate_grid", "answer_functions": [spec]}
        content = {"questions": [{"question_text": "Graph the ball's path for 0 ≤ x ≤ 8.", "visual": grid}]}
        self.assertTrue(math_visual_issues(content, require_geometry=True))
        from src.lms_agents.tools.math_figures import secondary_math_question

        displayed = secondary_math_question(content["questions"][0])
        self.assertEqual(displayed["visual"]["answer_functions"][0]["domain"], [0, 8])
        self.assertNotIn("domain", spec)
        spec["domain"] = [0, 8]
        self.assertFalse(math_visual_issues(content, require_geometry=True))
        key = svg(grid, key=True)
        path = key.find(".//{*}polyline")
        coords = [tuple(map(float, s.split(","))) for s in path.get("points").split()]
        side = float(key.get("width"))
        self.assertAlmostEqual(coords[0][0], side / 2, places=1)
        self.assertAlmostEqual(coords[-1][0], side / 2 + 8 * (side - 36) / 20, places=1)
        self.assertLessEqual(max(y for _, y in coords), side / 2 + 0.05)

    def test_other_families_and_inequalities(self):
        for spec in [
            {"family": "linear", "m": 1, "b": -1},
            {"family": "absolute", "a": 2, "h": 1, "k": -2},
            {"family": "exponential", "a": 1, "base": 2, "h": 0, "k": -1},
            {"family": "square_root", "a": 2, "h": 1, "k": -1},
        ]:
            with self.subTest(spec=spec):
                spec["relation"] = ">"
                node = svg({"type": "coordinate_grid", "functions": [spec]})
                self.assertTrue(node.findall(".//{*}polygon"))
                self.assertTrue(any(p.get("stroke-dasharray") for p in node.findall(".//{*}polyline")))

    def test_legacy_triangle_follows_vertices_and_keeps_measurements(self):
        v = {
            "type": "polygon",
            "vertices": [[0, 0], [4, 0], [0, 3]],
            "side_labels": ["AB", "BC", "AC"],
            "angle_labels": ["90°", "A", "C"],
        }
        node = svg(v)
        verts = [tuple(map(float, s.split(","))) for s in node.find("{*}polygon").get("points").split()]
        self.assertLess(verts[2][1], verts[0][1])
        positions = {n.text: (float(n.get("x")), float(n.get("y"))) for n in node.findall(".//{*}text")}
        self.assertTrue({"A", "B", "C", "BC"}.issubset(positions))
        self.assertLess(positions["BC"][0], verts[0][0])
        self.assertTrue({"4", "5", "3"}.issubset(texts(svg({**v, "side_labels": ["4", "5", "3"]}))))

    def test_diagram_constructions_and_marks(self):
        pair = {
            "type": "geometry_figure",
            "kind": "triangles",
            "triangles": [
                {
                    "vertices": "ABC",
                    "sides": [3, 4, 5],
                    "ticks": {"AB": 1},
                    "angles": [{"at": "B", "right": True}],
                },
                {
                    "vertices": "DEF",
                    "sides": [3, 4, 5],
                    "ticks": {"DE": 1},
                    "angles": [{"at": "E", "right": True}],
                },
            ],
        }
        node = svg(pair)
        self.assertTrue(set("ABCDEF").issubset(texts(node)))
        self.assertEqual(len(node.findall(".//{*}polygon")), 2)
        self.assertEqual(len(node.findall(".//{*}polyline")), 2)
        circle = {
            "type": "geometry_figure",
            "kind": "circle",
            "center": "O",
            "points": {"A": 0, "B": 90, "C": 180},
            "segments": ["AB", "OA", "BC"],
            "tangents": ["A"],
            "arcs": [{"from": "A", "to": "B"}],
            "angles": [{"from": "A", "at": "O", "to": "B", "label": "90°"}],
        }
        node = svg(circle)
        self.assertTrue(set("OABC").issubset(texts(node)))
        self.assertGreaterEqual(len(node.findall(".//{*}path")), 2)
        self.assertEqual(len(node.findall(".//{*}line")), 4)
        crossing = {
            "type": "geometry_figure",
            "kind": "lines",
            "points": {"A": [0, 0], "B": [4, 0], "C": [0, 3], "D": [4, 3], "E": [1, -1], "F": [3, 4]},
            "segments": ["AB", "CD", "EF"],
        }
        self.assertEqual(len(svg(crossing).findall(".//{*}line")), 3)

    def test_validation_is_specific_and_rejects_unusable_data(self):
        from src.lms_agents.tools.math_figures import math_visual_issues

        def issues(stem, visual=None):
            return math_visual_issues(
                {"questions": [{"question_number": 1, "question_text": stem, "visual": visual}]},
                require_geometry=True,
            )

        self.assertEqual(
            math_visual_issues({"questions": [{"question_text": "Prove △ABC ≅ △DEF by SAS."}]}), []
        )
        self.assertTrue(issues("Prove △ABC ≅ △DEF by SAS."))
        self.assertTrue(issues("Which arc does inscribed angle ABC intercept?"))
        self.assertTrue(
            issues("AB is a diameter of a circle, and C is another point on the circle. Find m∠ACB.")
        )
        self.assertTrue(issues("An inscribed angle intercepts an arc measuring 84°. Find the angle measure."))
        self.assertFalse(issues("Describe in words what triangle congruence means."))
        self.assertFalse(issues("Describe an arc in your own words."))
        self.assertTrue(
            issues(
                "Read the graph.",
                {"type": "coordinate_grid", "functions": [{"family": "formula", "expr": "x + 2"}]},
            )
        )
        self.assertTrue(
            issues(
                "Compare the triangles.",
                {
                    "type": "geometry_figure",
                    "kind": "triangles",
                    "triangles": [{"vertices": "ABC", "sides": [3, 1, 1]}],
                },
            )
        )
        self.assertTrue(
            issues(
                "Name a side.",
                {
                    "type": "polygon",
                    "vertices": [[0, 0], [2, 0], [0, 2]],
                    "vertex_labels": ["A", "B", "C"],
                    "side_labels": ["BC", "BC", "AC"],
                },
            )
        )
        self.assertTrue(
            issues(
                "Compare the figures.",
                {
                    "type": "geometry_figure",
                    "kind": "triangles",
                    "triangles": [{"vertices": "ABC", "sides": [3, 4, 5], "ticks": {"AB": 1, "BC": 1}}],
                },
            )
        )
        self.assertFalse(
            issues(
                "Draw it.",
                {"type": "coordinate_grid", "answer_functions": [{"family": "linear", "m": 2, "b": 0}]},
            )
        )
