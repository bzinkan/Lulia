"""Grade 1 Science SVG helpers — light & sound, sky patterns, seasons, traits, biomimicry.
Builds on sci_visuals (import shared icons from there)."""
from sci_visuals import _svg, INK, CORAL, SAGE, TEAL, MUSTARD, SKY, PAPER, BROWN

NIGHT = "#2A3245"


def moon(phase="full"):
    if phase == "full":
        b = (f'<circle cx="32" cy="32" r="16" fill="#E8E3D2" stroke="{INK}" stroke-width="2"/>'
             f'<circle cx="26" cy="28" r="3" fill="#cfc9b8"/><circle cx="38" cy="38" r="4" fill="#cfc9b8"/><circle cx="36" cy="24" r="2" fill="#cfc9b8"/>')
    else:
        b = (f'<path d="M40,16 a16,16 0 1 0 0,32 a12,16 0 1 1 0,-32 Z" fill="#E8E3D2" stroke="{INK}" stroke-width="2"/>')
    return _svg(64, 64, b, f"{phase} moon")


def star(x=32, y=32, s=10):
    pts = []
    import math
    for i in range(10):
        r = s if i % 2 == 0 else s * .45
        a = math.pi / 2 + i * math.pi / 5
        pts.append(f"{x + r * math.cos(a):.1f},{y - r * math.sin(a):.1f}")
    return _svg(64, 64, f'<polygon points="{" ".join(pts)}" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.6"/>', "star")


def night_sky():
    b = (f'<rect x="0" y="0" width="84" height="64" rx="8" fill="{NIGHT}"/>'
         f'<path d="M58,12 a13,13 0 1 0 0,26 a10,13 0 1 1 0,-26 Z" fill="#E8E3D2"/>'
         + "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#fff"/>' for x, y, r in
                   [(14, 14, 1.6), (28, 24, 1.2), (18, 40, 1.4), (38, 12, 1.2), (34, 46, 1.6), (66, 50, 1.2), (48, 32, 1.3)]))
    return _svg(84, 64, b, "night sky with moon and stars")


def sunrise():
    b = (f'<rect x="0" y="40" width="84" height="24" fill="{SAGE}"/>'
         f'<circle cx="42" cy="40" r="14" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         f'<rect x="0" y="40" width="84" height="24" fill="{SAGE}"/>'
         + "".join(f'<line x1="42" y1="24" x2="{42+dx}" y2="{18+dy}" stroke="{MUSTARD}" stroke-width="2.5" stroke-linecap="round"/>'
                   for dx, dy in [(-16, 4), (0, -4), (16, 4)])
         + f'<line x1="0" y1="40" x2="84" y2="40" stroke="{INK}" stroke-width="2"/>')
    return _svg(84, 64, b, "sun rising over the horizon")


def daylight_bar(season):
    hrs = {"summer": 58, "winter": 24, "spring": 41, "fall": 41}[season]
    b = (f'<rect x="8" y="22" width="70" height="16" rx="6" fill="#fff" stroke="{INK}" stroke-width="2"/>'
         f'<rect x="10" y="24" width="{hrs}" height="12" rx="5" fill="{MUSTARD}"/>'
         f'<text x="43" y="14" font-size="12" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">{season}</text>'
         f'<text x="43" y="52" font-size="10.5" text-anchor="middle" fill="#9c8f7c" font-family="Nunito,sans-serif">daylight</text>')
    return _svg(86, 58, b, f"{season} daylight bar")


def drum():
    b = (f'<ellipse cx="36" cy="22" rx="22" ry="8" fill="{PAPER}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M14,22 v20 a22,8 0 0 0 44,0 v-20" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="50" y1="6" x2="42" y2="18" stroke="{BROWN}" stroke-width="3" stroke-linecap="round"/><circle cx="52" cy="5" r="4" fill="{BROWN}"/>'
         f'<path d="M8,14 q-4,4 0,8 M64,14 q4,4 0,8" stroke="{TEAL}" stroke-width="2" fill="none"/>')
    return _svg(72, 56, b, "drum with mallet and vibration marks")


def rice_drum():
    d = drum()
    extra = "".join(f'<circle cx="{x}" cy="{y}" r="2" fill="{INK}"/>' for x, y in [(26, 10), (34, 6), (44, 10), (38, 13)])
    return _svg(72, 56, d[d.find(">") + 1:-6] + extra, "rice jumping on a drum")


