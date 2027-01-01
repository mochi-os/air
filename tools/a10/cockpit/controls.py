# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Whether reach.py and sight.py would notice: each fault here is made alone in the cockpit's numbers, the cockpit is built from them, and
# the check it belongs to has to name the part at fault. The unbroken cockpit goes first, and has to pass on the same parts.
#
# usage: python3 -B controls.py     exits 1 if a fault passes
import copy
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
import numpy as np  # noqa: E402

from cockpit import build, front, look, panels, reach, shell, sight  # noqa: E402


def moved(panel, by):
	return lambda: panels.FACTS[panel].update(middle=[a + b for a, b in zip(panels.FACTS[panel]["middle"], by)])


def raised():
	front.SCREENS["left"] = ((228.5, -10.25, 130.97), 10.6)


def opened():
	# The end wall left out from behind the seat
	whole = shell.aft

	def aft(m):
		whole(m)
		part = m.parts["fixed"]
		keep = [i for i, island in enumerate(part.islands) if island.split(".")[0] != "bulkhead"]
		assert len(keep) < len(part.faces), "nothing to leave out"
		for field in ("faces", "finishes", "islands", "smooth"):
			setattr(part, field, [getattr(part, field)[i] for i in keep])
	shell.aft = aft


def leaking(m, name):
	where, paint = look.triangles(m, ("pane",))
	_, bad = sight.leaks(where, paint, np.array(look.EYE, float), -180, -20)
	return [f"{len(bad)} lines"] if len(bad) else []


# the check, the part it has to name, the fault
FAULTS = {
	"the left display raised through the hood": ("shield", "display_left", raised),
	"the altimeter let in behind the panel": ("reading", "altimeter", moved("altimeter", (-1.5, 0, 0))),
	"the marker beacon's lamp let in behind the panel, with the climb dial beside it": ("reading", "marker_beacon", moved("climb", (-1.5, 0, 0))),
	"the intercom's panel sunk under the console's tray": ("reach", "intercom_tacan", moved("intercom", (0, 0, -1.6))),
	"no wall behind the seat": ("closed", "", opened),
}
CHECKS = {
	"shield": lambda m, name: [k for k in reach.through(m) if str(k).startswith(name)],
	"reading": lambda m, name: list(reach.unread(m, {name})),
	"reach": lambda m, name: list(reach.lost(m, {name})),
	"closed": leaking,
}


def main():
	kept, missed = copy.deepcopy(panels.FACTS), 0
	screens, aft = dict(front.SCREENS), shell.aft
	whole = build.model()
	for title, (check, name, _) in FAULTS.items():
		if check != "closed" and check != "shield":
			assert name in whole.grips or name in whole.screens or name in whole.dials or name in whole.lamps, f"{name}: no such part to lose"
		if found := CHECKS[check](whole, name):
			print(f"UNBROKEN FAILS  {title}: {found}")
			missed += 1
	for title, (check, name, fault) in FAULTS.items():
		fault()
		found = CHECKS[check](build.model(), name)
		print(f"{'caught' if found else 'MISSED'}  {title}: {[str(k) for k in found]}", flush=True)
		missed += not found
		for key, value in kept.items():      # in place: the modules hold these very dictionaries
			if isinstance(value, dict):
				panels.FACTS[key].clear()
				panels.FACTS[key].update(copy.deepcopy(value))
		front.SCREENS.update(screens)
		shell.aft = aft
	print(len(FAULTS), "faults,", missed, "missed")
	return missed


if __name__ == "__main__":
	sys.exit(bool(main()))
