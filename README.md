# True 3D

**A 3D object built from pictures, not triangles.**

![16 pictures in, one object out](docs/readme_banner.gif)

True 3D takes 16 pictures of a figure from all round (front, back, sides, the corners, from above, from below), each with its depth, and builds one solid, painted object out of them. You can turn it, re-skin it by painting over the pictures, and export the still object for a game as a sheet of pictures. A skeleton and motion capture can move it in rendered clips; moving figures are not in the game export yet.

The usual way in is a 3D model you already have (a `.glb`): the 16 pictures are taken from it, because each picture needs an exact depth and camera. The finished object keeps no triangles: it is the 16 pictures, their depths and their cameras. A first version of a second way in, from 16 pictures alone with no model, is described under "More to read and try"; it is rougher.

> Status: early. It runs on Windows with an NVIDIA card. It draws pictures and clips today, not in real time; for a game, use the sheet export below.

## What it does

| | |
|---|---|
| **Build** | Give it a 3D model (`.glb`). It takes the 16 named pictures with Blender and builds the object from them. |
| **Skin** | Open the 16 pictures in any paint program (or any other image tool), paint over them, and build again. Angles you did not touch are toned to match the ones you did. Every spot on the object is owned by one fixed picture; its colour is mixed from the pictures that see it and face the camera, so paint the overlapping pictures to match. |
| **Rig** | A skeleton is found from the object's own shape. A free motion-capture file (BVH) drives it. Hands can be cut from the model and built as their own object with five rigged fingers. A cloak can be picked out by its colour (you give the hue range; the defaults fit a purple cloak) and built as a second object that moves as cloth. These are command-line tools, not buttons in the window. |
| **Export** | One PNG sheet of the object seen from many angles, a matching depth sheet, and a small JSON. This is the impostor-card idea: a flat card of two triangles that shows the picture nearest the camera's angle. Draft scripts for several engines are included; none has been run in its engine yet. See [docs/ENGINES.md](docs/ENGINES.md). |

## How it works

![16 pictures, one solid, painted once, a sheet for games](docs/readme_pipeline.png)

1. **Pictures.** 16 orthographic pictures, 1024 x 1024, flat colour (no baked light), each with a 16-bit depth picture and its camera.
2. **Solid.** The pictures carve a 512 x 512 x 512 grid: a cell stays only if every picture agrees something is there (space carving, Kutulakos and Seitz 2000, with depth).
3. **Draw.** One ray per screen pixel walks the grid to the first solid cell.
4. **Paint.** Each point has an owner: the first picture, in a fixed order, that sees it squarely. Its colour is a weighted mix of the pictures that face the camera and see that point, so neighbouring pictures should agree where they overlap.
5. **Move.** Parts of the solid get their own bend of space. The ray walks the bent space; the pictures stay as they are.

## For games: one sheet, a flat card

![one sheet, 48 angles](docs/sheet_explainer.gif)

`tools/true3d_sheet.py` draws the object from 16 angles at 3 heights onto one PNG (never larger than 4096 px a side), with a matching depth sheet and a small JSON that says how the sheet is laid out. A game shows the tile nearest the camera's angle on a card that faces the camera. Drafts for [s&box](engines/sbox) and [Garry's Mod](engines/gmod) are in `engines/`; they are untested in those engines.

The depth sheet is 8-bit grey in the same layout: 0 is empty, 1 is nearest and 255 farthest across the object's bounding sphere. Column 0 is the object seen from the front, and each next column moves the camera round to the object's left. The s&box and Garry's Mod drafts do not use the depth sheet.

Measured on the skeleton above: the sheet is 4032 x 1392 px, 3.3 MB on disk, 5.6 MB of video memory for the colour sheet when block-compressed (22.5 MB if not), plus 5.6 MB if you also load the depth sheet, and takes 15 seconds to make. It is drawn with 2 triangles. Be aware that a light model can be smaller than its sheet: this skeleton is only 5,934 triangles and 4.9 MB as a `.glb`. The sheet pays off for heavy models (one figure used in testing has 3.1 million triangles in a 102 MB file), and it steps between angles (22.5 degrees apart with the default 16) instead of turning smoothly.

## Run it

