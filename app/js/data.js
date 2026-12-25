// Loading and decoding of the data files described in docs/plan/SPEC.md, section 8.4. No DOM.

const TYPES = {
  float32: Float32Array, float64: Float64Array,
  int8: Int8Array, uint8: Uint8Array, int16: Int16Array, uint16: Uint16Array,
  int32: Int32Array, uint32: Uint32Array,
};

function bytesFromBase64(text) {
  if (Uint8Array.fromBase64) return Uint8Array.fromBase64(text);
  const s = atob(text), out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

/**
 * Decode {"dtype", "shape", "b64", "scale"?, "offset"?}. Plain arrays pass through.
 * scale and offset may be one number, one per column (last dimension) or one per row (first dimension).
 */
export function decode(a) {
  if (Array.isArray(a) || ArrayBuffer.isView(a)) return a;
  const Type = TYPES[a.dtype];
  if (!Type) throw new Error(`Unknown array type ${a.dtype}`);
  const raw = new Type(bytesFromBase64(a.b64).buffer);
  const size = a.shape.reduce((p, q) => p * q, 1);
  if (raw.length !== size) throw new Error(`Array holds ${raw.length} values, shape says ${size}`);
  if (a.scale === undefined && a.offset === undefined) return raw;
  const scale = a.scale ?? 1, offset = a.offset ?? 0;
  const cols = a.shape.length > 1 ? a.shape[a.shape.length - 1] : 1;
  const pick = (v, i) => {
    if (!Array.isArray(v)) return v;
    if (v.length === 1) return v[0];
    return v.length === cols ? v[i % cols] : v[Math.floor(i / (size / v.length))];
  };
  const out = new Float32Array(size);
  for (let i = 0; i < size; i++) out[i] = raw[i] * pick(scale, i) + pick(offset, i);
  return out;
}

/** CSV with a header row to an array of objects. Handles quoted fields; numbers become numbers. */
export function parseCsv(text) {
  const rows = [];
  let row = [], cell = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') { row.push(cell); cell = ''; }
    else if (c === '\n') { row.push(cell.replace(/\r$/, '')); rows.push(row); row = []; cell = ''; }
    else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  const head = rows.shift() ?? [];
  return rows.filter((r) => r.some((v) => v !== '')).map((r) =>
    Object.fromEntries(head.map((h, i) => {
      const v = (r[i] ?? '').trim();
      return [h.trim(), v !== '' && !Number.isNaN(Number(v)) ? Number(v) : v];
    })));
}

/** Fetch text and report the bytes received. A missing optional file gives null. */
export async function loadText(url, { optional = false, onBytes } = {}) {
  const res = await fetch(url).catch((e) => { throw new Error(`${url}: ${e.message}`); }); // the browser's own message does not name the file
  if (!res.ok) {
    if (optional) return null;
    throw new Error(`${url}: HTTP ${res.status}`);
  }
  if (!res.body || !onBytes) return res.text();
  const reader = res.body.getReader(), parts = [];
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value);
    onBytes(value.length);
  }
  return new Blob(parts).text();
}

export async function loadJson(url, options) {
  const text = await loadText(url, options);
  try { return text === null ? null : JSON.parse(text); } catch (e) { throw new Error(`${url}: ${e.message}`); }
}

/** Station side with its points sorted from leading to trailing edge. */
function prepareSide(side) {
  const x = decode(side.x_c), v0 = decode(side.v0), v1 = decode(side.v1), w = decode(side.w);
  const order = Array.from(x, (_, i) => i).sort((a, b) => x[a] - x[b]);
  const n = order.length;
  return {
    n,
    x: Float32Array.from(order, (i) => x[i]),
    v0: Uint32Array.from(order, (i) => v0[i]),
    v1: Uint32Array.from(order, (i) => v1[i]),
    w: Float32Array.from(order, (i) => w[i]),
  };
}

export function prepareMesh(raw) {
  const mesh = {
    nVertices: raw.n_vertices,
    nTriangles: raw.n_triangles,
    positions: Float32Array.from(decode(raw.positions)),
    normals: Float32Array.from(decode(raw.normals)),
    indices: decode(raw.indices),
    stations: raw.stations.map((s) => ({
      eta: s.eta, y: s.y, xLe: s.x_le, chord: s.chord,
      upper: prepareSide(s.upper), lower: prepareSide(s.lower),
    })),
  };
  if (mesh.positions.length !== 3 * mesh.nVertices) throw new Error('mesh.json: wrong number of vertices');
  return mesh;
}

/** Chord at the root in metres, from the stations of the mesh. x/c of the taps in tunnel.csv is on the chord of the same wing. */
export function rootChord(stations) {
  const a = stations[0], b = stations.at(-1);
  return a.chord - ((b.chord - a.chord) * a.y) / (b.y - a.y);
}

