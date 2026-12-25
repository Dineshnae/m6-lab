// Surrogate: how well the fast model reproduces CFD runs it has not seen, where it is weakest, and what its band is worth.
import { CONFIG } from '../config.js';
import { h, s, show, fix, missing, methodOf, swatch } from '../dom.js';
import { cpStar } from '../physics.js';
import { chart } from '../chart.js';
import { coverage } from '../coverage.js';
import { errorMap } from '../condmap.js';
import { CpPlot, DifferenceStrip, markKey } from '../cpplot.js';
import { panel, tabs, block, sentence, byWidth } from './common.js';

const by = (list) => { const m = new Map(); for (const p of list ?? []) m.set(p.model, [...(m.get(p.model) ?? []), p]); return [...m]; };

export function surrogate(app, r) {
  const set = r.learning_curve?.[0]?.split, curve = chart(`Error${missing(set) ? '' : ` on ${set}`} against the number of training runs`, {
    series: by(r.learning_curve).map(([name, list]) => ({ name, points: list.map((p) => ({ x: p.n_train, y: p.field_rmse })) })),
    xLabel: 'training runs', yLabel: 'RMS error in Cp', x: { zero: true }, y: { zero: true }, digits: [0, 4], alt: 'The values for all training runs are in the table of this section.' });
  const bands = coverage(r).map(bandChart), charts = [curve, ...bands].filter(Boolean);
  panel('surrogate', 'Surrogate', ['How well the fast model reproduces CFD runs it has not seen. All errors here are against CFD, not against the tunnel.', r.surrogate_rule],
    ...tabs('surrogate', 'Parts of the tests of the surrogate', [
      ['models', 'Models and weak places', null, h((r.surrogate_tests ?? []).some((t) => t.hidden_runs && t.tunnel_runs) ? 'div.pair.roomy' : 'div.pair', block('Models compared', models(r)), mapOfErrors(app, r)), weakSpot(r.surrogate_weak_spot, r.surrogate_area)],
      ['band', 'Learning curve and band', null, charts.length ? h(charts.length === 3 ? 'div.charts.one-two' : 'div.charts', charts) : block('Learning curve and band', h('p.empty', 'Pending: error against the number of training runs, and the share of the wing inside the band.'))],
      ['worst', 'Worst case', null, worst(app, r.worst_case ?? {})]]));
}

/** One row per model: cross-validation over the training runs, and the sets that played no part in training or in the choice of the model. On narrow screens the two numbers of a set share a cell. */
function models(r) {
  const list = r.surrogate_models ?? [], tests = r.surrogate_tests ?? [], runs = (k) => tests.find((t) => Number.isFinite(t[`${k}_runs`]))?.[`${k}_runs`], of = (m) => tests.find((t) => t.model === m.model) ?? {}, weak = r.surrogate_weak_spot;
  const groups = [[r.surrogate_split ?? 'Cross-validation', (m) => [m.field_rmse, m.shock_error]],
    ...[['hidden', 'runs kept aside'], ['tunnel', 'tunnel conditions']].filter(([k]) => runs(k)).map(([k, name]) => [`${runs(k)} ${name}`, (m) => [of(m)[`${k}_rmse`], of(m)[`${k}_shock_error`]]])];
  if (!list.some((m) => groups.some(([, f]) => f(m).some(Number.isFinite)))) return h('p.empty', `Pending: ${list.map((m) => m.model).join(', ') || 'the models'}, compared on runs that were left out.`);
  const out = weak?.left_out ? ` Of ${weak.planned} runs planned to be kept aside, ${weak.left_out} are left out: they did not settle within the limits that hold for every run.` : '';
  const cells = (narrow, [rms, shock]) => (narrow ? h('td.n', show(rms, 4), h('small', show(shock, 3))) : [h('td.n', show(rms, 4)), h('td.n', show(shock, 3))]);
  const heads = [h('tr', h('th', { scope: 'col', rowspan: 2 }, 'Model'), groups.map(([name]) => h('th.group', { scope: 'colgroup', colspan: 2 }, name))), h('tr', groups.map(() => [h('th.n', { scope: 'col' }, 'RMS error in Cp'), h('th.n', { scope: 'col' }, 'Shock,', h('br'), 'x/c')]))];
  return byWidth((narrow) => [h('div.scroll', h('table.models',
    h('thead', narrow ? h('tr', h('th', { scope: 'col' }, 'Model'), groups.map(([name]) => h('th.n', { scope: 'col' }, name))) : heads),
    h('tbody', list.map((m) => h(m.role === 'shipped' ? 'tr.shipped' : 'tr', h('th', { scope: 'row' }, swatch(methodOf(m.model)), m.model, m.role ? h('small', m.role) : ''), groups.map(([, f]) => cells(narrow, f(m)))))))),
  h('p.note', `${narrow ? 'Upper number: RMS error in Cp. Lower number: mean error of the shock position, x/c.' : 'Shock: mean error of its position.'}${groups.length > 1 ? ` The ${groups.length > 2 ? 'last two sets were' : 'runs kept aside were'} opened once, after the choice of the model.${out}` : ''}`)]);
}

