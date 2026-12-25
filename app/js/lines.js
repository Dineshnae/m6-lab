// Preparation of the flow lines for drawing: which ones to leave out while the wing is small, and one record per segment. No DOM, no three.js.

export const SPACING = 0.007; // metres between neighbouring surface lines, if the flow file does not state it

/**
 * Level of each line: those of level 0 are about four spacings apart, with level 1 about two, level 2 is the rest. So the page
 * can leave lines out evenly while the wing is small on the screen. Long lines are placed first.
 */
export function levels({ position: p, offsets }, spacing = SPACING) {
  const n = offsets.length - 1, level = new Uint8Array(n).fill(2), length = new Float32Array(n);
  const walk = (k, d, visit) => { // points along line k, at most d apart
    for (let i = offsets[k]; i < offsets[k + 1] - 1; i++) {
      const a = 3 * i, dx = p[a + 3] - p[a], dy = p[a + 4] - p[a + 1], dz = p[a + 5] - p[a + 2], m = Math.max(1, Math.ceil(Math.hypot(dx, dy, dz) / d));
      for (let j = 0; j < m; j++) visit(p[a] + (dx * j) / m, p[a + 1] + (dy * j) / m, p[a + 2] + (dz * j) / m, Math.hypot(dx, dy, dz) / m);
    }
  };
  for (let k = 0; k < n; k++) walk(k, 1, (x, y, z, l) => { length[k] += l; });
  const order = Array.from({ length: n }, (_, k) => k).sort((i, j) => length[j] - length[i]);
  for (const [l, d] of [[0, 3.1 * spacing], [1, 1.55 * spacing]]) {
    const cells = new Map(), key = (x, y, up) => 2 * ((Math.floor(x / d) + 4096) * 8192 + Math.floor(y / d) + 4096) + up;
    const add = (k) => walk(k, d / 2, (x, y, z) => { const c = key(x, y, z >= 0 ? 1 : 0), list = cells.get(c); if (list) list.push(x, y); else cells.set(c, [x, y]); });
    const near = (x, y, z) => {
      for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) {
        const list = cells.get(key(x + i * d, y + j * d, z >= 0 ? 1 : 0));
        if (list) for (let q = 0; q < list.length; q += 2) if ((list[q] - x) ** 2 + (list[q + 1] - y) ** 2 < d * d) return true;
      }
      return false;
    };
    for (const k of order) if (level[k] < l) add(k);
    for (const k of order) {
      if (level[k] < l) continue;
      let close = 0, all = 0;
      walk(k, d / 2, (x, y, z) => { all++; if (near(x, y, z)) close++; });
      if (all && close < 0.2 * all) { level[k] = l; add(k); }
    }
  }
  return level;
}

export const FLOATS = 17; // per segment: previous, start, end, next (3 each), time (2), scalar (2), level + phase

/** One instance per segment. Lines are given a phase each, so that their pulses do not march in step. */
export function segments({ position, offsets, time, scalar }, level) {
  let n = 0;
  for (let k = 0; k + 1 < offsets.length; k++) n += Math.max(0, offsets[k + 1] - offsets[k] - 1);
  const out = new Float32Array(FLOATS * n);
  let q = 0;
  for (let k = 0; k + 1 < offsets.length; k++) {
    const first = offsets[k], last = offsets[k + 1] - 1, phase = (level ? level[k] : 0) + 0.999 * ((k * 0.61803398875) % 1);
    for (let i = first; i < last; i++) {
      const points = [Math.max(first, i - 1), i, i + 1, Math.min(last, i + 2)];
      for (const p of points) { out[q++] = position[3 * p]; out[q++] = position[3 * p + 1]; out[q++] = position[3 * p + 2]; }
      out[q++] = time ? time[i] : 0; out[q++] = time ? time[i + 1] : 0;
      out[q++] = scalar ? scalar[i] : 0; out[q++] = scalar ? scalar[i + 1] : 0;
      out[q++] = phase;
    }
  }
  return { data: out, count: n };
}
