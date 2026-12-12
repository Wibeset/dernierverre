"""The app icon (« A2 » look): an old fashioned glass in front of the posters' rays, in an art deco frame.

One drawing, several variants:
  light   cream paper, terracotta rays, ink glass      (iOS icon, site icons)
  dark    the same on the dark paper                   (iOS dark appearance)
  tinted  white on black, iOS tints it                 (iOS tinted appearance)
  small   no frame, fewer and bolder strokes           (favicons up to 48 px)
  mask    no frame, smaller glass inside the safe zone (Android maskable icons)

    python3 tools/icon.py                      writes the site's icons and favicons
    python3 tools/icon.py ../dernierverre-ios  also writes the app's AppIcon set

Rendering uses headless Chrome; resizing and dropping the alpha channel use tools/flatten.swift (macOS).
"""
import math, struct, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
S = 1024
GLASS = 'M360 420 L664 420 L640 752 Q638 768 622 768 L402 768 Q386 768 384 752 Z'

PALETTES = {
    'light':  dict(bg='#F6F2EA', ray='#A0472C', ray_op=.2, frame='#16130F', ink='#16130F', liq='#A0472C', ice='#F6F2EA', peel='#D98A3A', shade='#16130F', shine=.22),
    'dark':   dict(bg='#14110E', ray='#E07F58', ray_op=.16, frame='#F2EBE0', ink='#F2EBE0', liq='#C4532F', ice='#F2EBE0', peel='#E9A04A', shade='#000000', shine=.18),
    'tinted': dict(bg='#000000', ray='#FFFFFF', ray_op=.14, frame='#FFFFFF', ink='#FFFFFF', liq='#8C8C8C', ice='#FFFFFF', peel='#FFFFFF', shade='#000000', shine=.25),
}

def rays(c, n=18, cx=512, cy=700, r=1500):
    out, step = [], 140 / n
    for i in range(0, n, 2):
        pts = [(cx, cy)] + [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
                            for a in (200 + i * step, 200 + (i + 1) * step)]
        out.append(f'<polygon points="{" ".join(f"{x:.0f},{y:.0f}" for x, y in pts)}" fill="{c["ray"]}" opacity="{c["ray_op"]}"/>')
    return ''.join(out)

def frame(c, i=118):
    w = S - 2 * i
    corners = ''.join(f'<path d="M{x} {y} l{dx} {dy}"/>' for x, y, dx, dy in
                      [(i, i, 44, 44), (S - i, i, -44, 44), (i, S - i, 44, -44), (S - i, S - i, -44, -44)])
    return (f'<g fill="none" stroke="{c["frame"]}"><rect x="{i}" y="{i}" width="{w}" height="{w}" stroke-width="10"/>'
            f'<g stroke-width="4"><rect x="{i + 22}" y="{i + 22}" width="{w - 44}" height="{w - 44}"/>{corners}</g></g>')

def glass(c, stroke=18, peel=26, details=True):
    ice = (f'<rect x="452" y="500" width="120" height="120" rx="14" fill="{c["ice"]}" opacity=".85" transform="rotate(-9 512 560)"/>'
           f'<rect x="392" y="440" width="22" height="300" fill="#fff" opacity="{c["shine"]}"/>') if details else \
          f'<rect x="446" y="494" width="132" height="132" rx="16" fill="{c["ice"]}" opacity=".9" transform="rotate(-9 512 560)"/>'
    return (f'<ellipse cx="512" cy="770" rx="190" ry="22" fill="{c["shade"]}" opacity=".35"/>'
            f'<clipPath id="g"><path d="{GLASS}"/></clipPath>'
            f'<g clip-path="url(#g)"><rect x="300" y="560" width="424" height="240" fill="{c["liq"]}"/>{ice}</g>'
            f'<path d="{GLASS}" fill="none" stroke="{c["ink"]}" stroke-width="{stroke}" stroke-linejoin="round"/>'
            f'<path d="M590 392 q24 -30 52 -12 q28 18 54 -14" fill="none" stroke="{c["peel"]}" stroke-width="{peel}" stroke-linecap="round"/>')

def svg(variant):
    c = PALETTES['light' if variant in ('small', 'mask') else variant]
    if variant == 'small':      # favicons: bigger glass, thick strokes, few rays, no frame
        body = rays(c, n=10) + f'<g transform="translate(512 530) scale(1.3) translate(-512 -578)">{glass(c, 30, 40, False)}</g>'
    elif variant == 'mask':     # maskable: keep everything inside the central 80 % circle
        body = rays(c) + f'<g transform="translate(0 -66)">{glass(c)}</g>'
    else:
        body = rays(c) + frame(c) + glass(c)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {S} {S}" width="{S}" height="{S}">'
            f'<rect width="{S}" height="{S}" fill="{c["bg"]}"/>{body}</svg>')

def render(variant, tmp):
    """The variant drawn at 1024 px by Chrome."""
    src, png = tmp / f'{variant}.svg', tmp / f'{variant}.png'
    src.write_text(svg(variant))
    html = tmp / f'{variant}.html'
    html.write_text(f'<body style="margin:0"><img src="{src.name}" width="{S}" height="{S}" style="display:block">')
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                    '--allow-file-access-from-files', f'--window-size={S},{S}', f'--screenshot={png}', html.as_uri()],
                   check=True, capture_output=True)
    return png

FLATTEN = None
def flatten(src, out, size):
    global FLATTEN
    if FLATTEN is None:
        FLATTEN = Path(tempfile.mkdtemp()) / 'flatten'
        subprocess.run(['swiftc', '-O', str(ROOT / 'tools/flatten.swift'), '-o', str(FLATTEN)], check=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(FLATTEN), str(src), str(out), str(size)], check=True)

def ico(pngs, out):
    """A .ico holding PNG images (supported by every current browser)."""
    data = [p.read_bytes() for p in pngs]
    head, off = struct.pack('<HHH', 0, 1, len(data)), 6 + 16 * len(data)
    for p, d in zip(pngs, data):
        w = struct.unpack('>I', d[16:20])[0]
        head += struct.pack('<BBBBHHII', w % 256, w % 256, 0, 0, 1, 32, len(d), off)
        off += len(d)
    out.write_bytes(head + b''.join(data))

def main():
    tmp = Path(tempfile.mkdtemp())
    png = {v: render(v, tmp) for v in ('light', 'small', 'mask')}
    for size in (16, 32, 48):
        flatten(png['small'], ROOT / f'favicon-{size}x{size}.png', size)
    ico([ROOT / f'favicon-{s}x{s}.png' for s in (16, 32, 48)], ROOT / 'favicon.ico')
    (ROOT / 'favicon.svg').write_text(svg('small') + '\n')
    flatten(png['light'], ROOT / 'apple-touch-icon.png', 180)
    for size in (192, 512):
        flatten(png['light'], ROOT / f'android-chrome-{size}x{size}.png', size)
        flatten(png['mask'], ROOT / f'assets/icons/icon-maskable-{size}.png', size)
    flatten(png['light'], ROOT / 'assets/icons/icon-1024.png', 1024)
    print('Site icons written.')
    if len(sys.argv) > 1:
        dest = Path(sys.argv[1]).resolve() / 'Cocktails/Assets.xcassets/AppIcon.appiconset'
        for v, name in (('light', 'icon-1024'), ('dark', 'icon-1024-dark'), ('tinted', 'icon-1024-tinted')):
            flatten(render(v, tmp) if v not in png else png[v], dest / f'{name}.png', 1024)
        print(f'App icons written to {dest}.')

if __name__ == '__main__':
    main()
