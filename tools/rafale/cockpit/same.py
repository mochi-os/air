# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds the cockpit in fewer faces to the whole one (build.py --whole), as ../same.py does the jet: both are drawn from places
# over the head's travel, the controls at rest and at two other settings, and compared a pixel at a time for what shows,
# where it lies, how it is shaded and its colour.
#
# usage: python3 -B cockpit/same.py WHOLE.glb FEWER.glb [--view K/N]     (some of the views, to run them side by side)
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
import check  # noqa: E402
import same  # noqa: E402
from cockpit import build, shell, sight, unseen  # noqa: E402

WIDE, HIGH, ACROSS = 640, 480, 78.0     # pixels, and degrees
CLEAR, LONGEST = ("glass",), 120.0     # what is looked through; mm: longer faces are cut, since one that passes the eye is left out whole
MOVED, TURNED, TINT = 0.6, 12.0, 60     # mm, degrees and steps of 255 a surface may differ by and look the same


class Side:
	# One build: every triangle's corners at rest in the frame the cockpit is laid out in, mm, and what each wears
	def __init__(self, path):
		glb = check.Glb(path)
		document, places, ways, flat, bone, finish = glb.document, [], [], [], [], []
		names = [document["nodes"][i]["name"] for i in document["skins"][0]["joints"]]
		for mesh in document["meshes"]:
			for piece in mesh["primitives"]:
				word, at = document["materials"][piece["material"]]["name"], piece["attributes"]
				if word in CLEAR:
					continue
				index = glb.array(piece["indices"])[:, 0].astype(int).reshape(-1, 3)
				p, n = glb.array(at["POSITION"]).astype(float), glb.array(at["NORMAL"]).astype(float)
				places.append(np.stack([9050 - p[:, 0] * 1000, p[:, 2] * 1000, p[:, 1] * 1000 + 80], 1)[index])
				ways.append(np.stack([-n[:, 0], n[:, 2], n[:, 1]], 1)[index])
				flat.append((glb.array(at["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in at else np.zeros((len(p), 2)))[index])
				bone.append(np.array(names, object)[glb.array(at["JOINTS_0"])[:, 0].astype(int)][index[:, 0]])
				finish += [word] * len(index)
		self.places, self.ways, self.flat, self.bone, self.finish = np.concatenate(places), np.concatenate(ways), np.concatenate(flat), np.concatenate(bone), np.array(finish, object)
		self.paint = same.painted(glb)
		while True:
			edge = np.linalg.norm(self.places - np.roll(self.places, -1, 1), axis=2)
			long = edge.max(1) > LONGEST
			if not long.any():
				break
			k, r = edge[long].argmax(1), np.arange(long.sum())
			for name in ("places", "ways", "flat"):
				v = getattr(self, name)
				a, b, c = v[long][r, k], v[long][r, (k + 1) % 3], v[long][r, (k + 2) % 3]
				setattr(self, name, np.concatenate([v[~long], np.stack([a, (a + b) / 2, c], 1), np.stack([(a + b) / 2, b, c], 1)]))
			for name in ("bone", "finish"):
				v = getattr(self, name)
				setattr(self, name, np.concatenate([v[~long], v[long], v[long]]))

	def stood(self, m, values):
		p, n = self.places.copy(), self.ways.copy()
		for name in np.unique(self.bone):
			mine = self.bone == name
			p[mine] = unseen.posed(m, name, p[mine].reshape(-1, 3), values).reshape(-1, 3, 3)
			start = unseen.posed(m, name, np.zeros((1, 3)), values)
			n[mine] = (unseen.posed(m, name, n[mine].reshape(-1, 3), values) - start).reshape(-1, 3, 3)
		return p, n


def drawn(side, p, ways, eye, yaw, pitch, finishes):
	# What each pixel shows: its finish, how far off it lies, its normal, its face and its colour
	y, e = np.radians([yaw, pitch])
	ahead, right = np.array([-np.cos(e) * np.cos(y), np.cos(e) * np.sin(y), np.sin(e)]), np.array([np.sin(y), np.cos(y), 0.0])
	up, focal = np.cross(right, ahead), WIDE / 2 / np.tan(np.radians(ACROSS / 2))
	up *= np.sign(up[2])
	away = (p - eye) @ ahead
	front = ((eye - p[:, 0]) * np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])).sum(1) > 0     # the engine draws no other
	some = np.flatnonzero((away > 15).all(1) & front)
	q = np.stack([WIDE / 2 + (p[some] - eye) @ right / away[some] * focal, HIGH / 2 - (p[some] - eye) @ up / away[some] * focal], 2)
	which = check.nearest(q.astype(np.float32), (-1 / away[some]).astype(np.float32), WIDE, HIGH)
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


def main():
	args = sys.argv[1:]
	step, of = (int(x) for x in (args[args.index("--view") + 1] if "--view" in args else "0/1").split("/"))
	m, one, two = build.model(), Side(args[0]), Side(args[1])
	finishes, total, found, spots = sorted(set(one.finish) | set(two.finish)), 0, {}, {}
	focal = WIDE / 2 / np.tan(np.radians(ACROSS / 2))
	for stand, values in enumerate(unseen.stands(m)):
		if stand > 2:
			break
		(p, n), (p2, n2) = one.stood(m, values), two.stood(m, values)
		views = [(head, view) for head in sight.HEADS for view in sight.VIEWS]
		for head, (yaw, pitch) in views[step::of]:
			eye = np.asarray(shell.EYE, float) + head
			a, b = drawn(one, p, n, eye, yaw, pitch, finishes), drawn(two, p2, n2, eye, yaw, pitch, finishes)
			seen = a[0] >= 0
			total += int(seen.sum())
			finish = moved = turned = tinted = np.zeros(seen.shape, bool)     # whatever a pixel of the one shows, one of the nine round it in the other shows too
			for kind, depth, normal, colour in zip(same.nearby(b[0]), same.nearby(b[1]), same.nearby(b[2]), same.nearby(b[4])):
				alike = kind == a[0]
				with np.errstate(invalid="ignore"):
					close = alike & (np.abs(depth - a[1]) < MOVED + 2 * a[1] / focal)
				finish, moved, turned = finish | alike, moved | close, turned | close & ((normal * a[2]).sum(-1) > np.cos(np.radians(TURNED)))
				tinted = tinted | close & (np.abs(colour - a[4]).max(-1) < TINT)
			extra = b[0] >= 0
			for kind in same.nearby(a[0]):
				extra &= kind != b[0]
			for what, wrong, side, places, faced in (("another finish", seen & ~finish, one, p, a[3]), ("moved", seen & finish & ~moved, one, p, a[3]), ("shaded otherwise", seen & moved & ~turned, one, p, a[3]),
				("another colour", seen & moved & ~tinted, one, p, a[3]), ("shows only after", extra, two, p2, b[3])):
				block = wrong & np.roll(wrong, 1, 0) & np.roll(wrong, 1, 1) & np.roll(wrong, (1, 1), (0, 1))     # a lone pixel is an edge's
				for k in np.unique(faced[block]):
					key, count = (what, side.bone[k], side.finish[k]), int((faced[block] == k).sum())
					found[key] = found.get(key, 0) + count
					if count > spots.get(key, (0,))[0]:
						spots[key] = count, stand, head, (yaw, pitch), places[k].mean(0).round().astype(int).tolist()
	print(f"{total} pixels compared")
	for key, count in sorted(found.items(), key=lambda kv: -kv[1]):
		most, stand, head, way, at = spots[key]
		print(f"  {key[0]}: {key[1]}:{key[2]}: {count} pixels, {count / total * 1e6:.1f} in a million; most {most} on one face, setting {stand}, head at {head}, looking {way}, about {at}")


if __name__ == "__main__":
	main()
