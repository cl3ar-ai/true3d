# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
# skin_match_grey.py <originals folder> <aligned edited folder> <out folder> "<unedited stem>=<neighbour stem>,<neighbour stem>" ...
# For an angle the artist did not edit: learn how the edit changed the plain (unpainted) surface in the neighbouring
# edited pictures (a straight line per colour channel, original value -> edited value, fitted only on pixels the edit
# left close to the original), and apply that same line to the unedited original. Copies every aligned edited picture
# into the out folder and adds the tone-matched ones, so the out folder can go straight into skin.py apply.
import sys, os, shutil
import numpy as np
from PIL import Image

O, A, D = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(D, exist_ok=True)
for f in sorted(os.listdir(A)):
    if f.lower().endswith('.png'):
        shutil.copyfile(os.path.join(A, f), os.path.join(D, f))

def load(p):
    return np.asarray(Image.open(p).convert('RGBA')).astype(np.float64)

def line(stem):
    o, e = load(os.path.join(O, stem + '.png')), load(os.path.join(A, stem + '.png'))
    m = o[..., 3] > 128
    lo, le = o[..., :3].mean(-1), e[..., :3].mean(-1)
    plain = m & (np.abs(le - lo) < 35)            # the edit left this pixel close to the original: bare surface
    out = []
    for c in range(3):
        a, b = np.polyfit(o[..., c][plain], e[..., c][plain], 1)
        out.append((a, b))
    print('  neighbour %-28s plain %5.1f %% of object  gain/offset %s' % (
        stem, 100.0 * plain.sum() / m.sum(), ' '.join('%.3f/%+.1f' % ab for ab in out)))
    return np.array(out)

for spec in sys.argv[4:]:
    stem, nb = spec.split('=')
    print(stem)
    L = np.mean([line(s) for s in nb.split(',')], axis=0)
    o = load(os.path.join(O, stem + '.png'))
    m = o[..., 3] > 128
    before = o[m][:, :3].mean(0)
    for c in range(3):
        o[..., c] = np.clip(o[..., c] * L[c, 0] + L[c, 1], 0, 255)
    Image.fromarray(o.round().astype(np.uint8), 'RGBA').save(os.path.join(D, stem + '.png'))
    print('  applied gain/offset %s  mean %s -> %s' % (
        ' '.join('%.3f/%+.1f' % tuple(ab) for ab in L), before.round(1), o[m][:, :3].mean(0).round(1)))
print('wrote', len([f for f in os.listdir(D) if f.endswith('.png')]), 'pictures to', D)
