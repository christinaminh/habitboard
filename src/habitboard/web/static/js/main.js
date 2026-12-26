import * as api from './api.js';
import {h} from './dom.js';
import {formatTime, loadStrings, setLocale, t} from './i18n.js';
import {connect} from './live.js';
import * as views from './views.js';

const CATCH_UP_MS = 1500;
const SCREEN_KEY = 'habitboard-screen';
const NO_SCREEN = '-';
const TOAST_MS = 6000;
const DOUBLE_TAP_MS = 400;

const el = id => document.getElementById(id);
const slug = location.pathname.match(/^\/screen\/([^/]+)$/)?.[1] ?? null;
let board = null;
let latest = null; // The newest board from the server, not yet shown if a tap is being saved
let needed = 0; // The first revision that includes everything this screen has saved
let needsSetup = false;
let online = true;
let choosing = false;
let saving = 0;
let idleTimer;
let queue = Promise.resolve();
let toastTimer;
const lastTap = new Map();

const screen = () => board?.screens.find(item => item.slug === slug) ?? null;

/** The person being shown, or 'everyone'. */
function selected() {
  const [, id] = location.hash.match(/^#person-(\d+)$/) ?? [];
  const wanted = id ? Number(id) : location.hash ? null : screen()?.default_person_id;
  return board?.people.some(p => p.id === wanted) ? wanted : 'everyone';
}

function render() {
  const focused = document.activeElement?.dataset?.key;
  el('offline').hidden = online;
  if (!board) {
    const [title, text] = needsSetup ? [t('setup_title'), t('setup_text')] : [t('loading'), ''];
    el('main').replaceChildren(...views.message(title, text));
    return;
  }
  document.body.classList.toggle('choosing', choosing);
  el('header').replaceChildren(...views.header(board));
  if (choosing) {
    // Keep what someone is typing when an update arrives.
    if (!el('main').querySelector('.chooser')) {
      el('main').replaceChildren(...views.chooser(board, slug, actions));
    }
    el('people').replaceChildren();
    return;
  }
  const id = selected();
  const person = board.people.find(p => p.id === id);
  const content = person
    ? views.personView(board, person, actions) : views.overview(board, screen(), actions);
  el('main').replaceChildren(...content.filter(Boolean));
  el('people').replaceChildren(...views.tabs(board, id, actions));
  if (focused) document.querySelector(`[data-key="${focused}"]`)?.focus({preventScroll: true});
}

/** Show the server's newest board, unless it is missing something tapped here. */
function showLatest() {
  if (saving || !latest || latest.revision < needed) return;
  board = structuredClone(latest);
  setLocale(board.household.locale);
  choosing = needsChooser();
  render();
}

function receive(next) {
  needsSetup = next === null;
  if (next === null) {
    board = latest = null;
    render();
  } else if (!latest || next.revision >= latest.revision) {
    latest = next;
    showLatest();
  }
}

/** Get the board directly, for when live updates are not getting through. */
async function catchUp() {
  try {
    receive((await api.getBoard()).body);
  } catch {
    // The connection notice is already showing, and live updates will catch up.
  }
}

/**
 * Show a change at once, then save it. If saving fails, put things back.
 * Changes are sent one at a time, so an undo never overtakes the tap it undoes.
 */
async function save(change, send) {
  change();
  render();
  saving += 1;
  let failed = false;
  queue = queue.then(send).then(revision => { needed = Math.max(needed, revision); })
    .catch(() => { failed = true; });
  await queue;
  saving -= 1;
  if (failed) {
    toast(t('error_save'));
    board = structuredClone(latest);
    render();
  }
  showLatest();
  if (!saving && latest.revision < needed) {
    setTimeout(() => { if (latest.revision < needed) catchUp(); }, CATCH_UP_MS);
  }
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
    saved[0] = result.body.id; // Another screen may have marked the same habit first.
    return result.revision;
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
  }, async () => {
    const results = await Promise.all(ids.map(id => api.undo(id)));
    return Math.max(...results.map(result => result.revision));
  });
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
    location.hash = id === 'everyone' ? id : `person-${id}`;
  },

  chooseScreen() {
    choosing = true;
    render();
  },

  /** Use a screen on this device, or none for a phone. */
  useScreen(name) {
    localStorage.setItem(SCREEN_KEY, name ?? NO_SCREEN);
    location.assign(name ? `/screen/${name}` : '/');
  },

  async addScreen(name, personId) {
    try {
      const {body} = await api.addScreen({name, default_person_id: personId});
      actions.useScreen(body.slug);
    } catch {
      toast(t('error_save'));
    }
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

/** A new device picks which screen it is. Unknown addresses do too. */
function needsChooser() {
  if (choosing) return true;
  return slug ? !screen() : localStorage.getItem(SCREEN_KEY) === null;
}

/** After a while without a touch, a named screen returns to its default view. */
function restartIdleTimer() {
  clearTimeout(idleTimer);
  if (!screen()) return;
  idleTimer = setTimeout(() => {
    if (el('picker').open) el('picker').dispatchEvent(new Event('cancel'));
    if (el('picker').open) el('picker').close();
    if (location.hash) history.replaceState(null, '', location.pathname);
    el('main').scrollTop = 0;
    render();
  }, screen().idle_seconds * 1000);
}

const remembered = localStorage.getItem(SCREEN_KEY);
if (!slug && location.pathname === '/' && remembered && remembered !== NO_SCREEN) {
  location.replace(`/screen/${remembered}${location.hash}`);
}
await loadStrings();
el('offline').textContent = t('offline');
render();
connect({
  onBoard: next => {
    const isFirst = !board;
    receive(next);
    if (isFirst) restartIdleTimer();
  },
  onStatus: value => {
    if (online === value) return;
    online = value;
    el('offline').hidden = online;
  },
});
addEventListener('hashchange', () => { el('main').scrollTop = 0; render(); });
addEventListener('pointerdown', restartIdleTimer);
addEventListener('keydown', restartIdleTimer);
setInterval(tick, 1000);