You need Windows 10 or 11, an NVIDIA card, [Blender](https://www.blender.org/) (for taking pictures of a model), [FFmpeg](https://ffmpeg.org/) on your PATH (for the turn clip every build writes), and Python with PyTorch (CUDA), NumPy, Pillow and SciPy. The installer accepts Python 3.10 to 3.13; True 3D was developed on 3.11. Blender is looked for in this order: the variable `TRUE3D_BLENDER` (the full path of `blender.exe`), then `Program Files\Blender Foundation`, then your PATH.

```powershell
pip install -r requirements.txt
```

That installs NumPy, Pillow and SciPy; install PyTorch with CUDA for your card yourself, from [pytorch.org](https://pytorch.org/get-started/locally/).

Or let the installer do it: download `True3D-Setup-0.1.1.exe` from the [releases page](https://github.com/cl3ar-ai/true3d/releases), or double-click `Setup.cmd` in this folder. It installs for you only (no administrator rights), makes its own Python environment, and asks before every download (PyTorch is about 2.5 GB). Windows will warn that the publisher is unknown, because the file is not signed.

Then double-click `True3D.bat` (or the True 3D icon the installer puts on your desktop).

### The window

![the app window](docs/window.png)

One window: the object turning on the right, the five buttons on the left, and the record of the running job under them.

- **New from model**: pick a `.glb`. Takes the 16 pictures and builds the object.
- **Open**: an object you built before.
- **New skin**: pick the folder with your edited pictures. Keep the picture names (`01_front.png`, `05_back.png`, ...).
- **Pictures**: opens the 16 pictures to edit.
- **Output**: opens the finished files.

**If a build does not start:** True 3D will not start a job while a game is running, so it does not fight a game for the graphics card. A game here means one of a short list of known game programs, Unreal Editor, `javaw.exe`, or any program that runs from a Steam `steamapps\common` folder. The window and the `true3d_app.py` commands stop and say so; close the game or editor and start the job again. `tools\rig_cape.py` makes the same check while it draws. The sheet export, `tools\rig_bvh.py` and `tools\rig_fingers.py` do not.

**If the window does not open,** the likely reason is that Python was not found. `True3D.bat` looks for it in this order: the variable `TRUE3D_PYTHON`, a one-line file `python_path.txt` next to `True3D.bat` holding the full path of `pythonw.exe`, a `.venv` folder made by the installer, then `pythonw` on your PATH.

### What a build leaves

In `out\<model name>_skins\`:

- `pictures_to_edit\`: the 16 pictures, named as in the list below.
- `original\` (and one folder for each skin): `true3d\` (the object: the 16 pictures compressed, their depths, and the cameras), a turn clip `<model>_<skin>_spin.mp4`, and `report.json`.
- `APP_LOG.txt` (written by the window and by `true3d_app.py`) and `LOG.txt` (written by `tools\skin.py`): the commands that were run and all they printed. Look here first when something fails.

A skin is never overwritten: a skin name that is taken gets `_2`, `_3` and so on. Building the same model again does replace the `original` folder; the 16 pictures already in `pictures_to_edit` are kept as long as the model file has not changed.

### Painting a skin

A skin changes colour only, never shape. Paint inside the object's outline: anything painted outside it is dropped, and the outline stays the original one. Keep the file names; you do not have to edit all 16 (a picture you leave out keeps its original; in the window and with `true3d_app.py skin` its tones are also matched to its edited neighbours, when it has any). A picture saved at another size is fitted back onto the original. To change the shape, change the model and build again.

### Without the window

Build and skin:

```powershell
python tools\true3d_app.py build in\my_model.glb
```

```powershell
python tools\true3d_app.py skin my_model path\to\edited_pictures my_skin
```

Making the game sheet is a command only (there is no button for it yet). The first path is the work folder the build made for your model:

```powershell
python tools\true3d_sheet.py make work\skin_my_model\views out\my_model
```

That exports the original look. To export a skin you made, name it with `--set skin_` and the skin's name:

```powershell
python tools\true3d_sheet.py make work\skin_my_model\views out\my_model_my_skin --set skin_my_skin
```

Options of `make`: `--yaw 16` (angles round), `--elev -15,10,35` (heights, in degrees), `--tile 512`, `--max 4096`. `python tools\true3d_sheet.py preview <out prefix> <out.gif>` makes a GIF of what a game would show; add `--blend` to see it with the two nearest tiles mixed.

Rigging is a command only, and it writes picture frames and a clip (not a game sheet):

```powershell
python tools\rig_bvh.py work\skin_my_model\views path\to\motion.bvh out\my_model_walk
```

`tools\rig_cape.py` gives its command at the top of the file. `tools\rig_fingers.py` has three steps (`locate`, `hand-check`, `anim`); only the first is in its header, the other two are in comments further down the file.

## The 16 pictures

`01_front` `02_front_left` `03_left_side` `04_back_left` `05_back` `06_back_right` `07_right_side` `08_front_right` `09_from_above_front` `10_from_above_left_side` `11_from_above_back` `12_from_above_right_side` `13_from_below_front_left` `14_from_below_back_left` `15_from_below_back_right` `16_from_below_front_right`

Left and right are the figure's own: `03_left_side` shows the figure's left side. The model must face forward in its file for the names to be true.

## What model to give it

- A `.glb` or `.gltf`. Every mesh in the file is treated as one figure and fitted to the frame.
- Colour comes from each material's base-colour image only, drawn without light. Normal maps, roughness, metalness and procedural materials are not used. A material that has only a plain colour and no image is not read, so bake colours to a texture first.
- If light and shadow are painted into your base colour, they stay in the object.
- For the skeleton finder, see Known limits.

## Timings and sizes (measured on one PC, RTX-class card)

| | |
|---|---|
| Taking the 16 pictures | 3 to 6 seconds each in Blender |
| Building one object, with a 72-frame turn | about 1 minute |
| Drawing one 1024 px frame of a rigged figure | 2.7 to 4.9 seconds |
| One object on disk | about 2 MB: 16 colour pictures as lossy WebP (quality 90) and their depths as 16-bit PNG at half size |

The ray walk is not real-time. For games, use the sheet export.

## Known limits

- The window and the build command start from a 3D model. Starting from 16 pictures alone is a first version, a command only, and rougher (see "More to read and try"); photographs do not work.
- The skeleton finder needs a standing, two-legged figure in an A-pose that faces the front picture, with a clear gap between each arm and the body (the tool stops with a message if it finds none). It finds nine rigid parts: torso with head, upper arms, forearms, thighs and shins. There are no joints for the neck, spine, hands or feet, and the figure moves on the spot.
- The game sheet holds the object in its rest pose only. Rigged motion comes out as picture frames and a clip, not as a sheet.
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
- [Tests](tests) that run on the CPU, with no graphics card (24 small checks): `python tests/run_without_pytest.py`.
- **Pictures only, no 3D model (first version):** `python tools/pictures_to_set.py <folder with the 16 named pictures> <out folder>` turns 16 transparent-background pictures (the names and angles the app uses, `01_front.png` ... `16_from_below_front_right.png`) into a set the builder loads, with no model and no depth pictures. Hollows that no outline shows (between an arm and the body) come out filled, so it is rougher than a build from a model.
