// Validation: the simulation against the wind tunnel, against fixed targets, finer grids, NASA's codes and a second solver.
import { h, s, fix, show, missing, pending, verdict, tooltip, sourceLine } from '../dom.js';
import { cpStar, interpolate } from '../physics.js';
import { gradient, table } from '../colormaps.js';
import { CpPlot, markKey, shockRegion } from '../cpplot.js';
import { testPair, steepestRise } from '../pair.js';
import { chart } from '../chart.js';
import { planform } from '../planform.js';
import { groupTests, rootChord } from '../data.js';
import { sentence, standing, panel, tabs, block, fold, tuck, byWidth, grid, sharedSource } from './common.js';

const ANCHOR = '2308', DOT_LIMIT = 0.2; // the test that carries the targets; Cp difference at the ends of the dot colours
const signed = (v, n) => `${v > 0 ? '+' : ''}${fix(v, n)}`;

export function validation(app, r) {
  panel('validation', 'Validation', ['How far the simulation is from the wind tunnel, from NASA’s codes, from a second solver and from its own answer on finer grids.', r.targets_note],
    ...tabs('validation', 'Parts of the validation', [
      ['tunnel', 'Wind tunnel', null, seven(app, r), sideBySide(app, r)],
      ['tests', 'All tests', (r.tests ?? []).length || null, everyTest(app, r)],
      ['edge', 'Trailing edge', null, trailingEdge(r)],
      ['targets', 'Targets', verdicts(r), targets(r)],
      ['grids', 'Grids and solvers', null, gridStudy(r), h('div.pair.wide-left.roomy', secondSolver(r), flatPlate(r))],
      ['weaknesses', 'Weaknesses', (r.experiment_weaknesses ?? []).length || null, block('Known weaknesses of the experiment and of the comparison', h('ul.plain.columns', (r.experiment_weaknesses ?? []).map((t) => h('li', t))))]]));
}

/** For the tab: how many targets are met and missed, so that a missed one is seen before the sheet is open. */
const verdicts = (r) => { const n = (what) => (r.validation_targets ?? []).filter((t) => standing(t) === what).length; return n('met') + n('missed') ? `${n('met')} met, ${n('missed')} missed` : null; };

// --- the main figure -----------------------------------------------------------------------------------------------------------------

