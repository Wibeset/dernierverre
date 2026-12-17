#!/usr/bin/env python3
"""Vintage posters, one per cocktail, drawn from data/recipes.json (standard library only).

The glass comes from `glass`, the liquid from `color`, the garnish from the French `garnish` text.
Light drinks sit on a dark ground (navy, bottle green, aubergine or ink, in recipe order); dark
drinks sit on cream.

    python3 tools/posters.py svg <dir>             framed posters, as on the website
    python3 tools/posters.py svg <dir> --bare      no frame, for full-bleed backgrounds
    python3 tools/posters.py ios <dernierverre-ios>
        writes both sets into Cocktails/Assets.xcassets (Posters/, PostersBare/) and
        Cocktails/Model/PosterArt.swift (each poster's ground colour and each cocktail's
        origin sentence from data/stories, in fr, en and es).

Note: the dark ground follows the recipe's position in recipes.json, so inserting a recipe
shifts the grounds of the light drinks after it.
"""
import json, math, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
R = json.loads((REPO / 'data/recipes.json').read_text())
BARE = False  # set by render(): no deco frame and no inset clip

INK = '#211C17'
CREAM = '#EFE3CC'
DARKS = ['#24384A', '#2F4A3A', '#3A2A3F', '#211C17']  # navy, bottle green, aubergine, ink
W, H = 300, 400
CX = 150

def lum(h):
    n = int(h[1:], 16)
    f = lambda v: (v / 255) / 12.92 if v / 255 <= 0.03928 else (((v / 255) + .055) / 1.055) ** 2.4
    return .2126 * f(n >> 16 & 255) + .7152 * f(n >> 8 & 255) + .0722 * f(n & 255)

def mix(a, b, t):
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{round(x + (y - x) * t):02X}' for x, y in zip(pa, pb))

S = f'stroke="{INK}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"'

# ---------- background: flat colour, sunburst, halftone, deco frame ----------
def background(bg, ray, dot, idx, box=None):
    """box (x, y, w, h): the canvas, when it is not the usual 300×400 (tools/export.py: other paper ratios)."""
    bx, by, bw, bh = box or (0, 0, W, H)
    rays = []
    n = 22
    ox, oy = CX, 300
    for k in range(n):
        if k % 2: continue
        a1 = math.pi + k * math.pi / n
        a2 = math.pi + (k + 1) * math.pi / n
        r = 520
        rays.append(f'M{ox} {oy}L{ox + r * math.cos(a1):.1f} {oy + r * math.sin(a1):.1f}L{ox + r * math.cos(a2):.1f} {oy + r * math.sin(a2):.1f}Z')
    pid = f'ht{idx}'
    at = lambda x, y: (f' x="{x:g}"' if x else '') + (f' y="{y:g}"' if y else '')
    clip = (f'<clipPath id="c{idx}"><rect{at(bx, by)} width="{bw:g}" height="{bh:g}"/></clipPath></defs>' if BARE
            else f'<clipPath id="c{idx}"><rect x="{bx + 14:g}" y="{by + 14:g}" width="{bw - 28:g}" height="{bh - 28:g}"/></clipPath></defs>')
    return (f'<defs><pattern id="{pid}" width="9" height="9" patternUnits="userSpaceOnUse">'
            f'<circle cx="4.5" cy="4.5" r="1.6" fill="{dot}"/></pattern>'
            f'{clip}'
            f'<rect{at(bx, by)} width="{bw:g}" height="{bh:g}" fill="{bg}"/>'
            f'<g clip-path="url(#c{idx})"><path d="{"".join(rays)}" fill="{ray}"/>'
            f'<rect x="{bx:g}" y="300" width="{bw:g}" height="{by + bh - 300:g}" fill="url(#{pid})"/>'
            f'<circle cx="{CX}" cy="300" r="118" fill="{bg}" opacity=".55"/></g>')

