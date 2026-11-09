"""Grade 2 Science SVG helpers — matter & heating/cooling, Earth's surface, water, erosion
solutions, pollinators/dispersal, habitats, design comparison."""
from sci_visuals import _svg, INK, CORAL, SAGE, TEAL, MUSTARD, SKY, PAPER, BROWN

GRAY = "#b9c2cc"


def ice_cube():
    b = (f'<rect x="14" y="18" width="34" height="30" rx="5" fill="{SKY}" stroke="{TEAL}" stroke-width="2.5"/>'
         f'<line x1="22" y1="26" x2="30" y2="34" stroke="#fff" stroke-width="2.5" stroke-linecap="round"/>'
         f'<line x1="34" y1="24" x2="40" y2="30" stroke="#fff" stroke-width="2" stroke-linecap="round"/>')
    return _svg(62, 60, b, "ice cube")


def melt_puddle():
    b = (f'<ellipse cx="34" cy="44" rx="24" ry="9" fill="{SKY}" stroke="{TEAL}" stroke-width="2.5"/>'
         f'<rect x="24" y="26" width="18" height="14" rx="4" fill="{SKY}" stroke="{TEAL}" stroke-width="2" opacity=".6"/>')
    return _svg(68, 58, b, "ice melting into a puddle")


def cake():
    b = (f'<rect x="12" y="30" width="44" height="20" rx="5" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M12,34 q11,8 22,0 q11,8 22,0 v-6 h-44 Z" fill="{PAPER}" stroke="{INK}" stroke-width="1.6"/>'
         f'<line x1="34" y1="16" x2="34" y2="26" stroke="{CORAL}" stroke-width="3"/>'
         f'<circle cx="34" cy="13" r="3.4" fill="{MUSTARD}"/>')
    return _svg(68, 58, b, "baked cake")


def fried_egg():
    b = (f'<path d="M14,34 q2,-14 18,-14 q8,-8 18,-2 q12,-2 12,12 q6,10 -6,14 q-6,8 -18,5 q-16,4 -22,-6 q-6,-4 -2,-9 Z" fill="#fff" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="36" cy="32" r="9" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.6"/>')
    return _svg(70, 58, b, "fried egg")


def sponge():
    b = (f'<rect x="10" y="22" width="46" height="24" rx="6" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         + "".join(f'<circle cx="{x}" cy="{y}" r="2.4" fill="{BROWN}" opacity=".55"/>' for x, y in
                   [(20, 30), (30, 38), (40, 28), (48, 36), (26, 42), (44, 42), (36, 32)]))
    return _svg(66, 58, b, "soft sponge")


def metal_spoon():
    b = (f'<ellipse cx="20" cy="22" rx="11" ry="14" fill="{GRAY}" stroke="{INK}" stroke-width="2"/>'
         f'<rect x="26" y="30" width="32" height="7" rx="3.5" fill="{GRAY}" stroke="{INK}" stroke-width="2" transform="rotate(28 26 30)"/>')
    return _svg(64, 62, b, "hard metal spoon")


def wood_block():
    b = (f'<rect x="14" y="20" width="38" height="28" rx="3" fill="{BROWN}" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M18,28 q15,-4 30,0 M18,38 q15,4 30,0" stroke="{INK}" stroke-width="1.3" fill="none" opacity=".5"/>')
    return _svg(66, 58, b, "wood block")


def blocks_build(kind="tower"):
    cells = []
    if kind == "tower":
        pos = [(26, 44), (26, 30), (26, 16)]
    else:  # house
        pos = [(14, 44), (32, 44), (50, 44), (23, 30), (41, 30), (32, 16)]
    for x, y in pos:
        cells.append(f'<rect x="{x}" y="{y}" width="16" height="12" rx="2" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>')
    return _svg(80, 62, "".join(cells), f"blocks built into a {kind}")


def bridge(kind="strong"):
    if kind == "strong":
        deck = f'<path d="M8,30 h72" stroke="{BROWN}" stroke-width="6"/>'
        arch = f'<path d="M14,30 q30,-22 60,0" stroke="{TEAL}" stroke-width="3.5" fill="none"/>'
    else:
        deck = f'<path d="M8,28 q36,18 72,0" stroke="{BROWN}" stroke-width="6" fill="none"/>'
        arch = ""
    piers = f'<rect x="10" y="30" width="8" height="22" fill="{GRAY}" stroke="{INK}" stroke-width="2"/><rect x="70" y="30" width="8" height="22" fill="{GRAY}" stroke="{INK}" stroke-width="2"/>'
    weight = f'<rect x="36" y="14" width="16" height="12" rx="2" fill="{INK}"/><text x="44" y="23" font-size="9" fill="#fff" text-anchor="middle" font-family="Nunito,sans-serif">10</text>'
    return _svg(88, 58, deck + arch + piers + weight, f"{kind} bridge holding a weight")


