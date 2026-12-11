# Stream Mode

> **Note**: This document was written by Claude, from a design worked out with jcsmithga.

Stream Mode is the rangefinder in a window of its own, made for a stream to capture:
one hole at a time, NES-styled, with nothing of the site around it and controls that
show only while the mouse is over the window. The rangefinder page and a seed's yardage
book each have a Stream Mode button, which opens it at the hole they show.

Code: `server/templates/stream.html` and `stream_settings.html`,
`server/static/rangefinder/stream.js`, `stream_settings.js`, `settings.js` and
`stream.css` beside them, the routes in `server/routes/site.py` (`/rangefinder/stream`
and `/rangefinder/stream/settings`)
and `server/routes/seed_pages.py` (`/h/<id>/book/stream`), and the strings in
`server/strings/stream.toml`.

## The window

- **One window.** The button opens the page with `window.open` under one name, so a
  second click brings that window to the hole the page shows rather than opening
  another. It first opens at 600 by 1000 pixels, which holds a hole's width at 3x; the
  person streaming can resize it, and the frame follows. The window saves its size
  with the settings once a resize settles, and opens at that size after (browsers
  forget the size of a window a page opens); Restore defaults keeps it.
- **Its own page.** `stream.html` does not extend `base.html`: no nav, no footer and no
  Pico, so a window capture holds only the hole. It reads the same metadata as the page
  that opened it (`/rangefinder/metadata.json` or `/h/<id>/book.json`) and the same
  address parameters (`course` and `hole`, a loose community hole by its slug).
- **The font** is Press Start 2P, vendored under `server/static/fonts/` with its
  license (SIL OFL 1.1), in the latin and latin-ext subsets (`server/static/VENDORED.md`).
  The yardage labels are drawn on a canvas, so the script waits for the font before
  drawing.

## The header

| Line | Rangefinder | Yardage book |
|---|---|---|
| Game | The course's `rom`: NES Open or Mario Open; a community course or author's holes are a community hole | The hole's `source.rom`; none is a community hole |
| Hole, par, yards | The hole's number on its course, its par and distance | Its number in playing order, its par and distance |
| Origin | A course's name and the hole's number (`Japan 17`); an author's loose hole, author and name | `source`: course and number for a vanilla hole, else author and name |
| Wind | None | The tee shot's, as the book shows it |

A vanilla course's `rom` is added by `vanilla_courses` in `server/rangefinder.py`; a
book hole's `source` by `hole_source` in `server/yardage_book.py`, from what the seed
stored (`docs/yardage_book.md`).

## The hole

- **The zoom stays put from hole to hole**: 2x, 3x or 4x, 3x to start, so a hole's
  tiles are the same size on stream whichever hole is shown. The frame keeps its size,
  and the hole sits in it.
- **Where a hole sits.** One narrower than the frame is centered across it, and one
  shorter sits on its bottom edge, so the tee box is always low in the frame. One
  bigger opens with its foot on the frame's bottom edge, which shows the whole tee box
  and the rough below it, and scrolls no further than its own edges.
- **Scrolling and zooming.** The wheel scrolls up and down, Shift+wheel sideways, and
  Ctrl+wheel zooms a step, keeping the spot under the mouse where it is; the window's
  wheel listener is not passive, so neither the page nor the browser's own zoom moves.
  The - and + buttons zoom around the frame's center.
- **Measuring** works as on the rangefinder (`MeasurementState`, `measure.js`): a click
  adds a point, a right-click clears them, and the next leg follows the mouse in gold.
  Each leg's label is the game's text box, and the total sits at the window's foot,
  both in whole yards.
- **Keys**: Left and Right change hole, G shows the green, Shift+H the help and Shift+S the settings.
- **The green** replaces the hole in the frame at 2x, with the first pin's flag on the
  rangefinder and the seed's pin in a book, and an X above its top-left corner goes
  back to the hole. On the rangefinder's holes, which have several pins each, Left
  and Right step through the pins while the green shows, as on the rangefinder page,
  and a line under the green says which pin shows; a seed's hole has its one pin, so
  there they still change the hole.

## The controls and the settings

The controls show only while the mouse is over the window, faint until the mouse is on
one: the hole and zoom buttons at the map's top right, and the ? and a cog at its
bottom right. The ? shows how to use the window, as does Shift+H, which holds the help
open until pressed again, Escape or a click anywhere (which then does nothing else). The cog, or Shift+S, opens the settings in a window
of their own
(`/rangefinder/stream/settings`, `stream_settings.html` and `stream_settings.js`), so
the Stream Mode window stays in view beside them and shows each change as it is made.
Either set of buttons can be hidden and the settings still reached by the keys; while
the ? and cog are hidden, the settings window says so under their checkbox.

Every change is saved as it is made, in the browser's local storage under
`golf-stream-settings`, and the Stream Mode window follows that storage (the browser's
`storage` event), so the two need nothing else between them; Save saves again, for
peace of mind, and says so for a moment. Restore defaults asks first, then puts every
setting back. A setting that is missing or out of range in storage falls back to its
default, and the defaults are the window as first built. `rangefinder/settings.js` holds
the defaults and the loading and saving both windows share.

| Setting | What it changes |
|---|---|
| Sections | The order of the header, the hole and the total, and whether the header and the total show |
| Hole number on the map | The hole's number in the map's top-left corner, which stays put as the hole scrolls; off to start, for a window shown without its header |
| Total on the map | The route's total yards in the map's bottom-left corner, once a point is placed; off to start |
| Top buttons, bottom buttons | Whether the hole and zoom buttons, and the ? and cog, show, and their size by a percentage |
| Header text, total text | Each box's text, by a percentage |
| Label text, line | The yards written on each leg, and the route's thickness, in pixels |
| Colors | The borders, the main text, the quieter text (the game, the origin, the total's label), the par, the route, the next leg, and the background behind the boxes |

The settings window keeps one size and the NES colors whatever they are set to, since
only the streamer sees it. stream.js sets the settings on the Stream Mode window's
section as custom properties and data attributes, which stream.css reads; the route's
settings are read as it is drawn.

A window captured in OBS as a Browser Source rather than a Window Capture keeps its own
browser storage, so it has settings of its own.

## Not yet

- The hole opens on its image's foot rather than on its tee box, which the metadata
  does not give; on the holes looked at, the tee box sits within a few rows of the foot.
