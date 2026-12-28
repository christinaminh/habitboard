/** Which habits have their subtasks folded away. Each device remembers its own. */
import {h, svg} from './dom.js';
import {t} from './i18n.js';
import {keyFor} from './memory.js';

const KEY = keyFor('folded');

const read = () => new Set(JSON.parse(localStorage.getItem(KEY) ?? '[]'));

export const isFolded = id => read().has(id);

export function setFolded(id, folded) {
  const ids = read();
  if (folded) ids.add(id);
  else ids.delete(id);
  localStorage.setItem(KEY, JSON.stringify([...ids]));
}

/** Leave out subtasks that are folded away. Without their habit in the list, they stay. */
export function unfolded(habits, idOf = habit => habit.id) {
  const ids = new Set(habits.map(idOf));
  const folded = read();
  return habits.filter(habit => !ids.has(habit.parent_id) || !folded.has(habit.parent_id));
}

/** The button that folds a habit's subtasks, or nothing if it has none in this list. */
export function foldButton(id, name, count, redraw) {
  if (!count) return null;
  const folded = isFolded(id);
  return h('button', {
    class: 'fold', 'data-key': `fold-${id}`, 'aria-expanded': String(!folded),
    'aria-label': t('subtasks_of', {habit: name, count}),
    onclick: () => { setFolded(id, !folded); redraw(); },
  }, folded ? h('span', {class: 'fold-count'}, String(count)) : null,
  svg('svg', {viewBox: '0 0 24 24', 'aria-hidden': 'true'}, svg('path', {d: 'M6 9.5l6 6 6-6'})));
}
