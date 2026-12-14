# Changelog

What changed in True 3D, newest first. Entries are grouped by release tag, then by date.
Bench scores are the set score (0 to 100) on the maintainers' own model list and only compare with each other.

## Unreleased (after v0.1.1)

### 2026-12-13

Added
- Bench: a judge (`bench/bench.py`) that builds each model from its 16 pictures and scores it against 24 held-out pictures of the real model,
  and a round script (`bench/round.py`) for trying changes. A change is kept only if the set score is not lower and no model drops by more
  than 1.0.
- Pictures only (first version): `tools/pictures_to_set.py` builds a set from 16 named pictures with no model and no depth
  (outline carving, depth from the carved solid).
- Artist guide (`docs/HOW_IT_WORKS.md`) and FAQ (`docs/FAQ.md`).
- Engine drafts for Godot, Unity and Unreal Engine (not tested in the engines; the tile maths is checked by small scripts).
- A one-file web viewer (`viewer/viewer.html`).
- Tests that run without a graphics card (`tests/`).

Changed
- Build quality, set score 94.847 to 97.987 over four kept changes:
  - a pixel-exact outline test in the ray walk (on by default, `SL_TRIM=0` turns it off): 94.847 to 97.134;
  - colour sampled from the 4 nearest pixels instead of one: 97.134 to 97.180;
  - the outline trim also drops hits that stand in front of the depth the pictures show: 97.180 to 97.765;
  - in paint-once mode, colour is a blend weighted toward the pictures that face the surface: 97.765 to 97.987.
- Round script: a change holds only the changed source files, and each proposal is merged three ways onto the current tools.

Fixed
- Models stored on long paths now open.
- Small fixes to one of the earlier engine drafts.

## v0.1.1 (tag of 2026-12-13)

### 2026-12-13

Added
- Installer: per user, asks before each download, makes its own Python environment, comes with an uninstaller. The app now finds Blender and its
  own Python by itself.
- Release packer: a zip and a self-extracting setup file.
- README pictures (a free skeleton model) and measured figures for the sheet.
- Author notice in the source files, README author section, CITATION.cff, window footer.

Changed
- App window: one theme, a status line, progress, tooltips, and a preview with play/pause and a scrubber (run and checked on screen).

Fixed
- Skeleton finder: short legs are found, and gaps above the arms (horns) are no longer taken for arms.

### 2026-12-11

Added
- First public copy: the app that builds an object from 16 pictures.
- README, engine notes (`docs/ENGINES.md`) and an every-side sheet export (`tools/true3d_sheet.py`).
- Two draft card components for game platforms, drawing a sheet as a camera-facing card (untested; see `engines/`).
  A sheet is never wider than 4096 px.
- MIT licence.