function seven(app, r) {
  const sections = r.anchor_sections ?? [], have = sections.filter((q) => q.upper_cp && q.lower_cp && Number.isFinite(q.rms));
  const worst = have.length ? have.reduce((a, b) => (b.rms > a.rms ? b : a)) : null, narrow = matchMedia('(max-width: 700px)'), three = matchMedia('(max-width: 1180px)');
  const titles = (i) => (narrow.matches ? 'xy' : `${i % (three.matches ? 3 : 4) ? '' : 'y'}${i >= (three.matches ? 4 : 3) ? 'x' : ''}`);
  const plots = sections.map((q, i) => {
    const svg = s('svg', { role: 'img', 'aria-label': `Cp against x/c at eta ${q.eta}: CFD and tunnel test ${ANCHOR}` });
    const figure = h('figure', h('figcaption', h('b', 'η ', show(q.eta, 2)), q === worst ? h('span.worst-tag', '  largest RMS of the seven') : '', h('br'), caption(q)), svg);
    return { q, svg, figure };
  });
  const plan = s('svg', { class: 'plan', role: 'img', 'aria-label': 'The wing from above with the seven stations and the difference between CFD and tunnel at the taps of the upper surface' });
  const guide = h('div.guide', h('div', plan, h('p.dot-key', { hidden: true }, h('span', 'CFD minus tunnel at the taps of the upper surface, in Cp'), h('span.dot-ramp', { style: `background-image:${gradient(table('vik'))}` }), h('span.dot-ends', h('span', `≤ ${fix(-DOT_LIMIT, 1)}`), h('span', '0'), h('span', `≥ ${fix(DOT_LIMIT, 1)}`)))));
  const key = h('ul.keys');
  const method = [...(r.method ?? []), !missing(r.uval_note) && { item: 'Uncertainty u_val', value: r.uval_note }].filter(Boolean);
  const out = block(`CFD against the wind tunnel${missing(r.anchor_grid) ? '' : `, grid ${r.anchor_grid}`}`,
    h('p', sentence(r.anchor_condition), have.length ? '' : ' The CFD curves are pending; the tunnel readings are shown alone.'), key,
    h('div.seven', plots.map((p) => p.figure), guide), h('div.pair', apart(r.solution_distance), missing(r.anchor_note) ? null : h('p.note', r.anchor_note)),
    method.length ? fold('Method and reference values', h('dl.facts', method.map((m) => h('div', h('dt', m.item), h('dd', m.value))))) : null);

  // The readings need tunnel.csv only. The shape of the wing adds the plan view.
  let lost = null;
  Promise.all([app.tunnel.catch((e) => { lost = e.message; return []; }), app.shape.catch((e) => { guide.firstChild.replaceChildren(h('p.empty', `The plan view could not be drawn: ${e.message}`)); return null; })]).then(([tests, mesh]) => {
    const test = onCurves(tests.find((t) => t.test === ANCHOR), mesh, r);
    const mach = test?.mach ?? 0.8395, star = cpStar(mach), half = r.rules?.a2_shock_half_width ?? 0.05;
    if (!test) out.insertBefore(h('p.empty', lost ? `The tunnel readings could not be loaded: ${lost}` : `Test ${ANCHOR} is not in tunnel.csv.`), key);
    let low = -1.5;
    for (const q of sections) for (const v of q.upper_cp ?? []) low = Math.min(low, v);
    for (const sec of test?.sections ?? []) for (const t of sec) low = Math.min(low, t.cp);
    const axis = { min: Math.floor(low * 2) / 2, max: 1 }, dots = [], accuracy = r.rules?.tunnel_cp_accuracy ?? 0.02;
    let excluded = false, suspect = false;
    for (const [i, { q, svg }] of plots.entries()) {
      const taps = test?.sections[q.section - 1] ?? null, cut = {};
      for (const side of ['upper', 'lower']) {
        const given = q[`a2_excluded_${side}`];
        cut[side] = given !== undefined ? given : shockRegion((taps ?? []).filter((t) => t.upper === (side === 'upper')), star, half);
        excluded ||= Boolean(cut[side]);
      }
      const curve = (side) => ({ x: q[`${side}_x_c`] ?? [], cfd: q[`${side}_cp`] });
      const data = { star, bandSd: 0, bar: accuracy, taps, excluded: cut, upper: curve('upper'), lower: curve('lower') };
      const at = (side, x) => (data[side].cfd ? interpolate(data[side].x, data[side].cfd, x) : null);
      const plot = new CpPlot(svg, { size: 'medium', axis, titles: titles(i), names: i === 0, onHover: (p) => {
        if (!p) { tooltip(null); return; }
        const { tap } = p, cfd = tap && at(tap.upper ? 'upper' : 'lower', tap.x);
        tooltip(p.event, tap ? [`x/c ${tap.x.toFixed(3)}, ${tap.upper ? 'upper' : 'lower'}${tap.flag ? `, ${String(tap.flag).replaceAll('_', ' ')}` : ''}`, `Tunnel ${fix(tap.cp, 3)}`, cfd === null ? 'CFD pending' : `CFD ${fix(cfd, 3)}, difference ${signed(cfd - tap.cp, 3)}`]
          : data.upper.cfd ? [`x/c ${p.x.toFixed(3)}`, `CFD upper ${fix(at('upper', p.x), 3)}`, `CFD lower ${fix(at('lower', p.x), 3)}`] : [`x/c ${p.x.toFixed(3)}`]);
      } });
      plot.update(data);
      for (const m of [narrow, three]) m.addEventListener('change', () => plot.set({ titles: titles(i) }));
      for (const t of taps ?? []) {
        suspect ||= t.suspect;
        if (t.upper) dots.push({ station: q.section - 1, x: t.x, value: data.upper.cfd ? at('upper', t.x) - t.cp : null });
      }
    }
    key.replaceChildren(...markKey([have.length && 'cfd', test && 'tunnel', suspect && 'suspect', excluded && 'out', 'star'].filter(Boolean)), h('li', h('span.note', `The tunnel states ± ${accuracy} in Cp, smaller than the symbols.`)));
    if (!mesh) return;
    planform(plan, { stations: mesh.stations, marked: worst ? worst.section - 1 : -1, dots, limit: DOT_LIMIT });
    guide.querySelector('.dot-key').hidden = !have.length || !test;
  }).catch((e) => { console.error(e); out.append(h('p.empty', `This figure could not be drawn: ${e.message}`)); });
  return out;
}

