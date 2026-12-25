// Benchmark: one table over all tasks, what their graders let through, results of agents, the details of each task in a fold, one failure, how to run it.
import { h, fix, show, missing, pending, link, command, tooltip, sourceLine } from '../dom.js';
import { exactInterval } from '../physics.js';
import { chart } from '../chart.js';
import { panel, tabs, block, fold, grid, sharedSource } from './common.js';

const MANY = 3; // trials of one model on one task from which a rate says more than a list
const pct = (v) => `${(100 * v).toFixed(0)} %`;
const interval = (k, n) => { const w = exactInterval(k, n); return w ? `${pct(w[0])} to ${pct(w[1])}` : ''; };
const two = (v) => (v < 1 && v >= 0.995 ? fix(Math.floor(1000 * v) / 1000, 3) : fix(v + 1e-9, 2)); // 0.975 reads 0.98, and nothing below 1 reads 1.00
const mean = (v) => (Number.isFinite(v) ? two(v) : pending());
const score = (v) => (Number.isFinite(v) ? h('span.score', h('i', { style: `--v:${100 * v}%` }), two(v)) : pending());

const KINDS = { reference: 'reference', independent: 'right', empty: 'empty', outside: 'right, but outside the stated tolerance', wrong: 'wrong', shortcut: 'short cut' };
const mustPass = (q) => q.kind === 'reference' || q.kind === 'independent', asItMust = (q) => q.solved === mustPass(q);
const scored = (r) => (r.benchmark_results ?? []).filter((q) => q.trials > 0 && Number.isFinite(q.passes));

export function benchmark(app, r) {
  const tasks = r.benchmark_tasks ?? [], names = new Map(tasks.map((t) => [t.id, t.title])), taskName = (id) => names.get(id) ?? id;
  panel('benchmark', 'Benchmark', [`Engineering tasks with a checkable answer, built on the simulations of this project${scored(r).length ? ', and what AI agents did with them' : ''}.`, r.benchmark_grading],
    ...tabs('benchmark', 'Parts of the benchmark', [
      ['tasks', 'Tasks', null, overview(r, tasks), tasks.length || !missing(r.benchmark_held_back?.text) ? h('div.block.details', h('h3', 'The tasks in detail'), ...tasks.map((t) => detail(r, t)), heldBack(r.benchmark_held_back)) : null, runIt(r)],
      ['models', 'Results by model', null, results(r, taskName)],
      ['gaps', 'Known gaps', open(r).length || null, gaps(r, taskName)],
      ['failure', 'One failure, explained', null, failure(r, taskName)]]));
}

// --- the overview --------------------------------------------------------------------------------------------------------------------

/** One row per task: what passes, what is rejected, what slips through, and what models did. */
function overview(r, tasks) {
  if (!tasks.length) return block('The tasks', h('p.empty', 'Pending.'));
  const rows = r.benchmark_controls ?? [], runs = scored(r);
  const right = (t) => (missing(t.reference_passes) ? pending() : `${t.reference_passes === 'yes' ? 'the reference' : `reference: ${t.reference_passes}`}${missing(t.second_solver_passes) ? '' : /^\d+ of \d+$/.test(t.second_solver_passes) ? ` and ${t.second_solver_passes} others` : `; others ${t.second_solver_passes}`}`);
  const outcome = (t) => {
    const own = runs.filter((q) => q.task === t.id), sum = (k) => own.reduce((a, q) => a + q[k], 0);
    return own.length ? h('span', `${sum('passes')} of ${sum('trials')} solved`, h('small', `${own.length} model${own.length === 1 ? '' : 's'}${own.every((q) => q.trials === 1) ? ', one trial each' : ''}`)) : pending('no trial yet');
  };
  const failed = rows.filter((q) => q.solved === false && Number.isFinite(q.reward) && q.reward < 0.9995).map((q) => q.reward), refused = rows.filter((q) => q.solved === false && q.reward >= 0.9995).length;
  return h('div.block', grid(null, tasks, [
    ['Task', (t) => [h('b', link(t.title, t.card_url)), h('span.asks', t.asks)]], ['Right answers that pass', right],
    ['Wrong analyses stopped', (t) => show(t.wrong_rejected), 'n'], ['Short cuts stopped', (t) => show(t.shortcuts_rejected), 'n'],
    ['Known gaps', (t) => { const own = rows.filter((q) => q.task === t.id); return own.length ? String(own.filter((q) => typeof q.solved === 'boolean' && !asItMust(q)).length || 'none') : pending(); }, 'n'], ['Trials of AI models', outcome]],
    { stack: true, className: 'overview' }),
  rows.length ? h('p.note.long', `Wrong analyses and short cuts are complete answers whose verdict is known, scored by the same grader as the agents. A task is solved only with full credit in every part${failed.length ? `, so even a score of ${two(Math.max(...failed))} fails` : ''}.${
    refused ? ` Full credit is not enough either when the files claim simulations that were never run: a second check compares them with the computing time that the agent really used. It stops ${refused} of the short cuts here, the grader all others that are stopped.` : ''} ${r.benchmark_controls_note ?? ''}`)
    : h('p.empty', 'Pending: no answer with a known verdict has been scored on real CFD data yet.'));
}

