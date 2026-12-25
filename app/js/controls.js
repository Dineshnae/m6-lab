// Mach and angle-of-attack controls. Every set of sliders on the page shows and sets the same condition.
import { CONFIG } from './config.js';
import { h, fix } from './dom.js';

const LABEL = { mach: 'Mach number', alpha: 'Angle of attack α, °' };

/** Where the line "other input = value" lies inside the convex polygon: [lo, hi] along `axis` (0 Mach, 1 alpha), or null. */
export function crossSection(polygon, axis, value) {
  const hits = [], other = 1 - axis;
  polygon.forEach((a, i) => {
    const b = polygon[(i + 1) % polygon.length], [p, q] = [a[other] - value, b[other] - value];
    if (p === 0) hits.push(a[axis]);
    if (p * q < 0) hits.push(a[axis] + ((b[axis] - a[axis]) * p) / (p - q));
  });
  return hits.length ? [Math.min(...hits), Math.max(...hits)] : null;
}

function slider(app, name, id) {
  const [min, max] = CONFIG.range[name], digits = CONFIG.digits[name], small = 10 ** -digits, [coarse, fine] = CONFIG.keys[name];
  const range = h('input', { type: 'range', id: `${id}-${name}`, min, max, step: small });
  const number = h('input', { type: 'number', 'aria-label': `${LABEL[name]}, exact value`, min, max, step: small, inputmode: 'decimal' });
  const inside = h('i'), allowed = h('p.allowed', { role: 'alert', hidden: true });
  const limits = `Allowed: ${fix(min, 2)} to ${fix(max, 2)}`;
  const set = (v) => { allowed.hidden = true; app.set({ [name]: Math.min(max, Math.max(min, v)) }); };
  range.addEventListener('input', () => set(+range.value));
  number.addEventListener('change', () => {
    const v = +number.value, ok = number.value.trim() !== '' && Number.isFinite(v); // an empty field keeps the current value
    if (ok) set(v);
    number.value = app.state[name].toFixed(digits);
    if (!ok || v < min || v > max) { allowed.textContent = limits; allowed.hidden = false; }
  });
  range.addEventListener('keydown', (e) => { // useful steps on a finely divided slider; Shift for fine steps
    const n = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 5, PageDown: -5 }[e.key];
    if (!n) return;
    e.preventDefault();
    set(app.state[name] + n * (e.shiftKey ? fine : coarse));
  });
  return {
    element: h('div.slider', h('label', { for: `${id}-${name}` }, LABEL[name]), number, h('div.track', inside, range), allowed),
    show(value, trained) {
      range.value = value;
      range.setAttribute('aria-valuetext', fix(value, digits));
      if (document.activeElement !== number || +number.value !== value) number.value = value.toFixed(digits);
      const at = (v) => (Math.min(max, Math.max(min, v)) - min) / (max - min);
      inside.hidden = !trained;
      if (trained) inside.style.cssText = `left:calc(var(--thumb) + (100% - 2*var(--thumb))*${at(trained[0]).toFixed(4)});right:calc(var(--thumb) + (100% - 2*var(--thumb))*${(1 - at(trained[1])).toFixed(4)})`;
    },
  };
}

export class Controls {
  constructor(app) {
    this.app = app;
    this.sets = [...document.querySelectorAll('[data-sliders]')].map((box) => {
      const set = { mach: slider(app, 'mach', box.dataset.sliders), alpha: slider(app, 'alpha', box.dataset.sliders) };
      box.replaceChildren(set.mach.element, set.alpha.element);
      box.closest('form').addEventListener('submit', (e) => e.preventDefault());
      return set;
    });
    this.where = [...document.querySelectorAll('[data-where]')];
  }

  /** The solid part of each track is the training range at the present value of the other input. */
  update(last) {
    const { mach, alpha, status } = last, hull = this.app.envelope;
    const trained = hull ? { mach: crossSection(hull, 0, alpha), alpha: crossSection(hull, 1, mach) } : {};
    for (const set of this.sets) { set.mach.show(mach, trained.mach); set.alpha.show(alpha, trained.alpha); }
    const text = statusText(this.app, last);
    for (const p of this.where) {
      p.dataset.status = status;
      p.replaceChildren(h('span', h('b', text[0]), ` ${text[1]}`));
    }
  }
}

export function statusText(app, { status, invalid, test, run, flow, moved }) {
  const range = {
    inside: 'Inside the training range.',
    doubtful: `Inside the training range; ${app.report.doubtful_region?.label ?? 'steady RANS doubtful here'}.`,
    outside: 'Extrapolation, outside the training range: do not rely on it.',
    invalid: `Model error: ${invalid} predicted values are not numbers. They are grey on the wing; curves and loads are hidden.`,
  }[status];
  const have = [test && `wind-tunnel test ${test.test}`, run && `CFD run ${run.id}`, flow && (run || app.flowStandIn ? 'flow layers' : 'flow layers of a CFD run')].filter(Boolean), last = have.pop();
  const kinds = [['tunnel', 'tunnel test'], ['cfd', 'CFD run']], lost = app.lost ?? {}, none = kinds.filter(([k]) => !lost[k]).map(([, name]) => name); // a file that could not be read is not the same as nothing stored
  const here = [last ? `Stored here: ${have.length ? `${have.join(', ')} and ` : ''}${last}.` : none.length ? `No ${none.join(' or ')} is stored here.` : '', ...kinds.filter(([k]) => lost[k]).map(([k, name]) => `The stored ${name}s could not be loaded: ${lost[k]}.`)].filter(Boolean).join(' ');
  return [range, here + (moved ? ` Moved here from Mach ${fix(moved.mach, 4)}, α ${fix(moved.alpha, 2)}°.` : '')];
}