/** What the comparison with the tunnel cannot show: how far the codes are apart from each other. */
function apart(d) {
  const to = ([a, b]) => `${fix(a, 3)} to ${fix(b, 3)}`;
  return d ? h('p', `The tunnel hardly tells the codes apart. At the condition of NASA’s runs and over the same taps, NASA’s codes on their finest grids differ from each other by ${to(d.codes)} RMS in Cp; this simulation on ${d.grid} differs from them by ${to(d.own)}. All of them are ${to(d.tunnel)} away from the tunnel.`) : null;
}

/** x/c of the taps refers to the chord of the wing in mesh.json, the CFD curves to that of the simulated wing. This moves the taps of a test onto the curves. */
function onCurves(test, mesh, r) {
  const onto = mesh && r.anchor_root_chord ? rootChord(mesh.stations) / r.anchor_root_chord : 1;
  return test && { ...test, sections: test.sections.map((q) => q.map((t) => ({ ...t, x: t.x * onto }))) };
}

/** The position of a shock is read at the taps, so a difference of zero means no more than that. */
function caption(q) {
  if (!Number.isFinite(q.rms)) return pending('CFD pending');
  return [`RMS Cp difference ${show(q.rms, 3)}`, h('br'), !Number.isFinite(q.shock_error) ? 'no shock in the readings' : Math.abs(q.shock_error) < 5e-4 ? 'shock between the same two taps' : `shock position error ${signed(q.shock_error, 3)} x/c`];
}

// --- one test that comes close beside one that fails -------------------------------------------------------------------------------------

/** The flow at the wall from above, and Cp at one section, for the two tests of `test_pair`. */
function sideBySide(app, r) {
  const pair = testPair(r), index = r.test_pair?.section - 1, eta = r.test_pair?.eta;
  if (!pair.length) return null;
  const share = (c) => (Number.isFinite(c.reversed_percent) ? `${fix(c.reversed_percent, 0)} %` : null);
  const parts = pair.map((c) => {
    const plan = s('svg', { class: 'plan', role: 'img', 'aria-label': `Surface flow lines on the wing from above at ${fix(c.alpha, 2)} degrees${share(c) ? `: on ${share(c)} of the upper surface the flow at the wall runs upstream` : ''}` });
    const plot = s('svg', { role: 'img', 'aria-label': `Cp against x/c at eta ${eta}: CFD and tunnel test ${c.test}` }), where = h('p'), wait = h('span', c.flow ? ' Loading the flow lines.' : ''), show = h('button', { type: 'button', 'data-show': '' }, 'Show on the wing');
    show.addEventListener('click', () => app.compare(c));
    return { c, plan, plot, where, wait, element: h(`article.case${c.fails ? '.fails' : ''}`,
      h('header', h('h4', `${c.angle}: ${c.word}`), h('p', h('b', `RMS error in Cp ${fix(c.rms, 3)}`), ` Test ${c.test}, Mach ${fix(c.mach, 4)}, α ${fix(c.alpha, 2)}°, grid ${c.grid}`), show),
      h('div.views-of', h('figure', plan, h('figcaption', 'Flow at the wall, from above', c.flow_grid && c.flow_grid !== c.grid ? ` (grid ${c.flow_grid})` : '', '.', wait)), h('figure', plot, h('figcaption', where)))) };
  });
  const [calm, poor] = pair, shares = pair.every(share) && poor.fails ? ` The wall shear points upstream on ${share(poor)} of the upper surface, against ${share(calm)} at ${calm.angle}.` : '';
  const out = block('Where it comes close, and where it fails', h('div.pair.cases', parts.map((p) => p.element)),
    h('ul.keys', h('li', h('i.wall-key'), h('span', 'flow line at the wall')), h('li', h('i.wall-key.back'), h('span', 'the same, running upstream')), markKey(['cfd', 'tunnel', 'star'])),
    poor.fails && h('p.long', sentence(r.failure_text), shares, missing(r.failure_cause) ? '' : ` ${sentence(r.failure_cause)}`));
  Promise.all([app.tunnel, app.shape]).then(([tests, mesh]) => {
    const found = parts.map(({ c }) => onCurves(tests.find((t) => t.test === String(c.test)), mesh, r)?.sections[index] ?? []), low = Math.min(-1.5, ...found.flat().map((t) => t.cp), ...pair.flatMap((c) => c.upper_cp));
    for (const [i, { c, plan, plot, where, wait }] of parts.entries()) {
      // The readings say between which two taps the pressure rises most steeply, the curve says where.
      const tunnel = steepestRise(found[i].filter((t) => t.upper && !t.suspect)), cfd = steepestRise(c.upper_x_c.map((x, k) => ({ x, cp: c.upper_cp[k] }))), middle = (q) => (q.x0 + q.x1) / 2;
      new CpPlot(plot, { size: 'medium', axis: { min: Math.floor(low * 2 - 0.7) / 2, max: 1 }, titles: 'xy' }).update({ star: cpStar(c.mach), bandSd: 0, bar: 0, taps: found[i], upper: { x: c.upper_x_c, cfd: c.upper_cp }, lower: { x: c.lower_x_c, cfd: c.lower_cp },
        marks: tunnel && cfd ? [{ x: middle(tunnel), text: 'tunnel' }, { x: middle(cfd), text: 'simulation', low: true }] : [] });
      where.replaceChildren(h('span', `Cp at η ${fix(eta, 2)}. `, tunnel && cfd ? `Steepest pressure rise in the tunnel between ${fix(tunnel.x0, 2)} and ${fix(tunnel.x1, 2)} chord, in the simulation at ${fix(middle(cfd), 2)}.` : ''));
      const picture = planform(plan, { stations: mesh.stations, marked: index, only: true });
      if (c.flow) app.wall?.(c.flow, plan).then((lines) => { picture.set({ lines }); wait.replaceChildren(); }, (e) => { console.error(e); wait.replaceChildren(` The flow lines could not be loaded: ${e.message}`); });
    }
  }).catch((e) => { console.error(e); out.append(h('p.empty', `This figure could not be drawn: ${e.message}`)); });
  return out;
}

