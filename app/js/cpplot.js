// Cp against x/c in SVG. The path builders are DOM-free; CpPlot owns one <svg>.
// Encoding, the same in every plot: colour is the surface (blue upper, orange lower). A thin crisp line is CFD, solid above and
// dashed below. A wide pale line with a band is the surrogate. Open ink symbols are the tunnel, circles above, squares below.
import { h, s, fix } from './dom.js';
import { interpolate } from './physics.js';

export const scale = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) * (r1 - r0)) / (d1 - d0);

export function linePath(xs, ys, sx, sy) {
  let d = '';
  for (let i = 0; i < xs.length; i++) d += `${i ? 'L' : 'M'}${sx(xs[i]).toFixed(1)} ${sy(ys[i]).toFixed(1)}`;
  return d;
}

/** Closed path of mean +/- k sd. */
export function bandPath(xs, mean, sd, k, sx, sy) {
  let d = '';
  const n = xs.length;
  for (let i = 0; i < n; i++) d += `${i ? 'L' : 'M'}${sx(xs[i]).toFixed(1)} ${sy(mean[i] - k * sd[i]).toFixed(1)}`;
  for (let i = n - 1; i >= 0; i--) d += `L${sx(xs[i]).toFixed(1)} ${sy(mean[i] + k * sd[i]).toFixed(1)}`;
  return n ? d + 'Z' : '';
}

/** Taps nearer than `half` chord to the middle of the steepest pressure rise of the data, if that rise is a shock (rule of A2). */
export function shockRegion(taps, star, half) {
  const p = [...taps].sort((a, b) => a.x - b.x);
  let best = null;
  for (let i = 1; i < p.length; i++) {
    const dx = p[i].x - p[i - 1].x, x = (p[i].x + p[i - 1].x) / 2;
    if (dx < 1e-9 || x < 0.05 || x > 0.95) continue;
    const slope = (p[i].cp - p[i - 1].cp) / dx;
    if (!best || slope > best.slope) best = { slope, x, from: p[i - 1].cp, to: p[i].cp };
  }
  return best && best.from < star && best.to - best.from >= 0.1 ? [best.x - half, best.x + half] : null;
}

const SIZES = {
  large: { l: 54, r: 14, t: 12, b: 44, tap: 3.2, y: 0.5, x: [0, 0.2, 0.4, 0.6, 0.8, 1], font: 13 },
  medium: { l: 50, r: 8, t: 8, b: 40, tap: 2.6, y: 0.5, x: [0, 0.2, 0.4, 0.6, 0.8, 1], font: 13 }, // titles or not, the plot areas line up
  small: { l: 26, r: 5, t: 4, b: 17, tap: 1.7, y: 1, x: [0, 0.5, 1], font: 12 },
};
let count = 0;

export class CpPlot {
  /**
   * size: large, medium or small. axis: { min, max } in Cp. titles: which axis titles to draw, for example "xy".
   * names: write "upper" and "lower" beside the curves.
   * onHover({ x, tap, event } or null) is called with the x/c under the pointer and the tap close to it.
   */
  constructor(svg, { size = 'small', axis, titles = size === 'large' ? 'xy' : '', names = size === 'large', onHover } = {}) {
    Object.assign(this, { svg, size, axis, titles, names, data: null });
    this.look = SIZES[size];
    this.id = `p${count++}`;
    this.defs = s('defs');
    this.back = s('g');
    this.front = s('g', { 'clip-path': `url(#${this.id})` });
    this.paths = {};
    const layer = (name) => { this.paths[name] = s('path', { class: name }); this.front.append(this.paths[name]); };
    ['out-upper', 'out-lower', 'star', 'band-upper', 'band-lower', 'sur-upper', 'sur-lower', 'cfd-lower', 'cfd-upper'].forEach(layer);
    this.taps = s('g');
    this.cursor = s('line', { class: 'cursor', visibility: 'hidden' });
    this.front.append(this.taps, this.cursor);
    this.text = s('g');
    svg.replaceChildren(this.defs, this.back, this.front, this.text);
    svg.classList.add('cp', size);
    if (onHover) {
      svg.addEventListener('pointermove', (event) => {
        const box = svg.getBoundingClientRect(), px = event.clientX - box.left, py = event.clientY - box.top;
        const x = (px - this.x0) / (this.x1 - this.x0);
        if (x < -0.01 || x > 1.01) { this.setCursor(null); onHover(null); return; }
        const tap = this.nearest(px, py);
        this.setCursor(tap ? tap.x : Math.min(1, Math.max(0, x)));
        onHover({ x: tap ? tap.x : Math.min(1, Math.max(0, x)), tap, event });
      });
      svg.addEventListener('pointerleave', () => { this.setCursor(null); onHover(null); });
    }
    this.observer = new ResizeObserver(() => { this.layout(); this.draw(); });
    this.observer.observe(svg);
    this.layout();
  }

