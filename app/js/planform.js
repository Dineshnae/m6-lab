// The wing from above with the tunnel stations: where they are, which one is meant, what was found at the taps, and how the flow runs along the wall.
import { s } from './dom.js';
import { table } from './colormaps.js';
import { SPACING, levels } from './lines.js';

const vik = table('vik');
export const colourOf = (v, limit) => { const i = 4 * Math.round(255 * Math.min(1, Math.max(0, (v + limit) / (2 * limit)))); return `rgb(${vik[i]} ${vik[i + 1]} ${vik[i + 2]})`; };

/**
 * SVG paths of the lines on the upper surface: `along` where the flow runs downstream, `back` where it runs upstream. The points of a line are in the
 * order of the flow; a line that comes around the nose from below begins where it reaches the upper side. level and most: lines of a higher level are
 * left out, and so is what lies beyond the span, on the rounded tip. X(y), Y(x): metres to pixels; steps below 1.5 pixels are joined.
 */
export function wallPaths({ position: p, offsets }, level, most, X, Y, span = Infinity) {
  const out = { along: '', back: '' };
  for (let k = 0; k + 1 < offsets.length; k++) {
    if (level[k] > most) continue;
    let last = null, kind = null, [x0, y0, x] = [0, 0, 0];
    for (let i = offsets[k]; i < offsets[k + 1]; i++) {
      if (!(p[3 * i + 2] > 0) || p[3 * i + 1] > span) { last = kind = null; continue; }
      const px = X(p[3 * i + 1]), py = Y(p[3 * i]);
      if (last === null) { [x0, y0, x, last] = [px, py, p[3 * i], i]; continue; }
      if (Math.hypot(px - x0, py - y0) < 1.5 && i < offsets[k + 1] - 1) continue;
      const now = p[3 * i] >= x ? 'along' : 'back';
      out[now] += `${now === kind ? '' : `M${x0.toFixed(1)} ${y0.toFixed(1)}`}L${px.toFixed(1)} ${py.toFixed(1)}`;
      [x0, y0, x, last, kind] = [px, py, p[3 * i], i, now];
    }
  }
  return out;
}

/**
 * stations: [{ eta, y, xLe, chord }] of the mesh. marked: index of the station to stress; only: draw no other. pick(i): makes the lines clickable.
 * dots: [{ station, x (of the chord), value }] drawn on the station lines, coloured within +/- limit; value null gives an empty dot.
 * lines: surface lines of a CFD solution ({ position, offsets, spacing }, see prepareFlow).
 */
export function planform(svg, { stations, marked, only = false, dots = [], limit = 0.2, pick, lines = null }) {
  const at = (key, y) => { const [a, b] = [stations[0], stations.at(-1)]; return a[key] + ((b[key] - a[key]) * (y - a.y)) / (b.y - a.y); };
  const span = stations[0].y / stations[0].eta, corners = [[at('xLe', 0), 0], [at('xLe', span), span], [at('xLe', span) + at('chord', span), span], [at('xLe', 0) + at('chord', 0), 0]];
  let level = null, of = null;
  const draw = () => {
    const w = svg.clientWidth, h = svg.clientHeight;
    if (!w || !h) return;
    // Seen from above, flow from top to bottom of the picture, root on the left.
    const length = Math.max(...corners.map((c) => c[0])), top = 22, k = Math.min((w - 8) / span, (h - top - 20) / length), left = (w - k * span) / 2;
    const X = (y) => left + k * y, Y = (x) => top + k * x;
    const taken = []; // of the names along the trailing edge: from, to
    const out = [s('path', { class: 'outline', d: corners.map(([x, y], i) => `${i ? 'L' : 'M'}${X(y).toFixed(1)} ${Y(x).toFixed(1)}`).join('') + 'Z' })];
    out.push(s('path', { class: 'zero', fill: 'none', d: `M${X(0.05 * span)} ${Y(0) - 18}v13m-3.5 -5l3.5 5l3.5 -5` }), s('text', { class: 'tick', x: X(0.05 * span) + 9, y: Y(0) - 8 }, 'flow'));
    if (lines) {
      if (of !== lines) { level = levels(lines, lines.spacing); of = lines; }
      const d = wallPaths(lines, level, 2 * (lines.spacing ?? SPACING) * k > 4 ? 1 : 0, X, Y, span);
      out.push(s('path', { class: 'wall', d: d.along }), s('path', { class: 'wall back', d: d.back }));
    }
    stations.forEach((q, i) => {
      if (only && i !== marked) return;
      const x = X(q.y), line = s('line', { class: `station${i === marked ? ' worst' : ''}`, x1: x, x2: x, y1: Y(q.xLe), y2: Y(q.xLe + q.chord) });
      out.push(line);
      if (pick) { const hit = s('rect', { x: x - 5, width: 10, y: Y(q.xLe), height: k * q.chord, fill: 'transparent', style: 'cursor:pointer' }); hit.addEventListener('click', () => pick(i)); out.push(hit); }
    });
    // Names in the order of their importance, the marked station first. One without room for itself is left out.
    for (const i of (only ? [marked] : [marked, 0, 6, 2, 3, 1, 4, 5]).filter((n, j, all) => stations[n] && all.indexOf(n) === j)) {
      const q = stations[i], name = i && !only ? q.eta.toFixed(2) : `η ${q.eta.toFixed(2)}`, half = 3.6 * name.length, x = Math.min(X(q.y), w - half);
      if (taken.some(([a, b]) => x + half + 7 > a && x - half - 7 < b)) continue;
      taken.push([x - half, x + half]);
      out.push(s('text', { class: 'tick', x, y: Y(q.xLe + q.chord) + 14, 'text-anchor': 'middle' }, name));
    }
    for (const d of dots) {
      const q = stations[d.station];
      out.push(s('circle', { cx: X(q.y).toFixed(1), cy: Y(q.xLe + d.x * q.chord).toFixed(1), r: 2.7, style: `fill:${d.value === null ? 'var(--bg)' : colourOf(d.value, limit)}` }));
    }
    svg.replaceChildren(...out);
  };
  new ResizeObserver(draw).observe(svg);
  return { set(more) { ({ marked = marked, dots = dots, lines = lines } = more); draw(); } };
}