// --- targets -------------------------------------------------------------------------------------------------------------------------

function targets(r) {
  const rows = r.validation_targets ?? [], source = sharedSource(rows);
  // On narrow screens the note of a result is folded together with the reason of its limit.
  return h('div.block', h('h3', 'Targets fixed in advance'), byWidth((narrow) => [grid(null, rows, [
    ['', (q) => h('b', q.id)], ['Quantity', (q) => q.what], ['Target', (q) => q.target],
    ['Result', (q) => [h('span.result', show(q.value), ' ', standing(q) === 'pending' ? '' : missing(q.met) ? h('span.note', standing(q)) : verdict(q.met)), narrow || missing(q.note) ? null : h('small', q.note), !source && sourceLine(q.source)]],
    ['Why this limit', (q) => {
      const note = narrow && !missing(q.note), texts = [note && h('small', sentence(q.note)), !missing(q.reason) && h('small', q.reason)].filter(Boolean);
      return texts.length ? tuck(note ? 'About the result and the limit' : 'Why this limit', ...texts) : '';
    }],
  ], { stack: true, source, className: 'targets' })]));
}

// --- all tunnel tests ----------------------------------------------------------------------------------------------------------------

function everyTest(app, r) {
  const rows = r.tests ?? [], done = rows.filter((t) => Number.isFinite(t.rms)), title = `All ${rows.length || ''} tunnel tests`;
  if (!done.length) return block(title, h('p.empty', `Pending: the RMS difference in Cp of every test of the report, by Mach number and angle of attack. ${r.tests_note ?? ''}`));
  const poor = (t) => Boolean(t.marked_in_advance);
  const groups = groupTests(done.map((t) => ({ ...t, alpha: t.alpha_deg })));
  const figure = chart('RMS difference in Cp over all taps, CFD against tunnel', {
    series: groups.map((g, i) => ({ name: `Mach ${g.mach.toFixed(2)}`, short: g.mach.toFixed(2), method: `mach${Math.round((3 * i) / Math.max(1, groups.length - 1))}`, points: g.tests.map((t) => ({ x: t.alpha, y: t.rms, open: poor(t), label: String(t.test) === ANCHOR ? `test ${ANCHOR}` : null, name: `Test ${t.test}, Mach ${fix(t.mach, 4)}` })) })),
    xLabel: 'angle of attack α, degrees', yLabel: 'RMS of Cp difference', x: { fixed: [0, 7, 1] }, y: { zero: true }, digits: [2, 3], endLabels: true,
    alt: `One line per Mach number. ${done.length} of ${rows.length} tests have a run.`,
    note: done.some(poor) ? 'Open marks: tests that the plan had marked, before the runs, as likely to be poor.' : null,
  });
  return block(title, h('p', r.tests_note ?? ''), figure, fold(`Table of the ${rows.length} tests`, grid(null, rows, [
    ['Test', (t) => h('b', t.test)], ['Mach', (t) => show(t.mach, 4), 'n'], ['α, °', (t) => show(t.alpha_deg, 2), 'n'], ['Taps', (t) => show(t.taps), 'n'],
    ['RMS', (t) => show(t.rms, 3), 'n'], ['RMS by the rule of A2', (t) => show(t.rms_excluding, 3), 'n'], ['Bias', (t) => show(t.bias, 3), 'n'], ['MAE', (t) => show(t.mae, 3), 'n'],
    ['Taps within 2 u_val, %', (t) => show(t.f95_percent, 0), 'n'], ['RMS / u_val', (t) => show(t.rms_over_uval, 1), 'n'], ['Area between curves', (t) => show(t.area, 3), 'n'],
    ['Worst section', (t) => show(t.worst_section), 'n'], ['Note', (t) => t.note ?? '']], { note: ruleNote(r) })));
}

