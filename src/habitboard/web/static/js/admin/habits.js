/** Add, change, reorder and archive habits. */
import * as api from '../api.js';
import {shell} from '../shell.js';
import {archive, passOn, unarchive} from '../archive.js';
import {h} from '../dom.js';
import {formatDay, t} from '../i18n.js';
import {canBePartOf, hasParts, nesting} from '../subtasks.js';
import {habitName, suggestionText} from '../views.js';
import {choice, field, form, group, Problem, sortable, submit, weekdays} from './forms.js';

const ICONS = [
  '💧', '🧘', '📖', '🏃', '🚶', '🏋️', '🚴', '🏊', '💪', '😴', '🌙', '⏰',
  '💊', '🦷', '🍎', '🥗', '🥦', '☕', '🚭', '📵', '✍️', '📓', '💬', '🎓',
  '🎸', '🎹', '🎨', '🧠', '🙏', '❤️', '🌿', '☀️', '💰', '✏️', '🐕', '⭐',
];

const TIMES = ['morning', 'afternoon', 'evening', 'night', 'any'];

export async function render(app, argument, board) {
  if (Number(argument)) {
    try {
      return await editor(app, await api.habit(Number(argument)), board.habits, board);
    } catch (error) {
      if (error.code !== 'not_found') throw error;
      app.close('habits'); // Someone just took it off the board.
      return [];
    }
  }
  const habits = await api.habits();
  return argument === 'new' ? editor(app, null, habits, board) : list(app, habits, board);
}

function list(app, habits, board) {
  const active = habits.filter(habit => !habit.archived_on);
  const archived = habits.filter(habit => habit.archived_on);
  return [
    h('h1', {}, t('page_habits')),
    ...board.suggestions.map(item => suggestion(app, item, habits)),
    active.length ? null : h('p', {class: 'empty'}, t('no_habits_yet')),
    h('div', {class: 'actions'}, h('button', {
      class: 'primary', onclick: () => app.go('habits/new'),
    }, t('add_habit'))),
    sortable(active, {
      open: habit => app.go(`habits/${habit.id}`), content: habit => summary(habit, board),
      name: habit => habit.name,
      ...nesting(active),
      onMove: async ({ids, move}) => {
        await api.orderHabits(ids, move).catch(() => app.notify(t('error_save')));
        app.go('habits');
      },
    }),
    ...archived.length ? [
      h('h2', {}, t('archived')),
      h('ul', {class: 'list'}, ...archived.map(habit => h('li', {class: 'item'},
        h('span', {class: 'item-main'}, ...summary(habit, board)),
        h('button', {
          class: 'secondary', 'aria-label': t('restore_name', {name: habit.name}),
          onclick: async () => {
            await api.restoreHabit(habit.id).then(() => app.notify(t('restored', {name: habit.name})),
              () => app.notify(t('error_save')));
            app.go('habits');
          },
        }, t('restore'))))),
    ] : [],
  ];
}

function suggestion(app, item, habits) {
  const answer = async accepted => {
    await api.answerSuggestion(item.id, accepted).catch(() => app.notify(t('error_save')));
    app.go('habits');
  };
  return h('div', {class: 'empty'}, h('p', {}, suggestionText(item, habits)),
    h('div', {class: 'actions'},
      h('button', {class: 'secondary', onclick: () => answer(false)}, t('suggest_no')),
      h('button', {class: 'primary', onclick: () => answer(true)}, t('suggest_yes'))));
}

function summary(habit, board) {
  const {schedule, goal} = habit;
  const when = {
    daily: () => t('every_day'),
    weekdays: () => weekdays(board.household.week_start, 'short')
      .filter(([day]) => schedule.days.includes(day)).map(([, name]) => name).join(', '),
    times_per_week: () => t('target_week', {count: schedule.times}),
  }[schedule.kind]();
  const who = habit.owner_id === null ? t('everyone')
    : board.people.find(p => p.id === habit.owner_id)?.name;
  const target = goal.kind === 'count' ? t('target_count', goal) : '';
  const ended = habit.archived_on
    && t('archived_on', {day: formatDay(habit.archived_on, {dateStyle: 'medium'})});
  return [
    h('span', {class: 'item-icon', 'aria-hidden': 'true'}, habit.icon || '•'),
    h('span', {}, habitName(habit),
      h('small', {}, ended || [who, habit.cue, when, target].filter(Boolean).join(' · '))),
  ];
}

