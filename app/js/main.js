// Start-up, the state of the page and one update per animation frame. The numerical work is in model.js and physics.js.
import { CONFIG } from './config.js';
import { loadJson, loadText, loadFlow, parseCsv, prepareMesh, prepareCases, prepareCfd, groupTunnel, decode, breathe } from './data.js';
import { cpStar, sampleStation, convexHull, niceCeil, nearestWithin, insidePolygon, countInvalid, largestDifference, lastSonicCrossing, bandOf } from './physics.js';
import { fix } from './dom.js';
import { Controls } from './controls.js';
import { Stage } from './stage.js';
import { Explorer } from './explorer.js';
import { firstScreen, lead, notice, footer, followSections } from './panels/first.js';
import { goTo } from './panels/common.js';
import { validation } from './panels/validation.js';
import { benchmark } from './panels/benchmark.js';
import { surrogate } from './panels/surrogate.js';
import { reproduce } from './panels/reproduce.js';

const $ = (id) => document.getElementById(id);

/** What the modules share. `last` is the result of the last update; everything drawn comes from it. `lost`: files that could not be read, with the reason. */
const app = {
  state: { ...CONFIG.start, station: 2 },
  report: {}, mesh: null, model: null, tests: [], cases: [], cfd: [], flows: [], envelope: null, sdLimit: 0.05, band: bandOf(null), last: null, lost: {},
  set, schedule, select, runSelfTest, seen, loadFlow: flowFile, wall, compare, visit,
};
const files = new Map(); // flow files, each loaded once
let controls, stage, explorer, moved = null, frame = 0, settle = 0, bytes = 0;
const onBytes = (n) => { bytes += n; const e = $('bytes'); if (e) e.textContent = `, ${(bytes / 1e6).toFixed(1)} MB received`; }; // an error text may have taken its place

// An address with a section, such as #benchmark, is reached before the sections above it have their content. So go there again, until the reader moves.
let moving = false;
for (const e of ['wheel', 'touchstart', 'pointerdown', 'keydown']) addEventListener(e, () => { moving = true; }, { once: true, passive: true });
const toSection = () => { if (!moving && location.hash) goTo(location.hash); };

// Up to 1180 px the lines under the claim stand below the results (`order` in app.css). The page itself is put into the same order, so that the Tab key and a screen reader go the way of the eye.
const slim = matchMedia('(max-width: 1180px)'), arrange = () => (slim.matches ? $('tiles') : $('claim')).after($('lead'), $('tally'));
arrange();
slim.addEventListener('change', arrange);

$('from-disk').remove(); // a page opened from disk does not get here, and keeps the line that says how to open it
enable(false); // nothing to control until the model is here, or if it never arrives
followSections();
// The first screen is dark either way, so the button itself has to show what a press does: its sign and its name are those of the other look.
const night = matchMedia('(prefers-color-scheme: dark)'), look = document.documentElement.dataset, dark = () => (look.theme ? look.theme === 'dark' : night.matches);
const sign = () => { const other = dark() ? 'light' : 'dark'; $('theme').dataset.to = other; $('theme').title = `Switch to the ${other} page`; $('theme').setAttribute('aria-label', $('theme').title); };
$('theme').addEventListener('click', () => { look.theme = dark() ? 'light' : 'dark'; sign(); });
night.addEventListener('change', sign);
sign();
addEventListener('hashchange', () => goTo(location.hash));
notice(app); // invented data are named before the first number is on the page
const report = loadJson(CONFIG.reportUrl).then((r) => { app.report = r; notice(app); firstScreen(app, r); return r; });
const begun = report.catch(() => {}).then(breathe);
// The tunnel readings and the shape of the wing are of use without the model, so each can be waited for on its own.
app.tunnel = begun.then(() => loadText(`${CONFIG.dataDir}tunnel.csv`)).then((text) => (app.tests = groupTunnel(parseCsv(text))));
app.tunnel.catch((e) => { app.lost.tunnel = e.message; });
app.shape = begun.then(() => loadJson(`${CONFIG.dataDir}mesh.json`, { onBytes })).then((raw) => breathe().then(() => (app.mesh = prepareMesh(raw)))); // the first screen is painted before the arrays are unpacked
const fromFile = (key, url, use) => begun.then(() => loadJson(url)).then(use).catch((e) => { console.error(e); app.lost[key] = e.message; });
app.flowList = fromFile('flows', `${CONFIG.flowDir}index.json`, (raw) => {
  app.flows = raw.cases.map((c) => ({ ...c, id: c.case_id, alpha: c.alpha_deg }));
  app.flowStandIn = Boolean(raw.stand_in);
  notice(app);
});
app.ready = begun.then(start);
report.then(async (r) => {
  for (const panel of [validation, benchmark, surrogate, reproduce]) { await breathe(); try { panel(app, r); } catch (e) { console.error(e); } } // one that fails does not take the others with it
  footer(r);
  if (location.hash) goTo(location.hash, !moving); // the sheet that the address names opens even for a reader who is already on the way
}, (e) => { console.error(e); app.failed = true; notice(app); firstScreen(app, null, e.message); });
app.ready.then(() => { enable(true); requestAnimationFrame(() => requestAnimationFrame(toSection)); }, (e) => {
  console.error(e);
  const text = `The wing and the explorer could not load: ${e.message}`;
  $('stage-message').textContent = text;
  $('compare').hidden = $('controls').hidden = true;
  for (const p of document.querySelectorAll('[data-where], #explorer>:is(.desk, .condition-line, .plots)')) p.hidden = true;
  document.documentElement.classList.add('no-view');
  $('explorer-error').hidden = false;
  $('explorer-error').textContent = `${text}. The other sections work without it.`;
});

