// The 3D wing: surface, outline, sonic line and flow layers. Drawn when something changes, and continuously only while flow lines move.
// Scalars are sent per vertex and coloured in the fragment shader, so colour is looked up after interpolation.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { contour } from './physics.js';
import { FlowLayers } from './flow3d.js';
import { placeOf, positionOf, wayTo, along } from './glide.js';

const SURFACE_VERTEX = /* glsl */ `
  attribute float aField;
  varying float vField;
  varying float vY;
  varying vec3 vNormal;
  void main() {
    vField = aField;
    vY = position.y;
    vNormal = normal;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }`;

const SURFACE_FRAGMENT = /* glsl */ `
  uniform sampler2D uMap;
  uniform vec2 uLimits;
  uniform float uStations[7];
  uniform int uSelected;
  uniform vec3 uInside;
  uniform float uPixel;     // device pixels per CSS pixel
  uniform float uHatch;     // 1 where the prediction is an extrapolation
  uniform float uStationInk;
  uniform float uMute;      // share of a light veil over the colours while flow lines are on the wing; the legend gets the same
  uniform float uVeil;      // its grey
  varying float vField;
  varying float vY;
  varying vec3 vNormal;

  // Coverage of a line of constant screen width where v == level.
  float line(float v, float g, float level, float halfWidth) {
    if (g < 1e-7) return 0.0;
    return 1.0 - smoothstep(halfWidth - 0.5, halfWidth + 0.5, abs(v - level) / g);
  }

  void main() {
    float gY = fwidth(vY); // derivatives must be taken outside branches and loops
    if (!gl_FrontFacing) { gl_FragColor = vec4(uInside, 1.0); return; }
    float t = clamp((vField - uLimits.x) / (uLimits.y - uLimits.x), 0.0, 1.0);
    vec3 colour = texture2D(uMap, vec2((t * 255.0 + 0.5) / 256.0, 0.5)).rgb;
    // Weak shading only: at most 10 % darkening, so the colour still reads against the legend.
    vec3 n = normalize(vNormal);
    if (vField > 1e6) colour = vec3(0.55); // a vertex without a valid value, see setFields
    colour *= 0.90 + 0.10 * smoothstep(-0.2, 0.9, abs(n.z) * 0.8 + max(0.0, -n.x) * 0.5);

    colour = mix(colour, vec3(uVeil), uMute);

    // Extrapolation: sparse diagonal lines, fixed to the screen, dark with a light edge.
    if (uHatch > 0.5) {
      float d = mod(gl_FragCoord.x + gl_FragCoord.y, 13.0 * uPixel) / uPixel;
      colour = mix(colour, vec3(1.0), 0.55 * (1.0 - smoothstep(1.2, 1.9, abs(d - 6.5))));
      colour = mix(colour, vec3(0.05, 0.06, 0.06), 0.80 * (1.0 - smoothstep(0.35, 1.0, abs(d - 6.5))));
    }

    // Station lines: one dark line with a light casing, the same on every colour.
    for (int i = 0; i < 7; i++) {
      float w = (i == uSelected ? 1.5 : 0.6) * uPixel;
      colour = mix(colour, vec3(1.0), 0.75 * uStationInk * line(vY, gY, uStations[i], w + 0.9 * uPixel));
      colour = mix(colour, vec3(0.05, 0.06, 0.06), uStationInk * line(vY, gY, uStations[i], w));
    }
    gl_FragColor = vec4(colour, 1.0);
  }`;

const OUTLINE_VERTEX = /* glsl */ `
  uniform vec2 uViewport;
  uniform float uWidth;
  void main() {
    vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    vec4 q = projectionMatrix * modelViewMatrix * vec4(position + normal * 0.01, 1.0);
    vec2 d = (q.xy / q.w - p.xy / p.w) * uViewport;
    float l = length(d);
    if (l > 1e-5) p.xy += (d / l) * uWidth * 2.0 / uViewport * p.w;
    p.z += 0.0004 * p.w;
    gl_Position = p;
  }`;

