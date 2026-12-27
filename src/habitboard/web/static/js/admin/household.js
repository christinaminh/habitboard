/** The household's name, time zone and calendar. */
import {h} from '../dom.js';
import {setLocale, t} from '../i18n.js';
import {field, select, weekdays} from './forms.js';

const LOCALES = ['en-US', 'en-GB', 'en-CA', 'en-AU', 'de-DE', 'es-ES', 'fr-FR', 'it-IT', 'nl-NL', 'pt-BR', 'sv-SE'];

/** Return the fields, and a function that reads them. */
export function householdFields(household) {
  const zones = Intl.supportedValuesOf('timeZone');
  const zone = household?.time_zone ?? Intl.DateTimeFormat().resolvedOptions().timeZone;
  // A Raspberry Pi says British English unless someone changed it.
  const language = navigator.language === 'en-GB' && zone.startsWith('America/') ? 'en-US' : navigator.language;
  const locale = household?.locale ?? language;
  const locales = [...new Set([locale, ...LOCALES])];
  const example = tag => new Intl.DateTimeFormat(tag, {
    day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'UTC',
  }).format(new Date('2024-06-15T19:30:00Z'));
  if (!household) setLocale(locale);

  const name = h('input', {
    value: household?.name ?? '', maxlength: 40, required: true, autocomplete: 'off',
    placeholder: t('household_example'),
  });
  const timeZone = select([...new Set([zone, ...zones])].sort()
    .map(value => [value, value.replaceAll('_', ' ')]), zone);
  const reset = h('input', {
    type: 'time', required: true, value: household?.day_reset.slice(0, 5) ?? '03:00',
  });
  const style = select(locales.map(tag => [tag, `${example(tag)} (${tag})`]), locale);
  const weekStart = select(weekdays(0, 'long'), household?.week_start ?? firstWeekday(locale));
  return {
    fields: [
      field(t('household_name'), name), field(t('time_zone'), timeZone),
      field(t('day_reset'), reset, t('day_reset_hint')),
      field(t('date_style'), style), field(t('week_start'), weekStart),
    ],
    values: () => ({
      name: name.value, time_zone: timeZone.value, day_reset: reset.value,
      locale: style.value, week_start: Number(weekStart.value),
    }),
  };
}

/** The usual first weekday, where Monday is 0. Not every browser knows. */
function firstWeekday(locale) {
  const info = new Intl.Locale(locale);
  const week = info.getWeekInfo?.() ?? info.weekInfo;
  return week ? week.firstDay - 1 : 0;
}
