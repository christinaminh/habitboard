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

function svg(tag, attributes, ...children) {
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

/** Black or white, whichever is easier to read on a color. */
export function textOn(color) {
  const [r, g, b] = [1, 3, 5].map(i => {
    const v = parseInt(color.slice(i, i + 2), 16) / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 ? '#000' : '#fff';
}
