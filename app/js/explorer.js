// The Explorer panel: map, tunnel tests as presets, loads, section plots with read-outs and table.
import { CONFIG } from './config.js';
import { interpolate, insidePolygon } from './physics.js';
import { groupTests } from './data.js';
import { held } from './coverage.js';
import { h, s, fix, missing } from './dom.js';
import { CpPlot, DifferenceStrip, markKey } from './cpplot.js';
import { ConditionMap, doubtful } from './condmap.js';
import { planform } from './planform.js';

const $ = (id) => document.getElementById(id);
const COARSE = matchMedia('(pointer: coarse)').matches;
const READ_HINT = COARSE ? 'Touch the plot to read values' : 'Point at the plot to read values';

/** The curves of the page against the solver's own section cut: one sentence, or none if it was not measured. */
export const meshNote = (m) => (Number.isFinite(m?.rms) ? ` The curves run through values averaged to the cell corners. Against the solver’s own cut of the ${m.runs} training runs they differ by ${m.rms.toFixed(3)} (RMS), by ${m.largest.toFixed(3)} in the worst of ${m.curves} curves.` : '');

/** What the loads are, and what their ± leaves out: the numerical uncertainty of the grid of the training runs, at every condition where `grid_uncertainty` has it. */
export function loadsTitle(r) {
  const known = (r.grid_uncertainty ?? []).filter((c) => Number.isFinite(c.CD)), pct = (v, k) => (Number.isFinite(v) ? [`${v.toFixed(0)} % in ${k}`] : []);
  const at = known.map((c) => `${[...pct(c.CL, 'CL'), ...pct(c.CD, 'CD')].join(' and ')} at Mach ${+c.mach.toFixed(3)} and ${+c.alpha_deg.toFixed(1)}°`);
  return `Loads as ${known.length ? `grid ${known[0].grid}` : 'the grid of the training runs'} would give them.${at.length ? ` The numerical uncertainty of that grid changes with the condition: ${at.join('; ')}.` : ''} ± is only the surrogate’s error against it. Do not read CD as the drag of the wing.`;
}

/** Half-widths below which no interval of a load is printed: the mean error of the surrogate in cross-validation. */
export function loadErrors(r, info) {
  const own = r.surrogate_load_error, cv = info?.cv?.loads_mae;
  return { CL: own?.CL ?? cv?.CL ?? 0, CD: (Number.isFinite(own?.CD_counts) ? own.CD_counts * 1e-4 : cv?.CD) ?? 0, CMy: own?.CMy ?? cv?.CMy ?? 0 };
}

export class Explorer {
  constructor(app, axis) {
    Object.assign(this, { app, axis });
    this.mapHint = COARSE ? 'Tap a mark to go to that condition' : 'Point at a mark to identify it';
    this.presets();
    this.buildMap();
    this.buildPlots();
    $('loads-band').textContent = '±';
    $('loads-title').replaceChildren(h('span', loadsTitle(app.report)));
    this.least = loadErrors(app.report, app.model.info);
    $('loads-reference').replaceChildren(h('span', app.report.loads_reference ?? ''));
    $('nearest').addEventListener('click', () => {
      const { mach, alpha } = CONFIG.range, far = (c) => Math.hypot((c.mach - app.state.mach) / (mach[1] - mach[0]), (c.alpha - app.state.alpha) / (alpha[1] - alpha[0]));
      const best = [...app.cfd].sort((a, b) => far(a) - far(b))[0];
      if (best) app.set(best);
    });
  }

  /** One row per Mach number, one column per angle. Two groups hold a second test near zero. */
  presets() {
    const { app } = this, poor = app.report.doubtful_region;
    if (!app.tests.length) { $('presets').append(h('p.empty', `The tunnel tests could not be loaded: ${app.lost.tunnel ?? 'tunnel.csv holds none'}`)); return; }
    for (const g of groupTests(app.tests)) {
      const row = h('div', h('h4', `Mach ${g.mach.toFixed(2)}`));
      let zeros = 0;
      for (const t of g.tests) {
        const column = Math.round(t.alpha) === 0 ? 1 + zeros++ : 2 + Math.round(t.alpha);
        t.button = h('button', { type: 'button', title: `Test ${t.test}: Mach ${t.mach}, α ${t.alpha}°`, 'aria-label': `Test ${t.test}: Mach ${t.mach}, angle of attack ${t.alpha} degrees`, style: `grid-column:${column}` }, t.alpha.toFixed(2));
        t.button.addEventListener('click', () => app.set(t));
        t.button.classList.toggle('poor', Boolean(poor?.polygon) && insidePolygon(poor.polygon, t.mach, t.alpha));
        row.append(t.button);
      }
      $('presets').append(row);
    }
    if (poor?.polygon) $('presets').append(h('p.note', `Hatched: ${poor.label}. ${poor.reason ?? ''}`));
  }

