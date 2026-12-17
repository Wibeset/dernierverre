/* My bar page (/my-bar/, /fr/mon-bar/, /es/mi-bar/): "what can I make with what I have?"
   Every ingredient the recipes use, grouped; the drinks you can make now, then the ones missing a single ingredient.
   The bar is saved in localStorage (dv-bar), never sent anywhere. Data: assets/data.<lang>.js (tools/build.py). */
(() => {
const { cocktails: LIB, ingredients: ING, cat: CAT, ui: T } = window.DV;
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const t = (s, n) => s.replace('{n}', n);
const plural = (pair, n) => t(pair[n > 1 ? 1 : 0], n);
const name = id => (ING[id] || id).replace(/\s*\(.*\)$/, '');
const SAME = { prosecco: 'champagne' };  // any dry sparkling wine does for both
const same = id => SAME[id] || id;
const KEY = 'dv-bar';
const ORDER = ['spirits', 'liqueurs', 'wine', 'zero', 'kitchen'];
const pick = $('#bar-pick'), out = $('#bar-out');
if (!pick || !out) return;

let bar = new Set();
try { bar = new Set(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...bar])); } catch {} };
const has = id => bar.has(id) || bar.has(same(id)) || Object.keys(SAME).some(k => SAME[k] === id && bar.has(k));
const missing = c => c.ing.filter(([id, , opt]) => !opt && !has(id)).map(([id]) => id);

const used = Object.keys(CAT).filter(id => id in ING);
const groups = ORDER.map(k => [k, used.filter(id => CAT[id] === k).sort((a, b) => name(a).localeCompare(name(b)))]).filter(([, ids]) => ids.length);
pick.innerHTML = groups.map(([k, ids]) => `
  <div class="chip-group"><p class="kicker">${esc(T.cats[k])}</p><div class="chips">
    ${ids.map(id => `<button type="button" class="chip" data-ing="${id}" aria-pressed="${bar.has(id)}">${esc(name(id))}</button>`).join('')}
  </div></div>`).join('') +
  `<p><button type="button" class="pill ghost" id="bar-clear">${esc(T.clear)}</button></p>`;

const MAX = 12;
function rows(list, note) {
  const row = c => {
    const sub = note ? T.missing.replace('{x}', name(missing(c)[0])) : c.ing.filter(i => !i[2]).map(i => name(i[0])).join(' · ');
    return `<a class="row" href="../cocktails/${c.id}/"><img class="sw" src="/assets/posters/${c.id}.svg" width="36" height="48" alt="" loading="lazy"><span class="t"><span class="poster n">${esc(c.name)}</span><span class="d">${esc(sub)}</span></span><span class="arrow" aria-hidden="true">→</span></a>`;
  };
  const hidden = list.slice(MAX);
  return `<div class="list">${list.slice(0, MAX).map(row).join('')}</div>` + (hidden.length
    ? `<details class="bar-all"><summary class="more">${esc(t(T.show_all, list.length))}</summary><div class="list">${hidden.map(row).join('')}</div></details>` : '');
}
function render() {
  const ready = LIB.filter(c => missing(c).length === 0);
  const close = LIB.filter(c => missing(c).length === 1);
  out.innerHTML = bar.size === 0
    ? `<h2 class="poster">${esc(T.empty_t)}</h2><p class="empty">${esc(T.empty_d)}</p>`
    : `<p class="kicker muted">${esc(plural(T.ingredients, bar.size))}</p>
       <h2 class="poster">${esc(t(T.ready, ready.length))}</h2>
       ${ready.length ? rows(ready) : `<p class="empty">${esc(T.nothing)}</p>`}
       ${close.length ? `<h2 class="poster bar-h-close">${esc(t(T.one_away, close.length))}</h2>${rows(close, true)}` : ''}`;
}
pick.addEventListener('click', e => {
  if (e.target.closest('#bar-clear')) {
    bar.clear(); save();
    pick.querySelectorAll('[data-ing]').forEach(b => b.setAttribute('aria-pressed', 'false'));
    return render();
  }
  const b = e.target.closest('[data-ing]'); if (!b) return;
  const id = b.dataset.ing;
  bar.has(id) ? bar.delete(id) : bar.add(id);
  b.setAttribute('aria-pressed', bar.has(id));
  save(); render();
});
render();
})();
