/** First-run setup: the household, its people, and the admin password. */
import * as api from '../api.js';
import {h} from '../dom.js';
import {t} from '../i18n.js';
import {COLORS, field, form, Problem, submit} from './forms.js';
import {householdFields} from './household.js';

const MIN_PASSWORD = 8;

export function setup(app) {
  const box = h('div');
  const household = householdFields();
  const people = ['', ''];
  const show = step => {
    box.replaceChildren(h('p', {class: 'steps'}, t('step', {step: step + 1, steps: 3})),
      ...steps[step]().filter(Boolean));
    scrollTo(0, 0);
  };
  const back = step => h('button', {
    type: 'button', class: 'secondary', onclick: () => show(step),
  }, t('back'));

  const householdStep = () => [
    h('h1', {}, t('setup_household')),
    form(() => show(1), ...household.fields, h('div', {class: 'actions'}, submit(t('next')))),
  ];

  const peopleStep = () => {
    const rows = h('div');
    const draw = () => rows.replaceChildren(...people.map((name, index) => h('div', {class: 'person-row'},
      h('span', {class: 'avatar', style: {'--person': COLORS[index % COLORS.length]}, 'aria-hidden': 'true'},
        [...name][0]?.toUpperCase() ?? ''),
      h('input', {
        value: name, maxlength: 40, autocomplete: 'off', 'aria-label': t('person_name', {number: index + 1}),
        placeholder: t('name'),
        oninput: event => {
          people[index] = event.target.value;
          event.target.previousSibling.textContent = [...people[index]][0]?.toUpperCase() ?? '';
        },
      }))));
    draw();
    return [
      h('h1', {}, t('setup_people')), h('p', {class: 'muted'}, t('setup_people_hint')),
      form(() => {
        if (!people.some(name => name.trim())) throw new Problem(t('need_person'));
        show(2);
      }, rows,
      h('button', {type: 'button', class: 'secondary', onclick: () => { people.push(''); draw(); }},
        t('add_person')),
      h('div', {class: 'actions'}, back(0), submit(t('next')))),
    ];
  };

  const passwordStep = () => {
    const input = () => h('input', {
      type: 'password', autocomplete: 'new-password', required: true, minlength: MIN_PASSWORD, maxlength: 200,
    });
    const [first, second] = [input(), input()];
    return [
      h('h1', {}, t('setup_password')), h('p', {class: 'muted'}, t('setup_password_hint')),
      form(async () => {
        if (first.value !== second.value) throw new Problem(t('passwords_differ'));
        const next = await api.setUp({
          household: household.values(),
          password: first.value,
          people: people.map((name, index) => ({name: name.trim(), color: COLORS[index % COLORS.length]}))
            .filter(person => person.name),
        });
        location.hash = 'habits';
        await app.signedIn(next);
      },
      field(t('password'), first, t('password_hint', {count: MIN_PASSWORD})),
      field(t('password_again'), second),
      h('div', {class: 'actions'}, back(1), submit(t('finish')))),
    ];
  };

  const steps = [householdStep, peopleStep, passwordStep];
  show(0);
  return [box];
}
