// Small builders for HTML and SVG, number formats, and the fixed look of every method.
import { rich, richSvg } from './typeset.js';

/** h('p.note', 'text', node, { attribute: value }, ...) -> element. Strings become typeset text, never markup. */
export function h(tag, ...children) {
  const [name, ...classes] = tag.split('.');
  const e = document.createElement(name);
  if (classes.length) e.className = classes.join(' ');
  for (const c of children.flat(3)) {
    if (c === null || c === undefined || c === false) continue;
    if (typeof c === 'object' && !(c instanceof Node)) for (const [k, v] of Object.entries(c)) { if (v !== null && v !== undefined && v !== false) e.setAttribute(k, v === true ? '' : v); }
    else if (c instanceof Node) e.append(c);
    else e.append(...rich(c));
  }
  return e;
}

const NS = 'http://www.w3.org/2000/svg';
/** s('line', { x1: 0 }) or s('text', {...}, 'Cp', size) -> SVG element. */
export function s(name, attributes = {}, text, size) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attributes)) if (v !== null && v !== undefined) e.setAttribute(k, v);
  if (text !== undefined) e.append(...richSvg(text, size));
  return e;
}

export const MINUS = '\u2212';
export const minus = (t) => String(t).replace('-', MINUS);
export const fix = (v, n) => { const t = v.toFixed(n); return minus(/^-0(\.0*)?$/.test(t) ? t.slice(1) : t); };
export const missing = (v) => v === null || v === undefined || v === '';
export const pending = (text = 'pending') => h('span.pending', text);

/** A value for a table cell: pending, text, or a number with fixed or natural digits. */
export function show(v, digits) {
  if (missing(v)) return pending();
  if (typeof v !== 'number') return String(v);
  return digits === undefined ? minus(v.toLocaleString('en-GB', { maximumFractionDigits: 6 })) : fix(v, digits);
}

/** 0.0000123 -> 1.2 x 10^-5, with a real superscript. */
export function power(v) {
  if (v === 0) return '0';
  const e = Math.floor(Math.log10(Math.abs(v))), m = v / 10 ** e;
  return [`${minus(m.toFixed(1))} × 10`, h('sup', minus(e))];
}

