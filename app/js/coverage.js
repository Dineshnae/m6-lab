// What the bands of the surrogate held on runs it had never seen (surrogate_coverage in report.json). No DOM.

const percent = (v) => (typeof v !== 'number' || !Number.isFinite(v) ? null : v <= 1 ? 100 * v : v); // the file may give shares or per cent
const NAMES = { hidden: 'runs kept aside', tunnel: 'runs at tunnel conditions' };

/** The test sets with every share in per cent. A set without a result is left out. */
export function coverage(r) {
  return (r?.surrogate_coverage ?? []).map((q) => ({ ...q, name: `${q.n ?? ''} ${NAMES[q.set] ?? q.title ?? 'runs'}`.trim(),
    rows: (q.rows ?? []).map((w) => ({ ...w, level: percent(w.level), area: percent(w.area), steep: percent(w.steep), shock: percent(w.shock) })).filter((w) => w.level !== null && w.area !== null).sort((a, b) => a.level - b.level) }))
    .filter((q) => q.rows.length);
}

/** One sentence per test set on the band of this level (0.9 for 90 %). */
export function held(r, level) {
  return coverage(r).map((q) => {
    const w = q.rows.find((v) => Math.abs(v.level - 100 * level) < 1);
    return w ? `On the ${q.name} it held ${w.area.toFixed(0)} % of the surface${w.shock === null ? '' : `, and ${w.shock.toFixed(0)} % within 0.05 chord of a shock`}.` : '';
  }).filter(Boolean).join(' ');
}
