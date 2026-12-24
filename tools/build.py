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
    data/stories/<id>.json the story behind each cocktail, every language: history, quote, trivia, FAQ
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
import html, json, re, subprocess, sys, unicodedata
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
         'support': {'en': 'support', 'fr': 'assistance', 'es': 'ayuda'},
         'about': {'en': 'about', 'fr': 'a-propos', 'es': 'acerca-de'}}
# "What can I make with what I have?": the full My bar tool, one page per language (assets/bar.js)
BAR_SLUG = {'en': 'my-bar', 'fr': 'mon-bar', 'es': 'mi-bar'}
APP_RELEASED = '2026-11-30'  # first App Store release
APP_STORE_NAME = 'Dernier Verre : Cocktails'  # the name on the App Store listing

sys.path.insert(0, str(ROOT / 'tools'))
import posters  # tools/posters.py: one illustrated poster per cocktail

recipes = json.loads((ROOT / 'data/recipes.json').read_text())
DATA = {lang: json.loads((ROOT / f'data/{lang}.json').read_text()) for lang in LANGS}
UI = json.loads((ROOT / 'data/ui.json').read_text())
TIMES = json.loads((ROOT / 'data/times.json').read_text())  # {id: {cook, wait}}, minutes on top of the hands-on time
HOME = (ROOT / 'src/home.html').read_text()
TODAY = date.today().isoformat()

