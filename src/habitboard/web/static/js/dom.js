/** Create an element. Text is never parsed as HTML. */
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith('on')) el.addEventListener(name.slice(2), value);
    else if (name === 'style') {
      for (const [key, v] of Object.entries(value)) el.style.setProperty(key, v);
    } else el.setAttribute(name, value === true ? '' : value);
  }
  el.append(...children.flat().filter(child => child !== null && child !== undefined && child !== ''));
  return el;
}

/** A screen's name from its address, such as "Living room" from living-room. */
export function screenName(slug) {
  const name = decodeURIComponent(slug).replaceAll('-', ' ');
  return name.charAt(0).toUpperCase() + name.slice(1);
}

const SVG = 'http://www.w3.org/2000/svg';

export function svg(tag, attributes, ...children) {
  const el = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) el.setAttribute(name, value);
  el.append(...children);
  return el;
}

/** A progress ring filled from 0 to 1. */
export function ring(fraction) {
  const arc = svg('circle', {class: 'ring-value', cx: 20, cy: 20, r: 17, pathLength: 100});
  arc.style.setProperty('stroke-dasharray', `${Math.min(fraction, 1) * 100} 100`);
  if (fraction <= 0) arc.style.setProperty('opacity', 0);
  return svg('svg', {class: 'ring', viewBox: '0 0 40 40', 'aria-hidden': 'true'},
    svg('circle', {class: 'ring-track', cx: 20, cy: 20, r: 17}), arc);
}

export function check() {
  return svg('svg', {class: 'check', viewBox: '0 0 24 24', 'aria-hidden': 'true'},
    svg('path', {d: 'M5 13l5 5L19.5 7'}));
}

const SUN = 'M12 7a5 5 0 0 1 0 10a5 5 0 0 1 0-10zM12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3'
  + 'M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1';
const MOON = 'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z';
const TIME_SHAPES = {morning: SUN, afternoon: SUN, evening: MOON, night: MOON};

/** A tiny sun or moon for when a habit is done, or nothing if any time is fine. */
export function timeMark(part, label) {
  return TIME_SHAPES[part] ? svg('svg', {class: `time-mark ${part}`, viewBox: '0 0 24 24', role: 'img', 'aria-label': label},
    svg('path', {d: TIME_SHAPES[part]})) : null;
}

export function pencil() {
  return svg('svg', {class: 'pencil', viewBox: '0 0 24 24', 'aria-hidden': 'true'},
    svg('path', {d: 'M4 20l1-4.5L16.5 4a2.1 2.1 0 0 1 3 0l.5.5a2.1 2.1 0 0 1 0 3L8.5 19z'}));
}

/** Black or white, whichever is easier to read on a color. */
export function textOn(color) {
  const [r, g, b] = [1, 3, 5].map(i => {
    const v = parseInt(color.slice(i, i + 2), 16) / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 ? '#000' : '#fff';
}