def frame(line, box=None):
    x, y, w, h = box or (0, 0, W, H)
    X, Y = x + w, y + h
    return (f'<rect x="{x + 10:g}" y="{y + 10:g}" width="{w - 20:g}" height="{h - 20:g}" fill="none" stroke="{line}" stroke-width="2.5"/>'
            f'<rect x="{x + 17:g}" y="{y + 17:g}" width="{w - 34:g}" height="{h - 34:g}" fill="none" stroke="{line}" stroke-width="1"/>'
            f'<path d="M{x + 10:g} {y + 40:g}L{x + 40:g} {y + 10:g}M{X - 10:g} {y + 40:g}L{X - 40:g} {y + 10:g}M{x + 10:g} {Y - 40:g}L{x + 40:g} {Y - 10:g}M{X - 10:g} {Y - 40:g}L{X - 40:g} {Y - 10:g}" stroke="{line}" stroke-width="1.5"/>')

def shadow(w=70):
    return f'<ellipse cx="{CX}" cy="352" rx="{w}" ry="9" fill="{INK}" opacity=".28"/>'

GLASS = '#F7F3EA'

# ---------- glasses: return (svg_back, svg_front, rim(x1,x2,y), liquid_top) ----------
def rocks(c, d):
    body = f'M92 212L100 344Q100 350 108 350L192 350Q200 350 200 344L208 212Z'
    liq = f'M95.5 258L100 344Q100 350 108 350L192 350Q200 350 200 344L204.5 258Z'
    ice = ''
    if d.get('bigcube'):
        ice = f'<rect x="118" y="244" width="64" height="62" rx="6" fill="#FFFFFF" opacity=".55" {S}/>'
    else:
        ice = (f'<rect x="108" y="250" width="40" height="38" rx="5" transform="rotate(-12 128 269)" fill="#FFFFFF" opacity=".5" {S}/>'
               f'<rect x="150" y="246" width="40" height="38" rx="5" transform="rotate(9 170 265)" fill="#FFFFFF" opacity=".5" {S}/>')
    foam = f'<path d="M95.5 258L204.5 258L203.6 272L96.4 272Z" fill="#FBF7EE" {S}/>' if d.get('foam') else ''
    back = f'<path d="{body}" fill="{GLASS}" opacity=".35"/>'
    front = (f'<path d="{liq}" fill="{c}"/>{ice}{foam}'
             f'<path d="{body}" fill="none" {S}/><path d="M100 330L200 330" stroke="{INK}" stroke-width="1.5" opacity=".5"/>'
             f'<path d="M108 226L112 330" stroke="#FFFFFF" stroke-width="5" opacity=".45" stroke-linecap="round"/>')
    return back, front, (92, 208, 212), 258

def highball(c, d):
    body = 'M108 118L112 344Q112 350 119 350L181 350Q188 350 188 344L192 118Z'
    liq = 'M109.2 150L112 344Q112 350 119 350L181 350Q188 350 188 344L190.8 150Z'
    ice = ''.join(f'<rect x="{x}" y="{y}" width="34" height="32" rx="4" transform="rotate({r} {x + 17} {y + 16})" fill="#FFFFFF" opacity=".45" {S}/>'
                  for x, y, r in ((116, 160, -10), (148, 196, 8), (118, 236, 5)))
    bub = ''.join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="none" stroke="#FFFFFF" stroke-width="1.6" opacity=".8"/>'
                  for x, y, r in ((170, 290, 3), (160, 312, 2.4), (176, 262, 2), (130, 300, 2.6), (140, 326, 2))) if d.get('bubbles') else ''
    foam = f'<path d="M109.2 150L190.8 150L190.3 166L109.7 166Z" fill="#FBF7EE" {S}/>' if d.get('foam') else ''
    back = f'<path d="{body}" fill="{GLASS}" opacity=".35"/>'
    front = (f'<path d="{liq}" fill="{c}"/>{ice}{bub}{foam}<path d="{body}" fill="none" {S}/>'
             f'<path d="M122 132L125 330" stroke="#FFFFFF" stroke-width="5" opacity=".45" stroke-linecap="round"/>')
    return back, front, (108, 192, 118), 150

