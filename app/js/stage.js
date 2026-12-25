// The 3D stage: the two compared tests, field and legend, camera, probe, and the flow layers with their caption.
import { CONFIG } from './config.js';
import { legendTicks, cpStar } from './physics.js';
import { table, gradient } from './colormaps.js';
import { h, fix } from './dom.js';
import { testPair } from './pair.js';

const $ = (id) => document.getElementById(id);
const LAYERS = ['sonic', 'friction', 'vortex'];

export class Stage {
  constructor(app) {
    Object.assign(this, { app, view: null, field: 'cp', turned: 'oblique', pair: [] });
    this.layers = { sonic: false, friction: false, vortex: false }; // what the reader wants to see; see also startLayers in config.js
    this.flow = { entry: null, doc: null, layers: null, state: 'none' };
    const still = matchMedia('(prefers-reduced-motion: reduce)');
    this.playing = !still.matches;
    still.addEventListener('change', () => { this.playing = !still.matches; this.showFlow(); });
    for (const r of document.querySelectorAll('input[name=field]')) r.addEventListener('change', () => { this.field = r.value; this.applyField(); app.schedule(); });
    for (const b of document.querySelectorAll('[data-layer]')) b.addEventListener('click', () => this.toggle(b.dataset.layer));
    $('flow-case').addEventListener('change', () => this.choose(app.flows[$('flow-case').selectedIndex]));
    $('flow-pause').addEventListener('click', () => { this.playing = !this.playing; this.showFlow(); });
    this.flowCases();
    this.applyField();
  }

  /** The 3D library is loaded after the numbers are on the page. Without WebGL2 the rest works on. */
  async open() {
    $('stage-message').textContent = 'Starting the 3D view';
    let library = null;
    try { library = await import('./view3d.js'); this.build(library); } catch (error) {
      console.warn('3D view unavailable:', error);
      const why = !library ? 'The files of the 3D view (js/view3d.js, js/vendor/three) could not be loaded.'
        : !document.createElement('canvas').getContext('webgl2') ? 'The 3D view needs WebGL2, which is not available here.' : `The 3D view could not start: ${error.message}.`;
      $('stage').classList.add('flat');
      $('stage-message').hidden = false;
      $('stage-message').textContent = `${why} The section plots, the map and the loads work without it.`;
      $('flow').hidden = $('flow-caption').hidden = $('compare').hidden = true;
      document.documentElement.classList.add('no-view'); // nothing on the page offers to show something there
    }
  }

