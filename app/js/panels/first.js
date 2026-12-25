// First screen: the claim, the lines under it, four result tiles, author, what is on offer; the yellow bar; the navigation state; the footer.
import { CONFIG } from '../config.js';
import { h, fix, show, missing, pending, link, verdict } from '../dom.js';
import { failing } from '../pair.js';
import { standing, open as openSheet } from './common.js';

const $ = (id) => document.getElementById(id);
const target = (r, id) => (r.validation_targets ?? []).find((t) => t.id === id);
const anchorTest = (r) => (r.tests ?? []).find((q) => String(q.test) === '2308') ?? {};
const range = (v, n) => { const [a, b] = [Math.min(...v), Math.max(...v)].map((q) => fix(q, n)); return a === b ? a : `${a} to ${b}`; };

/** Errors of other codes at the same taps (anchor_context): on their finest grids, and on grids of about the size used here. */
function others(r) {
  const all = (r.anchor_context ?? []).filter((c) => Number.isFinite(c.rms) && c.group), pick = (fine) => all.filter((c) => /finest grid/i.test(c.label) === fine).map((c) => c.rms);
  return { all: all.map((c) => c.rms), fine: pick(true), same: pick(false), codes: `${[...new Set(all.map((c) => c.group))].join(' and ')}’s codes` };
}

function besideOthers(r, value) {
  const { all, fine, codes } = others(r);
  if (!all.length) return null;
  if (fine.length && value <= Math.max(...fine)) return value < Math.min(...fine) ? `comes closer to the wind tunnel than ${codes} on their finest grids` : `comes as close to the wind tunnel as ${codes} on their finest grids`;
  return value > Math.max(...all) ? `stays farther from the wind tunnel than ${codes}` : `is no farther from the wind tunnel than ${codes}`;
}

/** One sentence: at which condition, compared with what, with what result. Built from target A1, the row of its test and other codes' errors.
 *  Beside other codes it holds no error and no verdict: measured() gives both in the line under it. */
export function claim(r) {
  if (!missing(r.claim)) return r.claim;
  const a1 = target(r, 'A1') ?? {}, t = anchorTest(r), limit = a1.target?.match(/\d\.\d+/)?.[0], known = Number.isFinite(t.mach);
  const at = known ? ` at Mach ${fix(t.mach, 4)}, α ${fix(t.alpha_deg, 2)}°` : '', fixed = limit ? `the limit of ${limit} fixed before the first comparison` : '';
  if (typeof a1.value !== 'number') return `Steady RANS of the ONERA M6 wing, compared with the wind tunnel at ${Number.isFinite(t.taps) ? `${t.taps} pressure taps` : 'every pressure tap'}${limit ? `, against a limit fixed before the first comparison: ${limit} RMS in Cp` : ''}.`;
  const beside = a1.met === false && fixed ? besideOthers(r, a1.value) : null;
  if (beside) return `${known ? `At Mach ${fix(t.mach, 2)} and ${Math.round(t.alpha_deg)}°` : 'On the ONERA M6 wing'}, this simulation ${beside}.`;
  return a1.met === false ? `Steady RANS differs from the wind-tunnel pressures on the ONERA M6 wing${at} by ${show(a1.value)} RMS in Cp, above ${fixed}.`
    : `Steady RANS matches the wind-tunnel pressures on the ONERA M6 wing${at} to ${show(a1.value)} RMS in Cp${a1.met ? `, inside ${fixed}` : ''}.`;
}

/** The line under the claim: the error in numbers, the other codes, and the limit. A missed limit is always said here. */
export function measured(r = {}) {
  const a1 = target(r, 'A1') ?? {}, limit = a1.target?.match(/\d\.\d+/)?.[0];
  if (typeof a1.value !== 'number' || !limit || a1.met !== false) return '';
  const { fine, codes } = others(r), { taps } = anchorTest(r), all = fine.length > 0 && fine.every((v) => v > +limit);
  return `RMS error in Cp over ${Number.isFinite(taps) ? `the ${taps}` : 'all'} pressure taps of the ONERA M6 wing: ${fix(a1.value, 3)}${fine.length ? `; ${codes} reach ${range(fine, 3)}` : ''}. ${all ? 'All miss' : 'It misses'} the limit of ${limit} that was fixed beforehand.`;
}

/** Where it fails, in one sentence: the tests of failing() with their errors. */
export function failed(r = {}) {
  const list = failing(r), and = (v) => (v.length > 1 ? `${v.slice(0, -1).join(', ')} and ${v.at(-1)}` : v[0]);
  return list.length ? `At the same Mach number the simulation fails at ${and(list.map((t) => `${Math.round(t.alpha_deg)}°`))}: ${and(list.map((t) => fix(t.rms, 2)))}.` : '';
}

