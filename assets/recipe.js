/* Recipe pages: ml/cl/oz (cl on French and Spanish pages) and 1–12 glasses, formatted like the app (UserLibrary.swift).
   The page is rendered for 1 glass in ml, so it reads fine without JavaScript. */
(() => {
const sep = ['fr', 'es'].includes(document.documentElement.lang) ? ',' : '.';
const decimal = v => (Math.round(v * 10) / 10).toString().replace('.', sep);
function fraction(v) {
  const q = Math.round(v * 4);
  if (q <= 0) return decimal(v);
  const whole = Math.floor(q / 4), frac = ['', '¼', '½', '¾'][q % 4];
  return whole === 0 ? frac : frac ? `${whole} ${frac}` : String(whole);
}
/* Quarter ounces, unless that would change the dose by more than 10%: then thirds and sixths (same rule as tools/build.py). */
function ounces(v) {
  if (Math.abs(Math.round(v * 4) / 4 - v) <= v * .1001) return fraction(v);
  const t = Math.round(v * 12), whole = Math.floor(t / 12), part = { 2: '⅙', 4: '⅓', 8: '⅔', 10: '⅚' }[t % 12];
  return !part ? fraction(v) : whole ? `${whole} ${part}` : part;
}
/* Shrink poster titles until every word fits (SwiftUI's minimumScaleFactor).
   Widths are only read on the frame after a change, once the browser has laid the page out itself,
   so measuring never forces a synchronous layout (PageSpeed: forced reflow). jobs: [[el, max|null, min]] */
const later = f => requestAnimationFrame(() => setTimeout(f));
function fit(jobs) {
  jobs = jobs.filter(([el]) => el);
  jobs.forEach(([el, max]) => { const want = max == null ? '' : max + 'px'; if (el.style.fontSize !== want) el.style.fontSize = want; });
  const measure = () => {
    const m = jobs.map(([el]) => [el.scrollWidth, el.clientWidth, parseFloat(getComputedStyle(el).fontSize)]);
    jobs = jobs.filter(([el, , min], i) => {
      const [sw, cw, size] = m[i];
      if (sw <= cw + 1 || size <= min) return false;
      el.style.fontSize = Math.max(min, Math.min(size - 1, Math.floor(size * cw / sw))) + 'px';
      return true;
    });
    if (jobs.length) later(measure);   // check the ones that shrank, next frame
  };
  later(measure);
}
/* Only the recipe title: a long single word (PAMPLEMOUSSE-ROMARIN) must not overflow the column. */
const fitAll = () => fit([...document.querySelectorAll('.r-title')].map(h => [h, null, 34]));
(document.fonts ? document.fonts.ready : Promise.resolve()).then(fitAll);
let rz; addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(fitAll, 120); });

const list = document.querySelector('.ing-list');
if (!list) return;
let servings = 1;
let unit = 'ml';
try { const u = localStorage.getItem('dv-unit'); if (document.querySelector(`[data-unit="${u}"]`)) unit = u; } catch {}

function render() {
  list.querySelectorAll('[data-ml]').forEach(el => {
    const t = parseFloat(el.dataset.ml) * servings;
    el.textContent = unit === 'oz' ? `${ounces(t / 30)} oz` : unit === 'cl' ? `${decimal(t / 10)} cl` : `${decimal(t)} ml`;
  });
  list.querySelectorAll('[data-count]').forEach(el => {
    const t = parseFloat(el.dataset.count) * servings;
    el.textContent = `${fraction(t)} ${t > 1 ? el.dataset.many : el.dataset.one}`;
  });
  const sv = document.getElementById('servings');
  sv.textContent = `${servings} ${servings > 1 ? sv.dataset.many : sv.dataset.one}`;
  document.querySelectorAll('[data-unit]').forEach(b => b.setAttribute('aria-pressed', b.dataset.unit === unit));
  document.querySelector('[data-step="-1"]').disabled = servings <= 1;
  document.querySelector('[data-step="1"]').disabled = servings >= 12;
}
document.querySelectorAll('[data-unit]').forEach(b => b.addEventListener('click', () => {
  unit = b.dataset.unit;
  try { localStorage.setItem('dv-unit', unit); } catch {}
  render();
}));
document.querySelectorAll('[data-step]').forEach(b => b.addEventListener('click', () => {
  servings = Math.min(12, Math.max(1, servings + Number(b.dataset.step)));
  render();
}));
render();
})();