// One instance per segment of the sonic line: a quad of constant width on the screen.
const LINE_VERTEX = /* glsl */ `
  attribute vec3 aStart;
  attribute vec3 aEnd;
  uniform vec2 uViewport;
  uniform float uHalf;
  void main() {
    vec4 a = projectionMatrix * modelViewMatrix * vec4(aStart, 1.0);
    vec4 b = projectionMatrix * modelViewMatrix * vec4(aEnd, 1.0);
    vec2 d = (b.xy / b.w - a.xy / a.w) * uViewport;
    float l = length(d);
    d = l > 1e-4 ? d / l : vec2(1.0, 0.0);
    vec4 p = mix(a, b, position.x);
    vec2 shift = vec2(-d.y, d.x) * position.y + d * (position.x - 0.5); // half a width longer at each end
    p.xy += shift * uHalf * 2.0 / uViewport * p.w;
    p.z -= 0.00002 * p.w;
    gl_Position = p;
  }`;

const VIEWS = { // direction from the wing to the camera; x downstream, y outboard, z up
  oblique: [0.72, -0.3, 1.25],
  top: [0.0015, 0, 1],
  bottom: [0.0015, 0, -1],
  wake: [0.86, 0.52, 0.5], // from behind, outboard and above: the vortex runs towards the eye
};
const WAKE_LENGTH = 0.62;   // metres of the vortex behind the tip that the camera makes room for
const TIP = [[0.36, 0.62, 0], [1.0, 0.62, 0], [0.69, 1.2, 0], [1.15, 1.2, 0.05], [1.78, 1.2, 0.08], [1.78, 1.04, 0]]; // what the wake view frames
const MUTE = 0.42, VEIL_DARK = 0.8; // the same values are in app.css at .ramp.muted
const RATE = 0.45;          // travel time, in c_ref / U_inf, that passes in one second on the screen

export class WingView {
  constructor(canvas, mesh, { labels, onProbe, onLost, onTurn, free }) {
    this.canvas = canvas;
    this.mesh = mesh;
    this.labels = labels; // [{ element, x, y, z }], placed over the canvas after each draw
    this.onProbe = onProbe;
    this.free = free; // () => { areas, keep }: areas to fill, in pixels from the edges of the picture, and rectangles the wing must not touch, in pixels from its top left corner
    this.queued = false;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(24, 1, 0.1, 40);
    this.camera.up.set(0, 0, 1);

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(mesh.positions, 3));
    geometry.setAttribute('normal', new THREE.BufferAttribute(mesh.normals, 3));
    this.field = new THREE.BufferAttribute(new Float32Array(mesh.nVertices), 1).setUsage(THREE.DynamicDrawUsage);
    geometry.setAttribute('aField', this.field);
    geometry.setIndex(new THREE.BufferAttribute(outwardIndices(mesh), 1));
    geometry.computeBoundingBox();
    this.box = geometry.boundingBox;

    this.map = new THREE.DataTexture(new Uint8Array(1024), 256, 1, THREE.RGBAFormat);
    this.map.minFilter = this.map.magFilter = THREE.LinearFilter;
    const stations = mesh.stations.map((q) => q.y);
    this.uniforms = {
      uMap: { value: this.map }, uLimits: { value: new THREE.Vector2(-1, 1) }, uStations: { value: stations }, uSelected: { value: 2 },
      uInside: { value: new THREE.Vector3(0.5, 0.5, 0.5) }, uPixel: { value: 1 }, uHatch: { value: 0 }, uStationInk: { value: 1 }, uMute: { value: 0 }, uVeil: { value: 1 },
    };
    this.outline = { uViewport: { value: new THREE.Vector2(1, 1) }, uWidth: { value: 1.5 }, uInk: { value: new THREE.Vector3() } };
    this.surface = new THREE.Mesh(geometry, new THREE.ShaderMaterial({
      uniforms: this.uniforms, vertexShader: SURFACE_VERTEX, fragmentShader: SURFACE_FRAGMENT, side: THREE.DoubleSide,
      polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, // keeps the lines on the surface in front
    }));
    const hull = new THREE.Mesh(geometry, new THREE.ShaderMaterial({
      uniforms: this.outline, vertexShader: OUTLINE_VERTEX, side: THREE.BackSide,
      fragmentShader: 'uniform vec3 uInk; void main() { gl_FragColor = vec4(uInk, 1.0); }',
    }));
    this.flow = new FlowLayers(stations);
    this.scene.add(hull, this.surface, ...this.buildSonicLine(), this.flow.group);

