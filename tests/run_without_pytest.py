# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
"""Runs test_core_small.py where pytest is not installed: a tiny stand-in for the few pytest names the file uses.
Use real pytest when you have it; this only exists so the checks can run in a bare environment."""
import importlib, shutil, sys, tempfile, time, traceback, types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
fake = types.ModuleType("pytest")
fake.importorskip = importlib.import_module
fake.fixture = lambda **kw: (lambda fn: setattr(fn, "_params", kw.get("params")) or fn)
def _param(names, values): return lambda fn: setattr(fn, "_cases", values) or fn
fake.mark = types.SimpleNamespace(parametrize=_param)
def _skip(msg, **kw): raise SystemExit("skip: " + msg)
fake.skip = _skip
sys.modules["pytest"] = fake
import test_core_small as T

_made = []
class _Tmp:
    def mktemp(self, name): _made.append(Path(tempfile.mkdtemp(prefix="true3d_" + name + "_"))); return _made[-1]

t0 = time.time(); bad = 0; n = 0
for shape in T.obj._params:
    o = T.obj(types.SimpleNamespace(param=shape), _Tmp())
    for name in [k for k in dir(T) if k.startswith("test_")]:
        fn = getattr(T, name)
        for case in getattr(fn, "_cases", [None]):
            n += 1
            try: fn(o) if case is None else fn(o, case)
            except Exception:
                bad += 1; print("FAIL", shape, name, case); traceback.print_exc(limit=2)
for p in _made: shutil.rmtree(p, ignore_errors=True)          # the pictures written for the test
print("%d checks, %d failed, %.1f s" % (n, bad, time.time() - t0)); sys.exit(1 if bad else 0)