def band_box():
    b = (f'<rect x="10" y="20" width="52" height="30" rx="4" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         f'<ellipse cx="36" cy="35" rx="16" ry="9" fill="{INK}" opacity=".25"/>'
         f'<path d="M14,35 q22,-10 44,0 M14,35 q22,10 44,0" stroke="{CORAL}" stroke-width="2.5" fill="none"/>'
         f'<path d="M30,18 q-3,-5 0,-8 M42,18 q3,-5 0,-8" stroke="{TEAL}" stroke-width="2" fill="none"/>')
    return _svg(72, 56, b, "rubber band stretched over a box, vibrating")


def flashlight(on=True):
    b = (f'<rect x="6" y="24" width="26" height="14" rx="4" fill="{TEAL}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M32,22 l10,-4 v26 l-10,-4 Z" fill="{TEAL}" stroke="{INK}" stroke-width="2"/>')
    if on:
        b += f'<polygon points="42,18 84,8 84,54 42,44" fill="{MUSTARD}" opacity=".55"/>'
    return _svg(88, 62, b, f"flashlight {'on' if on else 'off'}")


def dark_box():
    b = (f'<rect x="8" y="10" width="64" height="44" rx="5" fill="{NIGHT}" stroke="{INK}" stroke-width="2.5"/>'
         f'<text x="40" y="40" font-size="24" font-weight="bold" text-anchor="middle" fill="#5d6880" font-family="Nunito,sans-serif">?</text>')
    return _svg(80, 64, b, "dark box, object hidden")


def beam_path(kind):
    beam = f'<line x1="6" y1="32" x2="40" y2="32" stroke="{MUSTARD}" stroke-width="5" stroke-linecap="round"/>'
    if kind == "clear":
        b = (beam + f'<rect x="40" y="14" width="10" height="36" fill="{SKY}" opacity=".7" stroke="{INK}" stroke-width="2"/>'
             f'<line x1="50" y1="32" x2="84" y2="32" stroke="{MUSTARD}" stroke-width="5" stroke-linecap="round"/>')
        lab = "light passes through clear glass"
    elif kind == "blocked":
        b = (beam + f'<rect x="40" y="14" width="10" height="36" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
             f'<rect x="52" y="20" width="30" height="24" fill="{INK}" opacity=".35"/>')
        lab = "light blocked, shadow behind"
    else:  # mirror
        b = (beam + f'<rect x="40" y="14" width="6" height="36" fill="#b9c2cc" stroke="{INK}" stroke-width="2"/>'
             f'<line x1="40" y1="32" x2="14" y2="10" stroke="{MUSTARD}" stroke-width="5" stroke-linecap="round"/>')
        lab = "light bouncing off a mirror"
    return _svg(88, 64, b, lab)


def turtle():
    b = (f'<ellipse cx="36" cy="34" rx="22" ry="14" fill="{SAGE}" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M20,28 h32 M24,40 h24 M30,22 v24 M44,22 v24" stroke="{INK}" stroke-width="1.4"/>'
         f'<circle cx="62" cy="36" r="6" fill="{SAGE}" stroke="{INK}" stroke-width="2"/><circle cx="64" cy="34" r="1.2" fill="{INK}"/>'
         + "".join(f'<ellipse cx="{x}" cy="48" rx="4" ry="3" fill="{SAGE}" stroke="{INK}" stroke-width="1.5"/>' for x in (22, 50)))
    return _svg(76, 56, b, "turtle with hard shell")


def helmet():
    b = (f'<path d="M12,38 a24,22 0 0 1 48,0 Z" fill="{CORAL}" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M12,38 h48" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M22,16 q14,-8 28,0" stroke="#fff" stroke-width="3" fill="none"/>'
         f'<path d="M16,40 q2,8 8,10 M56,40 q-2,8 -8,10" stroke="{INK}" stroke-width="2" fill="none"/>')
    return _svg(72, 56, b, "bike helmet")


def thorn_branch():
    b = (f'<path d="M8,46 q28,-20 58,-30" stroke="{SAGE}" stroke-width="4" fill="none"/>'
         + "".join(f'<path d="M{x},{y} l6,-8 M{x},{y} l-2,-10" stroke="{SAGE}" stroke-width="2.5"/>' for x, y in [(22, 38), (38, 30), (54, 22)]))
    return _svg(72, 52, b, "thorny branch")


def burr():
    import math
    hooks = "".join(
        f'<path d="M{32+14*math.cos(a):.0f},{30+14*math.sin(a):.0f} q{6*math.cos(a)+3*math.sin(a):.0f},{6*math.sin(a)-3*math.cos(a):.0f} {9*math.cos(a)-2*math.sin(a):.0f},{9*math.sin(a)+2*math.cos(a):.0f}" stroke="{BROWN}" stroke-width="2" fill="none"/>'
        for a in [i * math.pi / 5 for i in range(10)])
    b = f'<circle cx="32" cy="30" r="13" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>' + hooks
    return _svg(64, 60, b, "burr with tiny hooks")


