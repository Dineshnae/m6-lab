// node app/dev/test.mjs           Unit tests, library files, and the invented data in dev_data/.
// node app/dev/test.mjs real      The same data checks on data/ and js/model.js, and every panel built from data/report.json.
// node app/dev/test.mjs release   Everything that must be true before the page may be published. Each failure names what is missing.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import { install } from './dom_stub.mjs';

const document = install(); // before the modules of the page are loaded
const { cpStar, exactInterval, convexHull, interpolate, lastSonicCrossing, niceCeil, sampleStation, legendTicks, countInvalid, contour, nearestWithin, insidePolygon, largestDifference, bandOf } = await import('../js/physics.js');
const { decode, parseCsv, prepareMesh, prepareCases, prepareCfd, prepareFlow, groupTunnel, groupTests, rootChord } = await import('../js/data.js');
const { linePath, bandPath, scale, shockRegion } = await import('../js/cpplot.js');
const { axis, labelPlace } = await import('../js/chart.js');
const { crossSection, statusText } = await import('../js/controls.js');
const { doubtful, errorMap } = await import('../js/condmap.js');
const { meshNote, loadsTitle, loadErrors } = await import('../js/explorer.js');
const { coverage, held } = await import('../js/coverage.js');
const { failing, testPair, steepestRise } = await import('../js/pair.js');
const { wallPaths } = await import('../js/planform.js');
const { placeOf, positionOf, wayTo, along } = await import('../js/glide.js');
const { loadModel: browserModel } = await import('../js/model.js');
const { levels, segments, FLOATS } = await import('../js/lines.js');
const { table } = await import('../js/colormaps.js');
const { pieces, rich } = await import('../js/typeset.js');
const { METHODS, methodOf, show, fix } = await import('../js/dom.js');
const { CONFIG } = await import('../js/config.js');
const { claim, measured, failed, tally, tile, firstScreen, footer, notice, lead, origin } = await import('../js/panels/first.js');
const { testNote } = await import('../js/panels/reproduce.js');
const panels = { validation: 'validation', benchmark: 'benchmark', surrogate: 'surrogate', reproduce: 'reproduce' };
for (const k of Object.keys(panels)) panels[k] = (await import(`../js/panels/${k}.js`))[k];

const mode = process.argv[2] ?? (fs.existsSync(new URL('../dev_data/mesh.json', import.meta.url)) ? 'dev' : 'real'); // the public copy has no invented data
if (!['dev', 'real', 'release'].includes(mode)) throw new Error('Use no argument, "real" or "release"');
const real = mode !== 'dev', app = new URL('../', import.meta.url), at = (p) => new URL(p, app), read = (p) => fs.readFileSync(at(p), 'utf8'), json = (p) => JSON.parse(read(p));
const data = real ? 'data/' : 'dev_data/', reportFile = real ? 'data/report.json' : 'dev_data/report_sample.json';
const near = (a, b, tol) => assert.ok(Math.abs(a - b) <= tol, `${a} is not within ${tol} of ${b}`);
const tests = [], test = (name, f) => tests.push([name, f]);
const files = (dir, skip = []) => fs.readdirSync(at(dir), { withFileTypes: true }).flatMap((f) => (skip.includes(f.name) ? [] : f.isDirectory() ? files(`${dir}${f.name}/`, skip) : [`${dir}${f.name}`]));

// --- arithmetic ----------------------------------------------------------------------------------------------------------------------

test('Cp* matches the values in docs/research', () => {
  near(cpStar(0.8395), -0.32815, 5e-5); near(cpStar(0.7), -0.779, 5e-4); near(cpStar(0.92), -0.14645, 5e-5); near(cpStar(1), 0, 1e-12);
});
test('exact interval: 7 of 10 as in the tables, and a single trial', () => { for (const [k, n, lo, hi] of [[7, 10, 0.34755, 0.93326], [1, 1, 0.025, 1], [0, 1, 0, 0.975]]) { const [a, b] = exactInterval(k, n); near(a, lo, 1e-4); near(b, hi, 1e-4); } assert.equal(exactInterval(0, 0), null); });
test('hull, point in polygon, cross-section', () => {
  assert.equal(convexHull([[0, 0], [1, 0], [1, 1], [0, 1], [0.5, 0.5]]).length, 4);
  const box = [[0.7, 0], [0.9, 0], [0.9, 6], [0.7, 6]];
  assert.ok(insidePolygon(box, 0.8, 3) && !insidePolygon(box, 0.95, 3));
  const cut = crossSection(box, 0, 3); near(cut[0], 0.7, 1e-9); near(cut[1], 0.9, 1e-9);
});
test('interpolation and clamping', () => { assert.equal(interpolate([0, 1, 2], [0, 10, 30], 1.5), 20); assert.equal(interpolate([0, 1], [3, 4], 9), 4); });
test('sonic crossing', () => { near(lastSonicCrossing([0, 0.5, 0.6, 1], [0.2, -1, 0, 0.2], -0.5), 0.55, 1e-9); assert.equal(lastSonicCrossing([0, 1], [0, 0], -0.5), null); });
test('a condition moves onto a stored one only within the tolerance', () => {
  const list = [{ mach: 0.8395, alpha: 3.06 }, { mach: 0.8405, alpha: 3.06 }];
  assert.equal(nearestWithin(list, { mach: 0.8399, alpha: 3.06 }, CONFIG.snap), list[0]);
  assert.equal(nearestWithin(list, { mach: 0.8420, alpha: 3.06 }, CONFIG.snap), null);
  assert.equal(nearestWithin(list, { mach: 0.8395, alpha: 3.07 }, CONFIG.snap), null);
  assert.ok(CONFIG.keys.mach[1] > CONFIG.snap.mach && CONFIG.keys.alpha[1] > CONFIG.snap.alpha, 'an arrow key must leave a stored condition');
});
test('a value that is not a number never passes a limit', () => {
  assert.equal(largestDifference([1, 2, 3], [1, 2.5, 3]), 0.5);
  for (const bad of [[NaN, 0, 0], [0, NaN, 0], [0, 0, NaN], [Infinity, 0, 0]]) { const d = largestDifference([1, 2, 3], bad); assert.ok(Number.isNaN(d) && !(d < 1e-4), String(bad)); }
  assert.ok(Number.isNaN(largestDifference([1, 2], [1]))); // a value is missing
});
test('niceCeil', () => { assert.equal(niceCeil(0.031), 0.05); assert.equal(niceCeil(0.05), 0.05); });
test('legend ticks are even and print exactly what they mark', () => {
  assert.deepEqual(legendTicks(-1.6, 1.6).values, [-1.6, -0.8, 0, 0.8, 1.6]);
  for (const [lo, hi] of [[-1.6, 1.6], [-0.1, 0.1], [0, 0.01], [0, 0.02], [0, 0.05], [0, 0.1], [0, 0.2], [0, 0.5], [0, 1]]) {
    const { values, digits } = legendTicks(lo, hi);
    assert.ok(values.length >= 5 && values[0] === lo && values.at(-1) === hi, `${lo} to ${hi}: ${values}`);
    for (const [i, v] of values.entries()) { near(+v.toFixed(digits), v, 1e-12); if (i) near(v - values[i - 1], values[1] - values[0], 1e-9); }
  }
});
test('chart axes end on ticks', () => {
  for (const v of [[0.0567, 0.156], [0.2593, 0.2747], [3, 97], [0.01738, 0.0219], [5, 5]]) {
    const a = axis(v);
    assert.ok(a.lo <= Math.min(...v) && a.hi >= Math.max(...v)); near(a.ticks[0], a.lo, 1e-9); near(a.ticks.at(-1), a.hi, 1e-9);
  }
  assert.deepEqual(axis([], { fixed: [0, 100, 20] }).ticks, [0, 20, 40, 60, 80, 100]);
});
test('a label goes where it covers nothing and stays in the figure', () => {
  const box = { left: 0, right: 300, top: 0, bottom: 200 }, line = Array.from({ length: 80 }, (_, i) => [100 + i * 2, 100]);
  const q = labelPlace('G3', 100, 100, box, line);
  assert.ok(!line.some(([x, y]) => x > q.x0 && x < q.x1 && y > q.y0 && y < q.y1));
  assert.ok(labelPlace('a long label', 295, 100, box, []).x1 <= 312);
});
test('shock region: half a tenth of a chord on both sides of the steepest rise, only out of supersonic flow', () => {
  const taps = [[0.1, -1], [0.3, -1], [0.5, -0.9], [0.56, -0.3], [0.8, 0]].map(([x, cp]) => ({ x, cp })), r = shockRegion(taps, -0.33, 0.05);
  near(r[0], 0.48, 1e-9); near(r[1], 0.58, 1e-9);
  assert.equal(shockRegion(taps.map((t) => ({ ...t, cp: t.cp / 5 })), -0.33, 0.05), null);
  assert.deepEqual(steepestRise([...taps].reverse()), { x0: 0.5, x1: 0.56 }); assert.equal(steepestRise([]), null);
  assert.deepEqual(steepestRise([[0, 0.6], [0.01, -0.9], [0.03, -1.15], [0.04, -0.95], [0.1, -0.6], [0.6, -0.4], [0.96, 0.4]].map(([x, cp]) => ({ x, cp }))), { x0: 0.03, x1: 0.04 }); // right behind the nose too, but not at the trailing edge
});
test('contour: two triangles, a flat neighbour and an invalid vertex', () => {
  const xyz = [0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0], start = new Float32Array(6), end = new Float32Array(6);
  assert.equal(contour([0, 1, 2, 1, 3, 2], xyz, [0, 1, 0, 1], 0.25, start, end), 2);
  for (const p of [start, end]) for (const k of [0, 3]) near(p[k], 0.25, 1e-6);
  assert.equal(contour([0, 1, 2, 1, 3, 2], xyz, [0, 1, 1, 1], 0.5, start, end), 1); // the flat triangle gets no line
  assert.equal(contour([0, 1, 2], xyz, [0, 1, NaN], 0.5, start, end), 0);
  assert.equal(countInvalid([1, NaN], [Infinity, 0]), 2);
});
test('decode: int16 with scale and offset per column', () => {
  const b64 = Buffer.from(Int16Array.from([1, 2, 3, 4]).buffer).toString('base64');
  assert.deepEqual([...decode({ dtype: 'int16', shape: [2, 2], scale: [2, 10], offset: [0, 1], b64 })], [2, 21, 6, 41]);
  assert.throws(() => decode({ dtype: 'int16', shape: [3], b64 }));
});
test('csv: quotes, CRLF, blank cells', () => assert.deepEqual(parseCsv('a,b,c\r\n1,"x, ""y""",\r\n'), [{ a: 1, b: 'x, "y"', c: '' }]));
test('curves and bands', () => {
  const id = scale(0, 1, 0, 1);
  assert.equal(linePath([0, 1], [2, 3], id, id), 'M0.0 2.0L1.0 3.0');
  assert.equal(bandPath([0], [1], [0.5], 2, id, id), 'M0.0 0.0L0.0 2.0Z');
});
test('colour tables have 256 opaque entries and a neutral centre for vik', () => {
  for (const n of ['vik', 'batlow', 'acton']) { const t = table(n); assert.equal(t.length, 1024); assert.ok(t.every((v, i) => i % 4 !== 3 || v === 255)); }
  const t = table('vik'), mid = t.slice(4 * 127, 4 * 127 + 3); assert.ok(Math.max(...mid) - Math.min(...mid) < 25);
});

