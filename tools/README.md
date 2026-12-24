# Building dernierverre.app

Static HTML in English (`/`), French (`/fr/`) and Spanish (`/es/`), hosted on GitHub Pages at https://dernierverre.app
(see `CNAME`). Every HTML page is **generated** — edit the sources, then rebuild from the repo root.

## Sources

| Path | What it is |
| --- | --- |
| `src/home.html` | Home page body with `{{key}}` placeholders |
| `data/ui.json` | Interface text, `en`, `fr` and `es` (home copy, FAQ, labels, recipe-page strings) |
| `data/recipes.json` | Recipes extracted from the app: French names, taglines, steps, garnishes, quantities, colours |
| `data/en.json` | English recipe copy (names, taglines, descriptions, steps, garnishes) and labels |
| `data/fr.json` | French descriptions and labels |
| `data/es.json` | Spanish recipe copy, ingredients and labels. Names, taglines, steps, garnishes, ingredients and labels come from the app's `Recipes.xcstrings` / `Localizable.xcstrings`; descriptions are web-only |
| `data/collections/<key>.json` | Collection pages (`/cocktails/<slug>/`): which recipes (`match`), slug and copy per language, FAQ. `{n}` is the recipe count. `"split": "alcohol"` lists the drinks under one standard drink first, under `low_h2`, then the others under `long_h2` (`{n_low}`, `{n_long}`) |
| `data/times.json` | Cooking (`cook`) and waiting (`wait`) minutes for the few recipes that have some, for the Recipe schema |
| `data/guides/<key>.json` | Guides (`/guides/<slug>/`, Spanish `/es/guias/`): practical articles and "X vs Y" comparisons. `recipes` lists the cocktails whose pages link to it |
| `data/stories/<id>.json` | The story under each recipe, `en`, `fr` and `es`: `h2`, `origin` (one sentence, also in `llms.txt`), `history` (paragraphs), `quote` (`text`, `by`, `source`, or `null`), `trivia`, `faq` (also `FAQPage` JSON-LD), `sources` (checked references), `tips` (shown after the steps) and `variations` (`[name, text]` pairs). Plain text |
| `src/privacy.<lang>.html`, `src/support.<lang>.html`, `src/about.<lang>.html` | Privacy policy, support and about page bodies (`{{n}}`, `{{support}}`, `{{privacy}}`…) |
| `assets/site.css` | All styles (« A2 » look). Cream paper, ink, terracotta accent, as in the app's `Theme` (Components.swift) |
| `assets/fonts/` | Jost and Cormorant Garamond (roman and italic), variable woff2, latin and latin-ext, SIL OFL (licences alongside) |
| `tools/posters.py` | The illustrated poster of each cocktail. `build.py` writes them to `assets/posters/<id>.svg`; `python3 tools/posters.py ios ../dernierverre-ios` writes the app's copies |
| `assets/home.js`, `recipe.js`, `bar.js`, `site.js` | Home "My bar" demo and filters; ml/cl/oz and glasses; the full My bar tool (`/my-bar/`, `/fr/mon-bar/`, `/es/mi-bar/`); FAQ and reveal |
| favicons at the root, `assets/icons/` | Drawn by `tools/icon.py` (`python3 tools/icon.py ../dernierverre-ios` also writes the app's AppIcon set: light, dark, tinted) |

## Build

```sh
python3 tools/build.py      # all pages, every language, data.<lang>.js, sitemap, llms.txt, 404
python3 tools/images.py     # link-preview and recipe images in assets/og/<lang>/ (macOS + Chrome; slow)
python3 tools/images.py home  # only the home and recipe-list images
python3 tools/images.py recipe  # only the Recipe images: the poster in 1:1, 4:3 and 16:9 (assets/og/recipe/)
```

`build.py` stops if a cocktail is missing English copy or a French description, or if its step
count differs from the app's. Commit everything it writes: GitHub Pages serves the repo as is.

## Printable posters (digital downloads)

```sh
python3 tools/export.py                  # every cocktail: image + recipe in fr, en, es (macOS + Chrome; ~20 min)
python3 tools/export.py negroni --force  # one cocktail, redone
```

Writes to `export/` (not committed): for each cocktail an `image` version (the illustration alone) and a
`recette`/`recipe`/`receta` version per language, each as five vector PDFs (3:4, 4:5, 2:3, ISO A, 11×14) and a
3600×4800 JPEG at 300 dpi, plus one zip per product with a read-me (`export/zip/`) and a contact sheet (`export/index.html`).

## Collections and guides

Each file holds `slug`, `order`, `group` and, for `en`, `fr` and `es`: `title`, `desc`, `nav` (chip label), `h1`, `lead`, `body` and an optional `faq`.
A collection's `match` combines `base`, `ingredient`, `occasion`, `difficulty`, `strength`, `max_ingredients` or an ordered `ids` list.
Bodies are HTML with placeholders: `{{recipe:id}}`, `{{collection:key}}`, `{{guide:key}}`, `{{tiles:id,id}}`, `{{tiles_ing:sirop}}`,
`{{tiles_glass:coupe}}`, `{{tiles_method:shaker}}`, `{{compare:id,id}}`, `{{oz_table}}`, `{{bar_ranking}}`. Recipe pages link to every collection
they belong to and every guide that lists them. `python3 tools/build.py --check` validates everything without writing.
After adding one, render its preview image: `python3 tools/images.py <key>` (or `pages` for all).

## Updating recipes from the app

```sh
python3 tools/extract.py ../dernierverre-ios/Cocktails/Model/CocktailLibrary.swift
# add/adjust copy for new or changed cocktails in data/en.json, data/fr.json and data/es.json
python3 tools/build.py && python3 tools/images.py <new-ids>
```

## SEO / AEO notes

- Each page has a canonical URL, `hreflang` links to its other languages (+ `x-default` → English),
  Open Graph and Twitter tags with a generated image.
- Structured data: `WebSite`, `Organization`, `MobileApplication` and `FAQPage` on the home pages;
  `CollectionPage` + `ItemList` on the recipe lists; `Recipe` (with images) + `BreadcrumbList` + `FAQPage` (from its story) on each cocktail.
- Each recipe opens with a one-sentence answer ("A Negroni is made with…"), also used as the meta description.
- `llms.txt` summarizes the app, the FAQ and every recipe for answer engines.
- `sitemap.xml` lists every language with alternates. Each page's `lastmod` (and the schema dates) comes from the last commit that touched its source
  file (`git log`), so the deploy workflow checks out the full history.
- Titles over 60 characters drop the " — Dernier Verre" suffix. In `data/ui.json`, `{N}` and `{N_free}` are replaced by the number of recipes and of
  alcohol-free ones, so the counts never go stale.
- IndexNow: the key is the `<32 hex>.txt` file at the root. After each deploy, `tools/indexnow.py` sends the pages changed that day to Bing
  and the other IndexNow engines (`--all` sends everything).

## App Store

- `APP_STORE_ID` in `tools/build.py` sets the download buttons, the `apple-itunes-app` Smart App Banner on every page,
  and `downloadUrl` in the `MobileApplication` structured data. Setting `APP_STORE = None` turns the buttons back into "coming soon" pills.

## Preview locally

```sh
python3 -m http.server 8000   # then open http://localhost:8000 and http://localhost:8000/fr/ and http://localhost:8000/es/
```
