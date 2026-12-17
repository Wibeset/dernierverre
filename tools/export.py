#!/usr/bin/env python3
"""Printable posters to sell as digital downloads (macOS + Google Chrome, standard library only).

    python3 tools/export.py                     # every cocktail, every language
    python3 tools/export.py negroni mojito      # only these cocktails
    python3 tools/export.py --lang fr,en        # only these languages for the recipe version
    python3 tools/export.py --force             # redo files that already exist
    python3 tools/export.py --out ~/Affiches    # elsewhere than export/ (default, not committed)
    python3 tools/export.py --jobs 4            # Chrome instances at once (default 4)

Two versions of each poster:
    image          the illustration alone, in its frame (no text, the same in every language)
    recette (fr), recipe (en), receta (es)
                   the illustration with the name, tagline, ingredients (ml and oz), steps, garnish and glass

Each version comes in five vector PDFs, one per paper ratio (a PDF scales to every size of its
ratio without losing quality), plus a 3600×4800 JPEG at 300 dpi (12×16 in) for print shops that
only take images. The drawing is the one from tools/posters.py; on ratios other than 3:4 the
background (rays, halftone) widens or heightens to fill the page.

Writes
    export/<id>/dernier-verre-<id>-<version>[-<lang>]-<ratio>.pdf, …-3x4.jpg
    export/zip/dernier-verre-<id>-<version>[-<lang>].zip      the files of one product, with a read-me
    export/index.html                                         contact sheet of the JPEGs, to review
"""
import json, shutil, subprocess, sys, tempfile, zipfile
from concurrent.futures import ThreadPoolExecutor
from html import escape as e
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import posters  # noqa: E402

CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
# An Intel Python on Apple silicon would start Chrome under Rosetta: much slower, and it fails more often.
ARM = subprocess.run(['sysctl', '-n', 'hw.optional.arm64'], capture_output=True, text=True).stdout.strip() == '1'
LANGS = ('fr', 'en', 'es')
recipes = posters.R
DATA = {l: json.loads((ROOT / f'data/{l}.json').read_text()) for l in LANGS}
UI = json.loads((ROOT / 'data/ui.json').read_text())

# Paper ratios: the PDF page size (the largest common size), and the sizes it prints at.
FORMATS = {
    '3x4':   (18, 24, 'in', '6×8, 9×12, 12×16, 18×24 in · 30×40, 45×60 cm'),
    '4x5':   (16, 20, 'in', '8×10, 16×20 in · 40×50 cm'),
    '2x3':   (24, 36, 'in', '4×6, 8×12, 12×18, 16×24, 20×30, 24×36 in · 20×30, 40×60, 60×90 cm'),
    'iso':   (594, 841, 'mm', 'A5, A4, A3, A2, A1'),
    '11x14': (11, 14, 'in', '11×14 in'),
}
JPG = ('3x4', 1200, 3)  # ratio, CSS width, device scale: 3600×4800 px, 12×16 in at 300 dpi
VERSION = {'fr': 'recette', 'en': 'recipe', 'es': 'receta'}

# ---------- text of a cocktail, as on the site (build.py: cocktails(), qty()) ----------
COMMA = {'fr', 'es'}
def decimal(v, lang): return f'{v:.1f}'.rstrip('0').rstrip('.').replace('.', ',' if lang in COMMA else '.')
def fraction(v, lang):
    q = round(v * 4)
    if q <= 0: return decimal(v, lang)
    whole, frac = divmod(q, 4)
    frac = ['', '¼', '½', '¾'][frac]
    return frac if whole == 0 else (str(whole) if not frac else f'{whole} {frac}')
def qty(m, lang):
    U = DATA[lang]['units']
    if 'ml' in m: return f'{decimal(m["ml"], lang)} ml', f'{fraction(m["ml"] / 30, lang)} oz'
    if 'count' in m:
        one, many = U[m['unit']]
        return f'{fraction(m["count"], lang)} {many if m["count"] > 1 else one}', ''
    if m.get('top'): return U['top'], ''
    return U.get(m['text'], m['text']), ''

def text(r, lang):
    if lang == 'fr': return r['name'], r['tagline'], r['steps'], r['garnish']
    t = DATA[lang]['cocktails'][r['id']]
    return t.get('name', r['name']), t['tagline'], t['steps'], t['garnish']

# ---------- pages ----------
def box(ratio):
    """The poster canvas for a page of this width/height: taller pages get more sky, wider ones more rays."""
    if ratio <= posters.W / posters.H:
        bh = posters.W / ratio
        return 0, posters.H - bh, posters.W, bh
    bw = posters.H * ratio
    return posters.CX - bw / 2, 0, bw, posters.H

