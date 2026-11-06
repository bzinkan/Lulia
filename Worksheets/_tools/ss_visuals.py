"""Social Studies SVG diagram helpers (3-5 band): timelines, compass rose, map grid,
T-charts, Venn diagrams, simple flow + bar diagrams. Scene art comes from the manifest."""
from sci_visuals import _svg, INK, CORAL, SAGE, TEAL, MUSTARD, SKY, PAPER, BROWN

GRAY = "#b9c2cc"


def timeline(events, blanks=()):
    """Horizontal timeline. events = list of (year, label). indexes in blanks render empty."""
    n = len(events)
    W = 60 + n * 110
    y = 70
    b = [f'<line x1="20" y1="{y}" x2="{W-20}" y2="{y}" stroke="{INK}" stroke-width="3"/>'
         f'<polygon points="{W-20},{y} {W-32},{y-6} {W-32},{y+6}" fill="{INK}"/>']
    for i, (yr, lab) in enumerate(events):
        x = 70 + i * 110
        b.append(f'<circle cx="{x}" cy="{y}" r="6" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>')
        if i in blanks:
            b.append(f'<rect x="{x-46}" y="{y-46}" width="92" height="28" rx="6" fill="#fff" stroke="{TEAL}" stroke-width="2.5" stroke-dasharray="5 4"/>')
            b.append(f'<line x1="{x}" y1="{y-18}" x2="{x}" y2="{y-6}" stroke="{GRAY}" stroke-width="1.6"/>')
        else:
            b.append(f'<rect x="{x-48}" y="{y-48}" width="96" height="30" rx="6" fill="{PAPER}" stroke="{INK}" stroke-width="2"/>')
            b.append(f'<text x="{x}" y="{y-28}" font-size="11.5" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">{lab}</text>')
            b.append(f'<line x1="{x}" y1="{y-18}" x2="{x}" y2="{y-6}" stroke="{INK}" stroke-width="1.6"/>')
        b.append(f'<text x="{x}" y="{y+22}" font-size="11" font-weight="bold" text-anchor="middle" fill="{TEAL}" font-family="Nunito,sans-serif">{yr}</text>')
    return _svg(W, 96, "".join(b), "timeline of events")


def compass_rose():
    cx, cy = 60, 60
    b = (f'<circle cx="{cx}" cy="{cy}" r="44" fill="{PAPER}" stroke="{INK}" stroke-width="2"/>'
         f'<polygon points="{cx},14 {cx-9},{cy} {cx},{cy} " fill="{CORAL}" stroke="{INK}" stroke-width="1.2"/>'
         f'<polygon points="{cx},14 {cx+9},{cy} {cx},{cy}" fill="{BROWN}" stroke="{INK}" stroke-width="1.2"/>'
         f'<polygon points="{cx},106 {cx-9},{cy} {cx},{cy}" fill="{BROWN}" stroke="{INK}" stroke-width="1.2"/>'
         f'<polygon points="{cx},106 {cx+9},{cy} {cx},{cy}" fill="{SAGE}" stroke="{INK}" stroke-width="1.2"/>'
         f'<polygon points="14,{cy} {cx},{cy-9} {cx},{cy}" fill="{TEAL}" stroke="{INK}" stroke-width="1.2"/>'
         f'<polygon points="106,{cy} {cx},{cy-9} {cx},{cy}" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.2"/>'
         f'<text x="{cx}" y="12" font-size="13" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">N</text>'
         f'<text x="{cx}" y="119" font-size="13" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">S</text>'
         f'<text x="8" y="{cy+5}" font-size="13" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">W</text>'
         f'<text x="112" y="{cy+5}" font-size="13" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">E</text>')
    return _svg(120, 124, b, "compass rose showing N S E W")


def map_grid(features=None):
    """4x4 grid map with row letters and column numbers for coordinate practice."""
    cell = 42
    ox, oy = 30, 24
    b = []
    for c in range(4):
        b.append(f'<text x="{ox+cell*c+cell//2}" y="{oy-6}" font-size="12" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">{c+1}</text>')
    for r in range(4):
        b.append(f'<text x="{ox-12}" y="{oy+cell*r+cell//2+4}" font-size="12" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">{chr(65+r)}</text>')
    for r in range(4):
        for c in range(4):
            b.append(f'<rect x="{ox+cell*c}" y="{oy+cell*r}" width="{cell}" height="{cell}" fill="{"#EAF2EC" if (r+c)%2==0 else "#F5EDE0"}" stroke="{INK}" stroke-width="1"/>')
    icons = {"school": (CORAL, "&#9650;"), "park": (SAGE, "&#9679;"), "store": (MUSTARD, "&#9632;"), "home": (TEAL, "&#9733;")}
    for (rr, cc, key) in (features or [(0, 1, "school"), (2, 3, "park"), (1, 0, "store"), (3, 2, "home")]):
        colr, sym = icons[key]
        x = ox + cc * cell + cell // 2
        y = oy + rr * cell + cell // 2 + 6
        b.append(f'<text x="{x}" y="{y}" font-size="20" text-anchor="middle" fill="{colr}" font-family="Nunito,sans-serif">{sym}</text>')
    return _svg(30 + cell * 4 + 16, 24 + cell * 4 + 12, "".join(b), "grid map with coordinates")


