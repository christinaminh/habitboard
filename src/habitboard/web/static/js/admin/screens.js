/** Change or remove the screens around the house. New ones are added on the device itself. */
import {boardAddress} from '../place.js';
import * as api from '../api.js';
import {h} from '../dom.js';
import {t} from '../i18n.js';
import {choice, field, form, group, select, submit} from './forms.js';

const IDLE_CHOICES = [15, 30, 60, 120, 300, 600];

export async function render(app, argument, board) {
  const screen = argument && board.screens.find(item => item.id === Number(argument));
  return screen ? editor(app, screen, board) : list(app, board);
}

const viewName = (screen, board) =>
  board.people.find(person => person.id === screen.default_person_id)?.name ?? t('everyone');

function list(app, board) {
  return [
    h('h1', {}, t('page_screens')),
    h('p', {class: 'muted'}, t('screens_hint')),
    board.screens.length ? h('ul', {class: 'list'}, ...board.screens.map(screen => h('li', {class: 'item'},
      h('button', {class: 'item-main', onclick: () => app.go(`screens/${screen.id}`)},
        h('span', {}, h('strong', {}, screen.name),
          h('small', {}, t('screen_shows', {view: viewName(screen, board)}))))))) : null,
  ];
}

function idleText(seconds) {
  return seconds < 60 ? t('seconds', {count: seconds}) : t('minutes', {count: Math.round(seconds / 60)});
}

function editor(app, screen, board) {
  const {night} = screen; // Null if something else looks after the displays
  let mode = night?.mode;
  const time = value => h('input', {type: 'time', required: true, value: value.slice(0, 5)});
  const starts = time(night?.starts_at ?? '');
  const ends = time(night?.ends_at ?? '');
  const hours = h('div', {hidden: mode === 'on'},
    field(t('night_from'), starts), field(t('night_until'), ends), h('p', {class: 'muted'}, t('night_hint')));
  let personId = screen.default_person_id;
  const name = h('input', {value: screen.name, maxlength: 40, required: true, autocomplete: 'off'});
  const times = [...new Set([...IDLE_CHOICES, screen.idle_seconds])].sort((a, b) => a - b);
  const idle = select(times.map(seconds => [seconds, idleText(seconds)]), screen.idle_seconds);
  return [
    h('h1', {}, t('edit_screen')),
    form(async () => {
      await api.updateScreen(screen.id, {
        name: name.value, default_person_id: personId, idle_seconds: Number(idle.value),
        ...night && {night: {mode, starts_at: starts.value, ends_at: ends.value}},
      });
      app.notify(t('saved', {name: name.value}));
      app.go('screens');
    },
    field(t('name'), name),
    group(t('shows'), choice([[null, t('everyone')], ...board.people.map(p => [p.id, p.name])], personId,
      value => { personId = value; })),
    field(t('idle'), idle, t('idle_hint')),
    night && group(t('night'), choice([['on', t('night_on')], ['dim', t('night_dim')], ['off', t('night_off')]], mode,
      value => { mode = value; hours.hidden = value === 'on'; })),
    night && hours,
    h('p', {class: 'muted'}, t('screen_address'), ' ',
      h('span', {class: 'address'}, `${location.origin}${boardAddress(screen.slug)}`)),
    h('div', {class: 'actions'},
      h('button', {type: 'button', class: 'secondary', onclick: () => app.go('screens')}, t('cancel')),
      submit(t('save')))),
    h('div', {class: 'actions'}, h('button', {
      class: 'secondary danger',
      onclick: async () => {
        try {
          await api.removeScreen(screen.id);
          app.notify(t('removed_name', {name: screen.name}));
          app.go('screens');
        } catch {
          app.notify(t('error_save'));
        }
      },
    }, t('remove_screen'))),
    h('p', {class: 'muted'}, t('remove_screen_hint')),
  ];
}