/** Archive a habit, after asking for the password if needed. */
async function takeOff(app, habit, habits) {
  try {
    const archived = await archive(habit, habits);
    if (app.isFromRow()) passOn(archived);
    else {
      app.notify(t('archived_name', habit), async () => {
        await unarchive(archived).catch(() => app.notify(t('error_save')));
        app.go('habits');
      });
    }
  } catch (error) {
    if (error.code === 'login_required') {
      app.logIn(t('login_to_archive', habit), () => takeOff(app, habit, habits));
      return;
    }
    app.notify(t('error_save'));
  }
  app.close('habits');
}

async function editor(app, habit, allHabits, board) {
  const schedule = habit?.schedule ?? {kind: 'daily'};
  const goal = habit?.goal ?? {kind: 'checkbox'};
  let owner = habit?.owner_id ?? null;
  let time = habit?.time_of_day ?? 'any';
  let kind = schedule.kind;
  const days = new Set(schedule.days ?? [0, 1, 2, 3, 4]);
  let times = schedule.times ?? 3;

  const name = h('input', {
    value: habit?.name ?? '', maxlength: 40, required: true, autocomplete: 'off',
    placeholder: t('habit_example'),
  });
  const cue = h('input', {
    value: habit?.cue ?? '', maxlength: 40, autocomplete: 'off', placeholder: t('cue_example'),
  });
  const smallStep = h('input', {
    value: habit?.small_step ?? '', maxlength: 40, autocomplete: 'off', placeholder: t('small_step_example'),
  });
  const topic = h('select', {onchange: () => showStudy()});
  const finding = h('p', {class: 'muted'});
  let studies = [];
  let found = 'none';
  const showStudy = () => {
    const study = studies.find(item => item.topic === (topic.value || found));
    finding.replaceChildren(...study ? [t(`why_${study.topic}`), ' ',
      shell.isEmbedded // A link would lead out of the home screen, with no way back.
        ? study.source : h('a', {href: study.url, target: '_blank', rel: 'noreferrer'}, study.source)] : [t('no_study')]);
  };
  const findStudy = async () => {
    try {
      ({found, studies} = await api.studies(name.value));
    } catch {
      return; // It is only a preview, and saving reports its own errors.
    }
    if (!topic.options.length) {
      topic.append(...[['', t('study_from_name')], ['none', t('study_none')],
        ...studies.map(item => [item.topic, t(`topic_${item.topic}`)])]
        .map(([value, label]) => h('option', {value}, label)));
      topic.value = habit?.topic ?? '';
    }
    showStudy();
  };
  name.addEventListener('change', findStudy);
  await findStudy();
  const icon = h('input', {
    value: habit?.icon ?? '', maxlength: 16, autocomplete: 'off', 'aria-label': t('icon'), 'data-emoji': 'true',
    oninput: () => markIcon(),
  });
  const icons = ICONS.map(text => h('button', {
    type: 'button', onclick: () => { icon.value = icon.value === text ? '' : text; markIcon(); },
  }, text));
  function markIcon() {
    for (const button of icons) {
      button.setAttribute('aria-pressed', String(button.textContent === icon.value.trim()));
    }
  }
  markIcon();

  const dayPicker = h('div', {class: 'weekdays'},
    ...weekdays(board.household.week_start, 'short').map(([day, label]) => h('button', {
      type: 'button', class: 'chip', 'aria-pressed': String(days.has(day)),
      onclick: event => {
        if (!days.delete(day)) days.add(day);
        event.currentTarget.setAttribute('aria-pressed', String(days.has(day)));
      },
    }, label)));
  const timesPicker = choice([1, 2, 3, 4, 5, 6].map(n => [n, String(n)]), times,
    value => { times = value; });
  const showSchedule = () => {
    dayPicker.hidden = kind !== 'weekdays';
    timesPicker.hidden = kind !== 'times_per_week';
  };

  const active = allHabits.filter(item => !item.archived_on);
  const isParent = Boolean(habit) && hasParts(active, habit);
  const parent = h('select', {});
  /** The habits this can be part of depend on who does it. */
  const showParents = () => {
    const chosen = parent.value || String(habit?.parent_id ?? '');
    const self = {id: habit?.id ?? null, owner_id: owner};
    const options = active.filter(item => canBePartOf(active, self, item));
    parent.replaceChildren(...[['', t('part_of_none')], ...options.map(item => [item.id, item.name])]
      .map(([value, label]) => h('option', {value}, label)));
    parent.value = options.some(item => String(item.id) === chosen) ? chosen : '';
  };
  showParents();

  const counts = h('input', {
    type: 'checkbox', checked: goal.kind === 'count', onchange: () => showCount(),
  });
  const target = h('input', {
    type: 'number', inputmode: 'numeric', min: 1, max: 10000, value: goal.kind === 'count' ? goal.target : 8,
  });
  const unit = h('input', {
    value: goal.unit ?? '', maxlength: 30, autocomplete: 'off', placeholder: t('unit_example'),
  });
  const countFields = h('div', {class: 'side'}, field(t('target'), target), field(t('unit'), unit));
  const showCount = () => {
    countFields.hidden = !counts.checked;
    target.required = counts.checked;
    target.disabled = !counts.checked; // Hidden fields must not block saving.
  };
  showSchedule();
  showCount();

  const values = () => ({
    name: name.value,
    icon: icon.value.trim(),
    time_of_day: time,
    cue: cue.value,
    small_step: smallStep.value,
    topic: topic.value || null,
    parent_id: parent.value ? Number(parent.value) : null,
    schedule: {kind, ...kind === 'weekdays' && {days: [...days].sort()}, ...kind === 'times_per_week' && {times}},
    goal: counts.checked
      ? {kind: 'count', target: Number(target.value), unit: unit.value.trim()} : {kind: 'checkbox'},
  });
  const original = JSON.stringify([values(), owner]);
  app.guard(() => JSON.stringify([values(), owner]) !== original);
  const ownerName = board.people.find(p => p.id === habit?.owner_id)?.name ?? t('everyone');

  return [
    h('h1', {}, habit ? t('edit_habit') : t('add_habit')),
    habit ? null : h('p', {class: 'muted'}, t('choose_own')),
    form(async () => {
      if (kind === 'weekdays' && !days.size) throw new Problem(t('need_day'));
      if (habit) await api.updateHabit(habit.id, values());
      else await api.addHabit({...values(), owner_id: owner});
      app.notify(t('saved', {name: name.value}));
      app.close('habits');
    },
    field(t('name'), name),
    habit ? group(t('for_whom'), h('p', {}, ownerName), h('small', {}, t('owner_fixed')))
      : group(t('for_whom'), choice([[null, t('everyone')], ...board.people.map(p => [p.id, p.name])], owner,
        value => { owner = value; showParents(); }), h('small', {}, t('shared_hint'))),
    isParent ? null : field(t('part_of'), parent, t('part_of_hint')),
    group(t('how_often'), choice([
      ['daily', t('every_day')], ['weekdays', t('certain_days')], ['times_per_week', t('times_a_week')],
    ], kind, value => { kind = value; showSchedule(); }), dayPicker, timesPicker),
    group(t('when'), choice(TIMES.map(part => [part, t(`time_${part}`)]), time,
      value => { time = value; }), h('small', {}, t('when_hint'))),
    field(t('cue'), cue, t('cue_hint')),
    field(t('small_step'), smallStep, t('small_step_hint')),
    field(t('study_label'), topic, t('study_hint')),
    finding,
    isParent ? null : h('label', {class: 'check-field'}, counts, t('counts')),
    countFields,
    group(t('icon'), h('div', {class: 'icons'}, ...icons), field(t('other_icon'), icon)),
    habit ? h('p', {class: 'muted'}, t('change_from_today')) : null,
    h('div', {class: 'actions stays'},
      h('button', {type: 'button', class: 'secondary', onclick: () => app.close('habits')}, t('cancel')),
      submit(t('save')))),
    habit && !habit.archived_on ? h('div', {class: 'actions'}, h('button', {
      class: 'secondary danger',
      onclick: () => takeOff(app, habit, active),
    }, t('archive_habit')), h('small', {class: 'muted'}, isParent ? t('archive_parent_hint') : t('archive_hint'),
      app.isLoggedIn() ? null : ` ${t('needs_password')}`)) : null,
  ];
}