def fonts():
    files = [('Jost', 'normal', '300 600', 'jost'), ('Cormorant Garamond', 'normal', '400 600', 'cormorant'),
             ('Cormorant Garamond', 'italic', '400 500', 'cormorant-italic')]
    return ''.join(f"@font-face{{font-family:'{fam}';font-style:{st};font-weight:{wt};font-display:block;"
                   f"src:url({(ROOT / f'assets/fonts/{f}-latin.woff2').as_uri()}) format('woff2'),"
                   f"url({(ROOT / f'assets/fonts/{f}-latin-ext.woff2').as_uri()}) format('woff2')}}"
                   for fam, st, wt, f in files)

PAGE = '''<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><style>{fonts}
@page {{ size: {pw} {ph}; margin: 0 }}
* {{ box-sizing: border-box; margin: 0; padding: 0 }}
html, body {{ width: {w}; height: {h}; overflow: hidden; -webkit-print-color-adjust: exact; print-color-adjust: exact }}
body {{ --u: {u}; position: relative; background: {bg}; color: {ink}; font-family: 'Cormorant Garamond', Georgia, serif }}
.full {{ position: absolute; inset: 0; width: 100%; height: 100% }}
.art {{ position: absolute; left: calc(var(--u) * 14); right: calc(var(--u) * 14); top: calc(var(--u) * 14); height: calc(var(--u) * {art_h}) }}
.art svg {{ width: 100%; height: 100% }}
.rule {{ position: absolute; left: calc(var(--u) * 17); right: calc(var(--u) * 17); top: calc(var(--u) * {rule_y}); border-top: calc(var(--u) * 1) solid {line} }}
.txt {{ --k: 1; position: absolute; left: calc(var(--u) * 30); right: calc(var(--u) * 30); top: calc(var(--u) * {txt_y}); bottom: calc(var(--u) * 34);
        display: flex; flex-direction: column; overflow: hidden; font-size: calc(var(--u) * 6.4 * var(--k)); line-height: 1.25 }}
h1 {{ --s: 1; font-family: Jost, sans-serif; font-weight: 300; text-transform: uppercase; letter-spacing: .08em; text-align: center;
      white-space: nowrap; font-size: calc(var(--u) * 21 * var(--k) * var(--s)); line-height: 1.05; margin-right: -.08em }}
.tl {{ font-style: italic; font-weight: 500; text-align: center; color: {accent}; font-size: 1.3em; margin-top: .25em }}
.cols {{ display: grid; grid-template-columns: 1fr 1.15fr; gap: 0 1.6em; margin-top: 1.1em }}
.k {{ font-family: Jost, sans-serif; font-weight: 500; text-transform: uppercase; letter-spacing: .3em; font-size: .56em; color: {accent}; margin-bottom: .7em }}
li {{ list-style: none; margin-bottom: .35em }}
.q {{ font-family: Jost, sans-serif; font-weight: 400; font-size: .7em; letter-spacing: .04em; white-space: nowrap }}
.q i {{ font-style: normal; opacity: .7 }}
.opt {{ font-style: italic; opacity: .75 }}
ol li {{ display: grid; grid-template-columns: 1.4em 1fr }}
.n {{ font-family: Jost, sans-serif; font-weight: 500; font-size: .7em; color: {accent}; padding-top: .22em }}
.g {{ margin-top: auto; padding-top: .8em; text-align: center; font-style: italic; font-size: .95em }}
.g b {{ font-family: Jost, sans-serif; font-style: normal; font-weight: 500; text-transform: uppercase; letter-spacing: .3em; font-size: .56em; color: {accent} }}
.foot {{ position: absolute; left: 0; right: 0; bottom: calc(var(--u) * 22); text-align: center; font-family: Jost, sans-serif; font-weight: 500;
         font-size: calc(var(--u) * 3.2); letter-spacing: .4em; text-transform: uppercase; opacity: .8 }}
</style></head><body>{body}
<script>document.fonts.ready.then(() => {{
  const t = document.querySelector('.txt'); if (!t) return;
  const art = document.querySelector('.art svg'), drawing = [...art.children].slice(3);  // after defs, ground, rays
  const top = Math.min(54, ...drawing.map(el => el.getBBox().y)) - 10;
  art.setAttribute('viewBox', `-250 ${{top}} 800 ${{390 - top}}`);
  const h = t.querySelector('h1'); let s = 1, k = 1;
  while (s > .3 && h.scrollWidth > h.clientWidth + 1) h.style.setProperty('--s', s -= .02);
  while (k > .5 && t.scrollHeight > t.clientHeight + 1) t.style.setProperty('--k', k -= .02);
}})</script></body></html>'''

def colours(r, i):
    bg, ray, dot, line = posters.ground(r, i)
    dark = bg != posters.CREAM
    return bg, line, ('#EFE3CC' if dark else posters.INK), ('#C9A45C' if dark else '#A0472C')

