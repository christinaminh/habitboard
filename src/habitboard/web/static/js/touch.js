/** Knows when something is being pressed, so that nothing moves away under a finger. */
const CLICK_MS = 60; // The click comes just after the finger leaves.

const pressed = new Set();
let settling = null;
let onLift = () => {};

/** Whether a finger is down, or its click is still to come. */
export const isTouching = () => pressed.size > 0 || settling !== null;

/** Call a function each time the last finger has left and its click is over. */
export function whenLifted(callback) {
  onLift = callback;
}

/** Do not wait for a click any longer. */
export function letGo() {
  pressed.clear();
  clearTimeout(settling);
  settling = null;
}

function finish() {
  letGo();
  onLift();
}

addEventListener('pointerdown', event => {
  if (!event.isTrusted || event.button) return; // A menu may open and hide that this one was released.
  if (event.isPrimary) letGo();
  pressed.add(event.pointerId);
}, {capture: true});
addEventListener('pointerup', event => {
  if (!pressed.delete(event.pointerId) || pressed.size) return;
  settling = setTimeout(finish, CLICK_MS);
}, {capture: true});
// The browser scrolls instead, so there will be no click.
addEventListener('pointercancel', event => {
  if (pressed.delete(event.pointerId) && !pressed.size) finish();
}, {capture: true});
addEventListener('blur', finish);
// What a tap changes is shown at once. Anything else that waited comes right after.
addEventListener('click', () => {
  letGo();
  setTimeout(onLift);
}, {capture: true});
