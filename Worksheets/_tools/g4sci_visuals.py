"""Grade 4 Science SVG diagram helpers — energy/speed, waves (amplitude/wavelength),
light reflection, structures, rock layers, map patterns. Precision visuals stay vector."""
from sci_visuals import _svg, INK, CORAL, SAGE, TEAL, MUSTARD, SKY, PAPER, BROWN

GRAY = "#b9c2cc"


def speed_arrows(fast=True):
    """Cart with a speed arrow — long (fast/high energy) or short (slow/low energy)."""
    ln = 70 if fast else 26
    b = (f'<rect x="20" y="36" width="46" height="24" rx="4" fill="{MUSTARD}" stroke="{INK}" stroke-width="2.5"/>'
         f'<circle cx="32" cy="62" r="7" fill="{INK}"/><circle cx="54" cy="62" r="7" fill="{INK}"/>'
         f'<line x1="70" y1="44" x2="{70+ln}" y2="44" stroke="{CORAL}" stroke-width="6" stroke-linecap="round"/>'
         f'<polygon points="{70+ln+12},44 {70+ln},37 {70+ln},51" fill="{CORAL}"/>'
         + (''.join(f'<line x1="{12-i*7}" y1="48" x2="{2-i*7}" y2="48" stroke="{GRAY}" stroke-width="2.5"/>' for i in range(3)) if fast else ''))
    return _svg(170, 76, b, ("fast cart, more energy" if fast else "slow cart, less energy"))


def wave(amplitude="big", wavelength="long"):
    """Sine-style wave to teach amplitude (height) and wavelength (spacing)."""
    amp = 26 if amplitude == "big" else 11
    wl = 60 if wavelength == "long" else 32
    mid = 50
    pts = []
    x = 8
    import math
    while x <= 228:
        y = mid - amp * math.sin((x - 8) / wl * math.pi)
        pts.append(f"{x:.0f},{y:.0f}")
        x += 4
    b = (f'<line x1="8" y1="{mid}" x2="232" y2="{mid}" stroke="{GRAY}" stroke-width="1.4" stroke-dasharray="4 4"/>'
         f'<polyline points="{" ".join(pts)}" fill="none" stroke="{TEAL}" stroke-width="3"/>')
    # amplitude marker
    b += (f'<line x1="20" y1="{mid}" x2="20" y2="{mid-amp}" stroke="{CORAL}" stroke-width="2"/>'
          f'<text x="24" y="{mid-amp//2}" font-size="10.5" fill="{CORAL}" font-family="Nunito,sans-serif" font-weight="bold">amp</text>')
    # wavelength marker between first two crests
    b += (f'<line x1="{8+wl//2}" y1="14" x2="{8+wl//2+wl}" y2="14" stroke="{MUSTARD}" stroke-width="2"/>'
          f'<text x="{8+wl}" y="11" font-size="10.5" fill="#A8801F" text-anchor="middle" font-family="Nunito,sans-serif" font-weight="bold">wavelength</text>')
    return _svg(240, 72, b, f"{amplitude} amplitude, {wavelength} wavelength wave")


def light_reflect():
    """Eye sees an object because light bounces off it into the eye."""
    b = (f'<circle cx="40" cy="20" r="11" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.6"/>'
         + ''.join(f'<line x1="40" y1="20" x2="{40+15*dx}" y2="{20+15*dy}" stroke="{MUSTARD}" stroke-width="1.6"/>' for dx,dy in [(-1,0),(0,-1),(1,-.3),(-.6,.8)])
         + f'<path d="M70,76 q12,-22 28,0 q-14,12 -28,0 Z" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="84" cy="74" r="6" fill="{PAPER}" stroke="{INK}" stroke-width="1.4"/><circle cx="84" cy="74" r="2.6" fill="{INK}"/>'
         f'<ellipse cx="180" cy="52" rx="22" ry="26" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<path d="M180,26 q6,-6 12,-2" stroke="{SAGE}" stroke-width="3" fill="none"/>'
         # light source -> apple
         f'<line x1="50" y1="26" x2="160" y2="46" stroke="{MUSTARD}" stroke-width="2.5"/>'
         f'<polygon points="160,46 150,42 152,52" fill="{MUSTARD}"/>'
         # apple -> eye (reflection)
         f'<line x1="160" y1="56" x2="98" y2="72" stroke="{TEAL}" stroke-width="2.5"/>'
         f'<polygon points="98,72 108,68 108,78" fill="{TEAL}"/>')
    return _svg(212, 96, b, "light from a source bounces off an apple into the eye")


