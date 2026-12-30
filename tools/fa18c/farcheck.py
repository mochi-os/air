#!/usr/bin/env python3
"""Check the F/A-18C's distant models (fa18c-far.glb, from stages.py and decimate.py) against the jet
they stand in for (pose.json, our model posed as the engine draws it, every store part shown):
  parts     airframe, up, down, burner, far and every store part pose.json names are all there, each
            within its triangle budget
  place     nearly every vertex lies on the posed jet (gear up for airframe, up, burner, far and the
            store parts; gear down for down), each store part on its own part, and each stage spans
            the jet as the full model does
  colour    the stages carry the jet's colours: each part's area-weighted mean is that of the skin it was cut from
            (stages.py), the far silhouette's the airframe's, and a round's its model's
and, given --rounds, the rounds' distant stage (rounds-far.glb) against each round's model: every
round there, within its budget, on its model and spanning it.
-v also draws side, top and front views of each stage and of the full jet to views.png.
Exits non-zero on a failure.
Usage: farcheck.py [-v] [fa18c-far.glb] [pose.json] [--rounds rounds-far.glb aim9m.glb aim120c.glb ...]"""
import json, struct, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
BUDGET = {'airframe': 4300, 'up': 350, 'down': 750, 'burner': 100, 'far': 450, 'pylon_5': 100, 'aim9m': 130, 'aim9x': 130, 'aim120c': 160, 'pl10': 140, 'pl15': 160, 'yj83k': 190, 'mica-infrared': 140, 'mica-radar': 140, 'hammer': 180, 'scalp': 440, 'at730': 130, 'aster30': 310, 'ceptor': 140, 'rim162': 210, 'rim116': 170, 'sm2': 510, 'sm6': 810, 'hhq9': 310, 'r77m': 160, 'r74m2': 190, 'kh58_open': 190, 'agm88': 190, 'kh69_open': 230, 'agm65d': 330, 'agm65e': 330, 'agm65g': 330, 'agm65h': 330, 'agm65l': 330, 'lau117': 210, 'lau88': 310, 'cbu87': 310, 'cbu97': 310, 'cbu103': 310, 'cbu105': 310, 'alq184': 250, 'ter9a': 410, 'lau105': 210, 'tank600': 250, 'bsu49': 250, 'gbu10_plain': 410, 'gbu12_plain': 410, 'gbu31_plain': 410, 'gbu38_plain': 410, 'gbu54_plain': 410, 'suu25': 170}
KINDS = {'pylon_': 70, 'rack_': 60, 'launcher_': 50, 'rail_': 50, 'tank_': 110, 'ejector_': 30, 'pod': 230, 'conformal_': 170}   # a store part's, by its kind
ROUND = 0.02              # metres: a round's distant stage lies within this of its model, under half a pixel at the 80 px
                          # its stage was built to be drawn at (a fin's thin edge collapses about a centimetre off)
SIDES = 0.05              # how far a stage's port and starboard areas may differ, as a share of either
NEAR, ON = 0.10, 0.97     # this share of a stage's vertices lies within NEAR metres of the posed jet
SPAN = 0.30               # metres a stage's extent may fall short of the full jet's
COLOUR = 0.08             # how far a stage's mean linear colour may stray from what it stands in for


