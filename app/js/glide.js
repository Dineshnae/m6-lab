// The way of the camera from one view to the next, in plain numbers.
// A place is { r, turn, tilt, target }: distance in metres, angle about the vertical axis, angle from it, and the point [x, y, z] that is looked at.
const GLIDE = 900; // ms
const OPENING = { turn: -0.6, tilt: 0.24, far: 1.42, ms: 1700 }; // when the page opens the camera comes from beside the first view: radians, and a factor of the distance

export function placeOf(position, target) {
  const [x, y, z] = position.map((p, i) => p - target[i]), r = Math.hypot(x, y, z);
  return { r, turn: Math.atan2(y, x), tilt: Math.acos(z / r), target };
}

export function positionOf({ r, turn, tilt, target }) {
  return [Math.sin(tilt) * Math.cos(turn), Math.sin(tilt) * Math.sin(turn), Math.cos(tilt)].map((q, i) => r * q + target[i]);
}

/** from: a place, or null when the page opens. before: the way that this one replaces; a view that changes on the way does not cut the journey short. */
export function wayTo(to, from, now, before = null) {
  const start = from ?? { ...to, r: to.r * OPENING.far, turn: to.turn + OPENING.turn, tilt: to.tilt + OPENING.tilt };
  const round = 2 * Math.PI * Math.round((to.turn - start.turn) / (2 * Math.PI)); // the short way round
  return { from: { ...start, turn: start.turn + round }, to, start: now, ms: from ? Math.max(GLIDE, before ? before.start + before.ms - now : 0) : OPENING.ms };
}

/** Where the camera is at a time: fast at first, then slower. */
export function along({ from, to, start, ms }, now) {
  const t = Math.min(1, Math.max(0, (now - start) / ms)), k = 1 - (1 - t) ** 3, mix = (a, b) => a + (b - a) * k;
  return { r: mix(from.r, to.r), turn: mix(from.turn, to.turn), tilt: mix(from.tilt, to.tilt), target: from.target.map((a, i) => mix(a, to.target[i])), done: t === 1 };
}
