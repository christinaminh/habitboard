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
