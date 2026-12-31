# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Whether reach.py would notice: each fault here is made alone in the cockpit's numbers, the cockpit is built from them, and
# the check it belongs to has to name the part at fault. The unbroken cockpit goes first, and has to pass on the same parts.
#
# usage: python3 -B controls.py     exits 1 if a fault passes
import copy
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
import pit  # noqa: E402
from cockpit import build, front, panels, reach  # noqa: E402


def changed(panel, **values):
	def fault():
		for key, value in values.items():
			assert panels.FACTS[panel][key] != value, f"{panel}.{key}: nothing to break"
			panels.FACTS[panel][key] = value
	return fault


def moved(panel, by):
	return lambda: panels.FACTS[panel].update(middle=[a + b for a, b in zip(panels.FACTS[panel]["middle"], by)])


# the check, the part it has to name, the fault
FAULTS = {
	"the hood's side drawn in over the switch panel": ("shield", "misc.", changed("shield", swell=[[105.0, 0.0], [118.2, 0.0]])),
	"the canopy's rail as thick beside the hood as behind it": ("shield", "rail.", changed("shield", clear=-2.0)),
	"the data display's box as deep as it was": ("shield", "data.", changed("data", thick=6.1)),
	"the data display back on the dials' plate, under the hood": ("reading", "data_entry", moved("data", (-6.0, 0, -0.6))),
	"the lamps' boxes ahead of the head-up glass's posts, as they stood": ("reading", "refuel_disconnect", lambda: pit.FACTS["hud"].update(box=[[109.6, 114.2], [4.5, 6.2], [123.7, 126.4]])),
	"the switch panel run back under the hood's side": ("reach", "autopilot_pitch", moved("misc", (-7.0, -3.0, 0))),
	"the dispenser's panel an inch nearer the seat": ("ride", "seat.arm", moved("dispenser", (0, 1.0, 0))),
}
CHECKS = {
	"shield": lambda m, name: [k for k in reach.through(m) if str(k).startswith(name)],
	"reading": lambda m, name: list(reach.unread(m, {name})),
	"reach": lambda m, name: list(reach.lost(m, {name})),
	"ride": lambda m, name: [k for k in reach.struck(m) if k[0].startswith(name)],
}


def main():
	assert front.SHIELD is panels.FACTS["shield"], "the hood no longer reads the numbers broken here"
	kept, glass, missed = copy.deepcopy(panels.FACTS), copy.deepcopy(pit.FACTS["hud"]), 0
	whole = build.model()
	for title, (check, name, _) in FAULTS.items():
		if found := CHECKS[check](whole, name):
			print(f"UNBROKEN FAILS  {title}: {found}")
			missed += 1
	for title, (check, name, fault) in FAULTS.items():
		fault()
		found = CHECKS[check](build.model(), name)
		print(f"{'caught' if found else 'MISSED'}  {title}: {[str(k) for k in found]}")
		missed += not found
		pit.FACTS["hud"].update(copy.deepcopy(glass))
		for key, value in kept.items():      # in place: the modules hold these very dictionaries
			if isinstance(value, dict):
				panels.FACTS[key].clear()
				panels.FACTS[key].update(copy.deepcopy(value))
	print(len(FAULTS), "faults,", missed, "missed")
	return missed


if __name__ == "__main__":
	sys.exit(bool(main()))
