"""Grade 3 Science SVG diagram helpers — precision visuals that stay vector at every band:
force arrows, magnet interactions, motion patterns, life-cycle wheel, fossil strata,
data charts. Scene art comes from the image manifest (k5 band) instead."""
from sci_visuals import _svg, INK, CORAL, SAGE, TEAL, MUSTARD, SKY, PAPER, BROWN

GRAY = "#b9c2cc"


def force_box(balanced=True):
    """Crate with opposing force arrows — equal (balanced) or unequal (unbalanced)."""
    left_len = 34
    right_len = 34 if balanced else 62
    b = (f'<rect x="64" y="26" width="44" height="36" rx="4" fill="{MUSTARD}" stroke="{INK}" stroke-width="2.5"/>'
         f'<line x1="64" y1="44" x2="{64-left_len}" y2="44" stroke="{TEAL}" stroke-width="6" stroke-linecap="round"/>'
         f'<polygon points="{64-left_len-10},44 {64-left_len},38 {64-left_len},50" fill="{TEAL}"/>'
         f'<line x1="108" y1="44" x2="{108+right_len}" y2="44" stroke="{CORAL}" stroke-width="6" stroke-linecap="round"/>'
         f'<polygon points="{108+right_len+10},44 {108+right_len},38 {108+right_len},50" fill="{CORAL}"/>'
         f'<line x1="10" y1="68" x2="200" y2="68" stroke="{INK}" stroke-width="2"/>')
    if not balanced:
        b += f'<path d="M120,16 q14,-8 28,0" stroke="{CORAL}" stroke-width="2" fill="none" stroke-dasharray="4 3"/><polygon points="150,17 142,12 142,21" fill="{CORAL}"/>'
    return _svg(212, 76, b, "balanced forces" if balanced else "unbalanced forces")


def magnet_bar(x, y, flip=False):
    n, s = (CORAL, TEAL) if not flip else (TEAL, CORAL)
    return (f'<rect x="{x}" y="{y}" width="34" height="22" rx="3" fill="{n}" stroke="{INK}" stroke-width="2"/>'
            f'<rect x="{x+34}" y="{y}" width="34" height="22" rx="3" fill="{s}" stroke="{INK}" stroke-width="2"/>'
            f'<text x="{x+17}" y="{y+16}" font-size="14" font-weight="bold" fill="#fff" text-anchor="middle" font-family="Nunito,sans-serif">{"N" if not flip else "S"}</text>'
            f'<text x="{x+51}" y="{y+16}" font-size="14" font-weight="bold" fill="#fff" text-anchor="middle" font-family="Nunito,sans-serif">{"S" if not flip else "N"}</text>')


def magnet_pair(mode="attract"):
    if mode == "attract":          # S faces N
        b = magnet_bar(8, 22) + magnet_bar(120, 22)
        b += (f'<line x1="80" y1="33" x2="98" y2="33" stroke="{INK}" stroke-width="3"/><polygon points="104,33 96,28 96,38" fill="{INK}"/>'
              f'<line x1="116" y1="33" x2="112,33" stroke="{INK}" stroke-width="3"/>'
              f'<polygon points="106,33 114,28 114,38" fill="{INK}" transform="rotate(180 110 33)"/>')
        lab = "magnets pulling together"
    else:                          # S faces S
        b = magnet_bar(8, 22) + magnet_bar(120, 22, flip=True)
        b += (f'<line x1="86" y1="33" x2="70" y2="33" stroke="{INK}" stroke-width="3"/><polygon points="64,33 72,28 72,38" fill="{INK}"/>'
              f'<line x1="112" y1="33" x2="128" y2="33" stroke="{INK}" stroke-width="3"/><polygon points="134,33 126,28 126,38" fill="{INK}"/>'
              f'<path d="M92,20 l4,8 M98,18 l2,9 M104,20 l-1,8" stroke="{MUSTARD}" stroke-width="2"/>')
        lab = "magnets pushing apart"
    return _svg(200, 68, b, lab)


def pendulum():
    b = (f'<line x1="10" y1="10" x2="170" y2="10" stroke="{INK}" stroke-width="4"/>'
         f'<path d="M90,10 L40,72" stroke="{GRAY}" stroke-width="2" stroke-dasharray="4 3"/>'
         f'<circle cx="40" cy="72" r="11" fill="{GRAY}" stroke="{INK}" stroke-width="1.6" opacity=".55"/>'
         f'<path d="M90,10 L140,72" stroke="{GRAY}" stroke-width="2" stroke-dasharray="4 3"/>'
         f'<circle cx="140" cy="72" r="11" fill="{GRAY}" stroke="{INK}" stroke-width="1.6" opacity=".55"/>'
         f'<line x1="90" y1="10" x2="90" y2="84" stroke="{INK}" stroke-width="2.5"/>'
         f'<circle cx="90" cy="84" r="12" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M52,58 q38,28 76,0" stroke="{TEAL}" stroke-width="2.5" fill="none" stroke-dasharray="5 4"/>'
         f'<polygon points="132,60 126,52 122,62" fill="{TEAL}"/>')
    return _svg(184, 102, b, "swinging pendulum with repeating back and forth path")


