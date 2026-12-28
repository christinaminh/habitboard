/** A person's past days as a grid: a week or a month of every habit, or a month of one. */
import * as api from './api.js';
import {backoff} from './backoff.js';
import {check, h} from './dom.js';
import {burn, flame, ignite, levelWhenDone} from './flames.js';
import {foldButton, unfolded} from './folds.js';
import {formatDay, t} from './i18n.js';
import {whenVisible} from './shell.js';
import {colors, consistencyText, pageHead, streakText} from './views.js';

const DAY_MS = 86_400_000;
const addDays = (day, count) => new Date(Date.parse(day) + count * DAY_MS).toISOString().slice(0, 10);
const weekday = day => (new Date(day).getUTCDay() + 6) % 7; // Monday is 0

let shown = null; // {key, habits}: what was loaded last
let back = 0; // How many weeks or months ago
let wanted = 0; // Where to start on the next page
let route = '';
const wait = backoff();

/** Read an address such as #person-1, #person-1-month, #person-1-today, or #person-1-5 for one habit. */
export function parse(hash) {
  const [, person, what] = hash.match(/^#person-(\d+)(?:-(\d+|month|today))?$/) ?? [];
  return person ? {
    personId: Number(person), habitId: Number(what) || null,
    isToday: what === 'today', isMonth: what !== undefined && what !== 'today',
  } : null;
}

/** Start from today the next time the page opens. */
export function close() {
  route = '';
  wanted = 0;
}

function range(board, isMonth) {
  if (!isMonth) {
    // Ends today, so that there is always a full week to look at.
    const end = addDays(board.day, -7 * back);
    return {start: addDays(end, -6), end};
  }
  const [year, month] = board.day.split('-').map(Number);
  const first = offset => new Date(Date.UTC(year, month - 1 - back + offset, 1)).toISOString().slice(0, 10);
  return {start: first(0), end: addDays(first(1), -1)};
}

/** Build the page from what is loaded, loading it first if needed. Calls `redraw` when ready. */
export function historyView(board, {personId, habitId, isMonth}, redraw, toast) {
  const name = `${personId}-${habitId}-${isMonth}`;
  if (name !== route) [route, back, wanted] = [name, wanted, 0];
  const person = board.people.find(item => item.id === personId);
  const {start, end} = range(board, isMonth);
  const place = `${personId}/${start}/${end}`;
  const key = `${place}/${board.revision}`;
  if (shown?.key !== key) load(personId, start, end, place, key, redraw);
  // While a change is loading, keep showing the days as they were.
  const habits = shown?.place === place ? shown.habits : null;
  const move = step => () => { back -= step; redraw(); };
  const title = !isMonth
    ? `${formatDay(start, {month: 'short', day: 'numeric'})} – ${formatDay(end, {month: 'short', day: 'numeric'})}`
    : formatDay(start, {month: 'long', year: 'numeric'});
  const change = (habit, day) => edit(habit, day, personId, toast, day.day === board.day, habits);
  const openWeek = day => {
    wanted = Math.floor((Date.parse(board.day) - Date.parse(day)) / DAY_MS / 7);
    location.hash = `person-${personId}`;
  };
  return [h('div', {class: 'person-page history', style: colors(person.color)},
    pageHead(person, habitId !== null ? null : isMonth ? 'month' : 'week'),
    h('div', {class: 'history-range'},
      h('button', {class: 'chip', 'data-key': 'earlier', 'aria-label': t('earlier'), onclick: move(-1)}, '◀'),
      h('strong', {}, title),
      h('button', {class: 'chip', 'data-key': 'later', 'aria-label': t('later'), disabled: back === 0, onclick: move(1)}, '▶')),
    ...habitId !== null ? oneHabit(habits, habitId, board, change)
      : isMonth ? month(habits, board, openWeek, redraw) : week(habits, personId, board, change, redraw),
    h('p', {class: 'muted'}, isMonth && habitId === null ? t('month_hint') : t('history_hint')))];
}

async function load(personId, start, end, place, key, redraw) {
  if (load.wanted === key) return;
  load.wanted = key;
  try {
    const {body} = await api.history(personId, start, end);
    if (load.wanted !== key) return;
    shown = {place, key, habits: body};
    wait.reset();
  } catch {
    if (load.wanted !== key) return;
    shown = {place, key, habits: shown?.place === place ? shown.habits : undefined};
    // Drawing the page again loads it again, unless another one is shown by then.
    setTimeout(whenVisible, wait.next(), () => {
      if (shown?.key !== key) return;
      shown.key = null;
      redraw();
    });
  }
  load.wanted = null;
  redraw();
}

function placeholder(habits) {
  return h('p', {class: 'muted'}, habits === undefined ? t('error_history')
    : habits === null ? t('loading') : t('no_habits_then'));
}

/** Subtasks are indented under the habit they belong to. */
const isPart = (habit, habits) => habits.some(other => other.habit_id === habit.parent_id);

const listed = habits => unfolded(habits, habit => habit.habit_id);
const fold = (habit, habits, redraw) => foldButton(habit.habit_id, habit.name,
  habits.filter(part => part.parent_id === habit.habit_id).length, redraw);

function heads(days, board, isMonth) {
  // A month has no room for every number.
  return days.map(({day}, n) => h('span', {class: `grid-head ${day === board.day ? 'today' : ''}`, 'aria-hidden': 'true'},
    isMonth ? null : formatDay(day, {weekday: 'narrow'}),
    !isMonth || n % 5 === 0 ? h('strong', {}, String(Number(day.slice(8)))) : null));
}

/** A row for each habit and a column for each day, to see and correct. */
function week(habits, personId, board, change, redraw) {
  if (!habits?.length) return [placeholder(habits)];
  return [h('div', {class: 'grid week-grid'},
    h('div', {class: 'grid-row grid-top'}, h('span'), ...heads(habits[0].days, board)),
    ...listed(habits).map(habit => h('div', {class: `grid-row ${isPart(habit, habits) ? 'is-part' : ''}`},
      h('div', {class: 'grid-label'}, h('a', {class: 'grid-name', href: `#person-${personId}-${habit.habit_id}`},
        h('span', {'aria-hidden': 'true'}, habit.icon || '•'), h('span', {}, habit.name)), fold(habit, habits, redraw)),
      ...habit.days.map(day => dayButton(habit, day, change, day.status === 'done' ? check() : '')))))];
}

/** The same for a whole month. The squares are too small to tap one by one, so they open their week. */
function month(habits, board, openWeek, redraw) {
  if (!habits?.length) return [placeholder(habits)];
  const {days} = habits[0];
  const last = days.findLast(({day}) => day <= board.day).day;
  return [h('div', {class: 'grid month-grid', style: {'--days': days.length}},
    h('div', {class: 'grid-row grid-top'}, h('span'), h('span', {class: 'squares'}, ...heads(days, board, true))),
    ...listed(habits).map(habit => h('div', {class: `grid-row ${isPart(habit, habits) ? 'is-part' : ''}`},
      h('div', {class: 'grid-label'}, h('span', {class: 'grid-name'},
        h('span', {'aria-hidden': 'true'}, habit.icon || '•'), h('span', {}, habit.name)), fold(habit, habits, redraw)),
      h('button', {
        class: 'squares', 'aria-label': t('month_row', {
          habit: habit.name, done: habit.days.filter(day => day.status === 'done').length,
          missed: habit.days.filter(day => day.status === 'missed').length,
        }),
        onclick: event => {
          // By place, because gaps and days without a square count too. A key press has no place.
          const squares = event.detail ? [...event.currentTarget.children] : [];
          const day = squares.findLast(square => square.getBoundingClientRect().left <= event.clientX)
            ?.dataset.day ?? last;
          openWeek(day > last ? last : day);
        },
      }, ...habit.days.map(({day, status, amount}) => h('i', {
        class: `square ${status} ${amount > 0 && status !== 'done' ? 'part' : ''}`, 'data-day': day,
      }))))))];
}

function oneHabit(habits, habitId, board, change) {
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
    h('p', {class: 'muted'}, flame(habit.streak, 'streak'), ' ', streakText(habit.streak), ' · ', t('longest', {streak: streakText(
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
  }, isPart && showAmount ? h('span', {}, String(day.amount)) : text,
  day.status === 'done' ? burn(`day-${habit.habit_id}-${day.day}`) : null);
}

async function edit(habit, day, personId, toast, isToday, habits) {
  const amount = habit.goal.kind === 'count' ? await askAmount(habit, day) : Number(day.amount === 0);
  if (amount === null) return;
  if (isToday && day.status !== 'done') {
    ignite([[`day-${habit.habit_id}-${day.day}`, levelWhenDone(habit.streak, day.status === 'pending')]]);
  }
  try {
    await api.setAmount(habit.habit_id, personId, day.day, amount);
    // The board's next revision redraws this page.
    const {kind, target, unit} = habit.goal;
    const isDone = amount >= (target ?? 1);
    toast(t('history_cell', {
      habit: habit.name, day: formatDay(day.day, {weekday: 'long'}),
      status: isDone ? t('status_done') : kind === 'count' && amount ? t('count', {amount, target, unit}) : t('not_done'),
    }), () => putBack(habit, day, personId, toast, habits));
  } catch {
    toast(t('error_save'));
  }
}

/** Undo a correction, also for the subtasks that changed with it. */
async function putBack(habit, {day, amount}, personId, toast, habits) {
  try {
    await api.setAmount(habit.habit_id, personId, day, amount);
    for (const part of habits.filter(item => item.parent_id === habit.habit_id)) {
      const before = part.days.find(item => item.day === day);
      if (before.status !== 'not_due') await api.setAmount(part.habit_id, personId, day, before.amount);
    }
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
