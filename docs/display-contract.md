# Home Display Contract — v1.0 (draft)

This contract defines how apps plug into the **home screen shell** (the launcher) on our household touchscreens. Every app that appears on the displays follows it. It applies to the home screen itself, the habit board, the sun-blinds app, and any future apps.

- **Owner:** the home screen project. It keeps the canonical copy at `docs/display-contract.md` in its repo.
- **Other repos:** each keeps a copy at `docs/display-contract.md`. When the contract changes, I'll give each agent the new version.
- **Versioning:** semantic versioning. Minor versions only add optional things; breaking changes need a major version, and apps declare which version they support in their manifest (section 4).
- **No secrets.** This document contains no hostnames, tokens or personal details, so it's safe to include in the public habit board repo.

---

## 1. Topology

```
Living room Pi (server)                      Bedroom Pi (thin client)
┌────────────────────────────────────┐        ┌──────────────────────────┐
│ Chromium kiosk → http://localhost/ │        │ Chromium kiosk →         │
│                                    │        │ http://<server>/?screen=bedroom
│ Reverse proxy (Caddy) on :80       │◄───────┤                          │
│   /          → home screen         │        └──────────────────────────┘
│   /habits/   → habit board         │
│   /blinds/   → sun-blinds app      │        Phones/laptops on the LAN can
│   /shared/   → shared theme assets │        open the same URLs (admin pages).
│                                    │
│ Home Assistant :8123 (LAN, own auth;│
│   used server-side by home screen, │
│   never embedded in the kiosk)     │
└────────────────────────────────────┘
```

- **One origin.** All display apps are served through the reverse proxy on the server, at one origin with a path prefix each. This keeps embedding same-origin and simple.
- **Each app is its own service,** with its own repo, systemd unit and deploy. Each app listens on `127.0.0.1:<port>` only; the reverse proxy is the only thing on port 80.
- **Reserved ports:**

| Service | Internal port | Public path |
|---|---|---|
| Home screen | 8100 | `/` |
| Habit board | 8200 | `/habits/` |
| Sun-blinds app | 8300 | `/blinds/` |
| Future apps | 8400, 8500, … | `/<app-id>/` |
| Home Assistant | 8123 (its own, LAN) | not proxied |

- **Proxy routes are drop-in snippets.** Each app's repo ships a Caddy snippet (for example `deploy/caddy/<app-id>.caddy`) that its deploy installs into `/etc/caddy/apps.d/`, then reloads Caddy. The home screen repo owns the main Caddyfile, which imports `apps.d/*.caddy`, and owns `/` and `/shared/`. Adding an app never requires editing another app's repo.

## 2. Ownership: who does what

| Responsibility | Owner |
|---|---|
| Kiosk browser setup and autostart on every display | Home screen |
| Navigation (home button, app switching, idle return to the default app) | Home screen |
| Screen profiles (living room, bedroom), default app per screen | Home screen |
| Night mode schedule and **hardware backlight control** | Home screen |
| Theme (light, dark, night) and shared design tokens | Home screen |
| Smart home device controls (via Home Assistant) | Home screen |
| Each app's own features, data and admin pages | That app |

