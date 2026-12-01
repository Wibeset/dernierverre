#!/usr/bin/env python3
"""Build the static site for GitHub Pages (https://dernierverre.app), in English, French and Spanish.

    python3 tools/build.py

Sources
    src/home.html          home page body, with {{key}} placeholders
    data/recipes.json      recipes extracted from the app (French text, quantities, colours) — see extract.py
    data/en.json           English recipe copy and labels
    data/fr.json           French descriptions and labels (names, taglines, steps come from the app)
    data/es.json           Spanish recipe copy and labels (names, taglines, steps, garnishes from the app's Recipes.xcstrings)
    data/ui.json           interface strings, every language
    data/collections/*.json, data/guides/*.json   collection and guide pages: slugs, copy in every language (see fill())
    src/privacy.<lang>.html, src/support.<lang>.html   privacy policy and support page bodies

Output (English at the root, French under /fr/, Spanish under /es/)
    index.html, fr/index.html, es/index.html       home
    cocktails/index.html, <lang>/cocktails/        all recipes
    cocktails/<id>/, <lang>/cocktails/<id>/        one page per cocktail
    cocktails/<slug>/, <lang>/cocktails/<slug>/    one page per collection (data/collections/<key>.json)
    guides/, guides/<slug>/, es/guias/<slug>/       guides hub and one page per guide (data/guides/<key>.json)
    privacy/, support/, fr/confidentialite/, fr/assistance/, es/privacidad/, es/ayuda/   from src/privacy.<lang>.html, src/support.<lang>.html
    assets/data.<lang>.js                          data for the home page scripts
    404.html, sitemap.xml, robots.txt, llms.txt, site.webmanifest, CNAME, .nojekyll

Images (assets/og/) are rendered separately by tools/images.py. Standard library only.
"""
import html, json, re, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = 'https://dernierverre.app'
APP_STORE_ID = '6831821663'
APP_STORE = f'https://apps.apple.com/app/id{APP_STORE_ID}'  # None before launch: buttons then say "coming soon"
LANGS = ('en', 'fr', 'es')
PREFIX = {'en': '', 'fr': 'fr/', 'es': 'es/'}
# Privacy and support pages: their slug in each language (body in src/<page>.<lang>.html)
PAGES = {'privacy': {'en': 'privacy', 'fr': 'confidentialite', 'es': 'privacidad'},
         'support': {'en': 'support', 'fr': 'assistance', 'es': 'ayuda'}}

recipes = json.loads((ROOT / 'data/recipes.json').read_text())
DATA = {lang: json.loads((ROOT / f'data/{lang}.json').read_text()) for lang in LANGS}
UI = json.loads((ROOT / 'data/ui.json').read_text())
HOME = (ROOT / 'src/home.html').read_text()
TODAY = date.today().isoformat()

e = lambda s: html.escape(str(s), quote=True)

for r in recipes:
    if r['id'] not in DATA['en']['cocktails']: raise SystemExit(f'data/en.json: no English copy for {r["id"]}')
    if r['id'] not in DATA['fr']['cocktails']: raise SystemExit(f'data/fr.json: no French description for {r["id"]}')
    for lang in ('en', 'es'):  # full copy per cocktail; French text comes from recipes.json
        t = DATA[lang]['cocktails'].get(r['id'])
        if not t or not t.get('description'): raise SystemExit(f'data/{lang}.json: no copy for {r["id"]}')
        if len(t['steps']) != len(r['steps']):
            raise SystemExit(f'{r["id"]}: {len(r["steps"])} steps in the app, {len(t["steps"])} in {lang}.json')

