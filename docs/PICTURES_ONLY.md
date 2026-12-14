# Pictures only: a True 3D object from 16 drawings or renders

`tools/pictures_to_set.py` builds a True 3D set from 16 pictures alone. No 3D model, no depth pictures, no Blender.
You give it 16 pictures of one object, each from a fixed direction. It works out a solid shape from their outlines,
then writes the depth files the rest of True 3D needs.

This is a first version. It is rougher than a build from a 3D model. Read "Honest limits" before you spend a day drawing.

## What the 16 pictures must be

The tool refuses the set if a rule marked **checked** is broken. The other rules are not checked: break them and you get a damaged shape, not an error.

| Rule | Detail | Checked by the tool? |
|---|---|---|
| 16 PNG files with the exact names below | Upper or lower case does not matter. Other files in the folder are ignored. | **checked** (lists the missing names) |
| Square | Width equals height. | **checked** |
| One size | All 16 the same number of pixels. Any size works; the first picture sets it. | **checked** |
| Transparent background | A picture that is fully opaque, or fully empty, is refused. | **checked** |
| Hard outline | A pixel counts as the object when its alpha is above 127 (more than half). Everything else is thrown away as background. Soft edges and see-through parts become hard. | no |
| Same scale | The object is the same size in every picture: one pixel is the same real length in all 16. | no |
| Centred on one point | Pick one point of the object (its middle). That same point sits in the exact middle of every picture. | no |
| No perspective | Orthographic: parallel view lines, as in a technical drawing. Nothing gets smaller with distance. | no |
| Camera level | No tilt to the side. Straight up in the world is straight up in the picture (in the from-above and from-below pictures it still points to the top of the picture). | no |
| Fits the frame from every side | The object must stay inside a ball whose width is the width of the picture. Leave a margin; anything outside is cut off. | no |
| Same pose, same object | Nothing moves between pictures. | no |

## The 16 names and their angles

**Yaw** is where the camera stands. 0 = straight in front of the object. As yaw grows, the camera walks round the object
towards the object's own left side (seen from above, anticlockwise). So in `01_front.png` the object's left side is on the right of the picture.

**Elevation** is how high the camera is. 0 = level with the object's middle, +45 = looking down at 45 degrees, -45 = looking up at 45 degrees.

"Left" and "right" in the names always mean the object's own left and right.

| File name | Yaw | Elevation | The camera sees |
|---|---|---|---|
| `01_front.png` | 0 | 0 | the front |
| `02_front_left.png` | 45 | 0 | front and its left side |
| `03_left_side.png` | 90 | 0 | its left side |
| `04_back_left.png` | 135 | 0 | back and its left side |
| `05_back.png` | 180 | 0 | the back |
| `06_back_right.png` | 225 | 0 | back and its right side |
| `07_right_side.png` | 270 | 0 | its right side |
| `08_front_right.png` | 315 | 0 | front and its right side |
| `09_from_above_front.png` | 0 | +45 | the front, from above |
| `10_from_above_left_side.png` | 90 | +45 | its left side, from above |
| `11_from_above_back.png` | 180 | +45 | the back, from above |
| `12_from_above_right_side.png` | 270 | +45 | its right side, from above |
| `13_from_below_front_left.png` | 45 | -45 | front and left, from below |
| `14_from_below_back_left.png` | 135 | -45 | back and left, from below |
| `15_from_below_back_right.png` | 225 | -45 | back and right, from below |
| `16_from_below_front_right.png` | 315 | -45 | front and right, from below |

Note the pattern: the four from-above pictures are taken at the straight directions (front, left, back, right);
the four from-below pictures are taken at the corners in between. There is no picture from straight above or straight below.

These are the same names, angles and order that `tools/render_views.py --artist16` uses when it renders a 3D model.

For 3D software: the object faces -Y, Z is up, and the camera for yaw `y` and elevation `e` stands in the direction
`(sin y * cos e, -cos y * cos e, sin e)` from the object's middle, looking at it.

## The command

    python tools/pictures_to_set.py <folder with the 16 pictures> <out folder> [--grid 512] [--cpu]

- `--grid N`: how fine the solid is, N cells along each side. Default 512.
- `--cpu`: run without a graphics card. Slower. Without this flag the tool uses a CUDA graphics card.

Needs Python with numpy, pillow, scipy and PyTorch.

## What comes out

In the out folder:

- `meta.json`: the 16 cameras (name, yaw, elevation, direction), the picture size, and `"source": "pictures"`.
- `pool/v0000.png` ... `pool/v0015.png`: your 16 pictures in table order (`v0000` = `01_front`), with the outline made hard and the background colour cleared.
- `pool/v0000_d.npz` ... `pool/v0015_d.npz`: one depth file per picture, worked out from the solid.

This is the same layout a set rendered from a 3D model has, so the rest of True 3D loads it unchanged:

    from true3d_core import True3D
    S = True3D("<out folder>", "pool", range(16), 512)
    img, mask, info = S.render(d, r, u, f)

The tool also prints one line per picture:

    01_front: 1.8 % of its pixels have no solid behind them

Read these lines. They tell you how well your pictures agree with each other. A pixel "with no solid behind it" is a place
where this picture shows the object but some other picture says there is nothing there. The tool patches such a pixel with the depth of its nearest good neighbour.
A few percent is normal for thin edges. A big number on one picture means that picture is at the wrong scale, off centre or at the wrong angle.
Big numbers on all pictures usually mean one bad picture has cut the shape for everyone (see the measurements below).

## How it works, in short

1. **Outline pass.** A cell of the grid stays solid only if it lies inside the outline in all 16 pictures. What is left is the largest shape that fits every outline.
2. **Depth pass.** From each picture's own camera, one line per object pixel is walked into that solid. The distance to the first solid point becomes that pixel's depth.

After that the object is drawn like any True 3D object: each point of the surface takes its colour from one of the pictures that can see it: the one whose direction is nearest to the direction you are looking from.

## Honest limits

**Hollows are filled.** Outlines cannot show a dent. The inside of a cup, an open mouth, an eye socket, the folds of a cloak: no outline from any side reveals them, so the solid has none of them.
A gap is cut open only if some picture shows background through it. A gap between an arm and the body that none of the 16 directions sees through stays filled.

**The shape is a little fat.** With only 16 directions the solid keeps extra material at corners and on flat tops and bottoms that no picture looks along. There is no picture from straight above or below, so a flat top is not cut flat.

**Colour bleeds onto the wrong surface.** The pictures still show the true object, hollows and all, but they are laid on the filled solid.
So the paint of the inside of a cup lands on a flat lid across its opening, and what was seen through a filled gap is painted on the filling. It looks right from the 16 picture directions and can look wrong in between.
Any background colour left in the edge pixels of your pictures (a white or coloured fringe from soft edges) is also kept and shows on the outline.

**No perspective.** The tool assumes parallel view lines. Photos, and renders or drawings with perspective, do not agree with each other under that rule: parts get carved away and the report lines show large numbers.
The same happens with pictures at slightly different scales or centres. The tool cannot detect or correct any of this.

**Light is baked in.** Colours are copied from your pictures as they are. Shadows and highlights drawn into them stay fixed on the object and do not react to light in a game.
If the pictures are shaded differently from each other, the change shows where one picture hands over to the next.

**Thin parts are fragile.** A thin blade, strap or hair strand survives only if all 16 outlines agree on it to the pixel. Small drawing errors eat thin parts first.

**Hand drawing 16 consistent views is hard.** The method suits pictures that come from one consistent source (orthographic renders, or very careful turnaround sheets). Sixteen freehand drawings rarely agree well enough.

## Measurements behind this page

Made with a test object, not an artist's work: a computer-drawn mug (a cylinder with a deep hollow open at the top), 16 pictures of 128 px, on the CPU.

| Test | Result |
|---|---|
| Build, grid 96 | finished; 2 + 32 files written as described above |
| The hollow | filled: the middle of the hollow is solid in the result |
| Size of the solid | 2.10 times the volume of the true mug, 1.13 times the volume of the same mug with its hollow filled in |
| Report lines, correct pictures | 0.0 to 1.8 % per picture |
| One picture (`01_front`) drawn 15 % too large, grid 64 | that picture reports 26.7 %; the others stay at 1.8 % or less; the solid is unchanged |
| One picture (`01_front`) moved 16 px sideways, grid 64 | that picture reports 29.8 % and so does at least one other; the solid loses 21 % of its cells |
| Colour on the filled hollow | seen from straight above, the middle of the lid carries the mug's inside-wall colour |
| Left and right | in `01_front` the object's left side is on the right of the picture; `03_left_side` shows that same side |
| Missing file, non-square picture, wrong size, opaque background | each stops with a clear message naming the picture |

Not measured: grid 512, pictures larger than 128 px, a graphics card run, real drawings or photos, perspective pictures, and loading the set in the True 3D app or the sheet tool.
