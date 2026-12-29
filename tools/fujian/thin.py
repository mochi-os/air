# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The clean-up, before the sheets are laid: which faces nobody can see however her mounts, radars, lifts, deflectors, screws and
# rudders stand (../shown.py looks). What is left is not simplified (../fewer.py): she is many small plain parts, and it takes 2% at a
# millimetre, 10% at five. numpy; Blender traces the looking.
import importlib.util
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE.parent, HERE) if str(p) not in sys.path]
import arms  # noqa: E402
import atlas  # noqa: E402
import points  # noqa: E402
import sheets  # noqa: E402
import shipcheck  # noqa: E402
import shown  # noqa: E402

given = importlib.util.spec_from_file_location("looking", HERE.parent / "type45" / "lost.py")
looking = importlib.util.module_from_spec(given)
given.loader.exec_module(looking)

FIXED = ("hull", "island")
FAR = 600.0   # metres a line must go to be out in the open: she is hollow, and a line can run her whole length inside her
RIM = 0.3, 1.0, 0.002, 0.008, 0.0002   # metres: the least longest side of a face looked at along its edges too, the length of a piece of an edge, how far in from it the strip looked at begins and ends, and how far it stands off the face
GAP = 1e-4   # metres
WAYS = 41   # directions she is looked at along by lines, other than lost.py's own
BATCH = 100000   # triangles looked at in one go: Cycles holds about 190 bytes a texel
# How she can stand: degrees each mount, radar, screw and rudder is turned from rest, as far as it goes, and how far each mount is through its
# elevation (none: at rest) and all else, lifts, deflectors, shuttles, sheaves and barricade, through its travel
POSES = ((0, None, 0.0), (70, 1.0, 1.0), (-70, 0.0, 0.5), (140, 0.5, 0.2), (-140, 0.8, 0.8))


def turn(axis, angle):
	# The matrix that turns by an angle, radians, about an axis
	x, y, z = np.array(axis, float) / np.linalg.norm(axis)
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * (k @ k)


def output(name, joints, pose):
	# How far a joint has gone in a pose: radians, or metres
	turned, part, share = pose
	joint = joints[name]
	keys = np.array(joint["keys"], float)
	if joint.get("follows"):
		return float(np.interp(output(joint["follows"], joints, pose), keys[:, 0], keys[:, 1]))
	if name.endswith("_elevation"):
		return 0.0 if part is None else float(keys[0, 1] + part * (keys[-1, 1] - keys[0, 1]))
	if name.endswith("_turn"):   # round and round
		return math.radians(turned)
	if name.endswith("_train") or name.startswith("rudder_"):
		return float(np.clip(math.radians(turned), *sorted((keys[0, 1], keys[-1, 1]))))
	return float(np.interp(keys[0, 0] + share * (keys[-1, 0] - keys[0, 0]), keys[:, 0], keys[:, 1]))


def posed(soup, pose, joints):
	# Every triangle's corners as she stands in a pose
	node, out, made = np.array(soup.node), soup.places.copy(), {}

	def stands(name):
		# (way, shift) of a node: a place at rest goes to way @ it + shift
		if name not in made:
			parent, hinge = soup.nodes[name]
			way, shift = stands(parent) if parent else (np.eye(3), np.zeros(3))
			if name in joints:
				axis, far = np.array(joints[name]["axis"], float), output(name, joints, pose)
				if joints[name]["motion"] == "slide":
					shift = shift + way @ (axis * far)
				else:
					own, hinge = turn(axis, far), np.array(hinge, float)
					shift = shift + way @ (hinge - own @ hinge)
					way = way @ own
			made[name] = way, shift
		return made[name]
	for name in dict.fromkeys(soup.node):
		way, shift = stands(name)
		mine = node == name
		out[mine] = out[mine] @ way.T + shift
	return out


def standing(soup, pose, joints):
	# As she stands in a pose, every face held a hair off its plane on the side it is seen from: a sheet whose two sides are cut along different
	# lines, which ../fewer.py does not pair, shows a line now the one, now the other
	at = posed(soup, pose, joints)
	way = np.cross(at[:, 1] - at[:, 0], at[:, 2] - at[:, 0])
	return at + (GAP * way / np.maximum(np.linalg.norm(way, axis=1), 1e-12)[:, None])[:, None]


def missed(soup, kept, solid, joints, folder=None):
	# Which of the triangles given up a line across her still meets, in any pose: a large face that shows through a gap no wider than a hand,
	# between the places looked at over it
	out = np.zeros(len(kept), bool)
	whole = SimpleNamespace(places=soup.places[solid], node=np.array(soup.node)[solid].tolist(), nodes=soup.nodes)
	for pose in POSES:
		at, left = standing(whole, pose, joints), (kept | out)[solid]
		lost = looking.compared(at, at[left], WAYS, folder)
		if not len(lost):
			continue
		gone = np.flatnonzero(~left)
		low, high = at[gone].min(1) - 0.02, at[gone].max(1) + 0.02
		for place in lost:
			near = gone[((place >= low) & (place <= high)).all(1)]
			if len(near):
				off = shipcheck._apart(place, at[near])
				out[np.flatnonzero(solid)[near[off < off.min() + 0.002]]] |= off.min() < 0.02
	return out


