import * as api from './api.js';
import './keyboard.js';
import {h, screenName} from './dom.js';
import * as flames from './flames.js';
import * as history from './history.js';
import {askReasons} from './reasons.js';
import {formatTime, loadStrings, setLocale, t} from './i18n.js';
import {isHeld, whenFree} from './drag.js';
import * as swipe from './swipe.js';
import {isTouching, letGo, whenLifted} from './touch.js';
import {takeOver, unarchive} from './archive.js';
import {connect} from './live.js';
import {keyFor} from './memory.js';
import * as night from './night.js';
import {adminAddress, boardAddress, isFrontPage, slugInAddress} from './place.js';
import {connectShell, isTyping, onShell, sendBadge, shell} from './shell.js';
import {setFolded} from './folds.js';
import {arrange, partsOf} from './subtasks.js';
import * as views from './views.js';

const CATCH_UP_MS = 1500;
const SCREEN_KEY = keyFor('screen');
const NO_SCREEN = '-';
const TOAST_MS = 6000;
const DOUBLE_TAP_MS = 400;
const CELEBRATE_MS = 600;
const OFFLINE_NOTICE_MS = 3000; // A restarting server is back sooner than this.
const RETURNS = ['pick_up', 'small_step', 'rethink'];

const el = id => document.getElementById(id);
let slug = slugInAddress;
let board = null;
let latest = null; // The newest board from the server, not yet shown if a tap is being saved
let needed = 0; // The first revision that includes everything this screen has saved
let needsSetup = false;
let address = '';
let online = true;
let offlineTimer;
let loggedIn = false;
let choosing = false;
let isStale = false; // Not drawn, because of a finger or because nobody can see it
let saving = 0;
let idleTimer;
let queue = Promise.resolve();
let toastTimer;
let fresh = {marks: [], at: -Infinity}; // What was just finished here
const lastTap = new Map();

const screen = () => board?.screens.find(item => item.slug === slug) ?? null;

/** The person being shown, or 'everyone'. */
function selected() {
  const wanted = history.parse(location.hash)?.personId
    ?? (location.hash ? null : screen()?.default_person_id);
  return board?.people.some(p => p.id === wanted) ? wanted : 'everyone';
}

