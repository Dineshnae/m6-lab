// The two wind-tunnel tests that the page sets side by side: one where the simulation comes close, one where it fails. No DOM.

const ANCHOR = '2308', finite = Number.isFinite;

/** Tests near the Mach number of the anchor test whose RMS is more than twice that of the anchor on the same grid, by angle of attack. */
export function failing(r) {
  const all = r?.tests ?? [], anchor = all.find((t) => String(t.test) === ANCHOR);
  if (!finite(anchor?.rms)) return [];
  return all.filter((t) => finite(t.rms) && Math.abs(t.mach - anchor.mach) < 0.015 && t.rms > 2 * anchor.rms).sort((a, b) => a.alpha_deg - b.alpha_deg);
}

/** The steepest pressure rise behind the suction peak of one side of a section, between two neighbouring points { x, cp }: { x0, x1 }, or null. The last 5 % of the chord do not count. */
export function steepestRise(points) {
  const p = [...points].sort((a, b) => a.x - b.x), peak = p.reduce((k, q, i) => (q.cp < p[k].cp ? i : k), 0);
  let best = null;
  for (let i = peak + 1; i < p.length; i++) {
    const dx = p[i].x - p[i - 1].x, slope = (p[i].cp - p[i - 1].cp) / dx;
    if (dx > 1e-9 && p[i].x < 0.95 && slope > (best?.slope ?? 0)) best = { slope, x0: p[i - 1].x, x1: p[i].x };
  }
  return best && { x0: best.x0, x1: best.x1 };
}

/** The two cases of `test_pair` with their RMS and the word for it. Empty unless both have a result. */
export function testPair(r) {
  const poor = failing(r).map((t) => String(t.test)), cases = (r?.test_pair?.cases ?? []).map((c) => {
    const rms = (r.tests ?? []).find((t) => String(t.test) === String(c.test))?.rms, fails = poor.includes(String(c.test));
    return { ...c, alpha: c.alpha_deg, rms, fails, angle: `${Math.round(c.alpha_deg)}°`, word: fails ? 'fails' : 'close' };
  });
  return cases.length === 2 && cases.every((c) => finite(c.rms)) ? cases : [];
}
