/**
 * A keyboard for wall screens that have none. Kiosks turn it on by opening the board with
 * ?keyboard=on, which this device remembers. Phones and tablets have their own.
 */
import {h} from './dom.js';
import {emojiGroups} from './emojis.js';
import {t} from './i18n.js';
import {onShell, shell} from './shell.js';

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

const box = h('div', {
  id: 'keyboard', role: 'group', hidden: true,
  onpointerdown: event => event.preventDefault(), // Missing a key keeps the focus where the text goes.
});
let field = null;
let page = 'letters';
let emojiGroup = 0;
let shift = false;
let changed = false;
let isPassword = false;
let repeat;
let hiding;

const fields = () => [...(field.closest('form')?.querySelectorAll(TYPED) ?? [])]
  .filter(item => item.offsetParent);

const characters = new Intl.Segmenter();

/** Put text at the cursor, or delete what is before it when there is no text. */
function edit(text) {
  const {selectionStart: start, selectionEnd: end, value, maxLength} = field;
  if (start === null) { // A number has no cursor.
    field.value = text ? value + text : value.slice(0, -1);
  } else if (text) {
    if (maxLength >= 0 && value.length - (end - start) + text.length > maxLength) return;
    field.setRangeText(text, start, end, 'end');
  } else {
    // What looks like one character can be several, above all in emojis.
    const typed = [...characters.segment(value.slice(0, start))];
    const before = start === end ? typed.at(-1)?.segment.length ?? 0 : 0;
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

const turnTo = next => () => {
  if (page === 'emojis') shift = wantsCapital();
  page = next;
  draw();
  field.scrollIntoView({block: 'center'});
};

/** A field for an icon holds one emoji, so another one takes its place. */
function typeEmoji(emoji) {
  if (isForIcon()) field.select();
  edit(emoji);
}

const isForIcon = () => field.matches('[data-emoji]');

/** Emojis in groups. They act when the finger leaves, because the list can be scrolled. */
function drawEmojis() {
  const groups = emojiGroups();
  return [
    h('div', {}, ...groups.map(([name, [first]], index) => key(first, () => { emojiGroup = index; draw(); },
      {name, pressed: String(index === emojiGroup)}))),
    h('div', {class: 'emojis', tabindex: -1}, ...groups[emojiGroup][1].map(emoji => h('button', {
      type: 'button', tabindex: -1, onclick: () => typeEmoji(emoji),
    }, emoji))),
    h('div', {},
      key('abc', turnTo('letters'), {wide: 1.5}),
      isForIcon() ? null : key(t('key_space'), () => edit(' '), {wide: 3}),
      key('⌫', () => edit(''), {name: t('key_delete'), wide: 1.5, repeats: true}),
      doneKey()),
  ];
}

function doneKey() {
  const next = fields()[fields().indexOf(field) + 1];
  return key(next ? t('next') : t('key_done'), () => (next ?? field)[next ? 'focus' : 'blur'](), {wide: 2});
}

function draw() {
  box.replaceChildren(...page === 'emojis' ? drawEmojis() : drawLetters());
  document.documentElement.style.setProperty('--keyboard', `${box.offsetHeight}px`);
}

function drawLetters() {
  const rows = PAGES[page].map(row => [...row].map(letter => {
    const text = shift && letter !== 'ß' ? letter.toUpperCase() : letter;
    return key(text, () => type(text));
  }));
  if (page !== 'symbols') {
    rows[2].unshift(key('⇧', () => { shift = !shift; draw(); }, {name: t('key_shift'), wide: 1.5, pressed: String(shift)}));
  }
  rows[2].push(key('⌫', () => type(''), {name: t('key_delete'), wide: 1.5, repeats: true}));
  rows.push([
    page === 'symbols' ? key('abc', turnTo('letters'), {wide: 1.5}) : key('123', turnTo('symbols'), {wide: 1.5}),
    page === 'accents' ? key('abc', turnTo('letters'), {wide: 1.5}) : key('áü', turnTo('accents'), {wide: 1.5}),
    isPassword || field.type === 'number' ? null : key('😀', turnTo('emojis'), {name: t('key_emojis'), wide: 1.5}),
    isPassword ? key(field.type === 'password' ? t('key_show') : t('key_hide'), () => {
      field.type = field.type === 'password' ? 'text' : 'password';
      draw();
    }, {wide: 1.5}) : null,
    key(t('key_space'), () => type(' '), {wide: 3}),
    key('.', () => type('.')),
    doneKey(),
  ].filter(Boolean));
  return rows.map(row => h('div', {}, ...row));
}

function open(target) {
  if (field) leave();
  clearTimeout(hiding);
  field = target;
  field.inputMode = 'none';
  field.spellcheck = false;
  isPassword = field.type === 'password';
  page = isForIcon() ? 'emojis' : field.type === 'number' ? 'symbols' : 'letters';
  shift = wantsCapital();
  // The rest of the page cannot be touched while a dialog is open.
  (field.closest('dialog') ?? document.body).append(box);
  box.hidden = false;
  draw();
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

const address = new URL(location.href);
const asked = address.searchParams.get('keyboard');
if (asked) {
  localStorage.setItem(KEY, asked);
  address.searchParams.delete('keyboard');
  history.replaceState(null, '', address);
}

/** A home screen knows best whether its display has a keyboard. */
const isWanted = () => shell.keyboard ?? localStorage.getItem(KEY) === 'on';
let isReady = false;

function start() {
  if (isReady || !isWanted()) return;
  isReady = true;
  addEventListener('focusin', event => { if (isWanted() && event.target.matches(TYPED)) open(event.target); });
  addEventListener('focusout', event => { if (event.target === field) leave(); });
  for (const end of ['pointerup', 'pointercancel']) addEventListener(end, () => clearInterval(repeat));
  // The small clock button is hard to hit with a finger.
  addEventListener('click', event => {
    if (event.target.matches('input[type="time"]')) event.target.showPicker();
  });
}

start();
onShell(start);