/** Where the model is weakest, each place with the error elsewhere. Numbers from surrogate/m6/page_data.py, those of `area` from the two tables that app/dev/surrogate_to_report.mjs reads. */
export function weakSpot(w, area) {
  const { high_mach: fast, hidden: aside } = w ?? {}, ok = Number.isFinite, say = [];
  if (ok(area?.rank)) say.push(['Separated flow', 'whole wing', `the error follows the area on which the simulated flow runs backwards, rank correlation ${fix(area.rank, 2)}${ok(area.condition_rank) ? `; Mach number and angle of attack together order the runs just as well (${fix(area.condition_rank, 2)}), so this is a relation, not a proof of the cause` : ''}. ${fix(area.shock.rmse, 3)} in the ${area.shock.n} runs that separate behind the shock, ${fix(area.nose.rmse, 3)} in the ${area.nose.n} behind the nose, ${fix(area.rest.rmse, 3)} in the other ${area.rest.n}`]);
  if (ok(fast?.rmse)) say.push(['High Mach number', 'whole wing', `${fix(fast.rmse, 3)} in the ${fast.n} runs from Mach ${fast.from} on, ${fix(fast.rest_rmse, 3)} in the other ${fast.rest_n}`]);
  if (ok(w?.nose_sep)) say.push(['Separated flow behind the nose', w.place, `${fix(w.nose_sep, 3)} in the ${w.separated} runs that have it, all from ${fix(w.from_deg, 1)}° up, ${fix(w.nose_rest, 3)} in the others`]);
  if (ok(aside?.nose) && ok(aside.nose_cv) && aside.nose > aside.nose_cv) say.push(['Nose', 'in front of 10 % chord, inside the training range', `${fix(aside.nose, 3)} in the runs kept aside, ${fix(aside.nose_cv, 3)} in cross-validation`]);
  return say.length ? h('div.block', h('h3', 'Where it is weakest'), h('ul.plain.columns', say.map(([name, place, text]) => h('li', h('b', name), `${missing(place) ? '' : ` (${place})`}: ${text}.`)))) : null;
}

