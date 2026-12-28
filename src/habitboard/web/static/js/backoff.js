/** Waits longer after each failure, but never so long that a screen seems stuck. */
const FIRST_MS = 2000;
const LONGEST_MS = 30_000;

export function backoff() {
  let delay = FIRST_MS;
  return {
    next() {
      const now = delay;
      delay = Math.min(delay * 2, LONGEST_MS);
      return now;
    },
    reset() { delay = FIRST_MS; },
  };
}