/** Every answer with the wrong verdict. */
const open = (r) => (r.benchmark_controls ?? []).filter((q) => typeof q.solved === 'boolean' && !asItMust(q));
/** They are listed with the reason. The tab says how many there are, so that they are not overlooked. */
function gaps(r, taskName) {
  const list = open(r);
  if (!list.length) return null;
  const strict = list.some((q) => !q.solved); // a right answer that fails
  return block(strict ? 'Known gaps: answers with the wrong verdict' : 'Known gaps: answers that pass although they should not', grid(null, list, [
    ['Answer', (q) => [h('b', q.submission), h('small', `${KINDS[q.kind] ?? q.kind}, ${taskName(q.task)}`)]], ['What was done', (q) => q.what ?? ''], ...(strict ? [['Verdict', (q) => h('span.missed', q.solved ? 'passes' : 'fails')]] : []), ['Why', (q) => q.note ?? '']],
  { stack: true, className: 'gaps' }));
}

// --- agents --------------------------------------------------------------------------------------------------------------------------

function results(r, taskName) {
  const rows = scored(r), note = r.benchmark_note ?? '';
  if (!rows.length) return block('Results by model', h('p.empty', 'No model has been scored yet.'), !missing(note) && h('p.note', note));
  return rows.some((q) => q.trials >= MANY) ? rates(rows, taskName, note) : list(rows, taskName, note);
}

/** The version, unless the name of the model says it already. */
const version = (q) => (missing(q.model_version) || q.model.toLowerCase().replaceAll(' ', '-').endsWith(q.model_version.toLowerCase()) ? null : q.model_version);

/** What all rows have in common is said once, under the table. */
function common(rows, key) { const all = [...new Set(rows.map((q) => q[key]).filter((v) => !missing(v)))]; return all.length === 1 ? all[0] : null; }

/** One line per model while each has only a trial or two: a rate from so few says nothing. */
function list(rows, taskName, note) {
  const task = common(rows, 'task'), harness = common(rows, 'harness'), effort = common(rows, 'effort'), date = common(rows, 'date'), single = rows.every((q) => q.trials === 1);
  const facts = [harness && `Harness: ${harness}.`, effort && `Effort of all models: ${effort}.`, date && `All trials on ${date}.`].filter(Boolean).join(' ');
  return block(task ? `Results by model: ${taskName(task)}` : 'Results by model', grid(null, rows, [
    ['Model', (q) => [h('b', q.model), version(q) && h('small', version(q))]], ...(task ? [] : [['Task', (q) => taskName(q.task)]]), ...(effort ? [] : [['Effort', (q) => show(q.effort)]]),
    ['Solved', (q) => `${q.passes} of ${q.trials}`, 'n'], ['Score', (q) => mean(q.mean_score), 'n'], ['Minutes', (q) => (Number.isFinite(q.wall_time_min) ? q.wall_time_min.toFixed(1) : ''), 'n'], ['Timed out', (q) => (q.timeouts ? String(q.timeouts) : ''), 'n'], ['Void', (q) => (q.voided ? String(q.voided) : ''), 'n'],
    ...(date ? [] : [['Date', (q) => show(q.date)]]), ['', (q) => [q.transcript_url ? link('transcript', q.transcript_url) : null, missing(q.note) ? null : h('small', q.note)]]], { stack: true, className: 'results' }),
  h('p.note.long', `${single ? 'One trial shows that a model can solve the task, not how often it does. ' : ''}${facts}${facts ? ' ' : ''}${note}`));
}