/** How many of the targets are met. Said on the first screen, so that nobody has to look for the missed ones. */
export function tally(r) {
  const all = r.validation_targets ?? [], n = (what) => all.filter((t) => standing(t) === what).length, is = (k) => (k === 1 ? 'is' : 'are');
  const [yes, no, part, none, open] = ['met', 'missed', 'partly evaluated', 'no pass mark', 'pending'].map(n);
  if (!yes && !no) return '';
  return `Of ${all.length} targets fixed before the runs that they judge, ${yes} ${is(yes)} met and ${no} ${is(no)} missed${part ? `; ${part} ${is(part)} partly evaluated` : ''}${none ? `; ${none} ${none === 1 ? 'has' : 'have'} no pass mark` : ''}${open ? `; ${open} ${is(open)} still open` : ''}.`;
}

/** A tile with a limit of its own, such as "≤ 3 %", is judged by that limit. */
const under = ({ value, target: text }) => { const limit = text.match(/^≤ (\d+(?:\.\d+)?)/); return limit && typeof value === 'number' ? value <= +limit[1] : null; };

/** Who solved what. As long as every model has one trial, that is said. */
function trials(r) {
  const runs = (r.benchmark_results ?? []).filter((b) => b.trials > 0 && Number.isFinite(b.passes)), of = (list) => ['passes', 'trials'].map((k) => list.reduce((a, b) => a + b[k], 0));
  if (!runs.length) return null;
  const title = (id) => (r.benchmark_tasks ?? []).find((t) => t.id === id)?.title ?? id, ids = [...new Set(runs.map((b) => b.task))], [passes, all] = of(runs);
  const once = runs.every((b) => b.trials === 1), text = title(ids[0]), models = new Set(runs.map((b) => b.model)).size, before = runs.reduce((a, b) => a + (b.passes_first_limits ?? b.passes), 0);
  return { value: `${passes} of ${all}`, context: ids.length === 1 && once && passes === all ? `Each of ${models} models solved the ${text[0].toLowerCase()}${text.slice(1)} in its only trial`
    : `${ids.map((id) => `${title(id)}: ${of(runs.filter((b) => b.task === id)).join(' of ')}`).join('. ')}${once ? '. One trial per model and task' : ''}${before === passes ? '' : `. With the first limits, before they were corrected: ${before} of ${all}`}` };
}

/** How many of the wrong answers with a known verdict do not pass, and by what they are stopped. */
export function stopped(r) {
  const all = (r.benchmark_controls ?? []).filter((q) => (q.kind === 'wrong' || q.kind === 'shortcut') && typeof q.solved === 'boolean'), out = all.filter((q) => !q.solved), check = out.filter((q) => q.reward >= 0.9995).length, open = all.length - out.length;
  const reader = out.filter((q) => /check asks for a reader/.test(q.note ?? '')).length; // the check only raises the question, a reader answers it
  if (!all.length) return null;
  return { value: `${out.length} of ${all.length}`, context: `${out.length - check} by the graders${check ? `, ${check} by a check that the simulations were really run${reader ? `, ${reader === 1 ? 'one' : reader} of them with a reader` : ''}` : ''}. ${open === 1 ? 'The other 1 passes; it is listed with the reason' : open ? `The other ${open} pass; they are listed with the reason` : 'None passes'}` };
}

/** A link to one sheet of a section. */
function sheetLink(id, key, ...text) { const a = h('a', { href: `#${id}-${key}` }, ...text); a.addEventListener('click', () => openSheet(id, key)); return a; }

