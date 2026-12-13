# How True 3D works (for artists)

True 3D builds a 3D-looking object out of 16 pictures of a model.
The finished object holds no mesh: it is pictures, their depths and the camera positions.
You change how it looks by painting over the pictures.
(You do need a 3D model to take the pictures from; see section 1.)

This page explains each step in plain words. It was written by reading the code in `tools/` and the README; nothing here was measured again for this page. File names and line numbers are given so you can check, and they refer to the code as it stood when this page was written.

---

## 1. The 16 pictures

True 3D starts from a 3D model file (`.glb`). Blender takes 16 pictures of it from all round.

**Where the camera stands** (`tools/render_views.py`, lines 156-161):

| Pictures | Where from | Names |
|---|---|---|
| 01 to 08 | Level with the figure, every 45 degrees round it | `01_front` `02_front_left` `03_left_side` `04_back_left` `05_back` `06_back_right` `07_right_side` `08_front_right` |
| 09 to 12 | From above, tilted 45 degrees down, at the four main sides | `09_from_above_front` `10_from_above_left_side` `11_from_above_back` `12_from_above_right_side` |
| 13 to 16 | From below, tilted 45 degrees up, at the four corners | `13_from_below_front_left` `14_from_below_back_left` `15_from_below_back_right` `16_from_below_front_right` |

**What kind of pictures they are:**

- **1024 x 1024 pixels**, with a transparent background (`render_views.py` lines 16 and 137). The picture frames the model's bounding sphere, so the model itself fills less than the full 1024.
- **Orthographic.** That means no perspective: things far away are not drawn smaller. It is the same as a flat technical drawing. (line 141)
- **Flat colour, no light.** The model's base-colour texture is shown as painted, with no shadows and no shine. (lines 4, 103-110, 136) The colour is read from the model's base-colour picture; a model that has none needs one handed over with `--tex` on the command line (lines 16, 118-120).
- **No smoothing.** One sample per pixel, no anti-aliasing. Edges are hard. (line 136)

**Each picture has a hidden twin: its depth picture.**
A depth picture stores, for every pixel, how far that spot is from the camera. It is a 16-bit number per pixel, where 0 means "nothing here" (lines 185-187). You never paint the depth pictures. They are what gives the object its shape.

The camera of each picture is stored too (`meta.json`, lines 188 and 192).

---

## 2. How the object is carved

Think of a block of clay, and 16 people standing round it, each holding one picture.

1. **Start with a full block.** The block is a grid of 512 x 512 x 512 tiny cubes ("cells"). At the start every cell is solid. (`tools/true3d_core.py`, lines 78-79)
2. **Each picture cuts away what it can see through.** For every cell, each picture asks: "Is this cell in front of the surface I saw, or outside my outline?" If yes, the cell is in empty air, and it is removed. (line 86)
3. **What is left is the object.** A cell stays only if no picture saw through it.

This is called *space carving* (Kutulakos and Seitz, 2000). True 3D uses the depth pictures for it, not just the outlines, so dents and hollows that a camera can see into are carved too.

Two details:

- **Thin things are protected.** Each picture uses the nearest depth among a pixel and its 8 neighbours, so a thin strap or blade is not carved away by accident. (lines 49 and 86)
- **The outline is then tightened.** That protection leaves the solid about one pixel (plus half a cell) too fat. So when the object is drawn, each visible point is checked again against every picture's exact outline and depth, and the ray walks on if the point sticks out. (`_trim`, lines 95-128) This tightening runs only for the object in its rest pose; it is switched off when the object is posed or moved in parts (line 216).

The grid is not saved. It is carved again from the pictures each time the object is opened (line 6). What is kept on disk is only the pictures, their depths and the camera positions (`tools/pack.py`, lines 19-35). In the object the app saves, the colour pictures are stored lossy and the depth pictures at half size (`tools/skin.py`, line 57).

---

## 3. How the object is drawn

To make one image of the object from any angle:

- One straight line (a "ray") is sent from each screen pixel into the grid.
- It steps forward, half a cell at a time, until it meets the first solid cell. That is the point you see. (`true3d_core.py`, lines 176-215)
- Empty space is skipped in big jumps to save time. The code is written so that the first hit is the same one as without the jumps. (lines 184-207)

This drawing is also orthographic (no perspective).

---

## 4. How the object is painted

Now each visible point needs a colour. The colour comes from the 16 pictures.

1. **A picture "sees" a point** if the point lands on a painted pixel of that picture, and sits at the depth that picture recorded there (within a small tolerance). This stops the front picture from painting something hidden behind an arm. (lines 225-227)
2. **Each point gets one owner picture.** The pictures are tried in a fixed order, the front picture first:
   `01, 02, 08, 03, 07, 09, 13, 16, 10, 12, 04, 06, 14, 15, 05, 11` (`tools/true3d_app.py` line 17; `tools/true3d_sheet.py` line 22).
   The first picture that sees the point *squarely* (not at a steep slant) becomes its owner. Points nobody sees squarely are offered again at steeper slants. (lines 222-229)
   The owner does not depend on where the camera is. (line 220)
   This order is set by the app and by the sheet tool. If the core is run without it, the owner is instead the picture that looks most nearly the same way as the camera (lines 248-254).
3. **The colour is then mixed from the pictures facing the camera.** Every picture that faces the camera, sees the point, and does not see it at a steep slant adds its colour. Pictures looking the same way as the camera count far more. (lines 230-246) So the colour of a spot can shift a little as the object turns.
   Within one picture the colour is a smooth mix of the 4 nearest pixels, but never across a depth edge or into the background. (`colour`, lines 61-75)
4. **Spots no picture sees are filled in.** They take the colour of the nearest painted spot on screen. This is a guess, and the tool counts how much of it there is. (lines 255-262)

> Note: the README says the colour is "the picture's exact pixel, never a blend", and that the paint "does not swim". The code does the mixing in step 3, so the README is behind the code on that point.

---

## 5. Re-skinning: paint over the pictures

Because the colour comes from pictures, you can change the look by editing them.

- Open the 16 pictures in any paint program, paint, and save them **with the same names**.
- Build again. The shape does not change: it comes from the depth pictures, which you did not touch. (`tools/skin.py`, lines 3 and 51)
- **Paint outside the outline is thrown away.** The outline is always the original one, taken from the depth. A lost transparent background does not matter. (lines 8-9 and 51)
- **A picture that comes back in another size or file type is fitted back.** The app boxes the object in your picture and stretches that box onto the original object's box (`tools/skin_prepare.py`, lines 5-7; `true3d_app.py`, lines 77-83). `skin.py` on its own simply resizes the picture (line 49).
- **A picture you did not edit keeps its original** (`skin.py` line 50). In the app, if one of its neighbouring pictures was edited, it is also toned to match: the tool measures how your edit shifted the plain surface colour next door, and applies the same shift. (`true3d_app.py`, lines 85-90; `tools/skin_match_grey.py`, lines 3-6) If none of its neighbours was edited, it stays as it was.
- **A picture whose name does not say which angle it is, is not used** (`true3d_app.py`, lines 75-79).

So: painting changes colour only. You cannot add a horn or a pocket by painting. For a new shape you need a new model and new pictures.

---

## 6. The every-side sheet (for games)

Drawing the object ray by ray is slow: the README gives 2.7 to 4.9 seconds for one 1024-pixel frame of a rigged figure, and 15 seconds to make one sheet. A game cannot do that every frame. So True 3D can draw the object in advance from many angles and put all those drawings on one big picture: the **sheet**.

**What is on it** (`tools/true3d_sheet.py`, lines 33-38; these are the defaults, `--yaw` and `--elev` change them):

- **16 angles round the object** (every 22.5 degrees), at **3 heights**: from a little below (-15 degrees), a little above (10 degrees), and higher (35 degrees). That is 48 small drawings ("tiles").
- Columns are the angles. Column 0 is the front, and each next column moves the camera round to the object's left. Rows are the heights. (lines 10-11)
- Every tile is cut to the same box, so the object does not jump when the game switches tile. (lines 16, 39-40)
- The sheet is never larger than 4096 pixels on a side (the default; `--max` changes it). Tiles are made smaller to fit if needed. (lines 41-43)