  build({ WingView, slowdown }) {
    const { app } = this, { mesh } = app;
    this.slowdown = slowdown;
    const labels = mesh.stations.map((s, i) => {
      const element = h('span', `${i ? '' : 'η '}${s.eta.toFixed(2)}`);
      element.classList.toggle('on', i === app.state.station);
      element.addEventListener('click', () => app.select(i));
      $('station-labels').append(element);
      return { element, rank: [7, 6, 5, 4, 2, 1, 3][i], tip: i === 6, x: s.xLe + s.chord + 0.045, y: s.y, z: 0, edge: s.xLe + s.chord };
    });
    const arrow = h('span.stream', 'flow');
    $('station-labels').append(arrow);
    labels.push({ element: arrow, arrow: true, rank: 8, x: 0.085, y: -0.13, z: 0 });
    const buttons = [...document.querySelectorAll('[data-view]')];
    this.press = (name) => { for (const b of buttons) b.setAttribute('aria-pressed', String(b.dataset.view === name)); };
    this.view = new WingView($('canvas'), mesh, {
      labels, onProbe: (hit) => this.probe(hit), onTurn: () => this.press(null),
      // On wide screens the legend is at the top right and the camera buttons are at the top left, with room for the word "Extrapolation"
      // below them. The wing may use the whole width as long as it touches neither. On narrow screens the legend takes the full width and the
      // buttons are at the bottom.
      free: () => {
        const stage = $('stage').getBoundingClientRect(), box = (e) => { const q = e.getBoundingClientRect(); return { left: q.left - stage.left, right: q.right - stage.left, top: q.top - stage.top, bottom: q.bottom - stage.top }; };
        const over = box($('overlay')), views = box($('views')), flag = { left: views.left - 9, right: views.left + 112, top: 0, bottom: views.bottom + 42 };
        if (views.top > over.bottom) return { areas: [{ left: 0, right: 0, top: over.bottom, bottom: stage.height - views.top }], keep: [] };
        return { areas: [{ left: 0, right: 0, top: views.bottom, bottom: 4 }, { left: 0, right: 0, top: over.bottom, bottom: 4 }, { left: 0, right: stage.width - over.left, top: views.bottom, bottom: 4 }],
          keep: [{ left: over.left - 14, right: stage.width, top: 0, bottom: over.bottom + 9 }, { left: 0, right: views.right + 9, top: 0, bottom: views.bottom + 9 }, flag] };
      },
      onLost: (lost) => {
        $('stage-message').hidden = !lost;
        $('stage-message').textContent = 'The graphics context was lost. The plots below still work; the view returns when the browser restores it.';
      },
    });
    this.view.setSelected(app.state.station);
    $('stage-message').hidden = true;
    $('stage').classList.add('live');
    this.turn(this.turned); // again, now that the overlays have their size
    for (const b of buttons) b.addEventListener('click', () => this.turn(b.dataset.view));
    for (const b of document.querySelectorAll('[data-zoom]')) b.addEventListener('click', () => this.view.zoom(+b.dataset.zoom));
    $('interact').addEventListener('click', () => {
      const on = $('interact').getAttribute('aria-pressed') !== 'true';
      $('interact').setAttribute('aria-pressed', String(on));
      this.view.setTouch(on);
    });
    const scheme = () => {
      const ink = getComputedStyle($('stage')).color.match(/[\d.]+/g).slice(0, 3).map((v) => v / 255);
      this.view.setScheme(ink, ink[0] > 0.5);
    };
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', scheme);
    new MutationObserver(scheme).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    scheme();
    this.applyField();
    if (this.flow.state === 'ready') this.view.setFlow(this.flow.layers); // it was loaded before the 3D library
    this.showFlow();
    app.schedule();
  }

  /** One of the four views. Asked for before the 3D library is here, it is the first one. */
  turn(name) { this.turned = name; this.press?.(name); this.view?.setView(name); }

  // --- the two compared tests ------------------------------------------------------------------------------------------------------

  /** Two buttons above the wing, as soon as both conditions have flow layers. */
  pairButtons() {
    const { app } = this;
    this.pair = testPair(app.report).filter((c) => app.flows.some((f) => f.mach === c.mach && f.alpha === c.alpha)).map((c) => ({ ...c, button: h('button', { type: 'button', 'aria-pressed': 'false' }, h('b', `${c.angle}: `), c.word) }));
    if (this.pair.length !== 2 || $('stage').classList.contains('flat')) this.pair = [];
    $('compare').hidden = !this.pair.length;
    $('compare').replaceChildren(h('span', 'Simulation against wind tunnel'), h('div', this.pair.map((c) => c.button)));
    for (const c of this.pair) c.button.addEventListener('click', () => this.compare(c));
  }

  /** One of the two at once: its condition, the flow at the wall and the view from above. Returns its button. */
  compare({ mach, alpha }) {
    const entry = this.app.flows.find((f) => f.mach === mach && f.alpha === alpha);
    if (!entry) return null;
    for (const k of LAYERS) this.layers[k] = k === 'friction';
    this.choose(entry);
    this.turn('top');
    return this.pair.find((c) => c.mach === mach && c.alpha === alpha)?.button ?? null;
  }

  select(i) {
    document.querySelectorAll('#station-labels span').forEach((s, k) => s.classList.toggle('on', k === i));
    this.view?.setSelected(i);
  }

  // --- field on the wing ---------------------------------------------------------------------------------------------------------

