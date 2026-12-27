"""throw.py SEED FRAMES OUT: what a burst on the sea or the ground throws up, as falling drops: jets fly out together,
the quick ahead of the slow, string out, shed a mist that hangs, and fall back. Kept as sim.py keeps a burst."""
import sys, numpy as np
SEED, FRAMES, OUT = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]; rng = np.random.default_rng(SEED)
W, H = (int(sys.argv[4]), 2 * int(sys.argv[4])) if len(sys.argv) > 4 else (192, 384); SIDE = 4.0; TALL = 8.0; CELL = SIDE / W; G = 5.2; LAST = 3.6   # a domain 4 by 4 by 8, its floor at the bottom
JETS = 130; lean = 0.27 * rng.random(JETS) ** 0.8; turn = rng.random(JETS) * 6.283; fast = (8.6 * np.cos(lean) ** 3) * (0.34 + 0.66 * rng.random(JETS) ** 1.2)
way = np.stack([np.sin(lean) * np.cos(turn), np.sin(lean) * np.sin(turn), np.cos(lean)], 1); thick = 0.02 + 0.06 * rng.random(JETS) ** 1.7
N = 3000000; jet = rng.integers(0, JETS, N); pace = rng.random(N) ** 0.55; drop = rng.random(N) ** 2; spread = rng.normal(size=(N, 3)); lump = rng.random(N)
speed = (fast[jet] * (0.12 + 0.88 * pace))[:, None] * way[jet] + spread * (thick[jet] * (0.5 + 0.9 * (1 - pace) + 1.2 * drop))[:, None]
drag = 0.25 + 1.5 * drop ** 2   # fine drops are held up by the air, large ones fly on
rng2 = rng.normal(size=(N, 3)); mist = rng.random(N) < 0.55; left = rng.random(N)
def blur(a, r):
    if r < 1: return a
    for axis in range(3):
        n = a.shape[axis]; c = np.cumsum(a, axis, dtype=np.float32); c = np.concatenate([np.zeros_like(np.take(c, [0], axis)), c], axis); a = (np.take(c, np.minimum(np.arange(n) + r + 1, n), axis) - np.take(c, np.maximum(np.arange(n) - r, 0), axis)) / (2 * r + 1)
    return a
def noise(shape, step, seed):
    g = np.random.default_rng(seed); small = g.random([s // step + 3 for s in shape]).astype(np.float32); at = [np.arange(s) / step for s in shape]; out = small
    for axis, a in enumerate(at):
        k = a.astype(int); f = (a - k).astype(np.float32); f = f * f * (3 - 2 * f); s = [1, 1, 1]; s[axis] = -1; out = np.take(out, k, axis) * (1 - f).reshape(s) + np.take(out, k + 1, axis) * f.reshape(s)
    return out
coarse = noise((H, W, W), W // 9, 1) * 0.5 + noise((H, W, W), W // 20, 2) * 0.5
for order, t in enumerate(LAST * np.linspace(0, 1, FRAMES) ** 1.6 + 0.02):
    e = (1 - np.exp(-drag * t)) / drag; fall = G * (t - e) / drag   # flown against the air, falling
    p = speed * e[:, None]; p[:, 2] -= fall; p += (thick[jet] * (1.35 - pace))[:, None] * spread * 0.6   # each thins towards its tip
    late = left * 1.6; hung = mist & (t > late); eh = (1 - np.exp(-drag * late)) / drag; fh = G * (late - eh) / drag   # what a jet sheds on its way hangs there, swelling and sinking
    q = speed * eh[:, None]; q[:, 2] -= fh; age = np.maximum(t - late, 0); q += rng2 * (0.10 + 0.30 * age ** 0.75)[:, None]; q[:, 2] -= 0.16 * age
    grid = np.zeros((H, W, W), np.float32)
    for who, where, strong, wide in ((~hung, p, 1.0, max(1, W // 110)), (hung, q, 1.1 * np.exp(-0.75 * age), W // 40)):
        a = where[who]; k = np.stack([a[:, 2] / CELL, a[:, 1] / CELL + W / 2, a[:, 0] / CELL + W / 2], 1).astype(int); ok = (k[:, 0] >= 0) & (k[:, 0] < H) & (k[:, 1] >= 0) & (k[:, 1] < W) & (k[:, 2] >= 0) & (k[:, 2] < W) & (a[:, 2] >= 0)
        g = np.bincount(np.ravel_multi_index(k[ok].T, grid.shape), (strong * (0.4 + 1.2 * lump))[who][ok] if not np.isscalar(strong) else (0.4 + 1.2 * lump)[who][ok], grid.size).reshape(grid.shape).astype(np.float32)
        grid += blur(blur(g, wide), wide) * (1.0 if who is not hung else 1.5) * (W / 192) ** 3 * 1.8 * 420000 / N
    grid *= np.clip(0.25 + 1.5 * coarse, 0, 2)
    grid *= np.clip((LAST + 0.02 - t) / 1.6, 0, 1) ** 1.2   # it thins away, and does not break up
    np.savez_compressed(f"{OUT}/spout-{SEED}-{order:03d}.npz", density=(np.clip(grid, 0, 8) * 31.875).astype(np.uint8), flame=np.zeros((1, 1, 1), np.uint8))
