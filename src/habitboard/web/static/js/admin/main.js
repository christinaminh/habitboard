/** The admin page: setup on a new install, then login, then settings. Editing a habit needs no login. */
import * as api from '../api.js';
import '../keyboard.js';
import {h} from '../dom.js';
import {backoff} from '../backoff.js';
import {loadStrings, setLocale, t} from '../i18n.js';
import {cameFrom} from '../place.js';
import {connectShell, isTyping, onShell, shell, whenVisible} from '../shell.js';
import {field, form, submit} from './forms.js';
import * as habits from './habits.js';
import * as people from './people.js';
import * as screens from './screens.js';
import * as settings from './settings.js';
import {setup} from './setup.js';

const IDLE_MS = 5 * 60_000;
const NOTICE_MS = 3000;
const UNDO_MS = 6000;
const PAGES = {habits, people, screens, settings};

const main = document.getElementById('main');
const nav = document.getElementById('nav');
const notice = document.getElementById('notice');
let session;
let noticeTimer;
let shown = 0;
let hasChanges = () => false;

const from = new URLSearchParams(location.search).get('from') ?? '';
const wait = backoff();
let again;
let board = cameFrom();

/** Whether the board opened one habit to edit, rather than the settings. */
let isFromRow = Boolean(from) && /^#habits\/(\d+|new)$/.test(location.hash);

const app = {
  /** Leave an editor for its list, or for the board if that opened it. */
  close(list) {
    hasChanges = () => false;
    if (isFromRow) location.replace(`${board}#everyone`);
    else app.go(list);
  },

  go(path) {
    if (location.hash === `#${path}`) show();
    else location.hash = path;
  },

  /** Say something, with a way to undo it if there is one. */
  notify(text, undo) {
    clearTimeout(noticeTimer);
    const button = undo && h('button', {onclick: () => { notice.classList.remove('visible'); undo(); }}, t('undo'));
    notice.replaceChildren(text, ...button ? [button] : []);
    notice.classList.add('visible');
    noticeTimer = setTimeout(() => notice.classList.remove('visible'), undo ? UNDO_MS : NOTICE_MS);
  },

  isLoggedIn: () => session.logged_in,
  isFromRow: () => isFromRow,

  /** Ask before leaving a page while this says that something was changed. */
  guard(check) {
    hasChanges = check;
  },

  /** Ask for the password, say what for, and go on with that. */
  logIn(reason, then) {
    hasChanges = () => false;
    session = {...session, logged_in: false};
    nav.replaceChildren();
    main.replaceChildren(...loginPage(reason, then).filter(Boolean));
    scrollTo(0, 0);
  },

  async signedIn(next, then = show) {
    session = next;
    api.setCsrf(session.csrf_token);
    await then();
  },
};

/** Say that something did not load, and load it again after a while. */
function retry(action) {
  const go = () => { clearTimeout(again); action(); };
  main.replaceChildren(h('p', {class: 'error'}, t('error_load')),
    h('button', {class: 'secondary', onclick: go}, t('try_again')));
  clearTimeout(again);
  again = setTimeout(whenVisible, wait.next(), go);
}

async function show() {
  clearTimeout(again);
  const turn = shown += 1;
  hasChanges = () => false;
  let content;
  const isEditor = /^#habits\/\d+$/.test(location.hash);
  if (session.needs_setup) content = setup(app, board);
  else if (!session.logged_in && !isEditor) content = loginPage(location.hash === '#habits/new' && t('login_to_add'));
  else {
    const [name, argument] = location.hash.slice(1).split('/');
    const page = Object.hasOwn(PAGES, name) ? name : 'habits';
    try {
      const {body} = await api.getBoard();
      wait.reset();
      setLocale(body.household.locale);
      content = await PAGES[page].render(app, argument, body);
      if (turn !== shown) return;
      nav.replaceChildren(
        h('a', {class: 'back', 'data-to-board': '', href: board}, t('back_to_board')),
        ...!session.logged_in ? [] : Object.keys(PAGES).map(key => h('a', {
          href: `#${key}`, 'aria-current': key === page && 'page',
        }, t(`page_${key}`))));
    } catch (error) {
      if (error.code !== 'login_required') {
        if (turn === shown) retry(show);
        return;
      }
      app.logIn();
      return;
    }
  }
  if (session.needs_setup || !session.logged_in && !isEditor) nav.replaceChildren();
  main.replaceChildren(...content.filter(Boolean));
  scrollTo(0, 0);
}

function loginPage(reason, then) {
  const password = h('input', {
    type: 'password', autocomplete: 'current-password', required: true, name: 'password',
  });
  return [
    h('h1', {}, t('admin_title')),
    reason ? h('p', {}, reason) : null,
    from ? h('p', {}, t('use_a_phone'), ' ', h('span', {class: 'address'}, session.address)) : null,
    form(async () => app.signedIn(await api.login(password.value), then),
      field(t('password'), password), h('div', {class: 'actions'}, submit(t('log_in')))),
    h('p', {class: 'muted'}, t('forgot_password')),
    h('p', {}, h('a', {class: 'to-board', 'data-to-board': '', href: board}, t('back_to_board'))),
  ];
}

/** On a wall screen, log out and go back to the board when nobody is using this. */
function restartIdleTimer() {
  clearTimeout(restartIdleTimer.timer);
  restartIdleTimer.timer = setTimeout(async () => {
    if (session.logged_in) await api.logout().catch(() => {});
    hasChanges = () => false;
    location.assign(board);
  }, IDLE_MS);
}

/** Ask what to do with changes that were not saved, before following a link. */
function askToSave(link) {
  const answer = (label, kind, action) => h('button', {
    type: 'button', class: kind, onclick: () => { dialog.close(); action(); },
  }, label);
  const dialog = h('dialog', {'aria-label': t('unsaved'), onclose: () => dialog.remove()},
    h('p', {}, h('strong', {}, t('unsaved'))),
    h('div', {class: 'actions'},
      answer(t('save'), 'primary', () => main.querySelector('form').requestSubmit()),
      answer(t('discard'), 'secondary danger', () => {
        hasChanges = () => false;
        location.assign(link);
      }),
      answer(t('keep_editing'), 'secondary', () => {})));
  document.body.append(dialog);
  dialog.showModal();
}

nav.addEventListener('click', event => {
  const link = event.target.closest('a');
  if (!link || !hasChanges()) return;
  event.preventDefault();
  askToSave(link.href);
});
addEventListener('beforeunload', event => {
  if (hasChanges() && !shell.isEmbedded) event.preventDefault(); // A home screen waits while this is busy.
});
connectShell(() => hasChanges() || isTyping());

await loadStrings();
document.title = t('admin_title');
onShell(() => {
  board = cameFrom(); // The theme in it may have changed.
  for (const link of document.querySelectorAll('[data-to-board]')) link.href = board;
});

async function start() {
  try {
    await app.signedIn(await api.session());
  } catch {
    retry(start);
  }
}
await start();
addEventListener('hashchange', () => {
  isFromRow = false;
  show();
});
if (from) {
  for (const event of ['pointerdown', 'keydown', 'input']) addEventListener(event, restartIdleTimer);
  restartIdleTimer();
}
