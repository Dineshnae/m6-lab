// Plain text with known symbols (Cp, CL, U95, u_val, ...) to typeset pieces, for HTML and for SVG. The parser is DOM-free.

// symbol in the text -> [base, subscript, rest]
const SYMBOLS = {
  'Cp*': ['C', 'p', '*'], Cp: ['C', 'p'], CL: ['C', 'L'], CD: ['C', 'D'], CMy: ['C', 'My'], CDp: ['C', 'D,p'], CDv: ['C', 'D,v'], cf: ['c', 'f'],
  U95: ['U', '95'], U_it: ['U', 'it'], U_h: ['U', 'h'], u_val: ['u', 'val'], u_num: ['u', 'num'], u_input: ['u', 'input'], u_D: ['u', 'D'],
  c_ref: ['c', 'ref'], S_ref: ['S', 'ref'], 'y+': ['y', null, '+'], Stilda: ['S̃', null], p0: ['p', '0'], R2: ['R', null, '²'],
};
const names = Object.keys(SYMBOLS).sort((a, b) => b.length - a.length).map((s) => s.replace(/[*+]/g, '\\$&'));
const PATTERN = new RegExp(`(?<![A-Za-z0-9_])(Δ|d(?=C[pLD]))?(${names.join('|')})(?![A-Za-z0-9_*])`, 'g');

/** "RMS of Cp" -> ["RMS of ", { base: "C", sub: "p", rest: "" }]. A minus sign in front of a digit becomes a real one, 273x193 becomes 273 × 193. */
export function pieces(text) {
  const out = [], s = String(text).replace(/(^|[\s(=±,;:])-(?=[\d.])/g, '$1\u2212').replace(/(?<![\dA-Za-z])(\d+)x(?=\d+(?![\dA-Za-z]))/g, '$1 × ');
  let from = 0;
  for (const m of s.matchAll(PATTERN)) {
    if (m.index > from) out.push(s.slice(from, m.index));
    const [base, sub, rest = ''] = SYMBOLS[m[2]];
    out.push({ base: (m[1] ? 'Δ' : '') + base, sub, rest });
    from = m.index + m[0].length;
  }
  if (from < s.length) out.push(s.slice(from));
  return out;
}

const TOGETHER = /(\d[\d.]* %|α −?\d[\d.]*°?)/; // a number and its sign, an angle and its value
const unbroken = (...content) => { const span = document.createElement('span'); span.className = 'sym'; span.append(...content); return span; };

/** Nodes for HTML. What belongs together stays on one line; the text itself does not change. */
export function rich(text) {
  return pieces(text).flatMap((p) => {
    if (typeof p === 'string') return p.split(TOGETHER).map((t, i) => (!t ? null : i % 2 ? unbroken(t) : document.createTextNode(t))).filter(Boolean);
    const span = unbroken(p.base);
    if (p.sub) { const sub = document.createElement('sub'); sub.textContent = p.sub; span.append(sub); }
    if (p.rest === '+') { const sup = document.createElement('sup'); sup.textContent = p.rest; span.append(sup); } else if (p.rest) span.append(p.rest);
    return span;
  });
}

/** tspans for an SVG text element. `size` is its font size in px. */
export function richSvg(text, size = 13) {
  const NS = 'http://www.w3.org/2000/svg', out = [];
  let shift = 0;
  const span = (s, dy, small) => {
    const t = document.createElementNS(NS, 'tspan');
    if (dy - shift) t.setAttribute('dy', (dy - shift).toFixed(1));
    if (small) t.setAttribute('font-size', (0.74 * size).toFixed(1));
    t.textContent = s;
    shift = dy;
    out.push(t);
  };
  for (const p of pieces(text)) {
    if (typeof p === 'string') { span(p, 0); continue; }
    span(p.base, 0);
    if (p.sub) span(p.sub, 0.24 * size, true);
    if (p.rest) span(p.rest, p.rest === '+' ? -0.32 * size : 0, p.rest === '+');
  }
  return out;
}