  buildMap() {
    const { app } = this, name = (t) => (t.test ? `Tunnel test ${t.test}` : t.file ? `Flow layers, ${t.label ?? t.id}`
      : `${t.id}, ${{ train: 'training run', test: 'held-out run', tunnel: 'run at a tunnel condition' }[t.split] ?? t.split}, ${t.status ? String(t.status).replaceAll('_', ' ') : 'status not given'}${t.accepted && t.status !== 'converged' ? `, accepted by ${t.accepted}` : ''}`);
    if (!app.cases.length) this.mapHint = `The list of runs could not be loaded: ${app.lost.cases ?? 'cases.csv holds none'}`;
    $('map-read').textContent = this.mapHint;
    this.map = new ConditionMap($('map'), {
      runs: app.cases, tests: app.tests, flows: app.flows, envelope: app.envelope, region: app.report.doubtful_region?.polygon ?? null, range: CONFIG.range,
      onPick: (mach, alpha) => app.set({ mach, alpha }),
      onPoint: (list) => { $('map-read').textContent = list.map(name).join('; ') || this.mapHint; },
    });
    this.mapKeys();
  }

  /** The list of flow cases has arrived, or there is none. */
  flows() { this.map.set({ flows: this.app.flows }); this.mapKeys(); }

  mapKeys() {
    const { app } = this;
    const key = (shape, text) => { const g = s('svg', { viewBox: '0 0 14 14', class: 'swatch', 'aria-hidden': 'true' }); g.append(shape); return h('span', g, text); };
    const box = (attributes) => s('rect', { x: 1, y: 1, width: 12, height: 12, ...attributes });
    $('map-keys').replaceChildren(...[
      app.tests.length && key(s('circle', { class: 'tap', cx: 7, cy: 7, r: 4 }), 'tunnel test'),
      app.cases.some((c) => c.split === 'train') && key(s('circle', { class: 'run-train', cx: 7, cy: 7, r: 3.4 }), 'training run'),
      app.cases.some((c) => c.split === 'test') && key(s('rect', { class: 'run-test', x: 3.5, y: 3.5, width: 7, height: 7 }), 'held-out run'),
      app.flows.length && key(s('circle', { class: 'run-flow', cx: 7, cy: 7, r: 6 }), 'flow layers'),
      app.cases.some(doubtful) && key(s('path', { class: 'suspect', d: 'M2 2l10 10M12 2L2 12' }), 'run not converged'),
      key(box({ class: 'envelope' }), 'training range'), key(box({ fill: 'url(#map-outside)', class: 'field' }), 'extrapolation'),
      app.report.doubtful_region?.polygon && key(box({ fill: 'url(#map-doubtful)', class: 'field' }), app.report.doubtful_region.label),
    ].filter(Boolean));
  }

  buildPlots() {
    const { app, axis } = this, { stations } = app.mesh;
    this.focus = new CpPlot($('focus'), { size: 'large', axis, onHover: (q) => this.read(q) });
    this.strip = new DifferenceStrip($('strip'), { limit: CONFIG.limits.diff[1] });
    this.small = stations.map((st, i) => {
      const svg = s('svg', { 'aria-hidden': 'true' });
      const button = h('button', { type: 'button', 'aria-pressed': 'false', 'aria-label': `Enlarge station ${i + 1}, eta ${st.eta.toFixed(2)}` }, h('span', `η ${st.eta.toFixed(2)}`), svg);
      button.addEventListener('click', () => app.select(i));
      $('smalls').append(button);
      return { button, plot: new CpPlot(svg, { size: 'small', axis }) };
    });
    const guide = s('svg', { role: 'img', 'aria-label': 'The wing from above with the seven stations; the enlarged one is stressed', class: 'plan' });
    $('smalls').append(h('div.guide', guide));
    this.plan = planform(guide, { stations, marked: app.state.station, pick: (i) => app.select(i) });
    $('station-table').addEventListener('toggle', () => this.table());
    this.held = app.band.level ? held(app.report, app.band.level) : '';
    const info = app.model.info;
    if (info?.dataset) {
      $('curve-source').hidden = false;
      $('curve-source').lastElementChild.replaceChildren(h('span', `Surrogate: ${info.kind}, ${info.n_train} runs, data: ${info.dataset}.${meshNote(app.report.page_mesh)}`));
    }
    this.select(app.state.station);
  }