def stem_foot(top, bottom=344):
    return (f'<path d="M146 {top}L146 {bottom - 6}Q146 {bottom} 138 {bottom}L112 {bottom + 4}Q104 {bottom + 6} 112 {bottom + 8}'
            f'L188 {bottom + 8}Q196 {bottom + 6} 188 {bottom + 4}L162 {bottom}Q154 {bottom} 154 {bottom - 6}L154 {top}Z" fill="{GLASS}" opacity=".9" {S}/>')

def coupe(c, d):
    bowl = 'M66 176Q70 252 146 254L154 254Q230 252 234 176Z'
    liq = 'M72 188Q80 246 146 248L154 248Q220 246 228 188Z'
    foam = f'<path d="M72 188L228 188Q227 198 225 204L75 204Q73 198 72 188Z" fill="#FBF7EE" {S}/>' if d.get('foam') else ''
    front = (stem_foot(252) + f'<path d="{bowl}" fill="{GLASS}" opacity=".35"/><path d="{liq}" fill="{c}"/>{foam}'
             f'<path d="{bowl}" fill="none" {S}/><path d="M86 196Q96 232 130 240" stroke="#FFFFFF" stroke-width="5" opacity=".5" fill="none" stroke-linecap="round"/>')
    return '', front, (66, 234, 176), 188

def martini(c, d):
    bowl = 'M64 160L146 248L154 248L236 160Z'
    liq = 'M78 175L146 248L154 248L222 175Z'
    front = (stem_foot(246) + f'<path d="{bowl}" fill="{GLASS}" opacity=".35"/><path d="{liq}" fill="{c}"/>'
             f'<path d="{bowl}" fill="none" {S}/><path d="M96 182L138 228" stroke="#FFFFFF" stroke-width="5" opacity=".5" stroke-linecap="round"/>')
    return '', front, (64, 236, 160), 175

def flute(c, d):
    bowl = 'M124 104L124 226Q124 262 146 264L154 264Q176 262 176 226L176 104Z'
    liq = 'M126.5 130L126.5 226Q126.5 258 146 260L154 260Q173.5 258 173.5 226L173.5 130Z'
    bub = ''.join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="none" stroke="#FFFFFF" stroke-width="1.5" opacity=".85"/>'
                  for x, y, r in ((150, 236, 2.4), (146, 210, 2), (154, 186, 2.2), (148, 162, 1.8), (152, 142, 1.6), (160, 222, 1.8)))
    front = (stem_foot(262) + f'<path d="{bowl}" fill="{GLASS}" opacity=".35"/><path d="{liq}" fill="{c}"/>{bub}'
             f'<path d="{bowl}" fill="none" {S}/><path d="M134 118L134 232" stroke="#FFFFFF" stroke-width="4" opacity=".5" stroke-linecap="round"/>')
    return '', front, (124, 176, 104), 130

def wine(c, d):
    bowl = 'M96 132Q90 250 146 262L154 262Q210 250 204 132Z'
    liq = 'M93.6 178Q94 248 146 256L154 256Q206 248 206.4 178Z'
    ice = ''.join(f'<rect x="{x}" y="{y}" width="30" height="28" rx="4" transform="rotate({r} {x + 15} {y + 14})" fill="#FFFFFF" opacity=".45" {S}/>'
                  for x, y, r in ((112, 190, -9), (148, 200, 10)))
    bub = ''.join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="none" stroke="#FFFFFF" stroke-width="1.5" opacity=".85"/>'
                  for x, y, r in ((128, 238, 2.2), (170, 234, 2), (150, 246, 1.8)))
    front = (stem_foot(260) + f'<path d="{bowl}" fill="{GLASS}" opacity=".35"/><path d="{liq}" fill="{c}"/>{ice}{bub}'
             f'<path d="{bowl}" fill="none" {S}/><path d="M106 150Q104 210 120 238" stroke="#FFFFFF" stroke-width="5" opacity=".5" fill="none" stroke-linecap="round"/>')
    return '', front, (96, 204, 132), 178

