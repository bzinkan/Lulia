"""Grade 5 Science SVG diagram helpers — particle model, balance scale (conservation of
mass), energy-flow arrows, water distribution bar, gravity arrows, fair-test setup."""
from sci_visuals import _svg, INK, CORAL, SAGE, TEAL, MUSTARD, SKY, PAPER, BROWN
GRAY="#b9c2cc"

def particles(state="solid"):
    import random
    random.seed({"solid":1,"liquid":2,"gas":3}[state])
    b=[f'<rect x="6" y="6" width="120" height="96" rx="8" fill="#fff" stroke="{INK}" stroke-width="2"/>']
    if state=="solid":
        pts=[(20+c*16,24+r*16) for r in range(5) for c in range(6)]
    elif state=="liquid":
        pts=[(18+c*17+random.randint(-3,3),34+r*16+random.randint(-3,3)) for r in range(4) for c in range(6)]
    else:
        pts=[(14+random.randint(0,104),14+random.randint(0,80)) for _ in range(16)]
    for x,y in pts:
        b.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{TEAL}" stroke="{INK}" stroke-width="1"/>')
    b.append(f'<text x="66" y="116" font-size="12" font-weight="bold" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">{state}</text>')
    return _svg(132,124,"".join(b),f"{state} particle model")

def balance_scale(equal=True):
    tilt = 0 if equal else -6
    b=(f'<line x1="70" y1="20" x2="70" y2="96" stroke="{INK}" stroke-width="3"/>'
       f'<line x1="20" y1="{30-tilt}" x2="120" y2="{30+tilt}" stroke="{INK}" stroke-width="3"/>'
       f'<rect x="6" y="{34-tilt}" width="36" height="10" rx="3" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.6"/>'
       f'<rect x="98" y="{34+tilt}" width="36" height="10" rx="3" fill="{MUSTARD}" stroke="{INK}" stroke-width="1.6"/>'
       f'<text x="24" y="{32-tilt}" font-size="11" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">before</text>'
       f'<text x="116" y="{32+tilt}" font-size="11" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">after</text>'
       f'<polygon points="60,96 80,96 70,108" fill="{INK}"/>')
    return _svg(140,116,b,"balance scale "+("equal" if equal else "unequal"))

def energy_arrows():
    b=(f'<circle cx="28" cy="30" r="15" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
       + ''.join(f'<line x1="28" y1="30" x2="{28+18*dx}" y2="{30+18*dy}" stroke="{MUSTARD}" stroke-width="2"/>' for dx,dy in [(-1,0),(0,-1),(-.7,.7)])
       + f'<text x="28" y="58" font-size="10" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">sun</text>'
       f'<line x1="44" y1="34" x2="78" y2="44" stroke="{SAGE}" stroke-width="3"/><polygon points="84,46 74,40 75,50" fill="{SAGE}"/>'
       f'<path d="M96,30 q-2,-10 8,-12 q-1,8 -8,12 M104,46 q12,-2 14,-12 q-8,1 -14,10" fill="{SAGE}" stroke="{INK}" stroke-width="1.4"/>'
       f'<text x="104" y="58" font-size="10" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">plant</text>'
       f'<line x1="120" y1="40" x2="152" y2="40" stroke="{CORAL}" stroke-width="3"/><polygon points="158,40 148,34 148,46" fill="{CORAL}"/>'
       f'<ellipse cx="178" cy="40" rx="16" ry="11" fill="{BROWN}" stroke="{INK}" stroke-width="1.6"/><circle cx="166" cy="36" r="5" fill="{BROWN}" stroke="{INK}" stroke-width="1.2"/>'
       f'<text x="178" y="62" font-size="10" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">animal</text>')
    return _svg(200,72,b,"energy flows sun to plant to animal")

def water_bar():
    b=(f'<rect x="40" y="14" width="40" height="90" fill="{TEAL}" stroke="{INK}" stroke-width="1.6"/>'
       f'<rect x="110" y="92" width="40" height="12" fill="{SKY}" stroke="{INK}" stroke-width="1.6"/>'
       f'<line x1="20" y1="104" x2="170" y2="104" stroke="{INK}" stroke-width="2"/>'
       f'<text x="60" y="118" font-size="11" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">saltwater</text>'
       f'<text x="130" y="118" font-size="11" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">freshwater</text>'
       f'<text x="60" y="10" font-size="10" text-anchor="middle" fill="{TEAL}" font-family="Nunito,sans-serif">~97%</text>'
       f'<text x="130" y="86" font-size="10" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">~3%</text>')
    return _svg(180,126,b,"bar graph saltwater vs freshwater")

def gravity_arrows():
    b=(f'<circle cx="60" cy="30" r="14" fill="{CORAL}" stroke="{INK}" stroke-width="2"/>'
       f'<circle cx="110" cy="26" r="10" fill="{MUSTARD}" stroke="{INK}" stroke-width="2"/>'
       f'<line x1="60" y1="46" x2="60" y2="74" stroke="{TEAL}" stroke-width="4"/><polygon points="60,82 54,72 66,72" fill="{TEAL}"/>'
       f'<line x1="110" y1="38" x2="110" y2="66" stroke="{TEAL}" stroke-width="4"/><polygon points="110,74 104,64 116,64" fill="{TEAL}"/>'
       f'<line x1="8" y1="92" x2="172" y2="92" stroke="{BROWN}" stroke-width="4"/>'
       f'<text x="86" y="108" font-size="11" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">gravity pulls down toward Earth</text>')
    return _svg(180,116,b,"objects pulled down by gravity")

def fair_test():
    b=(f'<rect x="10" y="20" width="70" height="70" rx="6" fill="#fff" stroke="{INK}" stroke-width="2"/>'
       f'<rect x="100" y="20" width="70" height="70" rx="6" fill="#fff" stroke="{INK}" stroke-width="2"/>'
       f'<text x="45" y="16" font-size="11" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">Test A</text>'
       f'<text x="135" y="16" font-size="11" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">Test B</text>'
       + ''.join(f'<circle cx="{45+dx}" cy="{50+dy}" r="6" fill="{SAGE}" stroke="{INK}" stroke-width="1.2"/>' for dx,dy in [(-14,-10),(10,-6),(-6,12),(14,10)])
       + f'<circle cx="135" cy="50" r="20" fill="{CORAL}" stroke="{INK}" stroke-width="1.6"/>'
       f'<text x="90" y="106" font-size="10.5" text-anchor="middle" fill="{INK}" font-family="Nunito,sans-serif">change ONE thing, keep the rest the same</text>')
    return _svg(180,116,b,"fair test: one variable changed")
