/** Drag items of a list into another order, or into each other, with a finger or a mouse. */
import {h} from './dom.js';
import {letGo} from './touch.js';

const HOLD_MS = 400;
const STILL_PX = 8; // A finger that moves more than this before the hold is over is scrolling.
const CLICK_MS = 60;
const EDGE_PX = 90;
const SCROLL_PX = 12;
const NEST_SHARE = 0.25; // The middle of an item, away from its edges, is for dropping onto it.
const GAP_PX = 3;
const INDENT_PX = 28;

let held = null; // Touched, but not yet long enough to drag
let dragged = null;
let onFree = () => {};
let ignoreClicksUntil = 0;

/** Whether a finger is on an item, so the list must not be drawn again. */
export const isHeld = () => held !== null || dragged !== null;

/** Call a function each time a finger leaves without having dragged. */
export function whenFree(callback) {
  onFree = callback;
}

/** Letting go after a move is not a tap. */
export function ignoreClicks() {
  ignoreClicksUntil = performance.now() + 100;
}

const idOf = item => Number(item.dataset.item);
const parentOf = item => item.dataset.parent ? Number(item.dataset.parent) : null;

/**
 * Items are the children of `list` with a data-item. Those with a data-parent belong to the item with
 * that ID, which they follow. Items move from their `handle` at once, or from anywhere outside `ignore`
 * after holding still. `canNest(id, parentId)` says what may be dropped onto what, and `label(parentId)`
 * describes the place. `onEnd` gets the new order and, if the parent changed, what moved where. It gets
 * null if nothing changed.
 */
export function draggable(list, {handle, ignore, canNest = () => false, label = () => '', onEnd}) {
  const items = () => [...list.children].filter(child => child.dataset.item);

  list.addEventListener('pointerdown', event => {
    const item = event.target.closest('[data-item]');
    if (isHeld() || !item || !event.isPrimary || event.button) return;
    if (handle ? !event.target.closest(handle) : event.target.closest(ignore)) return;
    const start = {x: event.clientX, y: event.clientY};
    const at = {...start};
    const listTop = list.getBoundingClientRect().top;
    const marker = h('div', {class: 'drop-marker', 'aria-hidden': 'true'}, h('span', {}));
    let isMoved = false;
    let target = null;
    let group;
    let slot;
    let frame;
    let hold;

    const begin = () => {
      held = null;
      if (dragged || !item.isConnected) return;
      dragged = item;
      group = [item, ...items().filter(other => parentOf(other) === idOf(item))];
      const [first, last] = [item, group.at(-1)].map(element => element.getBoundingClientRect());
      slot = {left: first.left, right: first.right, top: first.top, bottom: last.bottom};
      for (const element of group) element.classList.add('dragging');
      navigator.vibrate?.(15);
      frame = requestAnimationFrame(step);
    };

    /** Find where the item would go: its place among the others, its parent, and how to show it. */
    const findTarget = scrolled => {
      const isInSlot = at.x >= slot.left && at.x <= slot.right
        && at.y >= slot.top + scrolled && at.y <= slot.bottom + scrolled;
      const others = items().filter(other => !group.includes(other));
      if (isInSlot || !others.length) return null;
      const id = idOf(item);
      const boxes = others.map(other => other.getBoundingClientRect());
      const away = (value, from, to) => Math.max(from - value, value - to, 0);
      const distances = boxes.map(box => away(at.x, box.left, box.right) + away(at.y, box.top, box.bottom));
      const near = distances.indexOf(Math.min(...distances));
      const over = others[near];
      const box = boxes[near];
      const share = (at.y - box.top) / box.height;
      const top = parentOf(over) ?? idOf(over);
      const end = others.findLastIndex(other => idOf(other) === top || parentOf(other) === top);
      const mayNest = top === parentOf(item) || canNest(id, top);
      // The line is as wide as a habit of its own, or indented like a subtask.
      const {left, right} = boxes[others.findIndex(other => idOf(other) === top)] ?? box;
      const line = parent => ({parent, right, left: parent === null ? left : left + INDENT_PX});
      const before = (index, parent) => ({...line(parent), index, y: boxes[index].top - GAP_PX});
      const after = (index, parent) => ({...line(parent), index: index + 1, y: boxes[index].bottom + GAP_PX});

      if (parentOf(over) !== null) {
        const isBelowAll = near === others.length - 1 && share > 1;
        if (!mayNest || isBelowAll) return after(end, null);
        return share < .5 ? before(near, top) : after(near, top);
      }
      if (share < (mayNest ? NEST_SHARE : .5)) return before(near, null);
      if (mayNest && share <= 1 - NEST_SHARE) return after(end, top);
      if (end === near) return after(near, null);
      return mayNest ? after(near, top) : after(end, null); // Between a habit and its first subtask
    };

    const isSamePlace = ({index, parent}) => {
      const all = items();
      const place = all.slice(0, all.indexOf(item)).filter(other => !group.includes(other)).length;
      return index === place && parent === parentOf(item);
    };

    const show = () => {
      for (const element of list.querySelectorAll('.drop-parent')) element.classList.remove('drop-parent');
      marker.remove();
      if (!target) return;
      const {left, right, y, parent} = target;
      const text = label(parent);
      Object.assign(marker.style, {left: `${left}px`, width: `${right - left}px`, top: `${y}px`});
      marker.firstChild.textContent = text;
      marker.firstChild.hidden = !text;
      if (parent !== null) items().find(other => idOf(other) === parent)?.classList.add('drop-parent');
      document.body.append(marker);
    };

    const scroller = list.closest('#main');
    const isPage = getComputedStyle(scroller).overflowY === 'visible';
    const step = () => {
      const {top, bottom} = isPage ? {top: 0, bottom: innerHeight} : scroller.getBoundingClientRect();
      if (isMoved) {
        const by = at.y < top + EDGE_PX ? -SCROLL_PX : at.y > bottom - EDGE_PX ? SCROLL_PX : 0;
        if (by) (isPage ? window : scroller).scrollBy(0, by);
        const scrolled = list.getBoundingClientRect().top - listTop;
        const move = `translate(${at.x - start.x}px, ${at.y - start.y - scrolled}px)`;
        for (const element of group) element.style.transform = move;
        target = findTarget(scrolled);
        if (target && isSamePlace(target)) target = null;
        show();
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
      if (dragged !== item) {
        held = null;
        setTimeout(onFree, CLICK_MS); // After the click, which needs the item to stay
        return;
      }
      const found = last.type === 'pointercancel' ? null : target;
      const others = items().filter(other => !group.includes(other));
      target = null;
      show();
      for (const element of group) {
        element.classList.remove('dragging');
        element.style.transform = '';
      }
      dragged = null;
      if (isMoved) ignoreClicks();
      letGo(); // Show the new order at once.
      onEnd(found && {
        ids: [...others.slice(0, found.index), ...group, ...others.slice(found.index)].map(idOf),
        move: found.parent === parentOf(item) ? null : {habit_id: idOf(item), parent_id: found.parent},
      });
    };

    addEventListener('pointermove', move);
    addEventListener('pointerup', end);
    addEventListener('pointercancel', end);
    if (handle) {
      begin();
    } else {
      held = item;
      hold = setTimeout(begin, HOLD_MS);
    }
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
