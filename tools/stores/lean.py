# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A store in as few triangles as look the same, and without the faces its own shape hides, by the A-10C's thin.py and
# unseen.py. Each moving part is looked at by itself, so whatever it uncovers as it moves is there.
import numpy as np

import thin
import unseen

OFF = 0.0002     # metres a surface may move: a tenth of a pixel a metre and a half off


def slimmed(parts, folder=None):
	"""{node: its part}, {node: the shading of each of its corners}."""
	fewer = {name: made for name, made in thin.thinned(parts, (), folder, within=OFF).items()}
	parts = {name: part for name, (part, _) in fewer.items()}
	corner, node, face, clear = unseen.spread(parts, ())
	given = {"clear": clear}
	for i in range(len(parts)):
		given[f"places{i}"], given[f"off{i}"] = corner.astype(np.float32), node != i
	seen, keep = unseen.asked(given, folder), {}
	for i, (name, part) in enumerate(parts.items()):
		keep[name] = np.zeros(len(part.faces), bool)
		np.logical_or.at(keep[name], face[node == i], seen[node == i])
	unseen.painted(parts, keep)
	left = {name: unseen.left(part, keep[name], fewer[name][1]) for name, part in parts.items()}
	bare = [name for name, (part, _) in left.items() if not part.faces]
	if bare:
		raise ValueError(f"nothing of {bare} is ever seen")
	return {name: part for name, (part, _) in left.items()}, {name: normals for name, (_, normals) in left.items()}
