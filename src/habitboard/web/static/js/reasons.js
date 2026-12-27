/** Lets a person say why their habits matter to them. Only asked for after a few misses. */
import * as api from './api.js';
import {h} from './dom.js';
import {t} from './i18n.js';

export function askReasons(person, own, toast) {
  const isShown = own.some(({habit}) => habit.owner_id !== null);
  const rows = own.map(({habit, progress}) => ({
    habit, saved: progress.why,
    input: h('input', {value: progress.why, maxlength: 80, autocomplete: 'off'}),
  }));
  const save = async event => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('.primary');
    button.disabled = true;
    try {
      for (const row of rows) {
        const why = row.input.value.trim();
        if (why === row.saved) continue;
        await api.setReason(row.habit.id, person.id, why);
        row.saved = why;
      }
      dialog.close();
      toast(t('reasons_saved'));
    } catch {
      button.disabled = false; // What was typed stays, to try again.
      toast(t('error_save'));
    }
  };
  const dialog = h('dialog', {class: 'reasons', 'aria-label': t('reasons_title'), onclose: () => dialog.remove()},
    h('form', {onsubmit: save},
      h('h3', {}, t('reasons_title')),
      h('p', {class: 'muted'}, isShown ? t('reasons_hint_own') : t('reasons_hint')),
      ...rows.map(({habit, input}) => h('label', {}, h('span', {}, `${habit.icon} ${habit.name}`.trim()), input)),
      h('div', {class: 'chips'},
        h('button', {type: 'button', class: 'chip', onclick: () => dialog.close()}, t('cancel')),
        h('button', {class: 'primary'}, t('save')))));
  document.body.append(dialog);
  dialog.showModal();
}