/** A measured pressure that falls as well, but stays above that of the free stream up to the last test. */
const later = ({ tests = [], alpha_top: top }) => { const last = tests.at(-1)?.tunnel, most = Math.max(...tests.map((t) => t.tunnel)); return most - last >= 0.05 && last > 0 ? ` The measured pressure falls there too, but later: at ${fix(top, 1)}° the mean Cp is ${fix(last, 2)}, just above the free stream.` : ''; };

/** What the groups of `trailing_edge` say, as sentences; each one only if the numbers show it. */
export function trailingText(groups) {
  const and = (v) => (v.length > 1 ? `${v.slice(0, -1).join(', ')} and ${v.at(-1)}` : v[0]), m = (g) => g.mach.toFixed(2);
  const both = groups.filter((g) => g.early !== null), only = groups.filter((g) => g.onset_simulated !== null && g.onset_tunnel === null), late = both.some((g) => g.early <= 0) || groups.some((g) => g.onset_tunnel !== null && g.onset_simulated === null);
  if (late || !(both.length + only.length)) return '';
  const calm = [...both, ...only].filter((g) => g.apart_before !== null && g.apart_before <= 0.0105).sort((a, b) => a.mach - b.mach);
  return [both.length && `In the simulation this happens at a smaller angle: ${and(both.map((g) => `${fix(g.early, 1)}° earlier than in the tunnel near Mach ${m(g)}`))}.`,
    ...only.map((g) => `Near Mach ${m(g)} it happens at ${fix(g.onset_simulated, 1)}° in the simulation and not in the tunnel up to ${fix(g.alpha_top, 1)}°.${later(g)}`),
    calm.length && `Up to there the two nearly coincide near Mach ${and(calm.map(m))}.`].filter(Boolean).join(' ');
}

function trailingEdge(r) {
  const d = r.trailing_edge, said = d ? trailingText(d.groups) : '';
  if (!said) return null;
  const all = d.groups.flatMap((g) => g.tests.flatMap((t) => [t.tunnel, t.simulated])), y = { fixed: [Math.floor(Math.min(...all) * 5) / 5, Math.ceil(Math.max(...all) * 5) / 5, 0.2] };
  const point = (key, name) => (t) => ({ x: t.alpha_deg, y: t[key], open: key === 'tunnel', name: `Test ${t.test}, ${name}` });
  return block('Where the pressure at the trailing edge breaks down', h('p', `Behind the shock the pressure rises again towards the trailing edge. When separated flow reaches the trailing edge, this recovery is lost. As the sign we take the angle at which the mean pressure there falls below that of the free stream. ${said}`),
    h('div.charts.small', d.groups.map((g) => chart(`Mach ${g.mach.toFixed(2)}`, {
      series: [{ name: 'simulation, G2', method: 'hisa', points: g.tests.map(point('simulated', 'simulation')) }, { name: 'wind tunnel', method: 'other', marker: 'circle', points: g.tests.map(point('tunnel', 'wind tunnel')) }],
      xLabel: 'angle of attack α, degrees', yLabel: 'mean Cp near the trailing edge', x: { fixed: [0, 7, 1] }, y, limit: { y: 0, label: '' }, digits: [2, 2],
      alt: `The simulated pressure ${g.onset_simulated === null ? 'does not fall below that of the free stream' : `falls below that of the free stream at ${fix(g.onset_simulated, 1)} degrees`}, the measured one ${g.onset_tunnel === null ? 'does not' : `at ${fix(g.onset_tunnel, 1)} degrees`}.`,
    }))), h('p.note', `Mean of the upper taps from ${fix(d.from_x_c, 2)} chord on at stations ${d.stations[0]} to ${d.stations.at(-1)}. The line at zero is the pressure of the free stream. ${d.stations_text ? `${d.stations_text} ` : ''}We looked at this after the runs were known.`), d.shear_text ? h('p.note', d.shear_text) : null);
}

