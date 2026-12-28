/**
 * A minimal home screen that follows docs/display-contract.md. ?screen= says which display it is, and
 * ?silent shows what the board does until a home screen answers.
 */
const app = document.getElementById('app');
const query = new URLSearchParams(location.search);
const screenId = query.get('screen') ?? 'living-room';
const state = {theme: 'light', night: query.get('night') !== null, visible: true};
const theme = () => state.night ? 'night' : state.theme;
const received = window.received = []; // For tests, and for looking around in the console

const send = (type, payload) => app.contentWindow.postMessage(
  {protocol: 'home-display', version: 1, type, payload}, location.origin);

const el = id => document.getElementById(id);
const actions = {
  'app:ready': () => send('shell:init', {
    screenId, screenName: screenId, theme: theme(), visible: state.visible,
    locale: 'en-US', timeZone: 'UTC', contract: '1.0',
  }),
  'app:badge': ({count, label}) => { el('badge').textContent = count ? label ?? count : ''; },
  'app:busy': ({busy}) => { el('busy').hidden = !busy; },
};

addEventListener('message', ({origin, source, data}) => {
  if (origin !== location.origin || source !== app.contentWindow || data?.protocol !== 'home-display') return;
  received.push(data);
  if (query.get('silent') === null) actions[data.type]?.(data.payload);
});

function showTheme() {
  document.documentElement.dataset.homeTheme = theme();
  el('night').setAttribute('aria-pressed', state.night);
}

el('theme').onclick = () => {
  state.theme = state.theme === 'light' ? 'dark' : 'light';
  el('theme').textContent = state.theme === 'light' ? 'Light' : 'Dark';
  showTheme();
  send('shell:theme', {theme: theme()});
};
el('night').onclick = () => {
  state.night = !state.night;
  showTheme();
  send('shell:theme', {theme: theme()});
};
el('hide').onclick = () => {
  state.visible = !state.visible;
  el('hide').setAttribute('aria-pressed', !state.visible);
  app.classList.toggle('hidden', !state.visible);
  send('shell:visibility', {visible: state.visible});
};

showTheme();
app.src = `/habits/?embedded=1&screen=${screenId}&theme=${theme()}`;