function enable(on) {
  for (const e of document.querySelectorAll(':is(#instrument, #explorer) :is(input, select, button)')) if (!e.closest('#flow')) e.disabled = !on;
  if (on) update();
}

async function start() {
  const dir = CONFIG.dataDir, [mesh, rawModel, casesText, code] = await Promise.all([
    app.shape, loadJson(`${dir}model.json`, { onBytes }), loadText(`${dir}cases.csv`).catch((e) => { app.lost.cases = e.message; }), import(CONFIG.modelModule), app.tunnel.catch(() => null),
  ]);
  await breathe();
  const model = app.model = code.loadModel(rawModel);
  app.band = bandOf(model.info?.calibration, CONFIG.band);
  const p = model.predict(CONFIG.start.mach, CONFIG.start.alpha);
  if (p.cp.length !== mesh.nVertices || p.sd.length !== mesh.nVertices) throw new Error('model.json and mesh.json have different vertex counts');
  app.cases = prepareCases(parseCsv(casesText ?? '')).filter((c) => Number.isFinite(c.mach));
  const given = rawModel.envelope?.polygon ?? rawModel.envelope;
  app.envelope = Array.isArray(given) && given.length > 2 ? given : convexHull(app.cases.filter((c) => c.split === 'train').map((c) => [c.mach, c.alpha]));
  for (const s of mesh.stations) for (const side of [s.upper, s.lower]) {
    side.mean = new Float32Array(side.n); side.sd = new Float32Array(side.n); side.cfd = new Float32Array(side.n);
  }
  mesh.scratch = new Float32Array(mesh.nVertices);
  notice(app);
  lead(app);
  await breathe();
  const axis = surveyRange();
  controls = new Controls(app);
  stage = new Stage(app);
  explorer = new Explorer(app, axis);
  await breathe();
  // Neither the 3D library nor the stored fields may hold up the numbers.
  stage.open();
  fromFile('cfd', `${dir}cfd.json`, (raw) => { app.cfd = prepareCfd(raw, app.cases); }).then(() => { explorer.stored(); schedule(); });
  app.flowList.then(() => { stage.flowCases(); explorer.flows(); schedule(); });
}

/** What a stored CFD run says about the surrogate: next to nothing if the surrogate was trained on it. */
function seen(run) {
  const model = (app.report.surrogate_tests ?? []).find((t) => t.role === 'shipped'), error = model?.hidden_rmse ?? model?.tunnel_rmse;
  if (!run.set) return '';
  return /^train/.test(run.set) ? `The surrogate was trained on this run${Number.isFinite(error) ? `; on unseen runs its RMS error is ${fix(error, 4)}` : ''}.` : 'The surrogate has not seen this run.';
}

/** The flow file of one case, loaded once. */
function flowFile(entry) {
  if (!files.has(entry.id)) files.set(entry.id, loadFlow(CONFIG.flowDir, entry.file).catch((e) => { files.delete(entry.id); throw e; }));
  return files.get(entry.id);
}

/** The surface lines of one flow case, loaded when the element that shows them comes near the screen. */
async function wall(id, element) {
  await new Promise((done) => new IntersectionObserver((list, io) => { if (list.some((e) => e.isIntersecting)) { io.disconnect(); done(); } }, { rootMargin: '900px 0px' }).observe(element));
  await app.flowList;
  const entry = app.flows.find((f) => f.id === id);
  if (!entry) throw new Error(app.lost.flows ?? `${id} is not in the list of flow cases`);
  return (await flowFile(entry)).layers.friction ?? null;
}

/** Shows one of the two compared tests on the wing, and takes the reader there. */
async function compare(test) {
  await Promise.all([app.ready, app.flowList]);
  const button = stage.compare(test);
  $('instrument').scrollIntoView();
  button?.focus({ preventScroll: true });
}

/** Shows a run on the wing, and takes the reader there. */
function visit({ mach, alpha }) {
  set({ mach, alpha });
  $('instrument').scrollIntoView();
}

