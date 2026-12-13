# True 3D: questions and answers

Short answers for 3D artists and people who repaint with image tools. Each one is taken from the README, `docs/ENGINES.md` or the code in `tools/`. Where nobody has tried a thing, it says **untested**. Numbers are the README's own measurements on one PC; they were not measured again for this page.

### 1. What is True 3D?
A tool that takes 16 pictures of a figure from all round, each with its depth, and builds one solid, painted object from them. There is no mesh to model, unwrap or texture. Status: early.

### 2. Can I use my own pictures, without a 3D model?
Not today. The app starts from a 3D model: it takes the 16 pictures itself with Blender, because each picture needs its 16-bit depth and its camera (the app stores these beside the pictures). The skin step refuses an object that has no such pictures ("Use 'New from model' first"). Building from 16 photos or drawings you made yourself, with depth worked out some other way, is **untested** and has no button or command.

What you *can* bring is your own paint: edit the 16 pictures the app made and build again (question 5).

### 3. Which model formats does it take?
The window's file picker offers `.glb` and `.gltf`, and both go through Blender's glTF importer. The README and the button's own tip name only `.glb`; `.gltf` is **untested**. Other formats (FBX, OBJ, .blend) are not offered: convert them to `.glb` first, for example in Blender.

### 4. Which picture formats and sizes?
- The app writes the 16 pictures as PNG, 1024 x 1024, orthographic, flat colour (no baked light), with a transparent background.
- Edited pictures may come back as `.png`, `.jpg`, `.jpeg` or `.webp`.
- An edited picture of another size, another format or without transparency is lined up on the original: the object in it is boxed and that box is stretched onto the original object's box. The outline always comes from the original depth, so paint outside it is dropped and a lost transparent background does not matter.
- Files whose name starts with `_` are skipped.

### 5. How do I repaint it (re-skin)?
1. Press **Pictures** to open the folder with the 16 pictures.
2. Paint over them in any paint program.
3. Press **New skin**, pick the folder with your edited pictures, and give the skin a name.

Keep the names (`01_front.png`, `05_back.png`, ...). A copy name such as `05_back (2).png` is still read as `05_back`; a file whose name does not tell the angle is reported and not used. Nothing is overwritten: a skin name already in use gets `_2`, `_3`.

### 6. Do I have to repaint all 16?
No. A picture that is missing keeps its original. An angle you did not touch is toned to match its edited neighbours, if at least one of its neighbouring angles was edited; otherwise it stays as it was. The front picture has first claim on every spot it sees: the fixed order starts with `01_front`, then the two front corners, then the sides.

### 7. Can I repaint with an image AI?
Yes, that is one of the intended uses: the edit can be by hand, by an AI or by a filter. Two things to know:
- The shape never changes. Only colour is taken from your pictures; the solid and its depth come from the model. If the edit moves an arm or changes the outline, that paint lands in the wrong place or is dropped.
- A picture that comes back in another size, as a JPG or WebP, or without transparency is lined up again, and that step also takes back an object that was slightly moved or rescaled. A picture that comes back as a PNG of the same size with transparency is used as it is, with no lining up. A figure redrawn in a new pose is not repaired in either case.

How well any particular image AI holds 16 angles consistent is **untested** here; the tool ships and calls none.

### 8. Does the paint stay put when the object turns?
Every spot on the object has one fixed owner picture: the first one, in a fixed order, that sees it squarely. That choice does not depend on the camera.

The colour that is drawn is no longer that one picture's exact pixel, although the README still says so. In the current code (`tools/true3d_core.py`) the colour of a spot is a weighted mix of every picture that faces the camera and sees the spot, and each picture is sampled between its pixels. So the colour can shift a little as the object turns. How visible that is on a repainted object is **untested**.

### 9. How do I get it into a game?
Through the sheet export. Drawing the object itself is too slow for a game: the README gives 2.7 to 4.9 seconds for one 1024 px frame of a rigged figure.

```powershell
python tools\true3d_sheet.py make work\skin_my_model\views out\my_model
```

This writes three files:
- `my_model_sheet.png`: colour and alpha, the object from 16 angles round at 3 heights (-15, 10 and 35 degrees by default), 48 tiles.
- `my_model_sheet_depth.png`: 8-bit grey, same layout (0 = empty, 1 nearest, 255 farthest).
- `my_model_sheet.json`: columns, rows, tile size, the angles, the card's size and where the object's centre sits in a tile.

A game shows the tile nearest the camera's angle on a flat card (2 triangles) that faces the camera. Options: `--yaw`, `--elev`, `--tile` (default 512), `--max` (default 4096; the sheet is never larger than that on a side, so tiles may come out smaller than `--tile`).

