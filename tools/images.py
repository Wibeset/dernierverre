#!/usr/bin/env python3
"""Render link-preview and recipe images with headless Chrome (macOS: uses `sips` to convert to JPEG).

    python3 tools/images.py              # everything missing, every language (--force to redo all)
    python3 tools/images.py negroni      # only these cocktails
    python3 tools/images.py es --force   # only this language (combine with ids or 'home')
    python3 tools/images.py pages        # only collection and guide images (or pass their keys)

Writes, for each language (en, fr, es):
    assets/og/<lang>/home.jpg, cocktails.jpg       1200×630, link previews
    assets/og/<lang>/<id>.jpg                      1200×630, link previews + Recipe schema
    assets/og/<lang>/<id>-1x1.jpg                  1200×1200, Recipe schema (Google wants several ratios)
    assets/og/<lang>/c-<key>.jpg, g-<key>.jpg      1200×630, collection and guide link previews
    assets/og/recipe/<id>-1x1.jpg, -4x3.jpg, -16x9.jpg   the poster illustration (the drink itself) in the three ratios
                                                   Google asks for in Recipe structured data; the same in every language

    python3 tools/images.py recipe       # only those (add ids to limit, --force to redo)

Run after a cocktail's name, tagline, colour or ingredients change. Commit the output.
Icons and favicons come from tools/icon.py (see README).
"""
import json, shutil, subprocess, sys, tempfile
from html import escape as e
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
recipes = json.loads((ROOT / 'data/recipes.json').read_text())
DATA = {l: json.loads((ROOT / f'data/{l}.json').read_text()) for l in ('en', 'fr', 'es')}
KICK = {'en': ('Cocktail recipe', 'Now on iPhone', 'One more, perfectly mixed.', 'Every cocktail recipe.', 'recipes'),
        'fr': ('Recette de cocktail', 'Maintenant sur iPhone', 'Un dernier, parfaitement dosé.', 'Toutes les recettes.', 'recettes'),
        'es': ('Receta de cóctel', 'Ya en iPhone', 'Una más, en su punto justo.', 'Todas las recetas.', 'recetas')}
TMP = Path(tempfile.mkdtemp(prefix='dv-img-'))
sys.path.insert(0, str(ROOT / 'tools'))
import posters  # the illustrated posters, as on the site and in the app
GUIDE_WORD = {'en': 'Guide', 'fr': 'Guide', 'es': 'Guía'}
def matches(r, m):  # same rules as build.py
    every, required = {i['id'] for i in r['ingredients']}, {i['id'] for i in r['ingredients'] if not i.get('optional')}
    t = {'base': lambda v: r['base'] in v, 'ingredient': lambda v: bool(every & set(v)), 'occasion': lambda v: bool(set(r['occasions']) & set(v)),
         'difficulty': lambda v: r['difficulty'] in v, 'strength': lambda v: r['strength'] in v,
         'max_ingredients': lambda v: len(required) <= v, 'ids': lambda v: r['id'] in v}
    return all(t[k](v) for k, v in m.items())
COLLS = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / 'data/collections').glob('*.json'))}
for x in COLLS.values():
    ids = x['match'].get('ids')
    x['members'] = [i for i in ids if matches(next(r for r in recipes if r['id'] == i), x['match'])] if ids else [r['id'] for r in recipes if matches(r, x['match'])]
GUIDES = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / 'data/guides').glob('*.json'))}

def ink_on(hex_):
    n = int(hex_[1:], 16)
    lin = lambda v: (v / 255) / 12.92 if v / 255 <= 0.03928 else (((v / 255) + 0.055) / 1.055) ** 2.4
    l = 0.2126 * lin(n >> 16 & 255) + 0.7152 * lin(n >> 8 & 255) + 0.0722 * lin(n & 255)
    return '#F4F2EC' if l <= 0.2 else '#0E0E0C'

