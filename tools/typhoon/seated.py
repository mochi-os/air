# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds the cockpit in fewer faces to the whole one (cockpit.py --whole), as same.py does the jet: both are drawn from places over
# the head's travel, the controls at rest and at two other settings, and from round and above it, where the model viewer looks in,
# and compared a pixel at a time for what shows, where it lies, how it is shaded, its colour, and whether the sun reaches it, from
# all over the sky, past the cockpit's own parts. After the Rafale's.
#
# usage: python3 -B seated.py WHOLE.glb FEWER.glb [--view K/N] [--backs]
#	--view: some of the views, to run them side by side; --backs: the sun held off by the faces turned from it alone, as three.js has
#	it where the engine does not ask for both sides (engine.ts pit_new_attach)
import importlib.util
import itertools
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import cockpit  # noqa: E402
import same  # noqa: E402
import sighted  # noqa: E402

spec = importlib.util.spec_from_file_location("seats", HERE.parent / "a10" / "cockpit" / "unseen.py")
seats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seats)
same = same.same      # the F-16's
WIDE, HIGH, ACROSS = 640, 480, 78.0     # pixels, and degrees
LONGEST = 120.0     # mm: longer faces are cut, since one that passes the eye is left out whole
MOVED, TURNED, TINT = 0.6, 12.0, 60     # mm, degrees and steps of 255 a surface may differ by and look the same
LOOKS = list(itertools.product(seats.FIRST, itertools.product(range(-150, 180, 50), (-60, -18, 24))))     # the head's place off the eye, mm, and which way it looks, degrees
ROUND = [(place, None) for place in seats.ROUND[::3]]      # from outside, at the eye
SUNS = [np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)]) for e, a in np.radians([(85, 0), (60, 45), (60, 165), (60, 285), (35, 0), (35, 100), (35, 180), (35, 260), (15, 140), (15, 220)])]
MAP, DEEP = 2048, 6.0     # texels across a sun's map of the cockpit, about 1.5 mm each, and mm in front of a spot from where a part shades it


