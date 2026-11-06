"""Inline-SVG visual helpers for elementary Science worksheets (K-2 first).
Retro Earth palette as literal hex (SVGs must be self-contained).
Every helper returns an <svg> string sized for use inside .pchoice / .artwrap.
"""
INK = "#3A322C"; CORAL = "#D86C52"; SAGE = "#6BA08A"; TEAL = "#4E8C96"
MUSTARD = "#DAB04E"; SKY = "#CDE3EC"; PAPER = "#FFFCF6"; BROWN = "#9C6B4A"


def _svg(w, h, body, label=""):
    aria = f' role="img" aria-label="{label}"' if label else ""
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg"{aria}>{body}</svg>'


def sun(s=64):
    b = (f'<circle cx="32" cy="32" r="14" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         + "".join(f'<line x1="32" y1="32" x2="{32+24*dx}" y2="{32+24*dy}" stroke="{MUSTARD}" stroke-width="3" stroke-linecap="round" transform="translate({6*dx},{6*dy})"/>'
                   for dx, dy in [(1,0),(-1,0),(0,1),(0,-1),(.7,.7),(-.7,.7),(.7,-.7),(-.7,-.7)]))
    return _svg(64, 64, b, "sun")


def cloud(s=64):
    b = (f'<ellipse cx="32" cy="38" rx="22" ry="12" fill="#fff" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="24" cy="30" r="10" fill="#fff" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="40" cy="28" r="12" fill="#fff" stroke="{INK}" stroke-width="2"/>'
         f'<ellipse cx="32" cy="38" rx="21" ry="11" fill="#fff"/>')
    return _svg(64, 64, b, "cloud")


def rain():
    drops = "".join(f'<line x1="{x}" y1="48" x2="{x-4}" y2="60" stroke="{TEAL}" stroke-width="3" stroke-linecap="round"/>' for x in (20, 32, 44))
    return _svg(64, 70, cloud()[cloud().find(">")+1:-6] + drops, "rain cloud")


def snow():
    flakes = "".join(f'<text x="{x}" y="62" font-size="13" fill="{TEAL}">&#10052;</text>' for x in (14, 30, 46))
    return _svg(64, 72, cloud()[cloud().find(">")+1:-6] + flakes, "snow cloud")


def wind():
    b = "".join(f'<path d="M8,{y} q24,-8 40,0 q8,4 -2,8" fill="none" stroke="{TEAL}" stroke-width="3" stroke-linecap="round"/>' for y in (20, 36, 52))
    return _svg(64, 64, b, "wind")


def thermometer(level="hot"):
    fill_h = {"hot": 34, "warm": 22, "cold": 8}[level]
    col = CORAL if level != "cold" else TEAL
    b = (f'<rect x="26" y="6" width="12" height="44" rx="6" fill="#fff" stroke="{INK}" stroke-width="2"/>'
         f'<rect x="29" y="{47-fill_h}" width="6" height="{fill_h}" fill="{col}"/>'
         f'<circle cx="32" cy="54" r="9" fill="{col}" stroke="{INK}" stroke-width="2"/>'
         + "".join(f'<line x1="40" y1="{y}" x2="45" y2="{y}" stroke="{INK}" stroke-width="1.5"/>' for y in (14, 24, 34, 44)))
    return _svg(64, 68, b, f"{level} thermometer")


def ball(arrow=None, big=False):
    b = f'<circle cx="32" cy="40" r="16" fill="{CORAL}" stroke="{INK}" stroke-width="2"/><path d="M20,34 q12,-8 24,0" fill="none" stroke="{INK}" stroke-width="1.5"/>'
    if arrow:
        ln = 26 if big else 13
        wd = 6 if big else 3.5
        x2 = 52 + ln if arrow == "right" else 12 - ln
        x1 = 52 if arrow == "right" else 12
        hd = (f'<polygon points="{x2},40 {x2-8 if arrow=="right" else x2+8},34 {x2-8 if arrow=="right" else x2+8},46" fill="{TEAL}"/>')
        b += f'<line x1="{x1}" y1="40" x2="{x2}" y2="40" stroke="{TEAL}" stroke-width="{wd}" stroke-linecap="round"/>{hd}'
    w = 64 + (30 if arrow else 0)
    return _svg(w, 64, b, "ball")