/** From three trials on: the share solved with its interval, the mean score of each part, and all numbers in a fold. */
function rates(rows, taskName, note) {
  const byTask = rows.reduce((m, q) => m.set(q.task, [...(m.get(q.task) ?? []), q]), new Map());
  const ticks = h('div.rate-axis', h('div', [0, 0.25, 0.5, 0.75, 1].map((v) => h('b', { style: `left:${100 * v}%` })), [0, 0.5, 1].map((v) => h('span', { style: `left:${100 * v}%` }, `${100 * v} %`))));
  const rate = (q) => {
    const w = exactInterval(q.passes, q.trials) ?? [0, 1], text = [`${q.model}, ${taskName(q.task)}`, `Solved ${q.passes} of ${q.trials}, ${pct(q.passes / q.trials)}`, `95 % interval ${interval(q.passes, q.trials)}`];
    const track = h('span.rate-track', { role: 'img', 'aria-label': text.slice(1).join(', ') }, h('i', { style: `left:${100 * w[0]}%;width:${100 * (w[1] - w[0])}%` }), h('em', { style: `left:${(100 * q.passes) / q.trials}%` }));
    track.addEventListener('pointermove', (e) => tooltip(e, text));
    track.addEventListener('pointerleave', () => tooltip(null));
    return h('div.rate', h('span', h('b', q.model), h('small', [version(q), q.effort && `effort ${q.effort}`].filter(Boolean).join(', '))), track, h('span.count', `${q.passes} of ${q.trials}`));
  };
  const parts = [...byTask].map(([id, group]) => {
    const names = [...new Set(group.flatMap((q) => Object.keys(q.parts ?? {})))];
    return names.length ? grid(`${taskName(id)}: mean score of each part, 0 to 1`, group, [['Model', (q) => h('b', q.model)], ...names.map((n) => [n, (q) => {
      const v = q.parts?.[n];
      return h('td.n', { 'data-l': n, style: Number.isFinite(v) ? `--v:${v}` : null }, Number.isFinite(v) ? two(v) : '');
    }, 'n'])], { className: 'heat' }) : null;
  }).filter(Boolean);
  return block('Results by model',
    ...[...byTask].map(([id, group]) => h('div.block', h('h4', `${taskName(id)}: share of trials solved`), h('div.rates', group.map(rate)), ticks)),
    h('p.note', 'Dot: share of trials solved. Line: exact 95 % interval from the number of trials. ', note),
    fold('Mean score of each part, and all numbers of the trials', ...parts, grid(null, rows, [
      ['Model', (q) => [h('b', q.model), h('small', q.model_version ?? '')]], ['Effort', (q) => show(q.effort)], ['Task', (q) => taskName(q.task)], ['Solved', (q) => `${q.passes} of ${q.trials}`, 'n'], ['95 % interval', (q) => interval(q.passes, q.trials), 'n'],
      ['Mean score', (q) => [mean(q.mean_score), Number.isFinite(q.score_low) ? h('small', `${two(q.score_low)} to ${two(q.score_high)}`) : null], 'n'], ['Minutes', (q) => (Number.isFinite(q.wall_time_min) ? q.wall_time_min.toFixed(1) : ''), 'n'],
      ['Timed out', (q) => show(q.timeouts), 'n'], ['Void', (q) => show(q.voided), 'n'], ['Cost, USD', (q) => show(q.cost_usd, 2), 'n'], ['Harness', (q) => show(q.harness)], ['Date', (q) => show(q.date)],
      ['', (q) => [q.transcript_url ? link('transcript', q.transcript_url) : null, missing(q.note) ? null : h('small', q.note)]]])));
}

// --- one task ------------------------------------------------------------------------------------------------------------------------

/** How many answers the rows stand for. A row can stand for several (`count`); if the card does not say for how many (`several`), the sum is a lower bound. */
export function answerCount(rows) {
  const n = rows.reduce((sum, q) => sum + (q.count ?? 1), 0);
  return `${rows.some((q) => q.several) ? 'more than ' : ''}${n} answers with a known verdict`;
}

