# Showing the board inside another page

Habitboard can run inside a home screen or dashboard, in a frame. The page around it then decides
about night, themes and the backlight, and the board follows. This is off unless you use it: a board
that is opened by itself works as described in [screens](screens.md).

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
does not buffer `/habits/api/v1/events`. It may keep the path in the address or leave it out. If it
cannot send the header, set `base_path: /habits` instead.

| Setting | What it does |
|---|---|
| `base_path` | The path in front of every address, if no proxy sends it |
| `trusted_proxies` | Which proxies to believe. This computer only, unless you change it |
| `frame_ancestors` | Which pages may show the board in a frame. The same address, unless you change it |

Everything at one address can read the same browser storage and use the board as if it were the
person in front of it, so only put apps there that you trust.

### Installing the Caddy snippet with deploy.sh

Set `CADDY=/etc/caddy/apps.d/habits.caddy` in `deploy.local.env`. After installing the server,
`deploy.sh` copies the snippet there, lets Caddy check it, and reloads Caddy. If Caddy refuses it, the
file from before comes back. This needs `sudo` without a password for these commands, which
`/etc/sudoers.d/` can allow. Otherwise, copy the file yourself once. It rarely changes.

## Embedding it

Show `/habits/?embedded=1&screen=kitchen` in an `<iframe>`.

- `screen` is a screen in **Settings → Screens**, by the last part of its address. It sets who is shown
  first and how soon the board goes back to that. A name that is not there shows everyone.
- `embedded=1` promises that the page will send `shell:init`. The board then never uses its own night
  settings, and repeats `app:ready` every 2 seconds until it gets an answer.

Without `embedded=1`, the board works by its own settings, even in a frame. If `shell:init` arrives, it
follows that page from then on.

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
| `shell:init` | Uses `screenId`, `theme`, `nightMode` and `keyboard`. The language and time zone come from the household's settings. |
| `shell:theme` | Changes its colors |
| `shell:night` | Uses the night colors while `active` is true, with nothing moving |
| `shell:visibility` | While hidden, stops moving and drawing. It stays connected and keeps the badge right. |

| The board sends | When |
|---|---|
| `app:ready` | It has loaded |
| `app:badge` | The number of open check marks changes |
| `app:busy` | Someone starts or stops typing, dragging, answering a question, or has changes to save |
| `app:activity` | Someone touches the board or types, at most once a second |

It never sends `app:navigate`. While embedded, links to studies are plain text, because they would lead
out of the frame.

### Where the contract leaves room

The contract is a draft. Until it settles these points, Habitboard does the following:

- **Night** is on if `shell:night` or `nightMode` says so, or if the theme is `night`. `nightMode` can be
  `true` or `{"active": true}`.
- **`app:activity`** is an addition. The page around the board cannot see touches inside a frame, but
  needs them to wake up a dark display or to know when nobody is there.
- **`keyboard`** in `shell:init` is an addition too. `true` shows the board's own keyboard for text
  fields, for displays without one.

## Colors

The board loads `/shared/theme.css` when it is embedded, and uses the `--home-*` names from it. The names
and their usual values are at the top of
[base.css](../src/habitboard/web/static/base.css). Every one is optional, and so is the file.
The board sets `data-home-theme` to `light`, `dark` or `night` on its `<html>`.

## Raspberry Pi displays

If the home screen looks after the displays, do not install the
[kiosk helper](screens.md#raspberry-pi-kiosk), which also controls the backlight. To keep the kiosk but
leave the backlight alone, install it with `--no-backlight`.

## Trying it out

[examples/shell](../examples/shell) is a minimal home screen with buttons for the theme, night and
hiding. With Caddy installed, and from a copy of the repository:

```sh
uv run habitboard --demo --port 8200
cd examples/shell && caddy run   # In a second terminal
```

Then open <http://localhost:8000>. In the console, `received` lists what the board has sent. Add
`?silent` to see a home screen that does not answer, and `?plain` to leave out `embedded=1`.
