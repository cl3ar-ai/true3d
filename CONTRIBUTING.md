# Contributing to True 3D

True 3D builds a 3D-looking object from 16 pictures of a model. It is MIT licensed, and bug reports and changes are welcome.
Everything goes through the project page: https://github.com/cl3ar-ai/true3d

## Reporting a bug

Open an issue on the project page. A report that can be acted on has:

1. What you did: the exact command, or the buttons you pressed in the app window, in order.
2. What you expected, and what happened instead. Paste the full error text; do not retype it.
3. Your setup: Windows version, graphics card and its memory, Python version, PyTorch version, Blender version.
4. The version of True 3D: the commit (`git rev-parse --short HEAD`) or the name of the release file you installed.
5. A picture of the wrong result if the bug is something you see, with the angle it was seen from.
6. The model, if you are allowed to share it, or a free model that shows the same fault. Never attach a model you have no right to pass on.

One fault per issue. If the object is built but looks wrong from some angle, say which of the 16 pictures look right and which side is wrong:
that usually tells where the fault is.

Parts marked "draft" or "untested" (the engine folders) are known to be unproven; reports from a real engine are especially useful there.

## Proposing a change

1. Open an issue first for anything larger than a small fix, so the idea can be agreed before you write it.
2. Fork, make a branch, keep the change to one thing. A fix and a clean-up are two pull requests.
3. Run the tests (below). They need no graphics card and no Blender.
4. If your change touches how the object is built or drawn (`tools/true3d_core.py` and what it calls) and you have a graphics card, run the bench (below) and put the numbers in the pull request.
5. In the pull request say what changed, why, what you ran, and the numbers it gave. Say plainly what you did not check.

### Run the tests

The core test needs numpy, pillow, scipy and PyTorch (the CPU build is enough). The bench test needs only numpy and pillow.

With pytest:

    cd tests
    python -m pytest test_core_small.py -q
    python -m pytest test_bench_compare.py -q

Without pytest:

    cd tests
    python run_without_pytest.py
    python test_bench_compare.py

`run_without_pytest.py` runs the core checks (a sphere and a cube built from 16 made-up pictures on a small grid) and ends with a line such as
`24 checks, 0 failed, 94.7 s`. `test_bench_compare.py` checks the bench's keep-or-revert rule and the round script on made-up scores and ends
with the line `22 run, 0 failed`. On a processor alone the bench test takes about a minute and the core checks about two minutes, longer on a
busy machine. The core test sets the device to the processor by itself.
If you keep the tools somewhere else, point the `TRUE3D_TOOLS` variable at that folder; `TRUE3D_BENCH` does the same for the bench folder.

A change that adds behaviour adds a check for it. Tests are `test_...` functions with plain `assert`. The files carry small stand-ins for the
few pytest names they use (a fixture, `parametrize`), so keep to those names if the test must also run without pytest.

### Run the bench (needs Windows, a graphics card and Blender)

The bench is the judge: it builds each model from its 16 pictures, draws it from 24 cameras the build never saw, and compares those with pictures
of the real model. Outline and colour give a score from 0 to 100 per model; the set score is the mean.

    python bench/bench.py run --tag before                 (on the unchanged code)
    python bench/bench.py run --tag after                  (with your change)
    python bench/bench.py compare <results before> <results after>

Each run writes a folder `bench/results/<stamp>_<tag>`; those two folders are what `compare` takes.
The models come from your own list in `bench/models.local.json`, which is never committed; use models you have the right to use.
A change is kept only if `compare` says KEEP: both runs used the same models, the set score is not lower, and no single model drops by more
than 1.0. Otherwise it prints REVERT.
Scores are only comparable between runs on the same model list, so always report before and after from your own machine.

A change under test must not touch the judge: `bench/bench.py`, `bench/judge_tools/`, the model list, or the cached pictures of the real models.
A change to the judge itself is its own pull request, with the reason.

If you have no graphics card, say so in the pull request; a maintainer will run the bench.

## Coding conventions

These are what the files in `tools/` already do. Follow the file you are in.

- **Author notice first.** Every source file starts with the notice (line 1 in the Python files), unchanged:

      # True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d

  New files get the same line (with the comment sign of their language). The two Godot draft files still carry a shorter line.
- **Then a short description with the command line.** Under the notice, a docstring or comment says what the file does and shows how to run it
  with its arguments and options, and names its units where they matter. Someone should be able to use the tool from that text alone.
- **No new dependencies.** The tools use the Python standard library, numpy, pillow, scipy and PyTorch, and nothing else
  (`requirements.txt` lists the first three and points to the PyTorch install page; the scripts that run inside Blender use Blender's own
  `bpy`). The window uses tkinter, which comes with Python. A change that needs another package will be asked to do without it.
- **One file, one tool.** Each script is run from the command line and reads its arguments itself; shared maths lives in a module the others
  import (`true3d_core.py`, `body_skel.py`, `bvh_pose.py`). No package layout.
- **The device is read from one place.** Code that makes tensors uses `DEV` from `true3d_core`. Do not write `"cuda"` anywhere else, so the tests
  can run everything on a processor. (`tools/glow_filter.py` still names the graphics card directly; do not copy that.)
- **Switches have a default and a way off.** A new behaviour that can change a result is on by default only when the bench says it helps, and has
  a named switch to turn it off (as the outline trim has: `SL_TRIM=0`).
- **Comments say why.** A comment explains the reason or the measurement behind a line, not what the line does.
- **Plain words.** In comments, messages, file names and documents: short everyday words, real units, numbers where there are numbers.
  Say "untested" when something is untested.
- **Nothing private or built goes in.** No model files, no pictures made from models you cannot pass on, no folder paths from your own machine,
  no results folders. The `.gitignore` already keeps `in/`, `out/`, `work/`, `dist/`, the bench's work and results and the model list out.
- **Commit messages** start with the part touched and say what changed in one line, with the measurement if there is one
  (for example `Bench: ...`, `App window: ...`, `Round script: ...`).

## Licence

By sending a change you agree that it is published under the project's MIT licence (see `LICENSE`).