def volcano():
    b = (f'<polygon points="10,52 34,12 58,52" fill="{BROWN}" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M28,18 h12 l4,-8 q-10,-4 -20,0 Z" fill="{CORAL}" stroke="{INK}" stroke-width="1.6"/>'
         f'<path d="M30,18 q-2,14 -6,20 M38,18 q3,14 7,20" stroke="{CORAL}" stroke-width="3" fill="none"/>')
    return _svg(68, 58, b, "erupting volcano")


def quake_crack():
    b = (f'<rect x="6" y="36" width="58" height="18" fill="{SAGE}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M30,36 l6,6 -8,4 10,8" stroke="{INK}" stroke-width="3" fill="none"/>'
         f'<path d="M14,30 l-4,-6 M22,28 l-2,-8 M50,28 l4,-8" stroke="{INK}" stroke-width="2"/>')
    return _svg(70, 58, b, "ground cracked by an earthquake")


def canyon():
    b = (f'<path d="M6,16 h22 l8,18 v20 h-30 Z" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M64,16 h-22 l-8,18 v20 h30 Z" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M34,54 q1,-12 0,-20" stroke="{TEAL}" stroke-width="4"/>')
    return _svg(70, 60, b, "deep canyon carved by a river")


def map_area():
    b = (f'<rect x="6" y="6" width="76" height="54" rx="6" fill="{SAGE}" stroke="{INK}" stroke-width="2.5"/>'
         f'<ellipse cx="28" cy="40" rx="14" ry="9" fill="{SKY}" stroke="{TEAL}" stroke-width="2"/>'
         f'<path d="M42,8 q4,16 22,22 q10,4 14,12" stroke="{TEAL}" stroke-width="4" fill="none"/>'
         f'<polygon points="56,18 63,8 70,18" fill="{BROWN}" stroke="{INK}" stroke-width="1.6"/>'
         f'<polygon points="64,20 71,10 78,20" fill="{BROWN}" stroke="{INK}" stroke-width="1.6"/>')
    return _svg(88, 66, b, "map model with lake, river, and mountains")


def erosion_hill(protected=True):
    hill = f'<path d="M6,52 q28,-34 60,0 Z" fill="{BROWN}" stroke="{INK}" stroke-width="2.5"/>'
    if protected:
        extra = ("".join(f'<path d="M{x},{y} v-8 M{x},{y-5} q-4,-2 -5,-6 M{x},{y-5} q4,-2 5,-6" stroke="{SAGE}" stroke-width="2.4" fill="none"/>'
                         for x, y in [(22, 46), (36, 36), (50, 46)])
                 + f'<path d="M6,52 q28,-34 60,0" stroke="{SAGE}" stroke-width="3" fill="none"/>')
    else:
        extra = (f'<path d="M30,30 q-4,10 -10,16 M40,32 q2,10 8,16" stroke="{TEAL}" stroke-width="2.5" fill="none"/>'
                 + f'<path d="M14,52 q6,4 12,2 M44,54 q6,2 10,-2" stroke="{BROWN}" stroke-width="3" fill="none"/>')
    return _svg(72, 60, hill + extra, "hill " + ("held by plant roots" if protected else "washing away in rain"))


def sandbag_wall():
    bags = "".join(f'<ellipse cx="{x}" cy="{y}" rx="10" ry="6" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
                   for x, y in [(18, 48), (38, 48), (58, 48), (28, 38), (48, 38), (38, 28)])
    wave = f'<path d="M2,52 q6,-6 12,0" stroke="{TEAL}" stroke-width="2.5" fill="none"/>'
    return _svg(74, 60, bags + wave, "sandbag wall holding back water")


def ocean():
    b = (f'<rect x="4" y="26" width="68" height="28" rx="5" fill="{TEAL}"/>'
         + "".join(f'<path d="M{x},{y} q6,-6 12,0" stroke="#fff" stroke-width="2.4" fill="none"/>' for x, y in
                   [(10, 36), (32, 32), (50, 40), (22, 46), (44, 48)]))
    return _svg(76, 60, b, "ocean waves")