def push_kid():
    b = (f'<circle cx="18" cy="16" r="7" fill="{PAPER}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="18" y1="23" x2="18" y2="44" stroke="{INK}" stroke-width="2.5"/>'
         f'<line x1="18" y1="44" x2="10" y2="60" stroke="{INK}" stroke-width="2.5"/><line x1="18" y1="44" x2="26" y2="60" stroke="{INK}" stroke-width="2.5"/>'
         f'<line x1="18" y1="30" x2="36" y2="34" stroke="{INK}" stroke-width="2.5"/>'
         f'<rect x="38" y="26" width="22" height="22" rx="3" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="64" y1="37" x2="78" y2="37" stroke="{TEAL}" stroke-width="4" stroke-linecap="round"/><polygon points="84,37 76,32 76,42" fill="{TEAL}"/>')
    return _svg(88, 66, b, "child pushing a box")


def pull_wagon():
    b = (f'<circle cx="70" cy="14" r="7" fill="{PAPER}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="70" y1="21" x2="70" y2="42" stroke="{INK}" stroke-width="2.5"/>'
         f'<line x1="70" y1="42" x2="63" y2="58" stroke="{INK}" stroke-width="2.5"/><line x1="70" y1="42" x2="77" y2="58" stroke="{INK}" stroke-width="2.5"/>'
         f'<line x1="70" y1="28" x2="52" y2="36" stroke="{INK}" stroke-width="2.5"/>'
         f'<rect x="14" y="34" width="34" height="14" rx="3" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="22" cy="52" r="6" fill="{INK}"/><circle cx="40" cy="52" r="6" fill="{INK}"/>'
         f'<line x1="48" y1="38" x2="52" y2="36" stroke="{INK}" stroke-width="2.5"/>')
    return _svg(92, 66, b, "child pulling a wagon")


def ramp(ball_at="top"):
    bx, by = (20, 16) if ball_at == "top" else (74, 50)
    b = (f'<polygon points="8,60 88,60 88,24" fill="{SAGE}" stroke="{INK}" stroke-width="2" transform="scale(-1,1) translate(-96,0)"/>'
         f'<circle cx="{bx}" cy="{by}" r="9" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>')
    return _svg(96, 70, b, "ball on a ramp")


def wall_bounce():
    b = (f'<rect x="70" y="8" width="10" height="56" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="34" cy="50" r="10" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M44,46 L66,30" fill="none" stroke="{TEAL}" stroke-width="3" stroke-dasharray="5 4"/>'
         f'<path d="M66,30 L48,14" fill="none" stroke="{TEAL}" stroke-width="3"/><polygon points="46,12 56,14 48,22" fill="{TEAL}"/>')
    return _svg(92, 70, b, "ball bouncing off a wall")


def shade_tree():
    b = (f'<rect x="40" y="38" width="9" height="24" fill="{BROWN}"/>'
         f'<circle cx="44" cy="26" r="20" fill="{SAGE}" stroke="{INK}" stroke-width="2"/>'
         f'<ellipse cx="48" cy="64" rx="30" ry="6" fill="{TEAL}" opacity=".35"/>')
    return _svg(92, 72, b, "tree with shade")


def umbrella():
    b = (f'<path d="M10,34 q24,-26 48,0 Z" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="34" y1="34" x2="34" y2="60" stroke="{INK}" stroke-width="3"/>'
         f'<path d="M34,60 q0,7 8,6" fill="none" stroke="{INK}" stroke-width="3"/>')
    return _svg(68, 72, b, "umbrella")


