/** Builds the page from the board's state. Every tap goes back through `actions`. */
import {check, h, ring, screenName, textOn, timeMark} from './dom.js';
import {draggable} from './drag.js';
import {flame, flameLevel} from './flames.js';
import {foldButton, unfolded} from './folds.js';
import {countParts, nesting} from './subtasks.js';
import {adminAddress, BASE} from './place.js';
import {shell} from './shell.js';
import {editButton, isOpen as isSlidOpen, swipeable} from './swipe.js';
import {formatDay, formatTime, t} from './i18n.js';

/** A person's color. base.css turns it into the ones to use, which are darker at night. */
export const colors = color => ({'--own': color, '--on-own': textOn(color)});

export function avatar(person) {
  const {kind, value} = person.avatar;
  if (kind === 'image') {
    return h('span', {class: 'avatar image', style: colors(person.color), 'aria-hidden': 'true'},
      h('img', {src: `${BASE}/avatars/${value}.png`, alt: ''}));
  }
  const text = kind === 'emoji' ? value : [...person.name][0]?.toUpperCase() ?? '?';
  return h('span', {class: `avatar ${kind}`, style: colors(person.color), 'aria-hidden': 'true'}, text);
}

export function header(board) {
  return [
    h('h1', {}, formatDay(board.day, {weekday: 'long'}), ' ',
      h('small', {}, formatDay(board.day, {month: 'long', day: 'numeric'}))),
    h('time', {id: 'clock'}, formatTime(new Date(), board.household.time_zone)),
  ];
}

export function tabs(board, selected, actions) {
  const tab = (id, label, picture, style) => h('button', {
    class: 'tab', style, 'data-key': `tab-${id}`, 'aria-current': selected === id && 'page',
    onclick: () => actions.select(id),
  }, picture, h('span', {class: 'tab-name'}, label));
  const everyone = h('span', {class: 'avatar everyone', 'aria-hidden': 'true'},
    ...board.people.slice(0, 4).map(p => h('i', {style: colors(p.color)})));
  return [
    tab('everyone', t('everyone'), everyone),
    ...board.people.map(p => tab(p.id, p.name, avatar(p), colors(p.color))),
  ];
}

/** Everyone's tasks: a row for each habit, a column for each person. */
export function overview(board, screen, actions) {
  const rows = board.habits.filter(habit => habit.people.some(isOpen));
  const parts = habit => rows.filter(row => row.parent_id === habit.id).length;
  return [
    swipeable(draggable(h('div', {class: 'board', style: {'--people': board.people.length}},
      h('div', {class: 'board-row board-head'}, h('span', {class: 'board-name'}),
        h('div', {class: 'cells'}, ...board.people.map(p => personHead(p, actions)))),
      ...unfolded(rows).map(habit => boardRow(habit, board, isPart(habit, rows), parts(habit), actions)),
      rows.length ? null
        : h('p', {class: 'muted'}, board.habits.length ? t('nothing_due') : t('no_habits'))),
    {ignore: '.cells, .fold, .row-edit', onEnd: actions.reorder, ...nesting(board.habits)})),
    h('button', {
      class: board.habits.length ? 'add' : 'primary button', 'data-key': 'add-habit',
      onclick: () => actions.openEditor('new'),
    }, `+ ${t('add_habit')}`),
    rows.length ? h('p', {class: 'muted hint'}, t('row_hint')) : null,
    suggestion(board, actions),
    shell.isEmbedded ? null : h('button', {class: 'plain', 'data-key': 'change-screen', onclick: actions.chooseScreen},
      screen ? t('this_screen', {name: screen.name}) : t('no_screen')),
    h('a', {class: 'plain', href: adminAddress()}, t('settings')),
  ];
}

/** One suggestion at a time, so the tasks stay the main thing. */
function suggestion(board, actions) {
  const [item] = board.suggestions;
  if (!item) return null;
  return h('div', {class: 'suggestion'},
    h('p', {}, suggestionText(item, board.habits)),
    h('div', {class: 'chips'},
      h('button', {class: 'chip', onclick: () => actions.answer(item, true)}, t('suggest_yes')),
      h('button', {class: 'chip', onclick: () => actions.answer(item, false)}, t('suggest_no'))));
}

export function suggestionText(item, habits) {
  const name = id => habits.find(habit => habit.id === id)?.name ?? '';
  const values = {habit: name(item.habit_id), days: item.days, of: item.of_days};
  return item.before_habit_id === null ? t(`suggest_${item.time_of_day}`, values)
    : t('suggest_before', {...values, other: name(item.before_habit_id)});
}

