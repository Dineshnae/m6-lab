// XY charts of the evidence panels: axes end on ticks, whiskers have caps, one look per method, a tooltip on every mark.
import { h, s, fix, METHODS, methodOf, markerPath, swatch, tooltip } from './dom.js';
import { scale } from './cpplot.js';

/** Round step such that the range is covered in about n steps. */
export function step(lo, hi, n) {
  const raw = (hi - lo) / n, e = 10 ** Math.floor(Math.log10(raw) + 1e-9);
  return [1, 2, 2.5, 5, 10].map((m) => m * e).find((v) => v >= raw * 0.999);
}

/** Axis from a data range: both ends are ticks. fixed = [lo, hi, step] is used as it is. */
export function axis(values, { fixed, zero, n = 4, reverse = false } = {}) {
  let lo, hi, d;
  if (fixed) [lo, hi, d] = fixed;
  else {
    const v = values.filter(Number.isFinite);
    lo = Math.min(...v); hi = Math.max(...v);
    if (zero) lo = Math.min(0, lo);
    if (hi - lo < 1e-12) { hi += Math.abs(hi) * 0.1 || 1; lo -= zero ? 0 : Math.abs(lo) * 0.1 || 1; }
    d = step(lo, hi, n);
    lo = Math.floor(lo / d + 1e-6) * d; hi = Math.ceil(hi / d - 1e-6) * d;
  }
  const ticks = [];
  for (let k = 0; lo + k * d <= hi + 1e-6 * d; k++) ticks.push(+(lo + k * d).toPrecision(12));
  return { lo, hi, ticks, reverse, digits: Math.max(...ticks.map((v) => (String(v).split('.')[1] ?? '').length)) };
}

/**
 * Place of a point's label: of eight places around the point the one that covers least of what is drawn. box: the plot area;
 * busy: points of the curves, marks and labels that are there already.
 */
export function labelPlace(text, x, y, box, busy) {
  const width = 6.7 * String(text).length, places = [[10, 4.5, 0], [8, -9, 0], [8, 18, 0], [-10, 4.5, 1], [-8, -9, 1], [-8, 18, 1], [0, -13, 0.5], [0, 23, 0.5]];
  return places.map(([dx, dy, side]) => {
    const x0 = x + dx - side * width, x1 = x0 + width, y0 = y + dy - 11, y1 = y + dy + 3;
    const outside = x0 < box.left || x1 > box.right + 12 || y0 < box.top - 8 || y1 > box.bottom;
    return { x: x + dx, y: y + dy, side, x0, x1, y0, y1, cost: (outside ? 1e4 : 0) + busy.filter(([a, b]) => a > x0 - 3 && a < x1 + 3 && b > y0 - 1 && b < y1 + 1).length };
  }).reduce((a, b) => (b.cost < a.cost ? b : a));
}

/**
 * series: [{ name, short?, method?, marker? (instead of the one of the method), points: [{ x, y, lo?, hi?, label?, open? }], line?, dashed?, plain? (no markers), hidden? (not in the key) }]
 * x, y: options of axis(). band: { low, high, label } on y. limit: { y, label }. diagonal: text, draws y = x. square: equal sides.
 * endLabels: names at the right ends of the lines, or their short form, if there is room. digits: [x, y] in the tooltip. alt: what the figure shows, for screen readers.
 */