function ruleNote(r) {
  const half = r.rules?.a2_shock_half_width ?? 0.05, taps = r.rules?.a2_suspect_taps ?? [];
  return `Rule of A2: taps within ${half} chord of the steepest pressure rise of the readings are left out${taps.length ? `, and the suspect taps ${taps.map((t) => t.tap).join(' and ')} of section ${taps[0].section}` : ''}.`;
}

// --- grids ---------------------------------------------------------------------------------------------------------------------------

function gridStudy(r) {
  const rows = r.grids ?? [], fits = r.convergence ?? [], digits = (c) => (/^CD/.test(c) ? 5 : 4), title = 'Grid convergence';
  const ready = rows.some((g) => Number.isFinite(g.CL));
  if (!ready) return block(title, h('p.empty', `Pending: lift, drag and moment on ${rows.length || 'four'} grids, and the uncertainty that follows from them. ${sentence(r.grid_case)}`));
  const figure = (c, name) => {
    const points = rows.filter((g) => Number.isFinite(g.h) && Number.isFinite(g[c])).map((g) => {
      const u = fits.find((q) => q.coefficient === c && q.grid === g.grid && !Number.isFinite(q.extrapolated))?.u95;
      return { x: g.h, y: g[c], label: g.grid, ...(Number.isFinite(u) ? { lo: g[c] - u, hi: g[c] + u } : {}) };
    });
    const fit = fits.find((q) => q.coefficient === c && Number.isFinite(q.extrapolated)), other = (r.solver_comparison ?? []).find((q) => q.quantity === c && Number.isFinite(q.su2)), at = rows.find((g) => g.grid === other?.grid)?.h;
    return chart(`${name} against cell size`, {
      series: [{ name: 'HiSA', method: 'hisa', points },
        fit && { name: 'HiSA, estimate for zero cell size ± U95', method: 'hisa', line: false, hidden: true, points: [{ x: 0, y: fit.extrapolated, ...(Number.isFinite(fit.u95) ? { lo: fit.extrapolated - fit.u95, hi: fit.extrapolated + fit.u95 } : {}), open: true }] },
        other && Number.isFinite(at) && { name: 'SU2, same grid', method: 'su2', line: false, points: [{ x: at, y: other.su2 }] }].filter(Boolean),
      xLabel: 'h, cell size relative to the finest grid', yLabel: c, band: (r.grid_reference ?? []).find((g) => g.coefficient === c), x: { zero: true }, digits: [3, digits(c)],
      note: fit ? 'Open mark at h = 0: estimate for zero cell size. Whiskers: U95.' : null });
  };
  return block(title, h('p', `${sentence(r.grid_case)} ${(r.validation_targets ?? []).find((t) => t.id === 'V2')?.reason ?? ''}`), h('div.pair', figure('CL', 'Lift'), figure('CD', 'Drag')),
    tuck('Numerical uncertainty', byWidth((narrow) => [uncertainty(fits, digits, narrow)])),
    fold('Coefficients on every grid', grid(null, rows, [
      ['Grid', (g) => h('b', g.grid)], ['Cells', (g) => show(g.cells), 'n'], ['h', (g) => show(g.h, 3), 'n'], ['CL', (g) => show(g.CL, 4), 'n'], ['CD', (g) => show(g.CD, 5), 'n'],
      ['CDp', (g) => show(g.CDp, 5), 'n'], ['CDv', (g) => show(g.CDv, 5), 'n'], ['CMy', (g) => show(g.CMy, 4), 'n'], ['y+ mean', (g) => show(g.y_plus_mean, 2), 'n'], ['y+ largest', (g) => show(g.y_plus_max, 2), 'n']],
    { note: r.loads_reference })));
}