Two things the command above does not say:
- It draws the original pictures (`--set pool`). The code also takes `--set skin_<your skin name>` for a repainted object; that is read from the code and **untested** here.
- Making the sheet uses the same drawing code as the app, so it needs the NVIDIA card too.

### 10. Which engines work?
None is confirmed in an engine yet.
- **s&box**: a draft component, `engines/sbox/True3DCard.cs`. **Untested**: nobody has compiled or run it.
- **`engines/gmod`**: a draft Lua addon, `engines/gmod/true3d_cards`. **Untested** in the game; only checked that the Lua parses and the converter runs.
- **Unreal 5**: notes only in `docs/ENGINES.md`, no code. The 16 x 3 layout needs a custom material with a UV pick; whether the built-in Impostor Baker accepts an outside sheet is unverified.
- **Unity, Godot and others**: nothing written. The sheet is a plain PNG plus JSON, so any engine that can draw part of a texture on a camera-facing quad should be able to use it; **untested**.

Both drafts ignore the depth sheet.

### 11. How big are the files, and is a sheet always lighter than the model?
From the README, measured on one skeleton figure: the sheet is 4032 x 1392 px, 3.3 MB on disk, 5.6 MB of video memory block-compressed (22.5 MB if not), made in 15 seconds. One object on disk is about 2 MB (lossy colour).

It is not always lighter. That skeleton is only 5,934 triangles and 4.9 MB as a `.glb`, so the model is the lighter choice there. The sheet pays off for heavy models (one test figure has 3.1 million triangles in a 102 MB file). The card also steps between angles instead of turning smoothly.

### 12. What hardware and software do I need?
Windows, an NVIDIA card, Blender, FFmpeg (it writes the turn clip at the end of every build), and Python with PyTorch (CUDA), NumPy, Pillow and SciPy. The README names Python 3.11; the installer accepts 3.10 to 3.13. FFmpeg is asked for by the installer but is missing from the README's list.

The drawing code is fixed to CUDA, so there is no CPU, AMD, Intel or Apple path. Every job also calls a PowerShell script first, so as written it runs on Windows only; Linux and macOS are **untested**. No minimum video memory is stated anywhere; the timings in the README come from one PC with an RTX-class card.

The installer (`True3D-Setup-0.1.1.exe` or `Setup.cmd`) puts the app in your own user folder without administrator rights and makes its own Python environment. It asks once before it starts, and again before each large download: Python, PyTorch (about 2.5 GB), Blender, FFmpeg. NumPy, Pillow and SciPy are fetched without a separate question. Blender and FFmpeg come through their own installers, which may ask for more rights. The README says Windows warns that the publisher is unknown, because the file is not signed.

### 13. How long does it take?
From the README, on that one PC: 3 to 6 seconds for each of the 16 pictures in Blender, and about 1 minute to build one object with a 72-frame turn.

Jobs do not run while a game is open on the PC. The window checks before every step and stops with a message ("A game is open, so nothing was started"); the command-line steps wait and look again every 30 seconds. The check looks for a fixed list of program names and for anything started from a Steam library folder, so other games are not noticed.

### 14. Can I rig and animate it?
Yes, with limits. A skeleton is found from the object's own shape and a motion-capture file (BVH) drives it. Hands can be built as their own object with five rigged fingers; a cloak can be split off by its colour and moved as cloth. Known limits, from the README:
- The figure must stand with its arms away from the body for the skeleton finder to work.
- Joints of rigged parts are hard cuts.
- Thin things that pass through cloth (a heel through a cloak) are not stopped everywhere.

Rigging runs from separate scripts in `tools/` (`rig_bvh.py`, `rig_fingers.py`, `rig_cape.py`); the window's five buttons cover build and skin only, and the README gives no commands for rigging. The cloak split looks for one colour range written into the script, so another cloak colour needs a change there. Exporting an animated figure as sheets has no command and is **untested**.

### 15. What is the licence, and how do I give credit?
MIT: free for anyone to use, change, share and sell. The one condition is that the copyright notice and the licence text stay in every copy and in anything built from a substantial part of it (see `LICENSE`).

The licence covers the tool. The repository holds no models or motion files to build from, so what you make is built from the model and paint you brought. Which rights apply to those is for you to check; this page gives no legal advice.

Credit beyond keeping the notice is not required, but a link back is appreciated: "True 3D by cl3ar-ai (@not_contained), https://github.com/cl3ar-ai/true3d". `CITATION.cff` has the same in citation form.