/** A kind word for a habit. The wording changes daily, because repeated messages stop being read. */
function encouragement(board, habit, progress) {
  const kind = progress.encouragement;
  if (!kind || progress.status !== 'pending') return null;
  if (kind === 'small_step' && habit.small_step) {
    return t('encourage_own_step', {step: habit.small_step});
  }
  // Doing part of it could mean taking part of a dose.
  const isMedicine = habit.icon === '💊' && kind !== 'new';
  const choices = t(`encourage_${isMedicine ? 'pick_up' : kind}`).split('|');
  return choices[(Date.parse(board.day) / 86_400_000 + habit.id) % choices.length];
}

export function habitName(habit) {
  return h('strong', {}, habit.name, timeMark(habit.time_of_day, t(`time_${habit.time_of_day}`)));
}

/** Why the habit is worth it: the person's own words if given, then what a study found. */
function reasons({study}, why) {
  return [why, study && t('study', {finding: t(`why_${study.topic}`), source: study.source})]
    .filter(Boolean).map(text => h('span', {class: 'reason'}, text));
}

function personHead(person, actions) {
  const {done_today: done, due_today: due} = person;
  return h('button', {
    class: 'person-head', style: colors(person.color), 'data-key': `head-${person.id}`,
    'aria-label': `${person.name}: ${progressText(person)}`,
    onclick: () => actions.select(person.id),
  },
  h('span', {class: 'ring-box'}, ring(due ? done / due : 0), avatar(person)),
  h('span', {class: 'tab-name'}, person.name));
}

/** Whether a habit is shown under the one it belongs to, which may not be due today. */
const isPart = (habit, shown) => shown.some(other => other.id === habit.parent_id);

function boardRow(habit, board, isNested, partCount, actions) {
  const isShared = habit.people.length > 1;
  // Reasons for a shared habit are personal, so they stay on each person's page.
  const isOwn = habit.owner_id !== null;
  const isFinished = habit.people.every(item => markState(habit, item));
  const details = [habit.cue, targetText(habit), isShared && isFinished && t('everyone_did_it')]
    .filter(Boolean).join(' · ');
  // No name, so nobody is singled out on a shared screen.
  const kind = habit.people.map(item => encouragement(board, habit, item)).find(Boolean);
  // Only where there is a message already, to keep the board easy to scan.
  const missed = habit.people.some(item => item.was_missed && item.encouragement);
  return h('div', {
    class: `board-row board-habit ${isFinished ? 'is-finished' : ''} ${isSlidOpen(habit.id) ? 'is-open' : ''}`, 'data-item': habit.id,
    'data-parent': isNested && habit.parent_id,
  },
    h('div', {class: 'board-name'},
      h('span', {class: 'habit-icon', 'aria-hidden': 'true'}, habit.icon || '•'),
      h('span', {class: 'habit-text'},
        habitName(habit),
        details && h('span', {class: 'muted'}, details),
        kind && h('span', {class: 'encouragement'}, kind),
        ...missed ? reasons(habit, isOwn && habit.people[0].why).slice(0, 1) : [])),
    foldButton(habit.id, habit.name, partCount, actions.redraw),
    h('div', {class: 'cells'}, ...board.people.map(person => {
      const progress = habit.people.find(item => item.person_id === person.id);
      return progress ? cell(habit, progress, person, countParts(board, habit, person.id), actions) : h('span');
    })),
    editButton(habit, actions.edit));
}

function cell(habit, progress, person, parts, actions) {
  return h('button', {
    class: `cell ${markState(habit, progress)}`, style: colors(person.color),
    'data-key': `cell-${habit.id}-${person.id}`,
    'aria-label': t('cell', {
      habit: habit.name, person: person.name,
      status: progressDetails(habit, progress, parts) || t(`status_${progress.status}`),
    }),
    'aria-pressed': habit.goal.kind === 'count' ? undefined : String(progress.status === 'done'),
    onclick: () => actions.tap(habit, progress),
  }, mark(habit, progress, parts));
}

/** Due today, or a weekly habit that can be done any day. */
const isOpen = progress => progress.due_today || progress.status !== 'not_due' || isWeekMet(progress);
const isWeekMet = progress => progress.status === 'not_due' && progress.done_this_week > 0;

function markState(habit, progress) {
  if (progress.status === 'done') return 'is-done';
  return isWeekMet(progress) ? 'is-met' : '';
}

/** A ring that fills up, with the numbers inside, or a check mark. */
function mark(habit, progress, parts) {
  const {goal, schedule} = habit;
  const done = progress.status === 'done' || isWeekMet(progress);
  const [amount, target] = goal.kind === 'count' ? [progress.amount, goal.target]
    : parts.done ? [parts.done, parts.total]
      : schedule.kind === 'times_per_week' ? [progress.done_this_week, schedule.times] : [0, 1];
  return h('span', {class: 'mark'}, ring(done ? 1 : amount / target),
    done ? check() : target > 1
      ? h('span', {class: 'fraction', 'aria-hidden': 'true'}, `${amount}/${target}`) : null);
}