/** One row per coefficient, the grids side by side; what several rows have in common is said once below. */
function uncertainty(fits, digits, narrow) {
  const each = (key) => [...new Set(fits.map((c) => c[key]).filter((v) => !missing(v)))], grids = each('grid'), methods = each('method');
  const rows = each('coefficient').map((name) => { const own = fits.filter((c) => c.coefficient === name); return { name, on: (g) => own.find((c) => c.grid === g) ?? {}, any: (key) => own.map((c) => c[key]).find((v) => !missing(v)) }; });
  const mixed = (name) => new Set(fits.filter((c) => c.coefficient === name).map((c) => c.method)).size > 1, users = (m) => [...new Set(fits.filter((c) => c.method === m).map((c) => (mixed(c.coefficient) ? `${c.coefficient} on ${c.grid}` : c.coefficient)))];
  const notes = grids.map((g) => { const said = [...new Set(fits.filter((c) => c.grid === g).map((c) => c.note))]; return said.length === 1 && !missing(said[0]) ? sentence(`${g}: ${said[0]}`) : ''; });
  return grid(narrow ? null : 'Numerical uncertainty', rows, [ // on phones the fold has this title, and the order may take two lines
    [narrow ? '' : 'Coefficient', (q) => h('b', q.name)], ['Order', (q) => show(q.any('order') ?? ''), narrow ? undefined : 'n'], ['Value at zero cell size', (q) => (missing(q.any('extrapolated')) ? '' : show(q.any('extrapolated'), digits(q.name))), 'n'],
    ...grids.flatMap((g) => { const value = (q) => show(q.on(g).u95, digits(q.name)), percent = (q) => show(q.on(g).u95_percent, 1); return narrow ? [[`U95 on ${g}`, (q) => [value(q), h('small', percent(q), ' %')], 'n']] : [[`U95 on ${g}`, value, 'n'], ['the same, %', percent, 'n']]; })],
  { empty: 'Numerical uncertainty: pending.', values: (q) => grids.flatMap((g) => [q.on(g).u95, q.on(g).extrapolated]), note: [...methods.map((m) => sentence(methods.length > 1 ? `${users(m).join(', ')}: ${m}` : m)), ...notes].filter(Boolean).join(' ') });
}

function secondSolver(r) {
  const body = grid(null, r.solver_comparison, [
    ['Quantity', (q) => q.quantity], ['Grid', (q) => q.grid], ['HiSA', (q) => show(q.hisa), 'n'], ['SU2', (q) => show(q.su2), 'n'], ['Difference', (q) => show(q.difference), 'n'],
    ['U95 of the grid', (q) => (missing(q.u95) ? 'not given' : show(q.u95)), 'n'], ['Target', (q) => q.target, 'n'], ['', (q) => (missing(q.difference) || missing(q.met) ? '' : verdict(q.met))]],
  { empty: 'Pending: lift, drag and shock position of SU2 on the same grid.', values: (q) => [q.hisa, q.su2, q.difference], source: sharedSource(r.solver_comparison) });
  return block('Second solver on the same grid', h('p', 'Code against code: agreement shows that two implementations of the same model give the same answer. It does not validate the model.'), tuck('Values of both solvers', body));
}

function flatPlate(r) {
  return block('Code verification on NASA’s flat plate', tuck('Values on every grid', grid(null, r.flat_plate, [
    ['Grid', (q) => h('span.sym', show(q.grid))], ['Cells', (q) => show(q.cells), 'n'], ['cf at x = 0.97', (q) => show(q.cf), 'n'], ['NASA, finest grid', (q) => show(q.cf_reference), 'n'],
    ['Difference, %', (q) => show(q.difference_percent, 2), 'n'], ['', (q) => (missing(q.met) ? '' : verdict(q.met))]],
  { empty: 'Pending: skin friction on a flat plate against NASA’s codes.', values: (q) => [q.cf] })));
}