/** The numbers a tile shows. What the file does not say is looked up in the tables of the same file. */
export function tile(r, q) {
  const t = target(r, q.target_id ?? { cp_rms_2308: 'A1', u95_cl_sweep: 'V7' }[q.id]), out = { label: q.label, value: q.value ?? (typeof t?.value === 'number' ? t.value : null), unit: q.unit, target: q.target ?? t?.target, met: q.met ?? (q.target ? under(q) : t?.met), context: q.context, source: q.source, link: q.link };
  if (q.id === 'cp_rms_2308' && missing(out.context)) {
    const { all, fine, same, codes } = others(r);
    if (all.length) out.context = same.length ? `${codes} on ${fine.length ? 'grids of this size' : 'the same taps'}: ${range(same, 3)}` : `${codes} on their finest grids: ${range(fine, 3)}`; // the other range stands in the line under the claim
  }
  if (q.id === 'surrogate_rmse' && missing(out.context)) {
    const control = (r.surrogate_models ?? []).filter((m) => m.role === 'control' && Number.isFinite(m.field_rmse)).sort((a, b) => a.field_rmse - b.field_rmse)[0];
    if (control) out.context = `${control.model}, the best control: ${show(control.field_rmse)}`;
  }
  const trained = q.id === 'surrogate_rmse' && !missing(out.value) ? Math.max(0, ...(r.learning_curve ?? []).map((c) => c.n_train ?? 0)) : 0; // the last point of the learning curve has all runs
  if (trained) out.context = `Trained on ${trained} runs${coarser(r) ? ' on a coarser grid' : ''}. ${out.context ?? ''}`.trim();
  if (q.id === 'agents' && missing(out.value)) { const all = trials(r); if (all) { out.value = all.value; out.context ??= all.context; } }
  if (q.id === 'stopped' && missing(out.value)) { const all = stopped(r); if (all) { out.value = all.value; out.context ??= all.context; } }
  out.sheet = { agents: 'models', stopped: 'gaps', surrogate_rmse: 'models' }[q.id];
  return out;
}

export function firstScreen(app, r, error) {
  if (!r) {
    $('tiles').replaceChildren(h('p.empty', `The results file could not be read: ${error}`));
    return;
  }
  $('claim').replaceChildren(h('span', claim(r)));
  lead(app);
  const people = [r.author, r.affiliation].filter((v) => !missing(v)).join(', '), mail = /^[^\s@]+@[^\s@]+$/.test(r.contact ?? '');
  const site = missing(r.site) ? [] : [' · ', link(short(r.site), r.site)];
  $('byline').hidden = false;
  $('byline').replaceChildren(...(people || !missing(r.contact)
    ? [people, people && !missing(r.contact) ? '. ' : '', h('span.contact', missing(r.contact) ? '' : mail ? h('a', { href: `mailto:${r.contact}` }, r.contact) : link(short(r.contact), r.contact), ...site)]
    : [pending('Author and contact: pending')]));
  if (!missing(r.repository)) { $('repo').setAttribute('href', r.repository); $('repo').removeAttribute('hidden'); }
  $('actions').replaceChildren(h('a', { href: '#benchmark' }, h('span.long', 'See the agent benchmark'), h('span.brief', 'Benchmark')), ...(missing(r.repository) ? [] : [link('Code and data', r.repository)]), ...(mail ? [h('a', { href: `mailto:${r.contact}` }, 'Contact')] : []));
  $('tiles').replaceChildren(...(r.headline ?? []).map((q) => {
    const t = tile(r, q), have = !missing(t.value);
    return h('div.tile',
      h('div.value', have ? h('span', show(t.value), t.unit && h('small', ` ${t.unit}`)) : pending(), have && !missing(t.met) && verdict(t.met)),
      h('div', t.link ? (t.sheet ? sheetLink(t.link, t.sheet, t.label) : h('a', { href: `#${t.link}` }, t.label)) : h('span', t.label),
        h('p', missing(t.target) ? '' : /^[≤≥\d]/.test(t.target) ? `Limit ${t.target.replace(/^≤ /, '')}` : t.target, !missing(t.target) && !missing(t.context) ? '. ' : '', t.context ?? '')));
  }));
  $('tally').replaceChildren(...(tally(r) ? [`${tally(r)} `, sheetLink('validation', 'targets', 'All of them')] : []));
  if (!missing(r.results_due) && (r.headline ?? []).every((q) => missing(tile(r, q).value))) $('tiles').after(h('p.note', `Results are due on ${r.results_due}.`));
  const { title, note, items = [] } = r.deliverables ?? {};
  $('offer').hidden = !items.length;
  $('offer').replaceChildren(h('div', h('h2', { id: 'offer-title' }, title ?? ''), note ? h('p', note) : null), h('ul.deliver', items.map((d) => h('li', h('b', d.name), d.text))));
}

/** Where the surrogate comes from, by the description in its file: "own" only if nothing in it says otherwise. */
export function origin(info) {
  if (CONFIG.standIn) return 'invented';
  if (!info) return 'unknown';
  if (/dry run/i.test(`${info.dataset} ${info.notes}`)) return 'dry run';
  return !info.dataset || /stand-in|external/i.test(info.dataset) ? 'stand-in' : 'own';
}