def mug(c, d):
    copper, dark, light = '#B8693A', '#8A4A26', '#E0A070'
    body = 'M98 176L104 340Q104 350 114 350L186 350Q196 350 196 340L202 176Z'
    front = (f'<path d="M200 206Q238 206 238 246Q238 292 198 292" fill="none" stroke="{INK}" stroke-width="13" stroke-linecap="round"/>'
             f'<path d="M200 206Q238 206 238 246Q238 292 198 292" fill="none" stroke="{copper}" stroke-width="7" stroke-linecap="round"/>'
             f'<path d="{body}" fill="{copper}" {S}/>'
             f'<path d="M100 198L200 198M102 312L198 312" stroke="{dark}" stroke-width="5"/>'
             f'<path d="M116 186L121 340" stroke="{light}" stroke-width="7" opacity=".8" stroke-linecap="round"/>'
             f'<path d="M98 176L202 176" {S} fill="none"/><ellipse cx="150" cy="176" rx="52" ry="7" fill="{c}" {S}/>')
    return '', front, (98, 202, 176), 176

def tiki(c, d):
    # hurricane glass: flared rim, narrow waist, round bulb, short stem
    body = 'M108 118Q114 168 126 196Q104 236 110 276Q116 308 146 312L154 312Q184 308 190 276Q196 236 174 196Q186 168 192 118Z'
    liq = 'M110.6 140Q116 170 126 196Q104 236 110 276Q116 308 146 312L154 312Q184 308 190 276Q196 236 174 196Q184 170 189.4 140Z'
    front = (stem_foot(310) + f'<path d="{body}" fill="{GLASS}" opacity=".35"/><path d="{liq}" fill="{c}"/>'
             f'<path d="{body}" fill="none" {S}/><path d="M120 150Q124 178 132 196M120 240Q116 270 126 296" stroke="#FFFFFF" stroke-width="5" opacity=".5" fill="none" stroke-linecap="round"/>')
    return '', front, (108, 192, 118), 140

def tasse(c, d):
    # glass mug for hot drinks (Irish coffee, toddy, mulled wine): handle on the right, steam when hot
    body = 'M100 196L106 340Q106 350 116 350L184 350Q194 350 194 340L200 196Z'
    liq = 'M101.6 216L106 340Q106 350 116 350L184 350Q194 350 194 340L198.4 216Z'
    handle = 'M197 226Q238 226 238 266Q238 306 192 308'
    foam = f'<path d="M101.6 216L198.4 216L197.6 238L102.4 238Z" fill="#FBF7EE" {S}/>' if d.get('foam') else ''
    steam = ''.join(f'<path d="M{x} 184c-10 -12 10 -22 0 -34s10 -22 0 -34" fill="none" stroke="{d["steam"]}" stroke-width="4" opacity=".5" stroke-linecap="round"/>'
                    for x in (128, 150, 172)) if d.get('hot') else ''
    back = f'<path d="{body}" fill="{GLASS}" opacity=".35"/>'
    front = (f'<path d="{handle}" fill="none" stroke="{INK}" stroke-width="15" stroke-linecap="round"/>'
             f'<path d="{handle}" fill="none" stroke="{GLASS}" stroke-width="8" stroke-linecap="round" opacity=".85"/>'
             f'<path d="{liq}" fill="{c}"/>{foam}<path d="{body}" fill="none" {S}/>'
             f'<path d="M114 210L119 334" stroke="#FFFFFF" stroke-width="5" opacity=".45" stroke-linecap="round"/>{steam}')
    return back, front, (100, 200, 196), 216

GLASSES = {'rocks': rocks, 'highball': highball, 'coupe': coupe, 'martini': martini, 'flute': flute, 'vin': wine, 'cuivre': mug, 'tiki': tiki, 'tasse': tasse}

# ---------- garnishes ----------
ORANGE, LEMON, LIME, GRAPEF = '#E8892B', '#F2D34A', '#8CC63F', '#F28C7A'