  /** The stored CFD fields have arrived, or there are none. */
  stored() {
    $('nearest').hidden = !this.app.cfd.length;
    if (this.app.lost.cfd) $('strip-block').after(h('p.empty', `The stored CFD runs could not be loaded, so no plot shows a CFD curve: ${this.app.lost.cfd}`));
  }

  select(i) {
    this.small.forEach((q, k) => q.button.setAttribute('aria-pressed', String(k === i)));
    this.plan.set({ marked: i });
    const st = this.app.mesh.stations[i];
    $('focus-title').textContent = `Station ${i + 1}, η ${st.eta.toFixed(2)}`;
    $('focus-read').replaceChildren(READ_HINT);
  }

  update(last) {
    const { app } = this, { p, star, run, test, status, mach, alpha } = last, outside = status === 'outside', invalid = status === 'invalid';
    const rules = app.report.rules ?? {}, [m0, m1] = rules.tunnel_accuracy_mach ?? [0.83, 0.85], accuracy = rules.tunnel_cp_accuracy ?? 0.02;
    // The source states its accuracy near Mach 0.84 only, so no bar is drawn elsewhere.
    const bar = mach >= m0 && mach <= m1 ? accuracy : 0;
    app.mesh.stations.forEach((st, i) => {
      const data = { star, bandSd: app.band.k, bar, outside, taps: test?.sections[i] ?? null };
      for (const side of ['upper', 'lower']) data[side] = { x: st[side].x, mean: invalid ? null : st[side].mean, sd: st[side].sd, cfd: run ? st[side].cfd : null };
      this.small[i].plot.update(data);
      if (i === app.state.station) { this.data = data; this.focus.update(data); this.strip.update(data); }
    });
    $('strip-block').hidden = !run;
    if (run) $('strip-title').replaceChildren(h('span', `Surrogate minus CFD, scale ± ${CONFIG.limits.diff[1]}. ${app.seen(run)}`));
    this.map.move(mach, alpha, p.inside);
    for (const t of app.tests) t.button?.setAttribute('aria-pressed', String(t === test));
    $('sections-flag').hidden = $('loads-flag').hidden = !outside;
    $('condition-line').replaceChildren(h('span', `Mach ${fix(mach, 4)}, α ${fix(alpha, 2)}°`, invalid ? ', model error' : '', ': ',
      ['surrogate', run && 'CFD run', test && `tunnel test ${test.test}`].filter(Boolean).join(', '), run || test ? '' : app.lost.cfd || app.lost.tunnel ? ' only' : ' only; no pressures of a run or a test are stored here',
      status === 'doubtful' ? `. ${app.report.doubtful_region.label?.replace(/^./, (c) => c.toUpperCase()) ?? 'Steady RANS doubtful here'}` : ''));
    this.keys(last);
    this.loads(last);
    if ($('station-table').open) this.table();
    if (!$('focus-read').dataset.live) $('focus-read').replaceChildren(READ_HINT);
    $('band-note').replaceChildren(h('span', `Shaded: ${app.band.name} of the surrogate’s error against CFD. ${this.held} It contains no grid, turbulence-model or tunnel error.`,
      test ? bar ? ` The tunnel states ± ${accuracy} in Cp, which is smaller than the symbols.` : ' The tunnel states its accuracy at Mach 0.84 only.' : ''));
  }

  /** Only what is drawn is in the key. */
  keys({ run, test, status }) {
    const what = ['surrogate', run && 'cfd', test && 'tunnel', test?.sections.some((q) => q.some((t) => t.suspect)) && 'suspect', 'star'].filter(Boolean).join();
    const id = `${what}${status}`;
    if (id === this.keyed) return;
    this.keyed = id;
    $('plot-keys').replaceChildren(...markKey(what.split(','), status === 'outside'));
  }

