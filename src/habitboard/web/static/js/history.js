/** A person's past days: 7 days of every habit, or a month of one. */
import * as api from './api.js';
import {h} from './dom.js';
import {formatDay, t} from './i18n.js';
import {avatar, colors, consistencyText, streakText} from './views.js';

const DAY_MS = 86_400_000;
const addDays = (day, count) => new Date(Date.parse(day) + count * DAY_MS).toISOString().slice(0, 10);
const weekday = day => (new Date(day).getUTCDay() + 6) % 7; // Monday is 0

let shown = null; // {key, habits}: what was loaded last
let back = 0; // How many weeks or months ago
let route = '';

/** Read an address such as #history-1, or #history-1-5 for one habit. */
export function parse(hash) {
  const [, person, habit] = hash.match(/^#history-(\d+)(?:-(\d+))?$/) ?? [];
  return person ? {personId: Number(person), habitId: habit ? Number(habit) : null} : null;
}

function range(board, habitId) {
  if (habitId === null) {
    // Ends today, so that there is always a full week to look at.
    const end = addDays(board.day, -7 * back);
    return {start: addDays(end, -6), end};
  }
  const [year, month] = board.day.split('-').map(Number);
  const first = offset => new Date(Date.UTC(year, month - 1 - back + offset, 1)).toISOString().slice(0, 10);
  return {start: first(0), end: addDays(first(1), -1)};
}

/** Build the page from what is loaded, loading it first if needed. Calls `redraw` when ready. */
export function historyView(board, {personId, habitId}, redraw, toast) {
  const name = `${personId}-${habitId}`;
  if (name !== route) [route, back] = [name, 0];
  const person = board.people.find(item => item.id === personId);
  const {start, end} = range(board, habitId);
  const place = `${personId}/${start}/${end}`;
  const key = `${place}/${board.revision}`;
  if (shown?.key !== key) load(personId, start, end, place, key, redraw);
  // While a change is loading, keep showing the days as they were.
  const habits = shown?.place === place ? shown.habits : null;
  const move = step => () => { back -= step; redraw(); };
  const title = habitId === null
    ? `${formatDay(start, {month: 'short', day: 'numeric'})} – ${formatDay(end, {month: 'short', day: 'numeric'})}`
    : formatDay(start, {month: 'long', year: 'numeric'});
  const change = (habit, day) => edit(habit, day, personId, toast);
  return [h('div', {class: 'person-page history', style: colors(person.color)},
    h('div', {class: 'history-head'},
      h('a', {class: 'chip', 'aria-label': t('back'), href: habitId === null ? `#person-${personId}` : `#history-${personId}`}, '‹'),
      avatar(person), h('h2', {}, t('history_of', {person: person.name}))),
    h('div', {class: 'history-range'},
      h('button', {class: 'chip', 'data-key': 'earlier', 'aria-label': t('earlier'), onclick: move(-1)}, '◀'),
      h('strong', {}, title),
      h('button', {class: 'chip', 'data-key': 'later', 'aria-label': t('later'), disabled: back === 0, onclick: move(1)}, '▶')),
    ...habitId === null ? week(habits, personId, change) : month(habits, habitId, board, change),
    h('p', {class: 'muted'}, t('history_hint')))];
}

async function load(personId, start, end, place, key, redraw) {
  if (load.wanted === key) return;
  load.wanted = key;
  try {
    const {body} = await api.history(personId, start, end);
    if (load.wanted !== key) return;
    shown = {place, key, habits: body};
  } catch {
    if (load.wanted !== key) return;
    shown = {place, key, habits: shown?.place === place ? shown.habits : undefined};
  }
  load.wanted = null;
  redraw();
}

function placeholder(habits) {
  return h('p', {class: 'muted'}, habits === undefined ? t('error_history')
    : habits === null ? t('loading') : t('no_habits_then'));
}

function week(habits, personId, change) {
  if (!habits?.length) return [placeholder(habits)];
  return habits.map(habit => h('div', {class: 'history-habit'},
    h('a', {href: `#history-${personId}-${habit.habit_id}`},
      h('span', {class: 'habit-icon', 'aria-hidden': 'true'}, habit.icon || '•'),
      h('span', {class: 'habit-text'}, h('strong', {}, habit.name),
        h('span', {class: 'muted'}, habit.archived ? t('archived') : consistencyText(habit))),
      h('span', {'aria-hidden': 'true'}, '›')),
    h('div', {class: 'days'}, ...habit.days.map(day => dayButton(habit, day, change,
      formatDay(day.day, {weekday: 'narrow'}))))));
}

function month(habits, habitId, board, change) {
  const habit = habits?.find(item => item.habit_id === habitId);
  if (!habit) return [placeholder(habits)];
  const first = (weekday(habit.days[0].day) - board.household.week_start + 7) % 7;
  const heads = Array.from({length: 7}, (_, n) => formatDay(
    addDays(habit.days[0].day, n - first), {weekday: 'narrow'}));
  return [
    h('h3', {}, habit.name),
    h('div', {class: 'days month'},
      ...heads.map(text => h('span', {class: 'muted', 'aria-hidden': 'true'}, text)),
      ...Array.from({length: first}, () => h('span')),
      ...habit.days.map(day => dayButton(habit, day, change, String(Number(day.day.slice(8))), false))),
    h('p', {}, consistencyText(habit)),
    h('p', {class: 'muted'}, streakText(habit.streak), ' · ', t('longest', {streak: streakText(
      {...habit.streak, current: habit.streak.longest})})),
  ];
}

function dayButton(habit, day, change, text, showAmount = true) {
  const isPart = habit.goal.kind === 'count' && day.amount > 0 && day.status !== 'done';
  return h('button', {
    class: `day ${day.status} ${isPart ? 'part' : ''}`,
    'data-key': `day-${habit.habit_id}-${day.day}`, disabled: !day.can_edit,
    'aria-label': t('history_cell', {
      habit: habit.name, day: formatDay(day.day, {weekday: 'long', month: 'long', day: 'numeric'}),
      status: isPart ? t('count', {amount: day.amount, target: habit.goal.target, unit: habit.goal.unit})
        : t(`status_${day.status}`),
    }),
    onclick: () => change(habit, day),
  }, isPart && showAmount ? String(day.amount) : text);
}

async function edit(habit, day, personId, toast) {
  const amount = habit.goal.kind === 'count' ? await askAmount(habit, day) : Number(day.amount === 0);
  if (amount === null) return;
  try {
    await api.setAmount(habit.habit_id, personId, day.day, amount);
    // The board's next revision redraws this page.
  } catch {
    toast(t('error_save'));
  }
}

/** Ask how much was done, with big buttons rather than a keyboard. */
function askAmount(habit, day) {
  let amount = day.amount;
  const {target, unit} = habit.goal;
  const output = h('output', {}, String(amount));
  const set = value => { amount = Math.max(0, value); output.textContent = String(amount); };
  return new Promise(resolve => {
    const dialog = h('dialog', {'aria-label': habit.name, onclose: () => { dialog.remove(); resolve(null); }},
      h('h3', {}, habit.name),
      h('p', {class: 'muted'}, formatDay(day.day, {weekday: 'long', month: 'long', day: 'numeric'}), ' · ',
        t('target_count', {target, unit})),
      h('div', {class: 'stepper'},
        h('button', {class: 'chip', 'aria-label': t('less'), onclick: () => set(amount - 1)}, '−'), output,
        h('button', {class: 'chip', 'aria-label': t('more'), onclick: () => set(amount + 1)}, '+')),
      h('div', {class: 'chips'},
        h('button', {class: 'chip', onclick: () => set(0)}, t('none')),
        h('button', {class: 'chip', onclick: () => set(target)}, t('all_of_it'))),
      h('div', {class: 'chips'},
        h('button', {class: 'chip', onclick: () => dialog.close()}, t('cancel')),
        h('button', {class: 'primary', onclick: () => { resolve(amount); dialog.close(); }}, t('save'))));
    document.body.append(dialog);
    dialog.showModal();
  });
}
