# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures the skin itself: a patch of the shape is slid out and in along its normal until the photos of one jet that see it
# agree best on what it shows. Each reading is how far the real skin stands off the shape there, in inches, out positive,
# with the agreement it rests on. Reads the shape as it stands, so run it again once fit.py has moved the shape.
#
# usage: python3 -B surface.py OUT.json [--reach INCHES] [--sets NAME,NAME] [--skins NAME,NAME]
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image

import airframe as air
import look
import parts

# Photos of one jet on one day, from places far enough apart to read depth
SETS = {
	"tanker": ("dvids8603290", "dvids8603283", "dvids8603275"),
	"smoke": ("dvids9954806", "dvids9954847"),
	"fields": ("dvids6549027", "dvids6549028", "dvids6549025"),
	"belly": ("dvids9954840", "dvids9954832"),
	"ramp": ("dvids6158895", "dvids6158900", "dvids6158899"),
}
WINGS = {"wingtop": 1, "wingunder": -1}
PATCH, ACROSS = 4.5, 11      # half a patch's width in inches, samples a side
STEP = 0.25


def samples(shape, skins, spacing=5.0):
	# Places on the skins, starboard and port, with their outward normals: [(skin, column, point, normal, tangent)]
	out = []
	for name in skins:
		if name in WINGS:
			face, wing = WINGS[name], air.Panel("wing", shape)
			for along in np.arange(100.0, 262, spacing):
				ring, next_ = (r[:80] if face > 0 else r[80:][::-1] for r in (wing.ring(along, 80), wing.ring(along + 1, 80)))      # front to back
				for s in np.arange(ring[0, 0] + spacing / 2, ring[-1, 0] - 1, spacing):
					here, more = (np.array([q, np.interp(q, *ring.T)]) for q in (s, s + 0.5))
					further = np.interp(s, *next_.T)
					n = np.cross([more[0] - here[0], more[1] - here[1], 0.0], [0.0, further - here[1], 1.0])
					n *= face * np.sign(n[1]) / np.linalg.norm(n)
					for side in (1, -1):
						out.append((name, 0, side, np.array([here[0], here[1], along * side]), n * [1, 1, side]))
			continue
		if name == "cowl":
			g, _ = parts.cowl(shape, 3.0)
		else:
			g = air.Skin(name, shape).grid(np.arange(6, 612 if name == "top" else 262, 3.0))
		du, dv = np.gradient(g, axis=0), np.gradient(g, axis=1)
		n = np.cross(dv, du)
		long = np.linalg.norm(n, axis=-1)
		n /= np.maximum(long, 1e-9)[..., None]
		if name in ("front", "cowl"):
			middle = g.mean(1, keepdims=True) + [0, 12, 0]
		else:
			middle = g.mean(1, keepdims=True) - [0, 25, 0]
		n *= np.sign(((g - middle) * n).sum(-1))[..., None]
		walk = np.cumsum(np.linalg.norm(np.diff(g, axis=1, prepend=g[:, :1]), axis=-1), 1)
		for i in range(1, len(g) - 1):
			want = np.arange(spacing / 2, walk[i, -1], spacing) + (i % 2) * spacing / 2
			for j in np.unique(np.searchsorted(walk[i], want).clip(1, g.shape[1] - 2)):
				if long[i, j] > 1e-3:
					for side in (1, -1):
						m = np.array([1, 1, side])
						out.append((name, int(j), side, g[i, j] * m, n[i, j] * m))
	return out


def bilinear(image, uv):
	h, w = image.shape
	x, y = uv[..., 0] - 0.5, uv[..., 1] - 0.5
	inside = (x > 1) & (y > 1) & (x < w - 2) & (y < h - 2)
	x, y = np.where(inside, x, 1.0), np.where(inside, y, 1.0)
	i, j = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
	a, b = (x - i).astype(np.float32), (y - j).astype(np.float32)
	v = image[j, i] * (1 - a) * (1 - b) + image[j, i + 1] * a * (1 - b) + image[j + 1, i] * (1 - a) * b + image[j + 1, i + 1] * a * b
	return np.where(inside, v, np.nan)


