# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Checks the detailed cockpit (interior.py) inside the aircraft drawn round it in the pilot's view (parts.py less what that view hides):
# sight: from the eye and over the head's whole travel, every line of sight ends on the cockpit, on the cord along the glass, or leaves
#   through the glass, never on the inside of the airframe's skin or on nothing. A face counts only from its front, as the game draws it
# inside: nothing of the cockpit stands through the airframe's skin or the glass
#
# usage: python3 -B interior_check.py [--quick] [--size PIXELS] [--picture OUT.png]
#   --quick: from the design eye alone
import itertools, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np

import interior
import look
from interior_look import depths, poses

HIDDEN = ("cockpit", "pilot")        # the exterior's nodes the pilot's view hides
TRAVEL = {"ahead": (-1.0, 0.0, 6.0), "side": (-5.0, 0.0, 5.0), "up": (-3.0, 0.0, 1.5)}        # inches the head moves from the design eye
FACES = {"ahead": (0, 0), "right": (90, 0), "behind": (180, 0), "left": (-90, 0), "up": (0, 90), "down": (0, -90)}
NEAR = 235.0        # stations: how much of the airframe can be seen into from the seat
PATCH = 3        # pixels across: a smaller finding is the sampling's


def around(eye, yaw, pitch, size):
	# A camera a quarter turn wide each way, looking `yaw` right and `pitch` up of ahead: places to (pixels, depth), and pixels to directions
	a, b = np.radians(yaw), np.radians(pitch)
	forward = np.array([-np.cos(a) * np.cos(b), -np.sin(a) * np.cos(b), np.sin(b)])
	right = np.array([np.sin(a), -np.cos(a), 0.0])
	up = np.array([np.cos(a) * np.sin(b), np.sin(a) * np.sin(b), np.cos(b)])

	def project(p):
		d = np.asarray(p, float) - eye
		z = d @ forward
		with np.errstate(divide="ignore", invalid="ignore"):
			return np.stack([(d @ right / z + 1) * size / 2, (1 - d @ up / z) * size / 2], -1), z

	def way(x, y):
		return forward + right * ((x + 0.5) * 2 / size - 1) + up * (1 - (y + 0.5) * 2 / size)
	return project, way


def front(t, eye):
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	return t[(n * (eye - t[:, 0])).sum(1) > 0]


def cut(t, eye, forward):
	# Triangles clipped half an inch ahead of a camera, so that one passing beside the eye still counts
	d = (t - eye) @ forward - 0.5
	whole, across = (d > 0).all(1), (d > 0).any(1) & ~(d > 0).all(1)
	out = [t[whole]]
	for q, e in zip(t[across], d[across]):
		ring = []
		for i in range(3):
			j = (i + 1) % 3
			if e[i] > 0:
				ring.append(q[i])
			if (e[i] > 0) != (e[j] > 0):
				ring.append(q[i] + (q[j] - q[i]) * e[i] / (e[i] - e[j]))
		out.append(np.array([[ring[0], ring[k], ring[k + 1]] for k in range(1, len(ring) - 1)]))
	return np.concatenate(out)


def halved(t, project, size, most=500):
	# Triangles cut in four until none is wider on the picture than `most` pixels: a pane beside the eye is sampled too thinly whole
	done = []
	while len(t):
		uv = project(t.reshape(-1, 3))[0].reshape(-1, 3, 2)
		seen = (uv.max(1) > 0).all(1) & (uv.min(1) < size).all(1)
		wide = seen & (np.linalg.norm(uv - np.roll(uv, 1, 1), axis=2).max(1) > most)
		done.append(t[seen & ~wide])
		a, b, c = t[wide, 0], t[wide, 1], t[wide, 2]
		d, e, f = (a + b) / 2, (b + c) / 2, (c + a) / 2
		t = np.concatenate([np.stack(k, 1) for k in ((a, d, f), (d, b, e), (f, e, c), (d, e, f))])
	return np.concatenate(done)


def groups(mask):
	# Connected patches of a mask, as arrays of (row, column), what is thinner than PATCH left out
	core = np.ones_like(mask)
	for i, j in itertools.product(range(PATCH), repeat=2):
		core &= np.roll(mask, (-i, -j), (0, 1))
	grown = np.zeros_like(mask)
	for i, j in itertools.product(range(PATCH), repeat=2):
		grown |= np.roll(core, (i, j), (0, 1))
	left, out = grown.copy(), []
	while left.any():
		seed = np.argwhere(left)[0]
		one = np.zeros_like(mask)
		one[tuple(seed)] = True
		while True:
			more = one.copy()
			more[1:] |= one[:-1]
			more[:-1] |= one[1:]
			more[:, 1:] |= one[:, :-1]
			more[:, :-1] |= one[:, 1:]
			more &= left
			if (more == one).all():
				break
			one = more
		out.append(np.argwhere(one))
		left &= ~one
	return out


