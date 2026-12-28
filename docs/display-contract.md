# Home Display Contract — v1.0

This contract defines how apps plug into the **home screen shell** (the launcher) on our household touchscreens. Every app that appears on the displays follows it. It applies to the home screen itself, the habit board, the sun-blinds app, and any future apps.

- **Owner:** the home screen project. It keeps the canonical copy at `docs/display-contract.md` in its repo.
- **Other repos:** each keeps a copy at `docs/display-contract.md`. When the contract changes, I'll give each agent the new version.
- **Versioning:** semantic versioning. Minor versions only add optional things; breaking changes need a major version, and apps declare which version they support in their manifest (section 4). Changes are listed in the changelog at the end.
- **No secrets.** This document contains no hostnames, tokens or personal details, so it's safe to include in the public habit board repo.

---

## 1. Topology

```
Living room Pi (server)                      Bedroom Pi (thin client)
┌────────────────────────────────────┐        ┌──────────────────────────┐
│ Chromium kiosk →                   │        │ Chromium kiosk →         │
│http://localhost/?screen=living-room│        │ http://<server>/?screen=bedroom
│ Reverse proxy (Caddy) on :80       │◄───────┤                          │
│   /          → home screen         │        └──────────────────────────┘
│   /habits/   → habit board         │
│   /blinds/   → sun-blinds app      │        Phones/laptops on the LAN can
│   /shared/   → shared theme assets │        open the same URLs. Device
│                                    │        controls need a PIN (section 8).
│ Home Assistant :8123 (LAN, own auth;│
│   used server-side by home screen, │
│   never embedded in the kiosk)     │
└────────────────────────────────────┘
```

- **One origin.** All display apps are served through the reverse proxy on the server, at one origin with a path prefix each. This keeps embedding same-origin and simple. It also means apps share cookies, storage, connections and one browser process, so section 3 has rules for those.
- **Each app is its own service,** with its own repo, systemd unit and deploy. The unit may be a system unit, or a user unit with lingering enabled so it starts on boot. Each app listens on `127.0.0.1:<port>` only; the reverse proxy is the only thing on port 80.
- **Reserved ports:**

| Service | Internal port | Public path |
|---|---|---|
| Home screen | 8100 | `/` |
| Habit board | 8200 | `/habits/` |
| Sun-blinds app | 8300 | `/blinds/` |
| Future apps | 8400, 8500, … | `/<app-id>/` |
| Home Assistant | 8123 (its own, LAN) | not proxied |

- **App IDs** use lowercase letters, digits and hyphens, and equal the public path segment: the habit board is `habits` and the sun-blinds app is `blinds`. `home`, `shared`, `api`, `admin` and `access` are reserved for the home screen.
- **Any start order.** Services may start in any order after a power cut, so none may require another at startup. Units restart on failure.

### Proxy routes

- **Drop-in snippets.** Each app's repo ships a Caddy snippet (for example `deploy/caddy/<app-id>.caddy`). The home screen repo owns the main Caddyfile, which imports `/etc/caddy/apps.d/*.caddy` inside its port 80 site block, and owns `/` and `/shared/`. Adding an app never requires editing another app's repo.
- **Caddy version:** the server runs Debian 13's Caddy 2.6.2. Snippets must be valid on that version.
- **The proxy strips the prefix** and sends it as `X-Forwarded-Prefix`, without a trailing slash. The app's server receives `/healthz`, not `/habits/healthz`. A snippet defines only `/<app-id>` and `/<app-id>/*`, and forwards only to its own port. It uses this form, or the one in section 8 if the app controls devices:

```caddy
redir /habits /habits/?{query} 308
handle_path /habits/* {
	reverse_proxy 127.0.0.1:8200 {
		header_up X-Forwarded-Prefix /habits
	}
}
```

