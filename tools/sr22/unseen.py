# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the aircraft nobody can see, so that the build leaves them out: those that see none of the open air past the rest of
# it (../shown.py), however its doors, surfaces, legs and covers stand and whichever wing it has lost, nor either seat past the
# cockpit built for it. The panes hide nothing, and stay.
#
# numpy; Blender traces it.
import json, math, os, subprocess, sys, tempfile
from pathlib import Path

import numpy as np

import exterior
import sheets
import shown

HERE = Path(__file__).resolve().parent
CLEAR = ("glass", "lens")
OUTER = ("wing_outer_right", "wing_outer_left")
turn = lambda degrees: math.radians(degrees)
# how it can stand: its drives, and the parts gone. A surface's trailing edge down is positive, so the elevator goes from -25 to 15 (sr22.go Throw)
POSES = (
	({}, ()),
	({"door.right": 1.0, "door.left": 1.0, "door.baggage": 1.0, "handle.right": 1.0, "handle.left": 1.0}, ()),   # each by its own travel
	({"door.right": 0.3, "door.left": 0.3, "door.baggage": 0.3}, ()),
	({"trailing.right": turn(35.5), "trailing.left": turn(35.5), "elevator": turn(15), "rudder": turn(20), "aileron.right": turn(12.5), "aileron.left": turn(-12.5), "steering": turn(60), "pitch": turn(12)}, ()),
	({"trailing.right": turn(16), "trailing.left": turn(16), "elevator": turn(-25), "rudder": turn(-20), "aileron.right": turn(-12.5), "aileron.left": turn(12.5), "steering": turn(-85), "pitch": turn(24), "oleo.nose": 0.12, "oleo.right": 0.2, "oleo.left": 0.2}, ()),
	({"parachute": 5.0, "propeller": 1.0}, ("propeller_blade_1", "propeller_blade_2", "propeller_blade_3", "propeller_blade_4")),
	({}, OUTER),
	({}, "all but the outer wings"),
)
HEADS = [(s, w, b) for s in (134, 139, 144, 149, 154) for w in (112, 117, 121, 124.5, 128) for b in (-20, -16, -12.2, -8, -4, 0, 4, 8, 12.2, 16, 20)]   # the same, closer together, for the cockpit itself
EYES = [(s, w, b) for s in (139, 147, 153) for w in (117, 124.5, 128) for b in (-20, -12.2, -4, 4, 12.2, 20)]   # [FS, WL, BL]: where a head in either seat goes


def travel(m, pose):
	"""A pose's doors and handles by the angle each opens to."""
	out = dict(pose)
	for name, j in m.joints.items():
		if j["drive"].split(".")[0] in ("door", "handle") and j["drive"] in pose:
			out[j["drive"]] = pose[j["drive"]] * OPEN[j["drive"].split(".")[0] if j["drive"] != "door.baggage" else "baggage"]
	return out


OPEN = {"door": turn(80), "handle": turn(45), "baggage": turn(100)}


def outside(m, soup, folder=None, tell=print):
	"""Which triangles some side shows."""
	node, clear = np.array(soup.node), np.isin(np.array(soup.paint), CLEAR)
	seen = clear.copy()
	for pose, gone in POSES:
		off = ~np.isin(node, OUTER) if isinstance(gone, str) else np.isin(node, gone)
		shut = exterior.posed(m, travel(m, pose))
		places = soup.places.copy()
		for name, matrix in shut.items():
			places[node == name] = places[node == name] @ matrix[:3, :3].T + matrix[:3, 3]
		if "parachute" in pose:
			off |= np.isin(node, ("parachute_cover", "strap_cover_right", "strap_cover_left"))
		asked = ~seen & ~off
		seen |= shown.looked(places, asked, ~clear & ~off, folder)
		tell(f"unseen: {int((~seen).sum())} of {len(seen)} left after {pose or gone or 'at rest'}", flush=True)
	return seen


