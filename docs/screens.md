# Screens

Any device with a modern browser can show the board: open the server's address on it, and choose
**Set up this device as a screen**. A phone or computer does not need to be a screen.

Under **Settings → Screens**, each screen has its own name, what it usually shows, how soon it goes
back to that after a touch, and what it does at night.

A screen that was already open during setup adds itself, named after its address: `/screen/kitchen`
becomes Kitchen.

## Typing on a wall screen

A Raspberry Pi kiosk shows its own keyboard when you touch a text field. For another touchscreen without
one, open the board on it once with `?keyboard=on` at the end of the address. `?keyboard=off` turns it
off again. Phones and tablets use their own keyboard.

A wall screen that was logged in to the settings logs out when nobody touches it for a while.

## Night

Inside a [home screen](embedding.md), that page decides instead. If something else looks after the
displays, set `manage_displays: false` in the [server's settings](../config.example.yaml).

| Setting | What happens |
|---|---|
| Stay as it is | Nothing |
| Dim it | Dark colors, dimmed. Touching a habit marks it as usual and brightens the screen. |
| Turn it off | Black. The first touch only wakes it, so nothing is marked by accident in the dark. |

A new screen dims from 22:00 to 07:00. A woken screen has dark colors, and goes back to being dim or
off as soon as it goes back to what it usually shows. The hours are in the household's time zone. If
the start and end are the same, it is always night, which is also a way to try it out.

On a tablet, "off" is a black page. Its own backlight stays on unless the tablet turns it off.

## Raspberry Pi kiosk

On Raspberry Pi OS (64-bit, Desktop), log in as the desktop user and run this from a copy of the
repository. It opens the screen's address full-screen whenever the Pi starts.

```sh
helpers/pi/kiosk/install-kiosk.sh --url http://server.local:8080/screen/kitchen
systemctl --user restart habitboard-kiosk
```

If the server is not on yet, the kiosk waits for it.

A display with a backlight that Linux can control, such as the Raspberry Pi Touch Display 2, also
turns its backlight down or off at night. A small separate program, `habitboard-backlight`, does
this. It takes up to 30 seconds to notice new settings, needs no root, and puts the brightness back
in the morning. Add `--no-backlight` to leave the backlight alone.

To remove both, run `helpers/pi/kiosk/uninstall-kiosk.sh`. It leaves the touch settings in
`~/.config/labwc/rc.xml`, because other programs may use them. The file from before is next to it, as
`rc.xml.before-habitboard`.

## When a screen loses its connection

It says so, and since when. It keeps showing the last board, but taps are not saved until it is back.
It reconnects by itself, trying at least every 30 seconds, and then shows the newest board.
