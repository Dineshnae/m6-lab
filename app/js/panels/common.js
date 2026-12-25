// Pieces that all panels use. A panel only decides where things go: every number, table and curve comes from the report file.
import { h, missing, sourceLine } from '../dom.js';

export const NARROW = matchMedia('(max-width: 700px)');

export function panel(id, title, lead, ...content) {
  document.getElementById(id).replaceChildren(
    h('header.head', h('h2', { id: `${id}-title` }, title), h('div', [lead].flat().filter((t) => !missing(t)).map((t) => h('p', t)))),
    h('div.content', ...content));
}

/** A text of the report as a sentence: nothing if it is missing, with a full stop at the end otherwise. */
export const sentence = (t) => (missing(t) ? '' : /[.!?]$/.test(t) ? t : `${t}.`);

export const block = (title, ...content) => h('div.block', title && h('h3', title), ...content);

/** Details that repeat a figure or belong to it. */
export const fold = (summary, ...content) => h('details', h('summary', summary), ...content);
/** On narrow screens a closed drop-down, on wide screens only the content. */
export const tuck = (summary, ...content) => h('details.tuck', { open: !NARROW.matches }, h('summary', summary), ...content);
NARROW.addEventListener('change', () => { for (const d of document.querySelectorAll('details.tuck')) d.open = !NARROW.matches; });

const sections = new Map();
/** The sheets of a section with a row of tabs above them. sheets: [key, name, count or null, ...blocks]; one without blocks is left out.
 *  A closed sheet stays in the page: the search of the browser finds its text and opens it, and open() does it for links. */
export function tabs(id, name, sheets) {
  const list = sheets.map(([key, title, count, ...blocks]) => ({ key, blocks: blocks.flat().filter(Boolean), title, count })).filter((q) => q.blocks.length);
  const show = (k) => list.forEach((q, i) => {
    q.tab.setAttribute('aria-selected', String(i === k)); q.tab.setAttribute('tabindex', i === k ? '0' : '-1');
    if (i === k) q.sheet.removeAttribute('hidden'); else q.sheet.setAttribute('hidden', 'until-found');
  });
  for (const [i, q] of list.entries()) {
    q.tab = h('button', { type: 'button', role: 'tab', id: `${id}-tab-${q.key}`, 'aria-controls': `${id}-${q.key}` }, q.title, missing(q.count) ? '' : h('small', q.count));
    q.sheet = h('div.sheet', { role: 'tabpanel', id: `${id}-${q.key}`, 'aria-labelledby': `${id}-tab-${q.key}` }, ...q.blocks);
    q.tab.addEventListener('click', () => { show(i); up(); });
    q.sheet.addEventListener('beforematch', () => show(i));
  }
  const bar = h('div.tabs', h('div', { role: 'tablist', 'aria-label': name }, list.map((q) => q.tab)));
  bar.addEventListener('keydown', (e) => {
    const now = list.findIndex((q) => q.tab === document.activeElement), to = { ArrowRight: now + 1, ArrowLeft: now - 1, Home: 0, End: list.length - 1 }[e.key];
    if (now < 0 || to === undefined || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return; // Alt and the left arrow belong to the browser
    e.preventDefault(); const k = (to + list.length) % list.length; show(k); list[k].tab.focus(); up();
  });
  // Someone deep in a long sheet sees the beginning of the next one, not its middle.
  const up = () => { const top = bar.parentElement.getBoundingClientRect().top - bar.offsetHeight; if (top < 0) scrollBy({ top: top - 8, behavior: 'instant' }); };
  sections.set(id, (key) => { const k = list.findIndex((q) => q.key === key); if (k >= 0) show(k); });
  show(0);
  return [bar, ...list.map((q) => q.sheet)];
}
/** Opens one sheet of a section, for links that lead to it. */
export const open = (id, key) => sections.get(id)?.(key);
/** Goes to the place that an address names: a section, or one of its sheets, such as #benchmark-models, which is then opened. scroll: false only opens it. */
export function goTo(hash, scroll = true) {
  const [, id, key] = /^#([a-z]+)-([a-z]+)$/.exec(hash) ?? [];
  if (sections.has(id)) open(id, key);
  if (scroll) document.getElementById(sections.has(id) ? id : hash.slice(1))?.scrollIntoView();
}

/** Content that folds more on narrow screens: it is built again when the width of the window crosses the limit. */
export function byWidth(make) {
  const box = h('div.block'), fill = () => box.replaceChildren(...make(NARROW.matches));
  NARROW.addEventListener('change', fill);
  fill();
  return box;
}

/** Where a target stands. One whose text says "reported" has no pass mark; any other without a verdict could be checked only in part. */
export const standing = (t) => (missing(t.value) && missing(t.met) ? 'pending' : t.met === true ? 'met' : t.met === false ? 'missed' : /^reported/i.test(t.target ?? '') ? 'no pass mark' : 'partly evaluated');

const blank = (c) => c === '' || c === null || c === undefined || c === false || (Array.isArray(c) && c.every(blank));

/**
 * columns: [heading, row => cell, 'n' for numbers]. values(row): what counts as a result; if nothing is there yet, one line
 * replaces the table. A column in which no row has anything is left out. stack: on narrow screens each row becomes a small list.
 */
export function grid(caption, rows, columns, { empty = 'Pending.', values, stack = false, source, note, className = '' } = {}) {
  if (!rows?.length || (values && rows.every((r) => values(r).every(missing)))) return h('div.block', caption && h('h4', caption), h('p.empty', empty));
  const cells = rows.map((r) => columns.map(([, f]) => f(r))), used = columns.map(([t, f, k], i) => [t, f, k, i]).filter(([, , , i]) => cells.some((c) => !blank(c[i])));
  return h('div.block',
    h('div.scroll', h('table', { class: `${stack ? 'stack ' : ''}${className}` }, caption && h('caption', caption),
      h('thead', h('tr', used.map(([t, , k]) => h(k ? `th.${k}` : 'th', { scope: 'col' }, t)))),
      h('tbody', cells.map((row) => h('tr', used.map(([t, , k, i]) => (row[i]?.tagName === 'TD' ? row[i] : h(k ? `td.${k}` : 'td', { 'data-l': t }, row[i])))))))),
    note && h('p.note', note), sourceLine(source));
}

/** The one source that all rows share, or null. */
export const sharedSource = (rows) => { const all = [...new Set((rows ?? []).map((r) => r.source).filter(Boolean))]; return all.length === 1 ? all[0] : null; };
