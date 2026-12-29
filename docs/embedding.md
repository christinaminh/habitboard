# Showing the board inside another page

Habitboard can run inside a home screen or dashboard, in a frame. The page around it then decides
about night, themes and the backlight, and the board follows. A board that is opened by itself works as
described in [screens](screens.md).

The rules for both sides are in the [display contract](display-contract.md). This page says how
Habitboard follows them.

## Serving it under a path

The page and the board should be at the same address, such as `http://server.local/` and
`http://server.local/habits/`. A reverse proxy does that. For [Caddy](https://caddyserver.com), import
[deploy/caddy/habits.caddy](../deploy/caddy/habits.caddy) into your site, and run Habitboard with

```yaml
host: 127.0.0.1
port: 8200
```

Any other proxy works if it sends `X-Forwarded-Prefix: /habits`, passes on `X-Forwarded-For`, and
does not buffer `/habits/api/v1/events`. It must also keep the `Host` header, because the board refuses
changes that seem to come from another website. It may keep the path in the address or leave it out. If it
cannot send the header, set `base_path: /habits` instead.

| Setting | What it does |
|---|---|
| `base_path` | The path in front of every address, if no proxy sends it |
| `trusted_proxies` | Which proxies to believe. This computer only, unless you change it |
| `frame_ancestors` | Which pages may show the board in a frame. The same address, unless you change it |
| `manage_displays` | `false` turns off the board's own night on every screen, also for the backlight helper |
| `keyboard_screens` | Screens in the home screen that have no keyboard, so the board shows its own |

Everything at one address can read the same browser storage and use the board as if it were the
person in front of it, so only put apps there that you trust.

### On your own devices, with deploy.sh

These go in `deploy.local.env`:

| Setting | What it does |
|---|---|
| `HOME_SCREEN=yes` | Runs the board on `127.0.0.1:8200` and installs the snippet with the home screen's `install-app-route`. If that command is missing, it warns and leaves the board's address alone. |
| `MANAGE_DISPLAYS=no` | Sets `manage_displays: false`. `./deploy.sh kiosks` then removes the kiosks instead of installing them. |
| `KEYBOARD_SCREENS=kitchen,hallway` | Sets `keyboard_screens` |

`HOME_SCREEN=yes` changes the board's address as soon as the command exists, so displays that still use
the old one lose the board. Set `MANAGE_DISPLAYS=no` only once the home screen looks after every
display, or they stay lit at night.

## Embedding it

Show `/habits/?embedded=1&screen=kitchen` in an `<iframe>`.

- `screen` is a screen in **Settings → Screens**, by the last part of its address. It sets who is shown
  first and how soon the board goes back to that. A name that is not there shows everyone.
- `theme` is `light`, `dark` or `night`. Every page starts in it, so a dark room never lights up.
- `embedded=1` tells the server that the page is in a frame, for the theme and the keyboard.

The board passes these on to each page it opens, and keeps `theme` up to date. In a frame it never uses
its own night, even before the page around it answers.

## Addresses for the page around it

| Address | Answer |
|---|---|
| `/habits/manifest.json` | Name, icon and the addresses below |
| `/habits/healthz` | `{"status": "ok"}` |
| `/habits/badge` | `{"count": 3, "label": "3 habits left today"}`, or `{"count": 0}` |

The badge counts open check marks for everyone together. A shared habit that two people still have to
do counts twice.

## Messages

| The board gets | What it does |
|---|---|
| `shell:init` | Uses `screenId`, `theme` and `visible`. The language and time zone come from the household's settings. |
| `shell:theme` | Changes its colors. With `night`, nothing moves. |
| `shell:visibility` | While hidden, stops drawing and closes its connection. Afterwards it catches up. |

| The board sends | When |
|---|---|
| `app:ready` | A page has loaded. Every second until `shell:init` arrives, and every 30 seconds after a minute. |
| `app:badge` | The number of open check marks changes |
| `app:busy` | Someone starts or stops typing, dragging, answering a question, or has changes to save |
| `app:activity` | Someone touches the board or types, at most once every 10 seconds |

It never sends `app:navigate`. While embedded, links to studies are plain text, because they would lead
out of the frame.

## Colors

The board loads `/shared/theme.css` when it is embedded, and uses the `--home-*` names from it. The names
and their usual values are at the top of
[base.css](../src/habitboard/web/static/base.css). Every one is optional, and so is the file.
The board sets `data-home-theme` to `light`, `dark` or `night` on its `<html>`. In the dark theme it
uses lighter versions of people's own colors, and at night darker ones.

In a frame, no words are smaller than 22 px and nothing to touch is smaller than 64 px if the page asks
for a text size of 24 px. On a phone, with 16 px, they are at least 16 px and 48 px.

## Raspberry Pi displays

If the home screen looks after the displays, do not install the
[kiosk helper](screens.md#raspberry-pi-kiosk), which also controls the backlight. To keep the kiosk but
leave the backlight alone, install it with `--no-backlight`. If the kiosk is already there, remove it as
described on that page.

## Trying it out

[examples/shell](../examples/shell) is a minimal home screen with buttons for the theme, night and
hiding. With Caddy installed, and from a copy of the repository:

```sh
uv run habitboard --demo --port 8200
cd examples/shell && caddy run   # In a second terminal
```

Then open <http://localhost:8000>. In the console, `received` lists what the board has sent. Add
`?silent` to see what the board does until a home screen answers, and `?night` to start at night.
