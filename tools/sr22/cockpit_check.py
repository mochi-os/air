# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Looks round the cockpit (cockpit.py) from where a head can be, for a face seen from its inside (a hole, or a part wound the wrong
# way) and for two finishes in one plane, which flicker against each other. Names each by its finish and place.
#
# usage: python3 -I cockpit_check.py [--scratch FOLDER] [--part K/N] [--view YAW,PITCH,LENS[,aft,up,starboard]] [--drive NAME=VALUE,...]
#   [--seen all] instead, names each control that cannot be seen   [--box FS,FS,WL,WL,BL,BL] only what lies there  [--exterior VARIANT] the aircraft round it, as the game draws it from the seat: its own
#   plain cabin left out, its glass seen through; kept in --scratch
import os, sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
import numpy as np

import cockpit
import cockpit_look
import look

WIDTH, ALLOWED = 600, 5   # pixels across, and how many of one kind in one place pass: an edge's own rounding
FLUSH, WITHIN = 0.004, 0.003   # inches: how near two faces lie to be in one plane, and how far inside each other's sides to be over each other
HEADS = [(0, 0, 0), (-6, -1, 0), (4, 2, 0), (-2, 0, 6), (-2, 0, -4), (-4, -6, 9), (0, 0, 24)]   # inches from the pilot's eye: aft is ahead of these numbers' sign as in cockpit_look; the last is the other seat's
COVERED = ("parachute_handle", "parachute_pin", "selector", "selector_lift")   # controls behind a cover that opens
SHOWN = 40   # pixels of a control, looked straight at, that count as seeing it
WAYS = [(yaw, pitch) for pitch in (-65, -25, 15, 60) for yaw in range(0, 360, 45)]


def world(m, matrices):
	"""Every face in its place, and what it is made of."""
	corners, finishes = [], []
	for node, items in m.nodes.items():
		k = matrices[node]
		for (t, finish), region in zip(items, m.regions[node]):
			corners.append((t @ k[:3, :3].T + k[:3, 3])[:, ::-1])
			finishes += [f"{region} {node} {finish}"] * len(t)
	return np.concatenate(corners), np.unique(finishes, return_inverse=True)


def around(variant, folder):
	"""The exterior's faces in the cockpit's frame, without the plain cabin the game hides from the seat, and without the panes."""
	import build
	_, own = look.gathered(build, variant, folder)
	node, paint, patch = np.array(own.node), np.array(own.paint), np.array(own.patch)
	keep = (node != "cockpit") & ~np.isin(paint, ("glass", "lens", "lamp"))
	q = own.places[keep]
	names, kind = np.unique(np.char.add("exterior ", patch[keep]), return_inverse=True)
	return np.stack([145 - q[..., 0] / look.INCH, q[..., 1] / look.INCH + 90, q[..., 2] / look.INCH], -1), names, kind


def faces(corners, view, shift=0.0):
	"""The face at each pixel of a view, -1 where there is none, and the eye."""
	inch = lambda q: np.stack([145 - q[..., 0] / look.INCH, q[..., 1] / look.INCH + 90, q[..., 2] / look.INCH], -1)
	words = [*view.split(",")]
	words += ["0"] * (6 - len(words))
	words[3:] = [str(float(v) + shift) for v in words[3:]]
	project, eye, size = cockpit_look.seated(",".join(words), WIDTH)
	look.PAINT["on"] = True
	look.draw(look.metres(corners), np.zeros((len(corners), 3)), lambda p: project(inch(p)), look.metres(eye), size, (-0.3, 0.9, -0.3))
	return look.PAINT["which"].copy(), eye


def one_plane(a, b):
	"""Whether two faces lie in one plane and over each other, and do not only meet along an edge."""
	n = np.cross(a[1] - a[0], a[2] - a[0])
	size = np.linalg.norm(n)
	if size < 1e-9 or np.abs((b - a[0]) @ n).max() > FLUSH * size:
		return False
	n /= size
	u = (a[1] - a[0]) / np.linalg.norm(a[1] - a[0])
	v = np.cross(n, u)
	flat = lambda q: np.stack([(q - a[0]) @ u, (q - a[0]) @ v], 1)
	left, knife = flat(b), flat(a)   # what is left of one cut down by the other's three sides, each drawn in a little
	for p, q in zip(knife, np.roll(knife, -1, 0)):
		d = (q - p) / np.linalg.norm(q - p)
		inside = (left - p) @ np.array([-d[1], d[0]]) - WITHIN
		cut = []
		for k in range(len(left)):
			m = (k + 1) % len(left)
			if inside[k] >= 0:
				cut.append(left[k])
			if (inside[k] >= 0) != (inside[m] >= 0):
				cut.append(left[k] + (left[m] - left[k]) * inside[k] / (inside[k] - inside[m]))
		if len(cut) < 3:
			return False
		left = np.array(cut)
	x, y = left.T
	return abs((x * np.roll(y, -1) - y * np.roll(x, -1)).sum()) / 2 > WITHIN**2