# When each source file was first committed and last changed (YYYY-MM-DD), for sitemap lastmod and schema dates.
# Uncommitted changes count as today. The deploy workflow checks out the full history for this.
def _git_dates():
    first, last = {}, {}
    try:
        out = subprocess.run(['git', 'log', '--format=@%cs', '--name-only'], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        dirty = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=all'], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return first, last
    day = None
    for line in out.splitlines():
        if line.startswith('@'): day = line[1:]
        elif line:
            last.setdefault(line, day)  # newest commit comes first
            first[line] = day
    for line in dirty.splitlines():
        p = line[3:].split(' -> ')[-1].strip('"')
        last[p] = TODAY
        first.setdefault(p, TODAY)
    return first, last
FIRST, LAST = _git_dates()
def changed(*paths):
    """Last change of any of these source files (relative to the repo root)."""
    return max((LAST.get(p, TODAY) for p in paths), default=TODAY)
def created(*paths):
    return min((FIRST.get(p, TODAY) for p in paths), default=TODAY)

def _recipe_dates():
    """{id: last date its own recipe data changed}. recipes.json and the language files hold every cocktail, so the file date
    says nothing about one page: compare each cocktail's entry (and the ingredient names and labels it shows) from commit to commit."""
    ings = {r['id']: [m['id'] for m in r['ingredients']] for r in recipes}
    tags = {r['id']: [(k, r[k]) for k in ('base', 'glass', 'method', 'strength', 'difficulty')] + [(k, v) for k in ('flavors', 'occasions') for v in r[k]] for r in recipes}
    def entries(rel, text):
        x = json.loads(text)
        if rel == 'data/recipes.json': by_id = {r['id']: r for r in x}
        elif rel == 'data/times.json': by_id = x
        else: by_id = {i: [t, [x.get('ingredients', {}).get(m) for m in ings.get(i, ())],
                         [x.get('labels', {}).get(k, {}).get(v) for k, v in tags.get(i, ())]] for i, t in x.get('cocktails', {}).items()}
        return {i: json.dumps(t, ensure_ascii=False, sort_keys=True) for i, t in by_id.items()}
    out = {}
    git = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for rel in ('data/recipes.json', 'data/times.json', *(f'data/{lang}.json' for lang in LANGS)):
        newer, day = entries(rel, (ROOT / rel).read_text()), TODAY
        try:
            for line in [*git('log', '--format=%H %cs', '--', rel).splitlines(), None]:
                older = entries(rel, git('show', f'{line.split()[0]}:{rel}')) if line else {}
                for i in newer:
                    if newer[i] != older.get(i): out[i] = max(out.get(i, ''), day)
                if line: newer, day = older, line.split()[1]
        except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
            pass  # no history: the story file's date is used alone
    return out
RECIPE_CHANGED = _recipe_dates()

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

# Pure alcohol in one glass, estimated from typical bottle strengths. Optional ingredients count; dashes and rinses don't.
ABV = {**dict.fromkeys(('gin', 'vodka', 'rhumBlanc', 'rhumAmbre', 'cachaca', 'tequila', 'mezcal', 'bourbon', 'rye', 'scotch', 'cognac', 'pisco',
                        'whiskeyIrlandais', 'tripleSec'), .40),
       'chartreuse': .55, 'marasquin': .32, 'amaro': .30, 'amaretto': .28, 'campari': .25, 'liqueurCafe': .20, 'violette': .20, 'sureau': .20,
       'vermouthSec': .18, 'vermouthRouge': .16, 'cassis': .15, 'vinRouge': .13, 'champagne': .12, 'prosecco': .11, 'aperol': .11}
STANDARD_DRINK = 17.05  # ml of pure alcohol in a Canadian standard drink
def alcohol_ml(r): return sum(m.get('ml', 0) * ABV.get(m['id'], 0) for m in r['ingredients'])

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
    # "split": "alcohol" lists the drinks under one standard drink first ({n_low}), then the others ({n_long}).
    x['low'] = [i for i in x['members'] if alcohol_ml(next(r for r in recipes if r['id'] == i)) <= STANDARD_DRINK] if x.get('split') == 'alcohol' else []
    if x['low']: x['members'] = x['low'] + [i for i in x['members'] if i not in x['low']]
    num = lambda s: s.replace('{n}', str(n)).replace('{n_low}', str(len(x['low']))).replace('{n_long}', str(n - len(x['low'])))
    for lang in LANGS:
        x[lang] = {k: num(v) if isinstance(v, str) else [[num(a), num(b)] for a, b in v] if k == 'faq' else v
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

# ---------- stories (data/stories/<id>.json): history, quote, trivia and FAQ on each recipe page ----------
# {lang: {h2, origin, history: [p…], quote: {text, by, source?} | null, trivia: [s…], faq: [[q, a]…], sources: [s…]}}, plain text.
STORIES = {}
for p in sorted((ROOT / 'data/stories').glob('*.json')):
    x = json.loads(p.read_text())
    if p.stem not in IDS: raise SystemExit(f'data/stories/{p.name}: no cocktail with that id')
    for lang in LANGS:
        t = x.get(lang) or {}
        missing = [k for k in ('h2', 'origin', 'history', 'faq') if not t.get(k)]
        if missing: raise SystemExit(f'data/stories/{p.name}: {lang} is missing {", ".join(missing)}')
        q = t.get('quote')
        if q and not (q.get('text') and q.get('by')): raise SystemExit(f'data/stories/{p.name}: {lang} quote needs text and by')
        if any(not (isinstance(v, list) and len(v) == 2 and all(v)) for v in t.get('variations', [])):
            raise SystemExit(f'data/stories/{p.name}: {lang} variations must be [name, text] pairs')
        if any(not isinstance(v, str) or not v for v in t.get('tips', [])): raise SystemExit(f'data/stories/{p.name}: {lang} tips must be strings')
    STORIES[p.stem] = x
for i in sorted(IDS - set(STORIES)): print(f'warning: no story for {i} (data/stories/{i}.json)')
QUOTES = {'en': ('“', '”'), 'fr': ('« ', ' »'), 'es': ('«', '»')}

RAYS = '<svg viewBox="0 0 120 36" aria-hidden="true"><path d="M60 34 L28 8 M60 34 L44 2 M60 34 L60 0 M60 34 L76 2 M60 34 L92 8"/><path d="M10 34 H110"/></svg>'

def story_title(h2):
    """'Florence, around 1919' → 'Florence, <em>around 1919</em>', as on the posters."""
    head, sep, tail = h2.partition(', ')
    return f'{e(head)},<br> <em>{e(tail)}</em>' if sep and len(tail) <= 40 else e(h2)

def story_html(c, lang, u):
    t = STORIES.get(c['id'], {}).get(lang)
    if not t: return '', None
    q = t.get('quote')
    quote = (f'<figure class="r-quote">{RAYS}<blockquote><p>{QUOTES[lang][0]}{e(q["text"])}{QUOTES[lang][1]}</p></blockquote>'
             f'<figcaption>— {e(q["by"])}' + (f', <cite>{e(q["source"])}</cite>' if q.get('source') else '') + '</figcaption></figure>') if q else ''
    trivia = (f'<aside class="r-trivia" aria-labelledby="trivia-h"><h3 class="kicker" id="trivia-h">{u["story_trivia"]}</h3><ul>'
              + ''.join(f'<li>{e(x)}</li>' for x in t['trivia']) + '</ul></aside>') if t.get('trivia') else ''
    sources = (f'<p class="r-sources"><b>{u["story_sources"]}</b> ' + ' · '.join(e(x) for x in t['sources']) + '</p>') if t.get('sources') else ''
    faq = [(e(a), e(b)) for a, b in t['faq']]
    out = f'''
  <div class="band-bg">
  <section class="col pad r-story" aria-labelledby="story-h">
    <p class="kicker">{u["story_kicker"]}</p>
    <h2 class="poster" id="story-h">{story_title(t["h2"])}</h2>
    <div class="r-story-body">{"".join(f'<p>{e(x)}</p>' for x in t["history"])}</div>
    {quote}
    {trivia}
    {sources}
  </section>
  </div>

  <section class="col pad r-faq" aria-labelledby="rfaq-h">
    <h2 class="kicker" id="rfaq-h">{u["faq_about"].format(name=e(c["name"]))}</h2>
    {faq_html(faq)}
  </section>
'''
    return out, faq

def a_an(name):
    return 'an' if name[:1].upper() in 'AEIOU' else 'a'

def practice_html(c, lang, u):
    """Tips and variations from the story file, right after the steps."""
    t = STORIES.get(c['id'], {}).get(lang) or {}
    fmt = lambda s: s.format(name=c['name'], a=a_an(c['name']))
    out = ''
    if t.get('tips'):
        out += (f'<section class="r-tips" aria-labelledby="tips-h"><h2 class="r-h2" id="tips-h">{e(fmt(u["tips_h2"]))}</h2><ul>'
                + ''.join(f'<li>{e(x)}</li>' for x in t['tips']) + '</ul></section>')
    if t.get('variations'):
        out += (f'<section class="r-var" aria-labelledby="var-h"><h2 class="r-h2" id="var-h">{e(fmt(u["variations_h2"]))}</h2><dl>'
                + ''.join(f'<div><dt>{e(a)}</dt><dd>{e(b)}</dd></div>' for a, b in t['variations']) + '</dl></section>')
    return out
BASE_COLL ={x['match']['base'][0]: x for x in COLLS if x['group'] == 'base' and list(x['match']) == ['base'] and len(x['match']['base']) == 1}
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
def ounces(v, lang):
    """Quarter ounces, like a jigger, unless that would change the dose by more than 10%: then thirds and sixths (5 ml = ⅙ oz)."""
    if abs(round(v * 4) / 4 - v) <= v * .1001: return fraction(v, lang)
    whole, part = divmod(round(v * 12), 12)
    part = {2: '⅙', 4: '⅓', 8: '⅔', 10: '⅚'}.get(part)
    return fraction(v, lang) if not part else f'{whole} {part}' if whole else part
def qty(m, lang, servings=1, unit='ml'):
    U = DATA[lang]['units']
    if 'ml' in m:
        t = m['ml'] * servings
        return f'{decimal(t, lang)} ml' if unit == 'ml' else f'{ounces(t / 30, lang)} oz'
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
ORG = {'@type': 'Organization', '@id': f'{SITE}/#wibeset', 'name': 'Wibeset', 'url': 'https://wibeset.ca',
       'description': 'A small studio in Saguenay, Quebec, that builds web and mobile apps, including Dernier Verre.',
       'address': {'@type': 'PostalAddress', 'addressLocality': 'Saguenay', 'addressRegion': 'QC', 'addressCountry': 'CA'}}
ORG_REF = {'@type': 'Organization', '@id': ORG['@id'], 'name': ORG['name'], 'url': ORG['url']}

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
        f'      <a class="ad rv" href="{fr if lang == "fr" else en}">'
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
# Jost (titles, labels) and Cormorant Garamond (text, roman and italic), variable, SIL OFL (assets/fonts/*-OFL.txt).
FONT_RANGES = {
    'latin-ext': 'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C4,U+2113,U+2C60-2C7F,U+A720-A7FF',
    'latin': 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD',
}
FONT_FILES = [('Jost', 'normal', '300 600', 'jost'), ('Cormorant Garamond', 'normal', '400 600', 'cormorant'),
              ('Cormorant Garamond', 'italic', '400 500', 'cormorant-italic')]
def fonts(up):
    return ''.join(f"@font-face{{font-family:'{fam}';font-style:{style};font-weight:{weight};font-display:swap;"
                   f"src:url({up}assets/fonts/{file}-{subset}.woff2) format('woff2');unicode-range:{rng}}}"
                   for fam, style, weight, file in FONT_FILES for subset, rng in FONT_RANGES.items())

def up_for(path):
    """Relative prefix from a page's URL path back to the site root."""
    return '../' * (path.strip('/').count('/') + 1) if path.strip('/') else ''

def head(lang, title, desc, path, alt, extra=(), color=None, image=None, noindex=False, base=None):
    """alt: {lang: path} — the same page in each language."""
    u = UI[lang]
    if len(title) > 60 and title.endswith(' — Dernier Verre'):
        title = title[:-len(' — Dernier Verre')]  # search results cut long titles: keep the words that say what the page is
    up = base if base is not None else up_for(path)
    theme = '#F6F2EA'
    style = ''
    image = image or f'{SITE}/assets/og/{lang}/home.jpg'
    links = '' if noindex else (f'<link rel="canonical" href="{SITE}{path}">\n'
             + ''.join(f'<link rel="alternate" hreflang="{l}" href="{SITE}{p}">\n' for l, p in alt.items())
             + f'<link rel="alternate" hreflang="x-default" href="{SITE}{alt["en"]}">\n')
    ld = ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>\n' for x in extra)
    cur = lambda l: ' aria-current="true"' if l == lang else ''
    switch = ('<span class="langs">' + '<span aria-hidden="true">·</span>'.join(
        f'<a href="{up}{alt[l].lstrip("/") or "./"}" hreflang="{l}" lang="{l}"{cur(l)}>{l.upper()}</a>' for l in LANGS) + '</span>')
    alternates = ''.join(f'<meta property="og:locale:alternate" content="{UI[l]["locale"]}">\n' for l in LANGS if l != lang)
    home = up + PREFIX[lang]
    seg = path.strip('/').split('/')
    kind = 'article' if len(seg) >= 2 and ((seg[-2] == 'cocktails' and seg[-1] in IDS) or seg[-2] in GDIR.values()) else 'website'
    robots = '<meta name="robots" content="noindex">\n' if noindex else '<meta name="robots" content="max-image-preview:large">\n'
    return f'''<!doctype html>
<html lang="{lang}"{style}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{robots}<meta name="theme-color" content="{theme}" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#14110E" media="(prefers-color-scheme: dark)">
<script>{THEME_JS}</script>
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
<link rel="preload" href="{up}assets/fonts/jost-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{up}assets/fonts/cormorant-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{up}assets/fonts/cormorant-italic-latin.woff2" as="font" type="font/woff2" crossorigin>
<style>{fonts(up)}{CSS}</style>
{ld}</head>
<body>
<script>document.documentElement.classList.add('js')</script>
<a class="skip" href="#top">{u['skip']}</a>
<header class="site">
  <div class="col pad">
    <a href="{home or './'}" class="logo" aria-label="Dernier Verre — {e(u['home'])}">Dernier Verre</a>
    <nav class="main" aria-label="Sections">
      <a href="{home}cocktails/">{u['carte']}</a>
      <a href="{home}{GDIR[lang]}/">{u['nav_guides']}</a>
      <a href="{home}{BAR_SLUG[lang]}/">{u['nav_bar']}</a>
      <a href="{home}#faq">{u['faq_h2']}</a>
    </nav>
    {switch}
    <button class="theme" type="button" aria-pressed="false" aria-label="{u['theme_dark']}" title="{u['theme_dark']}">{THEME_ICONS}</button>
    <a class="pill" href="#download">{u['get_app']}</a>
  </div>
</header>
'''

# Dark mode. Before the first paint, apply the choice saved by the header button (else the system's);
# the button flips it and saves it. The two theme-color metas follow the choice too.
THEME_JS = ("(()=>{const r=document.documentElement,m=matchMedia('(prefers-color-scheme: dark)'),"
            "k='dv-theme',c={light:'#F6F2EA',dark:'#14110E'};"
            "let s=null;try{s=localStorage.getItem(k)}catch(e){}"
            "const cur=()=>r.dataset.theme||(m.matches?'dark':'light');"
            "const set=t=>{if(t)r.dataset.theme=t;"
            "document.querySelectorAll('meta[name=theme-color]').forEach(x=>{if(t)x.content=c[t]});"
            "const b=document.querySelector('.theme');if(b)b.setAttribute('aria-pressed',cur()==='dark')};"
            "if(s==='light'||s==='dark')r.dataset.theme=s;"
            "addEventListener('DOMContentLoaded',()=>{set(r.dataset.theme);m.addEventListener('change',()=>set(r.dataset.theme))});"
            "addEventListener('click',e=>{if(!e.target.closest('.theme'))return;"
            "const t=cur()==='dark'?'light':'dark';try{localStorage.setItem(k,t)}catch(e){}set(t)})})()")
THEME_ICONS = ('<svg class="sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/>'
               '<path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1"/></svg>'
               '<svg class="moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/></svg>')

# The emblem from the posters: rays rising from the rim of a glass.
EMBLEM = '<svg viewBox="0 0 120 60" aria-hidden="true"><path d="M60 58 L14 20 M60 58 L28 8 M60 58 L46 2 M60 58 L60 0 M60 58 L74 2 M60 58 L92 8 M60 58 L106 20"/><path d="M4 58 H116"/><circle cx="60" cy="58" r="10"/></svg>'

def foot(lang, up, scripts=('site.js',), current=None):
    u, home = UI[lang], up + PREFIX[lang]
    cur = lambda k: ' aria-current="page"' if k == current else ''
    js = ''.join(f'<script src="{up}assets/{s}" defer></script>\n' for s in scripts)
    store = f'<li><a href="{APP_STORE}">App Store</a></li>' if APP_STORE else ''
    cur_lang = lambda l: ' aria-current="true"' if l == lang else ''
    col = lambda title, links: f'<div><p class="kicker">{title}</p><ul>{"".join(links)}</ul></div>'
    langs = [f'<li><a href="{up}{PREFIX[l]}" hreflang="{l}" lang="{l}"{cur_lang(l)}>{UI[l]["lang_name"]}</a></li>' for l in LANGS]
    return f'''<footer class="site" id="download">
  <div class="col pad foot-top">
    {EMBLEM}
    <a href="{home or './'}" class="foot-word">Dernier Verre</a>
    <p class="foot-tag">{u['tagline']}</p>
    {store_button(u['cta_download'], 'pill accent')}
  </div>
  <nav class="col pad foot-cols" aria-label="Footer">
    {col(u['carte'], [f'<li><a href="{home}cocktails/"{cur("list")}>{e(u["all_n_short"].format(n=N))}</a></li>',
                      f'<li><a href="{home}cocktails/{COLL["mocktails"]["slug"][lang]}/">{e(COLL["mocktails"][lang]["nav"])}</a></li>',
                      f'<li><a href="{home}{BAR_SLUG[lang]}/"{cur("bar")}>{u["nav_bar"]}</a></li>'])}
    {col(u['nav_guides'], [f'<li><a href="{home}{GDIR[lang]}/"{cur("guides")}>{u["guides_all"]}</a></li>',
                           f'<li><a href="{home}{GDIR[lang]}/{GUIDE["home-bar"]["slug"][lang]}/">{e(GUIDE["home-bar"][lang]["nav"])}</a></li>',
                           f'<li><a href="{home}{GDIR[lang]}/{GUIDE["techniques"]["slug"][lang]}/">{e(GUIDE["techniques"][lang]["nav"])}</a></li>'])}
    {col(u['foot_app'], [store, f'<li><a href="{home}{PAGES["about"][lang]}/"{cur("about")}>{u["nav_about"]}</a></li>',
                         f'<li><a href="{home}{PAGES["support"][lang]}/"{cur("support")}>{u["nav_support"]}</a></li>',
                         f'<li><a href="{home}{PAGES["privacy"][lang]}/"{cur("privacy")}>{u["nav_privacy"]}</a></li>'])}
    {col(u['foot_langs'], langs)}
  </nav>
  <div class="col pad legal">
    <span>© <span id="year">{date.today().year}</span> Dernier Verre</span>
    <span class="credit">{u['credit'].replace('{heart}', HEART)}</span>
    <span>{u['fact1']} · {u['fact4']}</span>
    <span>{u['drink_resp']}</span>
  </div>
</footer>
{js}</body>
</html>
'''

def assets_up(home, lang):
    """The way back to the site root from a page whose home link is `home`."""
    return home[:len(home) - len(PREFIX[lang])] if PREFIX[lang] and home.endswith(PREFIX[lang]) else home

def poster_img(c, lang, up, cls='', lazy=True, alt=''):
    klass = f' class="{cls}"' if cls else ''
    lazy = ' loading="lazy" decoding="async"' if lazy else ''
    return f'<img{klass} src="{up}assets/posters/{c["id"]}.svg" width="300" height="400" alt="{e(alt)}"{lazy}>'

def tile(c, lang, home, heading='h3', up=None):
    """A poster in the gallery: the illustration, its name and number, its tagline.
    `home` leads to the language's home page, `up` to the site root (worked out from `home` if omitted)."""
    return (f'<a class="tile" href="{home}cocktails/{c["id"]}/" data-base="{c["base"]}">'
            + poster_img(c, lang, assets_up(home, lang) if up is None else up)
            + f'<span class="tile-meta"><{heading} class="tile-name">{e(c["name"])}</{heading}><span class="tile-n">N° {c["n"]:02d}</span></span>'
            f'<span class="tile-tag">{e(c["tagline"])}</span></a>')

def crumbs(items):
    return {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i, 'name': n, 'item': SITE + p} for i, (n, p) in enumerate(items, 1)]}

