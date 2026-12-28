/**
 * Names for what this device remembers. They start with the app's ID, because every app in a home
 * screen shares one browser storage.
 */
export const keyFor = name => `habits.${name}`;

// These had other names before. Without this, devices would forget what they were set to.
for (const name of ['screen', 'folded', 'keyboard']) {
  const old = localStorage.getItem(`habitboard-${name}`);
  if (old === null) continue;
  if (localStorage.getItem(keyFor(name)) === null) localStorage.setItem(keyFor(name), old);
  localStorage.removeItem(`habitboard-${name}`);
}