def wheel(x, y, r, col):
    seg = ''.join(f'<path d="M{x} {y}L{x + r * .78 * math.cos(a):.1f} {y + r * .78 * math.sin(a):.1f}" stroke="{mix(col, "#FFFFFF", .55)}" stroke-width="1.6"/>'
                  for a in [k * math.pi / 4 for k in range(8)])
    return (f'<circle cx="{x}" cy="{y}" r="{r}" fill="{col}" {S}/><circle cx="{x}" cy="{y}" r="{r * .8:.1f}" fill="{mix(col, "#FFFFFF", .25)}"/>{seg}'
            f'<circle cx="{x}" cy="{y}" r="{r * .14:.1f}" fill="{mix(col, "#FFFFFF", .55)}"/>')

def wedge(x, y, r, col):
    return (f'<path d="M{x - r} {y}A{r} {r} 0 0 0 {x + r} {y}Z" fill="{col}" {S}/>'
            f'<path d="M{x - r * .78:.1f} {y + 2}A{r * .78:.1f} {r * .78:.1f} 0 0 0 {x + r * .78:.1f} {y + 2}Z" fill="{mix(col, "#FFFFFF", .3)}"/>')

def zest(x, y, col, long=False):
    L = 70 if long else 44
    return (f'<path d="M{x} {y}c10 -8 20 6 30 -2s18 -10 {L - 30} -2" fill="none" stroke="{INK}" stroke-width="11" stroke-linecap="round"/>'
            f'<path d="M{x} {y}c10 -8 20 6 30 -2s18 -10 {L - 30} -2" fill="none" stroke="{col}" stroke-width="6" stroke-linecap="round"/>')

def cherry(x, y):
    return (f'<path d="M{x} {y - 8}Q{x + 4} {y - 30} {x + 16} {y - 38}" fill="none" stroke="{INK}" stroke-width="3"/>'
            f'<circle cx="{x}" cy="{y}" r="11" fill="#B3122E" {S}/><circle cx="{x - 4}" cy="{y - 4}" r="3" fill="#FFFFFF" opacity=".7"/>')

def mint(x, y):
    leaves = ''.join(f'<path d="M{x} {y}q{dx * .5} {-26} {dx} {-34}q{-dx * .1} {22} {-dx} {34}Z" fill="#3E8E4A" {S}/>' for dx in (-22, -6, 12, 26))
    return f'<path d="M{x} {y + 10}L{x} {y - 10}" stroke="{INK}" stroke-width="3"/>' + leaves

def celery(x, y):
    return (f'<path d="M{x} {y + 120}L{x + 26} {y - 40}" stroke="{INK}" stroke-width="15" stroke-linecap="round"/>'
            f'<path d="M{x} {y + 120}L{x + 26} {y - 40}" stroke="#9CCB5B" stroke-width="9" stroke-linecap="round"/>'
            + ''.join(f'<path d="M{x + 26} {y - 40}q{dx} {-24} {dx * 1.6} {-30}" fill="none" stroke="{INK}" stroke-width="3"/>'
                      f'<ellipse cx="{x + 26 + dx * 1.6}" cy="{y - 72}" rx="9" ry="6" fill="#5FA046" {S}/>' for dx in (-12, 2, 14)))

def pick(x, y, fruit):
    return f'<path d="M{x - 40} {y + 40}L{x + 26} {y - 26}" stroke="{INK}" stroke-width="3"/>' + fruit

def olive(x, y):
    return f'<ellipse cx="{x}" cy="{y}" rx="12" ry="9" fill="#7A8F3A" {S}/><circle cx="{x + 5}" cy="{y}" r="3" fill="#C0392B"/>'

def beans(x, y):
    return ''.join(f'<ellipse cx="{x + dx}" cy="{y}" rx="7" ry="5" fill="#3A2416" {S}/><path d="M{x + dx - 5} {y}L{x + dx + 5} {y}" stroke="#7A5A40" stroke-width="1.5"/>'
                   for dx in (-16, 0, 16))

def raspberries(x, y):
    return ''.join(f'<circle cx="{x + dx}" cy="{y + dy}" r="8" fill="#C2185B" {S}/><circle cx="{x + dx - 2}" cy="{y + dy - 2}" r="2" fill="#F48FB1"/>'
                   for dx, dy in ((-10, 0), (8, -4)))