export function chart(title, { series, xLabel, yLabel, band, limit, x = {}, y = {}, diagonal, square, endLabels, alt, note, digits = [] }) {
  series = series.map((q) => ({ ...q, method: q.method ?? methodOf(q.name), points: q.points.filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y)) })).filter((q) => q.points.length);
  if (!series.length) return null;
  const svg = s('svg', { role: 'img', 'aria-label': `${title}. ${alt ?? 'The values are in the table of this panel.'}`, class: square ? 'square' : null });
  const shown = series.filter((q) => !q.hidden);
  const keys = h('div.keys', shown.map((q) => h('span', q.plain ? h('i', { class: `line-key m-${q.method}` }) : swatch(q.method, q.marker), h('span', q.name))),
    band && h('span', h('i.band-key'), h('span', band.label)), diagonal && h('span', h('i.diagonal-key'), h('span', diagonal)));
  const figure = h('figure.chart', h('figcaption', title), shown.length > 1 || band || diagonal ? keys : null, svg, note && h('p.note', note));
  const points = series.flatMap((q) => q.points);
  const X = axis(points.map((p) => p.x), x), Y = axis([...points.flatMap((p) => [p.y, p.lo, p.hi]), band?.low, band?.high, limit?.y], y);
  let spots = [];
  const draw = () => {
    const w = svg.clientWidth, H = svg.clientHeight;
    if (!w || !H) return;
    const text = (v, a) => fix(v, a.digits), left = 24 + 7.4 * Math.max(...Y.ticks.map((v) => text(v, Y).length)), top = 12;
    let right = w - 14, bottom = H - 44;
    if (square) { const side = Math.min(right - left, bottom - top); right = left + side; bottom = top + side; }
    const sx = scale(X.lo, X.hi, left, right), sy = Y.reverse ? scale(Y.lo, Y.hi, top, bottom) : scale(Y.lo, Y.hi, bottom, top), out = [];
    if (band) out.push(s('rect', { class: 'reference', x: left, width: right - left, y: Math.min(sy(band.high), sy(band.low)), height: Math.max(3, Math.abs(sy(band.low) - sy(band.high))) }));
    for (const v of Y.ticks) {
      out.push(s('line', { class: v === Y.lo ? 'zero' : 'grid', x1: left, x2: right, y1: sy(v), y2: sy(v) }));
      out.push(s('text', { class: 'tick', x: left - 7, y: sy(v) + 4, 'text-anchor': 'end' }, text(v, Y)));
    }
    for (const v of X.ticks) {
      out.push(s('line', { class: 'mark-tick', x1: sx(v), x2: sx(v), y1: bottom, y2: bottom + 5 }));
      out.push(s('text', { class: 'tick', x: sx(v), y: bottom + 18, 'text-anchor': 'middle' }, text(v, X)));
    }
    out.push(s('text', { class: 'axis', x: (left + right) / 2, y: bottom + 38, 'text-anchor': 'middle' }, xLabel));
    out.push(s('text', { class: 'axis', x: -(top + bottom) / 2, y: 12, transform: 'rotate(-90)', 'text-anchor': 'middle' }, yLabel));
    if (diagonal) out.push(s('line', { class: 'diagonal', x1: sx(X.lo), y1: sy(X.lo), x2: sx(X.hi), y2: sy(X.hi) }));
    if (limit) out.push(s('line', { class: 'limit', x1: left, x2: right, y1: sy(limit.y), y2: sy(limit.y) }), s('text', { class: 'point-label', x: right, y: sy(limit.y) - 6, 'text-anchor': 'end' }, limit.label));
    spots = [];
    const busy = [], labels = [];
    const along = (x0, y0, x1, y1) => { const n = Math.ceil(Math.hypot(x1 - x0, y1 - y0) / 4); for (let k = 0; k <= n; k++) busy.push([x0 + ((x1 - x0) * k) / (n || 1), y0 + ((y1 - y0) * k) / (n || 1)]); };
    for (const q of series) {
      const p = [...q.points].sort((a, b) => (q.keepOrder ? 0 : a.x - b.x));
      if (q.line !== false) for (let i = 1; i < p.length; i++) along(sx(p[i - 1].x), sy(p[i - 1].y), sx(p[i].x), sy(p[i].y));
      if (q.line !== false) out.push(s('path', { class: `series m-${q.method}${q.dashed ? ' dashed' : ''}`, d: p.map((v, i) => `${i ? 'L' : 'M'}${sx(v.x).toFixed(1)} ${sy(v.y).toFixed(1)}`).join('') }));
      if (q.plain) continue;
      for (const v of p) {
        const cx = sx(v.x), cy = sy(v.y), range = Number.isFinite(v.lo);
        if (range) out.push(s('path', { class: `whisker m-${q.method}`, d: `M${cx} ${sy(v.lo)}V${sy(v.hi)}M${cx - 5} ${sy(v.lo)}h10M${cx - 5} ${sy(v.hi)}h10` }));
        out.push(s('path', { class: `mark m-${q.method}${v.open ? ' open' : ''}`, d: markerPath(q.marker ?? METHODS[q.method]?.marker, cx, cy) }));
        along(cx, cy, cx, cy);
        if (range) along(cx, sy(v.lo), cx, sy(v.hi));
        if (v.label) labels.push([v.label, cx, cy]);
        const n = digits[1] ?? 4;
        spots.push({ cx, cy, text: [v.name ?? q.name, `${xLabel}: ${fix(v.x, digits[0] ?? X.digits)}`, `${yLabel}: ${fix(v.y, n)}${range ? `, ${fix(v.lo, n)} to ${fix(v.hi, n)}` : ''}`] });
      }
    }
    if (endLabels) {
      const at = (name) => shown.map((q) => { const p = q.points.reduce((g, v) => (v.x > g.x ? v : g)); return { text: name(q), x: sx(p.x) + 11, y: sy(p.y) + 4.5 }; }).sort((g, v) => g.y - v.y);
      const ends = [at((q) => q.name), at((q) => q.short ?? q.name)].find((all) => all.every((e) => e.x + 6.7 * e.text.length <= right + 12)) ?? [];
      for (const [i, e] of ends.entries()) {
        if (i) e.y = Math.max(e.y, ends[i - 1].y + 15);
        out.push(s('text', { class: 'point-label', x: e.x, y: e.y }, e.text));
        for (const dy of [-11, -4, 3]) along(e.x, e.y + dy, e.x + 6.7 * e.text.length, e.y + dy); // the names of points keep off it
      }
    }
    for (const [text, cx, cy] of labels) {
      const q = labelPlace(text, cx, cy, { left, right, top, bottom }, busy);
      for (const y of [q.y0, q.y1]) along(q.x0, y, q.x1, y);
      out.push(s('text', { class: 'point-label', x: q.x, y: q.y, 'text-anchor': ['start', 'middle', 'end'][2 * q.side] }, text));
    }
    svg.replaceChildren(...out);
  };
  svg.addEventListener('pointermove', (e) => {
    const b = svg.getBoundingClientRect(), px = e.clientX - b.left, py = e.clientY - b.top;
    const near = spots.map((q) => ({ ...q, d: Math.hypot(q.cx - px, q.cy - py) })).sort((a, c) => a.d - c.d)[0];
    tooltip(near && near.d < 26 ? e : null, near?.text);
  });
  svg.addEventListener('pointerleave', () => tooltip(null));
  new ResizeObserver(draw).observe(svg);
  return figure;
}
