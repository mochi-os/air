# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C's cockpit as its glass shows it from outside: the detailed one's own pieces (cockpit/), all but the smallest,
# after the F-16's pit.py. The frames' linings are left out, the exterior having its own (canopy.py), but for the strip round
# the canopy's glass, which its mirrors, snaps and handles stand on. The engine hides these
# nodes from the pilot's own seat, which has the detailed file. The pilot is crew.py's.
import numpy as np

import mesh
from cockpit import lining

NODE, LID = "cockpit", "cockpit_canopy"      # what stays, and what rides on the canopy
# Linear colours, roughness, metalness: the detailed cockpit's
FINISHES = {f"pit_{k}": (lining.COLOURS[k], *lining.SURFACES[k]) for k in lining.SEEN} | {"combiner": ((0.60, 0.64, 0.58, 0.14), 0.03, 0)}
LEAST, SMALL, MANY = 8 / 25.4, 35 / 25.4, 24      # a piece no longer than the first is left out; one under the second with more faces than the third is drawn as a prism
LETTER = 0.5         # and painted words no taller than this
LINED, STRIP = ("arch.windscreen.", "arch.canopy.", "arch.shoulder."), "arch.canopy.bead"


def pieces(part):
	"""A part's faces by the pieces they make up: which faces share a corner."""
	at = list(range(len(part.vertices)))

	def root(i):
		while at[i] != i:
			at[i] = at[at[i]]
			i = at[i]
		return i
	for f in part.faces:
		a = root(f[0])
		for i in f[1:]:
			at[root(i)] = a
	out = {}
	for k, f in enumerate(part.faces):
		out.setdefault(root(f[0]), []).append(k)
	return list(out.values())


def prism(p, sides=8):
	"""A round piece's places as a prism's: two rings about the axis that differs most from the other two."""
	middle = (p.min(0) + p.max(0)) / 2
	spread, axes = np.linalg.eigh(np.cov((p - p.mean(0)).T))
	k = 0 if spread[1] - spread[0] > spread[2] - spread[1] else 2
	way, u = axes[:, k], axes[:, (k + 1) % 3]
	v = np.cross(way, u)
	q = p - middle
	along, across = q @ way, np.stack([q @ u, q @ v], -1)
	middle = middle + way * (along.min() + along.max()) / 2
	radius = np.linalg.norm(across, axis=1).max()
	a = (np.arange(sides) + 0.5) * 2 * np.pi / sides
	ring = (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v) * radius
	half = max(np.ptp(along) / 2, 0.01)
	return [middle - way * half + ring, middle + way * half + ring], middle


ROOF = "nose.well.roof"      # the gear well's roof under the cockpit, all of it
BACKED, ROUND = ("fore.",), (200, 325, 104)      # the skin whose inside shows past the cockpit's own walls: its islands, from which FS to which, and from which WL up


def behind(v, faces, far):
	"""Places a little way behind a sheet's."""
	out = np.zeros_like(v)
	for f in faces:
		q = v[f]
		out[f] += sum(np.cross(q[i] - q[0], q[i + 1] - q[0]) for i in range(1, len(f) - 1))
	return v - far * out / np.maximum(np.linalg.norm(out, axis=1), 1e-9)[:, None]


def rim(faces):
	"""The corners on a sheet's free edges."""
	sides = [tuple(sorted(s)) for f in faces for s in zip(f, f[1:] + f[:1])]
	many = {}
	for s in sides:
		many[s] = many.get(s, 0) + 1
	return sorted({i for s, n in many.items() if n == 1 for i in s})