def flipper():
    b = (f'<path d="M14,16 h16 v10 q22,2 30,16 q-26,10 -46,-2 Z" fill="{TEAL}" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M30,30 q14,2 22,10 M26,34 q12,3 18,9" stroke="{INK}" stroke-width="1.5" fill="none"/>')
    return _svg(72, 52, b, "swim flipper")


def dog_pair():
    big = (f'<ellipse cx="34" cy="36" rx="18" ry="11" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
           f'<circle cx="17" cy="27" r="9" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
           f'<path d="M10,20 l-2,9 6,-2 Z" fill="{INK}"/><circle cx="14" cy="26" r="1.6" fill="{INK}"/>'
           f'<path d="M50,32 q7,-5 5,-12" fill="none" stroke="{BROWN}" stroke-width="3.5" stroke-linecap="round"/>'
           + "".join(f'<line x1="{x}" y1="45" x2="{x}" y2="54" stroke="{INK}" stroke-width="2.5"/>' for x in (24, 32, 40, 46)))
    pup = (f'<g transform="translate(56,28) scale(.55)">'
           f'<ellipse cx="34" cy="36" rx="18" ry="11" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
           f'<circle cx="17" cy="27" r="9" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
           f'<path d="M10,20 l-2,9 6,-2 Z" fill="{INK}"/><circle cx="14" cy="26" r="1.6" fill="{INK}"/>'
           f'<circle cx="38" cy="33" r="5" fill="{PAPER}"/>'
           + "".join(f'<line x1="{x}" y1="45" x2="{x}" y2="54" stroke="{INK}" stroke-width="2.5"/>' for x in (24, 32, 40, 46))
           + '</g>')
    return _svg(100, 62, big + pup, "mother dog and her puppy with a white spot")


def chick_call():
    b = (f'<path d="M12,44 q20,14 40,0 q-4,12 -20,12 q-16,0 -20,-12 Z" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="32" cy="36" r="9" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         f'<polygon points="38,34 46,32 39,38" fill="{CORAL}" stroke="{INK}" stroke-width="1.2"/>'
         f'<circle cx="30" cy="33" r="1.5" fill="{INK}"/>'
         f'<text x="52" y="22" font-size="16" font-weight="bold" fill="{TEAL}" font-family="Nunito,sans-serif">&#9834;&#9834;</text>')
    return _svg(76, 60, b, "chick chirping in a nest")


def string_phone():
    b = (f'<path d="M10,18 h16 l-3,22 h-10 Z" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M78,18 h16 l-3,22 h-10 Z" fill="{TEAL}" stroke="{INK}" stroke-width="2" transform="scale(-1,1) translate(-188,0)"/>'
         f'<line x1="26" y1="28" x2="78" y2="28" stroke="{INK}" stroke-width="1.8" stroke-dasharray="1 0"/>')
    return _svg(104, 50, b, "two-cup string telephone")


def bell():
    b = (f'<path d="M18,40 a18,20 0 0 1 36,0 l4,8 h-44 Z" fill="{MUSTARD}" stroke="{INK}" stroke-width="2.5"/>'
         f'<circle cx="36" cy="52" r="4" fill="{INK}"/>'
         f'<rect x="32" y="10" width="8" height="6" rx="2" fill="{INK}"/>'
         f'<path d="M10,26 q-4,6 0,12 M62,26 q4,6 0,12" stroke="{TEAL}" stroke-width="2" fill="none"/>')
    return _svg(72, 60, b, "ringing bell")


def sketch_pad():
    b = (f'<rect x="8" y="8" width="48" height="50" rx="4" fill="#fff" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M16,40 l10,-16 10,16 Z" fill="none" stroke="{TEAL}" stroke-width="2" stroke-dasharray="4 3"/>'
         f'<line x1="16" y1="48" x2="44" y2="48" stroke="{INK}" stroke-width="1.5"/>'
         f'<line x1="50" y1="56" x2="66" y2="34" stroke="{MUSTARD}" stroke-width="5" stroke-linecap="round"/>'
         f'<polygon points="66,34 70,28 68,38" fill="{CORAL}"/>')
    return _svg(76, 64, b, "sketch of a design on paper")


def shovel():
    b = (f'<line x1="34" y1="6" x2="34" y2="34" stroke="{BROWN}" stroke-width="4"/>'
         f'<rect x="28" y="2" width="12" height="6" rx="3" fill="{BROWN}"/>'
         f'<path d="M24,34 h20 v12 q0,10 -10,10 q-10,0 -10,-10 Z" fill="#b9c2cc" stroke="{INK}" stroke-width="2"/>')
    return _svg(68, 60, b, "shovel with a wide scoop")
