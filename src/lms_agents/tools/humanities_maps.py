"""Two classroom pilot maps. Locations are generalized city centers, north up."""
import os
from html import escape

MAPS = {
    "federal_capitals": {
        "title": "The first three U.S. capitals under the Constitution", "date": "1789–1800",
        "attribution": "U.S. Senate Historical Office",
        "url": "https://www.senate.gov/about/historic-buildings-spaces/meeting-places.htm",
        "description": "The seat of Congress moved southwest from New York City to Philadelphia and then Washington.",
        "legend": "Numbered dots show successive seats of Congress. Dashed lines connect them in time.",
        "features": {"nyc": ("New York City", -74.01, 40.71, "1789–1790"),
                     "philadelphia": ("Philadelphia", -75.15, 39.95, "1790–1800"),
                     "washington": ("Washington", -77.01, 38.89, "from 1800")},
    },
    "erie_canal": {
        "title": "Trade on the original Erie Canal", "date": "1825",
        "attribution": "National Park Service, Erie Canalway",
        "url": "https://www.nps.gov/erie/learn/historyculture/index.htm",
        "description": "Selected cities from west to east are Buffalo, Rochester, Syracuse, and Albany. The canal linked Lake Erie and the Hudson River.",
        "legend": "Numbered dots mark cities. The dashed line shows their order along the canal.",
        "features": {"buffalo": ("Buffalo", -78.88, 42.89, "Lake Erie"),
                     "rochester": ("Rochester", -77.61, 43.16, ""),
                     "syracuse": ("Syracuse", -76.15, 43.05, ""),
                     "albany": ("Albany", -73.76, 42.65, "Hudson River")},
    },
}


def available_maps():
    if os.environ.get("HUMANITIES_MAPS_PILOT") != "1":
        return []
    return [{"id": key, "title": val["title"], "date": val["date"]} for key, val in MAPS.items()]


def feature_issues(visual):
    item = MAPS.get(str(visual.get("map_id") or ""))
    if not item:
        return ["Choose a known historical map."]
    refs = visual.get("feature_ids")
    if not isinstance(refs, list) or not refs or any(not isinstance(key, str) or key not in item["features"] for key in refs):
        return ["Every map question must identify features shown in its map legend."]
    return []


def render(visual):
    from math import cos, radians
    item = MAPS.get(str(visual.get("map_id") or ""))
    if not item:
        return ""
    features = list(item["features"].values())
    west, east = min(p[1] for p in features), max(p[1] for p in features)
    south, north = min(p[2] for p in features), max(p[2] for p in features)
    correction = cos(radians((north + south) / 2))
    scale = min(440 / ((east - west) * correction), 145 / (north - south))
    points = [(295 + (lon - (east + west) / 2) * scale * correction,
               139 - (lat - (north + south) / 2) * scale) for _, lon, lat, _ in features]
    links = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="600" height="354" viewBox="0 0 600 354" role="img">',
             f'<title>{escape(item["title"])}</title><desc>{escape(item["description"])}</desc>',
             '<rect x="1" y="1" width="598" height="352" fill="white" stroke="#222"/>',
             f'<text x="16" y="25" font-family="sans-serif" font-size="17">{escape(item["title"])} · {item["date"]}</text>',
             '<path d="M566 83V53l-5 9m5-9 5 9" stroke="#222" fill="none"/><text x="560" y="47">N</text>',
             f'<polyline points="{links}" fill="none" stroke="#444" stroke-width="2" stroke-dasharray="5 3"/>']
    for index, ((feature_id, (name, _, _, note)), (x, y)) in enumerate(zip(item["features"].items(), points), 1):
        parts.append(f'<circle data-feature-id="{feature_id}" cx="{x:.1f}" cy="{y:.1f}" r="9" fill="white" stroke="black"/>'
                     f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" font-size="12">{index}</text>'
                     f'<text x="{x:.1f}" y="{y + 23:.1f}" text-anchor="middle" font-size="13">{escape(name)}</text>'
                     f'<text x="{x:.1f}" y="{y + 38:.1f}" text-anchor="middle" font-size="12">{escape(note)}</text>')
    parts += [f'<text x="14" y="280" font-size="13">{escape(item["legend"])}</text>',
              '<text x="14" y="304" font-size="12">Locations are approximate. Lines show connections between cities.</text>',
              f'<text x="14" y="333" font-size="12">Source: {escape(item["attribution"])}</text></svg>']
    return "".join(parts)