CHECK = '--check' in sys.argv  # validate data and render everything, but write nothing
def write(rel, text):
    if CHECK: return
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)

def faq_items(items, indent=''):
    """Questions and answers, always visible (no accordion): readers and search engines see every answer."""
    return '\n'.join(f'{indent}<div class="qa"><h3 class="poster">{q}</h3><p class="body">{a}</p></div>' for q, a in items)

def faq_html(items):
    return '<div class="faq">\n' + faq_items(items) + '\n</div>'

def faq_ld(items, path, lang):
    strip = lambda s: re.sub(r'<[^>]+>', '', s)
    return {'@context': 'https://schema.org', '@type': 'FAQPage', 'url': SITE + path, 'inLanguage': lang, 'mainEntity': [
        {'@type': 'Question', 'name': strip(q), 'acceptedAnswer': {'@type': 'Answer', 'text': strip(a)}} for q, a in items]}

# The bottles to buy first: greedy, each step adds the bottle that unlocks the most recipes.
# Fresh juices, syrups, sodas, herbs, eggs and the like are assumed to be in the kitchen.
BOTTLES = {'gin', 'vodka', 'rhumBlanc', 'rhumAmbre', 'cachaca', 'tequila', 'mezcal', 'bourbon', 'rye', 'scotch', 'cognac', 'pisco',
           'absinthe', 'tripleSec', 'campari', 'aperol', 'liqueurCafe', 'amaretto', 'chartreuse', 'marasquin', 'violette', 'cassis',
           'sureau', 'amaro', 'vermouthRouge', 'vermouthSec', 'champagne', 'angostura', 'orangeBitters', 'peychaud', 'whiskeyIrlandais', 'vinRouge'}