function render() {
  const isDrawn = el('clock') !== null; // Until then, a finger has nothing to miss.
  isStale = isDrawn && isTouching() || isHeld() || swipe.isSliding() || !shell.visible;
  if (isStale) return; // Letting go, or being shown again, draws the page.
  const focused = document.activeElement?.dataset?.key;
  if (!board) {
    el('main').replaceChildren(...needsSetup ? views.welcome(address) : views.message(t('loading'), ''));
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
  // A person's page opens on their past days.
  const page = person && (history.parse(location.hash) ?? history.parse(`#person-${id}`));
  const past = page && !page.isToday ? page : null;
  if (!past) history.close();
  flames.open(`${id}${location.hash}`);
  const content = past ? history.historyView(board, past, render, toast) : person
    ? views.personView(board, person, actions) : views.overview(board, screen(), actions);
  el('main').replaceChildren(...content.filter(Boolean));
  el('people').replaceChildren(...views.tabs(board, id, actions));
  celebrate();
  if (focused) document.querySelector(`[data-key="${focused}"]`)?.focus({preventScroll: true});
}

/** Animate a habit that was just finished, carrying on if the page is drawn again meanwhile. */
function celebrate() {
  const elapsed = performance.now() - fresh.at;
  for (const {key, habitId, personId} of fresh.marks) {
    const mark = document.querySelector(`[data-key="${key}"] .mark`);
    // It may have been undone right away.
    if (!mark || find(habitId, personId)?.progress.status !== 'done') continue;
    const fire = flames.burn(key);
    if (fire) mark.append(fire);
    if (elapsed > CELEBRATE_MS) continue;
    mark.classList.add('just-done');
    mark.style.setProperty('animation-delay', `${-elapsed}ms`);
  }
}

/** Show the server's newest board, unless it is missing something tapped here. */
function showLatest() {
  if (saving || !latest || latest.revision < needed) return;
  board = structuredClone(latest);
  setLocale(board.household.locale);
  choosing = needsChooser();
  render();
  tick();
  const left = board.people.reduce((sum, person) => sum + person.due_today - person.done_today, 0);
  sendBadge(left, t('habits_left', {count: left}));
}

function receive(next) {
  const isNewHousehold = needsSetup && next !== null;
  needsSetup = next === null;
  if (next === null) {
    board = latest = null;
    render();
    api.session().then(session => { address = session.address; render(); }, () => {});
  } else if (!latest || next.revision >= latest.revision) {
    latest = next;
    showLatest();
    // This screen was waiting for the setup, and its address says which one it is.
    if (isNewHousehold && slug && !screen() && !shell.isEmbedded) actions.addScreen(screenName(slug), null);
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
    toast(online ? t('error_save') : t('error_offline'));
    board = structuredClone(latest);
    render();
  }
  showLatest();
  if (!saving && latest.revision < needed) {
    setTimeout(() => { if (latest.revision < needed) catchUp(); }, CATCH_UP_MS);
  }
}

/** One person's progress with a habit on the current board, which may have been refreshed. */
function find(habitId, personId) {
  const habit = board.habits.find(item => item.id === habitId);
  const progress = habit?.people.find(item => item.person_id === personId);
  return progress ? {habit, progress} : null;
}

function setAmount({goal}, progress, amount) {
  progress.amount = amount;
  const wasDone = progress.status === 'done';
  const isDone = amount >= goal.target;
  if (wasDone === isDone) return;
  progress.status = isDone ? 'done' : 'pending';
  progress.done_this_week += isDone ? 1 : -1;
  progress.recent.at(-1).status = progress.status;
}

const personName = id => board.people.find(p => p.id === id)?.name ?? '';

function add(habit, progress) {
  const id = api.newId();
  const saved = [id];
  const day = board.day;
  const {person_id} = progress;
  const names = {habit: habit.name, person: personName(person_id)};
  const finishes = progress.status !== 'done' && progress.amount + 1 >= habit.goal.target;
  const also = finishes ? alsoDone(habit, progress) : [];
  if (finishes) {
    const marks = [{habit, progress}, ...also].flatMap(item => {
      const level = flames.levelWhenDone(item.progress.streak, item.progress.due_today);
      return [`cell-${item.habit.id}-${person_id}`, `habit-${item.habit.id}`]
        .map(key => ({key, level, habitId: item.habit.id, personId: person_id}));
    });
    fresh = {marks, at: performance.now()};
    flames.ignite(marks.map(({key, level}) => [key, level]));
  }
  const finished = [progress, ...also.map(item => item.progress)];
  const isLast = finishes && progress.due_today && board.habits.every(other => other.people.every(
    item => finished.includes(item) || item.person_id !== person_id || !item.due_today || item.status === 'done'));
  let text = t('toast_done', names);
  if (habit.goal.kind === 'count') {
    text = t('toast_added', {...names, amount: progress.amount + 1, target: habit.goal.target});
  }
  if (finishes && RETURNS.includes(progress.encouragement)) text = t('toast_back', names);
  toast(isLast ? t('toast_all_done', names) : text, () => remove(habit.id, person_id, saved));
  return save(() => {
    progress.completions.push({id, habit_id: habit.id, person_id, day, amount: 1});
    setAmount(habit, progress, progress.amount + 1);
    for (const item of also) {
      const {habit: other, progress: theirs} = item;
      const amount = other.goal.target - theirs.amount;
      theirs.completions.push({id: `${id}-${other.id}`, habit_id: other.id, person_id, day, amount});
      setAmount(other, theirs, other.goal.target);
    }
  }, async () => {
    const result = await api.complete({id, habit_id: habit.id, person_id, day});
    saved[0] = result.body.id; // Another screen may have marked the same habit first.
    return result.revision;
  });
}

/** What else is done once a habit is: its subtasks, or the habit it was the last subtask of. */
function alsoDone(habit, progress) {
  const isOpen = item => item.progress.status === 'pending';
  const parts = partsOf(board, habit, progress.person_id).filter(isOpen);
  const parent = find(habit.parent_id, progress.person_id);
  const isLastPart = parent && isOpen(parent) && !partsOf(board, parent.habit, progress.person_id)
    .some(item => item.habit.id !== habit.id && isOpen(item));
  return isLastPart ? [parent] : parts;
}

/** Undo what no longer holds once these taps are undone, as the server does. */
function alsoUndo(habit, progress, ids) {
  const parent = find(habit.parent_id, progress.person_id);
  if (parent) {
    if (progress.status !== 'done') clear(parent, parent.progress.completions);
    return;
  }
  const parts = partsOf(board, habit, progress.person_id);
  // Leave subtasks that were done before the whole habit was marked.
  const linked = parts.map(item => [item, item.progress.completions
    .filter(tap => ids.some(id => tap.id === `${id}-${item.habit.id}`))]);
  const isLinked = linked.some(([, taps]) => taps.length);
  for (const [item, taps] of linked) clear(item, isLinked ? taps : item.progress.completions);
}

function clear({habit, progress}, taps) {
  progress.completions = progress.completions.filter(tap => !taps.includes(tap));
  setAmount(habit, progress, progress.amount - taps.reduce((sum, tap) => sum + tap.amount, 0));
}

function remove(habitId, personId, ids) {
  const found = find(habitId, personId);
  if (!found) return;
  const {habit, progress} = found;
  toast(t('toast_undone', {habit: habit.name, person: personName(personId)}));
  return save(() => {
    clear(found, progress.completions.filter(tap => ids.includes(tap.id)));
    alsoUndo(habit, progress, ids);
  }, async () => {
    const results = await Promise.all(ids.map(id => api.undo(id)));
    return Math.max(...results.map(result => result.revision));
  });
}

const actions = {
  redraw: () => render(),

  select(id) {
    location.hash = id === 'everyone' ? id : `person-${id}`;
    history.close(); // Tapping the same person again leads back to this week.
    render();
  },

  chooseScreen() {
    choosing = true;
    render();
  },

  /** Use a screen on this device, or none for a phone. */
  useScreen(name) {
    localStorage.setItem(SCREEN_KEY, name ?? NO_SCREEN);
    location.assign(boardAddress(name));
  },

  async addScreen(name, personId) {
    try {
      const {body} = await api.addScreen({name, default_person_id: personId});
      actions.useScreen(body.slug);
    } catch {
      toast(t('error_save'));
    }
  },

  async tap(habit, progress) {
    if (habit.goal.kind === 'checkbox') {
      // A bouncing finger would otherwise mark a habit done and undo it again.
      const now = performance.now();
      const key = `${habit.id}-${progress.person_id}`;
      if (now - (lastTap.get(key) ?? -Infinity) < DOUBLE_TAP_MS) return;
      lastTap.set(key, now);
      if (progress.status === 'done') {
        await remove(habit.id, progress.person_id, progress.completions.map(c => c.id));
        return;
      }
    }
    await add(habit, progress);
  },

  async answer(suggestion, accepted) {
    try {
      await api.answerSuggestion(suggestion.id, accepted);
      if (accepted) toast(t('suggest_moved'));
    } catch {
      toast(t('error_save'));
    }
  },

  edit: habit => actions.openEditor(habit.id),

  async openEditor(page) {
    try {
      await api.session(); // Without the server, a wall screen would be stuck on an error page.
      location.assign(adminAddress(`#habits/${page}`));
    } catch {
      toast(t('error_load'));
    }
  },

  /** Show habits in a new order, leaving those that are not on this page in place. */
  reorder(change) {
    if (!change) {
      render();
      return;
    }
    const before = board.habits.map(habit => habit.id);
    const {ids, move} = change;
    const moved = move && board.habits.find(habit => habit.id === move.habit_id);
    const back = move && {...move, parent_id: moved.parent_id};
    const put = (order, next) => save(() => {
      const queue = order.map(id => board.habits.find(habit => habit.id === id)).filter(Boolean);
      const habits = board.habits.map(habit => order.includes(habit.id) ? queue.shift() : habit);
      const nested = habits.find(habit => habit.id === next?.habit_id);
      if (nested) nested.parent_id = next.parent_id;
      board.habits = arrange(habits);
    }, async () => (await api.orderHabits(order, next)).revision);
    const parent = move && board.habits.find(habit => habit.id === move.parent_id);
    if (parent) setFolded(parent.id, false); // Show where it went.
    toast(parent ? t('moved_into', {habit: moved.name, parent: parent.name}) : t('suggest_moved'),
      () => put(before, back));
    put(ids, move);
  },

  askReasons(person, own) {
    askReasons(person, own, toast);
  },

  async takeAway(habit, progress) {
    const last = progress.completions.at(-1);
    if (last) await remove(habit.id, progress.person_id, [last.id]);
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
  if (!board || !shell.visible) return;
  const {time_zone: timeZone} = board.household;
  el('clock').textContent = formatTime(new Date(), timeZone);
  if (!shell.isEmbedded) night.update(screen(), timeZone);
}

/** A new device picks which screen it is. Unknown addresses do too. */
function needsChooser() {
  if (shell.isEmbedded) return false; // The home screen says which screen this is.
  if (choosing) return true;
  return slug ? !screen() : localStorage.getItem(SCREEN_KEY) === null;
}

/** After a while without a touch, a named screen returns to its default view and logs out. */
function restartIdleTimer() {
  clearTimeout(idleTimer);
  if (!screen()) return;
  idleTimer = setTimeout(() => {
    document.querySelector('dialog')?.close();
    if (location.hash) globalThis.history.replaceState(null, '', location.pathname + location.search);
    el('main').scrollTop = 0;
    history.close();
    swipe.close();
    render();
    if (loggedIn) {
      loggedIn = false;
      api.logout().catch(() => {});
      api.setCsrf(null);
    }
  }, screen().idle_seconds * 1000);
}

const remembered = localStorage.getItem(SCREEN_KEY);
if (isFrontPage && !shell.isEmbedded && remembered && remembered !== NO_SCREEN) {
  location.replace(`${boardAddress(remembered)}${location.hash}`);
}
for (const wait of [whenFree, swipe.whenStill, whenLifted]) wait(() => { if (isStale) render(); });
onShell(() => {
  slug = shell.screenId ?? slug;
  if (!shell.visible) letGo(); // A hidden page may not hear that a finger left.
  if (!board) return;
  choosing = needsChooser();
  render();
  tick();
});
await loadStrings();
connectShell(() => isHeld() || swipe.isSliding() || isTyping());
// Someone logged in may also change days older than a week.
api.session().then(session => {
  loggedIn = session.logged_in;
  api.setCsrf(session.csrf_token);
  const archived = takeOver();
  if (archived) {
    toast(t('archived_name', archived), () => unarchive(archived).catch(() => toast(t('error_save'))));
  }
}, () => {});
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
    clearTimeout(offlineTimer);
    if (online) {
      el('offline').hidden = true;
      return;
    }
    const since = new Date();
    offlineTimer = setTimeout(() => {
      el('offline').textContent = board
        ? t('offline_since', {time: formatTime(since, board.household.time_zone)}) : t('offline');
      el('offline').hidden = false;
    }, OFFLINE_NOTICE_MS);
  },
});
addEventListener('hashchange', () => { el('main').scrollTop = 0; render(); });
addEventListener('pointerdown', restartIdleTimer);
addEventListener('keydown', restartIdleTimer);
setInterval(tick, 1000);
