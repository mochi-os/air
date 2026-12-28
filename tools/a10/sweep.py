# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Moves the gear, its doors and its oleos, and the flying surfaces of the starboard side, through their travel and finds where one part passes through another, without
# Blender: every edge of what moves against every face of what it neither carries nor rides, and the other way round.
# Contacts that belong (a pin in its lug, a trunnion in its wall) are named in MEANT, each with its reason. Inches.
#
# usage: python3 -B sweep.py [--check] [--steps N] [nose|right|surfaces]      --check exits 1 on a contact not meant
import fnmatch, os, sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import exterior, mesh, rig

CELL = 2.5
MEANT = (
	("nose.trunnion*", "nose.well*", "the leg's bearings stand in the well's walls"),
	("nose.arm*", "nose.well*", "the leg's arm runs to its bearing in the wall"),
	("nose.jack.*", "nose.well*", "the jack's foot is held in the well's end"),
	("nose.pipe*", "nose.well*", "the pipes go on into the airframe"),
	("nose.door.arm*", "nose.well*", "the goosenecks reach their hinge behind the wall"),
	("nose.rear.rod*", "nose.rear*", "the rod's end is pinned to the door"),
	("nose.piston*", "nose.body*", "the piston slides in the leg's bore"),
	("nose.piston*", "nose.plate*", "the piston slides in the leg's bore"),
	("nose.piston*", "nose.collar*", "the piston slides in the collar"),
	("nose.piston*", "nose.jack.lug*", "the piston slides in the leg's bore, which the lugs' roots stand in"),
	("*.jack.barrel*", "*.jack.rod*", "the rod slides in the barrel"),
	("*.jack.band*", "*.jack.rod*", "the rod slides in the barrel"),
	("*.link.*", "*.link.*", "the torque links share their pins"),
	("nose.arm*", "nose.piston*", "the arm's root is sunk in the leg, round its bore"),
	("nose.placard*", "nose.well*", "it lies on the arm, which runs to its bearing in the wall"),
	("fore.right.0.0", "nose.door.rim*", "its hinged edge turns out past the skin's by the skin's own thickness"),
	("fore.right.0.0", "nose.door.back*", "its hinged edge turns out past the skin's by the skin's own thickness"),
	("fore.right.0.0", "nose.door.arm*", "the fore gooseneck's hinge lies in the line of the skin"),
	("nose.door.*", "nose.rear.*", "the two doors meet edge to edge"),
	("nose.door.rim*", "nose.well*", "the shut door lies against its opening's lip"),
	("nose.rear.rim*", "nose.well*", "the shut door lies against its opening's lip"),
	("pod.*door*.rim*", "pod.well*", "the shut door lies against its opening's lip"),
	("nose.door.back*", "nose.well*", "the shut door lies against its opening's lip"),
	("nose.rear.*", "nose.well*", "the rear door's hinged edge turns in the crack behind it"),
	("fore.right.1.0", "nose.rear.*", "the rear door's hinged edge turns in the crack behind it"),
	("fore.right.1.0", "fore.right.1.0", "the rear door's hinged edge turns in the crack behind it"),
	("fore.right.*", "nose.well*", "the opening's lip lies on the skin's edge"),
	("pod.right.1.0", "pod.door.right.rim*", "the door's slanted edge leaves past the skin's by the skin's own thickness"),
	("pod.door.right.back*", "pod.well.lip*", "the door's slanted edge leaves past the skin's by the skin's own thickness"),
	("pod.door.right.back*", "pod.right.1.0", "the door's slanted edge leaves past the skin's by the skin's own thickness"),
	("pod.foot_door.rim*", "pod.right.0.0", "the plate's edge leaves past the skin's by the skin's own thickness"),
	("fore.right.0.0", "nose.rear.*", "the door's edge leaves past the skin's by the skin's own thickness"),
	("main.*.boss*", "pod.foot_door*", "the shut plate's rim is cut away round the boss, which is not drawn"),
	("main.*.door.rod*", "pod.door*", "the rod is pinned to the door"),
	("middle.*", "pod.well*", "the wing's leading edge closes the well's roof"),
	("pod.right.*", "pod.well*", "the well's lip lies on the skin's edge"),
	("pod.left.*", "pod.well*", "the well's lip lies on the skin's edge"),
	("main.*.trunnion*", "pod.well*", "the leg's bearing stands in the well's wall"),
	("main.*.bearing*", "pod.well*", "the leg's bearing stands in the well's wall"),
	("main.*.arm*", "pod.well*", "the arm runs to its bearing in the wall"),
	("main.*.strip*", "pod.shin_door*", "the brackets are bolted to the strip they hold"),
	("main.*.link*", "main.*.plate.lug*", "the link is pinned to the plate"),
	("main.*.door.rod*", "main.*.door.*", "the rod is pinned to the door"),
	("aileron.arm*", "bay.pin*", "the arm turns on its pin"),
)
SURFACES = ("flap_inner_right", "flap_outer_right", "slat_right", "aileron_right", "aileron_right_upper", "aileron_right_lower", "elevator_right", "elevator_tab_right", "rudder_right")


