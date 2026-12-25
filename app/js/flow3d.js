// The flow layers of a CFD solution in the 3D view: sonic surface, surface flow lines and tip vortex.
// Lines are ribbons of constant width on the screen, one instanced quad per segment, joined without gaps or overlaps.
import * as THREE from 'three';
import { SPACING, FLOATS, levels, segments } from './lines.js';

const RIBBON_VERTEX = /* glsl */ `
  attribute vec3 aPrev;
  attribute vec3 aStart;
  attribute vec3 aEnd;
  attribute vec3 aNext;
  attribute vec4 aData;     // travel time at both ends, scalar at both ends
  attribute float aPhase;   // level of the line + phase of its pulses, see levels()
  uniform vec2 uViewport;   // device pixels
  uniform vec3 uShow;       // strength of the lines of each level
  uniform float uHalf;      // half-width of the quad, device pixels
  varying float vAcross;
  varying float vTime;
  varying float vScalar;
  varying float vPhase;
  varying float vShow;
  vec2 onScreen(vec4 p) { return 0.5 * uViewport * p.xy / p.w; }
  void main() {
    mat4 m = projectionMatrix * modelViewMatrix;
    bool first = position.x < 0.5;
    vec4 a = m * vec4(aStart, 1.0), b = m * vec4(aEnd, 1.0), q = m * vec4(first ? aPrev : aNext, 1.0);
    vec2 along = onScreen(b) - onScreen(a), beside = first ? onScreen(a) - onScreen(q) : onScreen(q) - onScreen(b);
    float l = length(along), k = length(beside);
    along = l > 1e-4 ? along / l : vec2(1.0, 0.0);
    beside = k > 1e-4 ? beside / k : along;
    vec2 t = along + beside;
    t = dot(t, t) > 1e-4 ? normalize(t) : along;
    vec2 n = vec2(-t.y, t.x);
    float mitre = 1.0 / max(dot(n, vec2(-along.y, along.x)), 0.4);
    vec4 p = first ? a : b;
    p.xy += n * position.y * uHalf * mitre * 2.0 / uViewport * p.w;
    p.z -= 0.00003 * p.w;
    vAcross = position.y * uHalf;
    vTime = first ? aData.x : aData.y;
    vScalar = first ? aData.z : aData.w;
    vPhase = fract(aPhase);
    vShow = aPhase < 1.0 ? uShow.x : aPhase < 2.0 ? uShow.y : uShow.z;
    gl_Position = vShow < 0.02 ? vec4(2.0, 2.0, 2.0, 1.0) : p; // outside the picture: nothing to draw
  }`;

// A pulse runs along each line with the travel time of the flow: a bright head and a fading tail behind it.
const PULSE = /* glsl */ `
  uniform float uClock;
  uniform float uPeriod;
  uniform float uPixel;     // device pixels per CSS pixel
  varying float vAcross;
  varying float vTime;
  varying float vScalar;
  varying float vPhase;
  varying float vShow;
  float ribbon(float halfWidth) { return clamp(halfWidth + 0.5 - abs(vAcross), 0.0, 1.0); }
  float pulse() {
    float phase = vTime / uPeriod - uClock + vPhase, g = fwidth(phase), f = fract(phase);
    float body = smoothstep(0.35, 0.98, f);
    body *= body * (1.0 - smoothstep(1.0 - clamp(1.5 * g, 0.01, 0.3), 1.0, f));
    return body * (1.0 - smoothstep(0.2, 0.45, g)); // where pulses would be closer than a few pixels the line stays even
  }`;

// Surface lines: a hair line, and on it a pulse that grows from its tail to a dark head. The colours of the wing are paler
// while the lines are on (uMute in view3d.js), so the pulses show on all of them.
const FRICTION_FRAGMENT = /* glsl */ `${PULSE}
  uniform float uWeight;
  void main() {
    float p = pulse(), a = max(0.40 * ribbon(0.42 * uWeight * uPixel), mix(0.40, 0.96, p) * ribbon(mix(0.42, 1.25, p) * uWeight * uPixel)) * vShow;
    if (a < 0.004) discard;
    gl_FragColor = vec4(vec3(0.02, 0.05, 0.06) * a, a);
  }`;