- **Installing a snippet:** deploys run `/usr/local/bin/install-app-route <app-id> <snippet-file>` on the server, and don't write to `/etc/caddy/` themselves. The home screen project provides this command. It runs as the ordinary deploy user, with no admin rights or password.
  - The app must already be answering on its reserved port. The command exits 0 only when the app's `health` answers through the new route. Otherwise it exits non-zero, explains why on stderr, and leaves the previous route in place.
  - It rejects invalid snippets, reserved IDs, paths outside `/<app-id>`, and other apps' ports.
- **Removing a route:** `/usr/local/bin/remove-app-route <app-id>`, with the same exit rules. To rename an app, remove the old route, then install the new one.
- **Before the home screen is installed,** the command doesn't exist. A deploy then finishes without the route, prints a warning, and leaves the app's current address and port unchanged, so displays already using it keep working. Rerun the deploy once the command exists.
- **Moving an app that displays already use:** the app moves to its reserved port and installs its route. Meanwhile the home screen project forwards the app's old address to the new port until every display has switched, so the app needn't listen on both. Agree the time with the home screen project first. A request without `X-Forwarded-Prefix` is served at `/`.

## 2. Ownership: who does what

| Responsibility | Owner |
|---|---|
| Kiosk browser setup and autostart on every display, and restarting it if it hangs | Home screen |
| Navigation (home button, app switching, idle return to the default app) | Home screen |
| Screen profiles (living room, bedroom), default app per screen | Home screen |
| Night mode schedule and **hardware backlight control**, including dimming when idle and waking on touch | Home screen |
| Offline screen when the server is unreachable | Home screen |
| Theme (light, dark, night) and shared design tokens | Home screen |
| Smart home device controls (via Home Assistant) | Home screen |
| Access control for device controls (section 8) | Home screen |
| On-screen keyboard, on the `living-room` and `bedroom` screens only | Each app that needs one |
| Shade automation, and its direct connection to the shade gateway | Sun-blinds app |
| Each app's own features, data and admin pages | That app |

**In this household,** apps leave everything the home screen owns to the home screen: no kiosk or fullscreen setup, no backlight control, no screen-blanking changes, and no independent night-mode schedule. Features like these that run on a server or Pi are turned off by a deployment setting, not by detecting an iframe, so they stay off even when someone opens the app directly on a phone.

**In other homes,** an app such as the open-source habit board may run standalone and keep its own versions of these features. Sections 1, 8 and 9 describe this household's deployment. A standalone app chooses its own listen address, login and defaults; this household's values belong in its deployment config, not in the app's defaults.

**Waking touch:** when the screen is dimmed or off, the first touch only wakes it. The home screen catches that touch, and the app never receives it.

**Shared shade control:** the home screen and the sun-blinds app can both move the same shade. The sun-blinds app treats any move not made by itself or by a PowerView schedule as a manual override, and pauses its automation, apart from very small moves and moves close to a schedule's time. This is intended: moving the shade from the home screen pauses the automation.

## 3. Embedding rules