/** Sample the training range once to fix the scale of the uncertainty and the Cp axis for the whole session. */
function surveyRange() {
  const { model, tests, envelope } = app, [m, a] = [0, 1].map((k) => envelope.map((c) => c[k])), values = [];
  let sd = 0, low = CONFIG.cpAxis.min;
  for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
    const p = model.predict(Math.min(...m) + ((Math.max(...m) - Math.min(...m)) * i) / 3, Math.min(...a) + ((Math.max(...a) - Math.min(...a)) * j) / 3);
    if (!p.inside) continue;
    values.length = 0;
    for (let v = 0; v < p.sd.length; v += 7) if (Number.isFinite(p.sd[v])) values.push(app.band.k * p.sd[v]);
    values.sort((x, y) => x - y);
    if (values.length) sd = Math.max(sd, values[Math.floor(0.99 * values.length)]);
  }
  for (const t of tests) for (const s of t.sections) for (const q of s) low = Math.min(low, q.cp);
  app.sdLimit = niceCeil(sd);
  return { min: Math.floor(low * 2) / 2, max: CONFIG.cpAxis.max };
}

/** New condition. One that lies within the tolerance of a stored one is moved onto it, and the page says so. */
function set(wanted) {
  const want = { mach: app.state.mach, alpha: app.state.alpha, ...Object.fromEntries(Object.entries(wanted).filter(([k]) => k === 'mach' || k === 'alpha')) };
  want.mach = +want.mach.toFixed(CONFIG.digits.mach); want.alpha = +want.alpha.toFixed(CONFIG.digits.alpha);
  const hit = nearestWithin([...app.tests, ...app.cfd, ...app.flows], want, CONFIG.snap) ?? want;
  moved = ['mach', 'alpha'].some((k) => hit[k].toFixed(CONFIG.digits[k]) !== want[k].toFixed(CONFIG.digits[k])) ? want : null; // as far as the reader can see it
  app.state.mach = hit.mach; app.state.alpha = hit.alpha;
  schedule();
}

function select(station) {
  app.state.station = station;
  stage?.select(station);
  explorer?.select(station);
  schedule();
}

/** Any number of events, one update per frame. */
function schedule() {
  if (!frame && explorer) frame = requestAnimationFrame(() => { frame = 0; update(); });
}

function update() {
  const { mach, alpha } = app.state, { mesh } = app, p = app.model.predict(mach, alpha), star = cpStar(mach);
  const here = (list) => nearestWithin(list, app.state, { mach: 1e-6, alpha: 1e-6 });
  const run = here(app.cfd), test = here(app.tests), flow = here(app.flows), invalid = countInvalid(p.cp, p.sd), region = app.report.doubtful_region?.polygon;
  const status = invalid ? 'invalid' : !p.inside ? 'outside' : region?.length && insidePolygon(region, mach, alpha) ? 'doubtful' : 'inside';
  for (const s of mesh.stations) for (const side of [s.upper, s.lower]) {
    sampleStation(side, p.cp, side.mean); sampleStation(side, p.sd, side.sd);
    if (run) sampleStation(side, run.cp, side.cfd);
  }
  app.last = { p, star, run, test, flow, invalid, status, mach, alpha, moved };
  controls.update(app.last);
  stage.update(app.last);
  explorer.update(app.last);
  clearTimeout(settle);
  settle = setTimeout(() => { $('summary').textContent = summary(app.last); }, 400); // screen readers hear it once the condition rests
}

function summary({ p, star, status, mach, alpha }) {
  const { mesh, state } = app, s = mesh.stations[state.station], parts = [`Mach ${fix(mach, 4)}, angle of attack ${fix(alpha, 2)} degrees.`];
  if (status === 'invalid') return `${parts[0]} The model returned values that are not numbers.`;
  let low = 0;
  for (let v = 1; v < p.cp.length; v++) if (p.cp[v] < p.cp[low]) low = v;
  const shock = lastSonicCrossing(s.upper.x, s.upper.mean, star);
  parts.push(`Lowest predicted Cp ${fix(p.cp[low], 2)}, at eta ${((mesh.positions[3 * low + 1] * s.eta) / s.y).toFixed(2)}.`,
    shock === null ? `No supersonic flow on the upper surface at eta ${s.eta.toFixed(2)}.` : `At eta ${s.eta.toFixed(2)} the upper surface returns to subsonic flow at ${shock.toFixed(2)} of the chord.`);
  if (status === 'outside') parts.push('This is an extrapolation.');
  return parts.join(' ');
}

// --- self-test: the browser model against the stored output of the Python model -----------------------------------------------

async function runSelfTest() {
  await app.ready;
  const reference = await loadJson(`${CONFIG.dataDir}reference.json`), rows = [];
  for (const c of reference.cases) {
    const want = decode(c.cp), t0 = performance.now(), got = app.model.predict(c.mach, c.alpha_deg), ms = performance.now() - t0;
    if (want.length !== got.cp.length) throw new Error('reference.json does not fit the model');
    rows.push({ mach: c.mach, alpha: c.alpha_deg, worst: largestDifference(want, got.cp), ms });
    await breathe();
  }
  schedule(); // predict() may use the same arrays again
  return rows;
}

// Keep the reader's condition when a new version of the page is published while it is open.
window.claude?.hot?.snapshot?.(() => app.state);
window.claude?.hot?.ready?.((saved) => {
  if (saved && Number.isFinite(saved.mach)) app.ready.then(() => { set(saved); if (saved.station >= 0) select(saved.station); });
});
Object.defineProperty(app, 'view', { get: () => stage?.view });
window.m6lab = Object.assign(app, { update }); // for tests in the console
