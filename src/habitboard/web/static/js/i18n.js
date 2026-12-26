let strings = {};
let locale = 'en-US';
let plurals = new Intl.PluralRules('en-US');

export async function loadStrings() {
  const response = await fetch('/static/i18n/en.json');
  strings = await response.json();
}

/** Set how dates look. The words stay English until there are translations. */
export function setLocale(tag) {
  try {
    [locale] = Intl.getCanonicalLocales(tag);
  } catch {
    locale = 'en-US';
  }
}

export function t(key, values = {}) {
  let text = strings[key] ?? key;
  if (typeof text === 'object') text = text[plurals.select(values.count)] ?? text.other;
  return text.replace(/\{(\w+)\}/g, (_, name) => values[name] ?? '').trim();
}

/** Format a habit day such as "2026-06-10", which has no time zone. */
export function formatDay(day, options) {
  return new Intl.DateTimeFormat(locale, {...options, timeZone: 'UTC'})
    .format(new Date(`${day}T00:00:00Z`));
}

export function formatTime(moment, timeZone) {
  return new Intl.DateTimeFormat(locale, {hour: 'numeric', minute: '2-digit', timeZone})
    .format(moment);
}

export function formatList(items) {
  return new Intl.ListFormat('en', {type: 'conjunction'}).format(items);
}