def lum(hex_):
    n = int(hex_[1:], 16)
    lin = lambda v: (v / 255) / 12.92 if v / 255 <= 0.03928 else (((v / 255) + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(n >> 16 & 255) + 0.7152 * lin(n >> 8 & 255) + 0.0722 * lin(n & 255)

def ink_on(hex_):
    """Theme.isDark from the app: relative luminance ≤ 0.2 → paper ink, else chrome ink.
    The web also needs WCAG AA (4.5:1) for small text: on the few mid-tones where neither
    passes (Americano, Oaxaca old fashioned), fall back to pure black or white."""
    l = lum(hex_)
    ink = '#F4F2EC' if l <= 0.2 else '#0E0E0C'
    contrast = lambda a, b: (max(a, b) + .05) / (min(a, b) + .05)
    if contrast(l, lum(ink)) >= 4.5: return ink
    return '#000000' if contrast(l, 0) >= contrast(l, 1) else '#FFFFFF'

# ---------- one localized view of each cocktail ----------
def cocktails(lang):
    d, out = DATA[lang], []
    for i, r in enumerate(recipes, 1):
        if lang != 'fr':
            t = d['cocktails'][r['id']]
            text = dict(name=t.get('name', r['name']), tagline=t['tagline'], description=t['description'], steps=t['steps'], garnish=t['garnish'])
        else:
            text = dict(name=r['name'], tagline=r['tagline'], description=d['cocktails'][r['id']], steps=r['steps'], garnish=r['garnish'])
        out.append({**r, **text, 'n': i, 'ink': ink_on(r['color'])})
    return out
C = {lang: cocktails(lang) for lang in LANGS}
BYID = {lang: {c['id']: c for c in C[lang]} for lang in LANGS}
# Each alcohol-free version and its original link to each other.
TWIN = {r['original']: r['id'] for r in recipes if r.get('original')}
TWIN.update({v: k for k, v in list(TWIN.items())})
for k in TWIN:
    if k not in BYID['en']: raise SystemExit(f'{k}: linked alcohol-free version or original not found')

# ---------- collections (data/collections/*.json) and guides (data/guides/*.json) ----------
# A collection is a filtered list of recipes with its own copy: /cocktails/<slug>/ in each language.
# A guide is an article: /guides/<slug>/ (Spanish: /es/guias/<slug>/). Bodies are HTML with {{…}} placeholders, see fill().
GROUPS = ('base', 'ingredient', 'occasion', 'style')
GUIDE_GROUPS = ('practical', 'compare')
GDIR = {'en': 'guides', 'fr': 'guides', 'es': 'guias'}
COPY = ('title', 'desc', 'h1', 'nav', 'lead', 'body')
IDS = {r['id'] for r in recipes}

def load_dir(d):
    items = []
    for p in sorted((ROOT / d).glob('*.json')):
        x = json.loads(p.read_text())
        x['key'] = p.stem
        for lang in LANGS:
            if not x.get('slug', {}).get(lang): raise SystemExit(f'{d}/{p.name}: no {lang} slug')
            missing = [k for k in COPY if not x.get(lang, {}).get(k)]
            if missing: raise SystemExit(f'{d}/{p.name}: {lang} is missing {", ".join(missing)}')
        if 'TODO' in json.dumps(x):
            if '--check' not in sys.argv: raise SystemExit(f'{d}/{p.name}: still has TODO copy')
            print(f'warning: {d}/{p.name} still has TODO copy')
        items.append(x)
    return sorted(items, key=lambda x: (x.get('order', 99), x['key']))

def matches(r, m):
    every = {i['id'] for i in r['ingredients']}
    required = {i['id'] for i in r['ingredients'] if not i.get('optional')}
    tests = {'base': lambda v: r['base'] in v, 'ingredient': lambda v: bool(every & set(v)),
             'occasion': lambda v: bool(set(r['occasions']) & set(v)), 'difficulty': lambda v: r['difficulty'] in v,
             'strength': lambda v: r['strength'] in v, 'max_ingredients': lambda v: len(required) <= v, 'ids': lambda v: r['id'] in v}
    for k, v in m.items():
        if k not in tests: raise SystemExit(f'collections: unknown match key "{k}"')
        if not tests[k](v): return False
    return True

COLLS, GUIDES = load_dir('data/collections'), load_dir('data/guides')
COLL, GUIDE = {x['key']: x for x in COLLS}, {x['key']: x for x in GUIDES}
for x in COLLS:
    if x.get('group') not in GROUPS: raise SystemExit(f'collection {x["key"]}: group must be one of {GROUPS}')
    ids = x['match'].get('ids')
    if ids and set(ids) - IDS: raise SystemExit(f'collection {x["key"]}: unknown recipes {set(ids) - IDS}')
    x['members'] = [i for i in ids if matches(next(r for r in recipes if r['id'] == i), x['match'])] if ids else \
                   [r['id'] for r in recipes if matches(r, x['match'])]
    if len(x['members']) < 3: raise SystemExit(f'collection {x["key"]}: only {len(x["members"])} recipes')
    n = len(x['members'])  # {n} in the copy is the number of recipes
    for lang in LANGS:
        x[lang] = {k: v.replace('{n}', str(n)) if isinstance(v, str) else [[a.replace('{n}', str(n)), b.replace('{n}', str(n))] for a, b in v] if k == 'faq' else v
                   for k, v in x[lang].items()}
for x in GUIDES:
    if x.get('group') not in GUIDE_GROUPS: raise SystemExit(f'guide {x["key"]}: group must be one of {GUIDE_GROUPS}')
    if set(x.get('recipes', [])) - IDS: raise SystemExit(f'guide {x["key"]}: unknown recipes {set(x["recipes"]) - IDS}')
for lang in LANGS:
    slugs = [x['slug'][lang] for x in COLLS]
    if len(set(slugs)) != len(slugs) or set(slugs) & IDS: raise SystemExit(f'collections: {lang} slugs must be unique and differ from recipe ids')
    if len({x['slug'][lang] for x in GUIDES}) != len(GUIDES): raise SystemExit(f'guides: duplicate {lang} slug')
IN_COLLS = {i: [x for x in COLLS if i in x['members']] for i in IDS}
IN_GUIDES = {i: [x for x in GUIDES if i in x.get('recipes', [])] for i in IDS}
BASE_COLL = {x['match']['base'][0]: x for x in COLLS if x['group'] == 'base' and list(x['match']) == ['base'] and len(x['match']['base']) == 1}
coll_path = lambda x, lang: f'/{PREFIX[lang]}cocktails/{x["slug"][lang]}/'
guide_path = lambda x, lang: f'/{PREFIX[lang]}{GDIR[lang]}/{x["slug"][lang]}/'

# ---------- quantities, formatted like the app (UserLibrary.swift) ----------
COMMA = {'fr', 'es'}  # languages that write 1,5 rather than 1.5
def decimal(v, lang): return f'{v:.1f}'.rstrip('0').rstrip('.').replace('.', ',' if lang in COMMA else '.')
def fraction(v, lang):
    q = round(v * 4)
    if q <= 0: return decimal(v, lang)
    whole, frac = divmod(q, 4)
    frac = ['', '¼', '½', '¾'][frac]
    return frac if whole == 0 else (str(whole) if not frac else f'{whole} {frac}')
def qty(m, lang, servings=1, unit='ml'):
    U = DATA[lang]['units']
    if 'ml' in m:
        t = m['ml'] * servings
        return f'{decimal(t, lang)} ml' if unit == 'ml' else f'{fraction(t / 30, lang)} oz'
    if 'count' in m:
        t = m['count'] * servings
        one, many = U[m['unit']]
        return f'{fraction(t, lang)} {many if t > 1 else one}'
    if m.get('top'): return U['top']
    return U.get(m['text'], m['text'])
def qty_attrs(m, lang):
    """What recipe.js needs to re-format a quantity for other servings/units."""
    if 'ml' in m: return f' data-ml="{m["ml"]}"'
    if 'count' in m:
        one, many = DATA[lang]['units'][m['unit']]
        return f' data-count="{m["count"]}" data-one="{e(one)}" data-many="{e(many)}"'
    return ''

# ---------- the one-sentence answer ("What's in a Negroni?") ----------
BRANDS = {'campari', 'aperol', 'chartreuse', 'amaro', 'angostura', 'peychaud', 'clamato', 'tabasco', 'worcestershire'}
def ing_lower(i, lang):
    name = re.sub(r'\s*\(.*\)$', '', DATA[lang]['ingredients'][i])
    if i in BRANDS and (name.lower().startswith(i[:4]) if lang == 'es' else not (lang == 'fr' and i == 'worcestershire')): return name
    return name[0].lower() + name[1:]
def de(word):  # French partitive: "de gin", "d’Aperol"
    return ('d’' if word[0].lower() in 'aeiouyhéèêâîôû' else 'de ') + word
def phrase(m, lang):
    name = ing_lower(m['id'], lang)
    if 'count' in m:
        q = qty(m, lang)
        unit = DATA[lang]['units'][m['unit']][0]
        if name.lower().startswith(unit.lower()): return f'{fraction(m["count"], lang)} {name}'
        return {'fr': f'{q} {de(name)}', 'es': f'{q} de {name}'}.get(lang, f'{q} of {name}')
    if 'text' in m:
        if m['text'] == '2 c. à thé': return {'fr': f'2 c. à thé {de(name)}', 'es': f'2 cdtas. de {name}'}.get(lang, f'2 tsp {name}')
        return None  # "to rim the glass" and friends read better in the list than in a sentence
    return {'fr': f'{qty(m, lang)} {de(name)}', 'es': f'{qty(m, lang)} de {name}'}.get(lang, f'{qty(m, lang)} {name}')
def summary(c, lang):
    u = UI[lang]
    parts = [p for m in c['ingredients'] if not m.get('optional') and not m.get('top') for p in [phrase(m, lang)] if p]
    lst = parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + f' {u["and"]} ' + parts[-1]
    tops = [ing_lower(m['id'], lang) for m in c['ingredients'] if m.get('top')]
    if tops: lst += u['summary_top'].format(x=de(tops[0]) if lang == 'fr' else tops[0])
    a = 'An' if c['name'][0].upper() in 'AEIOU' else 'A'
    first = u['summary_with'].format(a=a, name=c['name'], list=lst)
    return first, u['summary_method'].format(method=u['method_sentence'][c['method']], glass=u['glass_article'][c['glass']])
def meta_desc(c, lang):
    first, second = summary(c, lang)
    full = f'{first} {second}'
    if len(full) <= 160: return full
    return first if len(first) <= 160 else first[:157].rsplit(' ', 1)[0] + '…'

# ---------- shared page parts ----------
APPLE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M16.37 12.6c-.02-2.3 1.88-3.4 1.96-3.46a4.24 4.24 0 0 0-3.33-1.8c-1.42-.15-2.77.84-3.49.84-.72 0-1.83-.82-3-.8a4.46 4.46 0 0 0-3.77 2.29c-1.61 2.79-.41 6.92 1.16 9.18.77 1.1 1.68 2.35 2.88 2.3 1.16-.04 1.6-.74 3-.74s1.79.74 3.01.72c1.25-.02 2.04-1.12 2.8-2.23a9.8 9.8 0 0 0 1.27-2.6 4.04 4.04 0 0 1-2.46-3.7zM14.05 5.86A4.03 4.03 0 0 0 15 2.9a4.1 4.1 0 0 0-2.66 1.37 3.84 3.84 0 0 0-.97 2.86 3.4 3.4 0 0 0 2.68-1.27z"/></svg>'
HEART = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M11.645 20.91l-.007-.003-.022-.012a15.247 15.247 0 01-.383-.218 25.18 25.18 0 01-4.244-3.17C4.688 15.36 2.25 12.174 2.25 8.25 2.25 5.322 4.714 3 7.688 3A5.5 5.5 0 0112 5.052 5.5 5.5 0 0116.313 3c2.973 0 5.437 2.322 5.437 5.25 0 3.925-2.438 7.111-4.739 9.256a25.175 25.175 0 01-4.244 3.17 15.247 15.247 0 01-.383.219l-.022.012-.007.004-.003.001a.752.752 0 01-.704 0l-.003-.001z"/></svg>'
ORG = {'@type': 'Organization', '@id': f'{SITE}/#wibeset', 'name': 'Wibeset', 'url': 'https://wibeset.ca'}

def store_button(label, cls='pill'):
    """App Store button: a link once APP_STORE is set, a plain 'coming soon' pill before that."""
    if APP_STORE: return f'<a class="{cls}" href="{APP_STORE}" data-appstore>{APPLE} {label}</a>'
    return f'<span class="{cls} soon">{APPLE} {label}</span>'

# The makers' other apps, each card in its own app's colours (same row as on reliure.me and coutume.app).
# (key, name, icon, url, French url, store key: 'ads_store' once on the App Store, 'ads_soon' before)
OTHER_APPS = [
    ('reliure', 'Reliure', 'reliure-icon-dark.png', 'https://reliure.me/', 'https://reliure.me/fr/', 'ads_store'),
    ('arpente', 'Arpente', 'arpente-icon.png', 'https://arpente.app/', 'https://arpente.app/fr/', 'ads_soon'),
    ('porcom', 'Porcom', 'porcom-logo.png', 'https://porcom.app/', 'https://porcom.app/fr/', 'ads_store'),
    ('coutume', 'Coutume', 'coutume-icon.png', 'https://coutume.app/', 'https://coutume.app/fr/', 'ads_soon'),
]

def ads(lang, up):
    u = UI[lang]
    return '\n'.join(
        f'      <a class="ad ad-{k} rv" href="{fr if lang == "fr" else en}">'
        f'<span class="kicker">{u["ads_label"]}</span>'
        f'<h3><img src="{up}assets/ads/{icon}" width="40" height="40" alt="" loading="lazy">{name}</h3>'
        f'<p class="ad-tagline">{u["ad_" + k]}</p>'
        f'<span class="ad-cta">{APPLE} {u[cta]}</span></a>'
        for k, name, icon, en, fr, cta in OTHER_APPS)

# Styles are inlined and the font is self-hosted so nothing blocks the first paint (PageSpeed: render-blocking requests).
def minify_css(css):
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    css = re.sub(r'\s+', ' ', css)
    return re.sub(r'\s*([{};,])\s*', r'\1', css).replace(';}', '}').strip()

CSS = minify_css((ROOT / 'assets/site.css').read_text())
FONT_FACE = ("@font-face{{font-family:Archivo;font-style:normal;font-weight:400 900;font-stretch:62% 125%;font-display:swap;"
             "src:url({up}assets/fonts/archivo-{subset}.woff2) format('woff2');unicode-range:{range}}}")
FONT_RANGES = {
    'latin-ext': 'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C4,U+2113,U+2C60-2C7F,U+A720-A7FF',
    'latin': 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD',
}
def fonts(up):
    return ''.join(FONT_FACE.format(up=up, subset=k, range=v) for k, v in FONT_RANGES.items())

def up_for(path):
    """Relative prefix from a page's URL path back to the site root."""
    return '../' * (path.strip('/').count('/') + 1) if path.strip('/') else ''

def head(lang, title, desc, path, alt, extra=(), color=None, image=None, noindex=False, base=None):
    """alt: {lang: path} — the same page in each language."""
    u = UI[lang]
    up = base if base is not None else up_for(path)
    theme = color or '#F4F2EC'
    style = f' style="--bg:{color};--ink:{ink_on(color)}"' if color else ''
    image = image or f'{SITE}/assets/og/{lang}/home.jpg'
    links = '' if noindex else (f'<link rel="canonical" href="{SITE}{path}">\n'
             + ''.join(f'<link rel="alternate" hreflang="{l}" href="{SITE}{p}">\n' for l, p in alt.items())
             + f'<link rel="alternate" hreflang="x-default" href="{SITE}{alt["en"]}">\n')
    ld = ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>\n' for x in extra)
    cur = lambda l: ' aria-current="true"' if l == lang else ''
    switch = ('<span class="langs">' + '<span aria-hidden="true">/</span>'.join(
        f'<a href="{up}{alt[l].lstrip("/") or "./"}" hreflang="{l}" lang="{l}"{cur(l)}>{l.upper()}</a>' for l in LANGS) + '</span>')
    alternates = ''.join(f'<meta property="og:locale:alternate" content="{UI[l]["locale"]}">\n' for l in LANGS if l != lang)
    home = up + PREFIX[lang]
    seg = path.strip('/').split('/')
    kind = 'article' if len(seg) >= 2 and ((seg[-2] == 'cocktails' and seg[-1] in IDS) or seg[-2] in GDIR.values()) else 'website'
    robots = '<meta name="robots" content="noindex">\n' if noindex else ''
    return f'''<!doctype html>
<html lang="{lang}"{style}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{robots}<meta name="theme-color" content="{theme}">
<meta name="apple-itunes-app" content="app-id={APP_STORE_ID}">
{links}<meta property="og:site_name" content="Dernier Verre">
<meta property="og:type" content="{kind}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{image}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(title)}">
<meta property="og:locale" content="{u['locale']}">
{alternates}<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/favicon-16x16.png">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="preload" href="{up}assets/fonts/archivo-latin.woff2" as="font" type="font/woff2" crossorigin>
<style>{fonts(up)}{CSS}</style>
{ld}</head>
<body>
<script>document.documentElement.classList.add('js')</script>
<a class="skip" href="#top">{u['skip']}</a>
<header class="site surface">
  <div class="col pad">
    <a href="{home or './'}" class="logo poster" aria-label="Dernier Verre — {e(u['home'])}"><i aria-hidden="true"></i>Dernier Verre</a>
    <nav class="main" aria-label="Sections">
      <a href="{home}#how">{u['nav_how']}</a>
      <a href="{home}#bar">{u['nav_bar']}</a>
      <a href="{home}#features">{u['nav_features']}</a>
      <a href="{home}cocktails/">{u['nav_recipes']}</a>
      <a href="{home}#faq">{u['nav_faq']}</a>
    </nav>
    {switch}
    <a class="pill" href="{home}#download">{u['get_app']}</a>
  </div>
</header>
'''

def foot(lang, up, scripts=('site.js',), current=None):
    u, home = UI[lang], up + PREFIX[lang]
    cur = lambda k: ' aria-current="page"' if k == current else ''
    js = ''.join(f'<script src="{up}assets/{s}" defer></script>\n' for s in scripts)
    return f'''<footer class="surface">
  <div class="col pad">
    <div>
      <a href="{home or './'}" class="logo poster">Dernier Verre</a>
      <p class="body muted" style="margin-top:10px">{u['tagline']}</p>
    </div>
    <nav aria-label="Footer">
      <a href="{home}#how">{u['nav_how']}</a>
      <a href="{home}#bar">{u['nav_bar']}</a>
      <a href="{home}#features">{u['nav_features']}</a>
      <a href="{home}cocktails/">{u['all_recipes']}</a>
      <a href="{home}{GDIR[lang]}/"{cur('guides')}>{u['nav_guides']}</a>
      <a href="{home}#faq">{u['nav_faq']}</a>
      <a href="{home}{PAGES['support'][lang]}/"{cur('support')}>{u['nav_support']}</a>
      <a href="{home}{PAGES['privacy'][lang]}/"{cur('privacy')}>{u['nav_privacy']}</a>
    </nav>
    <div class="legal">
      <span class="legal-left"><span>© <span id="year">{date.today().year}</span> Dernier Verre</span> <span class="credit">{u['credit'].replace('{heart}', HEART)}</span></span>
      <span>{u['drink_resp']}</span>
    </div>
  </div>
</footer>
{js}</body>
</html>
'''

def tile(c, lang, home, heading='h3'):
    ings = ' · '.join(re.sub(r'\s*\(.*\)$', '', DATA[lang]['ingredients'][m['id']]) for m in c['ingredients'] if not m.get('optional'))
    return (f'<a class="tile" href="{home}cocktails/{c["id"]}/" data-base="{c["base"]}" style="--bg:{c["color"]};--ink:{c["ink"]}">'
            f'<p class="kicker">N° {c["n"]:02d} · {e(DATA[lang]["labels"]["base"][c["base"]])}</p>'
            f'<div><{heading} class="poster">{e(c["name"])}</{heading}><p class="ing">{e(ings)}</p></div></a>')

def crumbs(items):
    return {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i, 'name': n, 'item': SITE + p} for i, (n, p) in enumerate(items, 1)]}

