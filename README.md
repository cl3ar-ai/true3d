# True 3D

**A 3D object built from pictures, not triangles.**

![16 pictures in, one object out](docs/readme_banner.gif)

True 3D takes 16 pictures of a figure from all round (front, back, sides, the corners, from above, from below), each with its depth, and builds one solid, painted object out of them. You can turn it, re-skin it by painting over the pictures, rig it, and export it for a game. There is no mesh to model, unwrap or texture.

> Status: early. It runs on Windows with an NVIDIA card. It draws pictures and clips today; real-time drawing inside a game goes through the sheet export below.

## What it does

| | |
|---|---|
| **Build** | Give it a 3D model (`.glb`). It takes the 16 named pictures with Blender and builds the object from them. |
| **Skin** | Open the 16 pictures in any paint program (or an image AI), paint over them, and build again. Angles you did not touch are toned to match the ones you did. Every spot on the object takes its colour from one fixed picture, so the paint does not swim when the object turns. |
| **Rig** | A skeleton is found from the object's own shape. A free motion-capture file (BVH) drives it. Hands can be built as their own object and get five rigged fingers. A cloak can be split off by its colour and moved as cloth. |
| **Export** | One PNG sheet of the object seen from many angles, a matching depth sheet, and a small JSON. This is the standard impostor card that Unreal, s&box and Garry's Mod can draw with two triangles. See [docs/ENGINES.md](docs/ENGINES.md). |

## How it works

![16 pictures, one solid, painted once, a sheet for games](docs/readme_pipeline.png)

1. **Pictures.** 16 orthographic pictures, 1024 x 1024, flat colour (no baked light), each with a 16-bit depth picture and its camera.
2. **Solid.** The pictures carve a 512 x 512 x 512 grid: a cell stays only if every picture agrees something is there (space carving, Kutulakos and Seitz 2000, with depth).
3. **Draw.** One ray per screen pixel walks the grid to the first solid cell.
4. **Paint.** That point is coloured from the first picture, in a fixed order, that sees it squarely. The colour is the picture's exact pixel, never a blend.
5. **Move.** Parts of the solid get their own bend of space. The ray walks the bent space; the pictures stay as they are.

## For games: one sheet, a flat card

![one sheet, 48 angles](docs/sheet_explainer.gif)

`tools/true3d_sheet.py` draws the object from 16 angles at 3 heights onto one PNG (never larger than 4096 px a side), with a matching depth sheet and a small JSON that says how the sheet is laid out. A game shows the tile nearest the camera's angle on a card that faces the camera. Drafts for [s&box](engines/sbox) and [Garry's Mod](engines/gmod) are in `engines/`; they are untested in those engines.

Measured on the skeleton above: the sheet is 4032 x 1392 px, 3.3 MB on disk, 5.6 MB of video memory when block-compressed (22.5 MB if not), and takes 15 seconds to make. It is drawn with 2 triangles. Be aware that a light model can be cheaper than its sheet: this skeleton is only 5,934 triangles and 4.9 MB as a `.glb`. The sheet pays off for heavy models (one figure used in testing has 3.1 million triangles in a 102 MB file), and it steps between angles instead of turning smoothly.

## The window

![the app window](docs/window.png)

## Run it

