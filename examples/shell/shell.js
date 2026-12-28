/** A minimal home screen that follows docs/display-contract.md. ?screen= says which display it is. */
const app = document.getElementById('app');
const query = new URLSearchParams(location.search);
const screenId = query.get('screen') ?? 'living-room';
const state = {theme: 'light', night: false, visible: true};
const received = window.received = []; // For tests, and for looking around in the console

const send = (type, payload) => app.contentWindow.postMessage(
  {protocol: 'home-display', version: 1, type, payload}, location.origin);

const el = id => document.getElementById(id);
const actions = {
  'app:ready': () => send('shell:init', {
    screenId, screenName: screenId, theme: state.theme, nightMode: {active: state.night},
    locale: 'en-US', timeZone: 'UTC', contract: '1.0', keyboard: query.get('keyboard') === 'on',
  }),
  'app:badge': ({count, label}) => { el('badge').textContent = count ? label ?? count : ''; },
  'app:busy': ({busy}) => { el('busy').hidden = !busy; },
};

addEventListener('message', ({origin, source, data}) => {
  if (origin !== location.origin || source !== app.contentWindow || data?.protocol !== 'home-display') return;
  received.push(data);
  // A home screen that never answers shows what the board does by itself.
  if (query.get('silent') === null) actions[data.type]?.(data.payload);
});

el('theme').onclick = () => {
  state.theme = state.theme === 'light' ? 'dark' : 'light';
  el('theme').textContent = state.theme === 'light' ? 'Light' : 'Dark';
  document.documentElement.dataset.homeTheme = state.theme;
  send('shell:theme', {theme: state.theme});
};
el('night').onclick = () => {
  state.night = !state.night;
  el('night').setAttribute('aria-pressed', state.night);
  send('shell:night', {active: state.night});
};
el('hide').onclick = () => {
  state.visible = !state.visible;
  el('hide').setAttribute('aria-pressed', !state.visible);
  app.classList.toggle('hidden', !state.visible);
  send('shell:visibility', {visible: state.visible});
};

app.src = `/habits/?${query.get('plain') === null ? 'embedded=1&' : ''}screen=${screenId}`;