def mirror_bounce():
    b = (f'<rect x="150" y="14" width="8" height="64" fill="{GRAY}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="20" y1="22" x2="150" y2="46" stroke="{MUSTARD}" stroke-width="4"/>'
         f'<polygon points="150,46 140,41 141,51" fill="{MUSTARD}"/>'
         f'<line x1="150" y1="46" x2="24" y2="70" stroke="{MUSTARD}" stroke-width="4"/>'
         f'<polygon points="24,70 34,65 35,75" fill="{MUSTARD}"/>'
         f'<line x1="150" y1="46" x2="150" y2="46" stroke="{INK}" stroke-width="1"/>'
         f'<line x1="150" y1="20" x2="150" y2="72" stroke="{INK}" stroke-width="1" stroke-dasharray="3 3" transform="translate(-2,0)"/>')
    return _svg(180, 92, b, "light beam reflecting off a mirror at an angle")


def energy_transfer():
    """Moving ball hits a still ball — energy transfers (Newton's-cradle idea, simple)."""
    b = (f'<line x1="6" y1="60" x2="200" y2="60" stroke="{INK}" stroke-width="2"/>'
         f'<circle cx="44" cy="48" r="14" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
         f'<line x1="60" y1="48" x2="86" y2="48" stroke="{TEAL}" stroke-width="5" stroke-linecap="round"/><polygon points="92,48 84,43 84,53" fill="{TEAL}"/>'
         f'<circle cx="120" cy="48" r="14" fill="{GRAY}" stroke="{INK}" stroke-width="2"/>'
         f'<text x="120" y="86" font-size="11" fill="{INK}" text-anchor="middle" font-family="Nunito,sans-serif">still ball</text>'
         f'<path d="M150,44 q14,-4 26,0" stroke="{MUSTARD}" stroke-width="2.5" fill="none" stroke-dasharray="4 3"/><polygon points="178,42 170,38 169,47" fill="{MUSTARD}"/>'
         f'<text x="44" y="22" font-size="11" fill="{CORAL}" text-anchor="middle" font-family="Nunito,sans-serif" font-weight="bold">moving</text>')
    return _svg(200, 92, b, "a rolling ball transfers energy to a still ball")


def rock_layers_labeled():
    layers = [("#E3D8C0", "youngest"), ("#CDBb95" .replace('b','B'), ""), ("#B89F73", ""), ("#9C8157", "oldest")]
    b = ""
    for i, (c, lab) in enumerate(layers):
        y = 12 + i * 30
        b += f'<rect x="14" y="{y}" width="210" height="28" fill="{c}" stroke="{INK}" stroke-width="1.8"/>'
        if lab:
            b += f'<text x="232" y="{y+19}" font-size="10.5" fill="{INK}" font-family="Nunito,sans-serif" font-weight="bold">{lab}</text>'
    # a fossil in each of two layers
    b += f'<ellipse cx="80" cy="56" rx="13" ry="6" fill="none" stroke="{INK}" stroke-width="1.6"/><polygon points="93,56 101,51 101,61" fill="none" stroke="{INK}" stroke-width="1.6"/>'
    b += f'<path d="M150,116 a8,8 0 1 1 8,8 a5,5 0 1 1 -5,-5" stroke="{INK}" stroke-width="1.6" fill="none"/>'
    return _svg(290, 144, b, "labeled rock layers, youngest on top")


def speed_table(rows):
    """Tiny data table: speed vs energy/effect."""
    head = '<tr><th>Speed</th><th>Energy</th></tr>'
    body = ''.join(f'<tr><td>{a}</td><td>{b}</td></tr>' for a, b in rows)
    return f'<table class="match">{head}{body}</table>'
