"""bake.py FOLDER KIND-SEED OUT.png [thick] [hot]: what a simulated burst shows from its side, frame by frame, and a sheet of it lit as the game would"""
import sys, glob, numpy as np
from PIL import Image
folder, name, out = sys.argv[1:4]; THICK = float(sys.argv[4]) if len(sys.argv) > 4 else 9.0; HOT = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0; FIRE = 14.0
files = sorted(glob.glob(f"{folder}/{name}-*.npz")); every = max(1, len(files) // 16)
# light turned once, a few times and many: the more often, the further it gets and the less it knows where it came from
def scatter(depth): return 0.50 * np.exp(-0.5 * depth) + 0.32 * np.exp(-0.12 * depth) + 0.18 * np.exp(-0.03 * depth)
def bake(path):
    z = np.load(path); D = z["density"].astype(np.float32) / 31.875; h, n, w = D.shape; F = z["flame"].astype(np.float32) / 127.5 if z["flame"].size == D.size else np.zeros_like(D); step = 4.0 / w
    if len(sys.argv) > 7: D = np.power(D, float(sys.argv[7]))
    smoke = D * THICK * step; fire = F * FIRE * step; t = smoke + fire; before = np.cumsum(t, 1) - t; a = 1 - np.exp(-t); see = np.exp(-before) * a
    alpha = see.sum(1); weigh = see / np.maximum(alpha, 1e-4)[:, None]
    lights = []
    for axis in (2, 0, 1):
        c = np.cumsum(smoke, axis); total = np.take(c, [-1], axis); low = c - 0.5 * smoke; high = total - low
        lights.append([(scatter(high) * weigh).sum(1), (scatter(low) * weigh).sum(1)])   # from the axis's far side, from its near side
    (right, left), (top, bottom), (back, front) = lights
    heat = (see * F * fire / np.maximum(t, 1e-6)).sum(1)   # what is seen burning, by how hot it is and how much of it smoke hides
    return dict(alpha=alpha, right=right, left=left, top=top, bottom=bottom, back=back, front=front, glow=heat * HOT)
def shade(b, sun=(0.55, 0.65, 0.52), beam=(1.0, 0.95, 0.86), sky=(0.36, 0.46, 0.62), sea=(0.10, 0.14, 0.2), white=0.5, hot=1.0):
    s = np.array(sun) / np.linalg.norm(sun); m = [b["right"] if s[0] > 0 else b["left"], b["top"] if s[1] > 0 else b["bottom"], b["front"] if s[2] > 0 else b["back"]]
    direct = sum(s[i] ** 2 * m[i] for i in range(3)); around = (b["right"] + b["left"] + b["front"] + b["back"]) / 4
    c = np.stack([white * (2.6 * beam[i] * direct + sky[i] * (0.5 * b["top"] + 0.5 * around) + sea[i] * b["bottom"]) for i in range(3)], -1) * b["alpha"][..., None]
    g = b["glow"] * hot; c += np.stack([6.0 * g ** 1.5, 2.3 * g ** 2.3, 0.6 * g ** 3.6], -1)
    return c, b["alpha"]
def aces(x): x = x * 0.75; return np.clip(x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14), 0, 1) ** (1 / 2.2)
def small(a, side=256): return np.asarray(Image.fromarray(a.astype(np.float32)).resize((side, side), Image.BOX if a.shape[0] > side else Image.BICUBIC))
def maps(out):   # every frame's eight pictures, square, for the packer
    keep = {k: [] for k in ("right", "left", "top", "bottom", "front", "back", "alpha", "glow")}
    for f in files:
        b = bake(f)
        for k in keep: keep[k].append(small(b[k][::-1] * (b["alpha"][::-1] if k not in ("alpha", "glow") else 1)))   # the lights weighed by what is there, for the shrinking
    a = np.maximum(np.stack(keep["alpha"]), 1e-4)
    np.savez_compressed(out, **{k: (np.stack(v) / (a if k not in ("alpha", "glow") else 1)).astype(np.float16) for k, v in keep.items()})
if __name__ == "__main__" and out.endswith(".npz"): maps(out)
elif __name__ == "__main__":
    tiles = []
    for f in files[::every][:16]:
        b = bake(f); c, a = shade(b, white=float(sys.argv[6]) if len(sys.argv) > 6 else 0.12); ground = np.array([0.16, 0.28, 0.47]); tiles.append((aces(c + (1 - a[..., None]) * ground)[::-1] * 255).astype(np.uint8))
    h, w = tiles[0].shape[:2]; rows = [np.concatenate(tiles[i:i + 8], 1) for i in range(0, len(tiles), 8)]
    Image.fromarray(np.concatenate([r if r.shape[1] == w * 8 else np.pad(r, ((0, 0), (0, w * 8 - r.shape[1]), (0, 0))) for r in rows], 0)).save(out)