  set(more) { Object.assign(this, more); this.layout(); this.draw(); }

  /** The tap within 16 px of a point, or null. */
  nearest(px, py) {
    let best = null, distance = 16;
    for (const t of this.data?.taps ?? []) {
      const d = Math.hypot(this.sx(t.x) - px, this.sy(t.cp) - py);
      if (d < distance) { distance = d; best = t; }
    }
    return best;
  }

  setCursor(x) {
    this.cursor.setAttribute('visibility', x === null || !this.sx ? 'hidden' : 'visible');
    if (x !== null && this.sx) { this.cursor.setAttribute('x1', this.sx(x)); this.cursor.setAttribute('x2', this.sx(x)); }
  }

  layout() {
    const w = this.svg.clientWidth, height = this.svg.clientHeight, m = this.look;
    if (!w || !height) return;
    [this.x0, this.x1, this.y0, this.y1] = [m.l, w - m.r, m.t, height - m.b];
    const { x0, x1, y0, y1 } = this;
    this.sx = scale(0, 1, x0, x1);
    this.sy = scale(this.axis.min, this.axis.max, y0, y1); // suction upward
    const clip = s('clipPath', { id: this.id });
    clip.append(s('rect', { x: x0 - 4, y: y0, width: x1 - x0 + 8, height: y1 - y0 }));
    const hatch = ['upper', 'lower'].map((side) => {
      const p = s('pattern', { id: `${this.id}-${side}`, width: 7, height: 7, patternUnits: 'userSpaceOnUse', patternTransform: `rotate(${side === 'upper' ? 45 : -45})` });
      p.append(s('line', { class: `hatch-${side}`, x1: 0, y1: 0, x2: 0, y2: 7 }));
      return p;
    });
    this.defs.replaceChildren(clip, ...hatch);
    this.cursor.setAttribute('y1', y0); this.cursor.setAttribute('y2', y1);
    const back = [];
    for (let k = Math.ceil(this.axis.min / m.y - 1e-9); k * m.y <= this.axis.max + 1e-9; k++) {
      const v = k * m.y, y = this.sy(v);
      back.push(s('line', { class: k ? 'grid' : 'zero', x1: x0, x2: x1, y1: y, y2: y }));
      back.push(s('text', { class: 'tick', x: x0 - 6, y: y + 4, 'text-anchor': 'end', 'font-size': m.font }, fix(v, m.y < 1 ? 1 : 0)));
    }
    for (const v of m.x) {
      const x = this.sx(v);
      back.push(s('line', { class: 'grid', x1: x, x2: x, y1: y0, y2: y1 }));
      back.push(s('text', { class: 'tick', x, y: y1 + 15, 'text-anchor': v === 1 && this.size !== 'large' ? 'end' : 'middle', 'font-size': m.font }, String(v)));
    }
    if (this.titles.includes('x')) back.push(s('text', { class: 'axis', x: (x0 + x1) / 2, y: height - (this.size === 'large' ? 6 : 4), 'text-anchor': 'middle' }, 'x/c, fraction of local chord'));
    if (this.titles.includes('y')) back.push(s('text', { class: 'axis', x: -(y0 + y1) / 2, y: 12, transform: 'rotate(-90)', 'text-anchor': 'middle' }, 'Cp, suction upward'));
    this.back.replaceChildren(...back);
  }

  /**
   * data: { star, bandSd, bar, outside, taps: [{ x, cp, upper, suspect }] | null, excluded: { upper, lower } (ranges of x/c),
   *         upper / lower: { x, mean?, sd?, cfd? }, marks: [{ x, text, low }] at the upper or the lower edge }
   */
  update(data) {
    const same = data.taps === this.data?.taps && data.bar === this.data?.bar;
    this.data = data;
    this.draw(!same);
  }