def fronted(soup, asked, folder=None):
	# Which of these faces of the fixed ship show past fronts alone. To a line traced, a face hides what lies behind it from either side; the
	# game draws one side, and looks through the other
	fixed, (_, size) = np.isin(np.array(soup.node), FIXED), sheets.flats(soup)
	left = np.flatnonzero(asked & fixed & (size > sheets.SMALL))
	if not len(left):
		return left
	return left[sheets.seen(soup, left, np.flatnonzero(fixed & (size > 0.1) & ~np.isin(np.array(soup.wears), atlas.PLAIN)), folder)[left]]


def rims(places):
	# Narrow strips along the edges of these faces, on the side each is seen from, and which face each is of: a face lying against another part shows
	# past that part's edge in a strip a few millimetres wide, which the places looked at over a large face step across
	least, piece, near, far, off = RIM
	out, owner, side = [], [], np.linalg.norm(places - np.roll(places, -1, 1), axis=2)
	way = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	way /= np.maximum(np.linalg.norm(way, axis=1), 1e-15)[:, None]
	# (an edge two halves of one flat face share is no edge)
	_, corner = np.unique(np.round(places.reshape(-1, 3) * 1e4).astype(np.int64), axis=0, return_inverse=True)
	corner, flat = corner.reshape(-1, 3), np.round(way * 200).astype(int).tolist()
	runs = {(a, b, *flat[i]) for i, c in enumerate(corner.tolist()) for a, b in zip(c, c[1:] + c[:1])}
	for k in range(3):
		inside = np.array([(c[(k + 1) % 3], c[k], *flat[i]) in runs for i, c in enumerate(corner.tolist())], bool)
		large = np.flatnonzero((side.max(1) >= least) & (side[:, k] > 4 * far) & ~inside)
		a, b = places[large, k], places[large, (k + 1) % 3]
		along = (b - a) / side[large, k][:, None]
		inward = np.cross(way[large], along)
		count = np.ceil(side[large, k] / piece).astype(int)
		which = np.repeat(np.arange(len(large)), count)
		step = np.arange(len(which)) - np.repeat(np.cumsum(count) - count, count)
		length = side[large, k][which] - 4 * far   # the strips keep clear of the face's other two edges
		start, end = (a[which] + along[which] * (2 * far + length * s / count[which])[:, None] + way[large][which] * off for s in (step, step + 1))
		inner, outer = inward[which] * near, inward[which] * far
		out += [np.stack([start + inner, end + inner, start + outer], 1), np.stack([end + inner, end + outer, start + outer], 1)]
		owner += [large[which]] * 2
	return np.concatenate(out), np.concatenate(owner)


def edged(places, asked, solid, folder=None):
	# Which of the triangles asked about show the open air a strip along an edge
	left, out = np.flatnonzero(asked), np.zeros(len(asked), bool)
	strips, owner = rims(places[left])
	for some in np.array_split(np.arange(len(strips)), math.ceil(len(strips) / BATCH) or 1):
		whole = np.concatenate([places, strips[some]])
		mine = np.arange(len(whole)) >= len(places)
		found = shown.looked(whole, mine, np.concatenate([solid, np.zeros(len(some), bool)]), folder, FAR)[len(places):]
		out[left[owner[some[found]]]] = True
	return out


def seen(soup, layout, folder=None, tell=print):
	# Whether to keep each triangle: one that shows in some pose
	mounts = arms.mounts(layout)
	# what is looked through hides nothing, nor does a tube's cover, which goes with its missile
	joints, solid = points.joints(layout, mounts), ~np.isin(np.array(soup.wears), ("glass", "net")) & ~np.isin(np.array(soup.node), [m["covers"] for m in mounts if m["covers"]])
	out = np.zeros(len(soup.node), bool)
	for pose in POSES:
		places, left = posed(soup, pose, joints), np.flatnonzero(~out)
		for some in np.array_split(left, math.ceil(len(left) / BATCH) or 1):
			asked = np.zeros(len(out), bool)
			asked[some] = True
			out |= shown.looked(places, asked, solid, folder, FAR)
		rim = edged(places, ~out, solid, folder)
		out |= rim
		tell(f"{int((~out).sum())} of {len(out)} not seen yet, turned {pose[0]} degrees; {int(rim.sum())} show only along an edge")
	again = fronted(soup, ~out, folder)
	if len(again):
		out[again] = True
		near = np.round(soup.places[again].mean(1) / 2).astype(int)
		where, count = np.unique(near, axis=0, return_counts=True)
		tell(f"{len(again)} kept that show past a face's back, by place {[(int(c), (w * 2).tolist()) for w, c in sorted(zip(where, count), key=lambda p: -p[1])[:16]]}")
	again = missed(soup, shown.ringed(soup.places, out), solid, joints, folder)
	out |= again
	tell(f"{int(again.sum())} kept that lines across her meet")
	kept = shown.ringed(soup.places, out)
	gone = sorted(set(soup.source) - {s for s, k in zip(soup.source, kept.tolist()) if k})   # laid where no one can see it: in the wrong place, or not needed
	tell(f"{len(gone)} parts are never seen: {gone}")
	return kept
