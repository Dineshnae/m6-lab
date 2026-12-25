// The surrogate in the browser: modes weighted by functions of Mach number and angle of attack. No DOM and no dependencies; also runs under Node.
// model.json states these functions in one of two ways: Gaussian processes (POD + GP, written by src/m6sur/export.py), or splines through a
// table ("field": {"type": "table"}), the compressed copy of a neural-field ensemble (written by src/m6sur/export_field.py).

const TYPES = {
  float32: Float32Array, float64: Float64Array, int8: Int8Array, uint8: Uint8Array,
  int16: Int16Array, uint16: Uint16Array, int32: Int32Array, uint32: Uint32Array,
};

/** Bytes of a base64 string. The second branch serves browsers without Uint8Array.fromBase64. */
export function bytesFromBase64(text, native = typeof Uint8Array.fromBase64 === 'function') {
  if (native) return Uint8Array.fromBase64(text);
  const s = atob(text), out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

/**
 * Decode {"dtype", "shape", "b64"}: little-endian, row-major. All browsers in use run on little-endian machines.
 * With "scale" (one number, or one per column) and "offset", value = raw * scale + offset, as Float32Array.
 */
export function decodeArray(a) {
  const Type = TYPES[a.dtype];
  if (!Type) throw new Error(`Unknown array type ${a.dtype}`);
  const raw = new Type(bytesFromBase64(a.b64).buffer);
  const size = a.shape.reduce((p, q) => p * q, 1);
  if (raw.length !== size) throw new Error(`Array holds ${raw.length} values, its shape says ${size}`);
  if (a.scale === undefined && a.offset === undefined) return raw;
  const columns = a.shape[a.shape.length - 1], offset = a.offset ?? 0;
  const scale = Array.isArray(a.scale) ? a.scale : new Array(columns).fill(a.scale ?? 1);
  if (scale.length !== columns) throw new Error(`${scale.length} scales for ${columns} columns`);
  const out = new Float32Array(size);
  for (let i = 0; i < size; i++) out[i] = raw[i] * scale[i % columns] + offset;
  return out;
}

/**
 * Several Gaussian processes on the same training inputs, Matern 5/2 kernel with one length scale per input.
 * evaluate(u, v) fills `mean` and `variance` (nugget included). u and v are the scaled inputs.
 */
class ProcessBank {
  constructor(raw, trainX) {
    this.x = trainX;                                  // n x 2
    this.n = trainX.length / 2;
    this.count = raw.mean.length;
    this.raw = raw;
    this.alpha = decodeArray(raw.alpha);              // count x n
    this.chol = decodeArray(raw.chol);                // count x n(n+1)/2, lower triangle row by row
    this.packed = (this.n * (this.n + 1)) / 2;
    if (this.alpha.length !== this.count * this.n || this.chol.length !== this.count * this.packed) {
      throw new Error('model.json: Gaussian-process arrays do not match the number of training runs');
    }
    this.k = new Float64Array(this.n);                // scratch
    this.mean = new Float64Array(this.count);
    this.variance = new Float64Array(this.count);
  }

  evaluate(u, v) {
    const { x, n, k, alpha, chol, raw } = this, root5 = Math.sqrt(5);
    for (let q = 0; q < this.count; q++) {
      const [lu, lv] = raw.length_scales[q];
      let sum = 0;
      for (let i = 0; i < n; i++) {
        const du = (u - x[2 * i]) / lu, dv = (v - x[2 * i + 1]) / lv, r2 = du * du + dv * dv, r = Math.sqrt(r2);
        k[i] = (1 + root5 * r + (5 / 3) * r2) * Math.exp(-root5 * r);
        sum += k[i] * alpha[q * n + i];
      }
      // Solve L z = k in place; the explained variance is |z|^2.
      let explained = 0, p = q * this.packed;
      for (let i = 0; i < n; i++) {
        let z = k[i];
        for (let j = 0; j < i; j++) z -= chol[p++] * k[j];
        z /= chol[p++];
        k[i] = z;
        explained += z * z;
      }
      this.mean[q] = raw.mean[q] + sum;
      this.variance[q] = raw.signal_variance[q] * Math.max(1 + raw.nugget[q] - explained, 0);
    }
  }
}

/** Is the point inside the convex polygon (corners counter-clockwise) or within 1e-9 of it, in scaled inputs? */
function insidePolygon(corners, u, v) {
  for (let i = 0; i < corners.length; i++) {
    const [au, av] = corners[i], [bu, bv] = corners[(i + 1) % corners.length];
    const eu = bu - au, ev = bv - av;
    if (!((eu * (v - av) - ev * (u - au)) / Math.hypot(eu, ev) >= -1e-9)) return false; // also false for NaN
  }
  return corners.length > 2;
}

// The two ways to state the field. Each returns fill(mach, alpha, u, v, cp, sd); u and v are the scaled inputs.

/** POD modes with Gaussian processes. sd: variance of the coefficients, POD remainder and floor. */
function processField(obj, trainX) {
  const V = obj.n_vertices, K = obj.n_modes;
  const mean = decodeArray(obj.mean), modes = decodeArray(obj.modes), trunc = decodeArray(obj.trunc);
  if (mean.length !== V || trunc.length !== V || modes.length !== V * K) throw new Error('model.json: wrong number of vertices');
  const coefficients = new ProcessBank(obj.gp, trainX), { floor, sd_factor: sdFactor } = obj.calibration, floor2 = floor * floor;
  return (mach, alpha, u, v, cp, sd) => {
    coefficients.evaluate(u, v);
    const a = coefficients.mean, s2 = coefficients.variance;
    for (let i = 0, p = 0; i < V; i++) {
      let value = mean[i], variance = trunc[i] * trunc[i] + floor2;
      for (let k = 0; k < K; k++, p++) {
        const phi = modes[p];
        value += a[k] * phi;
        variance += s2[k] * phi * phi;
      }
      cp[i] = value;
      sd[i] = sdFactor * Math.sqrt(variance);
    }
  };
}

/** The four cubic B-splines that are not zero at x, into b. Returns the number of the first one, or -1 if x is outside the knots. */
function basis(knots, x, b) {
  const n = knots.length - 4;
  if (!(x >= knots[3] && x <= knots[n])) return -1;                                   // also for NaN
  let i = 3;
  while (i < n - 1 && x >= knots[i + 1]) i++;
  b[0] = 1;
  for (let d = 1; d <= 3; d++) {
    let saved = 0;
    for (let r = 0; r < d; r++) {
      const right = knots[i + r + 1] - x, left = x - knots[i + r + 1 - d], q = b[r] / (right + left);
      b[r] = saved + right * q;
      saved = left * q;
    }
    b[d] = saved;
  }
  return i - 3;
}

/** Cp and sd each as mean + modes, weighted by splines in Mach and alpha. Outside the table every value is NaN. */
function tableField(obj) {
  const { mach, alpha: angle, sd: spread } = obj.field, V = obj.n_vertices, rows = mach.knots.length - 4, columns = angle.knots.length - 4;
  const bm = new Float64Array(4), ba = new Float64Array(4);
  const part = (rawMean, rawModes, rawCoefficients) => {
    const K = rawModes.shape[1], mean = decodeArray(rawMean), modes = decodeArray(rawModes), c = decodeArray(rawCoefficients), a = new Float64Array(K);
    if (mean.length !== V || modes.length !== V * K || c.length !== rows * columns * K) throw new Error('model.json: the arrays of the table do not fit together');
    return (i, j, out, least) => {
      a.fill(0);
      for (let q = 0; q < 16; q++) {
        const w = bm[q >> 2] * ba[q & 3], first = ((i + (q >> 2)) * columns + j + (q & 3)) * K;
        for (let k = 0; k < K; k++) a[k] += w * c[first + k];
      }
      for (let v = 0, p = 0; v < V; v++) {
        let value = mean[v];
        for (let k = 0; k < K; k++) value += a[k] * modes[p++];
        out[v] = value < least ? least : value;
      }
    };
  };
  const fillCp = part(obj.mean, obj.modes, obj.field.coefficients), fillSd = part(spread.mean, spread.modes, spread.coefficients);
  return (m, alpha, u, v, cp, sd) => {
    const i = basis(mach.knots, m, bm), j = basis(angle.knots, alpha, ba);
    if (i < 0 || j < 0) { cp.fill(NaN); sd.fill(NaN); return; }
    fillCp(i, j, cp, -Infinity);
    fillSd(i, j, sd, spread.least);
  };
}

/** Build the model from the parsed model.json. */
export function loadModel(obj) {
  if (obj.version !== 1) throw new Error(`model.json: unknown version ${obj.version}`);
  if (obj.field && obj.field.type !== 'table') throw new Error(`model.json: unknown field type ${obj.field.type}`);
  const V = obj.n_vertices, [lo0, lo1] = obj.input_lo, [span0, span1] = obj.input_span;
  const trainX = Float64Array.from(obj.train.flatMap((t) => [(t.mach - lo0) / span0, (t.alpha_deg - lo1) / span1]));
  const fill = obj.field ? tableField(obj) : processField(obj, trainX);
  const loads = obj.loads ? new ProcessBank(obj.loads, trainX) : null;
  const corners = obj.envelope.polygon.map(([m, a]) => [(m - lo0) / span0, (a - lo1) / span1]);

  function nearestRun(u, v) {
    let best = 0, least = Infinity;
    for (let i = 0; i < obj.train.length; i++) {
      const du = trainX[2 * i] - u, dv = trainX[2 * i + 1] - v, d = du * du + dv * dv;
      if (d < least) { least = d; best = i; }
    }
    const run = obj.train[best];
    return { case_id: run.case_id, mach: run.mach, alpha: run.alpha_deg };
  }

  return {
    inputs: obj.inputs.map(({ name, min, max, value }) => ({ name, min, max, value })),

    // `dataset` says whose CFD the model was trained on: show it wherever predictions are shown. `compression` is null for a model that runs as it
    // was fitted; for a compressed copy it holds the measured differences to the model that was scored.
    info: {
      kind: obj.kind, n_train: obj.n_train, n_modes: obj.n_modes, dataset: obj.dataset, cv: obj.cv,
      calibration: obj.calibration, notes: obj.notes, compression: obj.compression ?? null,
    },

    /**
     * Cp and its uncertainty `sd` at every vertex, for Mach number and angle of attack in degrees.
     * `sd` is the half-width of a 68 % band, surrogate error against CFD only (also for the loads). It is not the RMS error, and
     * +-2 sd is not a 95 % band: info.cv.coverage_1sd and coverage_2sd are the measured shares. The band of another level is
     * info.calibration.pointwise[level] / info.calibration.sd_factor times sd, its measured share info.cv.band_coverage[level].
     * Outside the envelope the values are extrapolated. `loads` is null if the model has none.
     */
    predict(mach, alpha) {
      const u = (mach - lo0) / span0, v = (alpha - lo1) / span1, cp = new Float32Array(V), sd = new Float32Array(V);
      fill(mach, alpha, u, v, cp, sd);
      let forces = null;
      if (loads) {
        loads.evaluate(u, v);
        forces = {};
        obj.loads.names.forEach((name, q) => {
          forces[name] = { mean: loads.mean[q], sd: obj.loads.sd_factor[q] * Math.sqrt(loads.variance[q]) };
        });
      }
      return { cp, sd, loads: forces, inside: insidePolygon(corners, u, v), nearest: nearestRun(u, v) };
    },
  };
}
