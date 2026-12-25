// The Mach-alpha map: where the runs are, where the training range ends, where steady RANS is doubtful, where the reader is. And the same map with the error of every run.
import { s, fix, tooltip } from './dom.js';
import { scale } from './cpplot.js';

/** A run to be crossed out: its status is not "converged" and the file names no other rule by which it was accepted. No status, no cross. */
export const doubtful = (run) => !run.accepted && run.status !== '' && run.status !== 'converged';

/** Ticks and names of the two axes. b: x0, x1, y0, y1 of the plot area and the height of the picture. */
function axes({ mach, alpha }, sx, sy, b) {
  const out = [];
  for (let k = Math.ceil(mach[0] * 20 - 1e-9); k <= mach[1] * 20 + 1e-9; k++) {
    const x = sx(k / 20);
    out.push(s('text', { class: 'tick', x, y: b.y1 + 18, 'text-anchor': 'middle' }, (k / 20).toFixed(2)), s('line', { class: 'mark-tick', x1: x, x2: x, y1: b.y1, y2: b.y1 + 5 }));
  }
  for (let a = Math.ceil(alpha[0]); a <= alpha[1] + 1e-9; a++) {
    const y = sy(a);
    out.push(s('text', { class: 'tick', x: b.x0 - 9, y: y + 4, 'text-anchor': 'end' }, fix(a, 0)), s('line', { class: 'mark-tick', x1: b.x0 - 5, x2: b.x0, y1: y, y2: y }));
  }
  out.push(s('text', { class: 'axis', x: (b.x0 + b.x1) / 2, y: b.height - 5, 'text-anchor': 'middle' }, 'Mach number'));
  out.push(s('text', { class: 'axis', x: -(b.y0 + b.y1) / 2, y: 12, transform: 'rotate(-90)', 'text-anchor': 'middle' }, 'angle of attack α, degrees'));
  return out;
}

const outline = (points, sx, sy) => points.map(([m, a], i) => `${i ? 'L' : 'M'}${sx(m).toFixed(1)} ${sy(a).toFixed(1)}`).join('') + 'Z';