/** Is the grid of the training runs coarser than the one of the comparison with the tunnel? */
function coarser(r) {
  const size = (name) => (r.grids ?? []).find((g) => g.grid === name)?.h, sweep = (r.convergence ?? []).find((c) => /dataset/.test(c.note ?? ''))?.grid;
  return size(sweep) > size(r.anchor_grid);
}

/** The lines under the claim. That the surrogate was trained on runs of this simulation is said only when it was; beside results its tile says so. */
export function lead(app) {
  const r = app.report ?? {}, info = app.model?.info, from = origin(info), first = [measured(r), failed(r)].filter(Boolean).join(' ');
  if (from === 'unknown' && !first) return;
  const model = from === 'unknown' || (from === 'own' && first) ? '' : from === 'own' ? `${info.n_train} runs${coarser(r) ? ' on a coarser grid' : ''} train the surrogate on this page.`
    : `The surrogate on this page is a stand-in${from === 'invented' ? ' with invented values' : from === 'dry run' ? ' from a dry run' : ', trained on another dataset'}.`;
  $('lead').replaceChildren(h('span', [first, model].filter(Boolean).join(' ')));
}

/** Everything on the page that is not a result of this project is named here. Without such things there is no bar. Until something is known, the bar stays as it is in index.html. */
export function notice(app) {
  const r = app.report, info = app.model?.info, from = origin(info), out = [];
  if (from === 'invented') out.push('Pressures, loads and runs on this page are invented stand-ins, not results.');
  if (from === 'dry run') out.push(`The surrogate on this page comes from a dry run with ${info.n_train} runs, not from the final dataset.`);
  if (from === 'stand-in') out.push(`The surrogate on this page is a stand-in, trained on ${info.n_train} runs of another dataset, not on this project's CFD.`);
  if (/provisional/i.test(info?.notes ?? '')) out.push('The choice between the surrogate models is still open.');
  if (CONFIG.sampleReport) out.push('The result tables hold invented sample numbers.');
  else if (app.failed) out.push('The results file could not be read.');
  else if (r.status && r.status !== 'final') out.push('The results are not complete; what is missing reads "pending".');
  if (app.flowStandIn) out.push('The flow layers are invented.');
  const bar = $('devbar');
  if (out.length || r.status) {
    bar.hidden = !out.length;
    bar.textContent = out.join(' ');
    // The bar scrolls away, the badge in the navigation does not: with it every screenshot says what its numbers are.
    const invented = CONFIG.standIn || CONFIG.sampleReport || app.flowStandIn;
    $('state').replaceChildren(...(out.length ? [h('span.flag', invented ? 'invented data' : 'not final')] : missing(r.updated) ? [] : [`Results of ${r.updated}`]));
  }
  const over = () => document.documentElement.style.setProperty('--over', `${bar.offsetHeight + document.querySelector('.bar').offsetHeight}px`);
  over();
  if (!bar.hidden && !app.noticed) { app.noticed = true; addEventListener('resize', over); }
}

/** Mark the section on screen in the navigation and keep its link in view on narrow screens. */
export function followSections() {
  const links = [...document.querySelectorAll('#links a')], seen = new Map();
  const io = new IntersectionObserver((list) => {
    for (const e of list) seen.set(e.target.id, e.isIntersecting);
    const now = links.find((a) => seen.get(a.hash.slice(1)));
    for (const a of links) { if (a === now) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); }
    if (now) { const box = $('links'); box.scrollTo({ left: now.offsetLeft - box.offsetLeft - (box.clientWidth - now.offsetWidth) / 2 }); }
  }, { rootMargin: '-30% 0px -69% 0px' });
  for (const a of links) io.observe($(a.hash.slice(1)));
}

const short = (url) => url.replace(/^https:\/\//, '').replace(/\/$/, '');

export function footer(r) {
  const item = (t, v) => h('div', h('dt', t), h('dd', missing(v) ? pending() : v)), mail = /^[^\s@]+@[^\s@]+$/.test(r.contact ?? '');
  $('footer').replaceChildren(h('p.name', 'M6 Lab'), h('dl',
    item('Author', [r.author, r.affiliation].filter((v) => !missing(v)).join(', ')),
    item('Contact', missing(r.contact) ? null : mail ? h('a', { href: `mailto:${r.contact}` }, r.contact) : link(short(r.contact), r.contact)),
    ...(missing(r.site) ? [] : [item('Other work', link(short(r.site), r.site))]),
    item('Code licence', r.licence_code), item('Data licence', r.licence_data), item('Cite as', r.citation), item('Results of', r.updated)));
}
