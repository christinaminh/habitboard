/** Household details and the admin password. */
import * as api from '../api.js';
import {h} from '../dom.js';
import {t} from '../i18n.js';
import {field, form, newPassword, submit} from './forms.js';
import {householdFields} from './household.js';

export async function render(app, argument, board) {
  const household = householdFields(board.household);
  const current = h('input', {type: 'password', autocomplete: 'current-password', required: true, maxlength: 200});
  const password = newPassword();
  return [
    h('h1', {}, t('page_settings')),
    form(async () => {
      await api.saveHousehold(household.values());
      app.notify(t('settings_saved'));
      app.go('settings');
    }, ...household.fields, h('div', {class: 'actions'}, submit(t('save')))),
    h('h2', {}, t('your_data')),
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
    h('a', {class: 'secondary button', href: '/api/v1/admin/export', download: ''}, t('export')),
    field(t('import'), file, t('import_hint')), ask,
  ];
}
