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