def seats(solid, asked, eyes=EYES, folder=None, beside=None, count=400000):
	"""Which of some triangles a head in either seat sees past the solid ones; and, where those are the same and others that show beside them are given, which keep the light off what shows."""
	eyes = np.array([exterior.metres(np.array(e, float)) for e in eyes])
	with tempfile.TemporaryDirectory(dir=folder) as place:
		source, target = Path(place) / "in.npz", Path(place) / "out.npy"
		light = {} if beside is None else {"beside": beside, "count": count}
		np.savez(source, solid=solid, asked=asked, eyes=eyes, **light)
		subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(HERE / "unseen_seat.py"), "--", str(source), str(target)], check=True, stdout=subprocess.DEVNULL)
		return np.load(target)


def inside(path):
	"""A cockpit's triangles, its panes and screens' covers left out, as it stands in the aircraft."""
	import struct
	raw = Path(path).read_bytes()
	n = struct.unpack("<I", raw[12:16])[0]
	j, data = json.loads(raw[20:20 + n]), raw[28 + n:]
	kinds = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}

	def read(i, wide):
		a = j["accessors"][i]
		v = j["bufferViews"][a["bufferView"]]
		return np.frombuffer(data, kinds[a["componentType"]], a["count"] * wide, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)
	out = []

	def walk(i, at):
		node = j["nodes"][i]
		assert "rotation" not in node and "matrix" not in node and "scale" not in node, node["name"]
		at = at + np.array(node.get("translation", (0, 0, 0)))
		for p in j["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
			if "glass" not in j["materials"][p["material"]]["name"]:
				out.append(read(p["attributes"]["POSITION"], 3)[read(p["indices"], 1).ravel()].reshape(-1, 3, 3) + at)
		for kid in node.get("children", ()):
			walk(kid, at)
	for i in j["scenes"][0]["nodes"]:
		walk(i, np.zeros(3))
	return np.concatenate(out).astype(np.float64)


def kept(m, soup, cockpit, cache, variant, folder=None, tell=print):
	"""Which triangles the build keeps: those seen, and those beside one."""
	joints = {k: [v["parent"], v["kind"], np.asarray(v["at"]).tolist(), None if v["axis"] is None else np.asarray(v["axis"]).tolist(), v["drive"], v["keys"]] for k, v in m.joints.items()}
	key = sheets.digest(soup.places.astype(np.float32).tobytes(), soup.node, soup.paint, joints, Path(cockpit).read_bytes(), *((HERE / f).read_bytes() for f in ("unseen.py", "unseen_seat.py", "../fewer.py", "../shown.py", "../occlude.py")))

	def make():
		seen = outside(m, soup, folder, tell)
		asked = np.flatnonzero(~seen)
		seen[asked] = seats(np.concatenate([soup.places[~np.isin(np.array(soup.paint), CLEAR)], inside(cockpit)]), soup.places[asked], EYES, folder)
		tell(f"unseen: {int((~seen).sum())} left after the seats", flush=True)
		return {"seen": seen}
	return shown.ringed(soup.places, sheets.kept(cache, f"seen-{variant}", key, make)["seen"])


def within(soup, cache=None, folder=None):
	"""Which of the cockpit's triangles its build keeps: every one that moves, and the fixed ones a head in either seat sees past the fixed ones, or that keep the light off what it sees."""
	fixed = np.flatnonzero(np.array(soup.node) == "fixed")
	key = sheets.digest(soup.places.astype(np.float32).tobytes(), soup.node, HEADS, (HERE / "unseen_seat.py").read_bytes())

	def make():
		seen = np.ones(len(soup.node), bool)
		seen[fixed] = seats(soup.places[fixed], soup.places[fixed], HEADS, folder, np.delete(soup.places, fixed, 0))
		return {"seen": seen}
	return shown.ringed(soup.places, sheets.kept(cache, "seen-cockpit", key, make)["seen"])


def left(soup, keep):
	"""The model without the triangles not kept."""
	sheets.taken(soup, keep)
	soup.patch = [v for v, k in zip(soup.patch, keep.tolist()) if k]
	return soup