class Side:
	# One build: every triangle's corners at rest in the working frame, mm, and what each wears
	def __init__(self, path):
		file, rows = sighted.File(path), []
		g = file.g
		for node in g["nodes"]:
			for piece in g["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
				at, word = piece["attributes"], g["materials"][piece["material"]]["name"]
				if word == "glass":      # looked through
					continue
				index = file.read(piece["indices"])[:, 0].astype(int).reshape(-1, 3)
				p, n = (file.read(at[k]).astype(float) for k in ("POSITION", "NORMAL"))
				names = np.array([g["nodes"][j]["name"] for j in g["skins"][node["skin"]]["joints"]], object)
				flat = file.read(at["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in at else np.zeros((len(p), 2))
				rows.append((np.stack([-p[:, 0], p[:, 2], p[:, 1]], 1)[index] * 1000 + cockpit.ORIGIN, np.stack([-n[:, 0], n[:, 2], n[:, 1]], 1)[index], flat[index], names[file.read(at["JOINTS_0"])[index[:, 0], 0].astype(int)], np.full(len(index), word, object)))
		self.places, self.ways, self.flat, self.bone, self.finish = (np.concatenate(v) for v in zip(*rows))
		self.paint = same.painted(path)
		while (long := np.linalg.norm(self.places - np.roll(self.places, -1, 1), axis=2)).max() > LONGEST:
			most, k = long.max(1) > LONGEST, long.argmax(1)
			k, r = k[most], np.arange(most.sum())
			for name in ("places", "ways", "flat"):
				v = getattr(self, name)
				a, b, c = v[most][r, k], v[most][r, (k + 1) % 3], v[most][r, (k + 2) % 3]
				setattr(self, name, np.concatenate([v[~most], np.stack([a, (a + b) / 2, c], 1), np.stack([(a + b) / 2, b, c], 1)]))
			for name in ("bone", "finish"):
				v = getattr(self, name)
				setattr(self, name, np.concatenate([v[~most], v[most], v[most]]))

	def stood(self, m, values):
		p, n = self.places.copy(), self.ways.copy()
		for name in sorted(set(self.bone)):
			mine = self.bone == name
			p[mine] = seats.posed(m, name, p[mine].reshape(-1, 3), values).reshape(-1, 3, 3)
			n[mine] = (seats.posed(m, name, n[mine].reshape(-1, 3), values) - seats.posed(m, name, np.zeros((1, 3)), values)).reshape(-1, 3, 3)
		return p, n


def framed(ahead):
	# The picture's right and up, and its pixels to the radian
	right = np.cross(ahead, [0, 0, 1.0]) if abs(ahead[2]) < 0.99 else np.array([0, 1.0, 0])
	right /= np.linalg.norm(right)
	return right, np.cross(right, ahead), WIDE / 2 / np.tan(np.radians(ACROSS / 2))


def lines(ahead):
	# Where each pixel looks, one unit ahead
	right, up, focal = framed(ahead)
	y, x = np.mgrid[:HIGH, :WIDE]
	return ahead + (x[..., None] - WIDE / 2) / focal * right - (y[..., None] - HIGH / 2) / focal * up


def put(where, values):
	out = np.zeros(where.shape, bool)
	out[where] = values
	return out


def drawn(side, p, ways, eye, ahead, finishes):
	# What each pixel shows: its finish, how far off it lies, its normal, its face and its colour
	right, up, focal = framed(ahead)
	away = (p - eye) @ ahead
	front = ((eye - p[:, 0]) * np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])).sum(1) > 0     # the engine draws no other
	some = np.flatnonzero((away > 15).all(1) & front)
	q = np.stack([WIDE / 2 + (p[some] - eye) @ right / away[some] * focal, HIGH / 2 - (p[some] - eye) @ up / away[some] * focal], 2)
	which = same.nearest(q.astype(np.float32), (-1 / away[some]).astype(np.float32), WIDE, HIGH)
	hit = which >= 0
	own, i = which[hit], some[which[hit]]
	y, x = np.divmod(np.flatnonzero(hit), WIDE)
	A, B, C = q[own, 0], q[own, 1], q[own, 2]
	area = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
	u, v = ((B[:, 0] - x) * (C[:, 1] - y) - (B[:, 1] - y) * (C[:, 0] - x)) / area, ((C[:, 0] - x) * (A[:, 1] - y) - (C[:, 1] - y) * (A[:, 0] - x)) / area
	share = np.clip(np.stack([u, v, 1 - u - v], 1), 0, 1) / away[i]
	share /= share.sum(1)[:, None]
	kind, depth, normal, face, colour = np.full(WIDE * HIGH, -1), np.full(WIDE * HIGH, np.inf), np.zeros((WIDE * HIGH, 3), np.float32), np.full(WIDE * HIGH, -1), np.zeros((WIDE * HIGH, 3), np.int16)
	face[hit], depth[hit] = i, (away[i] * share).sum(1)
	n = (ways[i] * share[..., None]).sum(1)
	normal[hit] = n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
	at, mine, words = (side.flat[i] * share[..., None]).sum(1), np.zeros((len(i), 3), np.int16), np.full(len(i), -1)
	for k, name in enumerate(finishes):
		on, sheet = side.finish[i] == name, side.paint[name]
		words[on] = k
		mine[on] = sheet[(at[on, 1] * sheet.shape[0]).astype(int) % sheet.shape[0], (at[on, 0] * sheet.shape[1]).astype(int) % sheet.shape[1]]
	kind[hit], colour[hit] = words, mine
	shape = (HIGH, WIDE)
	return kind.reshape(shape), depth.reshape(shape), normal.reshape(*shape, 3), face.reshape(shape), colour.reshape(*shape, 3)


class Sun:
	# How near its light each part of one build stands, on a map laid square to it
	def __init__(self, way, p, box, backs):
		self.way, right = way, np.cross(way, [0, 1.0, 0])
		right /= np.linalg.norm(right)
		self.axes = np.stack([right, np.cross(right, way)], 1)
		flat = box @ self.axes
		self.low, self.size = flat.min(0), (flat.max(0) - flat.min(0)).max() / (MAP - 2)
		if backs:
			p = p[(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) @ way) < 0]
		off, at = -p @ way, (p @ self.axes - self.low) / self.size
		which = same.nearest(at.astype(np.float32), off.astype(np.float32), MAP, MAP)
		hit = np.flatnonzero(which >= 0)
		off, (a, b, c), spot = off[which[hit]], np.moveaxis(at[which[hit]], 1, 0), np.stack([hit % MAP, hit // MAP], 1)
		cross = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
		u, v = cross(b - spot, c - spot) / cross(b - a, c - a), cross(c - spot, a - spot) / cross(b - a, c - a)
		self.map = np.full(MAP * MAP, np.inf)
		self.map[hit] = u * off[:, 0] + v * off[:, 1] + (1 - u - v) * off[:, 2]
		self.map = self.map.reshape(MAP, MAP)

	def reaches(self, spots):
		# Whether nothing stands in its light at each spot or beside it, and whether something does all round it
		off = -spots @ self.way
		x, y = np.clip(np.round((spots @ self.axes - self.low) / self.size).astype(int), 1, MAP - 2).T
		clear = np.stack([self.map[y + j, x + i] > off - DEEP for j in (-1, 0, 1) for i in (-1, 0, 1)])
		return clear.all(0), ~clear.any(0)


def main():
	args = sys.argv[1:]
	step, of = (int(x) for x in (args[args.index("--view") + 1] if "--view" in args else "0/1").split("/"))
	m, one, two = cockpit.assemble(), Side(args[0]), Side(args[1])
	finishes, total, found, spots = sorted(set(one.finish) | set(two.finish)), 0, {}, {}
	focal, middle = WIDE / 2 / np.tan(np.radians(ACROSS / 2)), np.asarray(cockpit.EYE, float)
	for stand, values in enumerate(itertools.islice(seats.stands(m), 3)):
		(p, n), (p2, n2) = one.stood(m, values), two.stood(m, values)
		suns = [[Sun(way, q, np.concatenate([p, p2]).reshape(-1, 3), "--backs" in args) for q in (p, p2)] for way in SUNS]
		for place, way in (LOOKS + (ROUND if not stand else []))[step::of]:
			eye = middle + place
			if way is None:
				ahead = (middle - eye) / np.linalg.norm(middle - eye)
			else:
				yaw, pitch = np.radians(way)
				ahead = np.array([-np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw), np.sin(pitch)])
			a, b = drawn(one, p, n, eye, ahead, finishes), drawn(two, p2, n2, eye, ahead, finishes)
			seen = a[0] >= 0
			total += int(seen.sum())
			sunny, shady = np.zeros(seen.shape, bool), np.zeros(seen.shape, bool)
			finish = moved = turned = tinted = np.zeros(seen.shape, bool)     # whatever a pixel of the one shows, one of the nine round it in the other shows too
			for kind, depth, normal, colour in zip(same.nearby(b[0]), same.nearby(b[1]), same.nearby(b[2]), same.nearby(b[4])):
				alike = kind == a[0]
				with np.errstate(invalid="ignore"):
					close = alike & (np.abs(depth - a[1]) < MOVED + 2 * a[1] / focal)
				finish, moved, turned = finish | alike, moved | close, turned | close & ((normal * a[2]).sum(-1) > np.cos(np.radians(TURNED)))
				tinted = tinted | close & (np.abs(colour - a[4]).max(-1) < TINT)
			where = eye + a[1][seen][:, None] * lines(ahead)[seen]
			for before, after in suns:
				lit = (a[2][seen] @ before.way) > 0.15      # a face the sun only grazes is dark whatever stands before it
				(open_before, shut_before), (open_after, shut_after) = before.reaches(where), after.reaches(where)
				sunny |= put(seen, lit & shut_before & open_after)
				shady |= put(seen, lit & open_before & shut_after)
			extra = b[0] >= 0
			for kind in same.nearby(a[0]):
				extra &= kind != b[0]
			for what, wrong, side, places, faced in (("another finish", seen & ~finish, one, p, a[3]), ("moved", seen & finish & ~moved, one, p, a[3]), ("shaded otherwise", seen & moved & ~turned, one, p, a[3]),
				("another colour", seen & moved & ~tinted, one, p, a[3]), ("in the sun only after", sunny, one, p, a[3]), ("in the shade only after", shady, one, p, a[3]), ("shows only after", extra, two, p2, b[3])):
				block = wrong & np.roll(wrong, 1, 0) & np.roll(wrong, 1, 1) & np.roll(wrong, (1, 1), (0, 1))     # a lone pixel is an edge's
				for k in np.unique(faced[block]):
					key, count = (what, side.bone[k], side.finish[k]), int((faced[block] == k).sum())
					found[key] = found.get(key, 0) + count
					if count > spots.get(key, (0,))[0]:
						spots[key] = count, stand, tuple(np.round(place).astype(int).tolist()), way, places[k].mean(0).round().astype(int).tolist()
	print(f"{total} pixels compared")
	for key, count in sorted(found.items(), key=lambda kv: -kv[1]):
		most, stand, place, way, at = spots[key]
		print(f"  {key[0]}: {key[1]}:{key[2]}: {count} pixels, {count / total * 1e6:.1f} in a million; most {most} on one face, setting {stand}, from {place} looking {way or 'in'}, about {at}")


if __name__ == "__main__":
	main()
