/** Builds the page from the board's state. Every tap goes back through `actions`. */
import {check, h, ring, textOn} from './dom.js';
import {formatDay, formatList, formatTime, t} from './i18n.js';

const colors = color => ({'--person': color, '--on-person': textOn(color)});

export function avatar(person) {
  const {kind, value} = person.avatar;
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

export function overview(board, screen, actions) {
  const shared = board.habits.filter(habit => habit.owner_id === null);
  return [
    h('div', {class: 'people-grid'}, ...board.people.map(p => personCard(p, actions))),
    ...section(t('shared'), shared, board, null, actions),
    h('button', {class: 'plain', 'data-key': 'change-screen', onclick: actions.chooseScreen},
      screen ? t('this_screen', {name: screen.name}) : t('no_screen')),
  ];
}

/** Asks a new device which screen it is. Common rooms need no keyboard. */
export function chooser(board, slug, actions) {
  let personId = null;
  const taken = new Set(board.screens.map(screen => screen.name));
  const name = h('input', {
    id: 'screen-name', maxlength: 40, autocomplete: 'off', placeholder: t('screen_name'),
    'aria-label': t('screen_name'),
    value: slug ? decodeURIComponent(slug).replaceAll('-', ' ') : '',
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

export function personView(board, person, actions) {
  const own = board.habits.filter(habit => habit.owner_id === person.id);
  const weekly = own.filter(h => !h.due_today && h.status === 'pending');
  const later = own.filter(h => !h.due_today && h.status !== 'pending');
  const shared = board.habits.filter(habit => habit.owner_id === null);
  return [
    h('div', {class: 'person-summary', style: colors(person.color)},
      avatar(person), h('h2', {}, person.name), h('p', {}, progressText(person)),
      h('p', {class: 'muted'}, streakText(person.streak))),
    own.length ? null : h('p', {class: 'muted'}, t('no_habits')),
    ...section(t('today'), own.filter(habit => habit.due_today), board, person, actions),
    ...section(t('this_week'), weekly, board, person, actions),
    ...section(t('shared'), shared, board, person, actions),
    ...section(t('not_due'), later, board, person, actions),
  ];
}

export function message(title, text) {
  return [h('div', {class: 'message'}, h('h2', {}, title), h('p', {}, text))];
}

export function picker(habit, people, actions) {
  return [
    h('p', {class: 'muted'}, t('who_habit', {icon: habit.icon, habit: habit.name})),
    h('h2', {}, t('who')),
    h('div', {class: 'picker-people'}, ...people.map(p => h('button', {
      class: 'picker-person', style: colors(p.color), onclick: () => actions.pick(p.id),
    }, avatar(p), p.name))),
    h('button', {class: 'plain', onclick: () => actions.pick(null)}, t('cancel')),
  ];
}

function personCard(person, actions) {
  const fraction = person.due_today ? person.done_today / person.due_today : 0;
  return h('button', {
    class: 'person-card', style: colors(person.color), 'data-key': `card-${person.id}`,
    onclick: () => actions.select(person.id),
  },
  h('span', {class: 'ring-box'}, ring(fraction), avatar(person)),
  h('span', {class: 'card-text'},
    h('strong', {}, person.name),
    h('span', {}, progressText(person)),
    h('span', {class: 'muted'}, streakText(person.streak))));
}

function progressText({done_today: done, due_today: due}) {
  if (!due) return t('nothing_due');
  return done === due ? t('all_done') : t('progress', {done, due});
}

function streakText({current, unit}) {
  return current ? t(`streak_${unit}`, {count: current}) : t('no_streak');
}

function section(title, habits, board, person, actions) {
  if (!habits.length) return [];
  return [
    h('h3', {}, title),
    h('div', {class: 'habits'}, ...habits.map(habit => habitCard(habit, board, person, actions))),
  ];
}

function habitCard(habit, board, person, actions) {
  const {goal, schedule} = habit;
  const isCount = goal.kind === 'count';
  const done = habit.status === 'done';
  const names = [...new Set(habit.completions.map(c => c.person_id))]
    .map(id => board.people.find(p => p.id === id)?.name).filter(Boolean);
  const details = [
    isCount && t('count', {amount: habit.amount, target: goal.target, unit: goal.unit}),
    schedule.kind === 'times_per_week' && (schedule.done_this_week >= schedule.times
      ? t('week_met') : t('week_count', {done: schedule.done_this_week, times: schedule.times})),
    habit.owner_id === null && names.length && t('done_by', {names: formatList(names)}),
    habit.streak.current > 0 && streakText(habit.streak),
  ].filter(Boolean);
  const card = h('button', {
    class: 'habit-main', 'data-key': `habit-${habit.id}`,
    'aria-pressed': isCount ? undefined : String(done),
    onclick: () => actions.tap(habit),
  },
  h('span', {class: 'habit-icon', 'aria-hidden': 'true'}, habit.icon || '•'),
  h('span', {class: 'habit-text'},
    h('strong', {}, habit.name),
    h('span', {class: 'muted'}, details.length ? details.join(' · ') : t('no_streak')),
    recentDays(habit)),
  h('span', {class: 'mark'}, ring(done ? 1 : habit.amount / goal.target),
    done ? check() : isCount ? h('span', {class: 'plus', 'aria-hidden': 'true'}, '+') : null));
  const minus = isCount && habit.amount > 0 ? h('button', {
    class: 'minus', 'data-key': `minus-${habit.id}`,
    'aria-label': t('take_one_away', {habit: habit.name}),
    onclick: () => actions.takeAway(habit),
  }, '−') : null;
  return h('div', {
    class: `habit ${done ? 'is-done' : ''}`, style: person ? colors(person.color) : {},
  }, card, minus);
}

function recentDays(habit) {
  const days = habit.recent.map(({day, status}) => t('history_day', {
    day: formatDay(day, {weekday: 'long'}), status: t(`status_${status}`),
  }));
  return h('span', {class: 'week', role: 'img', 'aria-label': t('history', {days: days.join(', ')})},
    ...habit.recent.map(({day, status}) => h('i', {class: `day ${status}`},
      formatDay(day, {weekday: 'narrow'}))));
}