- **The shell loads apps in an iframe** at the app's entry path, for example `/habits/?embedded=1&screen=bedroom&theme=night`.
- **Detecting embedding:** a page is embedded when `window.parent !== window`; otherwise it's standalone. Don't use a timeout to decide. The `embedded` parameter gives the server the same information.
- **Screen IDs:** in this household, `screen` is `living-room`, `bedroom`, or `other` for any other browser. Standalone installs choose their own names, so keep names in config, not code. Treat unknown or missing values as `other`.
- **Keep the parameters.** Carry `embedded`, `screen` and the current `theme` on every page navigation inside the frame. When the theme changes, update `theme` in the page's own URL with `history.replaceState`. Render the first paint of every page in that theme, so a dark room never gets a white flash.
- **Path prefix:** apps must work under a configurable base path (for example `/habits/`). Generate every link, asset URL, API call and event stream relative to it, and honor `X-Forwarded-Prefix` from the proxy. The only exceptions are `/shared/theme.css` (section 6) and `/access/` (section 8). Don't hard-code `http://`.
- **Framing:** allow framing by the same origin (`Content-Security-Policy: frame-ancestors 'self'`). Don't send `X-Frame-Options: DENY`.
- **Don't break out of the frame:** no `window.open`, `target="_blank"` links, Fullscreen API, `alert`/`confirm`/`prompt` dialogs, or top-level navigation. Use in-app dialogs instead. Don't read or change the shell's page or another app's page, even though the shared origin allows it.
- **Survive reloads:** the shell may reload or unload an app at any time (idle return, night mode, memory pressure). Keep anything that must survive on the server. The shell may start the app again at its entry path, so state in the URL or page memory can be lost.
- **Be cheap when hidden:** pause animations, polling and heavy work, and close event streams. Reconnect and refresh when visible again. An embedded page is visible only while the shell's last `visible` value is true **and** `document.visibilityState` is `visible`. `visibilityState` alone isn't enough, because browsers don't report a hidden iframe. Standalone pages use `visibilityState`.
- **One event stream per app.** Browsers allow about six HTTP/1.1 connections per origin, and the shell and all apps share them. Each app page holds at most one long-lived connection (Server-Sent Events or long polling), and so does the shell.
- **Recover by yourself.** If a read or event stream fails, keep the page up, retry with increasing delays of at most 30 seconds, and refetch the current state after reconnecting. **Never automatically repeat a request that changes something.** Show that it failed and let the person try again. One exception: an app may retry once, starting within 10 seconds of the first attempt, if the request carries a unique ID that the server uses to ignore duplicates. This never applies to device controls. `EventSource` stops for good after any answer other than 200, such as a 502 while the app restarts, so create a new one when that happens.
- **Don't block the page.** The shell and apps share a browser process, so a long-running script freezes the whole display. Keep scripts under about 200ms at a time.
- **Shared browser state:** prefix cookie names, `localStorage`, `sessionStorage`, IndexedDB and `BroadcastChannel` names with the app ID (for example `habits.`), and set cookies with `Path=<base path>`. Don't register service workers when embedded.
- **Don't rely on secure-context features,** such as `crypto.randomUUID`, `crypto.subtle`, the clipboard or wake lock. They work on the living room display (`localhost`) but not on the bedroom display or phones. Test through the server's network name, not `localhost`.

## 4. App manifest

Each app serves `GET <base>/manifest.json`. The shell reads manifests to build its app grid, so adding an app needs no shell code changes.

```json
{
  "id": "habits",
  "name": "Habit Board",
  "shortName": "Habits",
  "icon": "icon.svg",
  "entry": "./",
  "health": "healthz",
  "badge": "badge",
  "status": "status",
  "embeddable": true,
  "orientations": ["portrait", "landscape"],
  "contract": "1.0",
  "version": "0.3.0"
}
```

- `badge` and `status` are optional; leave out the ones the app doesn't have. All other fields are required.
- Paths are relative to the app's base path. `icon` is an SVG that reads well at 48–96px on light and dark backgrounds.
- `embeddable: false` keeps the app out of the grid. The shell doesn't offer an app on a display whose orientation isn't listed.
- `health`: `GET` returns HTTP 200 with `{"status": "ok"}` when the app itself works and its pages open. Trouble with something it depends on, such as a gateway, doesn't make it unhealthy; report that in `status` and on the page. Any other answer, or none within 2 seconds, counts as down, and the shell greys out the tile.
- `badge` (optional): `GET` returns `{"count": 3, "label": "3 habits left today"}` or `{"count": 0}`. The shell polls it at most once a minute, and also accepts badge updates by message (section 7).
- `status` (optional): for apps that run an automation. `GET` returns `{"state": "active", "label": "Following the sun"}`, where `label` is up to 40 characters for people to read. The shell polls it at most every 15 seconds. `state` is one of:
  - `active`: the automation is on, even if it has nothing to do right now.
  - `paused`: a person or a manual override paused it, with or without an end time.
  - `off`: it's switched off in the app's settings. Apps without such a setting don't use this.
  - `error`: it can't work, for example because a gateway can't be reached.
