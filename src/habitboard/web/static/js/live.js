/** Keeps a connection to the server open, and notices when it goes quiet. */

const SILENCE_MS = 25_000; // The server sends something at least every 10 seconds.
const RETRY_MS = 2000;

export function connect({onBoard, onStatus}) {
  let source;
  let silence;
  let retry;
  let version = null;

  function heard() {
    clearTimeout(silence);
    silence = setTimeout(lost, SILENCE_MS);
    onStatus(true);
  }

  function lost() {
    clearTimeout(silence);
    clearTimeout(retry);
    source?.close();
    onStatus(false);
    retry = setTimeout(open, RETRY_MS);
  }

  function open() {
    clearTimeout(retry);
    source?.close();
    source = new EventSource('/api/v1/events');
    clearTimeout(silence);
    silence = setTimeout(lost, SILENCE_MS);
    source.addEventListener('hello', event => {
      const latest = JSON.parse(event.data).version;
      // After an upgrade, load the new page so every screen matches the server.
      if (version !== null && version !== latest) location.reload();
      version = latest;
      heard();
    });
    source.addEventListener('ping', heard);
    source.addEventListener('board', event => {
      heard();
      onBoard(JSON.parse(event.data));
    });
    source.onerror = lost;
  }

  open();
  addEventListener('online', open);
  // A phone or tablet that was asleep may hold a dead connection.
  document.addEventListener('visibilitychange', () => { if (!document.hidden) open(); });
}
