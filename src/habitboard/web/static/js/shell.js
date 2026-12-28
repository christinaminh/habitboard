/**
 * Talks to a home screen that shows the board in a frame, as docs/display-contract.md describes.
 * That page then decides about night, themes and the backlight. Without one, nothing here happens.
 */
import {isEmbedded, isFramed} from './place.js';

const PROTOCOL = 'home-display';
const VERSION = 1;
const APP_ID = 'habits';
const THEME_FILE = '/shared/theme.css';
const MEMORY = 'habitboard-shell'; // So that a reload at night does not light up the room
const THEMES = ['light', 'dark', 'night'];
const RETRY_MS = 2000;
const CHECK_MS = 1000;
const ACTIVITY_MS = 1000;

const root = document.documentElement;
const state = {isEmbedded, theme: null, night: false, visible: true, screenId: null, keyboard: null};
const listeners = [];
let isAnswered = false;
let isBusy = () => false;
let wasBusy = null;
let badge = null;
let lastActivity = -Infinity;

/** What the home screen said. The board follows its own settings unless isEmbedded is true. */
export const shell = state;

/** Call a function after each change. */
export const onShell = listener => listeners.push(listener);

function send(type, payload = {}) {
  if (isFramed) parent.postMessage({protocol: PROTOCOL, version: VERSION, type, payload}, location.origin);
}

const setTheme = value => { if (THEMES.includes(value)) state.theme = value; };

const messages = {
  'shell:init'({screenId, theme, nightMode, keyboard}) {
    isAnswered = true;
    if (typeof screenId === 'string' && screenId) state.screenId = screenId;
    setTheme(theme);
    if (nightMode !== undefined) state.night = isActive(nightMode);
    if (typeof keyboard === 'boolean') state.keyboard = keyboard;
    if (wasBusy !== null) send('app:busy', {busy: wasBusy});
    if (badge) send('app:badge', badge);
  },
  'shell:theme'({theme}) { setTheme(theme); },
  'shell:night'({active}) { state.night = active === true; },
  'shell:visibility'({visible}) { state.visible = visible !== false; },
};

const isActive = value => typeof value === 'object' ? value?.active === true : value === true;

function show() {
  if (!state.isEmbedded) return;
  // Either way of saying that it is night is enough, so a room never lights up by mistake.
  const isNight = state.night || state.theme === 'night';
  if (isNight || state.theme) root.dataset.homeTheme = isNight ? 'night' : state.theme;
  root.dataset.night = isNight ? 'shell' : '';
  root.toggleAttribute('data-away', !state.visible);
  sessionStorage.setItem(MEMORY, JSON.stringify({theme: state.theme, night: state.night}));
  if (!document.getElementById('home-theme')) {
    const link = Object.assign(document.createElement('link'), {
      id: 'home-theme', rel: 'stylesheet', href: THEME_FILE,
    });
    document.head.append(link);
  }
}

function receive({origin, source, data}) {
  if (origin !== location.origin || source !== parent) return;
  if (data?.protocol !== PROTOCOL || data.version !== VERSION) return;
  if (!Object.hasOwn(messages, data.type)) return;
  messages[data.type](data.payload ?? {});
  if (data.type === 'shell:init') state.isEmbedded = true;
  show();
  for (const listener of listeners) listener();
}

function checkBusy() {
  const busy = Boolean(isBusy());
  if (busy !== wasBusy) send('app:busy', {busy});
  wasBusy = busy;
}

function introduce() {
  send('app:ready', {id: APP_ID, version: root.dataset.version});
  // A home screen that is still starting may have missed it.
  setTimeout(() => { if (isEmbedded && !isAnswered) introduce(); }, RETRY_MS);
}

/** Start talking. `busy` says whether someone is in the middle of something. */
export function connectShell(busy) {
  if (!isFramed) return;
  isBusy = busy;
  introduce();
  checkBusy();
  setInterval(checkBusy, CHECK_MS);
  for (const event of ['pointerdown', 'keydown', 'wheel']) {
    addEventListener(event, () => {
      if (performance.now() - lastActivity < ACTIVITY_MS) return;
      lastActivity = performance.now();
      send('app:activity'); // The home screen cannot see touches inside a frame.
    }, {capture: true, passive: true});
  }
}

export function sendBadge(count, label) {
  if (badge?.count === count) return;
  badge = count ? {count, label} : {count};
  send('app:badge', badge);
}

/** Whether someone is typing or has a question open. */
export const isTyping = () => document.querySelector('dialog[open]') !== null
  || document.activeElement?.matches('input:not([type="checkbox"], [type="color"], [type="file"]), select, textarea');

if (isFramed) addEventListener('message', receive);
if (isEmbedded) {
  Object.assign(state, JSON.parse(sessionStorage.getItem(MEMORY)));
  show();
}
