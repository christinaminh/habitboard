/** Slide a row to the left to show the button at its end. */
import {h, pencil} from './dom.js';
import {ignoreClicks, isHeld} from './drag.js';
import {t} from './i18n.js';

const START_PX = 12; // Less than this could still be a tap or a scroll.
const OPEN_SHARE = 0.4;
const CLOSE_MS = 8000;

let sliding = false;
let openId = null;
let closing;
let onFree = () => {};

export const isSliding = () => sliding;

/** Call a function each time a finger leaves a row it was sliding. */
export function whenStill(callback) {
  onFree = callback;
}

const rowOf = id => document.querySelector(`[data-item="${id}"]:has(> .row-edit)`);

function setOpen(id) {
  if (openId !== null && openId !== id) rowOf(openId)?.classList.remove('is-open');
  openId = id;
  rowOf(id)?.classList.add('is-open');
  clearTimeout(closing);
  if (id !== null) closing = setTimeout(close, CLOSE_MS);
}

export const close = () => setOpen(null);

/** Whether a row is open, so that drawing it again keeps it open. */
export const isOpen = id => id === openId;

export function editButton(habit, onEdit) {
  return h('button', {
    class: 'row-edit', 'data-key': `edit-${habit.id}`, 'aria-label': t('edit_name', {name: habit.name}),
    onclick: () => { close(); onEdit(habit); },
    // Without a touchscreen, the Tab key leads here too.
    onfocus: () => setOpen(habit.id),
  }, pencil(), t('edit'));
}

export function swipeable(list) {
  list.addEventListener('pointerdown', event => {
    const row = event.target.closest('[data-item]');
    if (!row || !event.isPrimary || event.button || event.target.closest('.row-edit')) return;
    const id = Number(row.dataset.item);
    const wasOpen = isOpen(id);
    const width = row.querySelector('.row-edit').offsetWidth;
    let slid = null; // How far, once it is clear that this is no tap and no scroll

    const move = next => {
      if (next.pointerId !== event.pointerId) return;
      const [x, y] = [event.clientX - next.clientX, event.clientY - next.clientY];
      if (slid === null) {
        if (Math.hypot(x, y) < START_PX) return;
        // Held long enough, it is being dragged instead.
        if (Math.abs(x) < Math.abs(y) * 1.5 || row.classList.contains('dragging') || !row.isConnected) {
          end(next);
          return;
        }
        sliding = true;
        row.classList.add('sliding');
      }
      slid = Math.min(Math.max(x + (wasOpen ? width : 0), 0), width * 1.15);
      row.style.setProperty('--slid', `${slid}px`);
    };

    const end = last => {
      if (last.pointerId !== event.pointerId) return;
      removeEventListener('pointermove', move);
      removeEventListener('pointerup', end);
      removeEventListener('pointercancel', end);
      if (slid === null) return;
      sliding = false;
      row.classList.remove('sliding');
      row.style.removeProperty('--slid');
      const share = slid / width;
      setOpen((wasOpen ? share > 1 - OPEN_SHARE : share > OPEN_SHARE) ? id : null);
      ignoreClicks(); // Letting go is not a tap.
      if (!isHeld()) onFree();
    };

    addEventListener('pointermove', move);
    addEventListener('pointerup', end);
    addEventListener('pointercancel', end);
  });
  return list;
}

// Touching anything else closes it. On the open row itself, that is all it does.
addEventListener('click', event => {
  if (openId === null || event.target.closest('.row-edit')) return;
  if (rowOf(openId)?.contains(event.target)) {
    event.preventDefault();
    event.stopPropagation();
  }
  close();
}, {capture: true});
