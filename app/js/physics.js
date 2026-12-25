// Small numerical helpers. No DOM, no dependencies; tested in dev/test.mjs.

const GAMMA = 1.4;

/** Cp at which the local flow is sonic, isentropic relation, for free-stream Mach number M. */
export function cpStar(M, g = GAMMA) {
  const ratio = (1 + ((g - 1) / 2) * M * M) / ((g + 1) / 2);
  return (2 / (g * M * M)) * (ratio ** (g / (g - 1)) - 1);
}

/** Field values along one side of a station: w f[v0] + (1 - w) f[v1]. Writes into `out`. */
export function sampleStation(side, field, out) {
  for (let i = 0; i < side.n; i++) {
    out[i] = side.w[i] * field[side.v0[i]] + (1 - side.w[i]) * field[side.v1[i]];
  }
  return out;
}

/** Linear interpolation in a table sorted by x. Clamped at the ends. */
export function interpolate(xs, ys, x) {
  const n = xs.length;
  if (x <= xs[0]) return ys[0];
  if (x >= xs[n - 1]) return ys[n - 1];
  let lo = 0, hi = n - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (xs[mid] <= x) lo = mid; else hi = mid;
  }
  const span = xs[hi] - xs[lo];
  return span > 0 ? ys[lo] + ((ys[hi] - ys[lo]) * (x - xs[lo])) / span : ys[lo];
}

/** x/c of the last crossing from supersonic (Cp < Cp*) to subsonic flow, or null. */
export function lastSonicCrossing(xs, cp, star) {
  for (let i = xs.length - 1; i > 0; i--) {
    if (cp[i - 1] < star && cp[i] >= star) {
      const t = (star - cp[i - 1]) / (cp[i] - cp[i - 1]);
      return xs[i - 1] + t * (xs[i] - xs[i - 1]);
    }
  }
  return null;
}

/** Convex hull of [x, y] points, counter-clockwise. */
export function convexHull(points) {
  const p = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (p.length < 3) return p;
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = (list) => {
    const h = [];
    for (const q of list) {
      while (h.length > 1 && cross(h[h.length - 2], h[h.length - 1], q) <= 0) h.pop();
      h.push(q);
    }
    h.pop();
    return h;
  };
  return [...half(p), ...half(p.reverse())];
}

/** Exact 95 % interval (Clopper and Pearson) for k successes in n trials. It holds for a single trial as well. */
export function exactInterval(k, n) {
  if (!(n > 0)) return null;
  const atLeast = (j, p) => { let c = 1, s = 0; for (let i = 0; i <= n; i++) { if (i >= j) s += c * p ** i * (1 - p) ** (n - i); c = (c * (n - i)) / (i + 1); } return s; };
  const low = (j) => { // the rate at which j or more successes have a chance of 2.5 %
    let a = 0, b = j ? 1 : 0;
    for (let i = 0; i < 60; i++) { const m = (a + b) / 2; if (atLeast(j, m) < 0.025) a = m; else b = m; }
    return b;
  };
  return [low(k), 1 - low(n - k)];
}

/** Smallest of 1, 2, 5 x 10^n that is >= v. */
export function niceCeil(v) {
  if (!(v > 0)) return 1;
  const e = 10 ** Math.floor(Math.log10(v));
  for (const m of [1, 2, 5, 10]) if (m * e >= v * 0.999) return m * e;
  return 10 * e;
}

/**
 * The band that the page draws, from the calibration in model.json: its half-width is k times the stored one, which holds 68 % of the surface on average.
 * Without a factor for that level: two standard deviations, and the name says so.
 */
export function bandOf(calibration, level) {
  const k = calibration?.pointwise?.[level] / calibration?.sd_factor;
  return Number.isFinite(k) && k > 0 ? { k, level, name: `${Math.round(100 * level)} % band` } : { k: 2, level: null, name: 'band of ± 2 s.d.' };
}

/** The entry of `list` nearest to a condition, if it lies within the tolerance (or within a hair of it); otherwise null. */
export function nearestWithin(list, { mach, alpha }, tol) {
  let best = null, least = 1 + 1e-6;
  for (const c of list) {
    const d = Math.max(Math.abs(c.mach - mach) / tol.mach, Math.abs(c.alpha - alpha) / tol.alpha);
    if (d < least) { least = d; best = c; }
  }
  return best;
}

/** Is [x, y] inside the polygon? */
export function insidePolygon(polygon, x, y) {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [ax, ay] = polygon[i], [bx, by] = polygon[j];
    if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) inside = !inside;
  }
  return inside;
}

/** Even ticks for a colour bar: four or five steps, whichever is a round number. */
export function legendTicks(lo, hi) {
  const digitsOf = (v) => (String(+v.toPrecision(6)).split('.')[1] ?? '').length;
  const round = (v) => /^[1-9]$/.test(String(+v.toPrecision(6)).replace(/[.0]/g, ''));
  const n = [4, 5].find((k) => round((hi - lo) / k)) ?? 4, step = (hi - lo) / n;
  const digits = Math.max(digitsOf(step), digitsOf(lo), digitsOf(hi));
  return { values: Array.from({ length: n + 1 }, (_, k) => +(lo + k * step).toFixed(digits)), digits };
}

/** Largest difference of two arrays; NaN as soon as one value of either is not a finite number, so that such a result can never pass a limit. */
export function largestDifference(a, b) {
  let worst = 0;
  for (let i = 0; i < a.length; i++) {
    const d = Math.abs(a[i] - b[i]);
    if (!Number.isFinite(d)) return NaN;
    if (d > worst) worst = d;
  }
  return worst;
}

/** How many values of the arrays are not finite numbers. */
export function countInvalid(...arrays) {
  let n = 0;
  for (const a of arrays) for (let i = 0; i < a.length; i++) if (!Number.isFinite(a[i])) n++;
  return n;
}

/**
 * Line field == level on a triangle mesh, one segment per crossed triangle, linear inside each triangle.
 * Writes the end points into `start` and `end` (3 values each) and returns the number of segments.
 * Triangles with a value that is not finite are skipped.
 */
export function contour(indices, positions, field, level, start, end) {
  let n = 0;
  for (let t = 0; t < indices.length; t += 3) {
    const a = indices[t], b = indices[t + 1], c = indices[t + 2];
    const fa = field[a] - level, fb = field[b] - level, fc = field[c] - level;
    const A = fa >= 0, B = fb >= 0, C = fc >= 0;
    if ((A === B && B === C) || !Number.isFinite(fa + fb + fc)) continue;
    // The vertex alone on its side of the level; both crossed edges start there.
    let o = a, p = b, q = c, fo = fa, fp = fb, fq = fc;
    if (A === B) { o = c; p = a; q = b; fo = fc; fp = fa; fq = fb; } else if (A === C) { o = b; p = c; q = a; fo = fb; fp = fc; fq = fa; }
    const u = fo / (fo - fp), v = fo / (fo - fq);
    for (let k = 0; k < 3; k++) {
      const base = positions[3 * o + k];
      start[3 * n + k] = base + u * (positions[3 * p + k] - base);
      end[3 * n + k] = base + v * (positions[3 * q + k] - base);
    }
    n++;
  }
  return n;
}