class View:
	def __init__(self, name, corner):
		self.name = name
		self.project, self.eye, size = look.through(name)
		image = Image.open(look.path(name)).convert("L")
		scale = 1400 / size[0]
		small = (1400, int(round(size[1] * scale)))
		self.scale = scale
		*_, self.depth = look.draw(corner, np.zeros((len(corner), 3)), lambda p: (self.project(p)[0] * scale, self.project(p)[1]), self.eye, small)
		inch = self.project(np.array([[300.0, 10, 0]]))[1][0]
		c = json.load(open(look.SOLVED))["photos"][name]["camera"]
		self.inch = c[0] / inch                     # pixels an inch at the jet's middle
		shrink = max(1, int(self.inch * PATCH * 2 / ACROSS / 1.2))       # smooth to the patch's own spacing
		self.shrink = shrink
		self.image = np.asarray(image.reduce(shrink) if shrink > 1 else image, np.float32)

	def sees(self, p, n):
		uv, z = self.project(p)
		x, y = (uv * self.scale).astype(int).T
		h, w = self.depth.shape
		ok = (x >= 2) & (y >= 2) & (x < w - 2) & (y < h - 2)
		x, y = np.where(ok, x, 0), np.where(ok, y, 0)
		away = self.eye - p
		facing = (away * n).sum(1) / np.linalg.norm(away, axis=1)
		return ok & (np.abs(self.depth[y, x] - z) < 5) & (facing > 0.22), facing

	def read(self, p):
		uv, _ = self.project(p.reshape(-1, 3))
		return bilinear(self.image, uv / self.shrink).reshape(p.shape[:-1])


def agreement(a, b):
	a = a - a.mean(-1, keepdims=True)
	b = b - b.mean(-1, keepdims=True)
	return (a * b).sum(-1) / np.maximum(np.sqrt((a * a).sum(-1) * (b * b).sum(-1)), 1e-6)


def measured(shape, sets, skins, reach):
	corner, _ = look.shape(shape)
	found = samples(shape, skins)
	p, n = np.array([f[3] for f in found]), np.array([f[4] for f in found])
	u = np.cross(n, [0, 0, 1.0])
	u /= np.maximum(np.linalg.norm(u, axis=1), 1e-9)[:, None]
	v = np.cross(n, u)
	g = np.linspace(-PATCH, PATCH, ACROSS)
	gu, gv = (k.ravel() for k in np.meshgrid(g, g))
	offsets = np.arange(-reach, reach + 1e-6, STEP)
	out = []
	for name in sets:
		views = [View(q, corner) for q in SETS[name]]
		sight = [w.sees(p, n) for w in views]
		for a in range(len(views)):
			for b in range(a + 1, len(views)):
				both = np.flatnonzero(sight[a][0] & sight[b][0])
				if not len(both):
					continue
				ea, eb = views[a].eye - p[both], views[b].eye - p[both]
				ta = ea / np.linalg.norm(ea, axis=1)[:, None] / np.maximum(sight[a][1][both], .2)[:, None]
				tb = eb / np.linalg.norm(eb, axis=1)[:, None] / np.maximum(sight[b][1][both], .2)[:, None]
				shift = np.linalg.norm(ta - tb, axis=1)           # how far the two photos' pictures part an inch off the skin
				both, shift = both[shift > 0.35], shift[shift > 0.35]
				for some in np.array_split(both, max(1, len(both) // 400)):
					flat = p[some, None] + u[some, None] * gu[:, None] + v[some, None] * gv[:, None]
					score = []
					for d in offsets:
						q = flat + n[some, None] * d
						score.append(agreement(views[a].read(q), views[b].read(q)))
					score = np.stack(score, 1)
					contrast = np.minimum(np.nanstd(views[a].read(flat), 1), np.nanstd(views[b].read(flat), 1))
					for row, k in enumerate(some):
						s = score[row]
						if not np.isfinite(s).all() or contrast[row] < 2.5:
							continue
						i = int(s.argmax())
						if i in (0, len(s) - 1):
							continue
						bend = s[i - 1] - 2 * s[i] + s[i + 1]
						d = offsets[i] + (STEP * 0.5 * (s[i - 1] - s[i + 1]) / bend if bend < 0 else 0)
						far = np.abs(offsets - offsets[i]) > 1.5
						out.append({"set": name, "pair": [views[a].name[5:], views[b].name[5:]], "skin": found[k][0], "column": found[k][1], "side": found[k][2],
							"at": [round(float(x), 2) for x in p[k]], "normal": [round(float(x), 4) for x in n[k]], "off": round(float(d), 3), "peak": round(float(s[i]), 3), "next": round(float(s[far].max()), 3)})
	return out


def main():
	get = lambda key, other: sys.argv[sys.argv.index(key) + 1] if key in sys.argv else other
	sets = get("--sets", ",".join(SETS)).split(",")
	skins = get("--skins", "top,front,cowl").split(",")
	out = measured(air.SHAPE, sets, skins, float(get("--reach", 6)))
	json.dump(out, open(sys.argv[1], "w"))
	good = [r for r in out if r["peak"] > 0.75 and r["peak"] - r["next"] > 0.12]
	print(len(out), "readings,", len(good), "firm")
	for name in sets:
		for skin in skins:
			r = [q for q in good if q["set"] == name and q["skin"] == skin]
			if len(r) > 5:
				d = np.array([q["off"] for q in r])
				print(f"  {name:8s} {skin:6s} {len(r):5d} firm: median {np.median(d):+.2f} in, half within {np.percentile(np.abs(d - np.median(d)), 50):.2f} of it, nine in ten under {np.percentile(np.abs(d), 90):.2f}")


if __name__ == "__main__":
	main()