// Vortex lines: ink against the ground of the stage. The more total pressure is lost, the denser and wider the line.
const VORTEX_FRAGMENT = /* glsl */ `${PULSE}
  uniform vec3 uFaint;
  uniform vec3 uStrong;
  uniform float uLowest;    // total pressure ratio drawn at full strength
  void main() {
    float loss = clamp((1.0 - vScalar) / max(1.0 - uLowest, 1e-3), 0.0, 1.0), p = pulse();
    vec3 colour = mix(uFaint, uStrong, sqrt(loss));
    float width = mix(0.6, 1.25, loss) + 0.9 * p, alpha = max(mix(0.42, 0.95, loss), p);
    vec4 c = vec4(mix(colour, uStrong, 0.7 * p), 1.0) * ribbon(width * uPixel) * alpha;
    if (c.a < 0.004) discard;
    gl_FragColor = c;
  }`;

const SONIC_VERTEX = /* glsl */ `
  varying vec3 vNormal;
  varying vec3 vView;
  varying float vY;
  void main() {
    vec4 p = modelViewMatrix * vec4(position, 1.0);
    vNormal = normalMatrix * normal;
    vView = -p.xyz;
    vY = position.y;
    gl_Position = projectionMatrix * p;
  }`;

// A clear shell: thin where it faces the eye, denser at its rim. Fine lines cut it at the seven tunnel stations and show its height there.
const SONIC_FRAGMENT = /* glsl */ `
  uniform vec3 uTint;
  uniform vec3 uCut;
  uniform float uFace;
  uniform float uRim;
  uniform float uShine;
  uniform float uPixel;
  uniform float uStations[7];
  varying vec3 vNormal;
  varying vec3 vView;
  varying float vY;
  void main() {
    float g = fwidth(vY);
    vec3 n = normalize(vNormal), v = normalize(vView), l = normalize(vec3(-0.35, 0.8, 0.55));
    float c = dot(n, v);
    if (c < 0.0) { n = -n; c = -c; }
    float rim = pow(1.0 - c, 2.0), lit = 0.5 + 0.5 * dot(n, l), shine = pow(max(dot(n, normalize(l + v)), 0.0), 48.0);
    float alpha = mix(uFace, uRim, rim) + uShine * shine;
    vec3 colour = uTint * (0.62 + 0.5 * lit) + 0.55 * shine;
    float cut = 0.0;
    for (int i = 0; i < 7; i++) cut = max(cut, 1.0 - smoothstep(0.55 * uPixel, 1.25 * uPixel, abs(vY - uStations[i]) / max(g, 1e-7)));
    colour = mix(colour, uCut, 0.75 * cut);
    alpha = mix(alpha, max(alpha, 0.62), cut);
    gl_FragColor = vec4(colour * alpha, alpha);
  }`;

/** The three layers of one CFD solution. */
export class FlowLayers {
  constructor(stations) {
    this.group = new THREE.Group();
    this.uniforms = { uViewport: { value: new THREE.Vector2(1, 1) }, uPixel: { value: 1 }, uClock: { value: 0 }, uPeriod: { value: 0.85 }, uHalf: { value: 4 }, uShow: { value: new THREE.Vector3(1, 1, 1) } };
    this.frictionLook = { uShow: { value: new THREE.Vector3(1, 1, 1) }, uWeight: { value: 1 } };
    this.vortexLook = { uFaint: { value: new THREE.Vector3() }, uStrong: { value: new THREE.Vector3() }, uLowest: { value: 0.8 } };
    this.sonicLook = { uTint: { value: new THREE.Vector3() }, uCut: { value: new THREE.Vector3() }, uFace: { value: 0.1 }, uRim: { value: 0.6 }, uShine: { value: 0.3 }, uPixel: this.uniforms.uPixel, uStations: { value: stations } };
    this.layers = {};
    this.shown = { sonic: false, friction: false, vortex: false };
    this.box = null;     // of the vortex
    this.outline = null; // some points of the sonic surface, for the camera
  }

