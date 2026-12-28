/** Habits that are part of another one. The server has the same rules in core/subtasks.py. */
import {t} from './i18n.js';

/** Put subtasks right after the habit they belong to. */
export function arrange(habits) {
  const ids = new Set(habits.map(habit => habit.id));
  return habits.filter(habit => !ids.has(habit.parent_id))
    .flatMap(habit => [habit, ...habits.filter(part => part.parent_id === habit.id)]);
}

/** One person's subtasks of a habit, with their progress. */
export function partsOf(board, habit, personId) {
  return board.habits.filter(part => part.parent_id === habit.id).flatMap(part => part.people
    .filter(progress => progress.person_id === personId).map(progress => ({habit: part, progress})));
}

/** How many of the subtasks that are due someone has done. */
export function countParts(board, habit, personId) {
  const due = partsOf(board, habit, personId).filter(({progress}) => progress.status !== 'not_due');
  return {done: due.filter(({progress}) => progress.status === 'done').length, total: due.length};
}

export const hasParts = (habits, habit) => habits.some(part => part.parent_id === habit.id);

/** Whether a habit may become a subtask of another. Everyone who does it must do the other one too. */
export function canBePartOf(habits, habit, parent) {
  return parent.id !== habit.id && parent.parent_id === null && parent.goal.kind === 'checkbox'
    && (parent.owner_id === null || parent.owner_id === habit.owner_id) && !hasParts(habits, habit);
}

/** What a list of habits needs for dragging them into and out of each other. */
export function nesting(habits) {
  const find = id => habits.find(habit => habit.id === id);
  return {
    canNest: (id, parentId) => canBePartOf(habits, find(id), find(parentId)),
    label: parentId => parentId === null ? t('drop_own') : t('drop_part', {habit: find(parentId).name}),
  };
}
