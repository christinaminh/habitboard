/** Drag items of a list into another order, with a finger or a mouse. */

const HOLD_MS = 400;
const STILL_PX = 8; // A finger that moves more than this before the hold is over is scrolling.
const EDGE_PX = 90;
const SCROLL_PX = 12;

let dragged = null;
let ignoreClicksUntil = 0;

export const isDragging = () => dragged !== null;

/**
 * Items are the children of `list` with a data-item. They move from their `handle` at once, or from
 * anywhere outside `ignore` after holding still. `onEnd` gets the new order, or null if it is the same.
 */
export function draggable(list, {handle, ignore, onEnd}) {
  const items = () => [...list.children].filter(child => child.dataset.item);
  const order = () => items().map(item => item.dataset.item);

  list.addEventListener('pointerdown', event => {
    const item = event.target.closest('[data-item]');
    if (dragged || !item || !event.isPrimary || event.button) return;
    if (handle ? !event.target.closest(handle) : event.target.closest(ignore)) return;
    const start = {x: event.clientX, y: event.clientY};
    const at = {...start};
    let isMoved = false;
    let children;
    let frame;
    let hold;

    const begin = () => {
      if (dragged || !item.isConnected) return;
      dragged = item;
      children = [...list.childNodes];
      item.classList.add('dragging');
      navigator.vibrate?.(15);
      frame = requestAnimationFrame(step);
    };

    /** Keep the item under the finger, and move the others out of its way. */
    const place = () => {
      item.style.transform = '';
      let box = item.getBoundingClientRect();
      for (const other of items()) {
        if (other === item) continue;
        const its = other.getBoundingClientRect();
        const isBefore = other.compareDocumentPosition(item) & Node.DOCUMENT_POSITION_FOLLOWING;
        const isBeside = at.x < its.left || at.x > its.right;
        const middle = its.top + its.height / 2;
        const isPassed = Math.abs(its.left - box.left) < 10
          ? (isBefore ? at.y < middle : at.y > middle)
          : at.y >= its.top && at.y <= its.bottom;
        if (isBeside || !isPassed) continue;
        // The item itself stays in the page, because taking it out would end the touch.
        const all = items();
        const [from, to] = [all.indexOf(item), all.indexOf(other)];
        if (isBefore) item.after(...all.slice(to, from));
        else item.before(...all.slice(from + 1, to + 1));
        box = item.getBoundingClientRect();
        break;
      }
      const [x, y] = [at.x - start.x - (box.left - origin.left), at.y - start.y - (box.top - origin.top)];
      item.style.transform = `translate(${x}px, ${y}px)`;
    };

    const origin = item.getBoundingClientRect();
    const scroller = list.closest('#main');
    const isPage = getComputedStyle(scroller).overflowY === 'visible';
    const step = () => {
      const {top, bottom} = isPage ? {top: 0, bottom: innerHeight} : scroller.getBoundingClientRect();
      if (isMoved) {
        const by = at.y < top + EDGE_PX ? -SCROLL_PX : at.y > bottom - EDGE_PX ? SCROLL_PX : 0;
        if (by) (isPage ? window : scroller).scrollBy(0, by);
        place();
      }
      frame = requestAnimationFrame(step);
    };

    const move = next => {
      if (next.pointerId !== event.pointerId) return;
      at.x = next.clientX;
      at.y = next.clientY;
      const isFar = Math.hypot(at.x - start.x, at.y - start.y) > STILL_PX;
      if (dragged) isMoved ||= isFar;
      else if (isFar) end(next);
    };

    const end = last => {
      if (last.pointerId !== event.pointerId) return;
      clearTimeout(hold);
      cancelAnimationFrame(frame);
      removeEventListener('pointermove', move);
      removeEventListener('pointerup', end);
      removeEventListener('pointercancel', end);
      if (dragged !== item) return;
      const before = children.filter(child => child.dataset?.item).map(child => child.dataset.item);
      if (last.type === 'pointercancel') list.replaceChildren(...children);
      item.classList.remove('dragging');
      item.style.transform = '';
      dragged = null;
      // Letting go after a move is not a tap.
      if (isMoved) ignoreClicksUntil = performance.now() + 100;
      const now = order();
      onEnd(now.join() === before.join() ? null : now.map(Number));
    };

    addEventListener('pointermove', move);
    addEventListener('pointerup', end);
    addEventListener('pointercancel', end);
    if (handle) begin();
    else hold = setTimeout(begin, HOLD_MS);
  });
  list.addEventListener('contextmenu', event => event.preventDefault());
  return list;
}

// Otherwise the browser would scroll. This has to be here before a touch begins, and on the whole
// document: Chromium on a Raspberry Pi ignores one on a list that was just drawn.
document.addEventListener('touchmove', event => { if (dragged) event.preventDefault(); }, {passive: false});

// A new touch is meant, however soon it comes.
addEventListener('pointerdown', () => { ignoreClicksUntil = 0; }, {capture: true});

addEventListener('click', event => {
  if (performance.now() > ignoreClicksUntil) return;
  event.preventDefault();
  event.stopPropagation();
}, {capture: true});
