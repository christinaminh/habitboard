/**
 * Darkens a screen at night. A touch wakes it for a while, in dark colors.
 * When it is off, the touch that wakes it does nothing else.
 */

const CLICK_MS = 400; // A click can follow this long after the finger is lifted.

const root = document.documentElement;
const cover = document.getElementById('night');
let lastTouch = -Infinity; // So that a reload at night does not light up the room
let waking = false;
let current = () => {};

/** Whether it is night at a moment. The same start and end means always. */
export function isNight({starts_at: starts, ends_at: ends}, moment, timeZone) {
  const now = new Intl.DateTimeFormat('en-GB', {timeStyle: 'short', timeZone}).format(moment);
  const [from, until] = [starts.slice(0, 5), ends.slice(0, 5)];
  return from < until ? now >= from && now < until : now >= from || now < until;
}

function state(screen, timeZone) {
  // Without a night, something else looks after this display.
  if (!screen?.night || screen.night.mode === 'on' || !isNight(screen.night, new Date(), timeZone)) return '';
  if (waking) return 'waking';
  const awake = performance.now() - lastTouch < screen.idle_seconds * 1000;
  return awake ? 'awake' : screen.night.mode;
}

/** Call this often, because the time decides. */
export function update(screen, timeZone) {
  current = () => {
    const next = state(screen, timeZone);
    if (root.dataset.night !== next) root.dataset.night = next;
  };
  current();
}

cover.addEventListener('pointerdown', () => { waking = true; });
for (const end of ['pointerup', 'pointercancel']) {
  cover.addEventListener(end, () => setTimeout(() => { waking = false; current(); }, CLICK_MS));
}
addEventListener('pointerdown', () => { lastTouch = performance.now(); current(); });
addEventListener('keydown', event => {
  if (root.dataset.night === 'off') {
    event.preventDefault();
    event.stopPropagation();
  }
  lastTouch = performance.now();
  current();
}, {capture: true});