// --- wording and looks ---------------------------------------------------------------------------------------------------------------

test('symbols and minus signs are typeset, words are left alone', () => {
  const plain = (t) => pieces(t).map((p) => (typeof p === 'string' ? p : `<${p.base}|${p.sub ?? ''}|${p.rest}>`)).join('');
  assert.equal(plain('RMS of Cp'), 'RMS of <C|p|>'); assert.equal(plain('U95(CL)'), '<U|95|>(<C|L|>)'); assert.equal(plain('Cp* = -0.3'), '<C|p|*> = \u22120.3');
  assert.equal(plain('grid 273x193'), 'grid 273 × 193'); assert.equal(plain('cfd-result-audit CpX'), 'cfd-result-audit CpX');
  assert.equal(fix(-0.0001, 2), '0.00'); assert.equal(show(-0.18), '\u22120.18');
});
test('a number and its sign stay on one line, and the text is the same', () => {
  const text = 'Off by 15 % at α −1.07°, CL 0.25', p = document.createElement('p'); p.append(...rich(text));
  assert.equal(p.textContent, text); assert.deepEqual([...p.querySelectorAll('.sym')].map((q) => q.textContent), ['15 %', 'α −1.07°', 'CL']);
});
test('every method has its own marker and colour, and none uses the colours of the two surfaces', () => {
  const css = read('css/app.css'), colour = (name) => css.match(new RegExp(`--${name}:([^;]+);`))?.[1], own = Object.keys(METHODS);
  assert.equal(new Set(own.map((k) => METHODS[k].marker)).size, own.length);
  const seen = [...own, 'other'].map((k) => colour(`m-${k}`));
  assert.ok(seen.every(Boolean)); assert.equal(new Set(seen).size, seen.length);
  for (const side of ['upper', 'lower', 'upper-cfd', 'lower-cfd', 'upper-sur', 'lower-sur']) assert.ok(!seen.includes(colour(side)), side);
  assert.deepEqual(['POD + Gaussian process', 'Conditional neural field, ensemble', 'Linear interpolation', 'Nearest run', 'Inverse-distance weighting', 'Thin-plate spline', 'HiSA', 'SU2', 'something else'].map(methodOf), ['pod', 'field', 'linear', 'nearest', 'distance', 'spline', 'hisa', 'su2', 'other']);
  for (const k of own) assert.match(css, new RegExp(`\\.m-${k}\\{--c:var\\(--m-${k}\\)`)); // a marker without a colour would be black
});
test('the opening sentence, the line under it and the tiles say met, missed or pending', () => {
  const r = (value, met) => ({ validation_targets: [{ id: 'A1', target: '≤ 0.060', value, met }], tests: [{ test: '2308', mach: 0.8395, alpha_deg: 3.06, taps: 271 }] });
  assert.match(claim(r(0.05, true)), /matches .* to 0\.05 RMS in Cp, inside the limit of 0\.060/);
  assert.match(claim(r(0.07, false)), /differs from .* by 0\.07 RMS in Cp, above the limit of 0\.060/);
  assert.match(claim(r(null, null)), /271 pressure taps, against a limit/); assert.doesNotMatch(claim(r(null, null)), /match|differ/);
  const others = [['finest grid', 0.0634], ['finest grid', 0.0647], ['about 1 M cells', 0.0659], ['about 1 M cells', 0.0711]].map(([g, rms]) => ({ label: `Code, ${g} (Mach 0.84)`, group: 'NASA', rms })), beside = (v) => claim({ ...r(v, false), anchor_context: others });
  const under = (v, met = false, context = others) => measured({ ...r(v, met), anchor_context: context });
  assert.equal(beside(0.0641), 'At Mach 0.84 and 3°, this simulation comes as close to the wind tunnel as NASA’s codes on their finest grids.');
  assert.equal(under(0.0641), 'RMS error in Cp over the 271 pressure taps of the ONERA M6 wing: 0.064; NASA’s codes reach 0.063 to 0.065. All miss the limit of 0.060 that was fixed beforehand.');
  assert.match(beside(0.0621), /^At Mach 0\.84 and 3°.* comes closer .* than NASA’s codes on their finest grids\.$/); assert.match(beside(0.07), /no farther from the wind tunnel than NASA’s codes\.$/); assert.match(beside(0.08), /stays farther .* than NASA’s codes\.$/);
  assert.match(under(0.0641, false, [{ ...others[0], rms: 0.055 }, others[1]]), /reach 0\.055 to 0\.065\. It misses the limit of 0\.060/); assert.match(under(0.0641, false, []), /wing: 0\.064\. It misses the limit of 0\.060 that was fixed beforehand\.$/); assert.equal(under(0.05, true), '');
  for (const v of [0.0621, 0.0641, 0.07, 0.08]) { lead({ report: { ...r(v, false), anchor_context: others } }); assert.match(document.getElementById('lead').textContent, /miss(es)? the limit of 0\.060/); } // a claim without the miss is allowed only with this line, also before the model is here
  document.getElementById('lead').textContent = '';
  const targets = [['x', 1, true], ['x', 2, false], ['reported, no pass mark', 'x', null], ['U_it ≤ 0.1 U_h', 'x', null], ['x', null, null]].map(([target, value, met]) => ({ target, value, met }));
  assert.equal(tally({ validation_targets: targets }), 'Of 5 targets fixed before the runs that they judge, 1 is met and 1 is missed; 1 is partly evaluated; 1 has no pass mark; 1 is still open.');
  assert.equal(claim({ claim: 'Own text.' }), 'Own text.');
  assert.equal(tile(r(0.07, false), { id: 'cp_rms_2308', label: '', value: 0.07 }).met, false); assert.equal(tile(r(0.07, false), { id: 'cp_rms_2308', label: '', value: null }).value, 0.07);
  assert.equal(tile({ ...r(0.07, false), anchor_context: others }, { id: 'cp_rms_2308', label: '' }).context, 'NASA’s codes on grids of this size: 0.066 to 0.071'); // the finest grids stand in the line under the claim
  const taught = tile({ learning_curve: [{ n_train: 10 }, { n_train: 40 }], anchor_grid: 'G3', grids: [{ grid: 'G2', h: 1.9 }, { grid: 'G3', h: 1.4 }], convergence: [{ grid: 'G2', note: 'grid used for the dataset' }] }, { id: 'surrogate_rmse', label: '', value: 0.03, context: 'Kept aside.' });
  assert.equal(taught.context, 'Trained on 40 runs on a coarser grid. Kept aside.'); assert.equal(tile({ learning_curve: [{ n_train: 40 }] }, { id: 'surrogate_rmse', label: '', value: null }).context, undefined);
  assert.equal(tile({}, { id: 'x', label: '', value: 4, target: '≤ 3 %' }).met, false); assert.equal(tile({}, { id: 'x', label: '', value: 2, target: '≤ 3 %' }).met, true);
  const agents = (benchmark_results) => { const t = tile({ benchmark_results, benchmark_tasks: [{ id: 'a', title: 'Audit of runs' }] }, { id: 'agents', label: '' }); return [t.value, t.context]; }, run = (model, task, trials, passes) => ({ model, task, trials, passes });
  assert.deepEqual(agents([run('p', 'a', 1, 1), run('q', 'a', 1, 1)]), ['2 of 2', 'Each of 2 models solved the audit of runs in its only trial']);
  assert.deepEqual(agents([run('p', 'a', 1, 1), run('q', 'a', 1, 0)]), ['1 of 2', 'Audit of runs: 1 of 2. One trial per model and task']);
  assert.deepEqual(agents([{ ...run('p', 'a', 1, 1), passes_first_limits: 0 }, run('q', 'a', 1, 0)]), ['1 of 2', 'Audit of runs: 1 of 2. One trial per model and task. With the first limits, before they were corrected: 0 of 2']);
  assert.deepEqual(agents([run('p', 'a', 2, 1), run('p', 'b', 1, 0), run('q', 'a', 1, 1)]), ['2 of 4', 'Audit of runs: 2 of 3. b: 0 of 1']); assert.deepEqual(agents([]), [null, undefined]);
});
test('where the simulation fails is said on the first screen, and the two compared tests are named by the same rule', () => {
  const t = (test, mach, alpha_deg, rms) => ({ test, mach, alpha_deg, rms }), tests = [t('2308', 0.8395, 3.06, 0.068), t('2563', 0.84, 4.08, 0.075), t('2565', 0.8372, 6.06, 0.286), t('2564', 0.8447, 5.06, 0.244), t('2999', 0.92, 3.07, 0.3), t('2305', 0.84, 0.04, null)];
  assert.deepEqual(failing({ tests }).map((q) => q.test), ['2564', '2565']); assert.deepEqual(failing({ tests: tests.slice(1) }), []); // nothing without the test that the others are measured by
  assert.equal(failed({ tests }), 'At the same Mach number the simulation fails at 5° and 6°: 0.24 and 0.29.'); assert.equal(failed({ tests: tests.slice(0, 2) }), ''); assert.equal(failed({}), '');
  const cases = [{ test: '2308', mach: 0.8395, alpha_deg: 3.06 }, { test: '2565', mach: 0.8372, alpha_deg: 6.06 }];
  assert.deepEqual(testPair({ tests, test_pair: { cases } }).map((c) => [c.angle, c.word, c.rms]), [['3°', 'close', 0.068], ['6°', 'fails', 0.286]]);
  assert.deepEqual(testPair({ tests: tests.map((q) => ({ ...q, rms: null })), test_pair: { cases } }), []); assert.deepEqual(testPair({ tests }), []);
});
test('the page says that the surrogate was trained on its simulations only if it was', () => {
  const from = (dataset, notes = '') => ({ dataset, notes, n_train: 40 }), kinds = [[undefined, 'unknown'], [from(''), 'stand-in'], [from('external: some paper, development stand-in'), 'stand-in'], [from('this project', 'dry run'), 'dry run'], [from('this project, grid G2'), 'own']];
  for (const [info, kind] of kinds) {
    assert.equal(origin(info), kind);
    lead({ model: info && { info } });
    assert.equal(/^40 runs train the surrogate on this page\.$/.test(document.getElementById('lead').textContent), kind === 'own', kind);
    if (kind === 'unknown') document.getElementById('lead').textContent = '';
  }
  lead({ model: { info: from('this project, grid G2') }, report: { anchor_grid: 'G3', grids: [{ grid: 'G2', h: 1.9 }, { grid: 'G3', h: 1.4 }], convergence: [{ grid: 'G2', note: 'grid used for the dataset' }] } });
  assert.match(document.getElementById('lead').textContent, /40 runs on a coarser grid train/); document.getElementById('lead').textContent = '';
  assert.doesNotMatch(read('index.html'), /runs train/); // the text before the model is known
});
test('the state of the explorer is said in words', () => {
  const said = (status, more = {}, lost = {}) => { const e = document.createElement('p'); e.append(...[statusText({ report: { doubtful_region: { label: 'steady RANS doubtful here' } }, cases: [], flows: [], lost }, { status, invalid: 0, test: null, run: null, moved: null, ...more })].flat(4).filter((c) => c)); return e.textContent; };
  assert.match(said('outside'), /Extrapolation/); assert.match(said('doubtful'), /doubtful/); assert.match(said('inside'), /Inside the training range/);
  assert.match(said('inside', { test: { test: '2308' }, moved: { mach: 0.84, alpha: 3.06 } }), /2308.*0\.8400/s);
  const test = { test: '2308' }, run = { id: 'a' }, flow = { id: 'b' };
  assert.match(said('inside'), /No tunnel test or CFD run is stored here\.$/); assert.match(said('inside', { flow }), /Stored here: flow layers of a CFD run\.$/);
  assert.match(said('inside', { test, flow }), /Stored here: wind-tunnel test 2308 and flow layers of a CFD run\.$/); assert.match(said('inside', { test, run, flow }), /Stored here: wind-tunnel test 2308, CFD run a and flow layers\.$/);
  assert.match(said('inside', {}, { cfd: 'HTTP 404' }), /No tunnel test is stored here\. The stored CFD runs could not be loaded: HTTP 404\.$/); // not the same as no run at this condition
  assert.match(said('inside', {}, { tunnel: 'HTTP 500' }), /No CFD run is stored here\. The stored tunnel tests could not be loaded: HTTP 500\.$/);
  assert.match(said('inside', {}, { tunnel: 'x', cfd: 'y' }), /training range\.\s*The stored tunnel tests could not be loaded: x\. The stored CFD runs could not be loaded: y\.$/);
});
test('the bands: 90 % by the factors of the model, two standard deviations without them, and what they held only on unseen runs', () => {
  assert.deepEqual(bandOf(null, 0.9), { k: 2, level: null, name: 'band of ± 2 s.d.' }); assert.deepEqual(bandOf({ sd_factor: 2 }, 0.9), bandOf(null, 0.9));
  const b = bandOf({ sd_factor: 0.5, pointwise: { 0.9: 1.5 } }, 0.9); assert.deepEqual([b.k, b.name], [3, '90 % band']);
  const row = (level, area, steep, shock) => ({ level, area, steep, shock }), share = { surrogate_coverage: [{ set: 'hidden', title: 'Runs kept aside', n: 10, rows: [row(90, 89.7, 90.5, 70.5), row(68, 65.8, 50.4, null)] }] };
  assert.equal(held(share, 0.9), 'On the 10 runs kept aside it held 90 % of the surface, and 71 % within 0.05 chord of a shock.'); assert.equal(held(share, 0.95), ''); assert.equal(held({}, 0.9), '');
  assert.deepEqual(coverage({ surrogate_coverage: [{ set: 'tunnel', n: 30, rows: [row(0.9, 0.897, 0.9, 0.7)] }, { set: 'hidden', n: 0, rows: [] }] }).map((q) => [q.name, q.rows[0].level, q.rows[0].area]), [['30 runs at tunnel conditions', 90, 89.7]]);
  assert.deepEqual(coverage(share)[0].rows.map((q) => q.level), [68, 90]);
});
test('loads: whose they are, what the ± leaves out, and no ± below the error of the surrogate', () => {
  const text = loadsTitle({ grid_uncertainty: [{ mach: 0.695, alpha_deg: 0, grid: 'G2', CL: null, CD: 105.46 }, { mach: 0.84, alpha_deg: 3.06, grid: 'G2', CL: 9.32, CD: 49.83 }] });
  assert.match(text, /^Loads as grid G2 would give them\. .* changes with the condition: 105 % in CD at Mach 0\.695 and 0°; 9 % in CL and 50 % in CD at Mach 0\.84 and 3\.1°\. ± is only .* Do not read CD as the drag of the wing\.$/); assert.match(loadsTitle({}), /^Loads as the grid of the training runs would give them\. ± is only/);
  assert.deepEqual(loadErrors({ surrogate_load_error: { CL: 0.005, CD_counts: 5, CMy: 0.004 } }, { cv: { loads_mae: { CL: 1, CD: 1, CMy: 1 } } }), { CL: 0.005, CD: 5e-4, CMy: 0.004 });
  assert.deepEqual(loadErrors({}, { cv: { loads_mae: { CL: 0.1, CD: 0.2, CMy: 0.3 } } }), { CL: 0.1, CD: 0.2, CMy: 0.3 }); assert.deepEqual(loadErrors({}, null), { CL: 0, CD: 0, CMy: 0 });
});
test('a stored CFD run says whether the surrogate was trained on it', () => {
  const raw = { cases: [{ case_id: 'a', mach: 0.7, alpha_deg: 0, set: 'training' }, { case_id: 'b', mach: 0.7, alpha_deg: 1 }, { case_id: 'c', mach: 0.7, alpha_deg: 2 }] };
  assert.deepEqual(prepareCfd(raw, [{ id: 'b', split: 'train' }]).map((c) => c.set), ['training', 'train', null]);
});
test('flow lines on the plan view: the upper side only, red where they run upstream, nothing beyond the span', () => {
  const line = [[0.02, 0.5, -0.01], [0, 0.5, 0.01], [0.1, 0.5, 0.04], [0.2, 0.5, 0.05], [0.15, 0.6, 0.05], [0.1, 0.7, 0.04], [0.2, 1.3, 0.03], [0.3, 1.4, 0.02]], lines = { position: line.flat(), offsets: [0, 8] };
  const d = wallPaths(lines, [0], 1, (y) => 100 * y, (x) => 100 * x, 1.2);
  assert.equal(d.along, 'M50.0 0.0L50.0 10.0L50.0 20.0'); assert.equal(d.back, 'M50.0 20.0L60.0 15.0L70.0 10.0');
  assert.deepEqual(wallPaths(lines, [2], 1, (y) => y, (x) => x), { along: '', back: '' });
});
test('the camera glides: every way starts and ends exactly on its view, takes the short way round and never jumps', () => {
  const VIEWS = { oblique: [0.72, -0.3, 1.25], top: [0.0015, 0, 1], bottom: [0.0015, 0, -1], wake: [0.86, 0.52, 0.5] }, look = [0.6, 0.5, 0]; // directions of the views in view3d.js
  const place = (n) => { const d = VIEWS[n], l = Math.hypot(...d); return placeOf(d.map((q, i) => (3 * q) / l + look[i]), look); }, same = (a, b) => a.forEach((v, i) => near(v, b[i], 1e-9));
  for (const a in VIEWS) for (const b in VIEWS) {
    const way = wayTo(place(b), place(a), 100), end = along(way, 100 + way.ms); let last = positionOf(place(a));
    same(positionOf(along(way, 100)), last); same(positionOf(end), positionOf(place(b))); assert.ok(end.done && !along(way, 99 + way.ms).done);
    for (let i = 1; i <= 90; i++) { const q = positionOf(along(way, 100 + (way.ms * i) / 90)); assert.ok(Math.hypot(...q.map((v, k) => v - last[k])) < 0.35, `${a} to ${b}: a jump`); last = q; }
  }
  const west = placeOf([-3, 0.1, 1], [0, 0, 0]), east = placeOf([-3, -0.1, 1], [0, 0, 0]), short = wayTo(east, west, 0); near(short.from.turn, short.to.turn, 0.1);
  const open = wayTo(place('oblique'), null, 0); assert.ok(along(open, 0).r > open.to.r); same(positionOf(along(open, 9e9)), positionOf(place('oblique')));
  near(wayTo(place('oblique'), along(open, 200), 200, open).ms, open.ms - 200, 1e-9); // a new size of the window on the way does not cut the opening short
});
test('the map of errors shows every run once and names the largest', () => {
  const svg = document.createElement('svg'), list = Array.from({ length: 12 }, (_, i) => ({ id: `r${i}`, mach: 0.7 + 0.02 * i, alpha: 0.5 * i, error: 0.003 + 0.005 * i }));
  let picked = null;
  assert.equal(errorMap(svg, { runs: list, envelope: null, range: CONFIG.range, from: 0.9, apart: [{ id: 'r11', kind: 'shock', percent: 31.2 }], onPick: (q) => { picked = q.id; } }), 0.06);
  return new Promise((done) => setTimeout(done, 5)).then(() => {
    assert.equal(svg.querySelectorAll('.error').length, 12); assert.equal(svg.querySelectorAll('.apart').length, 1);
    const ring = svg.querySelector('.apart'), at = svg.getBoundingClientRect(), click = (x, y) => svg.dispatchEvent(Object.assign(new Event('click'), { clientX: at.left + x, clientY: at.top + y }));
    click(+ring.getAttribute('cx') + 300, 5); assert.equal(picked, null); click(+ring.getAttribute('cx'), +ring.getAttribute('cy')); assert.equal(picked, 'r11');
    const names = svg.querySelectorAll('.point-label').map((e) => e.textContent); assert.ok(names.includes('Mach 0.9'), names.join()); assert.deepEqual(names.filter((t) => t !== 'Mach 0.9').sort(), ['0.043', '0.048', '0.053', '0.058']);
  });
});