def life_cycle_wheel(stages, blank=()):
    """4-stage cycle diagram. stages = 4 labels; indexes in `blank` render as write-in boxes."""
    import math
    cx, cy, r = 130, 96, 64
    pos = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    b = ""
    for i in range(4):
        a1 = -math.pi / 2 + i * math.pi / 2 + 0.42
        a2 = -math.pi / 2 + (i + 1) * math.pi / 2 - 0.42
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        x2, y2 = cx + r * math.cos(a2), cy + r * math.sin(a2)
        b += (f'<path d="M{x1:.0f},{y1:.0f} A{r},{r} 0 0 1 {x2:.0f},{y2:.0f}" stroke="{SAGE}" stroke-width="4" fill="none"/>'
              f'<polygon points="{x2:.0f},{y2:.0f} {x2-9*math.cos(a2-0.5):.0f},{y2-9*math.sin(a2-0.5):.0f} {x2-9*math.cos(a2+0.5):.0f},{y2-9*math.sin(a2+0.5):.0f}" fill="{SAGE}"/>')
    for i, (x, y) in enumerate(pos):
        if i in blank:
            b += (f'<rect x="{x-44}" y="{y-15}" width="88" height="30" rx="8" fill="#fff" stroke="{TEAL}" stroke-width="2.5" stroke-dasharray="5 4"/>'
                  f'<line x1="{x-32}" y1="{y+7}" x2="{x+32}" y2="{y+7}" stroke="{GRAY}" stroke-width="1.6"/>')
        else:
            b += (f'<rect x="{x-44}" y="{y-15}" width="88" height="30" rx="8" fill="{PAPER}" stroke="{INK}" stroke-width="2"/>'
                  f'<text x="{x}" y="{y+5}" font-size="13.5" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">{stages[i]}</text>')
    return _svg(260, 192, b, "life cycle diagram")


def strata_fossils():
    """Rock layers with different fossils per depth — older below, younger above."""
    layers = [("#D9CDBA", 14), ("#C9B795", 46), ("#B49B72", 78), ("#9C8157", 110)]
    b = "".join(f'<rect x="10" y="{y}" width="220" height="32" fill="{c}" stroke="{INK}" stroke-width="1.8"/>' for c, y in layers)
    # young layer: leaf imprint
    b += f'<path d="M60,30 q10,-10 20,0 q-10,10 -20,0 Z M70,25 v10" stroke="{INK}" stroke-width="1.6" fill="none"/>'
    # second: fish
    b += (f'<ellipse cx="150" cy="62" rx="16" ry="7" fill="none" stroke="{INK}" stroke-width="1.8"/>'
          f'<polygon points="166,62 176,55 176,69" fill="none" stroke="{INK}" stroke-width="1.8"/>'
          f'<circle cx="142" cy="60" r="1.4" fill="{INK}"/>')
    # third: shell spiral
    b += f'<path d="M84,94 a10,10 0 1 1 10,10 a7,7 0 1 1 -7,-7 a4,4 0 1 1 4,4" stroke="{INK}" stroke-width="1.8" fill="none"/>'
    # oldest: trilobite-ish
    b += (f'<ellipse cx="170" cy="126" rx="13" ry="9" fill="none" stroke="{INK}" stroke-width="1.8"/>'
          f'<line x1="170" y1="117" x2="170" y2="135" stroke="{INK}" stroke-width="1.4"/>'
          f'<line x1="160" y1="123" x2="180" y2="123" stroke="{INK}" stroke-width="1.2"/>'
          f'<line x1="160" y1="129" x2="180" y2="129" stroke="{INK}" stroke-width="1.2"/>')
    b += (f'<text x="244" y="34" font-size="11" font-weight="bold" fill="{TEAL}" font-family="Nunito,sans-serif">newest</text>'
          f'<text x="244" y="128" font-size="11" font-weight="bold" fill="{CORAL}" font-family="Nunito,sans-serif">oldest</text>'
          f'<line x1="240" y1="40" x2="240" y2="116" stroke="{INK}" stroke-width="1.6"/><polygon points="240,122 235,112 245,112" fill="{INK}"/>')
    return _svg(300, 152, b, "rock layers with fossils, oldest at the bottom")


def trait_bars(values, labels, unit=""):
    """Simple bar chart for trait variation data (e.g., plant heights)."""
    w, h, base = 240, 130, 104
    maxv = max(values)
    bw = (w - 50) // len(values)
    b = (f'<line x1="36" y1="10" x2="36" y2="{base}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="36" y1="{base}" x2="{w-6}" y2="{base}" stroke="{INK}" stroke-width="2"/>')
    for i, (v, lab) in enumerate(zip(values, labels)):
        bh = int((base - 18) * v / maxv)
        x = 44 + i * bw
        b += (f'<rect x="{x}" y="{base-bh}" width="{bw-12}" height="{bh}" rx="3" fill="{TEAL}" stroke="{INK}" stroke-width="1.6"/>'
              f'<text x="{x+(bw-12)//2}" y="{base-bh-5}" font-size="11" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">{v}{unit}</text>'
              f'<text x="{x+(bw-12)//2}" y="{base+14}" font-size="10.5" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">{lab}</text>')
    return _svg(w, h, b, "bar chart of measured traits")


def weather_chart(temps, months):
    """Mini seasonal temperature bar chart for weather/climate data displays."""
    return trait_bars(temps, months, unit="&#176;")


def ruler_distance():
    b = (f'<rect x="8" y="40" width="200" height="20" rx="3" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
         + "".join(f'<line x1="{8+i*20}" y1="40" x2="{8+i*20}" y2="{50 if i%5 else 56}" stroke="{INK}" stroke-width="1.4"/>' for i in range(1, 10))
         + f'<circle cx="28" cy="24" r="10" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="148" cy="24" r="10" fill="{CORAL}" stroke="{INK}" stroke-width="2" opacity=".45"/>'
         f'<path d="M40,24 q54,-14 96,0" stroke="{TEAL}" stroke-width="2.5" fill="none" stroke-dasharray="5 4"/><polygon points="140,21 132,15 130,25" fill="{TEAL}"/>')
    return _svg(216, 68, b, "ball position measured along a ruler")