export const link = (text, url) => (/^https?:\/\//.test(url ?? '') ? h('a', { href: url, rel: 'noopener' }, text) : text);
export const verdict = (met) => (missing(met) ? pending('open') : met ? h('span.met', 'met') : h('span.missed', 'missed'));
/** The file a number comes from. A long path breaks after a slash. */
export const sourceLine = (text) => (missing(text) ? null : h('span.source', String(text).split('/').flatMap((part, i, all) => [document.createTextNode(i < all.length - 1 ? `${part}/` : part), h('wbr')])));

/**
 * One colour and one marker per method, everywhere on the page. The colours are in app.css as --m-<key>.
 * Blue and orange are kept for the upper and the lower surface, so no method uses them.
 */
export const METHODS = {
  hisa: { marker: 'circle', match: /hisa|this project/i },
  su2: { marker: 'square', match: /\bsu2\b/i },
  pod: { marker: 'diamond', match: /pod|gaussian process/i },
  field: { marker: 'triangle', match: /neural|network|field ensemble/i },
  linear: { marker: 'down', match: /linear/i },
  nearest: { marker: 'plus', match: /nearest/i },
  distance: { marker: 'star', match: /inverse.distance/i },
  spline: { marker: 'bar', match: /spline/i },
  agent: { marker: 'cross', match: /^agent$/ },
};
/** Key of a method by its name in the results file; anything unknown gets the neutral look. */
export const methodOf = (name) => Object.keys(METHODS).find((k) => METHODS[k].match.test(name ?? '')) ?? 'other';

export function markerPath(kind, x, y, r = 4.2) {
  const f = (v) => v.toFixed(1);
  if (kind === 'square') return `M${f(x - 0.9 * r)} ${f(y - 0.9 * r)}h${f(1.8 * r)}v${f(1.8 * r)}h${f(-1.8 * r)}z`;
  if (kind === 'triangle') return `M${f(x)} ${f(y - 1.15 * r)}l${f(1.1 * r)} ${f(2 * r)}h${f(-2.2 * r)}z`;
  if (kind === 'down') return `M${f(x)} ${f(y + 1.15 * r)}l${f(1.1 * r)} ${f(-2 * r)}h${f(-2.2 * r)}z`;
  if (kind === 'plus' || kind === 'cross') {
    const a = 0.4 * r, b = (kind === 'plus' ? 1.15 : 1.4) * r, w = kind === 'plus' ? 1 : Math.SQRT1_2, v = kind === 'plus' ? 0 : Math.SQRT1_2;
    return `M${[[-a, -b], [a, -b], [a, -a], [b, -a], [b, a], [a, a], [a, b], [-a, b], [-a, a], [-b, a], [-b, -a], [-a, -a]].map(([q, t]) => `${f(x + w * q - v * t)} ${f(y + v * q + w * t)}`).join('L')}z`;
  }
  if (kind === 'bar') return `M${f(x - 1.3 * r)} ${f(y - 0.45 * r)}h${f(2.6 * r)}v${f(0.9 * r)}h${f(-2.6 * r)}z`;
  if (kind === 'star') return `M${Array.from({ length: 10 }, (_, k) => [k % 2 ? 0.55 * r : 1.4 * r, (k * Math.PI) / 5]).map(([q, a]) => `${f(x + q * Math.sin(a))} ${f(y - q * Math.cos(a))}`).join('L')}z`;
  if (kind === 'diamond') return `M${f(x)} ${f(y - 1.25 * r)}l${f(1.25 * r)} ${f(1.25 * r)}l${f(-1.25 * r)} ${f(1.25 * r)}l${f(-1.25 * r)} ${f(-1.25 * r)}z`;
  return `M${f(x - r)} ${f(y)}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`;
}

/** Marker of a method as a small picture, for keys and tables. */
export function swatch(key, marker = METHODS[key]?.marker) {
  const g = s('svg', { viewBox: '0 0 14 14', class: 'swatch', 'aria-hidden': 'true' });
  g.append(s('path', { class: `mark m-${key}`, d: markerPath(marker, 7, 7) }));
  return g;
}

/** Copy to the clipboard with feedback in the button. */
export function command({ label, command: text }) {
  const copy = h('button', { type: 'button', 'aria-label': `Copy: ${label}` }, 'Copy');
  copy.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(text); copy.textContent = 'Copied'; } catch { copy.textContent = 'Select and copy'; }
    setTimeout(() => { copy.textContent = 'Copy'; }, 1500);
  });
  return h('div.command', h('div', h('span', label), copy), h('pre', h('code', document.createTextNode(text))));
}

/** Draws an SVG at its size on the screen, and again when that changes. A sheet that was never open has no size of its own until the page is printed, so everything is drawn once more then.
 *  The viewBox is the size of the drawing: on a narrower sheet of paper it shrinks instead of being cut. */
export function keepDrawn(svg, draw) {
  const again = () => { const w = svg.clientWidth, height = svg.clientHeight; if (w && height) { svg.setAttribute('viewBox', `0 0 ${w} ${height}`); draw(); } };
  new ResizeObserver(again).observe(svg);
  addEventListener('beforeprint', again);
}

/** A line under the pointer that names the mark. One element for the whole page. */
let tip = null;
export function tooltip(event, content) {
  tip ??= document.body.appendChild(h('div.tip', { hidden: true, 'aria-hidden': 'true' }));
  if (!event) { tip.hidden = true; return; }
  tip.replaceChildren(...[content].flat().map((t) => h('span', t)));
  tip.hidden = false;
  const { width, height } = tip.getBoundingClientRect(), gap = 14;
  const x = event.clientX + gap + width > innerWidth - 6 ? event.clientX - gap - width : event.clientX + gap;
  const y = event.clientY + gap + height > innerHeight - 6 ? event.clientY - gap - height : event.clientY + gap;
  tip.style.transform = `translate(${Math.max(6, x)}px, ${Math.max(6, y)}px)`;
}
