/** The admin page: setup on a new install, then login, then settings. Editing a habit needs no login. */
import * as api from '../api.js';
import '../keyboard.js';
import {h} from '../dom.js';
import {loadStrings, setLocale, t} from '../i18n.js';
import {field, form, submit} from './forms.js';
import * as habits from './habits.js';
import * as people from './people.js';
import * as screens from './screens.js';
import * as settings from './settings.js';
import {setup} from './setup.js';

const IDLE_MS = 5 * 60_000;
const NOTICE_MS = 3000;
const PAGES = {habits, people, screens, settings};

const main = document.getElementById('main');
const nav = document.getElementById('nav');
const notice = document.getElementById('notice');
let session;
let noticeTimer;
let shown = 0;

/** The board to go back to. Only a local path, so a link here cannot lead elsewhere. */
const from = new URLSearchParams(location.search).get('from') ?? '';
const board = /^\/(screen\/[\w%-]+)?$/.test(from) ? from : '/';

/** Whether the board opened one habit to edit, rather than the settings. */
let isFromRow = Boolean(from) && /^#habits\/\d+$/.test(location.hash);

const app = {
  /** Leave an editor for its list, or for the board if that opened it. */
  close(list) {
    if (isFromRow) location.replace(`${board}#everyone`);
    else app.go(list);
  },

  go(path) {
    if (location.hash === `#${path}`) show();
    else location.hash = path;
  },

  notify(text) {
    clearTimeout(noticeTimer);
    notice.textContent = text;
    notice.classList.add('visible');
    noticeTimer = setTimeout(() => notice.classList.remove('visible'), NOTICE_MS);
  },

  isLoggedIn: () => session.logged_in,

  /** Ask for the password, then come back to this page. */
  logIn() {
    session = {...session, logged_in: false};
    nav.replaceChildren();
    main.replaceChildren(...loginPage().filter(Boolean));
    scrollTo(0, 0);
  },

  async signedIn(next) {
    session = next;
    api.setCsrf(session.csrf_token);
    await show();
  },
};

async function show() {
  const turn = shown += 1;
  let content;
  const isEditor = /^#habits\/\d+$/.test(location.hash);
  if (session.needs_setup) content = setup(app, board);
  else if (!session.logged_in && !isEditor) content = loginPage();
  else {
    const [name, argument] = location.hash.slice(1).split('/');
    const page = Object.hasOwn(PAGES, name) ? name : 'habits';
    try {
      const {body} = await api.getBoard();
      setLocale(body.household.locale);
      content = await PAGES[page].render(app, argument, body);
      if (turn !== shown) return;
      nav.replaceChildren(
        h('a', {class: 'back', href: board}, t('back_to_board')),
        ...!session.logged_in ? [] : Object.keys(PAGES).map(key => h('a', {
          href: `#${key}`, 'aria-current': key === page && 'page',
        }, t(`page_${key}`))));
    } catch (error) {
      if (error.code !== 'login_required') {
        main.replaceChildren(h('p', {class: 'error'}, t('error_load')),
          h('button', {class: 'secondary', onclick: show}, t('try_again')));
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

function loginPage() {
  const password = h('input', {
    type: 'password', autocomplete: 'current-password', required: true, name: 'password',
  });
  return [
    h('h1', {}, t('admin_title')),
    from ? h('p', {}, t('use_a_phone'), ' ', h('span', {class: 'address'}, session.address)) : null,
    form(async () => app.signedIn(await api.login(password.value)),
      field(t('password'), password), h('div', {class: 'actions'}, submit(t('log_in')))),
    h('p', {class: 'muted'}, t('forgot_password')),
    h('p', {}, h('a', {href: board}, t('back_to_board'))),
  ];
}

/** On a wall screen, log out and go back to the board when nobody is using this. */
function restartIdleTimer() {
  clearTimeout(restartIdleTimer.timer);
  restartIdleTimer.timer = setTimeout(async () => {
    if (session.logged_in) await api.logout().catch(() => {});
    location.assign(board);
  }, IDLE_MS);
}

await loadStrings();
document.title = t('admin_title');
try {
  await app.signedIn(await api.session());
} catch {
  main.replaceChildren(h('p', {class: 'error'}, t('error_load')),
    h('button', {class: 'secondary', onclick: () => location.reload()}, t('try_again')));
}
addEventListener('hashchange', () => {
  isFromRow = false;
  show();
});
if (from) {
  for (const event of ['pointerdown', 'keydown', 'input']) addEventListener(event, restartIdleTimer);
  restartIdleTimer();
}