  /** Colour table, limits and legend of the selected field. The title always takes two lines, so that the wing stays where it is. */
  applyField() {
    const { field } = this, limits = field === 'cp' ? CONFIG.limits.cp : field === 'diff' ? CONFIG.limits.diff : [0, this.app.sdLimit];
    const rgba = field === 'sd' ? table('acton', true) : table('vik'), [lo, hi] = limits, { values, digits } = legendTicks(lo, hi);
    this.view?.setMap(rgba);
    this.view?.setLimits(lo, hi);
    $('ramp').style.backgroundImage = gradient(rgba);
    const at = (v) => `left:${((100 * (v - lo)) / (hi - lo)).toFixed(2)}%`, n = 2 * (values.length - 1);
    $('ramp-ticks').replaceChildren(
      ...Array.from({ length: n + 1 }, (_, k) => h(k % 2 ? 'b' : 'b.major', { style: at(lo + ((hi - lo) * k) / n) })),
      ...values.map((v, k) => h('span', { style: at(v) }, `${k === 0 && lo < 0 ? '≤ ' : k === values.length - 1 ? '≥ ' : ''}${fix(v, digits)}`)));
    if (this.app.last) this.legend(this.app.last);
  }

  legend({ star, run }) {
    const { field, app: { band } } = this, [lo, hi] = CONFIG.limits.cp;
    $('legend-title').replaceChildren(...{
      cp: [h('span', 'Cp of the surrogate. White line on the wing: ', h('span.sym', `Cp* = ${fix(star, 3)}`), ', local Mach 1.')],
      sd: [h('span', `Half-width of the ${band.name}: error of the surrogate against CFD only, not against the tunnel.`)],
      diff: [h('span', `Cp of the surrogate minus Cp of this CFD run. ${run ? this.app.seen(run) : ''}`.trim())],
    }[field]);
    $('legend-star').hidden = field !== 'cp';
    $('legend-star').style.left = `${(100 * Math.min(1, Math.max(0, (star - lo) / (hi - lo)))).toFixed(2)}%`;
  }

  update(last) {
    const { p, run, star, status, alpha } = last, { mesh } = this.app;
    $('field-diff').disabled = !run;
    if (this.field === 'diff' && !run) { this.field = 'cp'; $('field-cp').checked = true; this.applyField(); }
    let shown = p.cp;
    if (this.field === 'sd') { shown = mesh.scratch; for (let v = 0; v < shown.length; v++) shown[v] = this.app.band.k * p.sd[v]; }
    if (this.field === 'diff') { shown = mesh.scratch; for (let v = 0; v < shown.length; v++) shown[v] = p.cp[v] - run.cp[v]; }
    this.view?.setFields(shown, p.cp, star, alpha);
    this.view?.setHatch(status === 'outside');
    $('stage-flag').hidden = status !== 'outside';
    this.legend(last);
    for (const c of this.pair) c.button.setAttribute('aria-pressed', String(c.mach === last.mach && c.alpha === last.alpha));
    this.showFlow();
  }

  probe(hit) {
    const box = $('probe'), { last, mesh } = this.app;
    if (!hit || !last) { box.hidden = true; return; }
    const at = (f) => hit.wa * f[hit.a] + hit.wb * f[hit.b] + hit.wc * f[hit.c];
    // Leading edge and chord are linear along the span: take them from the first and the last station.
    const [a, b] = [mesh.stations[0], mesh.stations.at(-1)], t = (hit.y - a.y) / (b.y - a.y), eta = (hit.y * a.eta) / a.y;
    const x = (hit.x - a.xLe - t * (b.xLe - a.xLe)) / (a.chord + t * (b.chord - a.chord));
    const band = last.status === 'outside' ? ', extrapolated' : ` ± ${(this.app.band.k * at(last.p.sd)).toFixed(3)}`; // the band is not calibrated outside the training range
    box.replaceChildren(h('span', `η ${eta.toFixed(2)}, x/c ${Math.min(1, Math.max(0, x)).toFixed(2)}, ${hit.up ? 'upper' : 'lower'}: Cp ${fix(at(last.p.cp), 3)}${band}${last.run ? `, CFD ${fix(at(last.run.cp), 3)}` : ''}`));
    box.hidden = false;
    // It changes to the other lower corner when it would cover the name of a station.
    const names = [...document.querySelectorAll('#station-labels span')].filter((e) => e.style.visibility !== 'hidden').map((e) => e.getBoundingClientRect());
    const covers = () => { const q = box.getBoundingClientRect(); return names.filter((n) => n.right > q.left && n.left < q.right && n.bottom > q.top && n.top < q.bottom).length; }, before = covers();
    if (before) { box.classList.toggle('left'); if (covers() >= before) box.classList.toggle('left'); }
  }

