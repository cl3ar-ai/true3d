# The bench: how True 3D is improved

True 3D builds a 3D-looking object from 16 pictures of a model. The bench answers one question
with one number: **how close is the object to the real model, seen from angles the build never saw?**

A change to the app is kept only when that number says so. This page explains the judge, the
score, one round of the improvement loop, how to bring your own models, and the fast CPU tests.

All commands are run from the repository folder.

## What you need

- Python with the packages in `requirements.txt` (the judge itself imports numpy and Pillow).
- [Blender](https://www.blender.org/download/), for the photos of each model. It is found
  through the `TRUE3D_BLENDER` environment variable (the full path of the Blender program), else
  the newest Blender under Program Files, else `blender` on the PATH.
- A graphics card for the build, as for the app itself.
- Some 3D model files of your own (see "Your own models" below). None are shipped.
- `git`, for the round commands.
- Windows with PowerShell: before each model the judge runs `bench/judge_tools/game_check.ps1`
  and stops with exit code 3 ("STOPPED: a game is open") if a game is running, so a long run never
  competes with one. The photo step has a second check of its own, which waits instead of stopping.

The CPU tests at the end of this page need none of Blender, a graphics card or model files.

## The judge: `bench/bench.py`

```
python bench/bench.py run   [--tag name] [--only a,b] [--tools <tools folder>] [--fresh]
python bench/bench.py table <results folder>
python bench/bench.py compare <results A> <results B>
```

`run` does this for every model in `bench/models.local.json`:

1. **Photos.** Blender takes the 16 named pictures the build is given, and 24 more **held-out**
   pictures (level camera, at 2.5 + 15 k degrees around the model) that the build never sees.
   They are kept in `bench/work/<name>/views` and reused while the model file is unchanged (the
   file's SHA-256 is stored beside them). `--fresh` takes them again.
2. **Build.** The object is built from the 16 pictures with the tools under test: `--tools`,
   by default this repository's `tools/`. Each model is built and compared in its own
   process, with a limit of 20 minutes for the two steps together, so a crash loses one model and
   not the run. (The photo step has no time limit.)
3. **Compare.** The object is drawn from the 24 held-out cameras and compared with the truth,
   picture by picture.

Other options: `--only a,b` runs just the named models; `--tag` names the results folder (the
default tag is `run`). `python bench/bench.py --help` prints the short form of this section.

### The score

For each of the 24 held-out pictures:

| part | meaning |
|---|---|
| shape | outline overlap, intersection over union. 1 = the same outline. |
| colour | 1 - (mean absolute colour difference / 128), over the pixels both pictures have, never below 0. |
| view score | `100 * shape * (0.5 + 0.5 * colour)` |

- **Model score** = the mean of its 24 view scores (0 to 100).
- A model that fails to build scores **0**, with the error kept in the results.
- **Set score** = the mean over all models.

Shape counts for more than colour on purpose: a perfect outline with the worst colour still
scores 50, and a wrong outline cannot be rescued by colour.

### The results

Each run writes `bench/results/<date_time>_<tag>/`:

- `scores.json`: the set score, one row per model (score, shape, colour, worst view and its
  score, build seconds, photo seconds), the tools folder used, the run time, and a short hash of
  `bench.py` itself (`judge_sha`).
- `<model>.json`: that model's row (without the photo seconds) plus the shape, colour and score
  of each of the 24 views.
- `<model>.jpg`: six of the held-out angles, in pairs: the real model on the left, the object
  from the same camera on the right. Look at these; the number tells you that something is
  wrong, the picture tells you what.

`python bench/bench.py table <results folder>` prints the table again, lowest score first.

## The keep rule

```
python bench/bench.py compare <results A> <results B>
```

A is the baseline, B is the change. It prints the score before and after of every model that is in both runs and
ends with `KEEP` or `REVERT`. B is kept only if **all three** hold:

1. both runs cover the **same set of models**;
2. B's set score is **not lower** than A's;
3. **no single model drops by more than 1.0** point.

The exit code is 0 for KEEP and 1 for REVERT, so it can be used in a script. Rule 3 is what stops
a change that helps the average by breaking one kind of model.

## The judge is not to be changed by a round

A round that changes the app must not change `bench/bench.py`, `bench/judge_tools/`, the model
list, or the cached photos. The photos are taken by the judge's own copy of the photo script in
`bench/judge_tools/`, so editing `tools/` cannot change the truth. Scores are only comparable
between runs made with the same judge, the same model list and the same photos; `judge_sha` in
`scores.json` lets you check the first.

A change to the judge itself is a separate pull request, followed by a new baseline run.

## Your own models: `bench/models.local.json`

No model files are in the repository, and the list is yours: `bench/models.local.json`,
`bench/work/` and `bench/results/` are in `.gitignore` and are never committed.

Create `bench/models.local.json` as a JSON list, one entry per model, with a short unique `name`
(it becomes a folder and file name) and the `path` of the model file:

```json
[
 {"name": "knight",  "path": "C:/models/knight.glb"},
 {"name": "lantern", "path": "C:/models/lantern_2k.gltf"},
 {"name": "chair",   "path": "C:/models/chair.glb"}
]
```

Advice:

- Use files Blender can open; `.glb` and `.gltf` are what the bench has been run with.
- Mix kinds: characters, thin things (a sword, a fence), hollow things (a lantern, a chandelier),
  blocky things. A set of one kind tunes the app to that kind.
- Use models whose licence lets you use them, and do not commit them.
- **Adding or removing a model starts a new baseline.** `compare` answers REVERT when the
  two runs do not have the same models (the line ends with "(different model sets)", unless a
  model also dropped by more than 1.0, which is then named instead). After changing the
  list, make a new baseline run and point `bench/work/baseline.txt` at it (next section).
- Your scores are for your set. They can be compared with your own earlier runs, not with
  somebody else's numbers on other models.

## Trying one change by hand

```
python bench/bench.py run --tag baseline
        ... edit tools/ ...
python bench/bench.py run --tag my_change
python bench/bench.py compare bench/results/<..._baseline> bench/results/<..._my_change>
```

To test a copy of the tools without touching `tools/`, pass `--tools <folder>`. For a quick look
at a few models first, add `--only name1,name2` (a run with `--only` cannot pass `compare`
against a full run: the model sets differ).

## One round of the loop: `bench/round.py`

A round tries many independent changes against the same baseline and keeps only those the judge
accepts.

`round.py` has no help text: it needs a command and a round number, and it reads
`bench/work/baseline.txt` before doing anything.

**Before the first round**, make a baseline and write the full path of its results folder, on
one line, into `bench/work/baseline.txt`:

```
python bench/bench.py run --tag baseline
```

### 1. Open the round

```
python bench/round.py new <n> [--slots 20]
```

This makes `bench/work/round_<n>/` with:

- `BRIEF.md`: the current set score, the table of models (lowest first), and where the baseline
  pictures are;
- `p01` .. `p20` (or as many as `--slots`): each holds `tools/`, a private copy of the
  repository's `tools/` for one proposal;
- `_base/tools`: the tools as they were when the round opened.

### 2. Make proposals

Each proposal edits the `.py` files directly in **its own** `pNN/tools` and nothing else (other
files and subfolders are not looked at). One idea per slot. An optional `pNN/NOTE.md` describes
it; the first 150 characters of its first line go into the commit message if the change is kept. Slots left unchanged are skipped.

Read `BRIEF.md` and the `<model>.jpg` pictures of the lowest models first: that is where the
points are.

### 3. Judge the round

```
python bench/round.py judge <n> [--quick 6]
```

1. **Quick screen.** Every proposal that differs from the round's starting tools and compiles is
   laid on the current tools and run on a small subset: the `--quick` lowest-scoring models of
   the baseline plus its 2 highest. A proposal goes on only if its mean on that subset beats the
   baseline's by more than 0.02.
2. **Full test, one at a time.** The survivors are tried in order of quick gain. Each one's
   change is merged onto the **current** tools (a three-way merge per file, with the round's
   starting tools as the base), the **full** set is run, and `bench.py compare` decides.
3. **Keep.** On KEEP the merged `.py` files are copied into `tools/`, `tools/` is committed in a
   commit of its own, and that run becomes the baseline (`bench/work/baseline.txt` is updated) for the next candidate. On
   REVERT nothing in `tools/` changes.

A proposal is dropped with a line saying why if it has no change, does not compile, cannot be
merged onto the current tools (it changes the same lines as a change already kept, or the merged
files do not compile), or its quick run fails. In the full stage a proposal that no longer fits
is "left for the next round". If a game is open, the round stops with exit code 3, as the judge does.

Everything is appended to `bench/work/round_<n>/REPORT.md`, ending with
`round <n> done: <k> kept; SET SCORE a -> b`.

If the quick screen has already been run, `--cands p20=3.6,p19=3.5` skips it and sends the named
proposals (with their quick gains, used for the order) straight to the full test.

Notes:

- `judge` commits into the repository you run it in, with `git add tools`, so anything else
  changed under `tools/` goes into the same commit. Run it on a branch, with a clean `tools/`,
  and check `git log` afterwards: the report says "KEPT and committed" without checking that
  the commit itself went through.
- Running `new <n>` again for a round that exists **wipes its proposals** (the slots it makes
  again) without asking. Use a
  new number.
- The quick screen assumes the set has at least `--quick` + 2 models (8 by default). With a
  smaller set the same model is named in both the low and the high group and both quick means
  (baseline and proposal) come out too low, so the 0.02 margin is harder to reach; lower `--quick` so that `--quick` + 2 is no more than your number of models.
- Because every kept change must pass the full set on top of all earlier kept changes, the set
  score can only stay or go up within a round, and no model can lose more than 1.0 per kept change.

## The CPU tests

These need no graphics card, no Blender and no model files. The first takes well under a minute
on a desktop processor; the second starts many small processes and can take a minute or more.

```
python tests/run_without_pytest.py
python tests/test_bench_compare.py
```

or, with pytest installed:

```
python -m pytest tests -q
```

- `tests/test_core_small.py` (run by `run_without_pytest.py` where pytest is missing) builds two
  made-up objects, a sphere and a cube, as 16 small pictures (128 pixels, grid 64) and checks basic truths
  of `tools/true3d_core.py` on the CPU: the pictures are read back as written, an input view drawn again matches its own outline and colour,
  the solid's depth matches the picture's depth, a view that was not given still has the right
  outline, a ray that misses the object stays empty, and the volume is about right. 24 checks in
  all. Needs numpy, torch, Pillow and scipy.
- `tests/test_bench_compare.py` checks the keep rule of `bench.py compare` on made-up score files,
  and `round.py new` / `judge` (with the three-way merge) in a throw-away copy of the app in a
  temporary folder, with a stand-in for the build. Needs numpy, Pillow and git. Nothing in the
  repository is written. A few of its tests pin a known weak point as it behaves today (the notes
  above); such a test is rewritten when the weak point is fixed.

Two environment variables point the tests somewhere else: `TRUE3D_TOOLS` (the tools folder for
the core test) and `TRUE3D_BENCH` (the bench folder for the compare test). That is how to test a
proposal's own copy of the tools.

Run the CPU tests before sending a change. They are a check that nothing basic broke; only the
bench says whether the change made the objects better.

## Sending a change

Say in the pull request: the set score before and after, the number of models, the `compare`
output, and the kinds of models in your set. A change to `tools/` and a change to the judge do
not go in the same pull request.
