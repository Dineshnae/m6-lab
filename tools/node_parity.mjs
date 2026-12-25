// Compare app/js/model.js with the Python predictions stored by m6sur.export, and time predict().
//   node tools/node_parity.mjs <folder with model.json and reference.json> [other reference file]
// Exit code 1 if a limit is exceeded: |dCp| 1e-4, relative difference of any standard deviation 1e-3.
import fs from 'node:fs';
import path from 'node:path';
import { loadModel, decodeArray, bytesFromBase64 } from '../app/js/model.js';

const [folder, other] = process.argv.slice(2);
if (!folder) throw new Error('usage: node tools/node_parity.mjs <data folder> [reference file]');
const read = (f) => JSON.parse(fs.readFileSync(f, 'utf8'));
const raw = read(path.join(folder, 'model.json'));
const { cases } = read(other ?? path.join(folder, 'reference.json'));

const t0 = performance.now(), model = loadModel(raw), loadMs = performance.now() - t0;
const relative = (a, b) => Math.abs(a / b - 1);
const total = { cp: 0, sd: 0, load: 0, loadSd: 0 };
let failed = 0;
const log = cases.length <= 12 ? console.log : () => {};
log('  mach   alpha  max|dCp|   rel. dsd   rel. dload  rel. dload sd  inside  nearest');
for (const c of cases) {
  const p = model.predict(c.mach, c.alpha_deg), cp = decodeArray(c.cp), sd = decodeArray(c.sd);
  const worst = { cp: 0, sd: 0, load: 0, loadSd: 0 };
  if (p.cp.length !== cp.length || p.sd.length !== sd.length || !cp.length) throw new Error('vertex counts differ');
  for (let i = 0; i < cp.length; i++) {
    const d = Math.abs(p.cp[i] - cp[i]), r = relative(p.sd[i], sd[i]);
    if (!(d <= worst.cp)) worst.cp = d;           // written so that NaN is kept and fails below
    if (!(r <= worst.sd)) worst.sd = r;
  }
  for (const [name, want] of Object.entries(c.loads ?? {})) {
    worst.load = Math.max(worst.load, relative(p.loads[name].mean, want.mean));
    worst.loadSd = Math.max(worst.loadSd, relative(p.loads[name].sd, want.sd));
  }
  const same = p.inside === c.inside && p.nearest.case_id === c.nearest;
  const ok = worst.cp < 1e-4 && worst.sd < 1e-3 && worst.load < 1e-3 && worst.loadSd < 1e-3 && same;
  if (!ok) failed++;
  for (const k of Object.keys(total)) if (!(worst[k] <= total[k])) total[k] = worst[k];
  const e = (v) => v.toExponential(2).padStart(9);
  (ok ? log : console.log)(`${c.mach.toFixed(4)} ${c.alpha_deg.toFixed(3).padStart(6)} ${e(worst.cp)}  ${e(worst.sd)}  ${e(worst.load)}  ${e(worst.loadSd)}     ${
    String(p.inside).padEnd(6)}  ${p.nearest.case_id}${ok ? '' : '  FAILED'}`);
}

// Both base64 routes must give the same bytes.
const text = raw.mean.b64, a = Buffer.from(text, 'base64'), b = bytesFromBase64(text, false), n = bytesFromBase64(text);
if (Buffer.compare(a, b) || Buffer.compare(a, n)) { failed++; console.log('base64 decoder FAILED'); }

const times = [];
for (let i = 0; i < 60; i++) {
  const [m, al] = model.inputs, t = performance.now();
  model.predict(m.min + ((m.max - m.min) * i) / 60, al.min + ((al.max - al.min) * (59 - i)) / 60);
  times.push(performance.now() - t);
}
const settled = times.slice(20).sort((x, y) => x - y);
console.log(`${cases.length} conditions, ${raw.n_vertices} vertices, ${raw.n_modes} modes, modes as ${raw.modes.dtype}`);
console.log(`largest: |dCp| ${total.cp.toExponential(2)}, sd ${total.sd.toExponential(2)}, loads ${total.load.toExponential(2)}, loads sd ${total.loadSd.toExponential(2)} (relative)`);
console.log(`loadModel ${loadMs.toFixed(1)} ms; predict median ${settled[20].toFixed(2)} ms, slowest ${settled.at(-1).toFixed(2)} ms after warm-up, first ${times[0].toFixed(2)} ms (Node ${process.version})`);
console.log(failed ? `${failed} FAILED` : 'parity passed');
process.exitCode = failed ? 1 : 0;