class Faces:
	"""A posed set of parts as triangles and edges, each knowing its node and island."""

	def __init__(self, parts, vertices, nodes):
		t, e, a, b, n = [], [], [], [], 0
		self.points = np.concatenate([vertices[k] for k in nodes]) if nodes else np.zeros((0, 3))
		self.names = []
		for k in nodes:
			p, index = parts[k], {}
			for face, island in zip(p.faces, p.islands):
				if island not in index:
					index[island] = len(self.names)
					self.names.append((k, island))
				for i in range(1, len(face) - 1):
					t.append((face[0] + n, face[i] + n, face[i + 1] + n))
					a.append(index[island])
				for i, j in zip(face, face[1:] + face[:1]):
					if i < j:
						e.append((i + n, j + n))
						b.append(index[island])
			n += len(vertices[k])
		self.triangles, self.edges = np.array(t, int).reshape(-1, 3), np.array(e, int).reshape(-1, 2)
		self.of_triangle, self.of_edge = np.array(a, int), np.array(b, int)

	def moved(self, vertices, nodes):
		self.points = np.concatenate([vertices[k] for k in nodes])
		return self


def boxes(low, high):
	"""(item, cell) for every cell each item's box touches."""
	low, high = np.floor(low / CELL).astype(int) + 1000, np.floor(high / CELL).astype(int) + 1000
	size = high - low + 1
	count = size.prod(1)
	item = np.repeat(np.arange(len(low)), count)
	k = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
	s = size[item]
	at = low[item] + np.column_stack([k // (s[:, 1] * s[:, 2]), k // s[:, 2] % s[:, 1], k % s[:, 2]])
	return item, (at[:, 0] * 4000 + at[:, 1]) * 4000 + at[:, 2]


def crossings(a, b):
	"""Where edges of `a` pass through triangles of `b`: (edge, triangle, place)."""
	if not len(a.edges) or not len(b.triangles):
		return np.zeros(0, int), np.zeros(0, int), np.zeros((0, 3))
	p, q = a.points[a.edges[:, 0]], a.points[a.edges[:, 1]]
	t = b.points[b.triangles]
	low, high = t.min(1), t.max(1)
	near = np.all((np.maximum(p, q) >= low.min(0)) & (np.minimum(p, q) <= high.max(0)), 1)
	edges = np.flatnonzero(near)
	close = np.flatnonzero(np.all((high >= np.minimum(p, q).min(0)) & (low <= np.maximum(p, q).max(0)), 1))
	if not len(edges) or not len(close):
		return np.zeros(0, int), np.zeros(0, int), np.zeros((0, 3))
	i, cell = boxes(np.minimum(p, q)[edges], np.maximum(p, q)[edges])
	j, other = boxes(low[close], high[close])
	order = np.argsort(other, kind="stable")
	j, other = j[order], other[order]
	first, last = np.searchsorted(other, cell), np.searchsorted(other, cell, side="right")
	count = last - first
	one = np.repeat(i, count)
	two = j[np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count) + np.repeat(first, count)] if count.sum() else np.zeros(0, int)
	pair = np.unique(one * (len(close) + 1) + two)
	one, two = edges[pair // (len(close) + 1)], close[pair % (len(close) + 1)]
	d, v = q[one] - p[one], t[two]
	e, f = v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]
	h = np.cross(d, f)
	k = np.sum(e * h, 1)
	ok = np.abs(k) > 1e-9
	k = np.where(ok, k, 1)
	s = p[one] - v[:, 0]
	u = np.sum(s * h, 1) / k
	g = np.cross(s, e)
	w = np.sum(d * g, 1) / k
	r = np.sum(f * g, 1) / k
	ok &= (u >= 0) & (w >= 0) & (u + w <= 1) & (r > 1e-6) & (r < 1 - 1e-6)
	return one[ok], two[ok], (p[one] + d * r[:, None])[ok]


def carried(joints, node):
	"""The drives that move a node, nearest first, and the nodes above it."""
	above, drives = [], []
	while node in joints:
		drives.append(joints[node].get("drive"))
		above.append(node)
		node = joints[node]["parent"]
	return above, drives


def meant(x, y):
	return any((fnmatch.fnmatch(x, a) and fnmatch.fnmatch(y, b)) or (fnmatch.fnmatch(y, a) and fnmatch.fnmatch(x, b)) for a, b, _ in MEANT)


def poses(word, steps):
	"""The gear's travel with its doors open, the doors' with the gear up and down, and the oleo's, standing with its wheel."""
	if word == "surfaces":
		travel = {k: np.radians(v) for k, v in exterior.FACTS["travel"].items() if isinstance(v, list)}
		both = np.concatenate([np.linspace(0, 1, steps), np.linspace(1, 0, steps), np.linspace(0, -1, steps), np.linspace(-1, 0, steps)])[::2]
		far = lambda k, t: float(travel[k][1] * t if t > 0 else -travel[k][0] * t)
		for t in both:
			yield {"aileron.right": far("aileron", t), "elevator": far("elevator", t), "rudder": far("rudder", t), "elevator_tab": far("elevator_tab", -t)}
		for t in both:
			yield {"aileron.right": far("aileron", t), "flap": 1, "speedbrake": 1, "slat": abs(t), "elevator_tab": far("elevator_tab", t)}
		for t in np.linspace(0, 1, steps):
			yield {"flap": t, "slat": t, "speedbrake": t}
		return
	drive = "gear.nose" if word == "nose" else "gear.main"
	for t in np.linspace(0, 1, steps):
		yield {drive: t, "gear.doors": 1}
	for t in np.linspace(0, 1, steps // 2):
		yield {drive: 0, "gear.doors": t}
	for t in np.linspace(0, 1, 6):
		yield {drive: 1, "gear.doors": 1, f"oleo.{word}": t * exterior.FACTS["gear"]["nose" if word == "nose" else "main"]["stroke"] * 0.0254}


def sweep(m, word, steps=25):
	"""{(part, other): (crossings at most, the drives there, the place)} of what moves with one leg against itself and the rest."""
	rested, joints = rig.rest(m.parts, m.joints)
	mine = [n for n in SURFACES if n in rested] if word == "surfaces" else [n for n in rested if n.startswith(f"gear_{word}")]
	fixed = [n for n in rested if (n not in mine and not n.startswith("gear") if word == "surfaces" else n not in joints)]
	if not mine:
		raise ValueError(f"nothing moves with {word}")
	groups = {n: Faces(m.parts, rested, [n]) for n in mine}
	still = Faces(m.parts, rested, fixed)
	found = {}
	walls = [k for k, (node, island) in enumerate(still.names) if ".well" in island and not node.startswith("cockpit")]      # the cockpit's own keys and wells are cockpit/controls.py's

	def note(a, b, pose, both):
		for x, y in ((a, b), (b, a)) if both else ((a, b),):
			i, j, at = crossings(x, y)
			if not len(i):
				continue
			key = x.of_edge[i] * 100000 + y.of_triangle[j]
			for k in np.unique(key):
				some = key == k
				p, q = x.names[k // 100000][1], y.names[k % 100000][1]
				if meant(p, q):
					continue
				names = tuple(sorted((p, q)))
				if some.sum() > found.get(names, (0,))[0]:
					found[names] = int(some.sum()), {a: round(float(b), 3) for a, b in pose.items() if b}, np.round(at[some].mean(0), 1)

	lined = Faces.__new__(Faces)          # the wells' own walls against everything else that is fixed
	lined.points, lined.names = still.points, still.names
	mask_e, mask_t = np.isin(still.of_edge, walls), np.isin(still.of_triangle, walls)
	lined.edges, lined.of_edge, lined.triangles, lined.of_triangle = still.edges[mask_e], still.of_edge[mask_e], still.triangles[mask_t], still.of_triangle[mask_t]
	other = Faces.__new__(Faces)
	other.points, other.names = still.points, still.names
	other.edges, other.of_edge, other.triangles, other.of_triangle = still.edges[~mask_e], still.of_edge[~mask_e], still.triangles[~mask_t], still.of_triangle[~mask_t]
	note(lined, other, {}, True)
	for pose in poses(word, steps):
		v = rig.posed({n: rested[n] for n in mine}, joints, pose)
		for n in mine:
			groups[n].moved(v, [n])
		for n in mine:
			note(groups[n], still, pose, True)
		for i, n in enumerate(mine):
			for o in mine[i + 1:]:
				if joints[n]["parent"] == o or joints[o]["parent"] == n:
					continue              # a part and what carries it touch at their joint
				note(groups[n], groups[o], pose, True)
	return found


def main():
	m = exterior.assemble()
	words = [w for w in ("nose", "right", "surfaces") if w in sys.argv] or ["nose", "right", "surfaces"]
	steps = int(sys.argv[sys.argv.index("--steps") + 1]) if "--steps" in sys.argv else 25
	failed = 0
	for word in words:
		for names, (count, pose, at) in sorted(sweep(m, word, steps).items(), key=lambda v: -v[1][0]):
			failed += 1
			print(f"FAIL {names[0]:28s} {names[1]:28s} {count:5d} at {at}  {pose}")
	print(f"{failed} contacts not meant")
	return failed


if __name__ == "__main__":
	sys.exit(1 if main() and "--check" in sys.argv else 0)