def plant(state="healthy"):
    if state == "healthy":
        b = (f'<path d="M32,58 V30" stroke="{SAGE}" stroke-width="3"/>'
             f'<path d="M32,42 q-14,-4 -16,-16 q14,2 16,12" fill="{SAGE}"/>'
             f'<path d="M32,36 q14,-4 16,-16 q-14,2 -16,12" fill="{SAGE}"/>'
             f'<circle cx="32" cy="26" r="7" fill="{CORAL}" stroke="{INK}" stroke-width="1.5"/>')
    else:
        b = (f'<path d="M32,58 q2,-16 -6,-24" stroke="{BROWN}" stroke-width="3" fill="none"/>'
             f'<path d="M26,34 q-10,-2 -12,-10 q10,1 12,6" fill="{MUSTARD}"/>'
             f'<circle cx="24" cy="30" r="5" fill="{BROWN}"/>')
    b += f'<path d="M18,58 h28 l-4,12 h-20 Z" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
    return _svg(64, 74, b, f"{state} plant")


def water_cup():
    b = (f'<path d="M18,14 h28 l-5,44 h-18 Z" fill="{SKY}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M21,30 h22" stroke="{TEAL}" stroke-width="2"/>')
    return _svg(64, 64, b, "cup of water")


def food_bowl():
    b = (f'<path d="M10,34 h44 a22,16 0 0 1 -44,0 Z" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         + "".join(f'<circle cx="{x}" cy="30" r="4" fill="{BROWN}"/>' for x in (22, 32, 42)))
    return _svg(64, 60, b, "bowl of food")


def air_puff():
    b = "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="none" stroke="{TEAL}" stroke-width="2.5" opacity="{o}"/>'
                for x, y, r, o in [(20, 36, 8, 1), (36, 28, 11, .8), (50, 40, 7, .6)])
    return _svg(64, 64, b, "air")


def dog():
    b = (f'<ellipse cx="36" cy="42" rx="20" ry="12" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="16" cy="32" r="10" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M8,24 l-2,10 6,-2 Z" fill="{INK}"/><circle cx="13" cy="31" r="1.8" fill="{INK}"/>'
         f'<path d="M54,38 q8,-6 6,-14" fill="none" stroke="{BROWN}" stroke-width="4" stroke-linecap="round"/>'
         + "".join(f'<line x1="{x}" y1="52" x2="{x}" y2="62" stroke="{INK}" stroke-width="3"/>' for x in (26, 34, 42, 48)))
    return _svg(68, 66, b, "dog")


def fish():
    b = (f'<ellipse cx="30" cy="32" rx="18" ry="11" fill="{TEAL}" stroke="{INK}" stroke-width="2"/>'
         f'<polygon points="46,32 60,22 60,42" fill="{TEAL}" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="22" cy="29" r="2" fill="{PAPER}"/>')
    return _svg(64, 64, b, "fish")


def kid_question():
    b = (f'<circle cx="28" cy="20" r="10" fill="{PAPER}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="28" y1="30" x2="28" y2="52" stroke="{INK}" stroke-width="2.5"/>'
         f'<line x1="28" y1="52" x2="20" y2="68" stroke="{INK}" stroke-width="2.5"/><line x1="28" y1="52" x2="36" y2="68" stroke="{INK}" stroke-width="2.5"/>'
         f'<line x1="28" y1="37" x2="14" y2="44" stroke="{INK}" stroke-width="2.5"/><line x1="28" y1="37" x2="42" y2="32" stroke="{INK}" stroke-width="2.5"/>'
         f'<text x="46" y="22" font-size="24" font-weight="bold" fill="{CORAL}" font-family="Nunito,sans-serif">?</text>')
    return _svg(70, 72, b, "child with a question")


def magnifier():
    b = (f'<circle cx="26" cy="26" r="16" fill="{SKY}" stroke="{INK}" stroke-width="3"/>'
         f'<line x1="38" y1="38" x2="54" y2="54" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>')
    return _svg(60, 60, b, "magnifying glass")