/** What the habit asks for, or nothing if once a day. */
function targetText({goal, schedule}) {
  return [
    goal.kind === 'count' && t('target_count', {target: goal.target, unit: goal.unit}),
    schedule.kind === 'times_per_week' && t('target_week', {count: schedule.times}),
  ].filter(Boolean).join(' · ');
}

/** How far along one person is, or nothing for a habit that is simply done or not. */
function progressDetails({goal, schedule}, progress, parts) {
  return [
    goal.kind === 'count'
      && t('count', {amount: progress.amount, target: goal.target, unit: goal.unit}),
    parts.total > 0 && progress.status !== 'done' && t('parts_done', parts),
    schedule.kind === 'times_per_week' && (progress.done_this_week >= schedule.times
      ? t('week_met') : t('week_count', {done: progress.done_this_week, times: schedule.times})),
  ].filter(Boolean).join(' · ');
}

/** Asks a new device which screen it is. Common rooms need no keyboard. */
export function chooser(board, slug, actions) {
  let personId = null;
  const taken = new Set(board.screens.map(screen => screen.name));
  const name = h('input', {
    id: 'screen-name', maxlength: 40, autocomplete: 'off', placeholder: t('screen_name'),
    'aria-label': t('screen_name'),
    value: slug ? screenName(slug) : '',
  });
  const rooms = t('rooms').split('|').filter(room => !taken.has(room));
  const views = [{id: null, label: t('everyone')},
    ...board.people.map(p => ({id: p.id, label: p.name}))];
  const viewButtons = views.map(({id, label}) => h('button', {
    type: 'button', class: 'chip', 'aria-pressed': String(id === null),
    onclick: event => {
      personId = id;
      for (const button of viewButtons) {
        button.setAttribute('aria-pressed', String(button === event.currentTarget));
      }
    },
  }, label));
  return [h('form', {
    class: 'chooser',
    onsubmit: event => {
      event.preventDefault();
      if (name.value.trim()) actions.addScreen(name.value.trim(), personId);
      else name.focus();
    },
  },
  h('h2', {}, t('which_screen')),
  board.screens.length ? h('div', {class: 'chips'}, ...board.screens.map(screen => h('button', {
    type: 'button', class: 'chip', onclick: () => actions.useScreen(screen.slug),
  }, screen.name))) : null,
  h('button', {type: 'button', class: 'chip', onclick: () => actions.useScreen(null)},
    t('phone')),
  h('h3', {}, t('new_screen')),
  name,
  h('div', {class: 'chips'}, ...rooms.map(room => h('button', {
    type: 'button', class: 'chip', onclick: () => { name.value = room; },
  }, room))),
  h('h3', {}, t('shows')),
  h('div', {class: 'chips'}, ...viewButtons),
  h('button', {class: 'primary'}, t('add_screen')))];
}

/** Who the page is about, and its three views. `current` is null for one habit, which leads back. */
export function pageHead(person, current) {
  const address = `#person-${person.id}`;
  const view = (name, text, end) => h('a', {
    class: 'chip', href: address + end, 'aria-current': current === name && 'page',
  }, text);
  return h('div', {class: 'person-summary'},
    current ? null : h('a', {class: 'chip', 'aria-label': t('back'), href: address}, '‹'),
    avatar(person),
    h('div', {class: 'person-name'}, h('h2', {}, person.name), h('p', {}, progressText(person))),
    current ? h('nav', {class: 'views', 'aria-label': person.name}, view('today', t('today'), '-today'),
      view('week', t('week'), ''), view('month', t('month'), '-month')) : null);
}

/** One person's tasks for today, then their streaks. */
export function personView(board, person, actions) {
  const own = board.habits.flatMap(habit => habit.people
    .filter(progress => progress.person_id === person.id).map(progress => ({habit, progress})));
  const open = own.filter(({progress}) => isOpen(progress));
  const later = own.filter(({progress}) => !isOpen(progress));
  const cards = items => {
    const habits = items.map(item => item.habit);
    const shown = unfolded(habits);
    return items.filter(({habit}) => shown.includes(habit)).flatMap(item => [
      habitCard(item, board, isPart(item.habit, habits),
        habits.filter(part => part.parent_id === item.habit.id).length, actions),
      item.progress.ask_why && h('button', {
        class: 'plain', 'data-key': 'ask-why', onclick: () => actions.askReasons(person, [item]),
      }, t('reasons_ask')),
    ]).filter(Boolean);
  };
  const section = (title, items) => items.length ? [
    h('h3', {}, title),
    swipeable(draggable(h('div', {class: 'habits'}, ...cards(items)),
      {ignore: '.minus, .plain, .fold, .row-edit', onEnd: actions.reorder, ...nesting(board.habits)})),
  ] : [];
  return [
    h('div', {class: 'person-page', style: colors(person.color)},
      pageHead(person, 'today'),
      own.length ? null : h('p', {class: 'muted'}, t('no_habits')),
      ...section(t('today'), open),
      ...section(t('not_due'), later),
      own.length ? streaks(person, own, actions) : null),
  ];
}

