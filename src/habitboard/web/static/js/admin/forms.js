/** Form pieces shared by the admin pages. */
import {h} from '../dom.js';
import {draggable} from '../drag.js';
import {formatDay, t} from '../i18n.js';

export const COLORS = [
  '#0f766e', '#b4451f', '#6d3fb0', '#1d63b8', '#a8326e', '#4d7c0f', '#92600a', '#475569',
];

export function field(label, input, hint) {
  return h('label', {class: 'field'}, h('span', {}, label), input, hint ? h('small', {}, hint) : null);
}

export function group(label, ...children) {
  return h('fieldset', {class: 'field'}, h('legend', {}, label), ...children);
}

export function select(options, selected, props = {}) {
  return h('select', props, ...options.map(([value, label]) => h('option', {
    value, selected: String(value) === String(selected),
  }, label)));
}

/** Buttons of which one is chosen. Calls `onChange` with its value. */
export function choice(options, selected, onChange, className = 'chips') {
  const buttons = options.map(([value, label]) => h('button', {
    type: 'button', class: 'chip', 'aria-pressed': String(value === selected),
    onclick: event => {
      for (const button of buttons) {
        button.setAttribute('aria-pressed', String(button === event.currentTarget));
      }
      onChange(value);
    },
  }, label));
  return h('div', {class: className}, ...buttons);
}

/** Weekday names, where Monday is 0, starting from the household's first day of the week. */
export function weekdays(weekStart, style) {
  return Array.from({length: 7}, (_, n) => (weekStart + n) % 7)
    .map(day => [day, formatDay(`2024-01-0${day + 1}`, {weekday: style})]);
}

export function submit(label) {
  return h('button', {class: 'primary'}, label);
}

/** A form that shows why saving failed, and cannot be sent twice at once. */
export function form(onSubmit, ...children) {
  const error = h('p', {class: 'error', role: 'alert'});
  return h('form', {
    onsubmit: async event => {
      event.preventDefault();
      const button = event.currentTarget.querySelector('.primary');
      if (button.disabled) return;
      button.disabled = true;
      error.textContent = '';
      try {
        await onSubmit(event.currentTarget);
      } catch (problem) {
        error.textContent = problemText(problem);
      }
      button.disabled = false;
    },
  }, ...children, error);
}

export class Problem extends Error {}

export function problemText(problem) {
  if (problem instanceof Problem) return problem.message;
  const texts = {
    wrong_password: t('wrong_password'),
    too_many_attempts: t('too_many_attempts'),
    login_required: t('login_again'),
    bad_export: t('bad_export'),
  };
  return texts[problem.code] ?? t('error_save');
}

let movedByKey = null;

/**
 * A list whose items can be opened, and dragged by a handle or moved with the arrow keys. Items with a
 * parent_id belong to another one. `onMove` gets the new order, and what moved into or out of another.
 */
export function sortable(items, {open, content, name, onMove, canNest = () => false, label}) {
  const ids = items.map(item => item.id);
  const parentOf = item => item.parent_id ?? null;
  const groupOf = item => ids.filter((id, n) => id === item.id || parentOf(items[n]) === item.id);

  /** Up and down stay among the same subtasks. Right makes a subtask of the habit above, and left undoes it. */
  const change = (item, key) => {
    const parent = parentOf(item);
    const siblings = items.filter(other => parentOf(other) === parent);
    const place = siblings.indexOf(item);
    const above = siblings[place - 1];
    const below = siblings[place + 1];
    const swap = (first, second) => {
      const [upper, lower] = [groupOf(first), groupOf(second)];
      const start = ids.indexOf(first.id);
      return [...ids.slice(0, start), ...lower, ...upper, ...ids.slice(start + upper.length + lower.length)];
    };
    if (key === 'ArrowUp' && above) return {ids: swap(above, item), move: null};
    if (key === 'ArrowDown' && below) return {ids: swap(item, below), move: null};
    if (key === 'ArrowRight' && parent === null && above && canNest(item.id, above.id)) {
      return {ids, move: {habit_id: item.id, parent_id: above.id}};
    }
    if (key === 'ArrowLeft' && parent !== null) {
      const rest = ids.filter(id => id !== item.id);
      const end = rest.findLastIndex(id => id === parent || parentOf(items[ids.indexOf(id)]) === parent);
      return {ids: rest.toSpliced(end + 1, 0, item.id), move: {habit_id: item.id, parent_id: null}};
    }
    return null;
  };

  const handle = item => {
    const button = h('button', {
      class: 'move', 'aria-label': t('move', {name: name(item)}),
      onkeydown: event => {
        const found = change(item, event.key);
        if (!found) return;
        event.preventDefault();
        movedByKey = item.id;
        onMove(found);
      },
    }, '≡');
    if (movedByKey === item.id) {
      movedByKey = null;
      requestAnimationFrame(() => button.focus());
    }
    return button;
  };
  return draggable(h('ul', {class: 'list'}, ...items.map(item => h('li', {
    class: 'item', 'data-item': item.id, 'data-parent': ids.includes(item.parent_id) && item.parent_id,
  },
  h('button', {class: 'item-main', onclick: () => open(item)}, ...content(item)),
  items.length > 1 ? handle(item) : null))), {
    handle: '.move', canNest, label,
    onEnd: found => { if (found) onMove(found); },
  });
}

const MIN_PASSWORD = 8;

/** Two fields for choosing a password, and a function that checks and reads them. */
export function newPassword() {
  const input = () => h('input', {
    type: 'password', autocomplete: 'new-password', required: true, minlength: MIN_PASSWORD, maxlength: 200,
  });
  const [first, second] = [input(), input()];
  return {
    fields: [
      field(t('password'), first, t('password_hint', {count: MIN_PASSWORD})),
      field(t('password_again'), second),
    ],
    value: () => {
      // The browser does not check this for text from the keyboard on the screen.
      if (first.value.length < MIN_PASSWORD) throw new Problem(t('password_hint', {count: MIN_PASSWORD}));
      if (first.value !== second.value) throw new Problem(t('passwords_differ'));
      return first.value;
    },
  };
}