def puddle_sun():
    b = (f'<circle cx="50" cy="14" r="8" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.5"/>'
         + "".join(f'<line x1="50" y1="14" x2="{50+13*dx}" y2="{14+13*dy}" stroke="{MUSTARD}" stroke-width="2"/>' for dx, dy in [(1,0),(-1,0),(0,1),(.7,.7),(-.7,.7)])
         + f'<ellipse cx="30" cy="54" rx="22" ry="8" fill="{SKY}" stroke="{TEAL}" stroke-width="2"/>')
    return _svg(72, 68, b, "sun shining on a puddle")


def house_fan():  # shade structure idea (canopy over sandbox)
    b = (f'<rect x="12" y="44" width="48" height="14" rx="3" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="16" y1="44" x2="16" y2="24" stroke="{INK}" stroke-width="3"/><line x1="56" y1="44" x2="56" y2="24" stroke="{INK}" stroke-width="3"/>'
         f'<path d="M8,26 q28,-14 56,0 l-4,6 q-24,-12 -48,0 Z" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>')
    return _svg(72, 66, b, "canopy over a sandbox")


def nest():
    b = (f'<path d="M14,40 q18,16 36,0 q-4,14 -18,14 q-14,0 -18,-14 Z" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
         + "".join(f'<line x1="{x}" y1="{y}" x2="{x+10}" y2="{y-3}" stroke="{INK}" stroke-width="1.5"/>' for x, y in [(16,42),(30,46),(42,41)])
         + f'<circle cx="32" cy="34" r="8" fill="{TEAL}" stroke="{INK}" stroke-width="2"/>'
         f'<polygon points="40,32 48,30 41,36" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.5"/>'
         f'<circle cx="30" cy="31" r="1.6" fill="{PAPER}"/>')
    return _svg(64, 60, b, "bird in a nest")


def pond():
    b = (f'<ellipse cx="36" cy="44" rx="28" ry="13" fill="{SKY}" stroke="{TEAL}" stroke-width="2.5"/>'
         f'<path d="M14,20 v18" stroke="{SAGE}" stroke-width="3"/><ellipse cx="14" cy="17" rx="4" ry="7" fill="{BROWN}"/>'
         f'<path d="M58,24 v16" stroke="{SAGE}" stroke-width="3"/><ellipse cx="58" cy="21" rx="4" ry="7" fill="{BROWN}"/>'
         f'<path d="M26,44 q5,-5 10,0 q5,5 10,0" fill="none" stroke="{TEAL}" stroke-width="2"/>')
    return _svg(72, 62, b, "pond with cattails")


def storm():
    c = cloud()
    cb = c[c.find(">") + 1:-6]
    cb += (f'<polygon points="28,46 38,46 31,56 37,56 24,70 29,58 23,58" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.5"/>'
           f'<line x1="46" y1="48" x2="42" y2="58" stroke="{TEAL}" stroke-width="3" stroke-linecap="round"/>')
    return _svg(64, 74, cb, "storm cloud with lightning")


def tv_forecast():
    b = (f'<rect x="6" y="8" width="60" height="42" rx="5" fill="{INK}"/>'
         f'<rect x="10" y="12" width="52" height="34" rx="3" fill="{SKY}"/>'
         f'<circle cx="24" cy="24" r="7" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.5"/>'
         f'<ellipse cx="42" cy="30" rx="12" ry="7" fill="#fff" stroke="{INK}" stroke-width="1.5"/>'
         f'<line x1="30" y1="54" x2="42" y2="54" stroke="{INK}" stroke-width="3"/>'
         f'<line x1="24" y1="58" x2="48" y2="58" stroke="{INK}" stroke-width="3"/>')
    return _svg(72, 62, b, "weather forecast on TV")