def tchart(title_l, title_r, rows=4):
    H = 40 + rows * 30
    b = [f'<rect x="6" y="6" width="248" height="{H-12}" rx="8" fill="#fff" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="130" y1="10" x2="130" y2="{H-10}" stroke="{INK}" stroke-width="2"/>'
         f'<rect x="6" y="6" width="248" height="30" rx="8" fill="{TEAL}"/>'
         f'<text x="68" y="26" font-size="12.5" font-weight="bold" text-anchor="middle" fill="#fff" font-family="Nunito,sans-serif">{title_l}</text>'
         f'<text x="192" y="26" font-size="12.5" font-weight="bold" text-anchor="middle" fill="#fff" font-family="Nunito,sans-serif">{title_r}</text>']
    for i in range(rows):
        yy = 44 + i * 30
        b.append(f'<line x1="14" y1="{yy+18}" x2="120" y2="{yy+18}" stroke="{GRAY}" stroke-width="1.4"/>')
        b.append(f'<line x1="140" y1="{yy+18}" x2="246" y2="{yy+18}" stroke="{GRAY}" stroke-width="1.4"/>')
    return _svg(260, H, "".join(b), f"T-chart: {title_l} vs {title_r}")


def venn(left, right):
    b = (f'<circle cx="90" cy="80" r="62" fill="{TEAL}" fill-opacity="0.18" stroke="{TEAL}" stroke-width="2.5"/>'
         f'<circle cx="170" cy="80" r="62" fill="{CORAL}" fill-opacity="0.18" stroke="{CORAL}" stroke-width="2.5"/>'
         f'<text x="55" y="26" font-size="12.5" font-weight="bold" text-anchor="middle" fill="{TEAL}" font-family="Nunito,sans-serif">{left}</text>'
         f'<text x="205" y="26" font-size="12.5" font-weight="bold" text-anchor="middle" fill="{CORAL}" font-family="Nunito,sans-serif">{right}</text>'
         f'<text x="130" y="150" font-size="11" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">both</text>')
    return _svg(260, 160, b, f"Venn diagram {left} and {right}")


def cost_benefit():
    return tchart("Benefits (+)", "Costs (&#8722;)", rows=3)


def resource_flow():
    b = (f'<rect x="8" y="40" width="62" height="34" rx="6" fill="{SAGE}" stroke="{INK}" stroke-width="2"/>'
         f'<text x="39" y="61" font-size="11" font-weight="bold" text-anchor="middle" fill="#fff" font-family="Nunito,sans-serif">resources</text>'
         f'<line x1="70" y1="57" x2="100" y2="57" stroke="{INK}" stroke-width="3"/><polygon points="106,57 96,52 96,62" fill="{INK}"/>'
         f'<rect x="106" y="40" width="62" height="34" rx="6" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         f'<text x="137" y="61" font-size="11" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">factory</text>'
         f'<line x1="168" y1="57" x2="198" y2="57" stroke="{INK}" stroke-width="3"/><polygon points="204,57 194,52 194,62" fill="{INK}"/>'
         f'<rect x="204" y="40" width="62" height="34" rx="6" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<text x="235" y="61" font-size="11" font-weight="bold" text-anchor="middle" fill="#fff" font-family="Nunito,sans-serif">goods</text>')
    return _svg(276, 100, b, "resources to factory to goods flow")


def gov_levels():
    """Three nested levels: local, state, national."""
    b = (f'<rect x="20" y="14" width="200" height="34" rx="8" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<text x="120" y="36" font-size="13" font-weight="bold" text-anchor="middle" fill="#fff" font-family="Nunito,sans-serif">National (country)</text>'
         f'<rect x="40" y="54" width="160" height="34" rx="8" fill="{TEAL}" stroke="{INK}" stroke-width="2"/>'
         f'<text x="120" y="76" font-size="13" font-weight="bold" text-anchor="middle" fill="#fff" font-family="Nunito,sans-serif">State</text>'
         f'<rect x="62" y="94" width="116" height="34" rx="8" fill="{SAGE}" stroke="{INK}" stroke-width="2"/>'
         f'<text x="120" y="116" font-size="13" font-weight="bold" text-anchor="middle" fill="#fff" font-family="Nunito,sans-serif">Local (town)</text>')
    return _svg(240, 142, b, "three levels of government")
