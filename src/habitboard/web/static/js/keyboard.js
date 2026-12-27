/**
 * A keyboard for wall screens that have none. Kiosks turn it on by opening the board with
 * ?keyboard=on, which this device remembers. Phones and tablets have their own.
 */
import {h} from './dom.js';
import {t} from './i18n.js';

const KEY = 'habitboard-keyboard';
const REPEAT_AFTER_MS = 450;
const REPEAT_MS = 80;
const HIDE_MS = 250; // Hiding moves the page, which must not happen in the middle of a tap.
const TYPED = 'input:is([type="password"], [type="text"], [type="number"], :not([type])), textarea';
const PAGES = {
  letters: ['qwertyuiop', 'asdfghjkl', 'zxcvbnm'],
  symbols: ['1234567890', '@#$%&*-+()', '!?"\':;/,_='],
  accents: ['àáâäãåæçèé', 'êëìíîïñòóô', 'öõøœßùúûüÿ'],
};

const box = h('div', {id: 'keyboard', role: 'group', hidden: true});
let field = null;
let page = 'letters';
let shift = false;
let changed = false;
let isPassword = false;
let repeat;
let hiding;

const fields = () => [...(field.closest('form')?.querySelectorAll(TYPED) ?? [])]
  .filter(item => item.offsetParent);

/** Put text at the cursor, or delete what is before it when there is no text. */
function edit(text) {
  const {selectionStart: start, selectionEnd: end, value, maxLength} = field;
  if (start === null) { // A number has no cursor.
    field.value = text ? value + text : value.slice(0, -1);
  } else if (text) {
    if (maxLength >= 0 && value.length - (end - start) + text.length > maxLength) return;
    field.setRangeText(text, start, end, 'end');
  } else {
    const before = start === end ? [...value.slice(0, start)].at(-1)?.length ?? 0 : 0;
    field.setRangeText('', start - before, end, 'end');
  }
  changed = true;
  field.dispatchEvent(new InputEvent('input', {bubbles: true}));
}

const wantsCapital = () => !isPassword && field.type !== 'number' && field.value === '';

function type(text) {
  edit(text);
  if (shift !== wantsCapital()) {
    shift = wantsCapital();
    draw();
  }
}

/** Buttons act on touch, and keep the focus where the text goes. */
function key(label, action, {name, wide = 1, repeats = false, pressed} = {}) {
  return h('button', {
    type: 'button', tabindex: -1, 'aria-label': name, 'aria-pressed': pressed, style: {'--wide': wide},
    onpointerdown: event => {
      event.preventDefault();
      clearInterval(repeat);
      action();
      if (repeats) {
        repeat = setTimeout(() => { repeat = setInterval(action, REPEAT_MS); }, REPEAT_AFTER_MS);
      }
    },
  }, label);
}

const turnTo = next => () => { page = next; draw(); };

function draw() {
  const rows = PAGES[page].map(row => [...row].map(letter => {
    const text = shift && letter !== 'ß' ? letter.toUpperCase() : letter;
    return key(text, () => type(text));
  }));
  if (page !== 'symbols') {
    rows[2].unshift(key('⇧', () => { shift = !shift; draw(); }, {name: t('key_shift'), wide: 1.5, pressed: String(shift)}));
  }
  rows[2].push(key('⌫', () => type(''), {name: t('key_delete'), wide: 1.5, repeats: true}));
  const next = fields()[fields().indexOf(field) + 1];
  rows.push([
    page === 'symbols' ? key('abc', turnTo('letters'), {wide: 1.5}) : key('123', turnTo('symbols'), {wide: 1.5}),
    page === 'accents' ? key('abc', turnTo('letters'), {wide: 1.5}) : key('áü', turnTo('accents'), {wide: 1.5}),
    isPassword ? key(field.type === 'password' ? t('key_show') : t('key_hide'), () => {
      field.type = field.type === 'password' ? 'text' : 'password';
      draw();
    }, {wide: 1.5}) : null,
    key(t('key_space'), () => type(' '), {wide: 3}),
    key('.', () => type('.')),
    key(next ? t('next') : t('key_done'), () => (next ?? field)[next ? 'focus' : 'blur'](), {wide: 2}),
  ].filter(Boolean));
  box.replaceChildren(...rows.map(row => h('div', {}, ...row)));
}

function open(target) {
  if (field) leave();
  clearTimeout(hiding);
  field = target;
  field.inputMode = 'none';
  field.spellcheck = false;
  isPassword = field.type === 'password';
  page = field.type === 'number' ? 'symbols' : 'letters';
  shift = wantsCapital();
  // The rest of the page cannot be touched while a dialog is open.
  (field.closest('dialog') ?? document.body).append(box);
  box.hidden = false;
  draw();
  document.documentElement.style.setProperty('--keyboard', `${box.offsetHeight}px`);
  document.documentElement.dataset.typing = '';
  field.scrollIntoView({block: 'center'});
  removed.observe(document.body, {childList: true, subtree: true});
}

function leave() {
  const old = field;
  field = null;
  clearInterval(repeat);
  removed.disconnect();
  clearTimeout(hiding);
  hiding = setTimeout(() => {
    box.hidden = true;
    delete document.documentElement.dataset.typing;
  }, HIDE_MS);
  if (isPassword) old.type = 'password';
  if (changed) old.dispatchEvent(new Event('change', {bubbles: true}));
  changed = false;
}

const removed = new MutationObserver(() => { if (field && !field.isConnected) leave(); });

const asked = new URLSearchParams(location.search).get('keyboard');
if (asked) {
  localStorage.setItem(KEY, asked);
  history.replaceState(null, '', location.pathname + location.hash);
}
if (localStorage.getItem(KEY) === 'on') {
  addEventListener('focusin', event => { if (event.target.matches(TYPED)) open(event.target); });
  addEventListener('focusout', event => { if (event.target === field) leave(); });
  for (const end of ['pointerup', 'pointercancel']) addEventListener(end, () => clearInterval(repeat));
  // The small clock button is hard to hit with a finger.
  addEventListener('click', event => {
    if (event.target.matches('input[type="time"]')) event.target.showPicker();
  });
}