- The shell's backend fetches the manifest, icon, `health`, `badge` and `status` directly from the app's internal port, sending `X-Forwarded-Prefix`. Answer them quickly, without a login, and without personal data beyond the label.
- The shell keeps the list of apps to show, and their order per screen, in its own config. A configured app whose manifest can't be loaded is shown as down, not removed, and the shell retries at least every 30 seconds. An app whose `contract` major version the shell doesn't support is left out. Ignore unknown manifest fields.

## 5. Screen space and layout

- **Target displays:** Raspberry Pi Touch Display 2, 7", 720×1280, portrait by default, at a device scale factor of 1.0 (about 8 CSS px per mm). Apps must also work in landscape, and on phones and tablets from about 5" to 10".
- **Reserved space:** the shell reserves a navigation bar along the bottom edge in portrait (the left edge in landscape) of **72 CSS px**. The app gets the rest of the iframe; it must not assume anything else about the size.
- **Touch first:** touch targets at least **64×64 CSS px** on the 7" display, about 8mm (prefer 72+ for primary actions). On phones and tablets, 48×48 is enough. No hover-only interactions, and no pinch-zoom or text selection in board views.
- **Readable text:** on the 7" display, body text is **24px or more** (about 3mm) and no text is under 22px. On phones and tablets, 16px or more.
- **Light pages:** the bedroom display has 1GB RAM. Keep pages light: no heavy front-end frameworks unless justified, few web fonts, and no large images. Section 9 has the budget.

## 6. Theme tokens

The shell serves `/shared/theme.css`, which defines CSS custom properties for every theme. Embedded apps load it from that absolute path, after their own styles. Apps must ship the same variable names with their own fallback values, for standalone use and in case the file doesn't load. Standalone apps don't request it.

```css
:root {
  --home-font-family: system-ui, sans-serif;
  --home-font-size-base: 24px;  /* theme.css sets a smaller size on narrow screens */
  --home-radius: 16px;
  --home-space: 8px;            /* spacing unit; use multiples */
}

:root, :root[data-home-theme="light"] {
  --home-color-bg: …;
  --home-color-surface: …;
  --home-color-surface-2: …;
  --home-color-text: …;
  --home-color-text-muted: …;
  --home-color-accent: …;
  --home-color-accent-text: …;
  --home-color-success: …;
  --home-color-warning: …;
  --home-color-danger: …;
  --home-color-border: …;
}

:root[data-home-theme="dark"]  { /* the same --home-color-* names */ }
:root[data-home-theme="night"] { /* the same --home-color-* names */ }
```

- **Themes:** `light`, `dark` and `night`. The shell sets `data-home-theme="<name>"` on its own root and tells apps by URL parameter (section 3) and message (section 7). Apps set the same attribute on their own `<html>` element.
- **Night mode is the `night` theme.** There's no separate night signal. An app that behaves differently at night (for example, no sounds) does so whenever the theme is `night`.
- **Night theme:** near-black background, dim warm text and accents, no bright whites or large bright areas, minimal motion. The backlight provides the rest of the dimming.
- **Accessibility:** never rely on color alone to show state, and keep text contrast at WCAG AA (4.5:1) or better in every theme, including night. In `theme.css`, every theme guarantees 4.5:1 for `text` and `text-muted` on `bg`, `surface` and `surface-2`, and for `accent-text` on `accent`. It guarantees 3:1, enough for icons and borders but not for body text, for `accent`, `success`, `warning` and `danger` on those three backgrounds.

## 7. Messages between the shell and apps (`postMessage`)

All messages use this envelope. `version` changes only with a new major version of this contract.

```json
{ "protocol": "home-display", "version": 1, "type": "<type>", "payload": { } }
```

- **Check the sender.** Always check that `event.origin` equals the page's own origin. Because all apps share that origin, also check `event.source`: apps accept messages only from `window.parent`, and the shell identifies an app by which iframe sent the message, not by the payload.
- Send messages with the page's own origin as the target, never `"*"`.
- Ignore anything else, and ignore unknown `type`s and payload fields (for forward compatibility).

**Shell → app.** The shell sends these to every loaded app, including hidden ones.

