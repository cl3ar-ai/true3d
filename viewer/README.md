# True 3D sheet viewer (checked draft)

**Status: untested in a browser.** The layout maths was checked line by line against `tools/true3d_sheet.py`, and the script passes `node --check` (syntax only). Nobody has opened it with a real sheet yet: do that before relying on it.

`viewer.html` is one file with no dependencies (plain 2D canvas). It shows a True 3D sheet the way a game would: a flat picture that swaps to the tile taken from the nearest angle as you turn.

## Use

1. Make a sheet: `python tools/true3d_sheet.py make <views dir> <out prefix>`. This writes `<prefix>_sheet.png`, `<prefix>_sheet_depth.png` and `<prefix>_sheet.json`.
2. Open `viewer.html` in a browser (double-click; no server needed, nothing is uploaded).
3. Pick `<prefix>_sheet.png` and `<prefix>_sheet.json` with the two file buttons, or drop them on the page. If the depth sheet is dropped along with the colour sheet, it is skipped.

| Control | What it does |
|---|---|
| Drag left / right | Turns the object as if you held it (drag right = yaw goes down). The window's width is one full turn. |
| Drag up / down | Changes the elevation, between the sheet's lowest and highest row. Drag down to look from higher up. |
| Arrow keys | One yaw column or one elevation row at a time. |
| Mouse wheel | Zoom. |
| Sampling | `nearest` (whole-number scale when the tile is smaller than the window) or `linear` (browser smoothing). |
| Blend the two nearest yaw tiles | Mixes the two neighbouring columns by how far you are between them. |
| Mark the centre | Draws a cross at `centre_in_tile` from the JSON. |

## How it reads the sheet (matches `tools/true3d_sheet.py`)

- JSON keys used: `columns`, `rows`, `tile` ([width, height] in pixels), `elevation_degrees` (one per row), optional `format` (`"true3d-sheet"`) and `centre_in_tile` (fractions from the tile's top left).
- Tile (column c, row r) starts at pixel `(c * tile[0], r * tile[1])`. No flips: rows run top to bottom in the order of `elevation_degrees` (default -15, 10, 35, so the lowest camera is the TOP row).
- Column `k` is the camera `360 * k / columns` degrees round the object; column 0 is the front, and each next column moves the camera to the object's left (the camera's own right), so the object's front slides to the left of the picture as the column number rises.
- Shown column = `round(yaw / step) mod columns` (same as `preview`); with the blend switch, columns `floor(pos)` and the next one with weights `1 - w` and `w` (same columns and weights as `preview --blend`).
- Shown row = the row whose elevation is nearest; rows are never mixed.

## Limits

- Colour sheet only; the depth sheet is not used. No parallax correction.
- The blend mixes colour weighted by alpha (premultiplied). `true3d_sheet.py preview --blend` mixes the straight RGBA values, so pixels at the outline can differ slightly from the preview GIF.
- Linear sampling is the browser's own smoothing, not a game engine's bilinear filter.
- `docs/ENGINES.md` has no rule for a web viewer; it only describes the sheet as N yaw x 3 elevation tiles with a JSON layout, which this viewer follows (it reads the row count from the JSON instead of assuming 3).