def pineapple(x, y):
    return (f'<path d="M{x - 22} {y}L{x + 22} {y}L{x} {y + 28}Z" fill="#F4C430" {S}/>'
            + ''.join(f'<path d="M{x} {y}q{dx} -22 {dx * 1.4} -34" fill="none" stroke="{INK}" stroke-width="7" stroke-linecap="round"/>'
                      f'<path d="M{x} {y}q{dx} -22 {dx * 1.4} -34" fill="none" stroke="#4E9A3A" stroke-width="3.5" stroke-linecap="round"/>' for dx in (-10, 0, 10)))

def passion(x, y):
    return (f'<circle cx="{x}" cy="{y}" r="17" fill="#5B2A5E" {S}/><circle cx="{x}" cy="{y}" r="12.5" fill="#F2B632"/>'
            + ''.join(f'<circle cx="{x + dx}" cy="{y + dy}" r="2" fill="{INK}"/>' for dx, dy in ((-5, -3), (4, -5), (0, 3), (6, 4), (-6, 5))))

def ginger(x, y):
    return f'<rect x="{x - 10}" y="{y - 10}" width="20" height="20" rx="3" transform="rotate(14 {x} {y})" fill="#E6C27A" {S}/><path d="M{x - 6} {y - 2}L{x + 6} {y + 2}" stroke="#B08940" stroke-width="2"/>'

def cinnamon(x, y):
    # a cinnamon stick standing in the drink, leaning left
    return (f'<path d="M{x} {y + 40}L{x - 34} {y - 58}" stroke="{INK}" stroke-width="15" stroke-linecap="round"/>'
            f'<path d="M{x} {y + 40}L{x - 34} {y - 58}" stroke="#9A5A2C" stroke-width="9" stroke-linecap="round"/>'
            f'<path d="M{x - 3} {y + 28}L{x - 31} {y - 52}" stroke="#C98A55" stroke-width="2.5" stroke-linecap="round"/>')

def jalapeno(x, y):
    seeds = ''.join(f'<circle cx="{x + dx}" cy="{y + dy}" r="1.8" fill="#F4E9B8"/>' for dx, dy in ((-4, -2), (3, -4), (0, 4), (5, 2)))
    return f'<circle cx="{x}" cy="{y}" r="15" fill="#3F8A2E" {S}/><circle cx="{x}" cy="{y}" r="9.5" fill="#B9DB7A"/>{seeds}'

def nutmeg(x1, x2, y):
    return ''.join(f'<circle cx="{x1 + (x2 - x1) * t:.1f}" cy="{y + dy}" r="1.6" fill="#7A4A26"/>'
                   for t, dy in ((.2, 2), (.32, -1), (.41, 3), (.5, 0), (.58, 2), (.66, -2), (.74, 1), (.45, 5), (.6, 5)))

def cucumber_ribbon(x1, x2, top, bottom):
    pts = ' '.join(f'{x1 + 6 if k % 2 else x2 - 6} {top + k * (bottom - top) / 6:.0f}' for k in range(7))
    return (f'<polyline points="{pts}" fill="none" stroke="{INK}" stroke-width="10" stroke-linejoin="round" opacity=".9"/>'
            f'<polyline points="{pts}" fill="none" stroke="#7FB069" stroke-width="5.5" stroke-linejoin="round"/>')

