/** Where the board is served, and which address leads where. */

/** The path in front of every address, such as /habits. Empty for a board of its own. */
export const BASE = new URL('../..', import.meta.url).pathname.replace(/\/$/, '');

const query = new URLSearchParams(location.search);
const path = location.pathname.startsWith(`${BASE}/`) ? location.pathname.slice(BASE.length) : location.pathname;

/** Whether another page shows this one in a frame. That page then decides about night and themes. */
export const isEmbedded = window.parent !== window;

/** The screen in the address, or null. */
export const slugInAddress = path.match(/^\/screen\/([^/]+)$/)?.[1] ?? (query.get('screen') || null);

/** The theme that a home screen asked for in the address, or null. */
export const themeInAddress = query.get('theme');

export const isFrontPage = path === '/' && !slugInAddress;

export const boardAddress = slug => slug ? `${BASE}/screen/${slug}` : `${BASE}/`;

/** What every page inside a home screen passes on to the next one. */
function passOn(address) {
  if (!isEmbedded) return address;
  const url = new URL(address, location.origin);
  const now = new URLSearchParams(location.search);
  url.searchParams.set('embedded', '1');
  if (slugInAddress) url.searchParams.set('screen', slugInAddress);
  if (now.get('theme')) url.searchParams.set('theme', now.get('theme'));
  return url.pathname + url.search + url.hash;
}

/** Keep the theme in the address, so that the next page starts in it. */
export function rememberTheme(theme) {
  const url = new URL(location.href);
  if (url.searchParams.get('theme') === theme) return;
  url.searchParams.set('theme', theme);
  history.replaceState(history.state, '', url);
}

/** The settings, which lead back to this board. */
export function adminAddress(page = '') {
  const from = encodeURIComponent(path + location.search);
  return passOn(`${BASE}/admin?from=${from}${page}`);
}

/** The board that opened the settings. Only a local path, so a link here cannot lead elsewhere. */
export function cameFrom() {
  const from = query.get('from') ?? '';
  return passOn(`${BASE}${/^\/(screen\/[\w%-]+)?(\?[\w%.=&-]*)?$/.test(from) ? from : '/'}`);
}
