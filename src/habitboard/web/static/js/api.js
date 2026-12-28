import {BASE} from './place.js';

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

async function request(path, options = {}, timeout = TIMEOUT_MS) {
  if (csrf) options = {...options, headers: {...options.headers, 'Habitboard-CSRF': csrf}};
  const response = await fetch(`${BASE}/api/v1${path}`, {
    ...options, signal: AbortSignal.timeout(timeout),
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

export const history = (personId, start, end) => request(
  `/history?person_id=${personId}&start=${start}&end=${end}`);
export const setAmount = (habitId, personId, day, amount) => request(
  `/history/${habitId}/${personId}/${day}`, put({amount}));
export const setReason = (habitId, personId, why) => request(
  `/habits/${habitId}/reasons/${personId}`, put({why}));

export const orderHabits = (ids, move) => request('/habits/order', put({ids, move}));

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
export const habit = id => result(request(`/habits/${id}`));
export const updateHabit = (id, body) => request(`/habits/${id}`, put(body));
export const studies = name => result(request('/studies', post({name})));
export const archiveHabit = id => request(`/admin/habits/${id}/archive`, {method: 'POST'});
export const restoreHabit = id => request(`/admin/habits/${id}/restore`, {method: 'POST'});

export const people = () => result(request('/admin/people'));
export const addPerson = body => request('/admin/people', post(body));
export const updatePerson = (id, body) => request(`/admin/people/${id}`, put(body));
export const orderPeople = ids => request('/admin/people/order', put({ids}));
export const archivePerson = id => request(`/admin/people/${id}/archive`, {method: 'POST'});
export const restorePerson = id => request(`/admin/people/${id}/restore`, {method: 'POST'});
export const addImage = png => result(request('/admin/images', {
  method: 'POST', headers: {'Content-Type': 'image/png'}, body: png,
}));

export const updateScreen = (id, body) => request(`/admin/screens/${id}`, put(body));
export const removeScreen = id => request(`/admin/screens/${id}`, {method: 'DELETE'});
export const saveHousehold = body => request('/admin/household', put(body));
export const changePassword = body => result(request('/admin/password', put(body)));
export const backups = () => result(request('/admin/backups'));
export const backUp = () => result(request('/admin/backups', post({}), 60_000));
export const importAll = file => result(request('/admin/import', {
  method: 'POST', headers: {'Content-Type': 'application/json'}, body: file,
}, 120_000));