test('a run is crossed out only if no rule accepted it', () => {
  const run = (status, accepted_by) => doubtful(prepareCases([{ case_id: 'a', mach: 0.7, alpha_deg: 0, split: 'train', status, accepted_by }])[0]);
  assert.deepEqual([run('converged'), run(''), run('limit_cycle'), run('not_converged', ''), run('not_converged', 'absolute ranges')], [false, false, true, true, false]);
});

// --- files the page is made of -------------------------------------------------------------------------------------------------------

test('library files are the ones named in SOURCES.txt', () => {
  const rows = [...read('js/vendor/three/SOURCES.txt').matchAll(/^(\S+)\s+https:\S+\s+([0-9a-f]{64})$/gm)];
  assert.equal(rows.length, 4);
  for (const [, name, hash] of rows) assert.equal(createHash('sha256').update(fs.readFileSync(at(`js/vendor/three/${name}`))).digest('hex'), hash, name);
});
test('a page opened from disk says what to do, any other never shows it', () => {
  const html = read('index.html'), main = read('js/main.js').split('\n').filter((l) => l && !/^(import|\/\/|\/\*)/.test(l));
  assert.match(html, /<p id="from-disk">[^<]*<code>python3 -m http\.server 8765 --directory app<\/code>[^<]*<a href="http:\/\/localhost:8765\/">/);
  assert.match(read('css/app.css'), /#from-disk\{[^}]*visibility:hidden;animation:late/); assert.ok(main.some((l) => l.startsWith("$('from-disk').remove();")));
});
test('nothing is loaded from another address', () => {
  const html = read('index.html'), map = JSON.parse(html.match(/<script type="importmap">([\s\S]*?)<\/script>/)[1]).imports;
  assert.ok(Object.values(map).every((p) => p.startsWith('./') && fs.existsSync(at(p))), 'import map');
  assert.doesNotMatch(html, /<(script|link|img|iframe|source)[^>]*\s(src|href)=["']?(https?:)?\/\//i);
  assert.doesNotMatch(read('css/app.css'), /@import|url\(["']?(https?:)?\/\//i);
  for (const f of files('js/', ['vendor'])) assert.doesNotMatch(read(f), /(from|import\(|fetch\(|importScripts\(|sendBeacon\(|new WebSocket\()\s*[`'"](https?:|wss?:)?\/\//, f);
});
test('the page uses nothing that a sandboxed frame refuses', () => {
  for (const f of files('js/', ['vendor'])) assert.doesNotMatch(read(f), /localStorage|sessionStorage|indexedDB|document\.(cookie|domain)|serviceWorker|\b(push|replace)State\(|window\.(top|parent|open)|\b(alert|confirm|prompt)\(/, f);
});
test('every field of the report files is described in REPORT_SCHEMA.md', () => {
  const schema = read('REPORT_SCHEMA.md'), known = new Set([...schema.matchAll(/`([^`]+)`/g)].flatMap((m) => m[1].match(/[\w*]+/g) ?? [])), missingKeys = new Set();
  const walk = (v, path) => {
    if (Array.isArray(v)) { v.forEach((q) => walk(q, path)); return; }
    if (v === null || typeof v !== 'object') return;
    for (const [k, q] of Object.entries(v)) {
      if (!known.has(k) && !known.has(k.replace(/^(upper|lower)/, '*'))) missingKeys.add(`${path}${k}`);
      if (!(path === 'benchmark_results.' && k === 'parts')) walk(q, `${k}.`); // the keys of parts are names of parts
    }
  };
  for (const f of ['data/report.json', 'dev_data/report_sample.json']) if (fs.existsSync(at(f))) walk(json(f), ''); // the public copy has no dev_data/
  assert.deepEqual([...missingKeys], []);
  assert.equal(json('data/report.json').validation_targets.map((t) => t.id).join(' '), 'V1 V2 V3 V4 V5 V6 V7 A1 A2 A3 A4');
});
test('every column that the styles for small screens name exists in a table', () => {
  const heads = files('js/panels/').flatMap((f) => [...read(f).matchAll(/\['([^'\n]*)', /g)].map((m) => m[1]));
  const named = [...read('css/app.css').matchAll(/\[data-l(\^?)=([^\]]+)\]/g)].map(([, start, name]) => [start, name.replace(/^['"]|['"]$/g, '')]).filter(([, name]) => name);
  assert.ok(named.length > 8 && heads.length > 40);
  for (const [start, name] of named) assert.ok(heads.some((x) => (start ? x.startsWith(name) : x === name)), `no table has the column ${name}`);
});
test('the publishing script takes every file that index.html names', () => {
  const script = ['../.github/workflows/pages.yml', '../release/root/.github/workflows/pages.yml'].map(at).find((f) => fs.existsSync(f));
  if (!script) return; // the page alone, without the repository
  const taken = fs.readFileSync(script, 'utf8').match(/cp -r (.*) site\//)[1].split(' ').map((f) => f.replace(/^app\//, ''));
  const html = read('index.html'), base = html.match(/property="og:url" content="([^"]+)"/)?.[1]; // the public copy names its picture with the full address
  const named = [...(base ? html.replaceAll(base, '') : html).matchAll(/(?:href|src|content)="([\w./-]+\.[a-z0-9]+)"/g)].map((m) => m[1]);
  assert.ok(named.includes('social.png') && named.includes('css/app.css'));
  for (const f of ['index.html', 'data', ...named]) assert.ok(taken.includes(f.split('/')[0]), `${f} would be missing on the published page`);
});
test('until the report is final, the yellow bar stands in index.html from the start', () => {
  const bar = read('index.html').match(/<p id="devbar"([^>]*)>([^<]*)</);
  assert.equal(/hidden/.test(bar[1]), json('data/report.json').status === 'final', 'add "hidden" to #devbar when the status is final, and only then');
  assert.match(bar[2], /not final/);
});
test('claims that the plan forbids do not appear', () => {
  const never = /validated solver|grid[- ]independen|second-order convergence|within experimental error|experimental C[LD]\b|SU2 confirms|compliant with (ASME|NASA)|first M6 dataset/i;
  for (const f of ['index.html', 'data/report.json', ...files('js/', ['vendor'])]) assert.doesNotMatch(read(f), never, f);
});
test('nothing of the benchmark leaks', () => {
  const own = json('data/report.json').benchmark_canary; // the page describes the tasks, so its report file carries the canary itself
  for (const f of files('data/')) if (/\.(json|csv)$/.test(f)) assert.ok(!/M6LAB-BENCH-CANARY|bench\/hidden/.test(f === 'data/report.json' && own ? read(f).replace(own, '') : read(f)), `${f} holds benchmark data`);
  if (fs.existsSync(at('data/cases.csv'))) assert.ok(prepareCases(parseCsv(read('data/cases.csv'))).every((c) => !/hidden/i.test(`${c.split} ${c.id}`)), 'cases.csv lists hidden conditions');
});

if (fs.existsSync(at('dev/bench_to_report.mjs')) && fs.existsSync(at('../bench/tasks'))) test('the benchmark numbers are those of the task cards', async () => {
  const { withBenchmark } = await import('./bench_to_report.mjs'), r = json('data/report.json'), now = withBenchmark(r);
  for (const k of Object.keys(now)) assert.deepEqual(r[k], now[k], `${k}: run node app/dev/bench_to_report.mjs`);
});

if (fs.existsSync(at('dev/pair_to_report.mjs')) && fs.existsSync(at('../data/cases'))) test('the two compared tests are those of the stored runs', async () => {
  const { withPair } = await import('./pair_to_report.mjs'), r = json('data/report.json');
  assert.deepEqual(r.test_pair, withPair(r).test_pair, 'run node app/dev/pair_to_report.mjs');
});

if (fs.existsSync(at('dev/validation_to_report.mjs')) && fs.existsSync(at('../report/validation/app_report_fragment.json'))) test('the validation results are those of the last analysis', async () => {
  const { withValidation } = await import('./validation_to_report.mjs'), r = json('data/report.json'), now = withValidation(r, json('../report/validation/app_report_fragment.json'), json('../report/validation/validation.json'));
  for (const k of Object.keys(now)) assert.deepEqual(r[k], now[k], `${k}: run node app/dev/validation_to_report.mjs`);
});

if (fs.existsSync(at('dev/validation_to_report.mjs'))) test('the distance between solutions: codes from each other, this simulation from them, all from the tunnel', async () => {
  const { solutionDistance } = await import('./validation_to_report.mjs'), row = (name, own, rms_tunnel, distance) => ({ name, own, rms_tunnel, distance });
  const rows = [row('HiSA, G2', true, 0.9, { A: 0.8, B: 0.7 }), row('HiSA, G3', true, 0.0644, { A: 0.021, B: 0.0253, 'HiSA, G2': 0.5 }), row('A', false, 0.0634, { B: 0.0069, 'HiSA, G3': 0.021 }), row('B', false, 0.0647, { A: 0.0069, 'HiSA, G3': 0.0253 })];
  assert.deepEqual(solutionDistance({ solutions: { rows } }, 'G3'), { grid: 'G3', codes: [0.0069, 0.0069], own: [0.021, 0.0253], tunnel: [0.0634, 0.0647], source: 'report/validation/tables/solutions.csv' });
  assert.equal(solutionDistance({}, 'G3'), null); assert.equal(solutionDistance({ solutions: { rows } }, 'G5'), null);
});

// --- the surrogate in the browser ----------------------------------------------------------------------------------------------------

const typed = (Type, shape, values, more = {}) => ({ dtype: Type.name.replace('Array', '').toLowerCase(), shape, b64: Buffer.from(new Type(values).buffer).toString('base64'), ...more });
const runs = [['a', 0.7, 0], ['b', 0.9, 0], ['c', 0.8, 5]].map(([case_id, mach, alpha_deg]) => ({ case_id, mach, alpha_deg }));
const surrogate = { version: 1, kind: 'test', dataset: 'made up', n_vertices: 2, n_modes: 2, n_train: 3, inputs: [], input_lo: [0.7, 0], input_span: [0.2, 5], loads: null, train: runs,
  envelope: { polygon: runs.map((r) => [r.mach, r.alpha_deg]) }, calibration: { floor: 0.03, sd_factor: 2 }, mean: typed(Float32Array, [2], [10, 20]),
  modes: typed(Int16Array, [2, 2], [2, 0, 0, 4], { scale: [0.5, 0.25], offset: 0 }) };
const knots = (a, inner, b) => [a, a, a, a, ...inner, b, b, b, b], centres = (t) => t.slice(4).map((_, i) => (t[i + 1] + t[i + 2] + t[i + 3]) / 3);
const tm = knots(0.68, [0.75, 0.8, 0.82], 0.94), ta = knots(-0.5, [1, 2.5], 6.5), size = [tm.length - 4, ta.length - 4];
const weights = (f) => centres(tm).flatMap((m) => centres(ta).flatMap((a) => f(m, a)));
const asTable = { ...surrogate, compression: { cp_rms: 0.00066, cp_rms_pct: 1.98 }, field: { type: 'table', mach: { knots: tm }, alpha: { knots: ta }, coefficients: typed(Float64Array, [...size, 2], weights((m, a) => [m * a, 1 + a])),
  sd: { least: 0.02, mean: typed(Float32Array, [2], [0, 0.5]), modes: typed(Int8Array, [2, 1], [1, 1]), coefficients: typed(Float64Array, [...size, 1], weights((m, a) => [a - 3])) } } };
if (fs.existsSync(at('dev/validation_to_report.mjs'))) test('the region in which the simulation misses the tunnel comes from the tests, and the page warns there', async () => {
  const { poorRegion } = await import('./validation_to_report.mjs'), { insidePolygon } = await import('../js/physics.js'), row = (test, nominal_mach, alpha_deg, rms) => ({ test, nominal_mach, mach: nominal_mach + 0.001, alpha_deg, rms });
  const rows = [row(1, 0.7, 5, 0.08), row(2, 0.7, 6, 0.14), row(3, 0.84, 4, 0.07), row(4, 0.84, 5, 0.24), row(5, 0.84, 6, null), row(6, 0.92, 4, 0.09)], { region, use } = poorRegion(rows);
  assert.deepEqual(region.polygon, [[0.69, 5.5], [0.701, 5.5], [0.841, 4.5], [0.921, 6.5], [0.94, 6.5], [0.69, 6.5]]);
  assert.match(use, /from about 5° near Mach 0\.84 and 6° near Mach 0\.70 the simulation/); assert.equal(poorRegion(rows.filter((t) => t.rms < 0.1)), null);
  const more = poorRegion([...rows, row(7, 0.84, 6, 0.095)], 0.10, [{ nominal_mach: 0.84, onset_simulated: 4.4, onset_tunnel: null, early: null }, { nominal_mach: 0.92, onset_simulated: 2.6, onset_tunnel: 3.6, early: 1 }, { nominal_mach: 0.7, onset_simulated: null, onset_tunnel: null, early: null }]);
  assert.deepEqual(more.region.polygon, region.polygon); assert.match(more.use, /above 0\.10 at 2 of the 3 tests there, just below it at the others\)\. Near Mach 0\.84 and 0\.92 the pressure at the trailing edge of its outer wing breaks down at a smaller angle/);
  assert.throws(() => poorRegion([...rows, row(7, 0.7, 7, 0.05)]), /far below the limit/);
  const r = json('data/report.json'), done = r.tests.filter((t) => Number.isFinite(t.rms));
  const first = (t) => Math.min(...done.filter((q) => Math.abs(q.mach - t.mach) < 0.015 && q.rms > 0.10).map((q) => q.alpha_deg));      // the smallest angle with a large error at this Mach number
  for (const t of done) assert.equal(insidePolygon(r.doubtful_region.polygon, t.mach, t.alpha_deg), t.alpha_deg >= first(t), `test ${t.test}`);
  assert.equal(r.limits_of_use.filter((s) => s.startsWith('Not where ')).length, 1);
});
test('the pressure at the trailing edge: the text follows the angles, and nothing is claimed when the simulation is late', async () => {
  const { trailingText } = await import('../js/panels/validation.js'), g = (mach, onset_tunnel, onset_simulated, apart_before = 0.004) => ({ mach, alpha_top: 6.1, onset_tunnel, onset_simulated, apart_before, early: onset_tunnel === null || onset_simulated === null ? null : onset_tunnel - onset_simulated });
  const said = trailingText([g(0.7, null, null), g(0.84, null, 4.4), g(0.88, 4.7, 3.7), g(0.92, 3.5, 2.6, 0.07)]);
  assert.match(said, /1\.0° earlier than in the tunnel near Mach 0\.88 and 0\.9° earlier than in the tunnel near Mach 0\.92/); assert.match(said, /Near Mach 0\.84 it happens at 4\.4° in the simulation and not in the tunnel up to 6\.1°\. Up to there/);
  assert.match(trailingText([{ ...g(0.84, null, 4.4), tests: [{ tunnel: 0.12 }, { tunnel: 0.03 }] }]), /The measured pressure falls there too, but later: at 6\.1° the mean Cp is 0\.03, just above the free stream\./);
  assert.match(said, /nearly coincide near Mach 0\.84 and 0\.88\.$/);
  for (const list of [[g(0.7, null, null)], [g(0.88, 3.7, 4.7)], [g(0.84, null, 4.4), g(0.88, 4.7, null)]]) assert.equal(trailingText(list), '');
  if (fs.existsSync(at('dev/validation_to_report.mjs'))) assert.equal((await import('./validation_to_report.mjs')).trailingEdge(null), null);
});
if (fs.existsSync(at('dev/validation_to_report.mjs'))) test('grid uncertainty: every condition with a grid study, no percentage near zero, bounds marked', async () => {
  const { gridUncertainty } = await import('./validation_to_report.mjs'), line = (value, percent, method) => ({ values: [9, value, 9], U95_percent: [1, percent, 3], method }), clean = 'grid convergence index, three grids, bounded order', none = 'three times the range of the three grids, which give no order: a bound, no 95 % value';
  const grids = ['g3', 'g2', 'g1'], corner = (mach, alpha_deg, CL, CD, CMy, more = {}) => ({ mach, alpha_deg, ladder: { grids, coefficients: { CL, CD, CMy }, ...more } });
  const v = { grid_study: { main: { setup: { mach: 0.84, alpha_deg: 3.06 }, ...corner(0, 0, line(0.266, 9.32, clean), line(0.0194, 49.826, clean), line(-0.189, 9.48, clean)).ladder } },
    sweep_grid: { grid: 'g2', anchor: { CL: { U95_percent: 9.32 }, CD: { U95_percent: 49.826 }, CMy: { U95_percent: 9.48 } },
      corners: [corner(0.88, 4, line(0.345, 12.72, clean), line(0.0395, 12.07, none), line(-0.264, 18.14, clean)), corner(0.695, 0, line(-2e-6, 2554, clean), line(0.0097, 105.46, clean), line(8e-6, 99, clean)), { mach: 0.7, alpha_deg: 6, ladder: null }, corner(0.8, 1, null, null, null, { rejected: 'mixed' })] } };
  assert.deepEqual(gridUncertainty(v), [{ mach: 0.695, alpha_deg: 0, grid: 'G2', CL: null, CD: 105.46, CMy: null, bound: [] }, { mach: 0.84, alpha_deg: 3.06, grid: 'G2', CL: 9.32, CD: 49.83, CMy: 9.48, bound: [] }, { mach: 0.88, alpha_deg: 4, grid: 'G2', CL: 12.72, CD: 12.07, CMy: 18.14, bound: ['CD'] }]);
  assert.deepEqual(gridUncertainty({}), []);
});
test('answers with a known verdict are counted one by one, and a row that stands for an unnamed number only gives a lower bound', async () => {
  const { answerCount } = await import('../js/panels/benchmark.js'), rows = json('data/report.json').benchmark_controls, of = (task) => answerCount(rows.filter((q) => q.task === task));
  assert.equal(answerCount([{}, { count: 9 }, {}]), '11 answers with a known verdict'); assert.equal(answerCount([{}, { several: true }]), 'more than 2 answers with a known verdict');
  assert.match(of('transonic-wing-cfd'), /^\d+ answers/); assert.match(of('cfd-result-audit'), /^more than \d+ answers/);
});
test('model.json as a table: splines, smallest sd, edge of the table', () => {
  // With the averages of three neighbouring knots as coefficients, cubic B-splines return x itself. So the two modes must have the weights Mach * alpha and 1 + alpha.
  const model = browserModel(asTable);
  for (const [m, a] of [[0.68, -0.5], [0.7312, 3.3], [0.8, 2.5], [0.8199, 0.999], [0.94, 6.5]]) {
    const p = model.predict(m, a);
    near(p.cp[0], 10 + m * a, 2e-6); near(p.cp[1], 21 + a, 2e-6); near(p.sd[0], Math.max(a - 3, 0.02), 1e-6); near(p.sd[1], Math.max(a - 2.5, 0.02), 1e-6);
  }
  for (const [m, a] of [[0.6799, 3], [0.8, 6.501], [NaN, 3]]) for (const v of ['cp', 'sd']) assert.ok(model.predict(m, a)[v].every(Number.isNaN), `a value outside the table: ${m}, ${a}`);
  const p = model.predict(0.88, 0.5), q = model.predict(0.72, 4);
  assert.deepEqual([p.inside, p.nearest.case_id, p.loads, q.inside, q.nearest.case_id], [true, 'b', null, false, 'c']);
  assert.throws(() => browserModel({ ...asTable, field: { ...asTable.field, type: 'mesh' } }), /unknown field type/);
  assert.throws(() => browserModel({ ...asTable, n_vertices: 3 }), /do not fit/);
});
test('model.json with Gaussian processes', () => {
  // Length scales so short that the runs do not know of each other. At a run a process returns its mean + alpha without variance (no nugget), elsewhere its mean and full variance.
  const gp = { length_scales: [[1e-3, 1e-3], [1e-3, 1e-3]], nugget: [0, 0], signal_variance: [4, 4], mean: [1, 2], alpha: typed(Float64Array, [2, 3], [3, 0, 0, 0, 0, 5]), chol: typed(Float64Array, [2, 6], [1, 0, 1, 0, 0, 1, 1, 0, 1, 0, 0, 1]) };
  const model = browserModel({ ...surrogate, trunc: typed(Float32Array, [2], [0.04, 0]), gp }), at = model.predict(0.7, 0), away = model.predict(0.8, 1);
  near(at.cp[0], 14, 1e-6); near(at.cp[1], 22, 1e-6); near(at.sd[0], 0.1, 1e-6); near(at.sd[1], 0.06, 1e-6);
  near(away.cp[0], 11, 1e-6); near(away.sd[0], 2 * Math.hypot(0.05, 2), 1e-6); assert.equal(model.info.compression, null);
});
test('the self-test says what it compares, and how far the table is from the networks', () => {
  const c = browserModel({ ...asTable, compression: { cp_rms: 0.00047, n_conditions: 400, cp_largest_inside: 0.01267 } }).info.compression;
  assert.equal(testNote(c), 'Compares the table that your browser evaluates with the same table evaluated in Python, at every point of the wing. The table itself differs from the trained networks by 0.0005 RMS in Cp over 400 random conditions, and by at most 0.013 at any point inside the training range.');
  assert.match(testNote(null), /^Compares the prediction made in your browser with the stored output of the Python model/); assert.doesNotMatch(testNote({ ...c, cp_largest_inside: undefined }), /at most/);
  assert.equal(meshNote({ runs: 40, curves: 560, rms: 0.0122, median: 0.0063, largest: 0.0497 }), ' The curves run through values averaged to the cell corners. Against the solver’s own cut of the 40 training runs they differ by 0.012 (RMS), by 0.050 in the worst of 560 curves.');
  assert.equal(meshNote(undefined), '');
});
test('the table of the exporter covers the sliders', () => {
  const source = at('../src/m6sur/export_field.py');
  if (!fs.existsSync(source)) return;
  const [m0, a0, m1, a1] = fs.readFileSync(source, 'utf8').match(/^SLIDERS = .*$/m)[0].split('#')[0].match(/-?\d[\d.]*/g).map(Number);
  assert.deepEqual({ mach: [m0, m1], alpha: [a0, a1] }, CONFIG.range);
});

if (fs.existsSync(at('dev/surrogate_to_report.mjs')) && fs.existsSync(at('data_m6/surrogate_report.json'))) test('the surrogate results are those of the last run', async () => {
  const { withSurrogate, areaFromFiles } = await import('./surrogate_to_report.mjs'), from = json('data_m6/surrogate_report.json'), r = json('data/report.json'), now = withSurrogate(r, from, areaFromFiles());
  assert.ok(!from.note, `data_m6/surrogate_report.json says: ${from.note}`);
  for (const k of Object.keys(now)) assert.deepEqual(r[k], now[k], `${k}: run node app/dev/surrogate_to_report.mjs`);
  assert.ok(from.worst_case.explanation, `surrogate/m6/page_texts.json has no explanation of ${from.worst_case.case_id}`);
});

// --- data files ----------------------------------------------------------------------------------------------------------------------

let mesh = null, tunnel = [], listed = [];
test(`data files in ${data}`, async () => {
  mesh = prepareMesh(json(`${data}mesh.json`));
  assert.equal(mesh.stations.length, 7);
  for (const i of mesh.indices) assert.ok(i < mesh.nVertices);
  const { loadModel } = await import(real ? '../js/model.js' : '../dev_data/model_stub.js');
  const model = loadModel(json(`${data}model.json`)), p = model.predict(0.8395, 3.06);
  assert.equal(p.cp.length, mesh.nVertices); assert.equal(p.sd.length, mesh.nVertices);
  if (real) assert.equal(Math.max(...json('data/report.json').learning_curve.map((c) => c.n_train)), model.info.n_train); // the first screen takes the number of training runs from the learning curve
  assert.ok(p.cp.every(Number.isFinite) && p.sd.every((v) => v >= 0)); assert.equal(typeof p.inside, 'boolean');
  for (const m of CONFIG.range.mach) for (const a of CONFIG.range.alpha) assert.ok(model.predict(m, a).cp.every(Number.isFinite), `the sliders reach Mach ${m}, alpha ${a}, the model does not`);
  for (const s of mesh.stations) for (const side of [s.upper, s.lower]) {
    assert.ok(side.x[0] < 0.02 && side.x[side.n - 1] > 0.97, `station ${s.eta} does not span the chord`);
    for (const v of sampleStation(side, mesh.positions.filter((_, i) => i % 3 === 1), new Float32Array(side.n))) near(v, s.y, 2e-3);
  }
  tunnel = groupTunnel(parseCsv(read(`${data}tunnel.csv`)));
  for (const t of tunnel) assert.equal(t.sections.flat().length, 271, `test ${t.test}`);
  if (tunnel.length === 30) assert.deepEqual(groupTests(tunnel).map((g) => g.tests.length), [8, 8, 7, 7]);
  const cases = listed = prepareCases(parseCsv(read(`${data}cases.csv`)));
  assert.ok(cases.some((c) => c.split === 'train') && cases.every((c) => Number.isFinite(c.mach) && Number.isFinite(c.alpha)));
  if (fs.existsSync(at(`${data}cfd.json`))) for (const c of prepareCfd(json(`${data}cfd.json`))) assert.equal(c.cp.length, mesh.nVertices, c.id);
  const list = json(`${data}reference.json`).cases;
  assert.ok(list.length >= 5);
  let worst = 0;
  for (const c of list) { const want = decode(c.cp), got = model.predict(c.mach, c.alpha_deg).cp; for (let v = 0; v < want.length; v++) worst = Math.max(worst, Math.abs(want[v] - got[v])); }
  assert.ok(worst < 1e-4, `largest difference in Cp from the Python model: ${worst}`);
});
test('taps and curves are drawn on one chord', () => {
  const r = json(reportFile), measured = 0.8059, wing = rootChord(mesh.stations); // root chord of the tunnel model in metres; x/c of tunnel.csv is on the chord of the wing in mesh.json
  if ((r.anchor_sections ?? []).some((q) => q.upper_x_c?.length)) near(measured / r.anchor_root_chord, 0.99434, 1e-4);
  const source = at('../data/exp/agard_ar138_m6.csv');
  if (!real || !fs.existsSync(source)) return;
  const rows = parseCsv(fs.readFileSync(source, 'utf8')), taps = tunnel.find((t) => t.test === '2308').sections.flat(), given = rows.filter((q) => String(Number(q.test)) === '2308');
  assert.equal(given.length, taps.length);
  const sorted = (list) => list.map(Number).sort((a, b) => a - b), here = sorted(taps.map((t) => t.x)), there = sorted(given.map((q) => q.x_c));
  for (const [i, x] of here.entries()) near(x, (there[i] * measured) / wing, 2e-4);
});
const flowDir = `${data}flow/`, haveFlow = fs.existsSync(at(`${flowDir}index.json`));
test(`flow layers in ${flowDir}${haveFlow ? '' : ': none yet'}`, () => {
  if (!haveFlow) return;
  const index = json(`${flowDir}index.json`);
  assert.equal(index.schema, 1); assert.ok(index.cases.length > 0 && index.cases.length <= 8, 'one to eight cases');
  assert.equal(Boolean(index.stand_in), !real, 'invented layers belong in dev_data/, real ones in data/');
  for (const c of index.cases) {
    const doc = json(flowDir + c.file), raw = fs.readFileSync(at(flowDir + doc.bin)), size = raw.length + fs.statSync(at(flowDir + c.file)).size;
    assert.equal(c.file, `${c.case_id}.json`);
    for (const k of ['case_id', 'mach', 'alpha_deg', 'grid']) assert.equal(doc[k], c[k], `${c.case_id}: ${k}`);
    assert.ok(size <= 1.5e6, `${c.case_id} has ${size} bytes`);
    for (const [name, layer] of Object.entries(doc.layers)) for (const [k, a] of Object.entries(layer)) if (a?.dtype) assert.equal(a.offset % 4, 0, `${name}.${k} is not aligned`);
    const layers = prepareFlow(doc, raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length));
    for (const [name, layer] of Object.entries(layers)) {
      assert.ok(['sonic', 'friction', 'vortex'].includes(name), name);
      for (const a of [layer.position, layer.scalar, layer.time]) if (a) assert.ok(a.every(Number.isFinite), `${c.case_id}: ${name} holds invalid numbers`);
      if (!layer.offsets) continue;
      const { offsets: o, time: t } = layer, n = o.length - 1, { data: d, count } = segments(layer, levels(layer, layer.spacing));
      let sum = 0;
      for (let k = 0; k < n; k++) { sum += Math.max(0, o[k + 1] - o[k] - 1); if (t && o[k + 1] > o[k]) near(t[o[k]], 0, 1e-6); for (let i = o[k] + 1; i < o[k + 1]; i++) assert.ok(t[i] >= t[i - 1], `${name}: time runs backwards on line ${k}`); }
      assert.equal(count, sum); assert.equal(d.length, FLOATS * sum); assert.ok(d.every(Number.isFinite));
    }
  }
});
test('invented numbers are named in the yellow bar and on the badge that stays in view', () => {
  const bar = document.createElement('header'); bar.className = 'bar'; document.body.append(bar);
  const said = (config, more) => {
    const before = { ...CONFIG };
    Object.assign(CONFIG, { standIn: false, sampleReport: false }, config);
    try { notice({ report: { status: 'final', updated: '2026-12-24' }, noticed: true, ...more }); } finally { Object.assign(CONFIG, before); }
    return ['state', 'devbar'].map((id) => document.getElementById(id).textContent).join(' | ');
  };
  assert.equal(said({}), 'Results of 2026-12-24 | ');
  assert.match(said({}, { report: { status: 'placeholder' } }), /^not final \| The results are not complete/);
  assert.match(said({ standIn: true }), /^invented data \| Pressures, loads and runs on this page are invented/);
  assert.match(said({ sampleReport: true }), /^invented data \| The result tables hold invented/);
  assert.match(said({}, { flowStandIn: true }), /^invented data \| The flow layers are invented/);
});
test('the numbers under the wing mean in the flow files what the caption says', () => {
  const meaning = { mach_max: /largest local Mach number/, sonic_area_percent: /share of the upper surface .*below the critical/, sonic_height_max_chord: /largest distance of the sonic surface .*chords/, shock_merge_eta: /front and the rear shock become one/,
    cf_reversed_percent: /share of the upper surface .*upstream/, p0_core: /total pressure in the vortex core, over that of the free stream, .*behind the tip/ };
  const used = [...new Set([...fs.readFileSync(at('js/stage.js'), 'utf8').matchAll(/\bhas\('(\w+)'\)/g)].map((m) => m[1]))];
  assert.deepEqual(used.sort(), Object.keys(meaning).sort());
  if (haveFlow) for (const c of json(`${flowDir}index.json`).cases) { const { stats = {}, definitions = {} } = json(flowDir + c.file); for (const k of used) if (stats[k] != null) assert.match(definitions[k] ?? '', meaning[k], `${c.case_id}: ${k}`); }
});
test('flow lines are left out evenly', () => {
  const position = [], offsets = [0];
  for (let k = 0; k < 40; k++) { for (let i = 0; i < 20; i++) position.push(0.02 * i, 0.007 * k, 0.01); offsets.push(position.length / 3); }
  const level = levels({ position: Float32Array.from(position), offsets: Uint32Array.from(offsets) }), first = [...level.keys()].filter((k) => level[k] === 0);
  assert.ok(level.every((l) => l <= 2) && first.length >= 6 && first.length <= 14, `${first.length} lines in the first level`);
  for (let i = 1; i < first.length; i++) assert.ok(first[i] - first[i - 1] >= 3);
});

// --- the panels, built from a report file --------------------------------------------------------------------------------------------

/** Build everything the report feeds, then search the result for signs of a missing or wrong value. */
async function build(report, name) {
  const flow = (id) => { const doc = json(`data/flow/${id}.json`), raw = fs.readFileSync(at(`data/flow/${doc.bin}`)); return prepareFlow(doc, raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length)).friction; };
  const stage = { ready: Promise.resolve(), tunnel: Promise.resolve(tunnel), shape: Promise.resolve(mesh), tests: tunnel, mesh, cases: listed, envelope: convexHull(listed.map((c) => [c.mach, c.alpha])), band: bandOf(null), runSelfTest: async () => [], wall: async (id) => flow(id), compare() {}, report }, wrong = [];
  firstScreen(stage, report); footer(report);
  for (const [k, make] of Object.entries(panels)) make(stage, report);
  await new Promise((done) => setTimeout(done, 20)); // the plots are drawn
  for (const e of document.all()) {
    if (e.nodeName === '#text') { if (/undefined|NaN|\[object|\bnull\b|Infinity/.test(e.value)) wrong.push(`text "${e.value}"`); continue; }
    for (const [k, v] of e.attributes) if (/undefined|NaN|Infinity/.test(v)) wrong.push(`${e.nodeName} ${k}="${v.slice(0, 60)}"`);
  }
  assert.deepEqual(wrong.slice(0, 5), [], name);
  return Object.fromEntries([...Object.keys(panels), 'tiles', 'claim', 'lead', 'offer', 'footer'].map((k) => [k, document.getElementById(k).textContent]));
}
test(`all panels from ${reportFile}`, async () => {
  const out = await build(json(reportFile), reportFile);
  assert.ok(Object.values(out).every((t) => t.length > 20), Object.entries(out).filter(([, t]) => t.length <= 20).map(([k]) => k).join());
  assert.doesNotMatch(out.tiles, /\.(json|csv|md)\b/); // files are named in the sections
  assert.doesNotMatch(Object.values(out).join(' '), /could not be|needs the model/);
});
test('Validation: one test that comes close beside one that fails, with and without a cause, and without the runs', async () => {
  const r = json('data/report.json'), box = document.getElementById('validation'), part = () => box.querySelectorAll('.case').map((e) => e.textContent), cause = 'The cause in one sentence.';
  await build({ ...r, failure_cause: null }, 'without a cause');
  assert.equal(part().length, 2); assert.match(part()[0], /^3°: close.*0\.068.*grid\sG2/); assert.match(part()[1], /^6°: fails.*0\.286.*grid\sG2.*Steepest pressure rise in the tunnel between 0\.20 and 0\.25 chord, in the simulation at 0\.03\./);
  const red = box.querySelectorAll('.back').map((e) => (e.getAttribute('d') ?? '').length); assert.ok(red[1] > 20 * Math.max(1, red[0]), `upstream lines: ${red}`); // the separated flow is seen in one of the two only
  assert.ok(box.textContent.includes(r.failure_text)); assert.ok(!box.textContent.includes(cause));
  await build({ ...r, failure_cause: cause }, 'with a cause'); assert.ok(box.textContent.includes(`33 % of the upper surface, against 1 % at 3°. ${cause}`), 'the cause');
  await build({ ...r, test_pair: undefined, solution_distance: undefined }, 'without the pair'); assert.equal(part().length, 0); assert.doesNotMatch(box.textContent, /tells the codes apart/);
  await build({ ...r, solution_distance: { grid: 'G3', codes: [0.0024, 0.0086], own: [0.0201, 0.0253], tunnel: [0.0634, 0.0647] } }, 'the distance between the codes');
  assert.match(box.textContent, /differ from each other by 0\.002 to 0\.009 RMS in Cp; this simulation on G3 differs from them by 0\.020 to 0\.025\. All of them are 0\.063 to 0\.065 away from the tunnel\./);
  const row = (id) => box.querySelectorAll('tr').map((e) => e.textContent).find((t) => t.startsWith(id));
  assert.match(row('V6'), /partly evaluated/); assert.match(row('V2'), /no pass mark/); assert.match(row('A4'), /no pass mark/);
});
test('Validation: the numerical uncertainty has one row per coefficient and leaves out no value', async () => {
  const r = json(reportFile), box = document.getElementById('validation'), names = [...new Set(r.convergence.map((c) => c.coefficient))], digits = (c) => (/^CD/.test(c) ? 5 : 4);
  const read = () => box.querySelectorAll('table').find((t) => /^Numerical uncertainty/.test(t.textContent)), note = (t) => t.parent.parent.textContent.slice(t.textContent.length);
  await build(r, 'uncertainty'); const rows = read().querySelectorAll('tr').slice(1).map((e) => e.textContent); assert.equal(rows.length, names.length);
  for (const c of r.convergence) assert.ok(rows[names.indexOf(c.coefficient)].includes(fix(c.u95, digits(c.coefficient))) && rows[names.indexOf(c.coefficient)].includes(fix(c.u95_percent, 1)), `${c.coefficient} on ${c.grid}`);
  for (const m of new Set(r.convergence.map((c) => c.method))) assert.ok(note(read()).includes(m), m); assert.match(note(read()), /G2: grid used for the dataset\./);
  const two = { grid: 'G4', order: 2, extrapolated: 0.27, u95: 0.01, u95_percent: 3.7 };
  await build({ ...r, convergence: [{ ...two, coefficient: 'CL', method: 'one way' }, { ...two, coefficient: 'CL', grid: 'G2', method: 'another way' }, { ...two, coefficient: 'CD', method: 'one way' }] }, 'two methods');
  assert.match(note(read()), /^CL on G4, CD: one way\. CL on G2: another way\.$/); // a coefficient with two methods names the grid
});
test('Surrogate: bands are judged on unseen runs only, and the weak places come from the file', async () => {
  const r = json(fs.existsSync(at('dev_data/report_sample.json')) ? 'dev_data/report_sample.json' : 'data/report.json'), box = document.getElementById('surrogate'), titles = () => box.querySelectorAll('figcaption').map((e) => e.textContent).filter((t) => t.startsWith('Share of the wing'));
  await build(r, 'with coverage'); assert.deepEqual(titles(), r.surrogate_coverage.map((q) => `Share of the wing inside the band: ${q.n} runs ${q.set === 'hidden' ? 'kept aside' : 'at tunnel conditions'}`));
  const w = r.surrogate_weak_spot, all = box.querySelectorAll('li').map((e) => e.textContent), a = r.surrogate_area, weak = all.slice(all.findIndex((t) => t.startsWith('Separated flow (whole wing)')) + 1);
  assert.ok(all.some((t) => t.includes(`rank correlation ${a.rank.toFixed(2)}; Mach number and angle of attack together order the runs just as well (${a.condition_rank.toFixed(2)}), so this is a relation, not a proof of the cause. ${a.shock.rmse.toFixed(3)} in the ${a.shock.n} runs that separate behind the shock, ${a.nose.rmse.toFixed(3)} in the ${a.nose.n} behind the nose, ${a.rest.rmse.toFixed(3)} in the other ${a.rest.n}.`)), all.join('|')); assert.equal(a.runs.length, a.shock.n + a.nose.n);
  assert.ok(weak[0].endsWith(`: ${w.high_mach.rmse.toFixed(3)} in the ${w.high_mach.n} runs from Mach ${w.high_mach.from} on, ${w.high_mach.rest_rmse.toFixed(3)} in the other ${w.high_mach.rest_n}.`), weak[0]);
  assert.ok(weak[1].includes(w.place) && weak[1].includes(`${w.nose_sep.toFixed(3)} in the ${w.separated} runs`), weak[1]); assert.ok(weak[2].includes(w.hidden.nose.toFixed(3)), weak[2]);
  assert.doesNotMatch(box.textContent, /Runs inside the band|Stated, %|R²/);
  await build({ ...r, surrogate_coverage: undefined, surrogate_load_error: undefined, surrogate_area: undefined, surrogate_weak_spot: { runs: 40, separated: 9, alpha_from: 4.4, error_separated: 0.09 } }, 'before the new fields'); assert.deepEqual(titles(), []); assert.doesNotMatch(box.textContent, /weakest/);
});
test('Benchmark: one row per task first, details closed, a table until a model has three trials', async () => {
  const r = json('data/report.json'), box = document.getElementById('benchmark');
  await build(r, 'benchmark'); const [first] = box.querySelectorAll('table'), rows = first.querySelectorAll('tr').slice(1).map((e) => e.textContent);
  assert.equal(rows.length, r.benchmark_tasks.length);
  for (const [i, t] of r.benchmark_tasks.entries()) for (const v of [t.title, t.wrong_rejected, t.shortcuts_rejected]) assert.ok(rows[i].includes(v), `${t.id}: ${v}`);
  assert.ok(box.querySelectorAll('details').length >= r.benchmark_tasks.length && box.querySelectorAll('details').every((e) => !e.attributes.has('open')));
  assert.equal(box.querySelectorAll('.rate-track').length, 0); assert.ok(r.benchmark_results.every((q) => box.textContent.includes(q.wall_time_min.toFixed(1))));
  await build({ ...r, benchmark_results: [{ ...r.benchmark_results[0], passes: 0, mean_score: 0.9991 }] }, 'just missed');           // a score below 1 never reads 1.00
  assert.ok(/0\.999/.test(box.querySelectorAll('table.results').at(-1).textContent) && !/1\.00/.test(box.querySelectorAll('table.results').at(-1).textContent));
  await build({ ...r, benchmark_results: r.benchmark_results.map((q, i) => (i ? q : { ...q, trials: 3, passes: 2 })) }, 'three trials'); assert.equal(box.querySelectorAll('.rate-track').length, r.benchmark_results.length);
});
test('all panels from a report without any result, and from an empty one', async () => {
  const strip = (v) => (Array.isArray(v) ? v.map(strip) : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, q]) => [k, typeof q === 'number' || typeof q === 'boolean' ? null : strip(q)])) : v);
  for (const f of ['data/report.json', 'dev_data/report_sample.json']) if (fs.existsSync(at(f))) assert.match((await build(strip(json(f)), `${f} without numbers`)).validation, /pending/i);
  assert.match((await build({}, 'empty')).benchmark, /Pending/);
});

test('sheets: one is open, the others stay in the page and open by click, by arrow keys, by a link and by an address', async () => {
  const { tabs, open, goTo } = await import('../js/panels/common.js'), { h } = await import('../js/dom.js'), box = document.getElementById('sample');
  box.replaceChildren(...tabs('sample', 'Parts', [['one', 'First', null, h('p', 'aaa')], ['two', 'Second', 3, null, h('p', 'bbb')], ['none', 'Empty', 1, null], ['three', 'Third', null, h('p', 'ccc')]]));
  const list = box.querySelectorAll('[role=tab]'), sheets = box.querySelectorAll('[role=tabpanel]'), row = box.querySelector('[role=tablist]');
  assert.deepEqual(list.map((e) => e.textContent), ['First', 'Second3', 'Third']); // a sheet without content has no tab
  const now = (k) => { assert.deepEqual(list.map((e) => e.getAttribute('aria-selected')), list.map((_, i) => String(i === k))); assert.deepEqual(list.map((e) => e.getAttribute('tabindex')), list.map((_, i) => (i === k ? '0' : '-1')));
    assert.deepEqual(sheets.map((e) => e.getAttribute('hidden')), list.map((_, i) => (i === k ? null : 'until-found'))); };
  for (const [i, e] of list.entries()) { assert.equal(e.getAttribute('aria-controls'), sheets[i].getAttribute('id')); assert.equal(sheets[i].getAttribute('aria-labelledby'), e.getAttribute('id')); }
  now(0); list[1].dispatchEvent({ type: 'click' }); now(1);
  const key = (k, more) => row.parentElement.dispatchEvent({ type: 'keydown', key: k, preventDefault() {}, ...more });
  list[1].focus(); key('ArrowRight'); now(2); key('ArrowRight'); now(0); key('ArrowLeft'); now(2); key('Home'); now(0); key('End'); now(2); key('a'); now(2); assert.equal(document.activeElement, list[2]);
  sheets[1].dispatchEvent({ type: 'beforematch' }); now(1); // the search of the browser found something in it
  open('sample', 'one'); now(0); open('sample', 'nothing'); now(0); open('nothing', 'one'); now(0);
  goTo('#sample-three'); now(2); assert.equal(document.gone, box); goTo('#sample'); now(2); goTo('#sample-nothing'); now(2);
  list[2].focus(); for (const held of ['altKey', 'ctrlKey', 'metaKey', 'shiftKey']) { key('ArrowLeft', { [held]: true }); key('Home', { [held]: true }); now(2); } // these belong to the browser
  document.gone = null; goTo('#sample-one', false); now(0); assert.equal(document.gone, null); // opened without taking the reader there
});
test('first screen: how many wrong answers are stopped, and by what', async () => {
  const { stopped } = await import('../js/panels/first.js'), q = (kind, solved, reward) => ({ kind, solved, reward });
  assert.deepEqual(stopped({ benchmark_controls: [q('wrong', false, 0.98), q('wrong', false, null), q('shortcut', false, 1), q('shortcut', true, 1), q('reference', true, 1), q('outside', false, 0.5), q('wrong', null, null)] }),
    { value: '3 of 4', context: '2 by the graders, 1 by a check that the simulations were really run. The other 1 passes; it is listed with the reason' });
  assert.deepEqual(stopped({ benchmark_controls: [q('wrong', false, 0.5)] }), { value: '1 of 1', context: '1 by the graders. None passes' }); assert.equal(stopped({}), null);
  assert.equal(stopped({ benchmark_controls: [q('shortcut', false, 1), { ...q('shortcut', false, 1), note: 'The files pass the grader. The run check asks for a reader, because of the count.' }] }).context, '0 by the graders, 2 by a check that the simulations were really run, one of them with a reader. None passes');
  const r = json('data/report.json'), sum = (k) => r.benchmark_tasks.map((t) => t[k].split(' of ').map(Number)).reduce(([a, b], [c, d]) => [a + c, b + d]), [a, b] = sum('wrong_rejected'), [c, d] = sum('shortcuts_rejected');
  assert.equal(stopped(r).value, `${a + c} of ${b + d}`); // the same as in the table of the tasks
});
test('a wrong verdict of a grader stands outside every fold, on narrow screens too, and the tab says how many there are', async () => {
  const { NARROW } = await import('../js/panels/common.js'), r = json('data/report.json'), gaps = r.benchmark_controls.filter((q) => q.solved !== ['reference', 'independent'].includes(q.kind));
  for (const narrow of [false, true]) {
    NARROW.matches = narrow;
    try { await build(r, narrow ? 'narrow' : 'wide'); } finally { NARROW.matches = false; }
    const box = document.getElementById('benchmark'), hidden = new Set(box.querySelectorAll('details').flatMap((e) => e.querySelectorAll('tr'))), all = box.querySelectorAll('tr');
    const open = all.filter((e) => !hidden.has(e)).map((e) => e.textContent), listed = [...hidden].map((e) => e.textContent).filter((t) => /as it must|known gap|grader wrong/.test(t));
    assert.equal(listed.length, r.benchmark_controls.length); assert.equal(listed.filter((t) => !t.endsWith('as it must')).length, gaps.length);
    for (const q of gaps) assert.ok(open.some((t) => t.startsWith(q.submission) && t.endsWith(q.note)), `${q.submission} is not in the list with its reason`);
    assert.ok(box.querySelectorAll('[role=tab]').some((e) => e.textContent === `Known gaps${gaps.length}`)); // the number is in view before the list is
  }
});

// --- release -------------------------------------------------------------------------------------------------------------------------

if (mode === 'release') {
  const r = json('data/report.json'), blank = (v) => v === null || v === undefined || v === '';
  const none = (what, list) => assert.ok(!list.length, `${what}: ${list.join(', ')}`), rule = (name, f) => test(`release: ${name}`, f);
  rule('the page reads the real files', () => assert.equal(CONFIG.useStandIn, false, 'USE_STAND_IN in js/config.js is true'));
  rule('the report is final and has a date', () => { assert.equal(r.status, 'final', `status is "${r.status}"`); assert.match(r.updated ?? '', /^\d{4}-\d\d-\d\d$/, 'updated is not a date'); });
  rule('the surrogate is trained on the runs of this project', async () => {
    const info = (await import('../js/model.js')).loadModel(json('data/model.json')).info;
    assert.equal(origin(info), 'own', `model.json was trained on: ${info.dataset}`);
    assert.doesNotMatch(String(info.notes), /provisional/i);
  });
  rule('stored CFD fields and flow layers are there', () => {
    none('missing', ['data/cfd.json', 'data/flow/index.json'].filter((p) => !fs.existsSync(at(p))));
    assert.ok(!json('data/cfd.json').note, `cfd.json says: ${json('data/cfd.json').note}`);
  });
  rule('no result on the first screen is pending', () => none('pending', r.headline.filter((q) => blank(tile(r, q).value)).map((q) => q.id)));
  rule('no target is without a result', () => none('pending', r.validation_targets.filter((t) => blank(t.value)).map((t) => t.id)));
  rule('every number on the first screen and every target names its source', () => none('no source', [...r.headline.filter((q) => !blank(q.value) && blank(q.source)), ...r.validation_targets.filter((t) => !blank(t.value) && blank(t.source))].map((q) => q.id)));
  rule('author, contact, licences, citation and AI assistance are filled in', () => none('missing', ['author', 'contact', 'licence_code', 'licence_data', 'citation', 'ai_assistance'].filter((k) => blank(r[k]))));
  rule('code version and file fingerprints are given and right', () => {
    const p = r.provenance ?? {}, list = p.files ?? [];
    none('missing', [blank(p.commit) && blank(p.code?.sha256) && 'provenance.code', !list.length && 'provenance.files'].filter(Boolean));
    none('file has changed since the report was made', list.filter((f) => f.path.startsWith('app/') && createHash('sha256').update(fs.readFileSync(at(f.path.slice(4)))).digest('hex') !== f.sha256).map((f) => f.path));
  });
}

let bad = 0;
for (const [name, f] of tests) {
  try { await f(); console.log('ok    ', name); } catch (e) { bad++; console.log('FAILED', name, '\n      ', String(e.message).split('\n').slice(0, 12).join('\n       ')); }
}
console.log(`${tests.length - bad} of ${tests.length} passed (${mode})`);
process.exitCode = bad ? 1 : 0;
