#!/usr/bin/env python3
"""Tell Bing (and the other IndexNow engines: Yandex, Naver, Seznam…) which pages changed, after a deploy.

    python3 tools/indexnow.py            # pages whose sitemap lastmod is the date of the last commit
    python3 tools/indexnow.py --all      # every page in the sitemap

The key is the <32 hex chars>.txt file at the site root (served at https://dernierverre.app/<key>.txt).
Run by .github/workflows/pages.yml once the site is live. Google does not use IndexNow. Standard library only.
"""
import json, re, subprocess, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = 'dernierverre.app'
keys = [p for p in ROOT.glob('*.txt') if re.fullmatch(r'[0-9a-f]{32}', p.stem) and p.read_text().strip() == p.stem]
if len(keys) != 1: raise SystemExit('indexnow: expected exactly one <key>.txt at the repo root')
key = keys[0].stem
sitemap = (ROOT / 'sitemap.xml').read_text()
pages = re.findall(r'<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>', sitemap)
if '--all' in sys.argv:
    urls = [u for u, _ in pages]
else:
    day = subprocess.run(['git', 'log', '-1', '--format=%cs'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    urls = [u for u, mod in pages if mod >= day]
if not urls:
    print('indexnow: nothing changed'); sys.exit()
body = json.dumps({'host': HOST, 'key': key, 'keyLocation': f'https://{HOST}/{key}.txt', 'urlList': urls[:10000]}).encode()
req = urllib.request.Request('https://api.indexnow.org/indexnow', data=body, headers={'Content-Type': 'application/json; charset=utf-8'})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        print(f'indexnow: {len(urls)} URLs submitted, HTTP {r.status}')
except urllib.error.HTTPError as err:  # 202 = accepted, 422/403 = key or URL problem; never fail the deploy over it
    print(f'indexnow: HTTP {err.code} {err.read()[:200]!r}')