  // --- flow layers of a CFD solution -----------------------------------------------------------------------------------------------

  /** The list of cases has arrived, or there is none. */
  flowCases() {
    const { flows } = this.app, box = $('flow-case');
    box.replaceChildren(...(flows.length ? flows.map((f) => h('option', f.label ?? f.id)) : [h('option', 'no case yet')]));
    box.disabled = !flows.length;
    if (flows.length) {
      const at = this.app.last && flows.find((f) => f.mach === this.app.last.mach && f.alpha === this.app.last.alpha);
      this.flow.entry = at ?? flows[0];
      box.selectedIndex = flows.indexOf(this.flow.entry);
      // The page begins with the sonic surface of the first condition. It is a real solution or it stays off.
      if (!this.app.flowStandIn && this.atCase() && !navigator.connection?.saveData) {
        for (const k of CONFIG.startLayers) this.layers[k] = true;
        this.fetchFlow();
      }
    }
    this.pairButtons();
    this.showFlow();
  }

  /** A layer is switched. The first one that is switched on takes the page to the condition of the solution. */
  toggle(name) {
    const on = !this.layers[name];
    this.layers[name] = on;
    if (on && !this.atCase()) this.choose(this.flow.entry); else this.showFlow();
    if (on) this.fetchFlow();
  }

  choose(entry) {
    if (!entry) return;
    this.flow.entry = entry;
    if (!LAYERS.some((k) => this.layers[k])) for (const k of LAYERS) this.layers[k] = true;
    this.app.set(entry);
    this.fetchFlow();
  }

  atCase() { const { entry } = this.flow, { mach, alpha } = this.app.state; return Boolean(entry) && entry.mach === mach && entry.alpha === alpha; }

  async fetchFlow() {
    const { flow } = this, entry = flow.entry;
    if (!entry || flow.doc?.case_id === entry.id) return;
    flow.state = 'loading';
    this.showFlow();
    try {
      const loaded = await this.app.loadFlow(entry);
      if (flow.entry !== entry) return; // another one was chosen meanwhile
      Object.assign(flow, loaded, { state: 'ready' });
      this.view?.setFlow(flow.layers);
    } catch (e) { console.error(e); flow.state = 'failed'; flow.error = e.message; }
    this.showFlow();
  }

  /** Buttons, layers and caption follow the present condition: a solution is shown only at its own Mach number and angle. */
  showFlow() {
    const { flow, layers, app } = this, any = LAYERS.some((k) => layers[k]);
    // Moving onto another case with layers on shows that one.
    const other = any && !this.atCase() && app.last?.flow;
    if (other && other !== flow.entry) { flow.entry = other; this.fetchFlow(); return; }
    const ready = flow.state === 'ready' && flow.doc?.case_id === flow.entry?.id, on = any && ready && this.atCase();
    const shown = Object.fromEntries(LAYERS.map((k) => [k, on && layers[k] && Boolean(flow.layers[k])]));
    for (const b of document.querySelectorAll('[data-layer]')) {
      b.disabled = !app.flows.length;
      b.setAttribute('aria-pressed', String(layers[b.dataset.layer]));
    }
    if (flow.entry) $('flow-case').selectedIndex = app.flows.indexOf(flow.entry);
    const lines = shown.friction || shown.vortex;
    $('flow-pause').disabled = !lines;
    $('flow-pause').textContent = this.playing ? 'Pause' : 'Play';
    this.view?.showFlow(shown);
    $('ramp').classList.toggle('muted', shown.friction);
    this.view?.run(lines && this.playing);
    $('flow-caption').replaceChildren(...this.caption(any, on, shown));
  }