export class ConditionMap {
  /**
   * runs: [{ id, mach, alpha, split, status }]; tests: [{ test, mach, alpha }]; flows: [{ id, mach, alpha }];
   * envelope and region: [[mach, alpha], ...] or null; range: { mach: [a, b], alpha: [a, b] }
   */
  constructor(svg, { runs, tests, flows = [], envelope, region, range, onPick, onPoint }) {
    Object.assign(this, { svg, runs, tests, flows, envelope, region, range, current: null });
    this.targets = [...tests, ...runs, ...flows];
    this.still = s('g');
    this.mark = s('g', { class: 'here' });
    svg.replaceChildren(this.still, this.mark);
    const at = (e) => { const b = svg.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    const pick = (e) => {
      const [px, py] = at(e), clamp = (v, [a, c]) => Math.min(c, Math.max(a, v));
      let best = { mach: clamp(this.ix(px), range.mach), alpha: clamp(this.iy(py), range.alpha) };
      let distance = e.pointerType === 'touch' ? 14 : 8; // go to a run or test within this many pixels
      for (const t of this.targets) {
        const d = Math.hypot(this.sx(t.mach) - px, this.sy(t.alpha) - py);
        if (d < distance) { distance = d; best = t; }
      }
      onPick(+best.mach.toFixed(4), +best.alpha.toFixed(2));
    };
    // With touch-action: pan-y the browser takes a vertical swipe for scrolling and sends pointercancel, so a finger
    // sets the condition only when it moves sideways or is lifted. A mouse or pen sets it at once.
    let down = null;
    svg.addEventListener('pointerdown', (e) => {
      down = e.pointerId;
      if (e.pointerType !== 'touch') { svg.setPointerCapture(e.pointerId); pick(e); }
    });
    svg.addEventListener('pointermove', (e) => {
      if (e.pointerId === down) pick(e);
      if (e.pointerType !== 'touch') onPoint(this.under(...at(e)));
    });
    svg.addEventListener('pointerup', (e) => { if (e.pointerId === down && e.pointerType === 'touch') { pick(e); onPoint(this.under(...at(e))); } down = null; });
    svg.addEventListener('pointercancel', () => { down = null; });
    svg.addEventListener('pointerleave', (e) => { if (e.pointerType !== 'touch') onPoint([]); });
    this.observer = new ResizeObserver(() => this.layout());
    this.observer.observe(svg);
    this.layout();
  }

  /** The runs and tests within 8 pixels of a point. */
  under(px, py) {
    return this.targets.filter((t) => Math.hypot(this.sx(t.mach) - px, this.sy(t.alpha) - py) < 8);
  }

  /** New flow cases or a new region arrive after the map is drawn. */
  set(more) { Object.assign(this, more); this.targets = [...this.tests, ...this.runs, ...this.flows]; this.layout(); }

  layout() {
    const w = this.svg.clientWidth, height = this.svg.clientHeight;
    if (!w || !height) return;
    const { mach, alpha } = this.range, x0 = 44, x1 = w - 8, y0 = 8, y1 = height - 40;
    this.sx = scale(...mach, x0, x1); this.ix = scale(x0, x1, ...mach);
    this.sy = scale(...alpha, y1, y0); this.iy = scale(y1, y0, ...alpha);
    Object.assign(this, { x0, x1, y0, y1 });
    const hatch = (id, angle, gap) => {
      const p = s('pattern', { id, width: gap, height: gap, patternUnits: 'userSpaceOnUse', patternTransform: `rotate(${angle})` });
      p.append(s('line', { class: `${id}-line`, x1: 0, y1: 0, x2: 0, y2: gap }));
      return p;
    };
    const defs = s('defs');
    defs.append(hatch('map-outside', 45, 7), hatch('map-doubtful', -45, 6));
    const box = { x: x0, y: y0, width: x1 - x0, height: y1 - y0 }, out = [defs];
    if (this.envelope?.length > 2) {
      out.push(s('rect', { ...box, fill: 'url(#map-outside)' }), s('path', { class: 'envelope', d: outline(this.envelope, this.sx, this.sy) }));
    }
    if (this.region?.length > 2) out.push(s('path', { class: 'region', fill: 'url(#map-doubtful)', d: outline(this.region.map(([m, a]) => [Math.min(mach[1], Math.max(mach[0], m)), Math.min(alpha[1], Math.max(alpha[0], a))]), this.sx, this.sy) }));
    out.push(s('rect', { class: 'field', ...box }));
    out.push(...axes(this.range, this.sx, this.sy, { x0, x1, y0, y1, height }));
    for (const r of this.runs) {
      if (r.split === 'tunnel') continue; // the tunnel tests are drawn below
      const x = this.sx(r.mach), y = this.sy(r.alpha);
      out.push(r.split === 'train' ? s('circle', { class: 'run-train', cx: x, cy: y, r: 3 }) : s('rect', { class: 'run-test', x: x - 3.5, y: y - 3.5, width: 7, height: 7 }));
    }
    for (const f of this.flows) out.push(s('circle', { class: 'run-flow', cx: this.sx(f.mach), cy: this.sy(f.alpha), r: 8 }));
    for (const t of this.tests) out.push(s('circle', { class: 'tap', cx: this.sx(t.mach), cy: this.sy(t.alpha), r: 4 }));
    for (const r of this.runs.filter(doubtful)) {
      const x = this.sx(r.mach), y = this.sy(r.alpha);
      out.push(s('path', { class: 'suspect', d: `M${x - 5} ${y - 5}l10 10m0 -10l-10 10` }));
    }
    this.still.replaceChildren(...out);
    if (this.current) this.move(this.current.mach, this.current.alpha, this.current.inside);
  }

  move(mach, alpha, inside) {
    this.current = { mach, alpha, inside };
    if (!this.sx) return;
    const x = this.sx(mach).toFixed(1), y = this.sy(alpha).toFixed(1);
    if (!this.mark.firstChild) this.mark.append(s('path', { class: 'hair' }), s('circle', { class: 'ring', r: 8 }), s('circle', { class: 'dot', r: 2.5 }));
    const [hair, ring, dot] = this.mark.children;
    hair.setAttribute('d', `M${this.x0} ${y}H${this.x1}M${x} ${this.y0}V${this.y1}`);
    for (const c of [ring, dot]) { c.setAttribute('cx', x); c.setAttribute('cy', y); }
    this.mark.classList.toggle('outside', !inside);
  }
}

/**
 * The map with the error of every run, by size and colour. runs: [{ id, mach, alpha, error }]; from: a Mach number to mark, or null.
 * apart: [{ id, kind, percent }], the runs whose simulated flow separates, each with a ring. onPick(run): a click on a run.
 * The largest errors stand beside their marks. Returns the upper end of the colour scale.
 */
export function errorMap(svg, { runs, envelope, range, from = null, apart = [], onPick = null }) {
  const sep = new Map(apart.map((q) => [q.id, q]));
  const limit = 0.02 * Math.ceil(Math.max(...runs.map((r) => r.error)) / 0.02 - 1e-9), worst = [...runs].sort((a, b) => b.error - a.error).slice(0, 4);
  let spots = [];
  const draw = () => {
    const w = svg.clientWidth, height = svg.clientHeight, x0 = 44, x1 = w - 8, y0 = 8, y1 = height - 40;
    if (!w || !height) return;
    const sx = scale(...range.mach, x0, x1), sy = scale(...range.alpha, y1, y0), out = [];
    if (envelope?.length > 2) out.push(s('path', { class: 'range', d: outline(envelope, sx, sy) }));
    out.push(s('rect', { class: 'field', x: x0, y: y0, width: x1 - x0, height: y1 - y0 }), ...axes(range, sx, sy, { x0, x1, y0, y1, height }));
    if (from !== null) out.push(s('line', { class: 'limit', x1: sx(from), x2: sx(from), y1: y0, y2: y1 }), s('text', { class: 'point-label', x: sx(from) - 7, y: y0 + 16, 'text-anchor': 'end' }, `Mach ${from}`));
    spots = [...runs].sort((a, b) => b.error - a.error).map((r) => ({ r, x: sx(r.mach), y: sy(r.alpha), size: 3 + 9 * Math.sqrt(r.error / limit) }));
    for (const q of spots) {
      out.push(s('circle', { class: 'error', cx: q.x.toFixed(1), cy: q.y.toFixed(1), r: q.size.toFixed(1), style: `--e:${((100 * q.r.error) / limit).toFixed(0)}%` }));
      if (sep.has(q.r.id)) { q.size += 3.5; out.push(s('circle', { class: 'apart', cx: q.x.toFixed(1), cy: q.y.toFixed(1), r: q.size.toFixed(1) })); }
    }
    // The largest errors in figures: left of the mark, or where the next free place is.
    const boxes = [];
    for (const q of spots) if (worst.includes(q.r)) {
      const place = [[q.x - q.size - 41, q.y - 7], [q.x - 18, q.y + q.size + 2], [q.x - 18, q.y - q.size - 16], [q.x + q.size + 4, q.y - 7], [x1 - 40, q.y + q.size + 2], [x1 - 40, q.y - q.size - 16], [x1 - 40, q.y + q.size + 15]].find(([x, y]) => x > x0 && x + 37 < x1 && y > 0 && y + 14 < y1
        && !spots.some((o) => o !== q && o.x > x - o.size && o.x < x + 37 + o.size && o.y > y - o.size && o.y < y + 14 + o.size) && !boxes.some(([a, b]) => Math.abs(a - x) < 38 && Math.abs(b - y) < 15));
      if (place) { boxes.push(place); out.push(s('text', { class: 'point-label', x: place[0], y: place[1] + 11.5 }, q.r.error.toFixed(3))); }
    }
    svg.replaceChildren(...out);
  };
  const under = (e) => {
    const b = svg.getBoundingClientRect(), px = e.clientX - b.left, py = e.clientY - b.top, d = (q) => Math.hypot(q.x - px, q.y - py);
    return spots.filter((q) => d(q) < q.size + 4).sort((a, c) => d(a) - d(c))[0]?.r;
  };
  svg.addEventListener('pointermove', (e) => {
    const r = under(e), flow = sep.get(r?.id);
    svg.classList.toggle('on-run', Boolean(r && onPick));
    tooltip(r ? e : null, r && [r.id, `Mach ${fix(r.mach, 4)}, α ${fix(r.alpha, 2)}°`, `RMS error in Cp ${r.error.toFixed(4)}`, flow && `separated behind the ${flow.kind}, on ${fix(flow.percent, 0)} % of the outer wing`].filter(Boolean));
  });
  svg.addEventListener('pointerleave', () => tooltip(null));
  if (onPick) svg.addEventListener('click', (e) => { const r = under(e); if (r) { tooltip(null); onPick(r); } });
  new ResizeObserver(draw).observe(svg);
  return limit;
}
