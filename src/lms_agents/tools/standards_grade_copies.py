"""Corroborate a printed objective repeated in two public grade outlines.

The picker may retain an existing leaf only after comparing the entire group.
Neither this match nor a shared heading authorizes an edition change.
"""
import re

from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_HOLDS, wording_digest

# These exact editions were checked against the corresponding outline conventions.
GRADE_EDITIONS = {
    "in-math-2023-1": ("2023", "f6d9ca7577d60ca97b972ff936fedc9f94e7a677210374bd9a7062edfe6874a1"),
    "in-math-2023-2": ("2023", "a69095e4610589b6f622b2af443aac48f13582e2c196a3e1541d683d04da0e4e"),
    "in-math-2023-3": ("2023", "b9880e1155b3ca5dc457e5607bc324c4d1dae9fc72adfde7a11632b6ce20b989"),
    "in-math-2023-4": ("2023", "dff395a623adc14304bdaa260c78a46b55eb4271e1d035817aa6e91d4def51d3"),
    "in-math-2023-5": ("2023", "5378360c90e466f0044b5df7da5f173dd91decc9177d7dc6496e1020ee2990aa"),
    "in-math-2023-6": ("2023", "cef29e9186487d2a926306c2b89f3b51a6d70f9a1592ae5a17f3c8d3f4a868cf"),
    "in-math-2023-7": ("2023", "78462aa31b24e0476fb99e0861670061d6b689e72b2a9a5fbd6af4ab65e1fb20"),
    "in-math-2023-8": ("2023", "3799fc1a2527376a2ea3a63a0ef2a977b3d667e7f24c844cf6235ae03f4220d7"),
    "in-math-2023-k": ("2023", "49ddc4f392dc10e63f137234a8b7ddc517f91035e025f2ceb2c6a7b8ff775396"),
    "ks-ela-vertical-2025": ("2023 (September 2025 vertical alignment)", "16f5bb9f408c6941da24e56c8852b8fc49eab004ca32faef2aef40fa7b0de868"),
    "la-ela-2016": ("2016", "04aea46a454ab5c3325f1d1fcc3b63de1b836aeb848ec1f4f458597db0066b53"),
    "oh-science-2018": ("2018", "1997adf3b9a49b770e461ee0ce2a3e07d925470824c0b686f4f3675529c6b067"),
    "tn-math-2021": ("2021", "53114fcd99543b31e9bc82e7aa0fd17c257d46eed0a12c38d650938b20c231c9"),
}
_OH = {"ESS": "Earth and Space Science", "LS": "Life Science", "PS": "Physical Science"}
_IN = {
    "NS": "Number Sense", "G": "Geometry", "M": "Measurement", "GM": "Geometry and Measurement",
    "DSP": "Data Analysis, Statistics, and Probability", "CA": "Computation and Algebraic Thinking",
    "AF": "Algebra and Functions", "DS": "Data Analysis and Statistics", "DA": "Data Analysis",
}
_LA = {
    "RI": ("Reading Standards for Informational Text", "Reading: Informational Text"),
    "RL": ("Reading Standards for Literature", "Reading: Literature"),
    "W": ("Writing Standards", "Writing"), "SL": ("Speaking and Listening Standards", "Speaking and Listening"),
}


def grade_copies(name, state, grade, subject, group):
    """Locate possible duplicates. A typed lookup must still pass the picker's tree check."""
    from src.lms_agents.tools.standards_leaf_copies import _public, _scope

    if name not in GRADE_EDITIONS or len(group) != (4 if state == "IN" else 3):
        return []
    pub = PUBLICATIONS[name]
    if ((pub.edition, pub.sha256) != GRADE_EDITIONS[name] or not pub.wording
            or (pub.state, pub.subject) != (state, subject)
            or len({str(r.get("standard_id")) for r in group}) != len(group)):
        return []
    scope = (state, subject, str(group[0].get("framework_id")))
    if any(not _public(r) or _scope(r) != scope for r in group):
        return []
    label = group[0].get("grade_level")
    if label not in {grade, "9-10", "11-12"} or any(r.get("grade_level") != label for r in group):
        return []
    expected = pub.wording.get(grade, {})
    codes = {r["code"] for r in group}
    direct = codes.intersection(expected)
    if len(direct) != 1:
        return []
    code = direct.pop()
    if (code in SOURCE_HOLDS.get(name, ()) or code not in pub.codes.get(grade, ())
            or {g for g, values in pub.codes.items() if code in values} != set(label.split("-"))):
        return []
    if state in {"TN", "LA"}:
        prefix = "CCSS.Math.Content." if state == "TN" else "CCSS.ELA-Literacy."
        if codes != {code, prefix + code}:
            return []
    elif codes != {code}:
        return []
    found = [r for r in group if r["code"] == code and wording_digest(r["description"]) == expected[code]]
    if len(found) != 2 or len({" ".join(r["description"].split()) for r in found}) != 1:
        return []
    return found


