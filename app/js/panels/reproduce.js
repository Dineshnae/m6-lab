// Reproduce: self-test in the browser, commands, versions, provenance, compute, limits of use, sources.
import { h, fix, show, missing, pending, power, link, command, verdict } from '../dom.js';
import { panel, block, fold, grid } from './common.js';

/** What the self-test does and, for a surrogate that runs as a compressed copy (`compression` in model.json), how far that copy is from the networks. */
export const testNote = (c) => (c ? `Compares the table that your browser evaluates with the same table evaluated in Python, at every point of the wing. The table itself differs from the trained networks by ${fix(c.cp_rms, 4)} RMS in Cp${Number.isFinite(c.n_conditions) ? ` over ${c.n_conditions} random conditions` : ''}${Number.isFinite(c.cp_largest_inside) ? `, and by at most ${fix(c.cp_largest_inside, 3)} at any point inside the training range` : ''}.`
  : 'Compares the prediction made in your browser with the stored output of the Python model, at every point of the wing.');

export function reproduce(app, r) {
  const p = r.provenance ?? {}, prints = [...(missing(p.commit) ? [] : [{ what: 'Code of the numbers on this page', name: 'git commit', value: p.commit }]), ...(missing(p.code?.sha256) ? [] : [{ what: 'Code', name: p.code.path, value: p.code.sha256 }]),
    ...(p.images ?? []).map((q) => ({ what: 'Container image', name: q.name, value: q.digest })), ...(p.files ?? []).map((q) => ({ what: 'Data file', name: q.path, value: q.sha256 })),
    ...(p.hidden_reference ?? []).map((q) => ({ what: 'Hidden reference, salted hash', name: q.task, value: q.sha256 }))].filter((q) => !missing(q.value));
  panel('reproduce', 'Reproduce', 'What was used, how to run it again, and where it should not be used.',
    h('div.pair', selfTest(app, r), block('Limits of use', h('ul.plain', (r.limits_of_use ?? []).map((t) => h('li', t))))),
    block('Commands', ...(r.commands?.length ? r.commands.map(command) : [h('p.empty', 'Pending.')])),
    h('div.pair',
      block('Software', grid(null, r.versions, [['Name', (v) => h('b', v.name)], ['Version', (v) => show(v.version)]])),
      block('Published solver runs', grid(null, r.compute, [['Item', (c) => c.item], ['Amount', (c) => [show(c.value), missing(c.value) || missing(c.unit) ? '' : ` ${c.unit}`], 'n']],
        { empty: 'Pending: core-hours, finished and failed runs, cost.', values: (c) => [c.value], note: 'The hidden runs, the runs behind the benchmark tasks and trials of settings are not counted.' }))),
    block('Sources and fingerprints',
      fold(`${(r.sources ?? []).length} sources of data and software, with their licences`, grid(null, r.sources, [['Source', (q) => link(q.name, q.url)], ['Used for', (q) => show(q.used_for)], ['Licence', (q) => show(q.licence)]], { stack: true })),
      prints.length ? fold(`${prints.length} fingerprints of code, images and data`, grid(null, prints, [['', (q) => q.what], ['Name', (q) => q.name], ['Fingerprint', (q) => h('span.source', q.value)]], { stack: true })) : h('p.empty', 'Pending: git commit, image digests and SHA-256 of every data file.'), !missing(p.note) && h('p.note', p.note)),
    block('Use of AI assistance', h('p.long', missing(r.ai_assistance) ? pending() : r.ai_assistance)));
}

function selfTest(app, r) {
  const limit = r.rules?.self_test_limit ?? 1e-4, out = h('div', { 'aria-live': 'polite' }), run = h('button', { type: 'button', id: 'self-test' }, 'Run the self-test');
  run.addEventListener('click', async () => {
    run.disabled = true;
    out.replaceChildren(h('p', 'Running'));
    try {
      const rows = await app.runSelfTest(), worst = rows.length ? Math.max(...rows.map((q) => q.worst)) : NaN, say = (v) => (Number.isFinite(v) ? power(v) : 'not a number'); // the largest of anything and NaN is NaN, and NaN is below no limit
      out.replaceChildren(h('p', verdict(worst < limit), '  Largest difference in Cp: ', say(worst), '; limit ', power(limit), '.'),
        grid(null, rows, [['Mach', (q) => show(q.mach, 4), 'n'], ['α, °', (q) => show(q.alpha, 2), 'n'], ['Largest difference', (q) => say(q.worst), 'n'], ['Time, ms', (q) => q.ms.toFixed(1), 'n']]));
    } catch (e) { out.replaceChildren(h('p', h('span.missed', 'failed'), ` ${e.message}`)); }
    run.disabled = false;
  });
  const what = h('p', testNote(null));
  app.ready.then(() => what.replaceChildren(h('span', testNote(app.model?.info?.compression))), () => {});
  return block('Check the model on this page', what, run, out);
}