When an app runs **embedded in the shell**, it must not do anything the shell owns: no kiosk or fullscreen setup, no backlight control, no screen-blanking changes, and no independent night-mode schedule. When an app runs **standalone** (for example, the open-source habit board in someone else's home), it may keep its own versions of these features.

## 3. Embedding rules

- **The shell loads apps in an iframe** at the app's entry path, for example `/habits/?embedded=1&screen=bedroom`.
- **Path prefix:** apps must work under a configurable base path (for example `/habits/`). Generate every link, asset URL, API call and event stream relative to it, and honor `X-Forwarded-Prefix` from the proxy.
- **Framing:** allow framing by the same origin (`Content-Security-Policy: frame-ancestors 'self'`). Don't send `X-Frame-Options: DENY`.
- **Don't break out of the frame:** no `window.open`, `target="_blank"` links, Fullscreen API, `alert`/`confirm`/`prompt` dialogs, or top-level navigation. Use in-app dialogs instead.
- **Survive reloads:** the shell may reload or unload an app at any time (idle return, night mode, memory pressure). Keep state on the server or in the URL, never only in page memory.
- **Be cheap when hidden:** when the app isn't visible (shell visibility message, or `document.visibilityState`), pause animations, polling and heavy work. Keep only lightweight event streams open.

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
  "embeddable": true,
  "orientations": ["portrait", "landscape"],
  "contract": "1.0",
  "version": "0.3.0"
}
```

- Paths are relative to the app's base path. `icon` is an SVG that reads well at 48–96px on light and dark backgrounds.
- `health`: `GET` returns HTTP 200 with `{"status": "ok"}` when healthy. The shell greys out a tile whose app is down.
- `badge` (optional): `GET` returns `{"count": 3, "label": "3 habits left today"}` or `{"count": 0}`. The shell polls it at most once a minute, and also accepts badge updates by message (section 7).
- The shell keeps the list of apps to show, and their order per screen, in its own config. It includes only apps whose manifest loads and whose `contract` major version it supports.

## 5. Screen space and layout

- **Target displays:** Raspberry Pi Touch Display 2, 7", 720×1280, portrait by default. Apps must also work in landscape, and on phones and tablets from about 5" to 10".
- **Reserved space:** the shell reserves a navigation bar along the bottom edge in portrait (the left edge in landscape) of **72 CSS px**. The app gets the rest of the iframe; it must not assume anything else about the size.
- **Touch first:** touch targets at least **48×48 CSS px** (prefer 56+ for primary actions), no hover-only interactions, no tiny text (body text 18px or more on the 7" display), and no pinch-zoom or text selection in board views.
- **Light pages:** the bedroom display has 1GB RAM. Keep pages light: no heavy front-end frameworks unless justified, few web fonts, and no large images.

## 6. Theme tokens

The shell serves `/shared/theme.css`, which defines CSS custom properties for the current theme. Embedded apps load it, and must ship the same variable names with their own fallback values for standalone use.

```css
:root {
  --home-font-family: system-ui, sans-serif;
  --home-font-size-base: 18px;
  --home-radius: 16px;
  --home-space: 8px;            /* spacing unit; use multiples */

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
```

- **Themes:** `light`, `dark` and `night`. The shell sets `data-home-theme="<name>"` on its own root and tells apps by message (section 7). Apps set the same attribute on their own `<html>` element.
- **Night theme:** very dim, low-contrast warm colors, no bright whites, minimal motion.
- **Accessibility:** never rely on color alone to show state, and keep text contrast at WCAG AA or better in the light and dark themes.

## 7. Messages between the shell and apps (`postMessage`)

All messages use this envelope:

```json
{ "protocol": "home-display", "version": 1, "type": "<type>", "payload": { } }
```

- Always check `event.origin` equals the page's own origin. Ignore anything else, and ignore unknown `type`s (for forward compatibility).

**Shell → app**

| type | payload | When |
|---|---|---|
| `shell:init` | `{ screenId, screenName, theme, nightMode, locale, timeZone, contract }` | After the app sends `app:ready`, and again when it reconnects |
| `shell:theme` | `{ theme }` | Theme changes |
| `shell:night` | `{ active }` | Night mode starts or ends |
| `shell:visibility` | `{ visible }` | The app is shown or hidden in the shell |

**App → shell**

| type | payload | Meaning |
|---|---|---|
| `app:ready` | `{ id, version }` | The app has loaded and is listening |
| `app:badge` | `{ count, label? }` | Update this app's tile badge |
| `app:navigate` | `{ to: "home" }` or `{ to: "<app-id>" }` | Ask the shell to switch apps |
| `app:busy` | `{ busy }` | Don't run idle-return while true (for example, mid-edit). Keep it short; the shell may ignore it after 5 minutes. |

- **Standalone fallback:** if no `shell:init` arrives within about 2 seconds of `app:ready`, the app assumes it's standalone and uses its own settings.
- **Screen identity** also arrives as the `screen` query parameter, so the server side can use it too.

## 8. Security

- **Local network only.** No port forwarding, and nothing exposed to the internet. Remote access, if ever needed, goes through a VPN or Home Assistant Cloud with two-factor authentication.
- **No secrets in the browser.** API tokens (including the Home Assistant token) stay server-side in the service that needs them, in untracked config files with `600` permissions. Browser pages talk only to their own app's backend.
- **Home Assistant access:** only the home screen's backend talks to Home Assistant, as a **non-admin "display" user**, through an **allowlist** of entities and services in config. The full Home Assistant interface is never embedded in the kiosk.
- **Out of scope by design:** door locks, cameras and doorbells, alarm systems, and garage doors. No app may control or display them (Home Assistant domains `lock`, `camera`, `alarm_control_panel`, and garage-door `cover` entities). The home screen's allowlist must reject them even if they're configured.
- **Admin pages** (any app) need their own login or PIN. The display views don't.

## 9. Resource budget (living room Pi 5, 4GB)

| Component | Target average CPU | Target RAM |
|---|---|---|
| Home Assistant (Container) | under 10% | about 600MB max |
| Sun-blinds app (camera and vision) | under 50% of one core | under 1GB |
| Habit board | under 5% | about 200MB |
| Home screen backend | under 5% | about 150MB |
| Caddy | ~0% | about 50MB |
| Chromium kiosk (shell + one app) | — | about 700MB |

Each project measures its own usage on the real Pi and reports it. If the total leaves less than about 500MB free, or CPU temperature regularly goes over 75°C, flag it. The fallback is moving Home Assistant to a separate machine.

## 10. Conformance checklist for apps

- [ ] Serves `manifest.json`, `healthz` and, optionally, `badge` under its base path
- [ ] Works under a configurable base path behind the reverse proxy
- [ ] Allows same-origin framing; never breaks out of the frame
- [ ] Sends `app:ready`; handles `shell:init`, `shell:theme`, `shell:night` and `shell:visibility`; falls back to standalone mode
- [ ] Uses the `--home-*` theme tokens, with fallbacks; supports light, dark and night themes
- [ ] Works in the 72px-reduced viewport in portrait and landscape; touch targets at least 48px
- [ ] Doesn't touch the kiosk, backlight or screen blanking when embedded
- [ ] Listens on `127.0.0.1` only, and ships its Caddy snippet and systemd unit
- [ ] Stays within its resource budget, measured on the Pi
- [ ] Has no secrets in the browser or the repo
