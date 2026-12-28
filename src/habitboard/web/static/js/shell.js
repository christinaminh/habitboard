/**
 * Talks to a home screen that shows the board in a frame, as docs/display-contract.md describes.
 * That page then decides about night, themes and the backlight. Without one, this only notices
 * whether the page can be seen.
 */
import {isEmbedded, rememberTheme, slugInAddress, themeInAddress} from './place.js';

const PROTOCOL = 'home-display';
const VERSION = 1;
const APP_ID = 'habits';
const THEME_FILE = '/shared/theme.css';
const THEMES = ['light', 'dark', 'night'];
const EAGER_MS = 1000; // How often to say that the board is ready, for the first minute
const PATIENT_MS = 30_000; // And after that
const EAGER_TIMES = 60;
const CHECK_MS = 1000;
const ACTIVITY_MS = 10_000;

const root = document.documentElement;
const state = {isEmbedded, visible: !document.hidden, screenId: slugInAddress};
const listeners = [];
let isShown = true; // What the home screen says. A browser does not notice that a frame is hidden.
let isAnswered = false;
let isBusy = () => false;
let wasBusy = null;
let badge = null;
let lastActivity = -Infinity;

/** Whether a home screen is in charge, which screen this is, and whether anyone can see the page. */
export const shell = state;

/** Call a function after each change. */
export const onShell = listener => listeners.push(listener);

/** Do something once the page can be seen, which may be now. */
export function whenVisible(action) {
  if (state.visible) action();
  else waiting.add(action);
}
const waiting = new Set();

function send(type, payload = {}) {
  if (isEmbedded) parent.postMessage({protocol: PROTOCOL, version: VERSION, type, payload}, location.origin);
}

function setTheme(theme) {
  if (!THEMES.includes(theme)) return;
  root.dataset.homeTheme = theme;
  rememberTheme(theme);
}

const messages = {
  'shell:init'({screenId, theme, visible}) {
    isAnswered = true;
    if (typeof screenId === 'string' && screenId) state.screenId = screenId;
    setTheme(theme);
    if (typeof visible === 'boolean') isShown = visible;
    wasBusy = null; // It forgot this when the board said that it was ready.
    checkBusy();
    if (badge) send('app:badge', badge);
  },
  'shell:theme'({theme}) { setTheme(theme); },
  'shell:visibility'({visible}) { if (typeof visible === 'boolean') isShown = visible; },
};

function changed() {
  state.visible = isShown && !document.hidden;
  root.toggleAttribute('data-away', !state.visible);
  for (const listener of listeners) listener();
  if (!state.visible) return;
  const actions = [...waiting];
  waiting.clear();
  for (const action of actions) action();
}

function receive({origin, source, data}) {
  if (origin !== location.origin || source !== parent) return;
  if (data?.protocol !== PROTOCOL || data.version !== VERSION) return;
  if (!Object.hasOwn(messages, data.type)) return;
  messages[data.type](data.payload ?? {});
  changed();
}

function checkBusy() {
  if (!isAnswered) return;
  const busy = Boolean(isBusy());
  if (busy !== wasBusy) send('app:busy', {busy});
  wasBusy = busy;
}

/** Say that the board is ready until the home screen answers, because it may still be starting. */
function introduce(times = 1) {
  if (isAnswered) return;
  send('app:ready', {id: APP_ID, version: root.dataset.version});
  setTimeout(introduce, times < EAGER_TIMES ? EAGER_MS : PATIENT_MS, times + 1);
}

/** Start talking. `busy` says whether someone is in the middle of something. */
export function connectShell(busy) {
  if (!isEmbedded) return;
  isBusy = busy;
  introduce();
  setInterval(checkBusy, CHECK_MS);
  for (const event of ['pointerdown', 'touchmove', 'wheel', 'keydown']) {
    addEventListener(event, ({isTrusted}) => {
      if (!isTrusted || performance.now() - lastActivity < ACTIVITY_MS) return;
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

document.addEventListener('visibilitychange', changed);
if (isEmbedded) {
  addEventListener('message', receive);
  setTheme(themeInAddress);
  // The server adds this if the address says that the page is embedded.
  if (!document.getElementById('home-theme')) {
    document.head.append(Object.assign(document.createElement('link'), {
      id: 'home-theme', rel: 'stylesheet', href: THEME_FILE,
    }));
  }
}