def page(r, i, lang, ratio, size):
    """HTML of one page. lang None: the image alone. size: (CSS width, CSS height, @page width, @page height, px per box unit)."""
    w, h, pw, ph, u = size
    bx, by, bw, bh = b = box(ratio)
    bg, line, ink, accent = colours(r, i)
    if lang is None:
        body = posters.render(r, i, box=b).replace('<svg ', '<svg class="full" preserveAspectRatio="none" ', 1)
        return PAGE.format(lang='zxx', fonts='', pw=pw, ph=ph, w=w, h=h, u=u, bg=bg, ink=ink, line=line, accent=accent,
                           art_h=0, rule_y=0, txt_y=0, body=body)
    name, tagline, steps, garnish = text(r, lang)
    d, ui = DATA[lang], UI[lang]
    art_h = round(bh * .5)
    # The scene, cropped around the glass: wide enough to fill any page, from the garnish (the script below
    # measures it) down to the halftone.
    art = posters.render(r, i, bare=True, box=(-250, -120, 800, 510)).replace('<svg ', '<svg preserveAspectRatio="xMidYMax slice" ', 1)
    ings = ''
    for m in r['ingredients']:
        a, oz = qty(m, lang)
        q = f'{e(a)}' + (f' <i>· {e(oz)}</i>' if oz else '')
        opt = f' <span class="opt">({e(ui["optional"])})</span>' if m.get('optional') else ''
        ings += f'<li><span class="q">{q}</span><br>{e(d["ingredients"][m["id"]])}{opt}</li>'
    ol = ''.join(f'<li><span class="n">{j:02d}</span><span>{e(s)}</span></li>' for j, s in enumerate(steps, 1))
    body = (f'<div class="art">{art}</div><div class="rule"></div>'
            f'<svg class="full" viewBox="{bx:g} {by:g} {bw:g} {bh:g}" preserveAspectRatio="none">{posters.frame(line, b)}</svg>'
            f'<div class="txt"><h1>{e(name)}</h1><p class="tl">{e(tagline)}</p>'
            f'<div class="cols"><div><p class="k">{e(ui["ingredients"])}</p><ul>{ings}</ul></div>'
            f'<div><p class="k">{e(ui["preparation"])}</p><ol>{ol}</ol></div></div>'
            f'<p class="g">' + (f'<b>{e(ui["garnish"])}</b>&nbsp; {e(garnish)} &nbsp;·&nbsp; ' if garnish else '') +  # some have none
            f'<b>{e(ui["th_glass"])}</b>&nbsp; {e(d["labels"]["glass"][r["glass"]])}</p></div>'
            f'<p class="foot">Dernier Verre &nbsp;·&nbsp; N° {i + 1:02d}</p>')
    return PAGE.format(lang=lang, fonts=fonts(), pw=pw, ph=ph, w=w, h=h, u=u, bg=bg, ink=ink, line=line, accent=accent,
                       art_h=art_h, rule_y=14 + art_h, txt_y=14 + art_h + 14, body=body)

# ---------- rendering ----------
TMP = Path(tempfile.mkdtemp(prefix='dv-export-'))

def chrome(html, out, args):
    src = TMP / (out.stem + '.html')
    src.write_text(html)
    profile = tempfile.mkdtemp(dir=TMP)
    cmd = (['arch', '-arm64'] if ARM else []) + [CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--allow-file-access-from-files',
           f'--user-data-dir={profile}', '--virtual-time-budget=5000', *args, src.as_uri()]
    for _ in range(3):  # headless Chrome occasionally exits early; try again
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode == 0 and out.exists():
            return
    raise RuntimeError(f'Chrome failed to render {out.name}:\n' + p.stderr[-1500:])

def pdf(r, i, lang, ratio, out):
    pw, ph, unit, _ = FORMATS[ratio]
    px = (pw / 25.4 * 96) if unit == 'mm' else pw * 96  # CSS px
    u = px / box(pw / ph)[2]
    size = (f'{pw}{unit}', f'{ph}{unit}')  # the page box, so the text is fitted at the printed size
    chrome(page(r, i, lang, pw / ph, (*size, *size, f'{u:.4f}px')), out,
           ['--no-pdf-header-footer', f'--print-to-pdf={out}'])

def jpg(r, i, lang, out):
    ratio, cw, scale = JPG
    pw, ph = FORMATS[ratio][:2]
    ch = round(cw * ph / pw)
    png = TMP / (out.stem + '.png')
    u = cw / box(pw / ph)[2]
    chrome(page(r, i, lang, pw / ph, (f'{cw}px', f'{ch}px', f'{cw}px', f'{ch}px', f'{u:.4f}px')), png,
           [f'--window-size={cw},{ch}', f'--force-device-scale-factor={scale}', f'--screenshot={png}'])
    subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', '92', '-s', 'dpiWidth', '300', '-s', 'dpiHeight', '300',
                    str(png), '--out', str(out)], check=True, stdout=subprocess.DEVNULL)

