# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Swings a store's moving parts through their drive and finds what they pass through, without Blender: every edge of a part
# that moves against every face of what does not, and the other way round (../a10/sweep.py). Contacts that belong are
# named in MEANT, each with its reason.
#
# usage: python3 -B swing.py [KIND ...]      exits 1 on a contact not meant
import fnmatch
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import cluster  # noqa: E402
import look  # noqa: E402
import rack  # noqa: E402
import sweep  # noqa: E402  the airframe's

MEANT = (
	("root.*", "pivot.*", "the fin turns on its bolt"),
	("leaf.*", "pivot.*", "the leaves turn on their pin"),
	("screw.*", "brace.*.eye.*", "a brace's screw turns down through its arm's eye"),
	("screw.*", "brace.*.[01].*", "and through the end of the arm the eye is forged on"),
	("screw.*.back.*", "beam.*", "a shoulder's inner screws run up through clearance holes in the beam's flank"),
	("pad.*", "screw.*", "a pad rocks on its screw's end"),
	("screw.*", "pad.*", "a pad rocks on its screw's end"),
)


def soup(part, places, keep=lambda island: True):
	corners, names = [], []
	for face, island in zip(part.faces, part.islands):
		if keep(island):
			for k in range(1, len(face) - 1):
				corners.append(places[[face[0], face[k], face[k + 1]]])
				names.append(island)
	points = np.array(corners).reshape(-1, 3)
	triangles = np.arange(len(points)).reshape(-1, 3)
	return SimpleNamespace(points=points, triangles=triangles, edges=np.concatenate([triangles[:, [a, (a + 1) % 3]] for a in range(3)])), names


def drives(kind, m):
	# The parts that move by themselves, the drive of each and the ends of its range
	if kind in rack.KINDS:
		first, last = (v * rack.INCH for v in rack.value(rack.FACTS["rack"][kind]["stores"]))
		return [(n, j["drive"], first, last) for n, j in sorted(m.joints.items())]
	return [(n, "open", 0, 1) for n in sorted(m.parts) if n.startswith("fin_")]


def contacts(m, node, drive, steps=19, meant=MEANT, first=0, last=1):
	# {(the mover's piece, the other's): [how far along, ...]}
	out = defaultdict(set)
	for share in np.linspace(first, last, steps):
		placed = look.posed(m, {drive: share})
		mover, movers = soup(m.parts[node], placed[node])
		for other in placed:
			if other == node:
				continue
			still, others = soup(m.parts[other], placed[other])
			for a, b, names, more, flip in ((mover, still, movers, others, False), (still, mover, others, movers, True)):
				edge, triangle, _ = sweep.crossings(a, b)
				for i, j in zip(edge % len(a.triangles), triangle):
					pair = (more[j], names[i]) if flip else (names[i], more[j])
					if not any(fnmatch.fnmatch(pair[0], x) and fnmatch.fnmatch(pair[1], y) for x, y, _ in meant):
						out[pair].add(round(float(share), 3))
	return out


def main():
	bad = 0
	for kind in sys.argv[1:] or [*cluster.KINDS, *rack.KINDS]:
		m = (rack if kind in rack.KINDS else cluster).build(kind)
		for node, drive, first, last in drives(kind, m):
			found = contacts(m, node, drive, first=first, last=last)
			bad += len(found)
			print(f"{kind} {node}: {len(found)} contacts")
			for (a, b), shares in sorted(found.items()):
				print(f"   {a} through {b}: {min(shares):.2f} to {max(shares):.2f}")
	return bad


if __name__ == "__main__":
	sys.exit(main() > 0)
