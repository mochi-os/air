# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What each jet's Litening looks from and what the jet hides from it, on every station that takes one, for the client
# (web/src/game/pod.ts, Sight). Read off the finished models, so run it again when a jet's outside or its hardware
# changes: each is unpacked by ../ford/unpack.mjs. The pod's own places are from its centre of gravity, metres forward,
# up toward the jet and to its right; the jet's are its points file's.
#
#     python3 -I sights.py FOLDER OUT.json     (FOLDER: the models unpacked, NAME.glb)
#     python3 -I sights.py --names             (the models it reads)
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "f16"), str(HERE.parent / "verify")]
import hides  # noqa: E402
import model as verify  # noqa: E402

ASSETS = HERE.parent.parent / "web/src/assets"
POD = {"fa18c": "litening-left", "a10c": "litening-right"}
STATIONS = {"fa18c": ("4", "5"), "a10c": ("2", "10")}
# What a jet with a full load hangs beside the pod that hides most: on the A-10C the station inboard, with three stores
# on either rack that goes there (the rack, then what it holds).
BESIDE = {"a10c": {"2": "3", "10": "9"}}
RACKS = (("ter9a", "mk82-new"), ("lau88-new", "agm65d"))
# How far across each picture sees, degrees: the wide infrared and both narrow ones as the DCS F/A-18C guide gives them,
# which gives the television's wide one too.
FIELDS = {"infrared": {"wide": 4, "narrow": 1}, "television": {"wide": 3.5, "narrow": 1}}
# How far the head looks from straight ahead, degrees, + up; as the nose rolls all the way round, the greater is the cone
# it reaches. Down and back, as far as the pod's own body lets it see: that comes into view at 153 (measured on the
# built pod). Up, as far as the turret turns (facts.json, turret).
PITCH = (-150, 44.5)
NAMES = ("fa18c", "a10c", *(n for pair in RACKS for n in pair))


def read(name):
	return json.loads((ASSETS / f"{name}.json").read_text())


def frame(place):
	"""A place's three ways, as rows: forward, up and to the right."""
	f, u = (np.asarray(place[k], float) for k in ("forward", "up"))
	return np.stack([f, u, np.cross(f, u)])


def seated(tris, mount, place):
	"""A store's faces where it hangs: its own mount at the place's top, turned as the place is."""
	return (tris - mount) @ frame(place) + place["top"]


def hung(name):
	"""The nodes that hang from a jet: its pylons, launchers and tanks."""
	made = read(name)
	named = {part for at in made["points"]["hardpoints"].values() for part in at["parts"]}
	return named | {n for n, j in made["joints"].items() if j.get("drive") == "stores"}


def given(jet, station):
	"""What hangs on the pod's own station without it, and comes off for it: a tank, an ejector."""
	return {n for n in read(jet)["points"]["hardpoints"][station]["parts"] if n.startswith(("tank", "ejector"))}


def place(jet, station):
	"""Where the top of the pod comes on a station, and the ways it points."""
	if jet == "fa18c":
		return read("litening-pylon")["points"]["stations"][station]
	return read(jet)["points"]["hardpoints"][station]["store"]


def loads(folder, jet, station):
	"""The faces of each full rack beside the pod."""
	beside = BESIDE.get(jet, {}).get(station)
	if not beside:
		return []
	at, out = read(jet)["points"]["hardpoints"][beside]["store"], []
	for rack, store in RACKS:
		points = read(rack)["points"]
		own = verify.Model(folder / f"{store}.glb").triangles()
		held = [seated(own, read(store)["points"]["mount"], seat) for seat in points["seats"].values()]
		out.append(seated(np.concatenate([verify.Model(folder / f"{rack}.glb").triangles(), *held]), points["mount"], at))
	return out


def union(tables):
	"""The stretches any of the tables hides, bearing by bearing."""
	out = []
	for lists in zip(*tables, strict=True):
		spans = []
		for a, b in sorted(s for one in lists for s in one):
			if spans and a - spans[-1][1] <= hides.GAP:
				spans[-1][1] = max(spans[-1][1], b)
			else:
				spans.append([a, b])
		out.append(spans)
	return out


def sight(folder, jet, station):
	pod, at = read(POD[jet])["points"], place(jet, station)
	turn, pivot = frame(at), pod["turret"]["centre"]
	middle = np.asarray(at["top"]) - np.asarray(pod["mount"]) @ turn     # the pod's own origin, in the jet's frame
	eye = middle + np.asarray(pivot) @ turn
	parts, off = verify.Model(folder / f"{jet}.glb").parts(), hung(jet)
	parts = {n: t for n, t in parts.items() if n not in given(jet, station)}
	clean = hides.table(np.concatenate([t for n, t in parts.items() if n not in off]), eye)
	hardware = np.concatenate(list(parts.values()))
	laden = union([hides.table(np.concatenate([hardware, *more]), eye) for more in ([[load] for load in loads(folder, jet, station)] or [[]])])
	return {
		"middle": [round(float(x), 5) + 0.0 for x in middle], "forward": at["forward"], "up": at["up"], "pivot": pivot,
		"pitch": PITCH, "fields": FIELDS,
		"hidden": {"step": hides.STEP, "clean": clean, "laden": laden},
	}


def main(folder, out):
	with ProcessPoolExecutor(max_workers=4) as pool:
		made = {jet: {station: pool.submit(sight, folder, jet, station) for station in STATIONS[jet]} for jet in STATIONS}
		made = {jet: {station: job.result() for station, job in jobs.items()} for jet, jobs in made.items()}
	out.write_text(json.dumps(made, separators=(",", ":")) + "\n")


if __name__ == "__main__":
	if sys.argv[1:] == ["--names"]:
		print("\n".join(NAMES))
	else:
		main(Path(sys.argv[1]), Path(sys.argv[2]))