/** The map of Mach number and angle once more, every training run with the error of a surrogate that was fitted without it. */
function mapOfErrors(app, r) {
  const area = r.surrogate_area, ringed = area?.runs.length;
  const svg = s('svg', { class: 'errors', role: 'img', 'aria-label': `Map of Mach number against angle of attack. Every training run has the size and colour of its error in cross-validation.${area ? ` ${ringed} runs have a ring: their simulated flow separates on the outer wing.` : ''}` });
  const ramp = h('div.error-ramp'), key = area && h('ul.keys.apart-key', h('li', h('i.ring-key'), h('span', 'ring: in the simulation the flow separates on the outer wing'))), out = h('figure.chart', h('figcaption', 'RMS error in Cp of each training run, predicted without it'), svg, ramp, key, h('p.note', 'A click on a run shows it on the wing.'));
  app.ready.then(() => {
    const runs = app.cases.filter((c) => c.split === 'train' && Number.isFinite(c.error));
    if (!runs.length) { out.replaceChildren(h('p.empty', app.lost?.cases ? `The list of runs could not be loaded: ${app.lost.cases}` : 'Pending: the error of each training run in cross-validation.')); return; }
    const limit = errorMap(svg, { runs, envelope: app.envelope, range: CONFIG.range, from: r.surrogate_weak_spot?.high_mach?.from ?? null, apart: area?.runs, onPick: app.visit });
    ramp.replaceChildren(h('i'), h('span', '0'), h('span', fix(limit / 2, 2)), h('span', fix(limit, 2)));
  }).catch((e) => out.replaceChildren(h('p.empty', `This map needs the model and the list of runs: ${e.message}`)));
  return out;
}

/** Stated against measured share of the wing area, on one set that the model had never seen. */
function bandChart(q) {
  const line = (name, key, method, marker) => ({ name, method, marker, points: q.rows.filter((w) => w[key] !== null).map((w) => ({ x: w.level, y: w[key] })) });
  return chart(`Share of the wing inside the band: ${q.name}`, {
    series: [line('whole wing', 'area', 'mach3', 'circle'), line('steepest 5 % of the surface', 'steep', 'mach1', 'square'), line('within 0.05 chord of a shock', 'shock', 'other', 'diamond')],
    xLabel: 'stated share, %', yLabel: 'measured share, %', x: { fixed: [60, 100, 10] }, y: { fixed: [0, 100, 20] }, diagonal: 'as stated', digits: [0, 0],
    alt: q.rows.map((w) => `Stated ${w.level.toFixed(0)} %: whole wing ${w.area.toFixed(0)} %${w.shock === null ? '' : `, near shocks ${w.shock.toFixed(0)} %`}.`).join(' ') });
}

function worst(app, w) {
  const title = 'The worst case in cross-validation';
  if (!w.upper_cfd || !Number.isFinite(w.mach)) return block(title, h('p.empty', 'Pending: the case with the largest error, with its curves and the reason.'));
  const svg = s('svg', { role: 'img', 'aria-label': `Cp of the worst case at eta ${w.eta}, surrogate and CFD` }), strip = s('svg', { class: 'strip', role: 'img', 'aria-label': 'Surrogate minus CFD for the same section' }), note = h('p.note');
  const low = Math.min(CONFIG.cpAxis.min, ...w.upper_cfd, ...w.upper_surrogate), side = (k) => ({ x: w[`${k}_x_c`], cfd: w[`${k}_cfd`], mean: w[`${k}_surrogate`], sd: w[`${k}_sd`] });
  const plot = new CpPlot(svg, { size: 'large', axis: { min: Math.floor(low * 2) / 2, max: CONFIG.cpAxis.max } }), difference = new DifferenceStrip(strip, { limit: CONFIG.limits.diff[1] });
  const draw = () => {
    const data = { star: cpStar(w.mach), bandSd: app.band?.k ?? 0, taps: null, upper: side('upper'), lower: side('lower') };
    plot.update(data); difference.update(data);
    note.replaceChildren(h('span', `Below: surrogate minus CFD, scale ± ${CONFIG.limits.diff[1]}; arrowheads mark what goes beyond it.${app.band ? ` Shaded: ${app.band.name}.` : ''}`));
  };
  draw();
  app.ready.then(draw, () => {}); // the width of the band is in the file of the model
  return h('div.pair.wide-left', h('div.block.worst', h('h3', title), svg, strip, h('ul.keys', markKey(['surrogate', 'cfd', 'star'])), note),
    h('div.block', h('h4', `Mach ${show(w.mach)}, α ${show(w.alpha_deg)}°, section at η ${fix(w.eta, 2)}`), h('p', `RMS error over the whole wing: ${missing(w.rmse) ? 'pending' : fix(w.rmse, 3)} in Cp.`), h('p', sentence(w.explanation))));
}