CHECK = '--check' in sys.argv  # validate data and render everything, but write nothing
def write(rel, text):
    if CHECK: return
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)

def faq_html(items):
    return '<div class="faq">\n' + '\n'.join(
        f'<details><summary><h3 class="poster">{q}</h3><span class="plus" aria-hidden="true">+</span></summary><p class="body">{a}</p></details>'
        for q, a in items) + '\n</div>'

def faq_ld(items, path, lang):
    strip = lambda s: re.sub(r'<[^>]+>', '', s)
    return {'@context': 'https://schema.org', '@type': 'FAQPage', 'url': SITE + path, 'inLanguage': lang, 'mainEntity': [
        {'@type': 'Question', 'name': strip(q), 'acceptedAnswer': {'@type': 'Answer', 'text': strip(a)}} for q, a in items]}

# The bottles to buy first: greedy, each step adds the bottle that unlocks the most recipes.
# Fresh juices, syrups, sodas, herbs, eggs and the like are assumed to be in the kitchen.
BOTTLES = {'gin', 'vodka', 'rhumBlanc', 'rhumAmbre', 'cachaca', 'tequila', 'mezcal', 'bourbon', 'rye', 'scotch', 'cognac', 'pisco',
           'absinthe', 'tripleSec', 'campari', 'aperol', 'liqueurCafe', 'amaretto', 'chartreuse', 'marasquin', 'violette', 'cassis',
           'sureau', 'amaro', 'vermouthRouge', 'vermouthSec', 'champagne', 'angostura', 'orangeBitters', 'peychaud'}