**Three files come out** (lines 9-15):

| File | What it is |
|---|---|
| `<name>_sheet.png` | The colour sheet, with transparency. |
| `<name>_sheet_depth.png` | An 8-bit grey sheet in the same layout. Black (0) is empty, dark is near, light is far. A game can use it for depth effects, or ignore it. |
| `<name>_sheet.json` | A small text file saying how many columns and rows, the tile size, the angles, how big the card should be, and where the object's centre sits in a tile. |

**How a game is meant to use it.** The game draws a flat card (two triangles) that always faces the camera, and shows the tile whose angle is nearest to where the camera is. This is a well-known game technique called an *impostor*. (lines 2-3) Whether this works well in a given engine has not been tested yet; see section 7.

---

## 7. What it cannot do yet

Be clear about these before you plan work around True 3D.

- **The ray drawing is too slow for a game.** See the timings in the README. The sheet is the route meant for games, and that route is not yet proven in any engine (see "The engine drafts are untested" below).
- **The sheet steps, it does not turn smoothly.** By default there are only 16 angles and 3 heights. Between them the picture snaps from one tile to the next. The preview tool can cross-fade two tiles (`true3d_sheet.py` line 73), but that is a fade, not a true in-between view.
- **The sheet has no view from straight above or straight below.** Its default heights are -15, 10 and 35 degrees (line 33).
- **The sheet is one still pose.** The sheet tool draws the object as built; it does not put animation frames on the sheet (lines 31-38).
- **The engine drafts are untested.** The two game-engine drafts in `engines/` have not been run in those engines (README, and each draft's own README).
- **Light is not baked, and the sheet carries no surface-direction map.** The pictures are flat colour (section 1), and the sheet is colour plus depth only (lines 9-15). Any lighting is up to the game.
- **Spots no picture sees are guessed.** Deep folds, the inside of a sleeve, anything only a missing angle would show: these get the nearest colour (section 4, step 4). If no picture sees *through* a gap, the gap also stays filled with solid (section 2).
- **Detail is limited by the grid and the pictures.** 512 cells and 1024 pixels span the model's bounding sphere, so the object itself gets fewer. Shape detail finer than about a cell or a pixel is lost.
- **Painting cannot change the shape** (section 5).
- **Transparency is all or nothing.** A pixel is either part of the object or not (`render_views.py` line 186; `skin.py` line 51). Glass, smoke and soft hair edges are not represented.
- **You need a 3D model to start.** The pictures and their depths are taken from a `.glb` in Blender. The tools here do not make depth from a drawing.
- **Windows and an NVIDIA card only.** The core runs on CUDA (`true3d_core.py` line 18), and the tools call Windows programs.
- **Rigging has rough edges** (README, "Known limits"): the figure must stand with its arms away from the body for the skeleton finder; joints of rigged parts are hard cuts; thin things passing through cloth are not stopped everywhere.
- **A light model can be smaller than its sheet.** The README's example skeleton is 4.9 MB as a model; its sheet is 3.3 MB on disk and 5.6 MB or more in video memory. The sheet pays off for heavy models.
- **No models, pictures or motion files are included.** Bring your own.

---

## Words used on this page

| Word | Meaning |
|---|---|
| Orthographic | A picture with no perspective. Far things are not smaller. |
| Depth picture | A picture that stores distance from the camera instead of colour. |
| Cell | One tiny cube of the 512 x 512 x 512 grid. |
| Space carving | Starting from a full block and removing every cell some picture can see through. |
| Ray | A straight line from one screen pixel into the grid, used to find what that pixel shows. |
| Sheet | One big picture holding the object seen from many angles (48 by default). |
| Tile | One of the small drawings on the sheet. |
| Impostor | A flat card in a game that shows a picture of a 3D thing instead of the thing itself. |