  /** flow: { sonic, friction, vortex }, any of them may be missing. See prepareFlow in data.js. */
  setCase(flow) {
    this.clear();
    if (!flow) return;
    const { sonic, friction, vortex } = flow;
    if (sonic) {
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(sonic.position, 3));
      g.setIndex(new THREE.BufferAttribute(sonic.index, 1));
      g.computeVertexNormals();
      const p = sonic.position, skip = Math.max(1, Math.floor(p.length / 3 / 300));
      this.outline = Array.from({ length: Math.floor(p.length / 3 / skip) }, (_, i) => new THREE.Vector3().fromArray(p, 3 * skip * i));
      this.layers.sonic = [THREE.BackSide, THREE.FrontSide].map((side, i) => {
        const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: this.sonicLook, vertexShader: SONIC_VERTEX, fragmentShader: SONIC_FRAGMENT, side, transparent: true, premultipliedAlpha: true, depthWrite: false }));
        m.renderOrder = 6 + i;
        return m;
      });
    }
    this.spacing = friction?.spacing;
    if (friction) this.layers.friction = [this.ribbons(friction, FRICTION_FRAGMENT, { ...this.uniforms, ...this.frictionLook }, 4, levels(friction, friction.spacing))];
    if (vortex) {
      this.layers.vortex = [this.ribbons(vortex, VORTEX_FRAGMENT, { ...this.uniforms, ...this.vortexLook }, 5)];
      let low = 1;
      for (const v of vortex.scalar ?? []) if (v < low) low = v;
      this.vortexLook.uLowest.value = low;
      this.box = new THREE.Box3().setFromArray(vortex.position);
    }
    for (const list of Object.values(this.layers)) this.group.add(...list);
    this.show(this.shown);
  }

  ribbons(lines, fragmentShader, uniforms, order, level) {
    const g = new THREE.InstancedBufferGeometry(), { data, count } = segments(lines, level);
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array([0, -1, 0, 1, -1, 0, 1, 1, 0, 0, 1, 0]), 3));
    g.setIndex([0, 1, 2, 0, 2, 3]);
    const buffer = new THREE.InstancedInterleavedBuffer(data, FLOATS);
    [['aPrev', 3, 0], ['aStart', 3, 3], ['aEnd', 3, 6], ['aNext', 3, 9], ['aData', 4, 12], ['aPhase', 1, 16]].forEach(([name, size, offset]) =>
      g.setAttribute(name, new THREE.InterleavedBufferAttribute(buffer, size, offset)));
    g.instanceCount = count;
    const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms, vertexShader: RIBBON_VERTEX, fragmentShader, side: THREE.DoubleSide, transparent: true, premultipliedAlpha: true, depthWrite: false }));
    m.frustumCulled = false;
    m.renderOrder = order;
    return m;
  }

  show(which) {
    this.shown = { ...which };
    for (const [name, list] of Object.entries(this.layers)) for (const m of list) m.visible = Boolean(which[name]);
  }

  /** Is anything on screen that moves? */
  get moving() { return Boolean((this.layers.friction && this.shown.friction) || (this.layers.vortex && this.shown.vortex)); }

  /** scale: CSS pixels per metre on the wing. Lines closer than about five pixels only make a grey area, so some are left out. */
  setScale(scale) {
    const s = scale * (this.spacing ?? SPACING), ramp = (lo, hi) => Math.min(1, Math.max(0, (s - lo) / (hi - lo)));
    const show = [1, ramp(2.2, 3), ramp(4.4, 6)], gap = show[2] > 0.5 ? s : show[1] > 0.5 ? 2 * s : 4 * s;
    this.frictionLook.uShow.value.set(...show);
    this.frictionLook.uWeight.value = Math.min(1.5, Math.max(0.8, gap / 7));
  }

  setScheme(dark) {
    this.vortexLook.uFaint.value.set(...(dark ? [0.36, 0.46, 0.49] : [0.50, 0.57, 0.59]));
    this.vortexLook.uStrong.value.set(...(dark ? [0.96, 0.99, 1.0] : [0.02, 0.05, 0.06]));
    this.sonicLook.uTint.value.set(...(dark ? [0.55, 0.88, 0.93] : [0.03, 0.44, 0.50]));
    this.sonicLook.uCut.value.set(...(dark ? [0.86, 0.98, 1.0] : [0.0, 0.17, 0.20]));
    this.sonicLook.uFace.value = dark ? 0.09 : 0.11;
    this.sonicLook.uRim.value = dark ? 0.62 : 0.66;
    this.sonicLook.uShine.value = dark ? 0.12 : 0.3;
  }

  setSize(w, h, ratio) {
    this.uniforms.uViewport.value.set(w * ratio, h * ratio);
    this.uniforms.uPixel.value = ratio;
    this.uniforms.uHalf.value = 3.2 * ratio;
  }

  clear() {
    for (const list of Object.values(this.layers)) {
      this.group.remove(...list);
      list.forEach((m) => m.material.dispose());
      list[0].geometry.dispose();
    }
    this.layers = {};
    this.box = this.outline = null;
  }
}