def _root(tree, title):
    return tree[-1]["description"] == title and all(r["domain"] == title for r in tree)


def _scope_title(label):
    return ("Grades " if "-" in label else "Grade ") + label


def _state_grade(state, paths, others, parents):
    """Ohio and Indiana repeat official objectives under abbreviated and expanded strands."""
    first, second = paths
    grade, code = first[0]["grade_level"], first[0]["code"]
    if not re.fullmatch(r"[K1-8]\.[A-Z]+\.\d+", code) or code.split(".")[0] != grade:
        return None
    symbol = code.split(".")[1]
    title = (_OH if state == "OH" else _IN).get(symbol)
    if not title or not all(_root(p, title) for p in paths + others):
        return None
    if state == "OH":
        # Two strand-level copies and one under a topic. Only an actual
        # leaf with exact text may be picked, even when a parent agrees.
        shapes = sorted(tuple(r["code"] for r in p[1:]) for p in paths + others)
        if shapes != [("[0]",), ("[0]",), ("[1]", symbol)]:
            return None
        leaves = [p[0] for p in paths if str(p[0]["standard_id"]) not in parents]
        return min(leaves, key=lambda r: str(r["standard_id"]), default=None)
    if ([r["code"] for r in first[1:]] != [symbol] or [r["code"] for r in second[1:]] != [f"{grade}.{symbol}", "[0]"]
            or str(first[0]["standard_id"]) not in parents or str(second[0]["standard_id"]) in parents
            or not all(len(p) == 2 and p[1]["code"] == "[0]" for p in others)):
        return None
    # The unnumbered overview in the expanded outline groups several
    # standards. The abbreviated strand carries the numbered objective with
    # its lettered parts. The picker still applies every normal heading filter.
    return first[0]


def _parallel(state, paths):
    a, b = paths
    leaf = a[0]
    label = leaf["grade_level"]
    code = leaf["code"]
    if state == "LA":
        if len(a) != 3 or len(b) != 3:
            return None
        a, b = sorted(paths, key=lambda p: p[1]["code"] != "[1]")
        bits = code.split(".")
        if len(bits) != 3 or bits[0] not in _LA or bits[1] != label or not bits[2].isdigit():
            return None
        old, new = _LA[bits[0]]
        if (a[1]["code"] == "[1]" and a[2]["code"] == b[2]["code"] == "[0]"
                and b[1]["code"] == bits[0] + "." + bits[2] and _root(a, old)
                and _root(b, new + " - " + a[1]["description"])):
            return b[0]
        return None
    if (len(a) != 3 or len(b) != 4 or a[2]["code"] != "[0]" or b[3]["code"] != "[0]"
            or b[2]["code"] != "[1]" or a[1]["description"] != b[1]["description"]
            or b[2]["description"] != a[2]["description"]
            or not _root(a, a[2]["description"]) or not _root(b, _scope_title(label))):
        return None
    if state == "TN":
        if (code.startswith(label + ".") and a[1]["code"] == b[1]["code"] == code.rsplit(".", 1)[0]):
            return b[0]
    elif (state == "KS" and a[1]["code"] == "[1]" and b[1]["code"] == "[2]"
          and code.split(".")[1:2] == [label] and code.split(".")[0] in _LA):
        return b[0]
    return None


def grade_choice(state, copies, group, by_id, parents):
    from src.lms_agents.tools.standards_leaf_copies import _path

    paths = sorted((_path(r, by_id) for r in copies), key=len)
    others = [_path(r, by_id) for r in group if r not in copies]
    if not all(paths + others):
        return None
    if state in {"IN", "OH"}:
        choice = _state_grade(state, paths, others, parents)
        if choice and state == "IN":
            from src.lms_agents.tools.standards_leaf_copies import _public, _scope
            parts = [r for r in by_id.values() if str(r.get("parent_id")) == str(choice["standard_id"])]
            suffixes = sorted((r.get("code") or "").removeprefix(choice["code"]) for r in parts)
            if (suffixes not in (["a"], [".a"], ["a", "b"])
                    or any(not _public(r) or _scope(r) != _scope(choice)
                           or r["grade_level"] != choice["grade_level"] or r["domain"] != choice["domain"]
                           or not r["code"].startswith(choice["code"]) for r in parts)):
                return None
        return choice
    if any(str(r["standard_id"]) in parents for r in copies):
        return None
    return _parallel(state, paths)