export function welcome(address) {
  return [h('div', {class: 'message welcome'}, h('h2', {}, t('setup_title')), h('p', {}, t('setup_text')),
    h('a', {class: 'primary button', href: adminAddress()}, t('setup_here')),
    h('div', {class: 'other-device'}, h('p', {}, t('setup_phone')),
      h('img', {src: `${BASE}/api/v1/setup/qr.svg`, alt: t('setup_code')}), h('p', {class: 'muted'}, address)))];
}

export function message(title, text) {
  return [h('div', {class: 'message'}, h('h2', {}, title), h('p', {}, text))];
}

function progressText({done_today: done, due_today: due}) {
  if (!due) return t('nothing_due');
  return done === due ? t('all_done') : t('progress', {done, due});
}

export function streakText({current, unit}) {
  return current ? t(`streak_${unit}`, {count: current}) : t('no_streak');
}

export function consistencyText({consistency: {done, due, unit}}) {
  return due ? t(`consistency_${unit}`, {done, due}) : t('no_history');
}

function habitCard({habit, progress}, board, isNested, partCount, actions) {
  const isCount = habit.goal.kind === 'count';
  const parts = countParts(board, habit, progress.person_id);
  const details = [habit.cue, progressDetails(habit, progress, parts)].filter(Boolean).join(' · ');
  const kind = encouragement(board, habit, progress);
  const card = h('button', {
    class: 'habit-main', 'data-key': `habit-${habit.id}`,
    'aria-pressed': isCount ? undefined : String(progress.status === 'done'),
    onclick: () => actions.tap(habit, progress),
  },
  h('span', {class: 'habit-icon', 'aria-hidden': 'true'}, habit.icon || '•'),
  h('span', {class: 'habit-text'},
    habitName(habit),
    details && h('span', {class: 'muted'}, details),
    kind && h('span', {class: 'encouragement'}, kind),
    ...progress.was_missed ? reasons(habit, progress.why) : []),
  mark(habit, progress, parts));
  const minus = isCount && progress.amount > 0 ? h('button', {
    class: 'minus', 'data-key': `minus-${habit.id}`,
    'aria-label': t('take_one_away', {habit: habit.name}),
    onclick: () => actions.takeAway(habit, progress),
  }, '−') : null;
  return h('div', {class: `habit ${markState(habit, progress)} ${isSlidOpen(habit.id) ? 'is-open' : ''}`, 'data-item': habit.id, 'data-parent': isNested && habit.parent_id},
    card, foldButton(habit.id, habit.name, partCount, actions.redraw), minus, editButton(habit, actions.edit));
}

function streaks(person, items, actions) {
  const written = items.filter(({progress}) => progress.why);
  const hasFlames = items.some(({progress}) => flameLevel(progress.streak));
  return h('section', {class: 'streaks'},
    h('h3', {}, t('streaks')),
    h('p', {class: 'muted'}, t('streak_all', {streak: streakText(person.streak)})),
    ...items.map(({habit, progress}) => h('div', {class: 'streak-row'},
      hasFlames ? h('span', {class: 'flame-box'}, flame(progress.streak, `streak-${habit.id}`)) : null,
      h('span', {class: 'streak-name'}, h('strong', {}, habit.name),
        h('span', {class: 'muted'}, consistencyText(progress), ' · ', streakText(progress.streak))),
      recentDays(progress))),
    written.length ? h('button', {
      class: 'plain', 'data-key': 'reasons', onclick: () => actions.askReasons(person, written),
    }, t('reasons_change')) : null);
}

function recentDays({recent}) {
  const days = recent.map(({day, status}) => t('history_day', {
    day: formatDay(day, {weekday: 'long'}), status: t(`status_${status}`),
  }));
  return h('span', {class: 'week', role: 'img', 'aria-label': t('history', {days: days.join(', ')})},
    ...recent.map(({day, status}) => h('i', {class: `day ${status}`},
      formatDay(day, {weekday: 'narrow'}))));
}