    // Free-stream arrow beside the root. It turns with the angle of attack.
    this.arrowMaterial = new THREE.MeshBasicMaterial();
    this.arrow = new THREE.Group();
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, 0.2, 10), this.arrowMaterial);
    shaft.rotation.z = -Math.PI / 2;
    const head = new THREE.Mesh(new THREE.ConeGeometry(0.015, 0.05, 16), this.arrowMaterial);
    head.rotation.z = -Math.PI / 2;
    head.position.x = 0.12;
    this.arrow.add(shaft, head);
    this.arrow.position.set(0.24, -0.13, 0);
    this.scene.add(this.arrow);

    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enablePan = false;
    this.controls.enableZoom = false; // wheel zoom only after a press inside the view, so the page can scroll
    this.controls.minDistance = 1.2;
    this.controls.maxDistance = 14;
    this.controls.addEventListener('start', () => { this.way = null; }); // the reader takes over
    this.controls.addEventListener('change', () => { this.moved = true; if (!this.placing) onTurn(); this.request(); });
    canvas.addEventListener('pointerdown', () => { this.controls.enableZoom = true; });
    canvas.addEventListener('pointerleave', () => { this.controls.enableZoom = false; onProbe(null); });
    this.setTouch(false);

    this.ray = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this.probeQueued = false;
    canvas.addEventListener('pointermove', (e) => {
      if (e.buttons || e.pointerType === 'touch') return;
      this.pointer.set((2 * e.offsetX) / canvas.clientWidth - 1, 1 - (2 * e.offsetY) / canvas.clientHeight);
      if (this.probeQueued) return;
      this.probeQueued = true;
      requestAnimationFrame(() => { this.probeQueued = false; this.probe(); });
    });

    canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); this.lost = true; onLost(true); });
    canvas.addEventListener('webglcontextrestored', () => { this.lost = false; onLost(false); this.request(); });

    // Moving flow lines cost power: they rest while the view is off the screen.
    this.running = false;
    this.visible = true;
    new IntersectionObserver(([e]) => { this.visible = e.isIntersecting; if (this.visible) this.request(); }).observe(canvas);

    this.point = new THREE.Vector3();
    this.draw = this.draw.bind(this);
    this.viewName = 'oblique';
    this.resizer = new ResizeObserver(() => this.resize());
    this.resizer.observe(canvas.parentElement);
    this.resize();
  }

  /** White line with a dark edge, visible on every colour. The buffers hold one segment per triangle at most. */
  buildSonicLine() {
    const quad = new THREE.InstancedBufferGeometry();
    quad.setAttribute('position', new THREE.BufferAttribute(new Float32Array([0, -1, 0, 1, -1, 0, 1, 1, 0, 0, 1, 0]), 3));
    quad.setIndex([0, 1, 2, 0, 2, 3]);
    this.sonic = ['aStart', 'aEnd'].map((name) => {
      const a = new THREE.InstancedBufferAttribute(new Float32Array(3 * this.mesh.nTriangles), 3).setUsage(THREE.DynamicDrawUsage);
      quad.setAttribute(name, a);
      return a;
    });
    quad.instanceCount = 0;
    this.sonicGeometry = quad;
    this.sonicWidths = [];
    return [[2.3, '0.05'], [1.1, '1.0']].map(([width, grey], i) => {
      const uHalf = { value: width };
      this.sonicWidths.push([uHalf, width]);
      const line = new THREE.Mesh(quad, new THREE.ShaderMaterial({
        uniforms: { uViewport: this.outline.uViewport, uHalf }, vertexShader: LINE_VERTEX, side: THREE.DoubleSide, depthWrite: false,
        fragmentShader: `void main() { gl_FragColor = vec4(vec3(${grey}), 1.0); }`,
      }));
      line.frustumCulled = false;
      line.renderOrder = 1 + i;
      return line;
    });
  }

  /** On touch screens the page scrolls past the view until the reader turns interaction on. */
  setTouch(on) {
    this.canvas.style.touchAction = on ? 'none' : 'pan-y pinch-zoom';
    this.controls.enabled = on || !matchMedia('(pointer: coarse)').matches;
  }

  setMap(rgba) { this.map.image.data.set(rgba); this.map.needsUpdate = true; this.request(); }
  setLimits(lo, hi) { this.uniforms.uLimits.value.set(lo, hi); this.request(); }
  setSelected(i) { this.uniforms.uSelected.value = i; this.request(); }
  setHatch(on) { this.uniforms.uHatch.value = on ? 1 : 0; this.request(); }

  setFields(field, cp, cpStar, alphaDeg) {
    const out = this.field.array;
    for (let v = 0; v < out.length; v++) out[v] = Number.isFinite(field[v]) ? field[v] : 1e9; // the shader paints these grey
    this.field.needsUpdate = true;
    const [start, end] = this.sonic, n = contour(this.mesh.indices, this.mesh.positions, cp, cpStar, start.array, end.array);
    this.sonicGeometry.instanceCount = n;
    for (const a of this.sonic) { a.clearUpdateRanges(); a.addUpdateRange(0, 3 * n); a.needsUpdate = n > 0; }
    this.arrow.rotation.y = (-alphaDeg * Math.PI) / 180;
    this.request();
  }

  // --- flow layers -----------------------------------------------------------------------------------------------------------

  setFlow(flow) { this.flow.setCase(flow); this.request(); }

  showFlow(which) {
    const room = () => `${Boolean(this.flow.box && this.flow.shown.vortex)}${Boolean(this.flow.outline && this.flow.shown.sonic)}`, before = this.room;
    this.flow.show(which);
    this.room = room();
    const lines = which.friction && this.flow.layers.friction; // they take over the surface
    this.uniforms.uStationInk.value = lines ? 0.35 : 1;
    this.uniforms.uMute.value = lines ? MUTE : 0;
    if (this.room !== before && !this.moved) this.glide(this.viewName); // make room for the vortex and the sonic surface
    this.request();
  }

  /** Start or stop the pulses. A stopped view still shows the direction: every pulse has a head and a tail. */
  run(on) { this.running = on; this.last = 0; this.request(); }

  /** ink: colour of the outline as three values from 0 to 1. */
  setScheme(ink, dark) {
    this.outline.uInk.value.set(...ink);
    this.arrowMaterial.color.setRGB(...ink, THREE.SRGBColorSpace);
    this.flow.setScheme(dark);
    this.uniforms.uVeil.value = dark ? VEIL_DARK : 1;
    this.request();
  }

  resize() {
    const w = this.canvas.parentElement.clientWidth, h = this.canvas.parentElement.clientHeight;
    if (!w || !h) return;
    const ratio = Math.min(devicePixelRatio || 1, w < 600 ? 1.5 : 2), size = [w, h, ratio].join();
    if (size === this.size) return;
    this.size = size;
    this.renderer.setPixelRatio(ratio);
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.outline.uViewport.value.set(w * ratio, h * ratio);
    this.outline.uWidth.value = 1.3 * ratio;
    this.uniforms.uPixel.value = ratio;
    this.flow.setSize(w, h, ratio);
    for (const [uHalf, width] of this.sonicWidths) uHalf.value = 0.9 * ratio * width;
    if (this.moved) { this.camera.updateProjectionMatrix(); this.request(); } else this.setView(this.viewName);
  }

  /** Point the camera along a named direction and fit the wing, and the vortex if it is on, between the controls on the canvas. */
  setView(name) {
    this.viewName = name;
    this.way = null;
    const direction = new THREE.Vector3(...VIEWS[name]).normalize(), { min, max } = this.box;
    const target = new THREE.Vector3().addVectors(min, max).multiplyScalar(0.5);
    // Points that must be on the picture: the edge of the wing, or its outer part in the wake view, and what the flow layers add.
    const edge = name === 'wake' ? TIP : [[min.x, min.y], [0.691, max.y], [max.x, max.y], [0.81, min.y]].flatMap(([x, y]) => [[x, y, min.z], [x, y, max.z]]);
    const points = edge.map((p) => new THREE.Vector3(...p));
    if (name !== 'wake') points.push(new THREE.Vector3(0.06, -0.17, 0)); // the flow arrow
    if (name !== 'wake' && this.flow.box && this.flow.shown.vortex) {
      const q = this.flow.box, x = Math.min(q.max.x, max.x + WAKE_LENGTH);
      points.push(new THREE.Vector3(x, q.min.y, q.max.z), new THREE.Vector3(x, q.max.y, q.min.z));
    }
    if (this.flow.shown.sonic && this.flow.outline) points.push(...this.flow.outline);
    // The legend and the buttons leave some rectangles free. Of the pictures that fill one of them and touch neither, the one with the largest wing is taken.
    const { areas, keep } = this.free(), along = ([ax, ay], [bx, by]) => Array.from({ length: 25 }, (_, i) => new THREE.Vector3(ax + ((bx - ax) * i) / 24, ay + ((by - ay) * i) / 24, 0));
    const rim = name === 'wake' ? [[0.36, 0.62], [0.691, max.y], [max.x, max.y], [1.0, 0.62]] : [[0, 0], [0.691, max.y], [max.x, max.y], [0.81, 0]];
    const all = [...points, ...rim.flatMap((p, i) => along(p, rim[(i + 1) % 4]))], cam = this.camera;
    const best = areas.map((area) => this.clear(all, this.fit(points, target, direction, area), direction, keep)).sort((p, q) => p.touches - q.touches || p.distance - q.distance)[0];
    cam.position.copy(best.target).addScaledVector(direction, best.distance);
    cam.lookAt(best.target);
    cam.updateMatrixWorld();
    target.copy(best.target);
    this.controls.target.copy(target);
    this.placing = true;
    this.controls.update();
    this.placing = this.moved = false;
    this.arrow.visible = name !== 'wake';
    this.request();
  }

  /** The same, but the camera travels there from where it is, or from beside the view when the page opens. It jumps for readers who want less motion. */
  glide(name, opening = false) {
    const place = () => placeOf(this.camera.position.toArray(), this.controls.target.toArray()), now = performance.now(), { way } = this, here = place();
    this.setView(name);
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    this.way = wayTo(place(), opening ? null : here, now, way);
    this.follow(now);
  }

  follow(now) {
    const place = along(this.way, now);
    this.controls.target.fromArray(place.target);
    this.camera.position.fromArray(positionOf(place));
    this.placing = true;
    this.controls.update();
    this.placing = this.moved = false;
    if (place.done) this.way = null;
    this.request();
  }

  /** Move the picture sideways, from the middle outwards, and the camera away in small steps, until no point lies in one of the rectangles. */
  clear(points, { target, distance }, direction, keep) {
    const cam = this.camera, w = this.canvas.clientWidth || 1, h = this.canvas.clientHeight || 1, aside = new THREE.Vector3();
    const place = (t, d) => { cam.position.copy(t).addScaledVector(direction, d); cam.lookAt(t); cam.updateMatrixWorld(); };
    const pixels = () => points.map((p) => { const q = this.point.copy(p).project(cam); return [((q.x + 1) * w) / 2, ((1 - q.y) * h) / 2]; });
    const touches = () => pixels().some(([x, y]) => keep.some((k) => x > k.left && x < k.right && y > k.top && y < k.bottom));
    for (let d = distance; keep.length && d < 2.2 * distance; d *= 1.03) {
      place(target, d);
      aside.setFromMatrixColumn(cam.matrixWorld, 0);
      const xs = pixels().map((p) => p[0]), [x0, x1] = [Math.min(...xs), Math.max(...xs)], middle = w / 2 - (x0 + x1) / 2, most = Math.max(0, (w - x1 + x0) / 2 - 16), metres = (2 * d * Math.tan((cam.fov * Math.PI) / 360)) / h;
      for (let k = 0; k <= 24; k++) {
        const t = target.clone().addScaledVector(aside, -(middle + ((k % 2 ? -1 : 1) * most * Math.ceil(k / 2)) / 12) * metres);
        place(t, d);
        if (!touches()) return { target: t, distance: d, touches: 0 };
      }
    }
    return { target, distance, touches: keep.length ? 1 : 0 };
  }

  /** Target and distance of the camera for which the points fill 86 % of a rectangle of the picture, given in pixels from its edges. */
  fit(points, start, direction, { left, right, top, bottom }) {
    const cam = this.camera, w = this.canvas.clientWidth || 1, h = this.canvas.clientHeight || 1, target = start.clone();
    const [l, r, t, b] = [(2 * left) / w - 1, 1 - (2 * right) / w, 1 - (2 * top) / h, (2 * bottom) / h - 1];
    let distance = 4;
    for (let pass = 0; pass < 7; pass++) {
      cam.position.copy(target).addScaledVector(direction, distance);
      cam.lookAt(target);
      cam.updateProjectionMatrix();
      cam.updateMatrixWorld();
      let x0 = 9, x1 = -9, y0 = 9, y1 = -9;
      for (const c of points) {
        const p = this.point.copy(c).project(cam);
        x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y);
      }
      const depth = target.clone().project(cam).z;
      target.copy(this.point.set((x0 + x1 - l - r) / 2, (y0 + y1 - t - b) / 2, depth).unproject(cam));
      distance *= Math.max((x1 - x0) / Math.max(0.3, r - l), (y1 - y0) / Math.max(0.3, t - b)) / 0.86;
    }
    return { target, distance };
  }

  zoom(factor) {
    this.way = null;
    const offset = this.camera.position.clone().sub(this.controls.target).multiplyScalar(factor);
    offset.clampLength(this.controls.minDistance, this.controls.maxDistance);
    this.camera.position.copy(this.controls.target).add(offset);
    this.placing = true;
    this.controls.update();
    this.placing = false;
    this.request();
  }

  probe() {
    this.ray.setFromCamera(this.pointer, this.camera);
    const hit = this.ray.intersectObject(this.surface, false)[0];
    if (!hit) { this.onProbe(null); return; }
    const { a, b, c } = hit.face, bary = hit.barycoord;
    this.onProbe({ a, b, c, wa: bary.x, wb: bary.y, wc: bary.z, x: hit.point.x, y: hit.point.y, z: hit.point.z, up: hit.face.normal.z >= 0 });
  }

  request() {
    if (this.queued || this.lost) return;
    this.queued = true;
    requestAnimationFrame(this.draw);
  }

  draw(now = performance.now()) {
    this.queued = false;
    if (this.way) this.follow(now);
    const moving = this.running && this.visible && this.flow.moving;
    if (moving) {
      if (this.last) this.flow.uniforms.uClock.value += (Math.min(100, now - this.last) / 1000) * (RATE / this.flow.uniforms.uPeriod.value);
      this.last = now;
      this.frames = (this.frames ?? 0) + 1;
    } else this.last = 0;
    const far = this.camera.position.distanceTo(this.controls.target);
    this.flow.setScale(this.canvas.clientHeight / (2 * Math.tan((this.camera.fov * Math.PI) / 360) * far));
    this.renderer.render(this.scene, this.camera);
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    // Labels come in the order of their importance, the enlarged station first. One that would touch another stays away,
    // and so does the outermost while the vortex lines run through it.
    const placed = [];
    for (const l of [...this.labels].sort((p, q) => rank(q) - rank(p))) {
      const at = (px) => { const p = this.point.set(px, l.y, l.z).project(this.camera); return [((p.x + 1) * w) / 2, ((1 - p.y) * h) / 2]; };
      let [x, y] = at(l.x);
      if (l.edge !== undefined) { // clear of the trailing edge, however small the wing is on the screen
        const [ex, ey] = at(l.edge), dx = x - ex, dy = y - ey, k = Math.max(1, Math.min(24 / Math.abs(dx || 1e-3), 14 / Math.abs(dy || 1e-3)));
        if (k < 20) { x = ex + k * dx; y = ey + k * dy; }
      }
      const show = !(l.arrow && !this.arrow.visible) && !(l.tip && this.flow.shown.vortex && !l.element.classList.contains('on')) && !placed.some(([a, b]) => Math.abs(a - x) < 34 && Math.abs(b - y) < 17);
      l.element.style.visibility = show ? '' : 'hidden';
      if (!show) continue;
      placed.push([x, y]);
      l.element.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%)`;
    }
    if (moving) this.request();
  }

  /** For tests: mean time of one frame in ms, with a read-back that makes the graphics card finish it. */
  measure(n = 60) {
    const gl = this.renderer.getContext(), pixel = new Uint8Array(4), t0 = performance.now();
    for (let i = 0; i < n; i++) {
      this.flow.uniforms.uClock.value += 0.01;
      this.renderer.render(this.scene, this.camera);
      gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
    }
    return (performance.now() - t0) / n;
  }
}

const rank = (l) => (l.element.classList.contains('on') ? 9 : l.rank);

/** How much slower the pulses run than the flow: one second on the screen is RATE x c_ref / U_inf of the flow. */
export const slowdown = (mach, tInf = 300, cRef = 0.649749) => (mach * Math.sqrt(1.4 * 287.05 * tInf)) / (RATE * cRef);

/** Index array wound so that front faces point into the fluid, whatever the file's winding. */
function outwardIndices(mesh) {
  const { indices, positions: p, normals: n } = mesh;
  let vote = 0;
  const step = 3 * Math.max(1, Math.floor(indices.length / 3 / 500));
  for (let t = 0; t < indices.length; t += step) {
    const a = 3 * indices[t], b = 3 * indices[t + 1], c = 3 * indices[t + 2];
    const ux = p[b] - p[a], uy = p[b + 1] - p[a + 1], uz = p[b + 2] - p[a + 2];
    const wx = p[c] - p[a], wy = p[c + 1] - p[a + 1], wz = p[c + 2] - p[a + 2];
    vote += Math.sign((uy * wz - uz * wy) * n[a] + (uz * wx - ux * wz) * n[a + 1] + (ux * wy - uy * wx) * n[a + 2]);
  }
  const Type = mesh.nVertices < 65536 ? Uint16Array : Uint32Array, out = Type.from(indices);
  if (vote < 0) for (let t = 0; t < out.length; t += 3) { const q = out[t]; out[t] = out[t + 1]; out[t + 1] = q; }
  return out;
}
