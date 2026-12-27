const TIMEOUT_MS = 8000;

export class ApiError extends Error {
  constructor(status, code) {
    super(code);
    this.status = status;
    this.code = code;
  }
}

let csrf = null;

export function setCsrf(token) {
  csrf = token;
}

async function request(path, options = {}) {
  if (csrf) options = {...options, headers: {...options.headers, 'Habitboard-CSRF': csrf}};
  const response = await fetch(`/api/v1${path}`, {
    ...options, signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(response.status, body.error ?? 'unknown');
  const revision = Number(response.headers.get('Habitboard-Revision')) || 0;
  return {body, revision};
}

/** Repeat a request that got no answer. Safe, because the server ignores repeated IDs. */
async function requestWithRetry(path, options) {
  try {
    return await request(path, options);
  } catch (error) {
    if (error instanceof ApiError && error.status < 500) throw error;
    return request(path, options);
  }
}

/** crypto.randomUUID() only exists on HTTPS, which a home server usually doesn't have. */
export function newId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
}

const send = method => body => ({
  method,
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify(body),
});
const post = send('POST');
const put = send('PUT');

export const getBoard = () => request('/board');
export const complete = body => requestWithRetry('/completions', post(body));
export const addScreen = body => request('/screens', post(body));

export const undo = id => requestWithRetry(`/completions/${encodeURIComponent(id)}`, {
  method: 'DELETE',
});

export const answerSuggestion = (id, accepted) => request(
  `/suggestions/${encodeURIComponent(id)}/${accepted ? 'accept' : 'dismiss'}`, {method: 'POST'});

const result = async promise => (await promise).body;

export const session = () => result(request('/session'));
export const setUp = body => result(request('/setup', post(body)));
export const login = password => result(request('/session', post({password})));
export const logout = () => request('/admin/session', {method: 'DELETE'});

export const habits = () => result(request('/admin/habits'));
export const addHabit = body => request('/admin/habits', post(body));
export const updateHabit = (id, body) => request(`/admin/habits/${id}`, put(body));
export const orderHabits = ids => request('/admin/habits/order', put({ids}));
export const archiveHabit = id => request(`/admin/habits/${id}/archive`, {method: 'POST'});
export const restoreHabit = id => request(`/admin/habits/${id}/restore`, {method: 'POST'});