def places(found, corners, which, names, kinds):
	"""Pixels gathered by kind and three-inch cube: {(name, cube): (pixels, a place)}."""
	out = {}
	y, x = np.nonzero(found)
	at = corners[which[y, x]].mean(1)
	for name, cube, p in zip(kinds[y, x] if kinds.ndim == 2 else names[kinds[which[y, x]]], map(tuple, (at // 3).astype(int)), at):
		n, q = out.get((name, cube), (0, p))
		out[name, cube] = n + 1, q
	return out


def unseen(m, corners, names, kind, k, n):
	"""The controls that stay out of sight looked straight at from every place a head can be, both seats' the last: turned the wrong
	way, sunk in what carries them, or behind something that stays."""
	def riding(node, name):   # a part of the control itself, or of one it carries: a hat's two ways share its one cap
		while node in m.joints and node != name:
			node = m.joints[node]["parent"]
		return node == name
	controls = [name for name in sorted(m.grips) if name not in COVERED][k - 1::n]
	missing = []
	for name in controls:
		best, own = 0, np.array([riding(each.split()[1], name) for each in names])
		for head in HEADS:
			way = m.grips[name][0] - np.array(cockpit.F["eye"]["at"]) - head
			which, _ = faces(corners, f"{np.degrees(np.arctan2(way[2], -way[0]))},{np.degrees(np.arcsin(way[1] / np.linalg.norm(way)))},100,{head[0]},{head[1]},{head[2]}")
			best = max(best, int(own[kind[which[which >= 0]]].sum()))
			if best > SHOWN:
				break
		else:
			missing.append(name)
			print(f"{name}: at most {best} pixels of it show, looked straight at from any place a head can be", flush=True)
	print(f"{len(controls)} controls, {len(missing)} not seen")
	return bool(missing)


def main():
	words = sys.argv[1:]
	o = {words[i][2:]: words[i + 1] for i in range(0, len(words), 2)}
	m = cockpit_look.made(None, o.get("scratch"))
	matrices = cockpit_look.poses(m, {k: float(v) for k, v in (one.split("=") for one in o.get("drive", "").split(",") if one)})
	corners, (names, kind) = world(m, matrices)
	if "exterior" in o:
		more, others, kinds = around(o["exterior"], o.get("scratch"))
		corners, kind, names = np.concatenate([corners, more]), np.concatenate([kind, kinds + len(names)]), np.concatenate([names, others])
	if "box" in o:
		b = np.array([float(v) for v in o["box"].split(",")]).reshape(3, 2)
		inside = ((corners.max(1) > b[:, 0]) & (corners.min(1) < b[:, 1])).all(1)
		corners, kind = corners[inside], kind[inside]
	normal = np.cross(corners[:, 2] - corners[:, 0], corners[:, 1] - corners[:, 0])   # drawn wound for the engine's frame, which mirrors this one
	views = [o["view"]] if "view" in o else [f"{yaw},{pitch},20,{a},{u},{r}" for a, u, r in HEADS for yaw, pitch in WAYS]
	k, n = (int(v) for v in o.get("part", "1/1").split("/"))
	views = views[k - 1::n]
	if "seen" in o:
		return unseen(m, corners, names, kind, k, n)
	bad = {}
	for view in views:
		which, eye = faces(corners, view)
		seen = which >= 0
		back = seen & (((eye - corners[which].mean(-2)) * normal[which]).sum(-1) < 0)
		block = back[1:, 1:] & back[1:, :-1] & back[:-1, 1:] & back[:-1, :-1]
		thick = np.zeros_like(back)
		for i, j in ((0, 0), (0, 1), (1, 0), (1, 1)):
			thick[i:i + block.shape[0], j:j + block.shape[1]] |= block
		again, _ = faces(corners, view, 0.0015)
		fight = seen & (again >= 0) & (kind[which] != kind[again])
		pairs, pair = np.unique(np.stack([which[fight], again[fight]], 1), axis=0, return_inverse=True)
		fight[fight] = np.array([one_plane(corners[a], corners[b]) for a, b in pairs], bool)[pair.ravel()]
		for what, found in (("seen from inside", places(thick, corners, which, names, kind)), ("in one plane with another", places(fight, corners, which, names, kind))):
			for (name, cube), (pixels, p) in found.items():
				if pixels > ALLOWED:
					e = bad.setdefault((what, name, cube), [0, 0, "", p])
					e[0] += 1
					if pixels > e[1]:
						e[1:] = [pixels, view, p]
	for (what, name, _), (count, pixels, view, p) in sorted(bad.items(), key=lambda e: (e[0][0], -e[1][1])):
		print(f"{name}: {what} in {count} views, most {pixels} pixels in {view} at {[round(float(v), 1) for v in p]}")
	print(f"{len(views)} views, {len(bad)} places")
	return bool(bad)


if __name__ == "__main__":
	sys.exit(main())
