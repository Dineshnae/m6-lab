// A very small stand-in for the browser. With it test.mjs builds the panels in Node and looks for errors, NaN and "undefined".
// Import it before any module that touches the page. It knows only what those modules use.

const text = (c) => (c instanceof Node ? c : new Node('#text', String(c)));
const last = (selector) => selector.trim().split(/\s+/).at(-1); // ancestors are ignored
const fits = (e, simple) => (simple.match(/[.#]?[\w-]+|\[[^\]]+\]/g) ?? []).every((p) => p[0] === '.' ? e.classList.contains(p.slice(1)) : p[0] === '#' ? e.getAttribute('id') === p.slice(1)
  : p[0] === '[' ? (([k, v]) => (v === undefined ? e.attributes.has(k) : e.getAttribute(k) === v.replace(/["']/g, '')))(p.slice(1, -1).split('=')) : e.tagName === p.toUpperCase());

class Node {
  constructor(name, value = '') {
    Object.assign(this, { nodeName: name, tagName: name[0] === '#' ? undefined : name.toUpperCase(), value, childNodes: [], attributes: new Map(), dataset: {}, hidden: false, clientWidth: 600, clientHeight: 400 });
    this.style = { setProperty() {} };
    const names = () => (this.className ? this.className.split(' ') : []);
    this.classList = { contains: (c) => names().includes(c), add: (c) => this.classList.toggle(c, true), remove: (c) => this.classList.toggle(c, false),
      toggle: (c, on = !names().includes(c)) => { this.className = [...names().filter((n) => n !== c), ...(on ? [c] : [])].join(' '); } };
  }
  get className() { return this.attributes.get('class') ?? ''; }
  set className(v) { this.attributes.set('class', v); }
  setAttribute(k, v) { this.attributes.set(k, String(v)); }
  getAttribute(k) { return this.attributes.get(k) ?? null; }
  removeAttribute(k) { this.attributes.delete(k); }
  append(...list) { for (const c of list) { const n = text(c); n.parent = this; this.childNodes.push(n); } }
  appendChild(c) { this.append(c); return c; }
  replaceChildren(...list) { this.childNodes = []; this.append(...list); }
  insertBefore(c, at) { this.childNodes.splice(Math.max(0, this.childNodes.indexOf(at)), 0, text(c)); }
  after(...list) { this.parent?.append(...list); }
  get isConnected() { return true; }
  get parentElement() { return this.parent ?? null; }
  focus() { document.activeElement = this; }
  scrollIntoView() { document.gone = this; }
  get children() { return this.childNodes.filter((c) => c.tagName); }
  get firstChild() { return this.childNodes[0] ?? null; }
  get lastElementChild() { return this.children.at(-1) ?? null; }
  get textContent() { return this.nodeName === '#text' ? this.value : this.childNodes.map((c) => c.textContent).join(''); }
  set textContent(v) { this.replaceChildren(String(v)); }
  *all() { yield this; for (const c of this.childNodes) yield* c.all(); }
  querySelectorAll(selector) { const list = selector.split(',').map(last); return [...this.all()].filter((e) => e !== this && e.tagName && list.some((s) => fits(e, s))); }
  querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
  addEventListener(type, f) { (this.heard ??= []).push([type, f]); }
  dispatchEvent(e) { for (const [type, f] of this.heard ?? []) if (type === e.type) f(e); }
  getBoundingClientRect() { return { left: 0, top: 0, width: 600, height: 400 }; }
}

const root = new Node('html'), byId = new Map();
const document = Object.assign(root, {
  body: root, documentElement: root,
  createElement: (name) => new Node(name), createElementNS: (_, name) => new Node(name), createTextNode: (t) => new Node('#text', String(t)),
  getElementById: (id) => { if (!byId.has(id)) { const e = new Node('div'); e.setAttribute('id', id); root.append(e); byId.set(id, e); } return byId.get(id); },
});
/** An observer that reports once, so that every plot is drawn. */
class Observer { constructor(f) { this.f = f; } observe() { queueMicrotask(() => this.f([])); } disconnect() {} }

export function install() {
  Object.assign(globalThis, { Node, document, ResizeObserver: Observer, IntersectionObserver: class { observe() {} }, matchMedia: () => ({ matches: false, addEventListener() {} }), innerWidth: 1440, innerHeight: 900, addEventListener() {}, getComputedStyle: () => ({ getPropertyValue: () => '' }) });
  return document;
}
