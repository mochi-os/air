# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit as every view but the pilot's sees it through the canopy: the detailed one (cockpit/build.py), its smallest
# pieces left out and its small round ones drawn as prisms, so that the two can never differ. Lettering is the engine's and
# only the detailed one has it. After the F-16's (../f16/pit.py). Inches, as exterior.py has them. numpy only.
import numpy as np

import mesh

LEAST, SMALL, MANY = 9 / 25.4, 40 / 25.4, 20      # a piece no longer than the first is left out; one under the second with more faces than the third is drawn as a prism


def finishes():
	# What its pieces wear, for paint.py: linear colour, and roughness with metalness
	from cockpit import lining
	return {f"pit_{k}": (lining.COLOURS[k], lining.SURFACES[k]) for k in lining.SEEN if k != "glass"}


def pieces(part):
	# A part's faces by the pieces they make up: which faces share a corner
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
	# A round piece's places as a prism's: two rings about the axis that differs most from the other two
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


def fit(m, node):
	from cockpit import build      # which takes the skin, the opening and the deck from here
	to = m.part(node)
	for own, part in build.model().parts.items():
		v = np.array(part.vertices, float).reshape(-1, 3) / 25.4
		for n, faces in enumerate(pieces(part)):
			used = sorted({i for k in faces for i in part.faces[k]})
			p, name = v[used], f"{part.islands[faces[0]].rsplit('.', 2)[0]}.{own}.{n}"
			longest = np.ptp(p, axis=0).max()
			if longest <= LEAST:
				continue
			finish = lambda k: "hud" if part.finishes[k] == "glass" else f"pit_{part.finishes[k]}"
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