  loads({ p, status }) {
    const outside = status === 'outside', invalid = status === 'invalid';
    $('loads-block').classList.toggle('outside', outside);
    $('loads').replaceChildren(...[['CL', 'lift', 4], ['CD', 'drag', 4], ['CMy', 'pitch', 4]].map(([k, name, digits]) => {
      const q = invalid ? null : p.loads?.[k], ok = Number.isFinite(q?.mean);
      const two = (v) => { const d = Math.max(0, 1 - Math.floor(Math.log10(Math.abs(v) || 1))); return fix(v, Math.min(5, d)); }; // two significant figures outside the training range
      return h('tr', h('th', { scope: 'row' }, k, h('span.note', ` ${name}`)), h('td.n', ok ? (outside ? `about ${two(q.mean)}` : fix(q.mean, digits)) : invalid ? 'invalid' : 'pending'),
        h('td.n', ok && Number.isFinite(q.sd) ? outside ? 'not calibrated' : Math.max(CONFIG.loadSd * q.sd, this.least[k]).toFixed(digits) : 'not given'));
    }));
  }

  read(q) {
    const out = $('focus-read'), { last, mesh, state } = this.app, st = mesh.stations[state.station];
    if (!q || !last || last.status === 'invalid') { delete out.dataset.live; out.replaceChildren(READ_HINT); return; }
    out.dataset.live = '1';
    const outside = last.status === 'outside'; // there the band is not calibrated, so no number is given for it
    const at = (side) => {
      const c = st[side], v = `${side} ${fix(interpolate(c.x, c.mean, q.x), 3)}${outside ? '' : ` ± ${(this.app.band.k * interpolate(c.x, c.sd, q.x)).toFixed(3)}`}`;
      return last.run ? `${v}, CFD ${fix(interpolate(c.x, c.cfd, q.x), 3)}` : v;
    };
    const near = q.tap ? `; tunnel ${q.tap.upper ? 'upper' : 'lower'} ${fix(q.tap.cp, 3)}${q.tap.flag ? ` (${String(q.tap.flag).replaceAll('_', ' ')})` : ''}` : '';
    out.replaceChildren(h('span', `x/c ${q.x.toFixed(3)}, Cp: ${at('upper')}; ${at('lower')}${outside ? '; band not calibrated' : ''}${near}`));
  }

  table() {
    if (!$('station-table').open || !this.app.last) return;
    const { last, mesh, state } = this.app, st = mesh.stations[state.station], { run, test } = last, outside = last.status === 'outside', box = $('station-table').lastElementChild;
    const make = (caption, head, rows) => h('table', h('caption', caption), h('thead', h('tr', head.map((c, i) => h(i ? 'th.n' : 'th', { scope: 'col' }, c)))), h('tbody', rows.map((r) => h('tr', r.map((c, i) => h(i ? 'td.n' : 'td', c))))));
    const rows = ['upper', 'lower'].flatMap((side) => Array.from(st[side].x, (x, k) => [side, x.toFixed(3),
      ...(last.status === 'invalid' ? ['invalid', 'invalid'] : [fix(st[side].mean[k], 3), ...(outside ? [] : [(this.app.band.k * st[side].sd[k]).toFixed(3)])]), ...(run ? [fix(st[side].cfd[k], 3)] : [])]));
    box.replaceChildren(...[
      test && make(`Tunnel test ${test.test}, η ${st.eta.toFixed(2)}`, ['Surface', 'x/c', 'Cp', 'Flag'], test.sections[state.station].map((t) => [t.upper ? 'upper' : 'lower', t.x.toFixed(3), fix(t.cp, 3), missing(t.flag) ? '' : String(t.flag).replaceAll('_', ' ')])),
      make(`Surrogate${run ? ' and CFD' : ''}, η ${st.eta.toFixed(2)}${outside ? ': extrapolation, band not calibrated' : ''}`, ['Surface', 'x/c', 'Cp', ...(outside ? [] : [`±, ${this.app.band.name}`]), ...(run ? ['CFD'] : [])], rows)].filter(Boolean));
  }
}
