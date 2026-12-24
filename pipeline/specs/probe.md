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

Who reads it: `tools/pipeline/checks.py` `chrome_rects` -> `parse_probe` (refuses anything else) ->
`check_storyboard` (every box inside the SAFE BOX of `instagram.md`) and `check_cover` (inside the 3:4 grid crop,
text big enough at grid size). The public kit ships it in `assets/probe.js` (video and `cover.html`).

A preset that cannot measure boxes sets `"probe": false` in `presets.json`: the box checks are skipped, the pace
and duration checks still run, and the release message says "boxes not measured".