SAME_BOTTLE = {'prosecco': 'champagne'}  # any dry sparkling wine does for both
def bar_ranking(steps=12):
    need = {r['id']: {SAME_BOTTLE.get(i['id'], i['id']) for i in r['ingredients'] if not i.get('optional')} & BOTTLES for r in recipes}
    have, ready, out = set(), {i for i, n in need.items() if not n}, []
    start = sorted(ready, key=lambda i: [r['id'] for r in recipes].index(i))
    for _ in range(steps):
        def gain(b): return [i for i, n in need.items() if i not in ready and n <= have | {b}]
        uses = lambda b: sum(b in n for n in need.values())
        b = max(sorted(BOTTLES - have), key=lambda b: (len(gain(b)), uses(b)))
        new = gain(b)
        have.add(b); ready |= set(new)
        out.append((b, len(ready), new))
    return start, out
BAR = bar_ranking()

def table(head, rows, cls=''):
    th = ''.join(f'<th scope="col">{h}</th>' for h in head)
    tr = ''.join('<tr>' + ''.join(f'<th scope="row">{c}</th>' if j == 0 else f'<td>{c}</td>' for j, c in enumerate(row)) + '</tr>' for row in rows)
    return f'<div class="tbl{(" " + cls) if cls else ""}"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'

def fill(text, lang, home, where):
    """Expand {{…}} in collection and guide bodies:
    {{recipe:id}} link · {{collection:key}} link · {{guide:key}} link · {{tiles:id,id}} recipe tiles
    {{tiles_ing:ingredient}} {{tiles_glass:glass}} {{tiles_method:method}} tiles of every recipe that matches
    {{compare:id,id}} side-by-side table · {{oz_table}} oz → ml table · {{bar_ranking}} the bottles to buy first"""
    u, d, L = UI[lang], DATA[lang], DATA[lang]['labels']
    link = lambda i: f'<a href="{home}cocktails/{i}/">{e(BYID[lang][i]["name"])}</a>'
    tiles = lambda cs: '<div class="lib">' + ''.join(tile(c, lang, home) for c in cs) + '</div>'
    def ids(arg):
        xs = arg.split(',')
        if set(xs) - IDS: raise SystemExit(f'{where}: unknown recipe in {arg}')
        return xs
    def compare(arg):
        cs = [BYID[lang][i] for i in ids(arg)]
        order = list(dict.fromkeys(m['id'] for c in cs for m in c['ingredients']))
        def cell(c, i):
            m = next((m for m in c['ingredients'] if m['id'] == i), None)
            if not m: return '—'
            q = e(qty(m, lang)) + (f' <span class="muted">({e(qty(m, lang, unit="oz"))})</span>' if 'ml' in m else '')
            return q + (f' <span class="muted">{u["optional"]}</span>' if m.get('optional') else '')
        rows = [[e(d['ingredients'][i])] + [cell(c, i) for c in cs] for i in order]
        rows += [[u[k]] + [e(L[f][c[f]]) for c in cs] for k, f in (('th_glass', 'glass'), ('method', 'method'), ('strength', 'strength'), ('difficulty', 'difficulty'))]
        return table([u['th_drink']] + [link(c['id']) for c in cs], rows, 'compare')
    def oz_table(_):
        rows = [[f'{fraction(oz, lang)} oz', f'{decimal(oz * 30, lang)} ml', f'{decimal(round(oz * 29.5735, 1), lang)} ml']
                for oz in (.25, .5, .75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4, 5, 6)]
        return table([u['th_oz'], u['th_ml'], u['th_ml_exact']], rows)
    def bar(_):
        start, steps = BAR
        rows = [['0', e(u['bar_start']), str(len(start)), ', '.join(link(i) for i in start)]]
        short = lambda b: re.sub(r'\s*\(.*\)$', '', d['ingredients'][b])
        rows += [[str(n), f'<strong>{e(short(b))}</strong>', str(total), ', '.join(link(i) for i in new) or '—']
                 for n, (b, total, new) in enumerate(steps, 1)]
        return table([u['th_rank'], u['th_bottle'], u['th_total'], u['th_new']], rows, 'bar')
    def where_(field):
        def f(arg):
            cs = [c for c in C[lang] if (arg in {m['id'] for m in c['ingredients']} if field == 'ingredients' else c[field] == arg)]
            if not cs: raise SystemExit(f'{where}: no recipe with {field} {arg}')
            return tiles(cs)
        return f
    def coll(k):
        if k not in COLL: raise SystemExit(f'{where}: unknown collection {k}')
        return f'<a href="{home}cocktails/{COLL[k]["slug"][lang]}/">{e(COLL[k][lang]["nav"])}</a>'
    def guide(k):
        if k not in GUIDE: raise SystemExit(f'{where}: unknown guide {k}')
        return f'<a href="{home}{GDIR[lang]}/{GUIDE[k]["slug"][lang]}/">{e(GUIDE[k][lang]["nav"])}</a>'
    fns = {'recipe': lambda a: link(ids(a)[0]), 'collection': coll, 'guide': guide, 'tiles': lambda a: tiles([BYID[lang][i] for i in ids(a)]),
           'tiles_ing': where_('ingredients'), 'tiles_glass': where_('glass'), 'tiles_method': where_('method'),
           'compare': compare, 'oz_table': oz_table, 'bar_ranking': bar}
    def sub(m):
        name, _, arg = m[1].partition(':')
        if name not in fns: raise SystemExit(f'{where}: unknown placeholder {{{{{m[1]}}}}}')
        return fns[name](arg)
    return re.sub(r'\{\{([\w]+(?::[^}]*)?)\}\}', sub, text)

