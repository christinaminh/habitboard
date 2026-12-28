/**
 * Flames for streaks. They grow with the streak, and move only briefly:
 * when first seen on a page, and around a check mark that was just tapped.
 */
import {h, svg} from './dom.js';

const BURN_MS = 2000;
const LEVELS = {day: [3, 7, 30, 100], week: [2, 4, 12, 26]};
const SHAPE = 'M12 1C13 6 19 9 19 16a7 7 0 0 1-14 0c0-3.5 2-5 2.5-8C9.5 9 10.5 10.5 10.5 12 12 9.5 12.5 5 12 1z';
const LAYERS = [1, .68, .42, .24]; // The last one, a blue core, is only for the longest streaks.
const AROUND = [0, 1, 3, 5, 7]; // Flames around a check mark at each level

let burning = {levels: new Map(), at: -Infinity};
let page = '';
const seen = new Map(); // When each flame on this page started to move
const observer = new IntersectionObserver(entries => {
  for (const {isIntersecting, target} of entries) {
    if (!isIntersecting) continue;
    observer.unobserve(target);
    seen.set(target.dataset.flame, performance.now());
    target.classList.add('lit');
  }
});

/** From 0, no flame yet, to 4. */
export function flameLevel({current, unit}) {
  return LEVELS[unit].filter(count => current >= count).length;
}

/** The level once a habit that was due today is done, which adds a day to its streak. */
export function levelWhenDone({current, unit}, isDue) {
  return flameLevel({unit, current: current + Number(isDue && unit === 'day')});
}

function draw(level, sparks) {
  return svg('svg', {class: `flame level-${level}`, viewBox: '0 0 24 24', 'aria-hidden': 'true'},
    ...Array.from({length: sparks}, (_, n) => svg('circle', {
      class: 'spark', cx: 6 + n * 5 % 13, cy: 9, r: .7 + n % 2 * .3, style: `--late: ${n * .31 % 1}s`,
    })),
    ...LAYERS.slice(0, level).map((size, n) => svg('g', {
      transform: `translate(${12 - 12 * size} ${23 - 23 * size}) scale(${size})`,
    }, svg('path', {class: `layer-${n}`, d: SHAPE}))));
}

/** Call before drawing a page. Flames move again on a page that was just opened. */
export function open(name) {
  observer.disconnect();
  if (name !== page) seen.clear();
  page = name;
}

/** The flame beside a streak, or nothing for a short one. The streak itself is in the text. */
export function flame(streak, key) {
  const level = flameLevel(streak);
  if (!level) return null;
  const el = draw(level, level > 2 ? level : 0);
  el.dataset.flame = key;
  if (seen.has(key)) {
    // The page was drawn again: carry on from the same moment.
    el.classList.add('lit');
    el.style.setProperty('--since', `${seen.get(key) - performance.now()}ms`);
  } else observer.observe(el);
  return el;
}

/** Set check marks on fire. `levels` has the level for each one's key. */
export function ignite(levels) {
  burning = {levels: new Map(levels), at: performance.now()};
}

/** The fire around a check mark that was just tapped, or nothing. */
export function burn(key) {
  const level = burning.levels.get(key);
  const elapsed = performance.now() - burning.at;
  if (!level || elapsed > BURN_MS) return null;
  const count = AROUND[level];
  return h('span', {class: `burn burn-${level}`, 'aria-hidden': 'true', style: {'--since': `${-elapsed}ms`}},
    ...Array.from({length: count}, (_, n) => {
      const angle = count > 1 ? -80 + 160 * n / (count - 1) : 0;
      return h('i', {style: {transform: `rotate(${angle}deg)`}}, draw(Math.min(level, 3), level > 2 && n % 2 ? 2 : 0));
    }));
}