def sight(pit, skin, glass, eyes, size, picture=None):
	found, tiles = [], []
	for eye in eyes:
		for name, (yaw, pitch) in FACES.items():
			project, way = around(eye, yaw, pitch, size)
			forward = way(size / 2 - 0.5, size / 2 - 0.5)
			near = [depths(halved(cut(t, eye, forward), project, size), project, (size, size)) if len(t) else np.full((size, size), np.inf) for t in (front(pit, eye), skin, glass)]
			own, hull, pane = near
			bad = (hull < np.minimum(own, pane) - 0.05) | np.isinf(np.minimum(own, pane))
			if picture and len(tiles) < 6:
				tone = np.where(np.isinf(own), 0, 60 + 160 / (1 + np.where(np.isinf(own), 0, own) / 20))
				tile = np.stack([tone] * 3, -1)
				tile[(pane < own)] = (90, 130, 190)
				tile[bad] = (255, 40, 40)
				tiles.append(tile.astype(np.uint8))
			for patch in groups(bad):
				r, c = patch.mean(0)
				k = np.argmin(np.hypot(patch[:, 0] - r, patch[:, 1] - c))
				y, x = patch[k]
				w = way(x, y)
				deep = hull[y, x]
				w = w / np.linalg.norm(w)
				where = eye + way(x, y) * deep if np.isfinite(deep) else None
				angle = np.degrees(np.arctan2(-w[1], -w[0])), np.degrees(np.arcsin(w[2]))
				found.append((len(patch) * (90 / size) ** 2, eye, angle, where))
	if picture:
		from PIL import Image
		Image.fromarray(np.concatenate([np.concatenate(tiles[:3], 1), np.concatenate(tiles[3:], 1)])).save(picture)
	return found


def inside(t, slack=0.0):
	# How far each corner stands out through the airframe's own section at its station: inches, over the slack
	p = t.reshape(-1, 3)
	over, stations = np.empty(len(p)), np.round(p[:, 0], 1)
	for s in np.unique(stations):
		k = stations == s
		z, top = p[k, 2], max(interior.crown(s), interior._halves[round(float(s), 1)][:, 2].max())
		out = np.abs(p[k, 1]) - interior.reach(s, z)
		over[k] = np.where(z > top, np.maximum(z - top, 0), out)
	return over - slack


def main():
	args = sys.argv[1:]
	quick = "--quick" in args
	size = int(args[args.index("--size") + 1]) if "--size" in args else 420
	picture = args[args.index("--picture") + 1] if "--picture" in args else None
	m = interior.assemble()
	stand = poses(m, {})
	placed = [(node, finish, t @ stand[node][:3, :3].T + stand[node][:3, 3]) for node, items in m.nodes.items() for t, finish in items]
	placed = [(node, finish, t) for node, finish, t in placed if abs(stand[node][2, 3]) < interior.GONE / 2]        # not a control this variant lacks
	pit = [t for _, _, t in placed]
	skin, glass = [], []
	for node, items in look.made().items():
		if node in HIDDEN:
			continue
		for t, finish in items:
			t = t[t[:, :, 0].min(1) < NEAR]
			(glass if finish == "canopy" else pit if finish == "cord" or (node, finish) == ("canopy", "interior") else skin).append(t)        # the canopy lines its own frame
	pit, skin, glass = np.concatenate(pit), np.concatenate(skin), np.concatenate(glass)
	eye = np.array(interior.F["eye"]["at"], float)
	eyes = [eye] if quick else [eye + [-a, s, u] for a, s, u in itertools.product(*TRAVEL.values())]
	print(f"{len(pit)} faces of the cockpit, {len(skin)} of the airframe, {len(glass)} of glass, {len(eyes)} eyes", flush=True)
	failed = False
	found = sight(pit, skin, glass, eyes, size, picture)
	merged = {}
	for square, at_, (yaw, pitch), where in found:
		key = (round(yaw / 12), round(pitch / 12))
		row = merged.setdefault(key, [0, 0.0, None])
		row[0] += 1
		if square > row[1]:
			row[1], row[2] = square, (at_ - eye, yaw, pitch, where)
	for count, square, (off, yaw, pitch, where) in sorted(merged.values(), key=lambda r: -r[1])[:40]:
		print(f"sight: {square:.2f} square degrees open at {yaw:.0f} right, {pitch:.0f} up, from the eye {np.round([-off[0], -off[1], off[2]], 1).tolist()} (ahead, right, up) and {count - 1} other views" + (f", on the airframe at {np.round(where, 1).tolist()}" if where is not None else ", on nothing"))
	failed |= bool(merged)
	print("sight:", "closed" if not merged else f"{len(merged)} places open", flush=True)
	rows = []
	for node, finish, t in placed:
		over = inside(t)
		if len(over) and over.max() > 0.0:
			k = int(over.argmax())
			rows.append((float(over.max()), node, finish, np.round(t.reshape(-1, 3)[k], 1).tolist()))
	for by, node, finish, place in sorted(rows, reverse=True)[:20]:
		print(f"inside: {node} ({finish}) stands {by:.2f} in ({by * 25.4:.0f} mm) out through the airframe at {place}")
	failed |= bool(rows)
	print("inside:", "held" if not rows else f"{len(rows)} pieces out")
	sys.exit(1 if failed else 0)


if __name__ == "__main__":
	main()
