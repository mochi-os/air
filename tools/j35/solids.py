# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Reads each piece's faces as the build will hand them over: which are closed, which are wound the wrong way, which hold no
# area. A piece is what one call laid (its island's name up to its number and side), or, of the skins, what joins. usage: python3 -B solids.py [part ...]
import collections, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import parts


def read(part):
	# The part's pieces, joined where faces share an edge by place: (faces, open edges, edges run twice one way, volume)
	places, faces = {}, []
	for f, island in zip(part.faces, part.islands):
		words = str(island).split(".")
		n = next((k for k, w in enumerate(words) if w in ("l", "r") and k and words[k - 1].isdigit()), None)
		piece = ".".join(words[:n + 1]) if n else ""
		g = [places.setdefault((piece, *np.round(part.vertices[i], 6)), len(places)) for i in f]
		g = [a for k, a in enumerate(g) if a != g[k - 1]]
		faces.append(g)
	at = np.array([k[1:] for k in places], float)
	parent = list(range(len(at)))
	def root(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i
	for g in faces:
		for a, b in zip(g, g[1:]):
			parent[root(a)] = root(b)
	groups = collections.defaultdict(list)
	for k, g in enumerate(faces):
		if g:
			groups[root(g[0])].append(k)
	out = []
	for ks in groups.values():
		edges = collections.Counter()
		volume = area = 0.0
		names = collections.Counter(str(part.islands[k]).split(".")[0] for k in ks)
		for k in ks:
			g = faces[k]
			if len(g) < 3:
				continue
			for a, b in zip(g, g[1:] + g[:1]):
				edges[a, b] += 1
			p = at[g]
			for i in range(1, len(g) - 1):
				c = np.cross(p[i] - p[0], p[i + 1] - p[0])
				volume += p[0] @ c / 6
				area += np.linalg.norm(c) / 2
		loose = sum(n for (a, b), n in edges.items() if not edges.get((b, a)))
		twice = sum(1 for n in edges.values() if n > 1)
		out.append((names.most_common(1)[0][0], len(ks), loose, twice, volume, area))
	return sorted(out)


if __name__ == "__main__":
	import look
	wanted = sys.argv[1:]
	for name, part in look.built()[0].items():
		if wanted and not any(name.startswith(w) for w in wanted):
			continue
		for piece, count, loose, twice, volume, area in read(part):
			state = "inside out" if volume < 0 and not loose else ("open" if loose else "closed")
			print(f"{name:26s} {piece:22s} {count:6d} faces  {state:10s} loose {loose:4d}  twice {twice:3d}  volume {volume:9.5f} m3  area {area:7.3f} m2")