  caption(any, on, shown) {
    const { flow, app } = this, e = flow.entry;
    if (app.lost.flows) return [h('p', `The list of flow layers could not be loaded: ${app.lost.flows}`)];
    if (!app.flows.length) return [h('p.pending', 'Pending. The three layers show CFD solutions at stored conditions, not the surrogate. They can be switched on as soon as the flow files are there.')];
    if (!any) return [h('p.pending', 'Three layers from a CFD solution at one stored condition, not from the surrogate. Switching one on moves Mach number and angle to that condition.')];
    const where = `Mach ${fix(e.mach, 4)}, α ${fix(e.alpha, 2)}°`;
    if (flow.state === 'failed') return [h('p', `The flow layers of ${e.label ?? e.id} could not be loaded: ${flow.error}`)];
    if (!this.atCase()) {
      const back = h('button', { type: 'button' }, 'Go there');
      back.addEventListener('click', () => this.choose(e));
      return [h('p', `Hidden: the flow layers belong to the CFD solution at ${where}. `, back)];
    }
    if (!on) return [h('p', `Loading the flow layers at ${where}`)];
    const { doc } = flow, q = doc.stats ?? {}, has = (k) => Number.isFinite(q[k]), out = [], say = (name, ...text) => out.push(' ', h('b', `${name}:`), ' ', ...text);
    const model = { SA: 'Spalart–Allmaras' }[doc.turbulence_model] ?? doc.turbulence_model, invented = doc.stand_in || app.flowStandIn, star = cpStar(e.mach), line = app.last?.p.cp.some((v) => v < star);
    // What the layers are is always said; the explanation of each one opens on request. A figure is given only as finely as it is known.
    const what = [invented ? h('span.flag', 'Invented stand-in, not a solution') : h('b', 'The flow layers are a CFD solution, not the surrogate:'),
      ` ${doc.solver}, ${model}, grid ${String(doc.grid).toUpperCase()}, ${where}. The colours ${line ? 'and the white line ' : ''}on the wing are the surrogate’s.`];
    if (shown.sonic) say('Sonic surface', `supersonic inside${has('mach_max') ? `, up to Mach ${fix(q.mach_max, 2)}` : ''}; its rear end is the shock.`,
      has('sonic_area_percent') ? ` The pressure is below the critical value on ${fix(q.sonic_area_percent, 0)} % of the upper surface.` : '',
      has('sonic_height_max_chord') ? ` Highest point: ${fix(q.sonic_height_max_chord, q.sonic_height_max_chord < 1 ? 2 : 1)} chord.` : '',
      has('shock_merge_eta') ? ` The front and the rear shock join near ${fix(100 * q.shock_merge_eta, 0)} % of the span.` : '');
    else if (this.layers.sonic && !flow.layers.sonic) say('Sonic surface', 'none, the flow is subsonic everywhere.');
    if (shown.friction) say('Surface lines', 'direction of the wall shear; they meet at separation and part at reattachment.', has('cf_reversed_percent') ? ` The shear points upstream on ${fix(q.cf_reversed_percent, 1)} % of the upper surface.` : '');
    if (shown.vortex) say('Tip vortex', 'air that rolls up behind the tip. Denser lines have lost more total pressure', has('p0_core') ? `; ${fix(q.p0_core, 2)} of it is left in the core just behind the tip.` : '.');
    if (shown.friction || shown.vortex) say('Pulses', `slowed about ${(100 * Math.round(this.slowdown(e.mach) / 100)).toLocaleString('en-GB')} times`,
      shown.friction && doc.settings?.friction_time_speed ? `; on the surface, where the air stands still, they run at ${doc.settings.friction_time_speed}.` : '.');
    const was = $('flow-caption').querySelector?.('details')?.open;
    return [h('p', ...what), out.length ? h('details', { open: was }, h('summary', 'What the layers show'), h('p', ...out)) : ''];
  }
}