You need Windows, an NVIDIA card, [Blender](https://www.blender.org/) (for taking pictures of a model), and Python 3.11 with PyTorch (CUDA), NumPy, Pillow and SciPy.

```powershell
pip install -r requirements.txt
```

Or let the installer do it: download `True3D-Setup-0.1.1.exe` from the [releases page](https://github.com/cl3ar-ai/true3d/releases), or double-click `Setup.cmd` in this folder. It installs for you only (no administrator rights), makes its own Python environment, and asks before every download (PyTorch is about 2.5 GB). Windows will warn that the publisher is unknown, because the file is not signed.

Then double-click `True3D.bat` (or the True 3D icon the installer puts on your desktop). The window has five buttons:

- **New from model**: pick a `.glb`. Takes the 16 pictures and builds the object.
- **Open**: an object you built before.
- **New skin**: pick the folder with your edited pictures. Keep the picture names (`01_front.png`, `05_back.png`, ...).
- **Pictures**: opens the 16 pictures to edit.
- **Output**: opens the finished files.

The same jobs run without a window:

```powershell
python tools\true3d_app.py build in\my_model.glb
```

```powershell
python tools\true3d_app.py skin my_model path\to\edited_pictures my_skin
```

```powershell
python tools\true3d_sheet.py make work\skin_my_model\views out\my_model
```

If Python is not on your PATH, put the full path of `pythonw.exe` in a file called `python_path.txt` next to `True3D.bat`.

## The 16 pictures

`01_front` `02_front_left` `03_left_side` `04_back_left` `05_back` `06_back_right` `07_right_side` `08_front_right` `09_from_above_front` `10_from_above_left_side` `11_from_above_back` `12_from_above_right_side` `13_from_below_front_left` `14_from_below_back_left` `15_from_below_back_right` `16_from_below_front_right`

## What it costs (measured on one PC, RTX-class card)

| | |
|---|---|
| Taking the 16 pictures | 3 to 6 seconds each in Blender |
| Building one object, with a 72-frame turn | about 1 minute |
| Drawing one 1024 px frame of a rigged figure | 2.7 to 4.9 seconds |
| One object on disk | about 2 MB (lossy colour) |

The ray walk is not real-time. For games, use the sheet export.

## Known limits

- The figure must stand with its arms away from the body for the skeleton finder to work.
- Joints of rigged parts are hard cuts.
- Thin things that pass through cloth (a heel through a cloak) are not stopped everywhere.
- No models, pictures or motion files are shipped in this repository. Bring your own.

## Credits

- Space carving: K. Kutulakos and S. Seitz, *A Theory of Shape by Space Carving*, 2000.
- Cloth: X. Provot, *Deformation Constraints in a Mass-Spring Model*, 1995; T. Jakobsen, *Advanced Character Physics*, 2001.
- Motion files used in testing: ACCAD Motion Capture Lab, The Ohio State University (not included here).
- Pictures of models are taken with Blender.
- The skeleton in the pictures: Skeleton Warrior by Kay Lousberg (KayKit Character Pack: Skeletons), CC0.

## Author and licence

True 3D was created by **cl3ar-ai** ([@not_contained](https://x.com/not_contained)). First published 11 December 2026 at https://github.com/cl3ar-ai/true3d.

MIT: free for anyone to use, change and share. The one condition is that the copyright notice and the licence text stay in every copy and in anything built from a substantial part of it. See [LICENSE](LICENSE). If you use True 3D, a link back is appreciated; see [CITATION.cff](CITATION.cff).

## More to read and try

- [How it works](docs/HOW_IT_WORKS.md), in plain words for artists, and the [questions and answers](docs/FAQ.md).
- Engine drafts, all **untested in the engine** (the tile-picking maths of each is checked by a small script beside it): [Godot 4](engines/godot), [Unity](engines/unity), [Unreal Engine 5](engines/unreal), next to [s&box](engines/sbox) and [Garry's Mod](engines/gmod).
- [A one-file web viewer](viewer) for an every-side sheet (untested in a browser).
- [Tests](tests) that run on the CPU in a few seconds: `python tests/run_without_pytest.py`.
- **Pictures only, no 3D model (first version):** `python tools/pictures_to_set.py <folder with the 16 named pictures> <out folder>` turns 16 transparent-background pictures (the names and angles the app uses, `01_front.png` ... `16_from_below_front_right.png`) into a set the builder loads, with no model and no depth pictures. Hollows that no outline shows (between an arm and the body) come out filled, so it is rougher than a build from a model.