def recycle_bin():
    b = (f'<path d="M14,22 h36 l-4,36 h-28 Z" fill="{SAGE}" stroke="{INK}" stroke-width="2"/>'
         f'<rect x="10" y="14" width="44" height="8" rx="3" fill="{SAGE}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M32,30 l5,8 h-10 Z M26,46 l-4,-8 9,1 Z M38,46 l9,-1 -4,8 Z" fill="{PAPER}" stroke="{INK}" stroke-width="1.4"/>')
    return _svg(64, 64, b, "recycling bin")


def litter():
    b = (f'<path d="M8,52 q28,-8 52,0" fill="none" stroke="{SAGE}" stroke-width="3"/>'
         f'<rect x="14" y="36" width="12" height="14" rx="2" fill="{CORAL}" stroke="{INK}" stroke-width="1.6" transform="rotate(-18 20 43)"/>'
         f'<path d="M36,44 q4,-8 10,-4 q6,4 0,8 q-7,3 -10,-4 Z" fill="{SKY}" stroke="{INK}" stroke-width="1.6"/>'
         f'<line x1="52" y1="38" x2="60" y2="48" stroke="{BROWN}" stroke-width="3" stroke-linecap="round"/>')
    return _svg(72, 60, b, "litter on the ground")


def faucet(state="running"):
    b = (f'<path d="M10,22 h28 v10 h-10 v8 h-8 v-8 h-10 Z" fill="#b9c2cc" stroke="{INK}" stroke-width="2"/>'
         f'<rect x="20" y="10" width="8" height="12" fill="#b9c2cc" stroke="{INK}" stroke-width="2"/>'
         f'<rect x="14" y="6" width="20" height="6" rx="3" fill="{TEAL}" stroke="{INK}" stroke-width="1.6"/>')
    if state == "running":
        b += "".join(f'<line x1="{24+dx}" y1="42" x2="{24+dx}" y2="{52+abs(dx)}" stroke="{TEAL}" stroke-width="3" stroke-linecap="round"/>' for dx in (-3, 1, 4))
    return _svg(56, 62, b, f"faucet {state}")


def burrow():
    b = (f'<path d="M6,48 h60" stroke="{SAGE}" stroke-width="3"/>'
         f'<ellipse cx="34" cy="48" rx="14" ry="7" fill="{INK}"/>'
         f'<path d="M16,44 q-6,-3 -4,-9 M52,44 q6,-3 4,-9" stroke="{BROWN}" stroke-width="3" fill="none"/>'
         f'<circle cx="34" cy="36" r="7" fill="{BROWN}" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="31" cy="34" r="1.4" fill="{PAPER}"/><path d="M28,30 l-2,-5 4,2 Z M40,30 l2,-5 -4,2 Z" fill="{BROWN}" stroke="{INK}" stroke-width="1.2"/>')
    return _svg(72, 60, b, "animal digging a burrow")


def garden_row():
    b = (f'<path d="M6,52 h64" stroke="{BROWN}" stroke-width="4"/>'
         + "".join(f'<path d="M{x},52 v-10 M{x},44 q-5,-2 -6,-8 q6,1 6,6 M{x},42 q5,-2 6,-8 q-6,1 -6,6" stroke="{SAGE}" stroke-width="2.5" fill="{SAGE}"/>' for x in (18, 38, 58)))
    return _svg(76, 60, b, "garden row of sprouts")


def weather_week(days):
    """days = list of 5 icon-key strings: sun/cloud/rain/snow/wind"""
    ICONS = {"sun": sun, "cloud": cloud, "rain": rain, "snow": snow, "wind": wind}
    cells = []
    names = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    for i, d in enumerate(days):
        x = 8 + i * 78
        cells.append(f'<rect x="{x}" y="8" width="70" height="96" rx="8" fill="#fff" stroke="{INK}" stroke-width="2"/>'
                     f'<text x="{x+35}" y="28" font-size="13" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">{names[i]}</text>'
                     f'<g transform="translate({x+3},34) scale(.95)">{ICONS[d]()}</g>')
    return _svg(8 + 5 * 78, 112, "".join(cells), "five day weather chart")
