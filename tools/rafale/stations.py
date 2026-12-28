# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Rafale's fourteen stations and how a round or a store sits on each, from
# facts.json `layout.stations` and `layout.carriage`. Dassault publishes no
# numbers for them, so they are counted from the port wingtip to the starboard
# one. Millimetres in the working frame; `side` 1 to starboard.
import json
from pathlib import Path

import numpy as np

FACTS = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())["layout"]
SEEN = FACTS["stations"]
ORDER = ("tip_left", "outer_left", "middle_left", "inner_left", "rear_left", "intake_left", "forward", "centre", "intake_right", "rear_right", "inner_right", "middle_right", "outer_right", "tip_right")

RAIL = (np.array([9813, 5051, -239.0]), np.array([12789, 5034, -66.0]))     # the tip rail's axis, from its nose to its tail
MICA = {"radius": 80.0, "shoe": 900.0}     # to its skin, and from its nose to its first shoe (mica.py)
METEOR = {"radius": 89.0, "length": 3670.0, "lug": 1726.0, "second": 2372.0}     # and its first two lugs (../typhoon/meteor.py)
FLOOR = -290.0     # the middle pylon's
GAP = 8.0     # between a round's skin and the rail that holds it
GUIDE = -459.0     # the foot of the middle launcher's guide
REAR = {"z": -535.0, "roll": 45.0}     # guessed: fin tips 40 or more clear of the body, and the lugs toward its corner


def unit(v):
	return np.asarray(v, float) / np.linalg.norm(v)


def seat(at, forward, up):
	# Where the round's first lug sits, the way it points and the way its lugs face
	forward = unit(forward)
	return {"mount": np.asarray(at, float), "forward": forward, "up": unit(np.asarray(up, float) - forward * (np.asarray(up, float) @ forward))}


def tip(side):
	# Beside the rail, lugs inboard, along its axis
	a, b = (p * [1, side, 1] for p in RAIL)
	along, up = unit(b - a), np.array([0, -side, 0.0])
	first = SEEN["tip"]["nose"][0] + MICA["shoe"]
	on = a + along * ((first - a[0]) / along[0])
	return seat(on - up * (46.0 + GAP), -along, up)


def middle(side):
	return seat((SEEN["middle"]["nose"][0] + MICA["shoe"], side * FACTS["carriage"]["middle"], GUIDE - GAP), (-1, 0, 0), (0, 0, 1))


def rack(side):
	# The triple rack against the middle pylon's floor (rack.py)
	return {"top": np.array([FACTS["rack"]["station"], side * FACTS["carriage"]["middle"], FLOOR]), "forward": np.array([-1.0, 0, 0]), "up": np.array([0, 0, 1.0])}


def rear(side):
	# Under the body's lower corner; the round runs in toward the tail as the photo shows
	(s0, y0), (s1, y1) = SEEN["rear"]["nose"], SEEN["rear"]["tail"]
	axis = lambda s: np.array([s, side * (y0 + (y1 - y0) * (s - s0) / (s1 - s0)), REAR["z"]])
	turn = np.radians(REAR["roll"])
	up = np.array([0, -side * np.sin(turn), np.cos(turn)])
	nose = (s0 + s1) / 2 - METEOR["length"] / 2
	lugs = [axis(nose + METEOR[k]) for k in ("lug", "second")]
	found = seat(lugs[0], axis(s0) - axis(s1), up)
	found["mount"] = lugs[0] + found["up"] * METEOR["radius"]
	return found | {"arms": [p + found["up"] * METEOR["radius"] for p in lugs]}


def store(lugs, y, floor):
	# Between a pylon's two hooks, where a store's back meets it
	a, b = (np.array([s, y, floor(s)]) for s in lugs)
	way = unit(a - b)
	return {"top": (a + b) / 2, "forward": way, "up": unit(np.array([0, 0, 1.0]) - way * way[2])}
