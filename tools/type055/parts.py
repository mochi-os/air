# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Every node of the Type 055's model, and the points file's data, for build.py
# and look.py.
import arms
import below
import fittings
import shape
import ship


def parts():
	# {node: (its mesh in the ship's axes, its parent, its hinge)}
	out = ship.parts()
	out.update(below.parts())
	mounts = arms.mounts()
	out["fittings"] = (fittings.fixed() + arms.bases(mounts), "hull", (0, 0, 0))
	out.update(arms.nodes(mounts))
	out["rails"] = (fittings.rails(), "hull", (0, 0, 0))
	out["nets"] = (fittings.nets(), "hull", (0, 0, 0))
	out["lids"] = (fittings.lids_shut(), "hull", (0, 0, 0))
	# one lid by itself, which the engine draws over every cell in the place of
	# those: worked out where the first cell's lies, and left at the ship's origin
	_, _, hinge, bearing = fittings.lids()[0]
	out["cell_lid_strike"] = (fittings.lid().moved(shape.turn(shape.UP, bearing), hinge), "hull", tuple(hinge))
	for side in ("port", "starboard"):
		out["hangar_" + side] = (*_door(fittings.hangar_door(side)),)
		out["boat_" + side] = (*_door(fittings.boat_door(side)),)
		out["torpedo_" + side] = (*_door(fittings.torpedo_door(side)),)
	return out


def _door(made):
	mesh, hinge = made
	return mesh, "hull", tuple(hinge)