def load(path, sky=False):
    # each part's triangles and their corners' colours, with the share of the sky each sees after them when sky is asked
    # for (stages.py): Blender writes a fourth value whether or not it was given one
    d = Path(path).read_bytes(); cl = struct.unpack('<I', d[12:16])[0]
    G = json.loads(d[20:20 + cl]); b = d[20 + cl + 8:]
    CT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}; NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
    def rd(ai):
        a = G['accessors'][ai]; bv = G['bufferViews'][a['bufferView']]
        x = np.frombuffer(b, dtype=CT[a['componentType']], count=a['count'] * NC[a['type']], offset=bv.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(a['count'], -1).astype(np.float64)
        return x / 65535.0 if a['componentType'] == 5123 and a.get('normalized') else x
    out = {}
    for n in G['nodes']:
        if 'mesh' not in n: continue
        for k in ('translation', 'rotation', 'scale', 'matrix'):
            if k in n: raise ValueError(f"{n.get('name')} carries a node {k}: the stages must sit in the model's own frame")
        p = G['meshes'][n['mesh']]['primitives'][0]
        v = rd(p['attributes']['POSITION']); c = rd(p['attributes']['COLOR_0'])[:, :4 if sky else 3]
        i = rd(p['indices']).astype(np.int64).reshape(-1, 3)
        out[n['name']] = (v[i], c[i])
    return out


def budget(name):
    if name in BUDGET: return BUDGET[name]
    return next((n for prefix, n in KINDS.items() if name.startswith(prefix)), None)


def posed(pose, gear, store=None):
    # the posed jet's triangles; given a store, that store part's alone, and given False the jet with none
    tris, cols = [], []
    for m in pose[gear]:
        if store is False and m.get('store'): continue
        if store not in (None, False) and m.get('store') != store: continue
        p = np.array(m['positions'], np.float64).reshape(-1, 3)
        idx = np.array(m['indices'] if m['indices'] is not None else range(len(p)), np.int64)
        tris.append(p[idx[:len(idx) // 3 * 3]].reshape(-1, 3, 3))
    return np.concatenate(tris)


def on(vertices, surface_points, cell):
    cells = {tuple(k) for k in np.floor(surface_points / cell).astype(np.int64)}
    steps = [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)]
    keys = np.floor(vertices / cell).astype(np.int64)
    return float(np.mean([any((x + i, y + j, z + k) in cells for i, j, k in steps) for x, y, z in keys]))


def surface(tris, spacing):
    # points over every triangle, no further apart than spacing
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    k = np.clip(np.ceil(np.max(np.stack([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - a, axis=1)]), 0) / spacing).astype(int), 1, 60)
    pts = [a, b, c]
    for n in np.unique(k):
        sel = k == n
        u, v = np.meshgrid(np.arange(n + 1) / n, np.arange(n + 1) / n); keep = (u + v) <= 1; u, v = u[keep], v[keep]
        pts.append((a[sel, None] + u[None, :, None] * (b - a)[sel, None] + v[None, :, None] * (c - a)[sel, None]).reshape(-1, 3))
    return np.concatenate(pts)


def area(tris, side):
    # the area on one side of the centreline (side -1 port, 1 starboard), a triangle that crosses it cut there: given
    # whole to the side its middle lies on, the few large ones of a wide body leaned a symmetric jet 6% to one side
    total = 0.0
    for tri in tris:
        ring = []
        for a, b in zip(tri, np.roll(tri, -1, 0)):
            p, q = a[2] * side, b[2] * side
            if p >= 0: ring.append(a)
            if p * q < 0: ring.append(a + (b - a) * p / (p - q))
        if len(ring) > 2:
            r = np.array(ring)
            total += np.linalg.norm(np.cross(r[1:-1] - r[0], r[2:] - r[0]).sum(0)) / 2
    return float(total)


def area_mean(tris, cols):
    area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2
    return (cols.mean(1) * area[:, None]).sum(0) / max(area.sum(), 1e-9)


def strays(name, mean, skin):
    # the failure of a part whose mean colour is not its skin's, if it is one, nor the share of the sky it sees where the
    # skin tells it (stages.py); a part that carries none sees all of it, as the game draws it
    mean = np.append(mean, 1.0)[:len(skin)]
    return [f'{name} colour {np.round(mean, 3).tolist()} strays from its skin {np.round(skin, 3).tolist()}'] if np.abs(mean - np.array(skin)).max() > COLOUR else []


def check(far_path, pose_path, verbose=False):
    failures = []
    stages = load(far_path, sky=True); pose = json.loads(Path(pose_path).read_text())
    up, down, bare = posed(pose, 'up'), posed(pose, 'down'), posed(pose, 'up', False)
    full = {'up': surface(up, NEAR / 2), 'down': surface(down, NEAR / 2)}
    stores = sorted({m['store'] for m in pose['up'] if m.get('store')})
    if not stores: failures.append('pose.json names no store parts')
    for name in ['airframe', 'up', 'down', 'burner', 'far'] + stores:
        if name not in stages: failures.append(f'{name} missing'); continue
        tris, cols = stages[name]
        if budget(name) is None: failures.append(f'{name}: no budget'); continue
        if len(tris) > budget(name): failures.append(f'{name}: {len(tris)} triangles, over {budget(name)}')
        if not len(tris): failures.append(f'{name}: no triangles'); continue
        # a store part is judged against its own part, so one laid on another station's fails
        surface_points = surface(posed(pose, 'up', name), NEAR / 2) if name in stores else full['down' if name == 'down' else 'up']
        share = on(tris.reshape(-1, 3), surface_points, NEAR)
        if share < ON: failures.append(f'{name}: only {share:.1%} of its vertices on the posed {"part" if name in stores else "jet"}')
        print(f'{name}: {len(tris)} triangles, {share:.1%} on the posed {"part" if name in stores else "jet"}')
        if name in pose.get('colours', {}): failures += strays(name, area_mean(tris, cols), pose['colours'][name])
    extra = sorted(set(stages) - set(['airframe', 'up', 'down', 'burner', 'far'] + stores))
    if extra: failures.append(f'parts pose.json does not name: {extra}')
    for name in ('airframe', 'far'):
        if name not in stages: continue
        span = np.ptp(stages[name][0].reshape(-1, 3), 0); want = np.ptp(bare.reshape(-1, 3), 0)   # the stage carries no stores
        if (want - span).max() > SPAN: failures.append(f'{name}: spans {np.round(span, 2).tolist()} m of {np.round(want, 2).tolist()}')
        # the jet is symmetric about its centreline (z = 0): a collapse that took one wing leaves its halves unequal
        port, starboard = (area(stages[name][0], side) for side in (-1, 1))
        if abs(port - starboard) > SIDES * (port + starboard) / 2: failures.append(f'{name}: {port:.1f} m2 to port against {starboard:.1f} to starboard')
    if 'airframe' in stages and 'far' in stages:
        a = area_mean(*stages['airframe']); f = area_mean(*stages['far'])
        print(f'colour: airframe {np.round(a, 3).tolist()}, far {np.round(f, 3).tolist()}')
        # its paint alone: an outline has no hollows, and so sees more of the sky
        if np.abs(a - f)[:3].max() > COLOUR: failures.append(f'far colour {np.round(f, 3).tolist()} strays from the airframe {np.round(a, 3).tolist()}')
        if a[:3].max() < 0.05: failures.append('airframe colours are near black')
    if verbose: views(stages, up, HERE / 'views.png')
    return failures


def rounds(far_path, models):
    # each round's distant stage against its own model: there, within its budget, on it, spanning it and in its colours
    sys.path[:0] = [str(HERE.parent / 'verify'), str(HERE)]
    import model as mod, stages as cut
    failures = []
    stages = load(far_path)
    for path in models:
        name = Path(path).stem
        if name not in stages: failures.append(f'{name} missing'); continue
        tris, cols = stages[name]
        whole = mod.Model(path).triangles()
        if len(tris) > BUDGET[name]: failures.append(f'{name}: {len(tris)} triangles, over {BUDGET[name]}')
        share = on(tris.reshape(-1, 3), surface(whole, ROUND / 2), ROUND)
        if share < ON: failures.append(f'{name}: only {share:.1%} of its vertices on its model')
        span, want = np.ptp(tris.reshape(-1, 3), 0), np.ptp(whole.reshape(-1, 3), 0)
        if (want - span).max() > 0.1 * want.max(): failures.append(f'{name}: spans {np.round(span, 3).tolist()} m of {np.round(want, 3).tolist()}')
        failures += strays(name, area_mean(tris, cols), area_mean(*cut.skin(path)[:2]))
        print(f'{name}: {len(tris)} triangles, {share:.1%} on its model, spanning {np.round(span, 3).tolist()} of {np.round(want, 3).tolist()} m')
    extra = sorted(set(stages) - {Path(p).stem for p in models})
    if extra: failures.append(f'rounds the models do not name: {extra}')
    return failures


def views(stages, up, out):
    from PIL import Image, ImageDraw
    loadout = [v for k, v in stages.items() if k not in ('airframe', 'up', 'down', 'burner', 'far')]   # every store part, shown on the airframe's row
    rows = [('full', [(up, np.full((len(up), 3, 3), 0.35))])] + [(n, [stages[n]] + ([stages['up']] + loadout if n == 'airframe' else [])) for n in ('airframe', 'far', 'down')]
    W, H, pad = 360, 360, 10   # square cells: the top view runs the jet's length up the cell
    img = Image.new('RGB', (3 * W, len(rows) * H), (40, 40, 48)); d = ImageDraw.Draw(img)
    pts = up.reshape(-1, 3); lo, hi = pts.min(0), pts.max(0); scale = (W - 2 * pad) / np.ptp(pts, 0).max()
    light = np.array([0.4, 0.8, 0.45]); light /= np.linalg.norm(light)
    for r, (label, parts) in enumerate(rows):
        for col, (ax, ay, depth) in enumerate(((2, 1, 0), (2, 0, 1), (0, 1, 2))):   # side, top, front
            tris = np.concatenate([t for t, _ in parts]); cols = np.concatenate([c for _, c in parts])
            n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]); n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
            shade = 0.35 + 0.65 * np.abs(n @ light)
            order = np.argsort(tris[:, :, depth].mean(1))
            for i in order:
                t = tris[i]; c = np.clip(cols[i].mean(0)[:3] ** (1 / 2.2) * shade[i], 0, 1)
                xy = [(col * W + pad + (p[ax] - lo[ax]) * scale, r * H + H - pad - (p[ay] - lo[ay]) * scale) for p in t]
                d.polygon(xy, fill=tuple(int(x * 255) for x in c))
        d.text((4, r * H + 4), label, fill=(255, 255, 255))
    img.save(out); print(f'wrote {out}')


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '-v']
    given = args[args.index('--rounds') + 1:] if '--rounds' in args else []
    args = args[:args.index('--rounds')] if '--rounds' in args else args
    bad = check(args[0] if args else HERE / 'fa18c-far.glb', args[1] if len(args) > 1 else HERE / 'pose.json', '-v' in sys.argv)
    if given: bad += rounds(given[0], given[1:])
    for f in bad: print('FAIL', f)
    print('ALL PASS' if not bad else 'FAILED')
    sys.exit(1 if bad else 0)
