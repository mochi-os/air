# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Where the cockpit's faces lie: the panel's, the console's and the ceiling's own planes, from ../interior.json's
# measurements. Millimetres: aft from the certificate's datum, to starboard, up from the ground. numpy only.
import json
from pathlib import Path

import numpy as np

import form
from cockpit import kit
from cockpit.forms import smooth

HERE = Path(__file__).resolve().parent
CABIN = json.loads((HERE.parent / "interior.json").read_text())
FITTINGS = json.loads((HERE / "fittings.json").read_text())
LAYOUT = json.loads((HERE.parent / "layout.json").read_text())
EYE = np.array(FITTINGS["eye"]["at"], float)
FLOOR = CABIN["floor"]["height"]


def panel():
	# The instrument panel's sheet: across from the airframe's middle, up from the big display's top edge
	p = CABIN["panel"]
	a = np.radians(p["lean"])
	return kit.Face(np.array(p["corner"], float) - (0, p["corner_x"], 0), (0, 1, 0), (-np.sin(a), 0, np.cos(a)))


def console():
	# The console's sloping top: across from the airframe's middle, up it from its aft edge
	(x1, z1), (x0, z0) = CABIN["console"]["side"][:2]
	return kit.Face((x0, 0, z0), (0, 1, 0), (x1 - x0, 0, z1 - z0))


def ceiling():
	# The ceiling panel's lower face, from the middle of its fore edge: across to starboard, up it is aft, as who looks up
	# at it from a seat reads it
	(x0, z0), (x1, z1) = CABIN["roof"]["side"][1], CABIN["roof"]["side"][4]
	return kit.Face((x0, 0, z0), (0, 1, 0), (x1 - x0, 0, z1 - z0))


PANEL, CONSOLE, CEILING = panel(), console(), ceiling()


# --- the airframe's own skin, which what stands against it is held inside of
SKIN = form.Skin(json.loads((HERE.parent / "shape.json").read_text()))


def reach(fixed, low, high):
	# How far out from inside a line goes before it meets the skin: fixed(distance) gives (aft, across, up)
	for _ in range(40):
		m = (low + high) / 2
		p = [np.array([float(v)]) for v in fixed(m)]
		low, high = (m, high) if SKIN.distance(*p)[0] < 0 else (low, m)
	return low


def width(x, z):
	return reach(lambda d: (x, d, z), 0.0, 1200.0)


def top(x, y):
	return reach(lambda d: (x, y, d), float(SKIN.centre(x)), 3200.0)


def half_floor(x):
	# Half the floor's width: its edge round the chin windows, then out to the doors' sills
	edge = np.array(CABIN["floor"]["edge"], float)
	return float(np.interp(x, [*edge[:, 0], 1900], [*edge[:, 1], CABIN["floor"]["half"]]))


def outline(count=96):
	# The panel's edge from its port foot, over the top, to its starboard foot
	return smooth(np.array(CABIN["panel"]["outline"], float), count, closed=False)
