# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays the H125 in fewer triangles (../fewer.py), and tells which nobody can see,
# so that the painted build leaves them out: those that see none of the open air
# past the rest of it (../shown.py), however its doors, windows, hook and rotors
# stand, turning or not, nor either front seat past the cockpit made for it. Its
# panes and lenses hide nothing, and stay. What a shape key bends keeps every
# triangle it has. Blender traces it (seat.py); numpy.
import json
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np

import check
import fewer
import sheets
import shown

HERE = Path(__file__).resolve().parent
CLEAR = ("glass", "tinted", "lamp", "port", "starboard", "tail", "strobe")
OFF = 0.0002   # metres a surface may move as it is thinned: under a pixel from a foot away
DEEP = {"lining": 0.0006, "seat": 0.0006, "cabin": 0.0006, "carpet": 0.0006, "shell": 0.0006, "hood": 0.0006}   # and what is seen through the panes or a door alone
WHOLE = ("fasteners", "lamps")   # left as they are: small, and thin over the skin
DOORS = ("door.front.left", "door.front.right", "door.rear.left", "door.rear.right", "door.hold.left", "door.hold.right", "door.hold.rear")
WINDOWS = ("window.front.left", "window.front.right")
# how it can stand: by drive
POSES = (
	{},
	{**dict.fromkeys(DOORS + WINDOWS, 1.0)},
	{**dict.fromkeys(DOORS, 0.12), **dict.fromkeys(WINDOWS, 0.5)},
	{**dict.fromkeys(DOORS, 0.5)},
	{"stores": 1.0},      # with the sling hook, which every other pose but the next two leaves off
	{"rotor.main": 0.7, "rotor.tail": 1.1, **{f"rotor.pitch.{k}": 0.3 for k in (1, 2, 3)}, **{f"rotor.flap.{k}": 0.12 for k in (1, 2, 3)}, "rotor.collective": 0.3, "rotor.cyclic.fore": 0.1, "rotor.cyclic.side": -0.08,
		"rotor.tail.pitch": 0.35, "rotor.tail.seesaw": 0.15, "stores": 1.0, "hook.open": 1.0, "hook.fore": 0.6, "hook.side": 0.4, "mirror.pan": 0.6, "mirror.tilt": 0.4, "skid.left": 0.08, "skid.right": 0.08},
	{"rotor.main": -1.3, "rotor.tail": -0.6, **{f"rotor.pitch.{k}": -0.1 for k in (1, 2, 3)}, **{f"rotor.flap.{k}": -0.05 for k in (1, 2, 3)}, "rotor.collective": -0.1, "rotor.cyclic.fore": -0.1, "rotor.cyclic.side": 0.08,
		"rotor.tail.pitch": -0.2, "rotor.tail.seesaw": -0.15, "stores": 1.0, "hook.fore": -0.6, "hook.side": -0.4, "mirror.pan": -0.6, "mirror.tilt": -0.4},
	{"rotor.main.speed": 40.0, "rotor.tail.speed": 60.0},   # seen as discs, or with its blades gone
)
EYE = (1.62, 0.465, 0.355)   # the pilot's, engine's axes, metres; the other seat's is its mirror
HEADS = [(EYE[0] + a, EYE[1] + b, side * EYE[2] + c) for side in (1, -1) for a in (-0.15, 0.0, 0.12) for b in (-0.08, 0.0, 0.07) for c in (-0.16, 0.0, 0.16)]


def tagged(model, soup):
	"""Gives every triangle a shape key bends its number (patch), and tells which nodes have one."""
	at, soup.patch, bent = 0, [], set()
	for i, _, corners, _, targets in model.pieces:
		count = len(corners) // 3
		soup.patch += [str(at + k) for k in range(count)] if targets else [""] * count
		if targets:
			bent.add(model.document["nodes"][i]["name"])
		at += count
	soup.patch += [""] * (len(soup.node) - at)
	return bent


def thinner(model, soup, folder=None):
	"""The faces laid in fewer triangles, but for those a shape key bends."""
	still = [*tagged(model, soup), *WHOLE, "patches"]
	off = np.array([DEEP.get(f, OFF) for f in soup.finish])
	off[np.isin(np.array(soup.node), still)] = 0
	soup.paint, soup.smooth = soup.finish, [0] * len(soup.node)
	fewer.simpler(soup, off, folder, fewer.STEP)      # held to OFF where a sliver is swapped away, it leaves twice as many standing out of the skin
	soup.finish = soup.paint
	return soup