def backed(m):
	"""A dark inside for the skin round the cockpit's sills, which the open canopy lets the eye reach."""
	part, to = m.part("airframe"), m.part(NODE)
	v, (first, last, low) = np.array(part.vertices, float).reshape(-1, 3), ROUND
	own = [k for k, (f, name) in enumerate(zip(part.faces, part.islands)) if name.startswith(ROOF) or name.startswith(BACKED) and all(first <= v[i, 0] <= last and v[i, 2] >= low for i in f)]
	if not own:
		raise ValueError("no skin round the cockpit")
	faces = [part.faces[k] for k in own]
	used = sorted({i for f in faces for i in f})
	at = {i: j for j, i in enumerate(used)}
	p = behind(v, faces, 0.05)[used]
	to.add(p, [[at[i] for i in reversed(f)] for f in faces], ["pit_wall"] * len(faces), [part.flat[k][::-1] for k in own], [f"inside.{part.islands[k]}" for k in own], smooth=False)      # laid flat as the skin itself is


def lettered(part, v):
	"""The words painted on a part in letters tall enough to read from outside: their islands' names up to the letter."""
	at = {}
	for f, name in zip(part.faces, part.islands):
		if name.startswith("painted."):
			at.setdefault(word(name), set()).update(f)
	tall = lambda p: np.ptp((p - p.mean(0)) @ np.linalg.svd(p - p.mean(0), full_matrices=False)[2][1])
	return {name for name, used in at.items() if tall(v[sorted(used)]) > LETTER}


def word(name):
	return ".".join(name.split(".")[:3])      # painted.WORDS.which, and then the letter, its line and its stroke


def aboard(m):
	from cockpit import build     # which takes its frames from the exterior
	m.joint(NODE, (0, 0, 0))
	m.joint(LID, (0, 0, 0), "canopy")
	for node, part in build.model().parts.items():
		if not part.faces:
			continue
		to, v = m.part(LID if node == "canopy" else NODE), np.array(part.vertices, float).reshape(-1, 3) / 25.4
		whole = lettered(part, v)
		for n, faces in enumerate(pieces(part)):
			if part.islands[faces[0]].startswith(LINED) and not part.islands[faces[0]].startswith(STRIP):
				continue
			used = sorted({i for k in faces for i in part.faces[k]})
			p, name = v[used], f"{part.islands[faces[0]].rsplit('.', 2)[0]}.{node}.{n}"
			longest = np.ptp(p, axis=0).max()
			painted = part.islands[faces[0]].startswith("painted.")
			if word(part.islands[faces[0]]) not in whole if painted else longest <= LEAST:      # a word is kept or left out as one, not by its strokes
				continue
			finish = lambda k: "combiner" if part.finishes[k] == "glass" else f"pit_{part.finishes[k]}"
			if longest < SMALL and len(faces) > MANY:
				worn = [finish(k) for k in faces]
				(low, high), middle = prism(p)
				worn = max(sorted(set(worn)), key=worn.count)
				mesh.loft(to, name, [low, high], worn, closed=True)
				for ring, end in ((low, "a"), (high, "b")):
					mesh.cap(to, f"{name}.{end}", ring, worn, middle)
				continue
			at = {i: j for j, i in enumerate(used)}
			to.add(p, [[at[i] for i in part.faces[k]] for k in faces], [finish(k) for k in faces], [[(a / 25.4, b / 25.4) for a, b in part.flat[k]] for k in faces], [f"{name}.{part.islands[k]}" for k in faces], smooth=False)
			to.smooth[-len(faces):] = [part.smooth[k] for k in faces]
			if part.islands[faces[0]].startswith(STRIP):      # from outside the eye meets its other side: one just behind it, joined to it along its edges
				_, first, number = np.unique(p.round(4), axis=0, return_index=True, return_inverse=True)      # one where its ends meet
				own, far = [[int(number.reshape(-1)[at[i]]) for i in part.faces[k]] for k in faces], np.full((len(first), 1), 0.05)
				far[rim(own)] = 0
				to.add(behind(p[first], own, far), [f[::-1] for f in own], [finish(k) for k in faces], [[(a / 25.4, b / 25.4) for a, b in part.flat[k]][::-1] for k in faces], [f"outside.{name}.{part.islands[k]}" for k in faces], smooth=False)
				to.smooth[-len(faces):] = [part.smooth[k] for k in faces]
	backed(m)