PAGE = '''<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..900&display=block" rel="stylesheet">
<style>
*{{box-sizing:border-box}} html,body{{margin:0;width:{w}px;height:{h}px;overflow:hidden}}
body{{background:{bg};color:{ink};font-family:Archivo,sans-serif;padding:{pad}px;display:flex;flex-direction:column;justify-content:space-between}}
.k{{font-size:{k}px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;display:flex;justify-content:space-between;align-items:center}}
.k img{{width:{icon}px;height:{icon}px;border-radius:{rad}px}}
.p{{font-stretch:62%;font-weight:900;text-transform:uppercase;line-height:.86;margin:0;padding-top:.14em;overflow:hidden}}
.t{{font-size:{tl}px;font-weight:600;margin:18px 0 0;line-height:1.3}}
.r{{border-top:4px solid {ink};padding-top:18px;font-size:{r}px;font-weight:800;letter-spacing:.04em;text-transform:uppercase;line-height:1.35}}
.sw{{display:flex;gap:10px}} .sw i{{width:44px;height:44px;border-radius:10px;border:3px solid {ink}}}
</style></head><body>{body}
<script>document.fonts.ready.then(()=>{{document.querySelectorAll('.p').forEach(el=>{{let s={max};el.style.fontSize=s+'px';
while(s>40&&(el.scrollWidth>el.clientWidth+1||el.scrollHeight>{maxh}))el.style.fontSize=(s-=2)+'px'}})}})</script></body></html>'''
ICON = (ROOT / 'assets/icons/icon-1024.png').as_uri()

def render(name, w, h, body, bg, max_title, max_h, k=22, tl=34, r=24, pad=64):
    src, png = TMP / f'{name}.html', TMP / f'{name}.png'
    src.write_text(PAGE.format(w=w, h=h, bg=bg, ink=ink_on(bg), body=body, pad=pad, k=k, tl=tl, r=r,
                               max=max_title, maxh=max_h, icon=k * 2.4, rad=k * .55))
    cmd = [CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--allow-file-access-from-files',
           f'--window-size={w},{h}', '--virtual-time-budget=4000', f'--screenshot={png}', src.as_uri()]
    for attempt in range(3):  # headless Chrome occasionally exits early; try again
        if subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0 and png.exists():
            return png
    raise SystemExit(f'Chrome failed to render {name}')

def jpg(png, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', '82', str(png), '--out', str(dest)],
                   check=True, stdout=subprocess.DEVNULL)

def poster_box(ratio):
    """The poster canvas widened (or heightened) to this width/height ratio around the same drawing, as in export.py."""
    if ratio <= posters.W / posters.H:
        bh = posters.W / ratio
        return 0, posters.H - bh, posters.W, bh
    bw = posters.H * ratio
    return posters.CX - bw / 2, 0, bw, posters.H

