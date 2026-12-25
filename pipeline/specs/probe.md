# Probe schema (one schema for every preset, the stills check and the cover check)

A preset page opened with `?probe=1` (and `?t=<seconds>` for a video) writes ONE JSON list into `<pre id="probe">`:

```json
[{"id": "caption", "kind": "caption", "x": 90, "y": 1060, "w": 900, "h": 180, "font_px": 64}]
```

- `id`: the element's `data-probe` value (unique on the page).
- `kind`: `caption` (spoken-word captions), `text` (any other on-screen text) or `card` (a UI card or panel).
  Set with `data-probe-kind`; missing = `text`.
- `x`, `y`, `w`, `h`: the element's box in px of the 1080x1920 frame (`getBoundingClientRect`, rounded).
- `font_px`: the largest font size inside the element (the cover check scales it to grid size).
- Hidden elements (opacity 0, `display: none`, zero size) and elements with no text are left out.

A page that sees problems only the maker can fix writes, instead of the list, one object:

```json
{"error": "assets/scenes.js: shots 1 and 2 overlap (2 s to 3 s): shots must touch. phrase 4 is empty."}
```

All problems, one sentence each (scenes.js without `duration` fails the same way, before the page is opened). The storyboard or cover check then FAILS with that text (feedback for the maker);
it is never a machine error. The select kit reports: shots that do not start at 0, touch or end at `duration`, a
first shot without a card, a card whose `at` / `out` is outside its shot, more than 0.25 s with no card and no
caption, a field of the wrong type, a card too tall to fit, an empty or untimed phrase, and a caption too long for
two lines.

Who reads it: `tools/pipeline/checks.py` `chrome_rects` -> `parse_probe` (refuses anything else) ->
`check_storyboard` (every box inside the SAFE BOX of `instagram.md`) and `check_cover` (inside the 3:4 grid crop,
text big enough at grid size). The public kit ships it in `assets/probe.js` (video and `cover.html`).

A preset that cannot measure boxes sets `"probe": false` in `presets.json`: the box checks are skipped, the pace
and duration checks still run, and the release message says "boxes not measured".