def chips(items):
    """[(label, href)] → a row of link chips."""
    return ''.join(f'<a class="chip" href="{h}">{e(t)}</a>' for t, h in items)

def explore(lang, home, skip=None):
    """Every collection and guide, grouped: the 'more ways in' block at the end of lists and articles."""
    u = UI[lang]
    rows = [(u[f'grp_{g}'], [(x[lang]['nav'], f'{home}cocktails/{x["slug"][lang]}/') for x in COLLS if x['group'] == g and x['key'] != skip]) for g in GROUPS]
    rows += [(u[f'grp_{g}'], [(x[lang]['nav'], f'{home}{GDIR[lang]}/{x["slug"][lang]}/') for x in GUIDES if x['group'] == g and x['key'] != skip]) for g in GUIDE_GROUPS]
    return ''.join(f'<div class="chip-group"><p class="kicker">{t}</p><div class="chips">{chips(items)}</div></div>' for t, items in rows if items)

def app_box(lang):
    u = UI[lang]
    return f'''  <section class="col pad" aria-labelledby="app-h">
    <div class="r-app">
      <div>
        <h2 class="poster" id="app-h">{u["app_h2"]}</h2>
        <p class="body">{u["app_body"]}</p>
      </div>
      {store_button(u["download_short"])}
    </div>
  </section>
'''

BY_BASE = {lang: {} for lang in LANGS}
for lang in LANGS:
    for c in C[lang]: BY_BASE[lang].setdefault(c['base'], []).append(c)
N = len(recipes)
sitemap = []  # {lang: path} for each page
LD_TEXT = {'en': {'cocktail': 'Cocktail', 'free': 'Mocktail', 'yield': '1 drink'},
           'fr': {'cocktail': 'Cocktail', 'free': 'Cocktail sans alcool', 'yield': '1 verre'},
           'es': {'cocktail': 'Cóctel', 'free': 'Cóctel sin alcohol', 'yield': '1 vaso'}}
# Hands-on time per difficulty, for the Recipe schema. Nothing is cooked, so cookTime is zero.
PREP_TIME = {'facile': 'PT3M', 'moyen': 'PT5M', 'avance': 'PT8M'}