| type | payload | When |
|---|---|---|
| `shell:init` | `{ screenId, screenName, theme, visible, locale, timeZone, contract }` | In answer to every `app:ready` |
| `shell:theme` | `{ theme }` | The theme changes, including when night mode starts or ends |
| `shell:visibility` | `{ visible }` | The app is shown or hidden in the shell, or the display turns off or on. Dimming doesn't count as hidden. |

`screenId` equals the `screen` parameter. `locale` is a BCP 47 tag (`en-US`), `timeZone` an IANA name (`America/New_York`), and `contract` a string (`"1.0"`). `locale` and `timeZone` are information only: an app's own configured time zone decides things like when a day ends.

**App → shell**

| type | payload | Meaning |
|---|---|---|
| `app:ready` | `{ id, version }` | The page has loaded and is listening. Send it on every page load, then repeat until `shell:init` arrives: every second for the first minute, then every 30 seconds. |
| `app:activity` | `{ }` | Someone is using the app. **Required:** the shell can't reliably see input inside an iframe. Send on the first input, then at most once every 10 seconds while input continues. Count only real input (`pointerdown`, `touchmove`, `wheel`, `keydown`), not `scroll` events or anything the app does by itself. |
| `app:badge` | `{ count, label? }` | Update this app's tile badge |
| `app:navigate` | `{ to: "home" }` or `{ to: "<app-id>" }` | Ask the shell to switch apps |
| `app:busy` | `{ busy }` | Hold off idle return and shell-initiated reloads while true (for example, mid-edit). It doesn't stop dimming or the display turning off. Send it only after `shell:init`. |

- **Busy limits:** the shell may ignore `busy` 5 minutes after it last changed from false to true; repeating `true` doesn't extend that. A new `app:ready` clears it.
- **Until `shell:init` arrives,** an embedded app uses its URL parameters, treats itself as visible, and stays usable. It doesn't switch to standalone behavior.
- **Failed loads:** after every page load in the frame, including navigation within the app, the shell expects `app:ready` within 15 seconds. If it doesn't arrive, the shell shows that the app isn't available and loads the app's entry path again, waiting longer each time. A late `app:ready` clears the message.

## 8. Security

**Network**

- **Local network only.** No port forwarding, and nothing exposed to the internet. Remote access, if ever needed, goes through a VPN or Home Assistant Cloud with two-factor authentication.
- **Accepted risk: plain HTTP.** The PIN stops casual use, not someone intercepting traffic on the home network. Guests should use an isolated guest network, and the PIN shouldn't be used anywhere else.
- **Accepted risk: one origin.** Every app at this origin, and every program on the server, is trusted with device control. Section 3's separation rules prevent accidents, not attacks. Don't add third-party apps here. Escape text that people enter, and load no scripts from other sites.

**Secrets and Home Assistant**

- **No secrets in the browser.** API tokens (including the Home Assistant token) stay server-side in the service that needs them, in untracked config files with `600` permissions. Browser pages talk only to their own app's backend.
- **Home Assistant access:** only the home screen's backend talks to Home Assistant, as a **non-admin "display" user**. The full Home Assistant interface is never embedded in the kiosk.
- **Allowlist:** the home screen's allowlist names every entity individually, including each shade, and lists the services allowed. Anything else an integration exposes is refused.
- **Out of scope by design:** door locks, security cameras and doorbells, alarm systems, and garage doors. No app may control or display them (Home Assistant domains `lock`, `camera`, `alarm_control_panel`, and garage-door `cover` entities). The home screen's allowlist must reject them even if they're configured.
- **The sun-blinds app's own camera** is the one exception, for detection only. The app must never show or serve its images through the proxy, or on any display or admin page. A separate developer preview, off by default, may run on the server's `127.0.0.1` only, on a port that the proxy doesn't route to.

**Access to pages and controls**