  draw(taps = true) {
    const d = this.data;
    if (!d || !this.sx) return;
    const { sx, sy, paths } = this;
    this.svg.classList.toggle('outside', Boolean(d.outside));
    for (const side of ['upper', 'lower']) {
      const c = d[side], band = paths[`band-${side}`], out = d.excluded?.[side];
      paths[`sur-${side}`].setAttribute('d', c?.mean ? linePath(c.x, c.mean, sx, sy) : '');
      band.setAttribute('d', c?.mean && c.sd ? bandPath(c.x, c.mean, c.sd, d.bandSd, sx, sy) : '');
      band.style.fill = d.outside ? `url(#${this.id}-${side})` : '';
      paths[`cfd-${side}`].setAttribute('d', c?.cfd ? linePath(c.x, c.cfd, sx, sy) : '');
      paths[`out-${side}`].setAttribute('d', out ? `M${sx(out[0]).toFixed(1)} ${this.y0}H${sx(out[1]).toFixed(1)}V${this.y1}H${sx(out[0]).toFixed(1)}Z` : '');
    }
    const y = sy(d.star);
    paths.star.setAttribute('d', `M${this.x0} ${y.toFixed(1)}H${this.x1}`);
    const text = [];
    if (this.names) {
      if (this.size === 'large') text.push(this.starName(y));
      for (const side of ['upper', 'lower']) text.push(this.name(side, side === 'upper' ? 0.34 : 0.3));
    }
    for (const q of d.marks ?? []) {
      const x = sx(q.x), at = x.toFixed(1);
      text.push(s('path', { class: 'place-line', d: `M${at} ${this.y0}V${this.y1}` }), s('path', { class: `place${q.low ? ' low' : ''}`, d: q.low ? `M${at} ${this.y1 - 8}l-5 8h10z` : `M${at} ${this.y0 + 8}l-5 -8h10z` }),
        s('text', { class: 'name', x: x + 9, y: q.low ? this.y1 - 5 : this.y0 + 10 }, q.text));
    }
    this.text.replaceChildren(...text.filter(Boolean));
    if (taps) this.taps.replaceChildren(...(d.taps ?? []).flatMap((t) => this.tap(t, d.bar)));
  }

  /** Name of the line Cp*, at the end where fewer curves and readings run through it. Both ends lie outside the supersonic part of the section. */
  starName(y) {
    const wide = 118, near = (from, to) => ['upper', 'lower'].flatMap((k) => [this.data[k]?.mean, this.data[k]?.cfd].filter(Boolean).flatMap((v) => Array.from(this.data[k].x, (x, i) => [this.sx(x), this.sy(v[i])])))
      .concat((this.data.taps ?? []).map((t) => [this.sx(t.x), this.sy(t.cp)])).filter(([px, py]) => px > from && px < to && py > y - 20 && py < y + 2).length;
    const from = this.x0 + 0.04 * (this.x1 - this.x0), left = near(from, from + wide) <= near(this.x1 - wide, this.x1); // behind the steep rise at the nose
    return s('text', { class: 'star-label', x: left ? from : this.x1 - 4, y: y - 6, 'text-anchor': left ? 'start' : 'end' }, 'Cp*, local Mach 1');
  }

  /** "upper" above everything drawn near x, "lower" below it. */
  name(side, x) {
    const c = this.data[side], up = side === 'upper', half = 24 / (this.x1 - this.x0), levels = [];
    for (const q of [c?.mean, c?.cfd]) if (q) for (const v of [x - half, x, x + half]) levels.push(this.sy(interpolate(c.x, q, v)));
    for (const t of this.data.taps ?? []) if (t.upper === up && Math.abs(t.x - x) < half + 0.01) levels.push(this.sy(t.cp));
    if (!levels.length) return null;
    const y = up ? Math.min(...levels) - 11 : Math.max(...levels) + 20;
    return y < this.y0 + 10 || y > this.y1 - 3 ? null : s('text', { class: `name name-${side}`, x: this.sx(x), y, 'text-anchor': 'middle' }, side);
  }

  /** Upper taps are circles, lower taps squares; suspect taps get a cross. A bar is drawn only where it is longer than the symbol. */
  tap(t, bar) {
    const r = this.look.tap, x = this.sx(t.x), y = this.sy(t.cp), out = [];
    if (bar && Math.abs(this.sy(bar) - this.sy(0)) > r + 1) out.push(s('line', { class: 'bar', x1: x, x2: x, y1: this.sy(t.cp - bar), y2: this.sy(t.cp + bar) }));
    out.push(t.upper ? s('circle', { class: 'tap', cx: x.toFixed(1), cy: y.toFixed(1), r })
      : s('rect', { class: 'tap', x: (x - 0.88 * r).toFixed(1), y: (y - 0.88 * r).toFixed(1), width: (1.76 * r).toFixed(1), height: (1.76 * r).toFixed(1) }));
    if (t.suspect) { const q = r + 1.6; out.push(s('path', { class: 'suspect', d: `M${x - q} ${y - q}l${2 * q} ${2 * q}m0 ${-2 * q}l${-2 * q} ${2 * q}` })); }
    return out;
  }
}

/** Surrogate minus CFD against x/c, with the surrogate band, under a large plot and on its x axis. The scale is fixed; what goes beyond it is marked. */
export class DifferenceStrip {
  constructor(svg, { limit = 0.1, sides = SIZES.large } = {}) {
    Object.assign(this, { svg, limit, sides, data: null });
    this.id = `d${count++}`;
    this.observer = new ResizeObserver(() => this.draw());
    this.observer.observe(svg);
  }