def glacier():
    b = (f'<polygon points="8,50 22,18 36,38 48,14 66,50" fill="#EAF4F6" stroke="{TEAL}" stroke-width="2.5"/>'
         f'<path d="M22,18 l4,12 M48,14 l-4,14" stroke="{TEAL}" stroke-width="1.6"/>'
         f'<rect x="4" y="50" width="68" height="6" fill="{SKY}"/>')
    return _svg(76, 60, b, "glacier of solid ice")


def bee_flower():
    b = (f'<circle cx="22" cy="38" r="8" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.8"/>'
         + "".join(f'<ellipse cx="{22+13*dx}" cy="{38+13*dy}" rx="6" ry="9" fill="{CORAL}" stroke="{INK}" stroke-width="1.5" transform="rotate({a} {22+13*dx} {38+13*dy})"/>'
                   for dx, dy, a in [(0, -1, 0), (1, 0, 90), (-1, 0, 90), (.7, -.7, 45), (-.7, -.7, -45)])
         + f'<ellipse cx="52" cy="20" rx="9" ry="7" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M45,20 h14 M48,15 v10 M56,15 v10" stroke="{INK}" stroke-width="1.6"/>'
         f'<ellipse cx="48" cy="12" rx="5" ry="3.4" fill="{SKY}" stroke="{INK}" stroke-width="1.2"/>'
         f'<ellipse cx="57" cy="12" rx="5" ry="3.4" fill="{SKY}" stroke="{INK}" stroke-width="1.2"/>'
         + "".join(f'<circle cx="{x}" cy="{y}" r="1.4" fill="{MUSTARD}"/>' for x, y in [(40, 28), (34, 33), (44, 24)]))
    return _svg(70, 60, b, "bee carrying pollen to a flower")


def cactus():
    b = (f'<rect x="28" y="14" width="12" height="38" rx="6" fill="{SAGE}" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M28,30 h-8 v-10 q0,-5 4,-5 q4,0 4,5" fill="{SAGE}" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M40,36 h8 v-8 q0,-5 -4,-5 q-4,0 -4,5" fill="{SAGE}" stroke="{INK}" stroke-width="2.5"/>'
         + "".join(f'<line x1="{x}" y1="{y}" x2="{x+3}" y2="{y}" stroke="{INK}" stroke-width="1.2"/>' for x, y in [(30, 22), (36, 28), (31, 40), (37, 46)]))
    return _svg(68, 60, b, "desert cactus")


def habitat(kind):
    if kind == "forest":
        b = ("".join(f'<g transform="translate({x},{y})"><rect x="6" y="20" width="5" height="12" fill="{BROWN}"/>'
                     f'<polygon points="8.5,0 18,22 -1,22" fill="{SAGE}" stroke="{INK}" stroke-width="1.5"/></g>'
                     for x, y in [(8, 12), (32, 6), (54, 14)])
             + f'<rect x="2" y="46" width="76" height="6" fill="{SAGE}"/>')
        lab = "forest habitat"
    elif kind == "desert":
        b = (f'<rect x="2" y="44" width="76" height="10" fill="{MUSTARD}"/>'
             f'<circle cx="64" cy="14" r="8" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.6"/>'
             f'<g transform="translate(12,4) scale(.75)"><rect x="28" y="14" width="12" height="38" rx="6" fill="{SAGE}" stroke="{INK}" stroke-width="2.5"/>'
             f'<path d="M28,30 h-8 v-10 q0,-5 4,-5 q4,0 4,5" fill="{SAGE}" stroke="{INK}" stroke-width="2.5"/></g>')
        lab = "desert habitat"
    else:  # pondside
        b = (f'<ellipse cx="40" cy="44" rx="28" ry="10" fill="{SKY}" stroke="{TEAL}" stroke-width="2.4"/>'
             f'<path d="M14,32 v-14 M66,34 v-12" stroke="{SAGE}" stroke-width="3"/>'
             f'<ellipse cx="14" cy="15" rx="4" ry="6" fill="{BROWN}"/><ellipse cx="66" cy="19" rx="4" ry="6" fill="{BROWN}"/>'
             f'<circle cx="34" cy="42" r="3" fill="{SAGE}" stroke="{INK}" stroke-width="1.2"/>')
        lab = "pond habitat"
    return _svg(80, 58, b, lab)