def garnish(r, rim, liq_top):
    g = (r['garnish'] or '').lower()
    x1, x2, y = rim
    rx = x2 - 6
    out = []
    if 'concombre' in g and 'ruban' in g:
        out.append(cucumber_ribbon(x1 + 6, x2 - 6, liq_top + 12, 330))
    if 'céleri' in g:
        out.append(celery(x2 - 36, y - 4))
    if 'menthe' in g or 'feuille' in g:
        out.append(mint((x1 + x2) / 2 - 10, y - 4))
    if 'ananas' in g:
        out.append(pineapple(rx - 2, y - 4))
    if 'fruit de la passion' in g:
        out.append(passion((x1 + x2) / 2, liq_top + 2))
    if 'café' in g:
        out.append(beans((x1 + x2) / 2, liq_top + 6))
    if 'framboise' in g:
        out.append(pick(rx - 10, y - 14, raspberries(rx + 8, y - 34)))
    if 'olive' in g:
        out.append(pick(rx - 12, y - 10, olive(rx + 10, y - 30)))
    if 'muscade' in g:
        out.append(nutmeg(x1 + 8, x2 - 8, liq_top + 8))
    if 'cannelle' in g:
        out.append(cinnamon(x1 + 46, y + 6))
    if 'jalapeño' in g:
        out.append(jalapeno(x1 + 28, y - 6))
    if 'gingembre' in g:
        out.append(pick(rx - 12, y - 10, ginger(rx + 10, y - 30)))
    if 'cerise' in g and 'tranche' not in g and 'zeste' not in g:
        out.append(cherry((x1 + x2) / 2 + 8, liq_top + 4) if r['glass'] in ('coupe', 'martini') else cherry(rx - 6, y - 8))
    if 'pamplemousse' in g:
        out.append(wheel(rx, y, 26, GRAPEF))
    elif 'tranche' in g and 'orange' in g:
        out.append(wheel(rx, y, 24, ORANGE))
    elif 'roue de lime' in g or ('demi-lime' in g):
        out.append(wheel(rx, y, 22, LIME))
    elif 'quartier de lime' in g:
        out.append(wedge(rx - 4, y - 2, 22, LIME))
    elif 'roue de citron' in g or 'tranche de citron' in g:
        out.append(wheel(rx, y, 22, LEMON))
    elif 'quartier de citron' in g:
        out.append(wedge(rx - 4, y - 2, 22, LEMON))
    if 'zeste' in g:
        col = LEMON if 'citron' in g else ORANGE
        out.append(zest(x2 - 40, y - 12, col, long='long' in g))
        if 'flambé' in g:
            out.append(f'<path d="M{x2 - 4} {y - 26}q-12 -16 0 -34q2 12 10 14q-2 -10 4 -18q10 18 -2 38Z" fill="#F2A33A" {S}/>')
    if 'cerise' in g and ('tranche' in g or 'zeste' in g):
        out.append(cherry(x1 + 26, y - 8))
    return ''.join(out)

def ground(r, i):
    """Background colour of the poster, plus the ray, halftone and frame colours that go with it."""
    c = r['color']
    if lum(c) > 0.32:
        bg = DARKS[i % len(DARKS)]
        return bg, mix(bg, '#C9A45C', .28), mix(bg, '#000000', .25), '#C9A45C'
    return CREAM, mix(CREAM, c, .18), mix(CREAM, c, .32), INK


def render(r, i, bare=False, box=None):
    """The poster as SVG. box (x, y, w, h) widens or heightens the canvas around the same drawing."""
    global BARE
    BARE = bare
    c = r['color']
    bg, ray, dot, line = ground(r, i)
    ings = {x['id'] for x in r['ingredients']}
    d = {'foam': bool(ings & {'blancOeuf', 'oeuf', 'creme35'}) or r['id'].startswith(('espresso', 'pina', 'virgin-colada')),
         'hot': r['method'] == 'casserole' or bool(ings & {'eauChaude', 'cafe'}),
         'steam': '#FFFFFF' if bg != CREAM else INK,
         'bubbles': bool(ings & {'soda', 'tonic', 'gingerBeer', 'ginger', 'prosecco', 'champagne', 'mousseuxSansAlcool', 'pamplemousseSoda'}) or r['glass'] == 'highball' and r['method'] == 'construit',
         'bigcube': r['glass'] == 'rocks' and r['method'] == 'verreMelange'}
    back, front, rim, liq_top = GLASSES[r['glass']](c, d)
    vb = ' '.join(f'{v:g}' for v in box) if box else f'0 0 {W} {H}'
    size = f'width="{box[2]:g}" height="{box[3]:g}"' if box else f'width="{W}" height="{H}"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" {size}>'
            + background(bg, ray, dot, i, box) + shadow(72 if r['glass'] != 'flute' else 54) + back + front
            + garnish(r, rim, liq_top) + ('' if bare else frame(line, box)) + '</svg>')