for lang in LANGS:
    u, d, P = UI[lang], DATA[lang], PREFIX[lang]
    L = d['labels']

    # ---------- assets/data.<lang>.js ----------
    data = {
        'cocktails': [{'id': c['id'], 'name': c['name'], 'tagline': c['tagline'], 'base': c['base'], 'color': c['color'],
                       'ing': [[m['id'], m.get('ml'), bool(m.get('optional'))] for m in c['ingredients']]} for c in C[lang]],
        'ingredients': d['ingredients'], 'base': L['base'], 'ui': u['js'],
    }
    write(f'assets/data.{lang}.js', '/* Generated by tools/build.py — do not edit. */\nwindow.DV = '
          + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';\n')

    # ---------- home ----------
    path, alt = f'/{P}', {l: f'/{PREFIX[l]}' for l in LANGS}
    up = up_for(path)
    faq = '\n'.join(f'    <details><summary><h3 class="poster">{q}</h3><span class="plus" aria-hidden="true">+</span></summary><p class="body">{a}</p></details>'
                    for q, a in u['faq'])
    library = '\n'.join(tile(c, lang, '') for c in C[lang]) + (
        f'\n<div class="tile end"><p class="poster">{u["thats_all"]}</p><p class="body">{u["cant_choose"]}</p>'
        f'<button type="button" class="pill" id="surprise">{u["surprise_me"]}</button></div>')
    values = {**{k: v for k, v in u.items() if isinstance(v, str)},
              'lib_count': u['lib_count'].format(n=N), 'lib_h2': u['lib_h2'].format(n=N),
              'store_button': store_button(u['cta_download']), 'library': library, 'faq': faq, 'ads': ads(lang, up),
              'swatches': ''.join(f'<i style="background:{c["color"]}"></i>' for c in C[lang][::4])}
    body = re.sub(r'\{\{(\w+)\}\}', lambda m: values[m[1]], HOME)
    app = {'@type': 'MobileApplication', '@id': f'{SITE}/#app', 'name': 'Dernier Verre', 'operatingSystem': 'iOS',
           'applicationCategory': 'LifestyleApplication', 'description': u['home_desc'], 'image': f'{SITE}/assets/icons/icon-1024.png',
           'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'CAD'}, 'downloadUrl': APP_STORE, 'installUrl': APP_STORE, 'author': {'@id': ORG['@id']}, 'publisher': {'@id': ORG['@id']}}
    graph = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'WebSite', '@id': f'{SITE}/#website', 'url': SITE + '/', 'name': 'Dernier Verre', 'inLanguage': lang, 'publisher': {'@id': ORG['@id']}},
        ORG, app,
        {'@type': 'FAQPage', 'url': SITE + path, 'inLanguage': lang, 'mainEntity': [
            {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in u['faq']]},
    ]}
    write(f'{P}index.html', head(lang, u['home_title'], u['home_desc'], path, alt, [graph], image=f'{SITE}/assets/og/{lang}/home.jpg')
          + body + foot(lang, up, (f'data.{lang}.js', 'site.js', 'home.js')))
    if lang == 'en': sitemap.append(alt)

    # ---------- one page per cocktail ----------
    for i, c in enumerate(C[lang]):
        path = f'/{P}cocktails/{c["id"]}/'
        alt = {l: f'/{PREFIX[l]}cocktails/{c["id"]}/' for l in LANGS}
        up = up_for(path)
        home = up + P
        base, glass = L['base'][c['base']], L['glass'][c['glass']]
        prev, nxt = C[lang][i - 1], C[lang][(i + 1) % N]
        s1, s2 = summary(c, lang)
        title = (u['recipe_title_free'] if c['base'] == 'sansAlcool' else u['recipe_title']).format(name=c['name'])
        img_w, img_s = f'{SITE}/assets/og/{lang}/{c["id"]}.jpg', f'{SITE}/assets/og/{lang}/{c["id"]}-1x1.jpg'
        recipe_ld = {
            '@context': 'https://schema.org', '@type': 'Recipe', 'name': c['name'], 'description': f'{s1} {c["description"]}',
            'image': [img_s, img_w], 'url': SITE + path, 'inLanguage': lang,
            'author': {'@type': 'Organization', 'name': 'Dernier Verre', 'url': SITE + '/'},
            'publisher': ORG,
            'recipeCategory': LD_TEXT[lang]['free' if c['base'] == 'sansAlcool' else 'cocktail'],
            'keywords': ', '.join([base] + [L['flavors'][f] for f in c['flavors']] + [L['occasions'][o][1] for o in c['occasions']]),
            'recipeYield': LD_TEXT[lang]['yield'],
            'prepTime': PREP_TIME[c['difficulty']], 'cookTime': 'PT0M', 'totalTime': PREP_TIME[c['difficulty']],
            'recipeIngredient': [f'{qty(m, lang)} {d["ingredients"][m["id"]]}' if ('ml' in m or 'count' in m) else f'{d["ingredients"][m["id"]]} — {qty(m, lang)}'
                                 for m in c['ingredients']],
            'recipeInstructions': [{'@type': 'HowToStep', 'position': j, 'text': s} for j, s in enumerate(c['steps'], 1)],
        }
        bcoll = BASE_COLL.get(c['base'])
        bc = crumbs([(u['home'], f'/{P}'), (u['nav_recipes'], f'/{P}cocktails/')]
                    + ([(bcoll[lang]['nav'], coll_path(bcoll, lang))] if bcoll else []) + [(c['name'], path)])
        links = chips([(x[lang]['nav'], f'{home}cocktails/{x["slug"][lang]}/') for x in IN_COLLS[c['id']]]
                      + [(x[lang]['nav'], f'{home}{GDIR[lang]}/{x["slug"][lang]}/') for x in IN_GUIDES[c['id']]])
        links = f'<nav class="c-links" aria-label="{u["in_recipe"]}"><p class="kicker">{u["in_recipe"]}</p><div class="chips">{links}</div></nav>' if links else ''
        twin = BYID[lang].get(TWIN.get(c['id']))
        twin = (f'<p class="r-twin"><a class="chip" href="{home}cocktails/{twin["id"]}/">'
                + e(u['twin_free' if twin['base'] == 'sansAlcool' else 'twin_original'].format(name=twin['name'])) + ' →</a></p>') if twin else ''
        more_link = (f'{home}cocktails/{bcoll["slug"][lang]}/', u['coll_all'].format(name=bcoll[lang]['nav'])) if bcoll else (f'{home}cocktails/', u['all_n'].format(n=N))

        facts = ''.join(f'<div class="fact"><p class="kicker">{k}</p><p class="poster">{e(v)}</p></div>' for k, v in [
            (u['strength'], L['strength'][c['strength']]), (u['difficulty'], L['difficulty'][c['difficulty']]), (u['method'], L['method'][c['method']])])
        tags = ''.join(f'<span class="tagpill">{o[0]} {e(o[1])}</span>' for o in (L['occasions'][x] for x in c['occasions']))
        tags += ''.join(f'<span class="tagpill">{e(L["flavors"][x])}</span>' for x in c['flavors'])
        ings = ''.join(
            f'<li class="ing-row"><span><span class="ing-name">{e(d["ingredients"][m["id"]])}</span>'
            + (f'<span class="opt">{u["optional"]}</span>' if m.get('optional') else '')
            + f'</span><span class="poster q"{qty_attrs(m, lang)}>{e(qty(m, lang))}</span></li>' for m in c['ingredients'])
        steps = ''.join(f'<li><span class="poster sn" aria-hidden="true">{j:02d}</span><span>{e(s)}</span></li>' for j, s in enumerate(c['steps'], 1))
        garnish = f'<p class="garnish"><b>{u["garnish"]}</b> {e(c["garnish"])}</p>' if c['garnish'] else ''
        same = [x for x in BY_BASE[lang][c['base']] if x is not c]
        if len(same) < 4:
            same += [x for x in C[lang][i + 1:] + C[lang][:i] if x not in same and x is not c][:4 - len(same)]
        more_title = u['more_with'].format(base=base.lower() if lang == 'en' else base) if len(BY_BASE[lang][c['base']]) > 1 else u['also_like']
        gw = u['glass']

        page = head(lang, title, meta_desc(c, lang), path, alt, [recipe_ld, bc], c['color'], img_w) + f'''
<main class="recipe" id="top">
  <nav class="col pad r-nav" aria-label="Breadcrumb">
    <a class="chip" href="{home}cocktails/">{u["back"]}</a>
    <span class="kicker">N° {c["n"]:02d} / {N}</span>
  </nav>

  <article>
  <div class="col pad">
    <header class="r-poster">
      <p class="kicker">{e(base)} · {e(glass)}</p>
      <h1 class="poster r-title">{e(c["name"])}</h1>
      <p class="lead">{e(c["tagline"])}</p>
      <div class="facts-row">{facts}</div>
      <div class="tags">{tags}</div>
    </header>
    <p class="r-answer">{e(s1)} {e(s2)}</p>
    <p class="r-desc">{e(c["description"])}</p>
    {twin}
    {links}
  </div>

  <div class="col pad r-grid">
    <section class="r-ing" aria-labelledby="ing-h">
      <div class="r-ing-head">
        <h2 class="poster" id="ing-h">{u["ingredients"]}</h2>
        <div class="seg" role="group" aria-label="{u["units"]}">
          <button type="button" data-unit="ml" aria-pressed="true">ml</button><button type="button" data-unit="oz" aria-pressed="false">oz</button>
        </div>
      </div>
      <div class="servings">
        <span class="poster" id="servings" aria-live="polite" data-one="{gw[0]}" data-many="{gw[1]}">1 {gw[0]}</span>
        <button type="button" class="circle" data-step="-1" aria-label="{u["fewer"]}">−</button>
        <button type="button" class="circle" data-step="1" aria-label="{u["more_glasses"]}">+</button>
      </div>
      <ul class="ing-list">{ings}</ul>
      {garnish}
    </section>

    <section class="r-steps" aria-labelledby="steps-h">
      <h2 class="poster" id="steps-h">{u["preparation"]}</h2>
      <ol class="step-list">{steps}</ol>
    </section>
  </div>
  </article>

  <section class="col pad" aria-labelledby="app-h">
    <div class="r-app">
      <div>
        <h2 class="poster" id="app-h">{u["app_h2"]}</h2>
        <p class="body">{u["app_body"]}</p>
      </div>
      {store_button(u["download_short"])}
    </div>
  </section>

  <section class="col r-more" aria-labelledby="more-h">
    <div class="pad r-more-head"><h2 class="kicker" id="more-h">{e(more_title)}</h2><a class="kicker" href="{more_link[0]}">{e(more_link[1])}</a></div>
    <div class="lib">{"".join(tile(x, lang, home) for x in same[:6])}</div>
  </section>

  <nav class="col pad r-pn" aria-label="{u["prev"]} / {u["next"]}">
    <a href="{home}cocktails/{prev["id"]}/" rel="prev"><span class="kicker">{u["prev"]}</span><span class="poster">{e(prev["name"])}</span></a>
    <a href="{home}cocktails/{nxt["id"]}/" rel="next" class="next"><span class="kicker">{u["next"]}</span><span class="poster">{e(nxt["name"])}</span></a>
  </nav>
</main>
''' + foot(lang, up, ('site.js', 'recipe.js'))
        write(f'{P}cocktails/{c["id"]}/index.html', page)
        if lang == 'en': sitemap.append(alt)

    # ---------- all recipes, grouped by spirit ----------
    path, alt = f'/{P}cocktails/', {l: f'/{PREFIX[l]}cocktails/' for l in LANGS}
    up = up_for(path)
    home = up + P
    order = [k for k in L['base'] if k in BY_BASE[lang]]
    groups = ''.join(f'''
  <section class="col r-group" id="{k}" aria-labelledby="g-{k}">
    <div class="pad r-more-head"><h2 class="kicker" id="g-{k}">{e(L["base"][k])}</h2>{f'<a class="kicker" href="{home}cocktails/{BASE_COLL[k]["slug"][lang]}/">{e(u["coll_all"].format(name=BASE_COLL[k][lang]["nav"]))}</a>' if k in BASE_COLL else f'<span class="kicker">{len(BY_BASE[lang][k])}</span>'}</div>
    <div class="lib">{"".join(tile(c, lang, home) for c in BY_BASE[lang][k])}</div>
  </section>''' for k in order)
    jump = ''.join(f'<a class="chip" href="#{k}">{e(L["base"][k])}</a>' for k in order)
    item_list = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': u['list_title'].format(n=N), 'url': SITE + path,
                 'inLanguage': lang, 'mainEntity': {'@type': 'ItemList', 'numberOfItems': N, 'itemListElement': [
                     {'@type': 'ListItem', 'position': c['n'], 'url': f'{SITE}/{P}cocktails/{c["id"]}/', 'name': c['name']} for c in C[lang]]}}
    bc = crumbs([(u['home'], f'/{P}'), (u['nav_recipes'], path)])
    write(f'{P}cocktails/index.html', head(lang, u['list_title'].format(n=N), u['list_desc'].format(n=N), path, alt, [item_list, bc],
          image=f'{SITE}/assets/og/{lang}/cocktails.jpg') + f'''
<main id="top">
  <section class="col pad r-hero">
    <p class="kicker">{u["list_kicker"].format(n=N)}</p>
    <h1 class="poster r-title list-title">{u["list_h1"]}</h1>
    <p class="lead">{u["list_lead"]}</p>
    <nav class="lib-filters jump" aria-label="{u["jump_label"]}">{jump}</nav>
  </section>
  {groups}
  <section class="col pad c-explore" aria-labelledby="explore-h">
    <h2 class="poster c-h2" id="explore-h">{u["explore_h2"]}</h2>
    {explore(lang, home)}
  </section>
</main>
''' + foot(lang, up, ('site.js', 'recipe.js')))
    if lang == 'en': sitemap.insert(1, alt)

    # ---------- collections: /cocktails/<slug>/ ----------
    for x in COLLS:
        alt = {l: coll_path(x, l) for l in LANGS}
        t, path = x[lang], alt[lang]
        up = up_for(path)
        home = up + P
        cs = [BYID[lang][i] for i in x['members']]
        faq = t.get('faq', [])
        where = f'collection {x["key"]} ({lang})'
        item_list = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': t['h1'].rstrip('.'), 'description': t['desc'], 'url': SITE + path,
                     'inLanguage': lang, 'isPartOf': {'@id': f'{SITE}/#website'}, 'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(cs), 'itemListElement': [
                         {'@type': 'ListItem', 'position': j, 'url': f'{SITE}/{P}cocktails/{c["id"]}/', 'name': c['name']} for j, c in enumerate(cs, 1)]}}
        ld = [item_list, crumbs([(u['home'], f'/{P}'), (u['nav_recipes'], f'/{P}cocktails/'), (t['nav'], path)])] + ([faq_ld(faq, path, lang)] if faq else [])
        image = f'{SITE}/assets/og/{lang}/c-{x["key"]}.jpg' if (ROOT / f'assets/og/{lang}/c-{x["key"]}.jpg').exists() else f'{SITE}/assets/og/{lang}/cocktails.jpg'
        write(f'{P}cocktails/{x["slug"][lang]}/index.html', head(lang, t['title'], t['desc'], path, alt, ld, image=image) + f'''
<main id="top">
  <section class="col pad r-hero">
    <a class="chip" href="{home}cocktails/">{u["back"]}</a>
    <p class="kicker">{u["coll_kicker"].format(n=len(cs))}</p>
    <h1 class="poster r-title c-title">{e(t["h1"])}</h1>
    <p class="lead c-lead">{t["lead"]}</p>
  </section>
  <section class="col" aria-label="{e(t["nav"])}">
    <div class="lib">{"".join(tile(c, lang, home, 'h2') for c in cs)}</div>
  </section>
  <article class="col pad doc c-doc">
{fill(t["body"], lang, home, where)}
{f'<h2>{u["faq_h2"]}</h2>' + faq_html(faq) if faq else ''}
  </article>
{app_box(lang)}  <section class="col pad c-explore" aria-labelledby="explore-h">
    <h2 class="poster c-h2" id="explore-h">{u["related"]}</h2>
    {explore(lang, home, skip=x["key"])}
  </section>
</main>
''' + foot(lang, up))
        if lang == 'en': sitemap.append(alt)

    # ---------- guides: /guides/<slug>/ ----------
    for x in GUIDES:
        t, alt = x[lang], {l: guide_path(x, l) for l in LANGS}
        path = alt[lang]
        up = up_for(path)
        home = up + P
        faq = t.get('faq', [])
        where = f'guide {x["key"]} ({lang})'
        hub = f'/{P}{GDIR[lang]}/'
        article = {'@context': 'https://schema.org', '@type': 'Article', 'headline': t['h1'].rstrip('.'), 'description': t['desc'], 'url': SITE + path,
                   'inLanguage': lang, 'datePublished': x.get('published', TODAY), 'dateModified': x.get('modified', x.get('published', TODAY)),
                   'author': ORG, 'publisher': ORG, 'isPartOf': {'@id': f'{SITE}/#website'},
                   'image': f'{SITE}/assets/og/{lang}/g-{x["key"]}.jpg' if (ROOT / f'assets/og/{lang}/g-{x["key"]}.jpg').exists() else f'{SITE}/assets/og/{lang}/home.jpg'}
        ld = [article, crumbs([(u['home'], f'/{P}'), (u['nav_guides'], hub), (t['nav'], path)])] + ([faq_ld(faq, path, lang)] if faq else [])
        kicker = u['compare_kicker'] if x['group'] == 'compare' else u['guide_kicker']
        write(f'{P}{GDIR[lang]}/{x["slug"][lang]}/index.html', head(lang, t['title'], t['desc'], path, alt, ld, image=article['image']) + f'''
<main id="top">
  <section class="col pad r-hero">
    <a class="chip" href="{home}{GDIR[lang]}/">← {u["nav_guides"]}</a>
    <p class="kicker">{kicker}</p>
    <h1 class="poster r-title c-title">{e(t["h1"])}</h1>
  </section>
  <article class="col pad doc">
<p class="lede">{t["lead"]}</p>
{fill(t["body"], lang, home, where)}
{f'<h2>{u["faq_h2"]}</h2>' + faq_html(faq) if faq else ''}
  </article>
{app_box(lang)}  <section class="col pad c-explore" aria-labelledby="explore-h">
    <h2 class="poster c-h2" id="explore-h">{u["related"]}</h2>
    {explore(lang, home, skip=x["key"])}
  </section>
</main>
''' + foot(lang, up, current=None))
        if lang == 'en': sitemap.append(alt)

    # ---------- guides hub: /guides/ ----------
    alt = {l: f'/{PREFIX[l]}{GDIR[l]}/' for l in LANGS}
    path = alt[lang]
    up = up_for(path)
    home = up + P
    cards = lambda g: ''.join(f'<li><a href="{home}{GDIR[lang]}/{x["slug"][lang]}/"><span class="poster">{e(x[lang]["nav"])}</span><span class="body">{x[lang]["lead"]}</span></a></li>'
                              for x in GUIDES if x['group'] == g)
    hub_list = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': u['guides_title'], 'url': SITE + path, 'inLanguage': lang,
                'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(GUIDES), 'itemListElement': [
                    {'@type': 'ListItem', 'position': j, 'url': SITE + guide_path(x, lang), 'name': x[lang]['nav']} for j, x in enumerate(GUIDES, 1)]}}
    write(f'{P}{GDIR[lang]}/index.html', head(lang, u['guides_title'], u['guides_desc'], path, alt, [hub_list, crumbs([(u['home'], f'/{P}'), (u['nav_guides'], path)])]) + f'''
<main id="top">
  <section class="col pad r-hero">
    <p class="kicker">{u["guide_kicker"]} · {len(GUIDES)}</p>
    <h1 class="poster r-title list-title">{u["guides_h1"]}</h1>
    <p class="lead c-lead">{u["guides_lead"]}</p>
  </section>
  {"".join(f'<section class="col pad g-group" aria-labelledby="gg-{g}"><h2 class="kicker" id="gg-{g}">{u[f"grp_{g}"]}</h2><ul class="g-list">{cards(g)}</ul></section>' for g in GUIDE_GROUPS if any(x['group'] == g for x in GUIDES))}
  <section class="col pad c-explore" aria-labelledby="explore-h">
    <h2 class="poster c-h2" id="explore-h">{u["explore_h2"]}</h2>
    {explore(lang, home)}
  </section>
</main>
''' + foot(lang, up, current='guides'))
    if lang == 'en': sitemap.append(alt)

    # ---------- privacy policy and support ----------
    for page, slugs in PAGES.items():
        alt = {l: f'/{PREFIX[l]}{slugs[l]}/' for l in LANGS}
        path = alt[lang]
        up = up_for(path)
        home = up + P
        faq = '\n'.join(f'<details><summary><h3 class="poster">{q}</h3><span class="plus" aria-hidden="true">+</span></summary><p class="body">{a}</p></details>'
                        for q, a in u['support_faq'])
        values = {'faq': f'<div class="faq">\n{faq}\n</div>', 'privacy': f'{home}{PAGES["privacy"][lang]}/'}
        body = re.sub(r'\{\{(\w+)\}\}', lambda m: values[m[1]], (ROOT / f'src/{page}.{lang}.html').read_text())
        updated = f'<p class="kicker doc-updated">{u["updated"].format(date=u["updated_date"])}</p>' if page == 'privacy' else ''
        ld = [crumbs([(u['home'], f'/{P}'), (u[f'{page}_h1'], path)])]
        if page == 'support':
            ld.append({'@context': 'https://schema.org', '@type': 'FAQPage', 'url': SITE + path, 'inLanguage': lang, 'mainEntity': [
                {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in u['support_faq']]})
        write(f'{P}{slugs[lang]}/index.html', head(lang, u[f'{page}_title'], u[f'{page}_desc'], path, alt, ld) + f'''
<main id="top">
  <section class="col pad r-hero">
    <h1 class="poster r-title doc-title">{u[f"{page}_h1"]}</h1>
    {updated}
  </section>
  <article class="col pad doc">
{body}  </article>
</main>
''' + foot(lang, up, current=page))
        if lang == 'en': sitemap.append(alt)

# ---------- 404 (one page for every language; served for any missing URL, so root-absolute links) ----------
en = UI['en']
others = [l for l in LANGS if l != 'en']
write('404.html', head('en', en['nf_title'], en['nf_desc'], '/404.html', {l: f'/{PREFIX[l]}' for l in LANGS}, noindex=True, base='/') + f'''
<main class="col pad r-hero" id="top" style="min-height:60vh">
  <p class="kicker">404</p>
  <h1 class="poster r-title">{en["nf_h1"]}</h1>
  <p class="lead">{en["nf_lead"]}</p>
  {"".join(f'<p class="lead" lang="{l}">{UI[l]["nf_lead"]}</p>' for l in others)}
  <p><a class="pill" href="/">{en["nf_back"]}</a> {" ".join(f'<a class="pill ghost" href="/{PREFIX[l]}" lang="{l}">{UI[l]["nf_back"]}</a>' for l in others)}</p>
</main>
''' + foot('en', '/'))

# ---------- sitemap with language alternates ----------
def url(alt, loc):
    alts = ''.join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{SITE}{p}"/>' for l, p in [*alt.items(), ('x-default', alt['en'])])
    return f'  <url><loc>{SITE}{loc}</loc><lastmod>{TODAY}</lastmod>{alts}</url>\n'
write('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
      + ''.join(url(alt, alt[l]) for alt in sitemap for l in LANGS) + '</urlset>\n')

# ---------- llms.txt: a plain summary for answer engines ----------
lines = ['# Dernier Verre', '', f'> {en["home_desc"]}', '',
         f'Dernier Verre is a free iPhone app by Wibeset (Quebec, Canada), available on the App Store ({APP_STORE}). It needs no account, works offline, keeps your bar on your phone, '
         f'and contains {N} cocktail recipes with exact measures in ml or oz, scalable from 1 to 12 glasses. '
         'Tick the ingredients you own and the app shows what you can make.', '',
         '## Pages', f'- [Home]({SITE}/): what the app does, FAQ',
         f'- [All {N} cocktail recipes]({SITE}/cocktails/)', f'- [Cocktail guides]({SITE}/guides/)', f'- [Support]({SITE}/support/): contact and help with the app',
         f'- [Privacy policy]({SITE}/privacy/): no account, no network, your bar stays on your iPhone',
         f'- [Version française]({SITE}/fr/)', f'- [Versión en español]({SITE}/es/)', '',
         '## FAQ'] + [f'- **{q}** {a}' for q, a in en['faq']] + ['', '## Collections'] + [
         f'- [{x["en"]["nav"]}]({SITE}{coll_path(x, "en")}): {x["en"]["desc"]}' for x in COLLS] + ['', '## Guides'] + [
         f'- [{x["en"]["nav"]}]({SITE}{guide_path(x, "en")}): {x["en"]["desc"]}' for x in GUIDES] + ['', '## Recipes'] + [
         f'- [{c["name"]}]({SITE}/cocktails/{c["id"]}/): {" ".join(summary(c, "en"))}' for c in C['en']] + ['']
write('llms.txt', '\n'.join(lines))

# ---------- misc ----------
write('site.webmanifest', json.dumps({
    'name': 'Dernier Verre', 'short_name': 'Dernier Verre', 'start_url': '/', 'scope': '/', 'display': 'standalone',
    'theme_color': '#F4F2EC', 'background_color': '#F4F2EC',
    'icons': [{'src': '/android-chrome-192x192.png', 'sizes': '192x192', 'type': 'image/png'},
              {'src': '/android-chrome-512x512.png', 'sizes': '512x512', 'type': 'image/png'},
              {'src': '/assets/icons/icon-maskable-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'maskable'},
              {'src': '/assets/icons/icon-maskable-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'}]}, indent=1) + '\n')
write('robots.txt', f'User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n')
write('CNAME', 'dernierverre.app\n')
write('.nojekyll', '')
print(f'Built {N} recipes, {len(COLLS)} collections, {len(GUIDES)} guides × {len(LANGS)} languages, home, recipe lists, privacy, support, 404, sitemap ({len(sitemap) * len(LANGS)} URLs), llms.txt.')