- **Admin pages** (any app) need their own login or PIN. These are pages that change how the app or system is set up. Display views don't need one, including those for editing everyday content, such as habits.
- **Device controls need an approved browser.** The household displays are approved at setup and get no prompt. Any other browser must enter a PIN before its first action, and then stays approved for 30 days. Viewing an app's status, such as whether the blinds automation is paused, doesn't need a PIN.
- **The home screen owns the PIN and the approvals.** Apps never store, check or infer them. Approval is per address, so a phone that uses both the server's name and its IP address enters the PIN for each.
- **How an app requires approval.** An app that controls devices checks every request except `GET` and `HEAD`, using a nested `handle` block. The main Caddyfile defines `device_access`, and unapproved requests never reach the app. The checked block contains only `import device_access` and `reverse_proxy`:

```caddy
redir /blinds /blinds/?{query} 308
handle_path /blinds/* {
	@changes not method GET HEAD
	handle @changes {
		import device_access
		reverse_proxy 127.0.0.1:8300 {
			header_up X-Forwarded-Prefix /blinds
		}
	}
	handle {
		reverse_proxy 127.0.0.1:8300 {
			header_up X-Forwarded-Prefix /blinds
		}
	}
}
```

- **Keep commands out of unchecked requests.** Because `GET` and `HEAD` aren't checked, they must never change anything. Don't accept commands over WebSockets, which start as a `GET`, and don't support method-override headers or parameters.
- **What an unapproved request receives:** HTTP 401 with `{"error": "device_access"}`, never a redirect. If the check itself is unavailable, the answer is a 5xx and access is refused; show that the action failed.
- **Send every changing request from script** (`fetch` or htmx), never as a plain form submission, which would replace the page with the 401 text. This includes the app's own admin login, which therefore needs the household PIN first.
- **The PIN page** is at `/access/?return=<path>`. After a 401, the app offers to enter the PIN, then navigates its own frame there. `return` is the URL-encoded path and query to come back to, such as `/blinds/?embedded=1&screen=other&theme=dark`. The PIN page resolves it as a URL and uses it only if the result is on its own origin. Otherwise it returns to the main screen, using `app:navigate` when embedded.
  - The page works inside the frame and standalone, takes `embedded`, `screen` and `theme` from `return`, and sends `app:ready` itself so the shell doesn't treat it as a failed load.
  - After a correct PIN, it returns to that path. The refused action isn't repeated; the person taps it again.
- **Reject requests from other sites.** The main Caddyfile accepts only this household's configured names and addresses, and rejects every other `Host`. For every request that changes something, apps also refuse an `Origin` header whose host and port don't match the `Host` header, including `Origin: null`. A request with no `Origin` is allowed: browsers always send one on these requests, so it comes from a script or another program, not a website. Don't send `Referrer-Policy: no-referrer`, which makes browsers hide the origin on form posts.

## 9. Resource budget

**Living room Pi 5, 4GB (server and display)**

| Component | Target average CPU | Target RAM |
|---|---|---|
| Operating system and desktop | — | about 400MB |
| Docker | ~0% | about 100MB |
| Home Assistant (Container) | under 10% | about 600MB max |
| Matter Server (only if needed) | under 5% | about 200MB |
| Sun-blinds app (camera and vision) | under 50% | under 1GB |
| Habit board | under 5% | about 200MB |
| Home screen backend | under 5% | about 150MB |
| Caddy | ~0% | about 50MB |
| Chromium kiosk (shell + one app) | — | about 700MB |

**Bedroom Pi 5, 1GB (display only).** Provisional until measured with the real shell:

| Component | Target RAM |
|---|---|
| Operating system and desktop | to be measured |
| Chromium kiosk (shell + one app) | about 550MB |
| Each app's page, within that | under 150MB |

**How to measure:** CPU is percent of one core, averaged over an hour with the display on. RAM is the summed PSS of a service's processes; for an app's page, it's how much Chromium's total PSS grows when the app loads in the shell. Each project measures its own usage on the real Pi and reports it.

**When to flag it:** for 10 minutes or more, `MemAvailable` stays under 500MB in the living room or 100MB in the bedroom (provisional), or CPU temperature stays over 75°C. The fallback for the living room is moving Home Assistant to a separate machine.

## 10. Conformance checklist for apps

