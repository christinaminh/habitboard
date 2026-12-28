/** Where the board is served, and which address leads where. */

/** The path in front of every address, such as /habits. Empty for a board of its own. */
export const BASE = new URL('../..', import.meta.url).pathname.replace(/\/$/, '');

const query = new URLSearchParams(location.search);
const path = location.pathname.startsWith(`${BASE}/`) ? location.pathname.slice(BASE.length) : location.pathname;

/** Whether another page shows this one in a frame. */
export const isFramed = window.parent !== window;

/** Whether that page promises to tell the board about night and themes. See docs/embedding.md. */
export const isEmbedded = isFramed && query.get('embedded') === '1';

/** The screen in the address, or null. */
export const slugInAddress = path.match(/^\/screen\/([^/]+)$/)?.[1] ?? (query.get('screen') || null);

export const isFrontPage = path === '/' && !slugInAddress;

export const boardAddress = slug => slug ? `${BASE}/screen/${slug}` : `${BASE}/`;

/** The settings, which lead back to this board. */
export function adminAddress(page = '') {
  const from = encodeURIComponent(path + location.search);
  return `${BASE}/admin?${isEmbedded ? 'embedded=1&' : ''}from=${from}${page}`;
}

/** The board that opened the settings. Only a local path, so a link here cannot lead elsewhere. */
export function cameFrom() {
  const from = query.get('from') ?? '';
  return `${BASE}${/^\/(screen\/[\w%-]+)?(\?[\w%=&-]*)?$/.test(from) ? from : '/'}`;
}