def write_svgs(out, bare=False):
    out.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(R):
        (out / f'{r["id"]}.svg').write_text(render(r, i, bare))
    cells = ''.join(f'<figure><img src="{r["id"]}.svg"><figcaption>{r["id"]}</figcaption></figure>' for r in R)
    (out / 'sheet.html').write_text('<!doctype html><style>body{margin:0;background:#ddd;display:grid;grid-template-columns:repeat(10,1fr);gap:6px;padding:6px;font:11px sans-serif}'
                                    'figure{margin:0}img{width:100%;display:block}</style>' + cells)


def write_ios(app):
    """Asset catalog folders and PosterArt.swift for the iOS app."""
    assets = app / 'Cocktails/Assets.xcassets'
    if not assets.is_dir():
        sys.exit(f'{assets} not found')
    info = {'info': {'author': 'xcode', 'version': 1}}
    for folder, bare in (('Posters', False), ('PostersBare', True)):
        root = assets / folder
        if root.exists():
            for p in sorted(root.rglob('*'), reverse=True):
                p.unlink() if p.is_file() else p.rmdir()
        root.mkdir(exist_ok=True)
        (root / 'Contents.json').write_text(json.dumps({**info, 'properties': {'provides-namespace': True}}, indent=2) + '\n')
        for i, r in enumerate(R):
            s = root / f'{r["id"]}.imageset'
            s.mkdir()
            (s / f'{r["id"]}.svg').write_text(render(r, i, bare))
            (s / 'Contents.json').write_text(json.dumps({'images': [{'filename': f'{r["id"]}.svg', 'idiom': 'universal'}], **info,
                                                         'properties': {'preserves-vector-representation': True}}, indent=2) + '\n')
    grounds = '\n'.join(f'        "{r["id"]}": 0x{ground(r, i)[0][1:].upper()},' for i, r in enumerate(R))
    origins = {}
    for lang in ('fr', 'en', 'es'):
        rows = []
        for r in R:
            f = REPO / 'data/stories' / f'{r["id"]}.json'
            if f.exists():
                rows.append(f'            "{r["id"]}": {json.dumps(json.loads(f.read_text())[lang]["origin"], ensure_ascii=False)},')
        origins[lang] = '\n'.join(rows)
    swift = f'''// Généré par tools/posters.py (dépôt dernierverre) : ne pas modifier à la main.
// Relancer `python3 tools/posters.py ios ../dernierverre-ios` après un ajout de recette.

import SwiftUI

/// Affiches illustrées des cocktails (Assets.xcassets ▸ Posters et PostersBare).
enum PosterArt {{
    /// Affiche encadrée, pour les vignettes.
    static func framed(_ id: String) -> Image {{ Image("Posters/\\(id)") }}
    /// Affiche sans cadre, pour les fonds en fondu.
    static func bare(_ id: String) -> Image {{ Image("PostersBare/\\(id)") }}
    /// Couleur du fond de l'affiche : décide de la couleur de la barre d'état par-dessus.
    static func ground(_ id: String) -> UInt32 {{ grounds[id] ?? Theme.paperHex }}

    private static let grounds: [String: UInt32] = [
{grounds}
    ]
}}

/// Origine de chaque cocktail en une phrase (data/stories du site).
enum CocktailStory {{
    static func origin(_ id: String) -> String? {{
        let lang = appLocale.language.languageCode?.identifier ?? "fr"
        return (origins[lang] ?? origins["en"])?[id]
    }}

    private static let origins: [String: [String: String]] = [
        "fr": [
{origins['fr']}
        ],
        "en": [
{origins['en']}
        ],
        "es": [
{origins['es']}
        ],
    ]
}}
'''
    (app / 'Cocktails/Model/PosterArt.swift').write_text(swift)
    print(f'wrote {len(R)} × 2 posters and PosterArt.swift')


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'svg':
        write_svgs(Path(sys.argv[2]), '--bare' in sys.argv)
        print('wrote', len(R))
    elif len(sys.argv) == 3 and sys.argv[1] == 'ios':
        write_ios(Path(sys.argv[2]).resolve())
    else:
        sys.exit(__doc__)
