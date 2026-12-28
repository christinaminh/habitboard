/** Taking a habit off the board, with a way back. */
import * as api from './api.js';
import {keyFor} from './memory.js';

const KEY = keyFor('archived');

/** Archive a habit, and return what undoing it needs. */
export async function archive(habit, habits) {
  await api.archiveHabit(habit.id);
  return {
    id: habit.id, name: habit.name, order: habits.map(item => item.id),
    parts: habits.filter(item => item.parent_id === habit.id).map(item => item.id),
  };
}

/** Bring it back to where it was, with its subtasks. */
export async function unarchive({id, order, parts}) {
  await api.restoreHabit(id);
  for (const part of parts) await api.orderHabits(order, {habit_id: part, parent_id: id});
}

/** Let the board, which is another page, offer to undo it. */
export const passOn = archived => sessionStorage.setItem(KEY, JSON.stringify(archived));

export function takeOver() {
  const archived = JSON.parse(sessionStorage.getItem(KEY));
  sessionStorage.removeItem(KEY);
  return archived;
}
