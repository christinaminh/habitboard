/* Finds what is too small to touch or read, and words that are too faint. Words on a button that
   cannot be used now do not count. */
([touch, least]) => {
    const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
    const rgba = color => {
      canvas.clearRect(0, 0, 1, 1);
      canvas.fillStyle = color;
      canvas.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
      return [r, g, b, a / 255];
    };
    const blend = (top, under, share) => [0, 1, 2].map(i => top[i] * share + under[i] * (1 - share));
    const light = color => {
      const [r, g, b] = color.map(v => v / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
      return .2126 * r + .7152 * g + .0722 * b;
    };
    const above = e => e ? [...above(e.parentElement), e] : [];
    const contrast = e => {
      let under = [255, 255, 255];
      let share = 1;
      for (const item of above(e)) {
        const {backgroundColor, opacity} = getComputedStyle(item);
        const color = rgba(backgroundColor);
        share *= opacity;
        under = blend(color, under, color[3] * share);
      }
      const ink = rgba(getComputedStyle(e).color);
      const [high, low] = [light(blend(ink, under, ink[3] * share)), light(under)].sort((a, b) => b - a);
      return (high + .05) / (low + .05);
    };
    const shown = {opacityProperty: true, visibilityProperty: true};
    const seen = [...document.querySelectorAll('body *')].filter(e => e.offsetParent !== null
      || getComputedStyle(e).position === 'fixed').filter(e => e.checkVisibility(shown));
    const size = e => {
      const {width, height} = e.getBoundingClientRect();
      return [Math.round(width), Math.round(height)];
    };
    const letters = e => parseFloat(getComputedStyle(e).fontSize);
    const words = seen.filter(e => [...e.childNodes].some(n => n.nodeType === 3 && /[\p{L}\p{N}]/u.test(n.data)));
    const name = e => `${e.className}: ${e.ariaLabel ?? e.textContent.trim()}`.slice(0, 60);
    const main = document.querySelector('#main');
    return {
      small: seen.filter(e => e.matches('button, a, select, input:not([type=checkbox])')
        && Math.min(...size(e)) < touch).map(e => [name(e), ...size(e)]),
      tiny: words.filter(e => letters(e) < least - .01).map(e => [name(e), letters(e)]),
      faint: words.filter(e => !e.closest(':disabled') && contrast(e) < 4.5)
        .map(e => [name(e), contrast(e).toFixed(2)]),
      wide: main.scrollWidth > main.clientWidth || document.documentElement.scrollWidth > innerWidth,
    };
}