def svg_shot(name, w, h, svg):
    src, png = TMP / f'{name}.html', TMP / f'{name}.png'
    src.write_text('<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;width:%dpx;height:%dpx;overflow:hidden}'
                   'svg{display:block;width:100%%;height:100%%}</style></head><body>%s</body></html>' % (w, h, svg))
    cmd = [CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', f'--window-size={w},{h}', f'--screenshot={png}', src.as_uri()]
    for attempt in range(3):
        if subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0 and png.exists():
            return png
    raise SystemExit(f'Chrome failed to render {name}')

RATIOS = (('1x1', 1200, 1200), ('4x3', 1600, 1200), ('16x9', 1600, 900))
def recipe_shots(ids, force):
    out = ROOT / 'assets/og/recipe'
    for i, r in enumerate(recipes):  # same index as build.py, so the posters match
        if ids and r['id'] not in ids: continue
        for tag, w, h in RATIOS:
            dest = out / f'{r["id"]}-{tag}.jpg'
            if dest.exists() and not force: continue
            svg = posters.render(r, i, box=poster_box(w / h)).replace('<svg ', '<svg preserveAspectRatio="xMidYMid meet" ', 1)
            jpg(svg_shot(f'r-{r["id"]}-{tag}', w, h, svg), dest)
        print('✓ recipe', r['id'])

FORCE = '--force' in sys.argv
LANGS = ('en', 'fr', 'es')
args = {a for a in sys.argv[1:] if a != '--force'}
langs = [l for l in LANGS if l in args] or LANGS
only = args - set(LANGS)
if 'recipe' in only or not only:
    recipe_shots(only - {'recipe'} - {'home', 'pages'}, FORCE)
    if 'recipe' in only and not (only - {'recipe'} - {r['id'] for r in recipes}): langs = []
for lang in langs:
    d, (kick, free, tagline, every, word) = DATA[lang], KICK[lang]
    out = ROOT / 'assets/og' / lang
    for i, r in enumerate(recipes, 1):
        if only and r['id'] not in only: continue  # pass 'home' to render only the home/list images
        if not FORCE and not only and (out / f'{r["id"]}-1x1.jpg').exists(): continue  # already rendered
        if lang != 'fr':
            t = d['cocktails'][r['id']]; name, tl = t.get('name', r['name']), t['tagline']
        else:
            name, tl = r['name'], r['tagline']
        qty = lambda m: (f'{m["ml"]:g}'.replace('.', ',' if lang in ('fr', 'es') else '.') + ' ml ') if 'ml' in m else ''
        ings = ' · '.join(f'{qty(m)}{d["ingredients"][m["id"]].split(" (")[0]}' for m in r['ingredients'] if not m.get('optional'))
        head = f'<div class="k"><span>Dernier Verre · {kick}</span><span>N° {i:02d} / {len(recipes)}</span></div>'
        mid = f'<div><h1 class="p">{e(name)}</h1><p class="t">{e(tl)}</p></div>'
        jpg(render(f'{lang}-{r["id"]}-w', 1200, 630, f'{head}{mid}<div class="r">{e(ings)}</div>', r['color'], 220, 300), out / f'{r["id"]}.jpg')
        extra = f'<br>{e(d["labels"]["glass"][r["glass"]])} · {e(d["labels"]["method"][r["method"]])}'
        jpg(render(f'{lang}-{r["id"]}-s', 1200, 1200, f'{head}{mid}<div class="r">{e(ings)}{extra}</div>', r['color'], 300, 620,
                   k=26, tl=44, r=30, pad=80), out / f'{r["id"]}-1x1.jpg')
        print('✓', lang, r['id'])
    if not only or 'home' in only:
        sw = '<div class="sw">' + ''.join(f'<i style="background:{r["color"]}"></i>' for r in recipes[::3]) + '</div>'
        brand = f'<div class="k"><span style="display:flex;align-items:center;gap:16px"><img src="{ICON}" alt="">Dernier Verre</span><span>{free}</span></div>'
        jpg(render(f'{lang}-home', 1200, 630, f'{brand}<h1 class="p">{e(tagline)}</h1>{sw}', '#F4F2EC', 170, 340), out / 'home.jpg')
        brand = f'<div class="k"><span style="display:flex;align-items:center;gap:16px"><img src="{ICON}" alt="">Dernier Verre</span><span>{len(recipes)} {word}</span></div>'
        jpg(render(f'{lang}-cocktails', 1200, 630, f'{brand}<h1 class="p">{e(every)}</h1>{sw}', '#FF6B35', 170, 340), out / 'cocktails.jpg')
        print('✓', lang, 'home, cocktails')

    # Collections (c-<key>.jpg) and guides (g-<key>.jpg): pass 'pages' to render only these
    if not only or 'pages' in only or only & (set(COLLS) | set(GUIDES)):
        brand = lambda right: f'<div class="k"><span style="display:flex;align-items:center;gap:16px"><img src="{ICON}" alt="">Dernier Verre</span><span>{e(right)}</span></div>'
        for k, x in COLLS.items():
            if only - {'pages', 'home'} and k not in only: continue
            if not FORCE and not (only - {'pages'}) and (out / f'c-{k}.jpg').exists(): continue
            members = [r for r in recipes if r['id'] in x['members']]
            sw = '<div class="sw">' + ''.join(f'<i style="background:{r["color"]}"></i>' for r in members[:14]) + '</div>'
            h1 = x[lang]['h1'].replace('{n}', str(len(members)))
            jpg(render(f'{lang}-c-{k}', 1200, 630, f'{brand(f"{len(members)} {word}")}<h1 class="p">{e(h1)}</h1>{sw}', members[0]['color'], 170, 340), out / f'c-{k}.jpg')
            print('✓', lang, 'c-' + k)
        for k, x in GUIDES.items():
            if only - {'pages', 'home'} and k not in only: continue
            if not FORCE and not (only - {'pages'}) and (out / f'g-{k}.jpg').exists(): continue
            members = [r for r in recipes if r['id'] in x.get('recipes', [])] or recipes[::5]
            sw = '<div class="sw">' + ''.join(f'<i style="background:{r["color"]}"></i>' for r in members[:14]) + '</div>'
            jpg(render(f'{lang}-g-{k}', 1200, 630, f'{brand(GUIDE_WORD[lang])}<h1 class="p">{e(x[lang]["h1"])}</h1>{sw}', '#F4F2EC', 170, 340), out / f'g-{k}.jpg')
            print('✓', lang, 'g-' + k)

shutil.rmtree(TMP, ignore_errors=True)