def outside(craft, soup, folder=None, tell=print):
	"""Which triangles some side shows."""
	node, clear = np.array(soup.node), np.isin(np.array(soup.finish), CLEAR)
	seen = clear | (node == "patches")
	for pose in POSES:
		places, off = soup.places.copy(), node == "patches"
		for name in dict.fromkeys(soup.node):
			if name == "patches":
				continue
			i, mine = craft.number[name], node == name
			if craft.hidden(i, pose):
				off |= mine
				continue
			turn, place = craft.stands(i, pose)
			places[mine] = (places[mine] - craft.model.place[i]) @ turn.T + place
		asked = ~seen & ~off
		seen |= shown.looked(places, asked, ~clear & ~off, folder)
		tell(f"unseen: {int((~seen).sum())} of {len(seen)} left after {', '.join(pose) or 'at rest'}", flush=True)
	return seen


def inside(path):
	"""The cockpit's triangles as they rest in the aircraft, its panes left out."""
	raw = Path(path).read_bytes()
	n = struct.unpack("<I", raw[12:16])[0]
	j, data = json.loads(raw[20:20 + n]), raw[28 + n:]
	kinds, out = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}, []

	def read(i, wide):
		a = j["accessors"][i]
		v = j["bufferViews"][a["bufferView"]]
		return np.frombuffer(data, kinds[a["componentType"]], a["count"] * wide, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)

	def walk(i, turn, place):
		node = j["nodes"][i]
		if "matrix" in node:
			raise ValueError(f"{node['name']} has a matrix")
		place = place + turn @ np.array(node.get("translation", (0, 0, 0)), float)
		x, y, z, w = node.get("rotation", (0, 0, 0, 1))
		turn = turn @ np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) @ np.diag(node.get("scale", (1, 1, 1)))
		for p in j["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
			if "glass" not in j["materials"][p["material"]]["name"]:
				out.append(read(p["attributes"]["POSITION"], 3)[read(p["indices"], 1).ravel()].astype(float).reshape(-1, 3, 3) @ turn.T + place)
		for kid in node.get("children", ()):
			walk(kid, turn, place)
	for i in j["scenes"][0]["nodes"]:
		walk(i, np.eye(3), np.zeros(3))
	return np.concatenate(out)


def seats(solid, asked, folder=None, beside=None, count=400000):
	"""Which of some triangles a head in either front seat sees past the solid ones; and, where those are the same and others that show beside them are given, which keep the light off what shows."""
	with tempfile.TemporaryDirectory(dir=folder) as place:
		source, target = Path(place) / "in.npz", Path(place) / "out.npy"
		np.savez(source, solid=solid, asked=asked, eyes=np.array(HEADS), **({} if beside is None else {"beside": beside, "count": count}))
		subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(HERE / "seat.py"), "--", str(source), str(target)], check=True, stdout=subprocess.DEVNULL)
		return np.load(target)


def kept(craft, soup, cockpit, cache=None, folder=None, tell=print):
	"""Which triangles the build keeps: those seen, and those beside one."""
	joints = {k: [craft.model.parent[craft.number[k]], j["motion"], j.get("axis"), j.get("drive"), j.get("keys")] for k, j in craft.data["joints"].items()}
	key = sheets.digest(soup.places.astype(np.float32).tobytes(), soup.node, soup.finish, joints, Path(cockpit).read_bytes(), *((HERE / f).read_bytes() for f in ("unseen.py", "seat.py", "../fewer.py", "../shown.py", "../occlude.py")))

	def make():
		seen = outside(craft, soup, folder, tell)
		asked = np.flatnonzero(~seen & (np.array(soup.node) != "cockpit"))   # the game takes the plain cabin away from the pilot's seat
		solid = ~np.isin(np.array(soup.finish), CLEAR) & ~np.isin(np.array(soup.node), ("cockpit", "patches"))
		seen[asked] = seats(np.concatenate([soup.places[solid], inside(cockpit)]), soup.places[asked], folder)
		tell(f"unseen: {int((~seen).sum())} left after the seats", flush=True)
		return {"seen": seen}
	return shown.ringed(soup.places, sheets.kept(cache, "seen", key, make)["seen"])


def left(soup, keep):
	"""The model without the triangles not kept."""
	keep = np.asarray(keep)
	soup.places, soup.normals = soup.places[keep], soup.normals[keep]
	for name in ("node", "finish", "wears", "patch", "smooth"):
		setattr(soup, name, [v for v, k in zip(getattr(soup, name), keep.tolist()) if k])
	soup.paint = soup.finish
	return soup