/** Everything about one task that is not in the overview, closed at first. */
function detail(r, t) {
  const b = t.budget ?? {}, budget = [[b.cpus, 'CPU cores'], [b.memory_gb, 'GB memory'], [b.time_min, 'minutes']].filter(([v]) => !missing(v));
  const parts = t.parts ?? [], limits = parts.some((p) => !missing(p.limit)), origins = parts.some((p) => !missing(p.origin));
  const rows = (r.benchmark_controls ?? []).filter((q) => q.task === t.id), order = Object.keys(KINDS);
  const answers = [...rows].sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind) || (a.reward ?? 0) - (b.reward ?? 0));
  const summary = h('span', h('b', t.title), h('span.count-of', [parts.length && `${parts.length} graded parts`, rows.length && answerCount(rows)].filter(Boolean).join(', ')));
  return fold(summary, h('article.task',
    h('div', h('span.source', t.id), !missing(t.difficulty) && h('p', h('b', 'Why it is hard: '), t.difficulty), !missing(t.grading) && h('p', h('b', 'Graded: '), t.grading),
      budget.length ? h('p.budget', budget.map(([v, unit]) => h('span', h('b', String(v)), ` ${unit}`)), !missing(b.network) && h('span', 'network: ', h('b', b.network))) : null,
      !missing(t.empty_fails) && h('p', h('b', 'An empty answer '), t.empty_fails === 'yes' ? 'fails.' : `: ${t.empty_fails}.`), t.source ? h('span.source', t.source) : null),
    h('div',
      parts.length ? h('div.weights', { 'aria-hidden': 'true' }, parts.map((p) => h('span', { style: `flex:${p.weight}` }, p.part))) : null,
      parts.length ? grid(null, parts, [['Part', (p) => p.part], ['Weight', (p) => pct(p.weight), 'n'], ['What is checked', (p) => p.checks],
        ...(limits ? [['Limit', (p) => p.limit ?? '']] : []), ...(origins ? [['Origin of the limit', (p) => p.origin ?? '']] : [])], { stack: true, className: 'parts' }) : null,
      !origins && !missing(t.tolerance_origin) && h('p.note', h('b', 'Origin of the tolerances: '), t.tolerance_origin))),
  answers.length ? h('div.block', grid('Answers with a known verdict', answers, [
    ['Answer', (q) => q.submission], ['Kind', (q) => KINDS[q.kind] ?? q.kind], ['What was done', (q) => [missing(q.what) ? null : h('span', q.what), missing(q.note) ? null : h('small', q.note)]],
    ['Points lost in', (q) => { const lost = q.lost ?? []; return lost.length > 2 && lost.length === parts.length ? 'every part' : lost.join(', '); }], ['Score', (q) => (q.reward_withheld ? h('small', 'not shown') : score(q.reward))],
    ['Verdict', (q) => (typeof q.solved !== 'boolean' ? pending() : [h('span', q.solved ? 'passes' : 'fails'), h('small', asItMust(q) ? h('span.met', 'as it must') : h('span.missed', mustPass(q) ? 'grader wrong' : 'known gap'))])]],
  { stack: true, className: 'scores' }), sourceLine(sharedSource(answers))) : null);
}

/** A task that did not pass our own review. It is shown, because refusing it says more about the others than any praise. */
const heldBack = (t) => (missing(t?.text) ? null : fold(h('span', h('b', t.title), h('span.count-of', 'not scored')), h('p', t.text)));

// --- one failure, and the commands ---------------------------------------------------------------------------------------------------

function failure(r, taskName) {
  const f = r.benchmark_failure ?? {}, title = 'One failure, explained';
  if (missing(f.what_happened)) return null;
  const g = f.figure, roles = { reference: 'hisa', agent: 'agent', tunnel: 'other', other: 'other' };
  const figure = g ? chart(g.title, {
    series: (g.series ?? []).map((q) => ({ name: q.name, method: roles[q.role] ?? 'other', line: q.line !== false, plain: q.line !== false && q.x.length > 24, dashed: q.role === 'agent' && q.line !== false, keepOrder: true,
      points: q.x.map((x, i) => ({ x, y: q.y[i], label: q.x.length === 1 ? q.name : null, ...(q.y_low ? { lo: q.y_low[i], hi: q.y_high[i] } : {}) })) })),
    xLabel: g.x_label, yLabel: g.y_label, y: { reverse: Boolean(g.reverse_y) }, band: g.band ?? undefined, note: g.note, alt: 'The text beside it says what the figure shows.' }) : null;
  return block(title, h('div.pair.failure', h('div.block', h('h4', missing(f.title) ? `${f.model} on ${taskName(f.task)}` : f.title), missing(f.title) ? null : h('p.note', `${f.model}, ${taskName(f.task)}`), h('p', f.what_happened),
    !missing(f.engineer_note) && h('p', h('b', 'What an engineer can learn from it: '), f.engineer_note), f.transcript_url ? h('p', link('Read the transcript', f.transcript_url)) : null), figure));
}

function runIt(r) {
  const { steps = [], note, title = 'The commands that build the task container and run one trial' } = r.benchmark_run ?? {};
  return block('How to run it', ...(steps.length ? [fold(title, ...steps.map(command))] : [h('p.empty', 'Pending: the commands that build the task container and run one trial.')]), !missing(note) && h('p.note', note),
    !missing(r.benchmark_canary) && h('p.note', 'This page describes the tasks, so it carries their canary string. Please keep it out of training data: ', h('code', r.benchmark_canary)));
}
