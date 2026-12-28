# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Every node of HMS Defender's model, for build.py and look.py.
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # before numpy loads

import aft
import arms
import below
import fore
import foredeck
import houses
import masts
import shape
import ship


def parts():
	# {node: (its mesh in the ship's axes, its parent, its hinge)}
	out = ship.parts()
	out.update(below.parts())
	out["decks"] = (foredeck.through(out["decks"][0]), *out["decks"][1:])
	mounts = arms.mounts()
	out["fittings"] = (foredeck.fixed() + masts.fixed() + houses.fixed() + aft.fixed() + fore.fixed() + arms.bases(mounts), "hull", (0, 0, 0))
	out.update(arms.nodes(mounts))
	out.update(aft.leaves())
	out["lids"] = (foredeck.shut(), "hull", (0, 0, 0))
	out["caps"] = (foredeck.capped(), "hull", (0, 0, 0))
	# one of each lid by itself, which the engine draws over every cell in the place of those, its hinge
	# ahead: worked out where a starboard cell's lies, and left at the ship's origin
	ahead = shape.turn(shape.UP, 90)
	hinge = next(h for h, way in foredeck.lids() if way > 0)
	out["cell_lid_sylver"] = (foredeck.lid().moved(ahead, hinge), "hull", tuple(hinge))
	hinge = next(foredeck.vent_hinge(*v) for v in foredeck.vents() if v[2] > 0)
	out["vent_leaf_sylver"] = (foredeck.vent().moved(ahead, hinge), "hull", tuple(hinge))
	place = next(p for p, _ in foredeck.tubes() if p[2] > 0)
	out["cell_lid_ceptor"] = (foredeck.flat_lid().moved(None, place), "hull", tuple(place))
	return out