/** tunnel.csv to a list of conditions, each with its taps grouped by section 1 to 7. */
export function groupTunnel(rows) {
  const tests = new Map();
  for (const r of rows) {
    const key = String(r.test);
    if (!tests.has(key)) {
      tests.set(key, { test: key, mach: r.mach, alpha: r.alpha_deg, sections: Array.from({ length: 7 }, () => []) });
    }
    tests.get(key).sections[r.section - 1]?.push({
      x: r.x_c, cp: r.cp, upper: r.surface === 'upper', suspect: r.flag !== '' && r.flag !== undefined, flag: r.flag,
    });
  }
  return [...tests.values()].sort((a, b) => a.mach - b.mach || a.alpha - b.alpha);
}

/** Tests in groups of nearly the same Mach number, each sorted by angle of attack. */
export function groupTests(tests) {
  const groups = [];
  for (const t of [...tests].sort((a, b) => a.mach - b.mach)) {
    const g = groups.at(-1);
    if (g && t.mach - g.at(-1).mach < 0.015) g.push(t); else groups.push([t]);
  }
  return groups.map((g) => ({ mach: g.reduce((q, t) => q + t.mach, 0) / g.length, tests: g.sort((a, b) => a.alpha - b.alpha) }));
}

/** cases.csv rows with the columns the page needs, whatever else the file holds. */
export const prepareCases = (rows) => rows.map((r) => ({
  id: String(r.case_id), mach: r.mach, alpha: r.alpha_deg ?? r.alpha, split: r.split, status: r.status ?? '',
  accepted: String(r.accepted_by ?? ''), // the rule that let the run into the dataset, if the file names it
  error: typeof r.surrogate_cv_rmse === 'number' ? r.surrogate_cv_rmse : null, // RMS error in Cp of a surrogate that was fitted without this run
}));

/** cfd.json: Cp of stored CFD runs at the mesh vertices, decoded on first use. set: "training", or another word for runs that the surrogate has not seen; if the file does not say, the list of the runs does. */
export const prepareCfd = (raw, cases = []) => (raw?.cases ?? []).map((c) => {
  let field = null;
  return { id: c.case_id, mach: c.mach, alpha: c.alpha_deg, set: c.set ?? cases.find((q) => q.id === c.case_id)?.split ?? null, get cp() { return (field ??= decode(c.cp)); } };
});

/**
 * Flow layers of one CFD solution: typed views into its .bin file, checked against the format in REPORT_SCHEMA.md.
 * Returns { sonic: { position, index, scalar }, friction: { position, offsets, time, scalar }, vortex: ... }; a layer may be missing.
 */
export function prepareFlow(doc, buffer) {
  const read = (a, type) => {
    if (!a) return null;
    const Type = TYPES[a.dtype];
    if (!Type || (type && a.dtype !== type)) throw new Error(`Array type ${a.dtype} is not expected here`);
    return new Type(buffer, a.offset, a.count);
  };
  const out = {};
  for (const [name, layer] of Object.entries(doc.layers ?? {})) {
    const position = read(layer.position, 'float32'), n = position.length / 3, scalar = read(layer.scalar, 'float32');
    if (!Number.isInteger(n) || (scalar && scalar.length !== n)) throw new Error(`${name}: positions and scalars do not fit`);
    if (!n) continue;
    if (layer.kind === 'mesh') {
      const index = read(layer.index);
      if (index.length % 3 || index.some((i) => i >= n)) throw new Error(`${name}: an index points past the last vertex`);
      out[name] = { position, index, scalar };
    } else {
      const offsets = read(layer.offsets), time = read(layer.time, 'float32');
      if (offsets[offsets.length - 1] > n || offsets.some((v, i) => i && v < offsets[i - 1]) || (time && time.length !== n)) throw new Error(`${name}: offsets or times do not fit`);
      out[name] = { position, offsets, time, scalar, spacing: name === 'friction' ? doc.settings?.friction_spacing_m : undefined };
    }
  }
  return out;
}

/** One case of the flow index: its description and its layers. */
export async function loadFlow(folder, file) {
  const doc = await loadJson(folder + file);
  const res = await fetch(folder + doc.bin);
  if (!res.ok) throw new Error(`${doc.bin}: HTTP ${res.status}`);
  return { doc, layers: prepareFlow(doc, await res.arrayBuffer()) };
}

/** Let the browser paint before heavy work starts. The timer serves pages that are not on screen. */
export const breathe = () => new Promise((done) => {
  const timer = setTimeout(done, 60);
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(() => setTimeout(() => { clearTimeout(timer); done(); }, 0));
});