  /** data as for CpPlot. Without a surrogate and a CFD curve the strip says so. */
  update(data) { this.data = data; this.draw(); }

  draw() {
    const w = this.svg.clientWidth, height = this.svg.clientHeight, d = this.data;
    if (!w || !height || !d) return;
    const x0 = this.sides.l, x1 = w - this.sides.r, y0 = 8, y1 = height - 8, sx = scale(0, 1, x0, x1), sy = scale(-this.limit, this.limit, y1, y0), out = [];
    const have = ['lower', 'upper'].filter((k) => d[k]?.mean && d[k].cfd);
    if (!have.length) {
      this.svg.replaceChildren(s('text', { class: 'tick', x: (x0 + x1) / 2, y: height / 2 + 4, 'text-anchor': 'middle' }, 'No stored CFD run at this condition'));
      return;
    }
    const clip = s('clipPath', { id: this.id });
    clip.append(s('rect', { x: x0 - 4, y: y0, width: x1 - x0 + 8, height: y1 - y0 }));
    out.push(clip);
    for (const v of [-this.limit, 0, this.limit]) {
      out.push(s('line', { class: v ? 'grid' : 'zero', x1: x0, x2: x1, y1: sy(v), y2: sy(v) }));
      out.push(s('text', { class: 'tick', x: x0 - 6, y: sy(v) + 4, 'text-anchor': 'end' }, v ? fix(v, 1) : '0'));
    }
    for (const v of this.sides.x) out.push(s('line', { class: 'grid', x1: sx(v), x2: sx(v), y1: y0, y2: y1 }));
    const inner = s('g', { 'clip-path': `url(#${this.id})` });
    for (const k of have) {
      const c = d[k], difference = Array.from(c.mean, (v, i) => v - c.cfd[i]), sd = c.sd ?? difference.map(() => 0);
      inner.append(s('path', { class: `band-${k}`, d: bandPath(c.x, difference, sd, d.bandSd, sx, sy) }), s('path', { class: `diff-${k}`, d: linePath(c.x, difference, sx, sy) }));
      // One arrowhead per stretch that leaves the scale.
      let run = null;
      const flush = () => { if (run) { const x = sx(c.x[run.i]), up = run.v > 0, y = up ? y0 + 1 : y1 - 1; out.push(s('path', { class: `over-${k}`, d: `M${x - 5} ${y + (up ? 7 : -7)}h10l-5 ${up ? -7 : 7}z` })); run = null; } };
      difference.forEach((v, i) => { if (Math.abs(v) > this.limit) { if (!run || Math.abs(v) > Math.abs(run.v)) run = { i, v }; } else flush(); });
      flush();
    }
    out.push(inner, s('text', { class: 'axis', x: -(y0 + y1) / 2, y: 12, transform: 'rotate(-90)', 'text-anchor': 'middle' }, 'ΔCp'));
    this.svg.replaceChildren(...out);
  }
}

/** Key of these plots, both surfaces in one picture: list items for a ul.keys. */
export function markKey(which, outside = false) {
  const both = (name) => ['upper', 'lower'].map((side, i) => s('path', { class: `${name}-${side}`, d: `M0 ${4 + 6 * i}h30` }));
  const band = ['upper', 'lower'].map((side, i) => (outside ? s('path', { class: `hatch-${side}`, d: `M0 ${7 + 7 * i}${'l7 -7m0 7'.repeat(4)}` }) : s('path', { class: `band-${side}`, d: `M0 ${7 * i}h30v7H0z` })));
  const shapes = {
    surrogate: [outside ? 'surrogate, extrapolated' : 'surrogate with band', ...band, ...both('sur')],
    cfd: ['CFD, dashed on the lower surface', ...both('cfd')],
    tunnel: ['tunnel, upper and lower', s('circle', { class: 'tap', cx: 8, cy: 7, r: 3.6 }), s('rect', { class: 'tap', x: 19, y: 3.8, width: 6.4, height: 6.4 })],
    suspect: ['suspect tap', s('circle', { class: 'tap', cx: 15, cy: 7, r: 3.6 }), s('path', { class: 'suspect', d: 'M9 1l12 12m0-12L9 13' })],
    out: ['shock region that target A2 leaves out', s('path', { class: 'out-upper', d: 'M4 0h22v14H4z' })],
    star: ['Cp*, local Mach 1', s('path', { class: 'star', d: 'M0 7h30' })],
  };
  return which.map((k) => {
    const [text, ...marks] = shapes[k], picture = s('svg', { viewBox: '0 0 30 14', 'aria-hidden': 'true', class: outside ? 'outside' : null });
    picture.append(...marks);
    return h('li', picture, h('span', text));
  });
}
