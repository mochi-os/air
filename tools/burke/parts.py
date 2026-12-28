# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Every node of the Arleigh Burke: its mesh at rest, its hinge and its parent, in
# the ship's axes with y = 0 on the water. The shapes are made in heights above
# her black band (ship.py), and lifted here, once.
import functools

import numpy as np

import arms
import below
import fittings as fitted
import mast
import ship
from shape import Mesh, split  # noqa: F401

LIFT = ship.L["waterline"]["band"]


@functools.lru_cache(maxsize=1)
def parts():
	# {name: (mesh, hinge, parent)}
	hull = ship.hull()
	hull += below.fixed()
	fittings = Mesh()
	out = {"hull": (hull, None, None), "deck": (arms.opened(ship.decks()), None, None), "deckhouse": (arms.opened(ship.deckhouse()), None, None), "stacks": (ship.stacks(), None, None), "fittings": (fittings, None, None)}
	for m in arms.mounts():
		fittings += m["fixed"]
		if "elevation" in m:
			out[f"{m['name']}_train"] = (m["train"], m["pivot"], None)
			out[f"{m['name']}_elevation"] = (m["elevation"], m["trunnion"], f"{m['name']}_train")
	frame, shut = arms.launchers()
	fittings += frame
	fittings += arms.decoys()
	fittings += arms.jammers()
	out["lids"] = (shut, None, None)
	out.update({name: (mesh, hinge, None) for name, (mesh, hinge) in below.moving().items()})
	for name, (mesh, pivot) in [*mast.mast().items(), *fitted.fittings().items()]:
		if name in out:
			mesh += out[name][0]
			pivot = out[name][1]
		out[name] = (mesh, pivot, None)
	for name, (mesh, hinge, parent) in out.items():
		mesh.points = [np.asarray(p, float) + (0, LIFT, 0) for p in mesh.points]
		out[name] = (mesh, None if hinge is None else np.asarray(hinge, float) + (0, LIFT, 0), parent)
	return out