README = {
    'fr': ('Merci pour votre achat !', 'Chaque PDF est vectoriel : imprimez-le à n’importe quelle taille de son format, sans perte de qualité.',
           'Le JPEG (3600 × 4800 px, 300 dpi) convient aux services d’impression qui n’acceptent que des images : 12 × 16 po et moins.',
           'Pour usage personnel seulement : ne pas revendre ni redistribuer ces fichiers.'),
    'en': ('Thank you for your purchase!', 'Each PDF is vector: print it at any size of its ratio without losing quality.',
           'The JPEG (3600 × 4800 px, 300 dpi) is for print shops that only take images: 12 × 16 in and smaller.',
           'For personal use only: do not resell or redistribute these files.'),
    'es': ('¡Gracias por tu compra!', 'Cada PDF es vectorial: imprímelo en cualquier tamaño de su formato sin perder calidad.',
           'El JPEG (3600 × 4800 px, 300 ppp) sirve para imprentas que solo aceptan imágenes: 12 × 16 in y menos.',
           'Solo para uso personal: no revendas ni redistribuyas estos archivos.'),
}
def readme(files, langs):
    parts = []
    for lang in langs:
        thanks, vec, jpeg, licence = README[lang]
        rows = '\n'.join(f'  {f.name}\n      {FORMATS[f.stem.rsplit("-", 1)[1]][3]}' for f in files if f.suffix == '.pdf')
        parts.append(f'{thanks}\n\n{vec}\n\n{rows}\n\n{jpeg}\n\n{licence}\n\nDernier Verre · https://dernierverre.app\n')
    return ('\n' + '—' * 40 + '\n\n').join(parts)

def main():
    args = sys.argv[1:]
    opt = lambda k, d: args[args.index(k) + 1] if k in args else d
    langs = [l for l in opt('--lang', ','.join(LANGS)).split(',') if l]
    if set(langs) - set(LANGS): sys.exit(f'--lang: {", ".join(LANGS)}')
    out = Path(opt('--out', ROOT / 'export')).expanduser()
    jobs, force = int(opt('--jobs', 4)), '--force' in args
    values = {opt(k, None) for k in ('--lang', '--out', '--jobs')}
    ids = [a for a in args if not a.startswith('--') and a not in values]
    known = {r['id'] for r in recipes}
    if set(ids) - known: sys.exit(f'unknown cocktails: {", ".join(sorted(set(ids) - known))}')
    if not Path(CHROME).exists(): sys.exit(f'Google Chrome not found at {CHROME}')

    tasks, products = [], []
    for i, r in enumerate(recipes):
        if ids and r['id'] not in ids: continue
        d = out / r['id']
        d.mkdir(parents=True, exist_ok=True)
        for lang in [None, *langs]:
            stem = f'dernier-verre-{r["id"]}-' + ('image' if lang is None else f'{VERSION[lang]}-{lang}')
            files = [d / f'{stem}-{ratio}.pdf' for ratio in FORMATS] + [d / f'{stem}-{JPG[0]}.jpg']
            products.append((stem, files, [lang] if lang else list(LANGS)))
            for f in files:
                if force or not f.exists():
                    tasks.append((pdf, r, i, lang, f.stem.rsplit('-', 1)[1], f) if f.suffix == '.pdf' else (jpg, r, i, lang, f))
    print(f'{len(tasks)} files to render, {len(products)} products')

    def run(t):
        t[0](*t[1:])
        return t[-1]
    with ThreadPoolExecutor(jobs) as pool:
        for n, f in enumerate(pool.map(run, tasks), 1):
            print(f'[{n}/{len(tasks)}] {f.relative_to(out)}')

    (out / 'zip').mkdir(exist_ok=True)
    for stem, files, rl in products:
        with zipfile.ZipFile(out / 'zip' / f'{stem}.zip', 'w', zipfile.ZIP_DEFLATED) as z:
            for f in files: z.write(f, f.name)
            z.writestr({'fr': 'LISEZMOI.txt', 'en': 'README.txt', 'es': 'LEEME.txt'}[rl[0]] if len(rl) == 1 else 'README.txt', readme(files, rl))
    cells = ''.join(f'<figure><img src="{e(str(f[-1].relative_to(out)))}" loading="lazy"><figcaption>{e(s)}</figcaption></figure>'
                    for s, f, _ in products)
    (out / 'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Dernier Verre · export</title><style>body{margin:0;background:#ddd;'
                                    'display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px;padding:10px;font:11px sans-serif}'
                                    'figure{margin:0}img{width:100%;display:block}</style>' + cells)
    print(f'done: {out}')

try:
    main()
finally:
    shutil.rmtree(TMP, ignore_errors=True)