- [ ] Serves `manifest.json`, `healthz` and, optionally, `badge` and `status`; answers health checks within 2 seconds
- [ ] Works under a configurable base path behind the reverse proxy, with the prefix stripped
- [ ] Allows same-origin framing; never breaks out of the frame
- [ ] Repeats `app:ready` until `shell:init`; sends `app:activity` for real input only; handles `shell:init`, `shell:theme` and `shell:visibility`
- [ ] Checks `event.origin` and `event.source` on every message
- [ ] Detects standalone pages with `window.parent`, not a timeout
- [ ] Carries `embedded`, `screen` and `theme` across navigation; every page's first paint uses the current theme
- [ ] Uses the `--home-*` theme tokens, with fallbacks; supports light, dark and night themes at 4.5:1 text contrast
- [ ] Works in the 72px-reduced viewport in portrait and landscape; on the 7" display, touch targets are at least 64px, body text 24px and all text 22px
- [ ] Holds at most one event stream, and closes it while hidden
- [ ] Recovers from an app restart and a server outage without a manual reload; never automatically repeats a request that changes something, apart from the one exception in section 3
- [ ] Prefixes cookies and browser storage with its app ID; uses no secure-context features, and no service workers when embedded
- [ ] Turns off its own kiosk, backlight, blanking and night-schedule features by deployment setting
- [ ] Listens on `127.0.0.1` only in this deployment; ships its Caddy snippet and systemd unit
- [ ] Installs its route with `install-app-route`, checks the exit status, and handles the command being missing
- [ ] Refuses a wrong `Origin` on requests that change something; changes nothing on a `GET`
- [ ] Protects its admin pages with their own login or PIN; escapes text that people enter; loads no scripts from other sites
- [ ] If it controls devices: checks every request except `GET` and `HEAD` with `import device_access`, takes no commands over WebSockets, sends commands only from script, and offers the PIN page after a 401
- [ ] Stays within its resource budget, measured on the Pi
- [ ] Has no secrets in the browser or the repo

## 11. Changelog

- **v1.0, 2026-12-28.** First frozen version. Changes from the draft:
  - **Messages:** added `app:activity`, and `visible` in `shell:init`. Removed `shell:night` and `nightMode`; night mode is the `night` theme. Hidden apps get all shell messages. Senders are checked by `event.source` as well as origin. Defined the limits of `app:busy`, and what happens when a page fails to load.
  - **Embedding:** `window.parent` replaces the 2-second timeout. `embedded`, `screen` and `theme` carry across navigation. Defined this household's screen IDs.
  - **Recovery:** apps retry reads and event streams, never commands, apart from one retry that the server can recognize as a duplicate. Each app holds at most one event stream, closed while hidden.
  - **Browser rules:** prefixed cookies and storage; no service workers when embedded; no secure-context features; no long-running scripts; no scripts from other sites.
  - **Manifest:** added the optional `status` endpoint and its states, a 2-second health timeout, and what counts as healthy. Apps that are down stay in the grid, greyed out.
  - **Layout and theme:** on the 7" display, touch targets are at least 64px, body text 24px and all text 22px. The night theme keeps readable contrast, and `theme.css` guarantees contrast for listed color pairs.
  - **Proxy:** defined prefix stripping, reserved app IDs, Caddy 2.6.2, `install-app-route`, `remove-app-route`, and how an app moves to its new address.
  - **Security:** a PIN for controlling devices from any browser other than the displays; viewing status is free. Added `Origin` and `Host` checks and the accepted risks. The sun-blinds app may use its own camera for detection, with a localhost-only developer preview.
  - **Shades:** moves by the sun-blinds app itself or by a PowerView schedule aren't manual overrides, and very small moves or moves close to a schedule may be missed.
  - **Scope:** sections 1, 8 and 9, and the screen names, apply only to this household's deployment. Each app provides its own on-screen keyboard.
  - **Budget:** defined how to measure, and added the operating system, Docker, Matter Server and the bedroom display.
- **v1.0 (draft).** Initial version.
