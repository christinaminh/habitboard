/** Household details and the admin password. */
import {BASE} from '../place.js';
import * as api from '../api.js';
import {h} from '../dom.js';
import {formatMoment, t} from '../i18n.js';
import {field, form, newPassword, submit} from './forms.js';
import {householdFields} from './household.js';

export async function render(app, argument, board) {
  const household = householdFields(board.household);
  const current = h('input', {type: 'password', autocomplete: 'current-password', required: true, maxlength: 200});
  const password = newPassword();
  const backups = await api.backups();
  return [
    h('h1', {}, t('page_settings')),
    form(async () => {
      await api.saveHousehold(household.values());
      app.notify(t('settings_saved'));
      app.go('settings');
    }, ...household.fields, h('div', {class: 'actions'}, submit(t('save')))),
    h('h2', {}, t('your_data')),
    ...backups ? [backupStatus(app, backups, board.household.time_zone)] : [],
    ...yourData(app),
    h('h2', {}, t('change_password')),
    form(async () => {
      const next = await api.changePassword({current: current.value, new: password.value()});
      app.notify(t('password_changed'));
      await app.signedIn(next);
    },
    field(t('current_password'), current), ...password.fields,
    h('p', {class: 'muted'}, t('change_password_hint')),
    h('div', {class: 'actions'}, submit(t('change_password')))),
    h('div', {class: 'actions'}, h('button', {
      class: 'secondary',
      onclick: async () => {
        await api.logout().catch(() => {});
        await app.signedIn(await api.session());
      },
    }, t('log_out'))),
  ];
}

function backupStatus(app, backups, timeZone) {
  const box = h('div');
  const show = ({last_at: last, count, keep, folder, copies_elsewhere: elsewhere, problem}) => {
    const button = h('button', {
      class: 'secondary',
      onclick: async () => {
        button.disabled = true;
        try {
          const now = await api.backUp();
          show(now);
          if (!now.problem) app.notify(t('backed_up'));
        } catch {
          button.disabled = false;
          app.notify(t('error_save'));
        }
      },
    }, t('back_up_now'));
    box.replaceChildren(
      problem ? h('p', {class: 'error', role: 'alert'}, t('backup_problem', {problem})) : '',
      h('p', {}, last ? t('last_backup', {when: formatMoment(new Date(last), timeZone)}) : t('no_backup')),
      h('p', {class: 'muted'}, t('backup_hint', {keep, count}), ' ',
        elsewhere ? t('backup_copied') : t('backup_not_copied')),
      h('p', {class: 'address'}, folder),
      h('div', {class: 'actions'}, button));
  };
  show(backups);
  return box;
}

function yourData(app) {
  const file = h('input', {type: 'file', accept: '.json,application/json', onchange: () => choose()});
  const ask = h('div');
  async function choose() {
    ask.replaceChildren();
    const chosen = file.files[0];
    if (!chosen) return;
    let content;
    try {
      content = JSON.parse(await chosen.text());
      if (content.format !== 'habitboard') throw new Error('another format');
    } catch {
      ask.replaceChildren(h('p', {class: 'error', role: 'alert'}, t('bad_export')));
      return;
    }
    ask.replaceChildren(form(async () => {
      await api.importAll(chosen);
      app.notify(t('imported'));
      app.go('people');
    },
    h('p', {}, t('import_question', {
      name: content.household?.name, people: content.people?.length, habits: content.habits?.length,
    })),
    h('p', {class: 'muted'}, t('import_copy')),
    h('div', {class: 'actions'}, submit(t('replace_everything')))));
  }
  return [
    h('p', {class: 'muted'}, t('export_hint')),
    h('a', {class: 'secondary button', href: `${BASE}/api/v1/admin/export`, download: ''}, t('export')),
    field(t('import'), file, t('import_hint')), ask,
  ];
}
