import * as api from './api.js';
import {h} from './dom.js';
import {formatTime, loadStrings, setLocale, t} from './i18n.js';
import * as views from './views.js';

const REFRESH_MS = 15_000; // Until live updates arrive in the next milestone
const TOAST_MS = 6000;
const DOUBLE_TAP_MS = 400;

const el = id => document.getElementById(id);
let board = null;
let problem = null;
let saving = 0;
let queue = Promise.resolve();
let toastTimer;
const lastTap = new Map();

function selected() {
  const id = Number(location.hash.match(/^#person-(\d+)$/)?.[1]);
  return board?.people.some(p => p.id === id) ? id : 'everyone';
}

function render() {
  const focused = document.activeElement?.dataset?.key;
  if (!board) {
    el('main').replaceChildren(...(problem ? views.message(problem.title, problem.text) : []));
    return;
  }
  const id = selected();
  const person = board.people.find(p => p.id === id);
  const content = person
    ? views.personView(board, person, actions) : views.overview(board, actions);
  el('header').replaceChildren(...views.header(board));
  el('main').replaceChildren(...content.filter(Boolean));
  el('people').replaceChildren(...views.tabs(board, id, actions));
  if (focused) document.querySelector(`[data-key="${focused}"]`)?.focus({preventScroll: true});
}

async function refresh() {
  if (saving) return;
  try {
    const latest = await api.getBoard();
    if (saving) return; // A tap happened meanwhile; its own refresh will be newer.
    board = latest;
    problem = null;
    setLocale(board.household.locale);
  } catch (error) {
    problem = error.code === 'setup_required'
      ? {title: t('setup_title'), text: t('setup_text')} : {title: '', text: t('error_load')};
    if (board) toast(problem.text);
  }
  render();
}

/**
 * Show a change at once, then save it. If saving fails, the refresh puts things back.
 * Changes are sent one at a time, so an undo never overtakes the tap it undoes.
 */
async function save(change, send) {
  change();
  render();
  saving += 1;
  let failed = false;
  queue = queue.then(send).catch(() => { failed = true; });
  await queue;
  saving -= 1;
  if (failed) toast(t('error_save'));
  await refresh();
}

function setAmount(habit, amount) {
  habit.amount = amount;
  const wasDone = habit.status === 'done';
  const isDone = amount >= habit.goal.target;
  if (wasDone === isDone) return;
  habit.status = isDone ? 'done' : 'pending';
  habit.recent.at(-1).status = habit.status;
}

function add(habit, personId) {
  const id = api.newId();
  const saved = [id];
  const day = board.day;
  toast(habit.goal.kind === 'count'
    ? t('toast_added', {habit: habit.name, amount: habit.amount + 1, target: habit.goal.target})
    : t('toast_done', {habit: habit.name}), () => remove(habit.id, saved));
  return save(() => {
    habit.completions.push({id, habit_id: habit.id, person_id: personId, day, amount: 1});
    setAmount(habit, habit.amount + 1);
  }, async () => {
    const result = await api.complete({id, habit_id: habit.id, person_id: personId, day});
    saved[0] = result.id; // Another screen may have marked the same habit first.
  });
}

function remove(habitId, ids) {
  const habit = board.habits.find(item => item.id === habitId);
  if (!habit) return;
  toast(t('toast_undone', {habit: habit.name}));
  return save(() => {
    const removed = habit.completions.filter(c => ids.includes(c.id));
    habit.completions = habit.completions.filter(c => !ids.includes(c.id));
    setAmount(habit, habit.amount - removed.reduce((sum, c) => sum + c.amount, 0));
  }, () => Promise.all(ids.map(id => api.undo(id))));
}

function askWho(habit) {
  const dialog = el('picker');
  return new Promise(resolve => {
    const pick = id => { dialog.close(); resolve(id); };
    dialog.replaceChildren(...views.picker(habit, board.people, {pick}));
    dialog.oncancel = () => resolve(null);
    dialog.onclick = event => { if (event.target === dialog) pick(null); };
    dialog.showModal();
  });
}

const actions = {
  select(id) {
    location.hash = id === 'everyone' ? '' : `person-${id}`;
  },

  async tap(habit) {
    if (habit.goal.kind === 'checkbox') {
      // A bouncing finger would otherwise mark a habit done and undo it again.
      const now = performance.now();
      if (now - (lastTap.get(habit.id) ?? -Infinity) < DOUBLE_TAP_MS) return;
      lastTap.set(habit.id, now);
      if (habit.status === 'done') {
        await remove(habit.id, habit.completions.map(c => c.id));
        return;
      }
    }
    let personId = habit.owner_id ?? selected();
    if (personId === 'everyone') personId = await askWho(habit);
    // The board may have been refreshed while someone was choosing.
    const current = board.habits.find(item => item.id === habit.id);
    if (personId !== null && current) await add(current, personId);
  },

  async takeAway(habit) {
    const mine = habit.completions.filter(c => c.person_id === selected());
    const last = (mine.length ? mine : habit.completions).at(-1);
    if (last) await remove(habit.id, [last.id]);
  },
};

function toast(text, undo) {
  clearTimeout(toastTimer);
  const button = undo && h('button', {onclick: () => { hideToast(); undo(); }}, t('undo'));
  el('toast').replaceChildren(h('span', {}, text), ...(button ? [button] : []));
  el('toast').classList.add('visible');
  toastTimer = setTimeout(hideToast, TOAST_MS);
}

function hideToast() {
  el('toast').classList.remove('visible');
  el('toast').replaceChildren();
}

function tick() {
  if (!board) return;
  el('clock').textContent = formatTime(new Date(), board.household.time_zone);
}

await loadStrings();
await refresh();
addEventListener('hashchange', () => { el('main').scrollTop = 0; render(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
setInterval(tick, 1000);
setInterval(refresh, REFRESH_MS);