SAME_BOTTLE = {'prosecco': 'champagne'}
# Groups on the My bar page, in this order. Anything not listed is kitchen and mixers.
CATEGORIES = {'spirits': {'gin', 'vodka', 'rhumBlanc', 'rhumAmbre', 'cachaca', 'tequila', 'mezcal', 'bourbon', 'rye', 'scotch', 'cognac', 'pisco',
                          'absinthe', 'whiskeyIrlandais', 'irishWhiskey', 'brandy', 'rhumEpice'},
              'liqueurs': {'tripleSec', 'campari', 'aperol', 'liqueurCafe', 'amaretto', 'chartreuse', 'marasquin', 'violette', 'cassis', 'sureau',
                           'amaro', 'angostura', 'orangeBitters', 'peychaud'},
              'wine': {'vermouthRouge', 'vermouthSec', 'prosecco', 'champagne', 'vinRouge', 'cava'},
              'zero': {'ginSansAlcool', 'amerSansAlcool', 'mousseuxSansAlcool'}}
CAT_ORDER = ('spirits', 'liqueurs', 'wine', 'zero', 'kitchen')
def category(i):
    return next((k for k, ids in CATEGORIES.items() if i in ids), 'kitchen')
USED = sorted({m['id'] for r in recipes for m in r['ingredients']})  # any dry sparkling wine does for both
_unlisted = {i for i in USED if category(i) in ('spirits', 'liqueurs', 'wine') and SAME_BOTTLE.get(i, i) not in BOTTLES}
if _unlisted: raise SystemExit(f'build.py: add {_unlisted} to BOTTLES, or their drinks count as needing no bottle')
def bar_ranking(steps=12):
    # Drinks made with an alcohol-free gin, bitter or sparkling wine need a bottle too, but not one from this list: leave them out.
    need = {r['id']: {SAME_BOTTLE.get(i, i) for i in req} & BOTTLES for r in recipes
            for req in [{m['id'] for m in r['ingredients'] if not m.get('optional')}] if not any(category(i) == 'zero' for i in req)}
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
    {{compare:id,id}} side-by-side table · {{oz_table}} oz → ml table · {{bar_ranking}} the bottles to buy first
    {{alcohol_table:collection}} pure alcohol per glass, weakest first"""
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
    def alcohol_table(key):
        cs = sorted((BYID[lang][i] for i in COLL[key]['members']), key=alcohol_ml)
        return table([u['th_cocktail'], u['th_alcohol'], u['th_standard']],
                     [[link(c['id']), f'{alcohol_ml(c):.0f} ml', decimal(alcohol_ml(c) / STANDARD_DRINK, lang)] for c in cs])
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
           'compare': compare, 'oz_table': oz_table, 'bar_ranking': bar, 'alcohol_table': alcohol_table}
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
    <div class="app-box">
      <div>
        <h2 class="poster" id="app-h">{u["app_h2"]}</h2>
        <p class="body">{u["app_body"]}</p>
      </div>
      {store_button(u["download_short"])}
    </div>
  </section>
'''

BY_BASE = {lang: {} for lang in LANGS}
HERO_TRIO = ('manhattan', 'negroni', 'french-75')  # the posters fanned out in the home hero
for lang in LANGS:
    for c in C[lang]: BY_BASE[lang].setdefault(c['base'], []).append(c)
N = len(recipes)
N_FREE = sum(r['base'] == 'sansAlcool' for r in recipes)
def counts(v):
    """{N} and {N_free} in ui.json: the number of recipes and of alcohol-free ones, so the copy never goes stale."""
    if isinstance(v, str): return v.replace('{N}', str(N)).replace('{N_free}', str(N_FREE))
    if isinstance(v, list): return [counts(x) for x in v]
    if isinstance(v, dict): return {k: counts(x) for k, x in v.items()}
    return v
UI = counts(UI)
sitemap = []  # ({lang: path}, lastmod) for each page
ALL_DATA = [p for p in LAST if p.startswith(('data/', 'src/'))]
SITE_CHANGED = changed(*ALL_DATA) if ALL_DATA else TODAY
LD_TEXT = {'en': {'cocktail': 'Cocktail', 'free': 'Mocktail', 'yield': '1 drink'},
           'fr': {'cocktail': 'Cocktail', 'free': 'Cocktail sans alcool', 'yield': '1 verre'},
           'es': {'cocktail': 'Cóctel', 'free': 'Cóctel sin alcohol', 'yield': '1 vaso'}}
# Hands-on minutes per difficulty, for the Recipe schema. data/times.json adds cooking and waiting (chilling) time where there is some.
PREP_TIME = {'facile': 3, 'moyen': 5, 'avance': 8}
if set(TIMES) - IDS: raise SystemExit(f'data/times.json: unknown recipes {set(TIMES) - IDS}')
def iso(minutes):
    h, m = divmod(minutes, 60)
    return 'PT' + (f'{h}H' if h else '') + (f'{m}M' if m or not h else '')
def times(c):
    prep, extra = PREP_TIME[c['difficulty']], TIMES.get(c['id'], {})
    cook = extra.get('cook', 0)
    return {'prepTime': iso(prep), 'cookTime': iso(cook), 'totalTime': iso(prep + cook + extra.get('wait', 0))}

for lang in LANGS:
    u, d, P = UI[lang], DATA[lang], PREFIX[lang]
    L = d['labels']

    # ---------- assets/data.<lang>.js ----------
    data = {
        'cocktails': [{'id': c['id'], 'name': c['name'], 'tagline': c['tagline'], 'base': c['base'], 'color': c['color'],
                       'ing': [[m['id'], m.get('ml'), bool(m.get('optional'))] for m in c['ingredients']]} for c in C[lang]],
        'ingredients': d['ingredients'], 'base': L['base'], 'ui': u['js'],
        'cat': {i: category(i) for i in USED},
    }
    if lang == 'en':  # the posters are the same in every language
        for i, r in enumerate(recipes):
            write(f'assets/posters/{r["id"]}.svg', posters.render(r, i) + '\n')
    write(f'assets/data.{lang}.js', '/* Generated by tools/build.py — do not edit. */\nwindow.DV = '
          + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';\n')

    # ---------- home ----------
    path, alt = f'/{P}', {l: f'/{PREFIX[l]}' for l in LANGS}
    up = up_for(path)
    faq = faq_items(u['faq'], '    ')
    library = '\n'.join(tile(c, lang, '', up=up) for c in C[lang]) + (
        f'\n<div class="tile end"><p class="poster">{u["thats_all"]}</p><p class="body">{u["cant_choose"]}</p>'
        f'<button type="button" class="pill" id="surprise">{u["surprise_me"]}</button></div>')
    trio = [BYID[lang][i] for i in HERO_TRIO]  # left, centre, right
    trio_html = ''.join(f'      {poster_img(c, lang, up, cls, lazy=False, alt=u["poster_alt"].format(name=c["name"]))}\n'
                        for c, cls in zip(trio, ('l', 'c', 'r')))
    trio_html += f'      <figcaption class="kicker muted">{" · ".join(e(c["name"]) for c in trio)}</figcaption>'
    values = {**{k: v for k, v in u.items() if isinstance(v, str)},
              'lib_count': u['lib_count'].format(n=N), 'hero_browse': u['hero_browse'].format(n=N),
              'bar_slug': BAR_SLUG[lang], 'n': str(N), 'n_free': str(sum(c['base'] == 'sansAlcool' for c in C[lang])),
              'store_button': store_button(u['cta_download']), 'library': library, 'faq': faq, 'ads': ads(lang, up),
              'trio': trio_html}
    body = re.sub(r'\{\{(\w+)\}\}', lambda m: values[m[1]], HOME)
    # No aggregateRating: add one only from real App Store ratings, never estimated.
    app = {'@type': 'MobileApplication', '@id': f'{SITE}/#app', 'name': 'Dernier Verre', 'alternateName': APP_STORE_NAME, 'operatingSystem': 'iOS',
           'applicationCategory': 'LifestyleApplication', 'applicationSubCategory': 'Food & Drink', 'description': u['home_desc'],
           'image': f'{SITE}/assets/icons/icon-1024.png', 'datePublished': APP_RELEASED, 'inLanguage': list(LANGS),
           'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'CAD'}, 'downloadUrl': APP_STORE, 'installUrl': APP_STORE,
           'sameAs': [APP_STORE] if APP_STORE else [], 'author': {'@id': ORG['@id']}, 'publisher': {'@id': ORG['@id']}}
    graph = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'WebSite', '@id': f'{SITE}/{P}#website', 'url': f'{SITE}/{P}', 'name': 'Dernier Verre', 'alternateName': u['site_alt'],
         'inLanguage': lang, 'publisher': {'@id': ORG['@id']}, 'about': {'@id': f'{SITE}/#app'}},
        ORG, app,
        {'@type': 'FAQPage', 'url': SITE + path, 'inLanguage': lang, 'mainEntity': [
            {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in u['faq']]},
    ]}
    write(f'{P}index.html', head(lang, u['home_title'], u['home_desc'], path, alt, [graph], image=f'{SITE}/assets/og/{lang}/home.jpg')
          + body + foot(lang, up, (f'data.{lang}.js', 'site.js', 'home.js')))
    if lang == 'en': sitemap.append((alt, SITE_CHANGED))

    # ---------- one page per cocktail ----------
    for i, c in enumerate(C[lang]):
        path = f'/{P}cocktails/{c["id"]}/'
        alt = {l: f'/{PREFIX[l]}cocktails/{c["id"]}/' for l in LANGS}
        up = up_for(path)
        home = up + P
        base, glass = L['base'][c['base']], L['glass'][c['glass']]
        prev, nxt = C[lang][i - 1], C[lang][(i + 1) % N]
        s1, s2 = summary(c, lang)
        free = c['base'] == 'sansAlcool'
        named_free = free and re.search(r'sans alcool|sin alcohol|alcohol-free|virgin|zero|\b0 ?%', c['name'], re.I)
        title = (u['recipe_title_named'] if named_free else u['recipe_title_free'] if free else u['recipe_title']).format(name=c['name'])
        img_w = f'{SITE}/assets/og/{lang}/{c["id"]}.jpg'
        # Recipe images show the drink: the poster illustration in the three ratios Google asks for (tools/images.py).
        shots = [f'assets/og/recipe/{c["id"]}-{r}.jpg' for r in ('1x1', '4x3', '16x9')]
        images = [f'{SITE}/{s}' for s in shots if (ROOT / s).exists()] or [f'{SITE}/assets/og/{lang}/{c["id"]}-1x1.jpg', img_w]
        story_file = f'data/stories/{c["id"]}.json'
        modified = max(changed(story_file), RECIPE_CHANGED.get(c['id'], ''))
        recipe_ld = {
            '@context': 'https://schema.org', '@type': 'Recipe', 'name': c['name'], 'description': f'{s1} {c["description"]}',
            'image': images, 'url': SITE + path, 'inLanguage': lang,
            'datePublished': created(story_file), 'dateModified': modified,
            'author': ORG_REF, 'publisher': ORG_REF,
            'recipeCategory': LD_TEXT[lang]['free' if c['base'] == 'sansAlcool' else 'cocktail'],
            'keywords': ', '.join([base] + [L['flavors'][f] for f in c['flavors']] + [L['occasions'][o][1] for o in c['occasions']]),
            'recipeYield': LD_TEXT[lang]['yield'],
            **times(c),
            'recipeIngredient': [f'{qty(m, lang)} {d["ingredients"][m["id"]]}' if ('ml' in m or 'count' in m)
                                 else f'{d["ingredients"][m["id"]]}, {qty(m, lang)[:1].lower()}{qty(m, lang)[1:]}' for m in c['ingredients']],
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

        facts = ''.join(f'<div class="fact"><dt>{k}</dt><dd>{e(v)}</dd></div>' for k, v in [
            (u['strength'], L['strength'][c['strength']]), (u['difficulty'], L['difficulty'][c['difficulty']]), (u['method'], L['method'][c['method']])])
        tags = ''.join(f'<span class="tagpill">{o[0]} {e(o[1])}</span>' for o in (L['occasions'][x] for x in c['occasions']))
        tags += ''.join(f'<span class="tagpill">{e(L["flavors"][x])}</span>' for x in c['flavors'])
        ings = ''.join(
            f'<li class="ing-row"><span><span class="ing-name">{e(d["ingredients"][m["id"]])}</span>'
            + (f'<span class="opt">{u["optional"]}</span>' if m.get('optional') else '')
            + f'</span><span class="dots" aria-hidden="true"></span><span class="q"{qty_attrs(m, lang)}>{e(qty(m, lang))}</span></li>' for m in c['ingredients'])
        steps = ''.join(f'<li><span class="sn" aria-hidden="true">{j:02d}</span><span>{e(s)}</span></li>' for j, s in enumerate(c['steps'], 1))
        garnish = f'<p class="garnish"><b>{u["garnish"]}</b> {e(c["garnish"])}</p>' if c['garnish'] else ''
        same = [x for x in BY_BASE[lang][c['base']] if x is not c]
        if len(same) < 4:
            same += [x for x in C[lang][i + 1:] + C[lang][:i] if x not in same and x is not c][:4 - len(same)]
        lower_first = lambda s: s if s[:2].isupper() else s[:1].lower() + s[1:]  # "Gin cocktails" → "gin cocktails", but not "IPA"
        more_title = (u['more_coll'].format(nav=lower_first(bcoll[lang]['nav'])) if bcoll else
                      u['more_with'].format(base=base.lower() if lang == 'en' else base)) if len(BY_BASE[lang][c['base']]) > 1 else u['also_like']
        gw = u['glass']
        story, story_faq = story_html(c, lang, u)
        page_ld = [recipe_ld, bc] + ([faq_ld(story_faq, path, lang)] if story_faq else [])

        story_h2 = STORIES.get(c['id'], {}).get(lang, {}).get('h2', '')
        caption = u['poster_n'].format(n=f'{c["n"]:02d}') + (f' · {e(story_h2)}' if story_h2 and len(story_h2) <= 36 else '')
        crumb_coll = f'<span aria-hidden="true">/</span><a href="{home}cocktails/{bcoll["slug"][lang]}/">{e(bcoll[lang]["nav"])}</a>' if bcoll else ''
        app_inner = f'<p><em>{u["app_in"]}</em> {u["app_teaser"]}</p><span class="go">{APPLE} App Store →</span>'
        app_link = f'<a class="r-app" href="{APP_STORE}" data-appstore>{app_inner}</a>' if APP_STORE else f'<div class="r-app">{app_inner}</div>'
        hn = lambda k: e(u[k].format(name=c['name'], a=a_an(c['name'])))
        h1_suffix = (f'<span class="sr">: </span>{e(u["recipe_h1"][1:].strip())}' if u['recipe_h1'].startswith(':') else f' {e(u["recipe_h1"])}')
        units = '<button type="button" data-unit="ml" aria-pressed="true">ml</button>' + (
            '<button type="button" data-unit="cl" aria-pressed="false">cl</button>' if lang in COMMA else '') + '<button type="button" data-unit="oz" aria-pressed="false">oz</button>'

        page = head(lang, title, meta_desc(c, lang), path, alt, page_ld, None, img_w) + f'''
<main class="recipe" id="top">
  <nav class="col pad crumbs" aria-label="{u["crumbs_label"]}">
    <a href="{home or './'}">{u["home"]}</a><span aria-hidden="true">/</span><a href="{home}cocktails/">{u["carte"]}</a>{crumb_coll}<span aria-hidden="true">/</span><span aria-current="page">{e(c["name"])}</span>
  </nav>

  <article>
  <div class="col pad r-top">
    <figure class="r-fig">
      {poster_img(c, lang, up, lazy=False, alt=u["poster_alt"].format(name=c["name"]))}
      <figcaption class="kicker muted">{caption}</figcaption>
    </figure>
    <div class="r-main">
      <p class="kicker lined">{e(base)} · {e(glass)}</p>
      <h1 class="poster r-title">{e(c["name"])}<span class="r-h1-s">{h1_suffix}</span></h1>
      <p class="r-tagline">{e(c["tagline"])}</p>
      <p class="r-answer">{e(s1)} {e(s2)}</p>
      <p class="r-desc">{e(c["description"])}</p>
      <dl class="facts-row">{facts}</dl>
      <div class="tags">{tags}</div>
      {twin}

      <section class="r-ing" aria-labelledby="ing-h">
        <div class="r-ing-head">
          <h2 class="r-h2" id="ing-h">{hn("ing_h2")}</h2>
          <div class="r-ctl">
            <div class="servings">
              <button type="button" class="circle" data-step="-1" aria-label="{u["fewer"]}">−</button>
              <span id="servings" aria-live="polite" data-one="{gw[0]}" data-many="{gw[1]}">1 {gw[0]}</span>
              <button type="button" class="circle" data-step="1" aria-label="{u["more_glasses"]}">+</button>
            </div>
            <div class="seg" role="group" aria-label="{u["units"]}">
              {units}
            </div>
          </div>
        </div>
        <ul class="ing-list">{ings}</ul>
        {garnish}
        <p class="r-barlink"><a href="{home}{BAR_SLUG[lang]}/">{e(u["bar_link"])} →</a></p>
      </section>

      <section class="r-steps" aria-labelledby="steps-h">
        <h2 class="r-h2" id="steps-h">{hn("steps_h2")}</h2>
        <ol class="step-list">{steps}</ol>
      </section>
      {app_link}
      {practice_html(c, lang, u)}
      {links}
    </div>
  </div>
{story}
  </article>

  <section class="col pad r-more" aria-labelledby="more-h">
    <div class="r-more-head"><h2 class="poster" id="more-h">{e(more_title)}</h2><a class="kicker" href="{more_link[0]}">{e(more_link[1])}</a></div>
    <div class="lib">{"".join(tile(x, lang, home) for x in same[:4])}</div>
  </section>

  <nav class="col pad r-pn" aria-label="{u["prev"]} / {u["next"]}">
    <a href="{home}cocktails/{prev["id"]}/" rel="prev"><span class="kicker">{u["prev"]}</span><span class="poster">{e(prev["name"])}</span></a>
    <a href="{home}cocktails/{nxt["id"]}/" rel="next" class="next"><span class="kicker">{u["next"]}</span><span class="poster">{e(nxt["name"])}</span></a>
  </nav>
</main>
''' + foot(lang, up, ('site.js', 'recipe.js'))
        write(f'{P}cocktails/{c["id"]}/index.html', page)
        if lang == 'en': sitemap.append((alt, modified))

    # ---------- all recipes, grouped by spirit ----------
    path, alt = f'/{P}cocktails/', {l: f'/{PREFIX[l]}cocktails/' for l in LANGS}
    up = up_for(path)
    home = up + P
    order = [k for k in L['base'] if k in BY_BASE[lang]]
    groups = ''.join(f'''
  <section class="col r-group" id="{k}" aria-labelledby="g-{k}">
    <div class="pad r-more-head"><h2 class="poster" id="g-{k}">{e(L["base"][k])}</h2>{f'<a class="kicker" href="{home}cocktails/{BASE_COLL[k]["slug"][lang]}/">{e(u["coll_all"].format(name=BASE_COLL[k][lang]["nav"]))}</a>' if k in BASE_COLL else f'<span class="kicker">{len(BY_BASE[lang][k])}</span>'}</div>
    <div class="pad"><div class="lib">{"".join(tile(c, lang, home) for c in BY_BASE[lang][k])}</div></div>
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
    <nav class="jump" aria-label="{u["jump_label"]}">{jump}</nav>
  </section>
  {groups}
  <section class="col pad c-explore" aria-labelledby="explore-h">
    <h2 class="poster c-h2" id="explore-h">{u["explore_h2"]}</h2>
    {explore(lang, home)}
  </section>
</main>
''' + foot(lang, up, ('site.js', 'recipe.js'), current='list'))
    if lang == 'en': sitemap.insert(1, (alt, SITE_CHANGED))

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
                     'inLanguage': lang, 'isPartOf': {'@id': f'{SITE}/{P}#website'}, 'mainEntity': {'@type': 'ItemList', 'name': t['h1'], 'numberOfItems': len(cs), 'itemListElement': [
                         {'@type': 'ListItem', 'position': j, 'url': f'{SITE}/{P}cocktails/{c["id"]}/', 'name': c['name']} for j, c in enumerate(cs, 1)]}}
        ld = [item_list, crumbs([(u['home'], f'/{P}'), (u['nav_recipes'], f'/{P}cocktails/'), (t['nav'], path)])] + ([faq_ld(faq, path, lang)] if faq else [])
        grid = lambda cs, h: f'<div class="lib">{"".join(tile(c, lang, home, h) for c in cs)}</div>'
        k = len(x['low'])
        lists = grid(cs, 'h2') if not k else (f'<h2 class="poster c-h2">{e(t["low_h2"])}</h2>{grid(cs[:k], "h3")}</section>\n'
            f'  <section class="col pad c-long" aria-labelledby="long-h"><h2 class="poster c-h2" id="long-h">{e(t["long_h2"])}</h2>{grid(cs[k:], "h3")}')
        image = f'{SITE}/assets/og/{lang}/c-{x["key"]}.jpg' if (ROOT / f'assets/og/{lang}/c-{x["key"]}.jpg').exists() else f'{SITE}/assets/og/{lang}/cocktails.jpg'
        write(f'{P}cocktails/{x["slug"][lang]}/index.html', head(lang, t['title'], t['desc'], path, alt, ld, image=image) + f'''
<main id="top">
  <section class="col pad r-hero">
    <a class="chip" href="{home}cocktails/">{u["back"]}</a>
    <p class="kicker">{u["coll_kicker"].format(n=len(cs))}</p>
    <h1 class="poster r-title c-title">{e(t["h1"])}</h1>
    <p class="lead c-lead">{t["lead"]}</p>
  </section>
  <section class="col pad" aria-label="{e(t["nav"])}">
    {lists}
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
        if lang == 'en': sitemap.append((alt, changed(f'data/collections/{x["key"]}.json')))

    # ---------- guides: /guides/<slug>/ ----------
    for x in GUIDES:
        t, alt = x[lang], {l: guide_path(x, l) for l in LANGS}
        path = alt[lang]
        up = up_for(path)
        home = up + P
        faq = t.get('faq', [])
        where = f'guide {x["key"]} ({lang})'
        gfile = f'data/guides/{x["key"]}.json'
        hub = f'/{P}{GDIR[lang]}/'
        article = {'@context': 'https://schema.org', '@type': 'Article', 'headline': t['h1'].rstrip('.'), 'description': t['desc'], 'url': SITE + path,
                   'inLanguage': lang, 'datePublished': x.get('published', created(gfile)), 'dateModified': max(x.get('published', ''), changed(gfile)),
                   'author': ORG_REF, 'publisher': ORG_REF, 'isPartOf': {'@id': f'{SITE}/{P}#website'},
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
        if lang == 'en': sitemap.append((alt, changed(gfile)))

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
    if lang == 'en': sitemap.append((alt, changed(*[f'data/guides/{x["key"]}.json' for x in GUIDES])))

    # ---------- privacy policy, support, about ----------
    for page, slugs in PAGES.items():
        alt = {l: f'/{PREFIX[l]}{slugs[l]}/' for l in LANGS}
        path = alt[lang]
        up = up_for(path)
        home = up + P
        faq = faq_items(u['support_faq'])
        values = {'faq': f'<div class="faq">\n{faq}\n</div>', 'privacy': f'{home}{PAGES["privacy"][lang]}/', 'support': f'{home}{PAGES["support"][lang]}/',
                  'recipes': f'{home}cocktails/', 'n': str(N), 'n_free': str(N_FREE), 'store': APP_STORE or f'{home}'}
        src = f'src/{page}.{lang}.html'
        body = re.sub(r'\{\{(\w+)\}\}', lambda m: values[m[1]], (ROOT / src).read_text())
        updated = f'<p class="kicker doc-updated">{u["updated"].format(date=u["updated_date"])}</p>' if page == 'privacy' else ''
        ld = [crumbs([(u['home'], f'/{P}'), (u[f'{page}_h1'], path)])]
        if page == 'support':
            ld.append({'@context': 'https://schema.org', '@type': 'FAQPage', 'url': SITE + path, 'inLanguage': lang, 'mainEntity': [
                {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in u['support_faq']]})
        if page == 'about':
            ld.append({'@context': 'https://schema.org', '@type': 'AboutPage', 'url': SITE + path, 'inLanguage': lang, 'name': u['about_h1'],
                       'isPartOf': {'@id': f'{SITE}/{P}#website'}, 'about': ORG, 'dateModified': changed(src)})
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
        if lang == 'en': sitemap.append((alt, changed(*[f'src/{page}.{l}.html' for l in LANGS])))

    # ---------- My bar: "what can I make with what I have?" (assets/bar.js runs the tool) ----------
    alt = {l: f'/{PREFIX[l]}{BAR_SLUG[l]}/' for l in LANGS}
    path = alt[lang]
    up = up_for(path)
    home = up + P
    where = f'my bar ({lang})'
    # Every ingredient button is in the page, so nothing moves when bar.js starts (layout shift). bar.js ticks the saved ones.
    short = lambda i: re.sub(r'\s*\(.*\)$', '', d['ingredients'][i])
    plain = lambda s: unicodedata.normalize('NFD', s.lower().replace('œ', 'oe')).encode('ascii', 'ignore').decode()
    cats = u['js']['cats']
    pick = ''.join(f'<div class="chip-group" role="group" aria-labelledby="cat-{k}"><p class="kicker" id="cat-{k}">{e(cats[k])}</p><div class="chips">'
                   + ''.join(f'<button type="button" class="chip" data-ing="{i}" aria-pressed="false">{e(short(i))}</button>' for i in ids) + '</div></div>'
                   for k in CAT_ORDER for ids in [sorted((i for i in USED if category(i) == k), key=lambda i: plain(short(i)))] if ids)
    pick += f'<p><button type="button" class="pill ghost" id="bar-clear">{e(u["js"]["clear"])}</button></p>'
    empty = f'<h2 class="poster">{e(u["js"]["empty_t"])}</h2><p class="empty">{e(u["js"]["empty_d"])}</p>'
    faq = [(q, fill(a, lang, home, where)) for q, a in u['mybar_faq']]
    app_ld = {'@context': 'https://schema.org', '@type': 'WebApplication', 'name': u['mybar_h1'], 'url': SITE + path, 'inLanguage': lang,
              'applicationCategory': 'LifestyleApplication', 'operatingSystem': 'Any (web browser)', 'browserRequirements': 'Requires JavaScript',
              'description': u['mybar_desc'], 'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'CAD'},
              'isPartOf': {'@id': f'{SITE}/{P}#website'}, 'publisher': ORG_REF}
    ld = [app_ld, crumbs([(u['home'], f'/{P}'), (u['nav_bar'], path)]), faq_ld(faq, path, lang)]
    write(f'{P}{BAR_SLUG[lang]}/index.html', head(lang, u['mybar_title'], u['mybar_desc'], path, alt, ld) + f'''
<main id="top">
  <section class="col pad r-hero">
    <p class="kicker">{u["mybar_kicker"].format(n=N)}</p>
    <h1 class="poster r-title c-title">{u["mybar_h1"]}</h1>
    <p class="lead c-lead">{u["mybar_lead"]}</p>
  </section>
  <section class="col pad" aria-label="{u["nav_bar"]}">
    <div class="bar-grid bar-full">
      <div class="bar-pick" id="bar-pick"><noscript><p class="body">{u["mybar_noscript"]}</p></noscript>{pick}</div>
      <div class="bar-out" id="bar-out" aria-live="polite">{empty}</div>
    </div>
  </section>
  <article class="col pad doc c-doc">
{fill(u["mybar_body"], lang, home, where)}
<h2>{u["faq_h2"]}</h2>
{faq_html(faq)}
  </article>
{app_box(lang)}</main>
''' + foot(lang, up, (f'data.{lang}.js', 'site.js', 'bar.js'), current='bar'))
    if lang == 'en': sitemap.append((alt, changed('data/ui.json')))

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
def url(alt, loc, lastmod):
    alts = ''.join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{SITE}{p}"/>' for l, p in [*alt.items(), ('x-default', alt['en'])])
    return f'  <url><loc>{SITE}{loc}</loc><lastmod>{lastmod}</lastmod>{alts}</url>\n'
write('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
      + ''.join(url(alt, alt[l], mod) for alt, mod in sitemap for l in LANGS) + '</urlset>\n')

# ---------- llms.txt: a plain summary for answer engines ----------
lines = ['# Dernier Verre', '', f'> {en["home_desc"]}', '',
         f'Dernier Verre is a free iPhone app by Wibeset (Quebec, Canada), available on the App Store ({APP_STORE}). It needs no account, works offline, keeps your bar on your phone, '
         f'and contains {N} cocktail recipes with exact measures in ml or oz, scalable from 1 to 12 glasses. '
         'Tick the ingredients you own and the app shows what you can make.', '',
         '## Pages', f'- [Home]({SITE}/): what the app does, FAQ',
         f'- [All {N} cocktail recipes]({SITE}/cocktails/)', f'- [Cocktail guides]({SITE}/guides/)',
         f'- [What cocktail can I make with what I have?]({SITE}/{BAR_SLUG["en"]}/): tick your bottles, see what you can make and what is one ingredient away',
         f'- [About]({SITE}/about/): who makes Dernier Verre and where the recipes come from', f'- [Support]({SITE}/support/): contact and help with the app',
         f'- [Privacy policy]({SITE}/privacy/): no account, no network, your bar stays on your iPhone',
         f'- [Version française]({SITE}/fr/)', f'- [Versión en español]({SITE}/es/)', '',
         '## FAQ'] + [f'- **{q}** {a}' for q, a in en['faq']] + ['', '## Collections'] + [
         f'- [{x["en"]["nav"]}]({SITE}{coll_path(x, "en")}): {x["en"]["desc"]}' for x in COLLS] + ['', '## Guides'] + [
         f'- [{x["en"]["nav"]}]({SITE}{guide_path(x, "en")}): {x["en"]["desc"]}' for x in GUIDES] + ['', '## Recipes'] + [
         f'- [{c["name"]}]({SITE}/cocktails/{c["id"]}/): {" ".join(summary(c, "en"))}' + (f' Origin: {STORIES[c["id"]]["en"]["origin"]}' if c['id'] in STORIES else '') for c in C['en']] + ['']
write('llms.txt', '\n'.join(lines))

# ---------- misc ----------
write('site.webmanifest', json.dumps({
    'name': 'Dernier Verre', 'short_name': 'Dernier Verre', 'start_url': '/', 'scope': '/', 'display': 'standalone',
    'theme_color': '#F6F2EA', 'background_color': '#F6F2EA',
    'icons': [{'src': '/android-chrome-192x192.png', 'sizes': '192x192', 'type': 'image/png'},
              {'src': '/android-chrome-512x512.png', 'sizes': '512x512', 'type': 'image/png'},
              {'src': '/assets/icons/icon-maskable-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'maskable'},
              {'src': '/assets/icons/icon-maskable-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'}]}, indent=1) + '\n')
write('robots.txt', f'User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n')
write('CNAME', 'dernierverre.app\n')
write('.nojekyll', '')
print(f'Built {N} recipes, {len(COLLS)} collections, {len(GUIDES)} guides × {len(LANGS)} languages, home, recipe lists, privacy, support, 404, sitemap ({len(sitemap) * len(LANGS)} URLs), llms.txt.')
