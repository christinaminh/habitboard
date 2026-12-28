/** Keeps a connection to the server open while the page can be seen, and notices when it goes quiet. */

import {backoff} from './backoff.js';
import {BASE} from './place.js';
import {onShell, shell} from './shell.js';

const SILENCE_MS = 25_000; // The server sends something at least every 10 seconds.

export function connect({onBoard, onStatus}) {
  const wait = backoff();
  let source = null;
  let silence;
  let retry;
  let page = null;

  function heard() {
    clearTimeout(silence);
    silence = setTimeout(lost, SILENCE_MS);
    wait.reset();
    onStatus(true);
  }

  function close() {
    clearTimeout(silence);
    clearTimeout(retry);
    source?.close();
    source = null;
  }

  // A browser gives up on a stream for good after some answers, so always start a new one.
  function lost() {
    close();
    onStatus(false);
    retry = setTimeout(open, wait.next());
  }

  function open() {
    close();
    if (!shell.visible) return;
    source = new EventSource(`${BASE}/api/v1/events`);
    silence = setTimeout(lost, SILENCE_MS);
    source.addEventListener('hello', event => {
      const latest = JSON.parse(event.data).page;
      // After an upgrade, load the new page so every screen matches the server.
      if (page !== null && page !== latest) location.reload();
      page = latest;
      heard();
    });
    source.addEventListener('ping', heard);
    source.addEventListener('board', event => {
      heard();
      onBoard(JSON.parse(event.data));
    });
    source.onerror = lost;
  }

  let wasVisible = shell.visible;
  open();
  addEventListener('online', open);
  // Nobody needs updates while the page is hidden. Afterwards, the server sends the whole board again.
  onShell(() => {
    if (shell.visible === wasVisible) return;
    wasVisible = shell.visible;
    if (wasVisible) open();
    else close();
  });
}
