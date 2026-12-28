# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What of the F-35 nobody can ever see, left out before it is laid on its sheets: a triangle stays when, in any of POSES, the sky reaches
# its front past the rest of the jet (skies.py, which Blender runs), or the pilot's eye meets it with the cockpit taken away. Every door,
# bay, leg and surface moves through the poses, with the stores there and not, and with each wing and the canopy gone. What of the
# airframe shows only past one set of doors goes on a node of its own (WELLS), which the game leaves out while they are shut.
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np

import airframe
import sheets

HERE = Path(__file__).resolve().parent
CLEAR = ("glass", "visor_glass", "sensor_glass")          # by sheet: what is seen through, and hides nothing
TURNING = ("wheel.", "lift.fan")                         # what these turn is seen from all round in time, so it stays whole
CABIN = ("cockpit", "pilot", "canopy")                   # not drawn from the seat, which has a cockpit of its own
HEADS = ((0, 0, 0), (0.1, 0.05, 0), (0, 0.08, 0.2), (0, 0.08, -0.2), (0.25, 0, 0.12), (0.25, 0, -0.12))        # the eye's travel, metres
SAMPLES = 256        # rays a texel, of which a triangle has six


def _open(share, **other):
	return {**{d: share for d in ("gear.nose", "gear.main", "gear.doors", "bay.left", "bay.right", "hook", "receptacle", "gun", "probe", "lift.doors", "canopy", "bar", "nozzle", "fold")}, **other}


def _surfaces(degrees, slat):
	a = np.radians(degrees)
	return {"slat": np.radians(slat), **{f"{n}.{side}": a * (1 if side == "left" or n == "rudder" else -1) for n in ("trailing", "aileron", "rudder", "stabilator") for side in ("left", "right")}, "steering": 1.5 * a}


def _lift(vane, nozzle, swing):
	return {"lift.vane": vane, "lift.nozzle": nozzle, "lift.swing": swing}


# What each pose drives (the points file's drives, those the jet has), and what has come away. The surfaces go to the furthest the
# flight core throws any, the flaperons' 35 degrees down
POSES = {
	"shut": ({}, ()),
	"standing": ({"gear.nose": 1, "gear.main": 1, "oleo.nose": 0.5, "oleo.left": 0.5, "oleo.right": 0.5, "stores": 1, "reflectors": 1, "nozzle": 1, **_lift(41.75, 0, 0)}, ()),
	"open": (_open(1, **_surfaces(35, 30), **_lift(41.75, 95, 12)), ()),
	"laden": (_open(1, stores=1, reflectors=1, **_surfaces(-35, 0), **_lift(104, 45, -12)) | {"fold": 0}, ()),
	"half": (_open(0.5, stores=1, **_surfaces(12, 15), **_lift(75, 45, 0)), ()),
	"quarter": (_open(0.25, **_surfaces(-12, 5), **_lift(60, 20, 6)), ()),
	"most": (_open(0.75, **_surfaces(-20, 20), **_lift(90, 70, -6)) | {"fold": 0}, ()),
	"torn": (_open(1, **_surfaces(20, 30), **_lift(90, 95, 0)) | {"fold": 0}, ("left", "right", "canopy")),
	"one": (_open(1, **_surfaces(5, -3)) | {"bay.right": 0, "gear.doors": 0, "fold": 0, "canopy": 0}, ("left",)),
}


# What stands behind each set of doors: its node, and the drives that open them
WELLS = {"wells": ("gear.",), "bay_left_well": ("bay.left",), "bay_right_well": ("bay.right",), "fan_well": ("lift.",)}


def _shutting(well):
	# Every way in but one set of doors, all the way and half, with all gone that can come away
	return [({k: 0 if k.startswith(WELLS[well]) else v for k, v in (_open(a, **_surfaces(20 * a, 30 * a), **_lift(90 * a, 70 * a, 0)) | {"fold": 0}).items()}, ("left", "right", "canopy")) for a in (1, 0.5)]


def _read(keys, x):
	return float(np.interp(x, [k[0] for k in keys], [k[1] for k in keys]))


def _turn(axis, angle):
	x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k


def posed(soup, entries, sheds, drive, gone):
	# Every triangle under a pose, and which are there
	lost, held, hidden = {sheds.get(g, g) for g in gone}, {}, set()
	for name, (parent, hinge) in soup.nodes.items():
		turn, move = held[parent] if parent else (np.eye(3), np.zeros(3))
		j, hinge = entries.get(name), np.asarray(hinge, float)
		if parent in hidden or name in lost:
			hidden.add(name)
		if j and j["motion"] in ("rotate", "slide", "show"):
			value = _read(j["keys"], drive.get(j["drive"], 0.0))
			if j["motion"] == "show" and value <= 0.5:
				hidden.add(name)
			own = _turn(j["axis"], value) if j["motion"] == "rotate" else np.eye(3)
			shift = np.asarray(j["axis"], float) / np.linalg.norm(j["axis"]) * value if j["motion"] == "slide" else 0
			turn, move = turn @ own, turn @ (hinge + shift - own @ hinge) + move
		held[name] = turn, move
	node, names = np.array(soup.node), list(soup.nodes)
	places, there = soup.places.copy(), np.ones(len(node), bool)
	for name in names:
		mine = node == name
		places[mine] = places[mine] @ held[name][0].T + held[name][1]
		there[mine] = name not in hidden
	return places, there


def kept(soup, entries, sheds, eye, folder=None):
	# The key of, and a call that makes, which triangles stay (0 none, 1 where it is, 2 on the first of WELLS, ...)
	node, clear = np.array(soup.node), np.isin(np.array(soup.wears), CLEAR)
	whole = {n for n, j in entries.items() if j.get("drive", "").startswith(TURNING)}
	whole |= {n for n, (parent, _) in soup.nodes.items() if parent in whole}
	arrays = {"clear": clear, "cabin": np.array([n.startswith(CABIN) for n in soup.node]), "heads": np.asarray(eye, float) + HEADS, "samples": np.int64(SAMPLES)}
	wells = [w for w, drives in WELLS.items() if any(j.get("drive", "").startswith(drives) for j in entries.values())]
	for name, (drive, gone) in {**{f"seen/{k}": v for k, v in POSES.items()}, **{f"{w}/{i}": v for w in wells for i, v in enumerate(_shutting(w))}}.items():
		places, there = posed(soup, entries, sheds, drive, gone)
		arrays[f"places/{name}"], arrays[f"there/{name}"] = places.astype(np.float32), there
	script = HERE / "skies.py"

	def look():
		with tempfile.TemporaryDirectory(dir=folder) as place:
			source, target = Path(place) / "in.npz", Path(place) / "out.npz"
			np.savez(source, **arrays)
			subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script), "--", str(source), str(target)], check=True, stdout=subprocess.DEVNULL)
			met = dict(np.load(target))
		seen = met["seen"] | clear | np.isin(node, sorted(whole))
		# a hidden face that shares a corner with one that shows stays, so that no edge of an opening is left ragged
		corner = np.unique(np.round(soup.places.reshape(-1, 3), 5), axis=0, return_inverse=True)[1].reshape(-1, 3)
		number = np.unique(node, return_inverse=True)[1].astype(np.int64) * (int(corner.max()) + 1)
		beside = np.unique((corner + number[:, None])[seen])
		stays = (seen | np.isin(corner + number[:, None], beside).any(1)).astype(np.int8)
		for k, w in enumerate(wells):
			stays[met["seen"] & ~met[w] & ~clear & (node == "airframe") & (stays == 1)] = 2 + list(WELLS).index(w)
		return stays
	return sheets.digest(script.read_bytes(), Path(__file__).read_bytes(), *(np.asarray(arrays[k]).tobytes() for k in sorted(arrays)), node.tolist()), look


def removed(soup, entries, sheds, eye, cache=None, scratch=None):
	# The jet without what nobody can see, and what shows only past a set of doors on a node of its own
	key, look = kept(soup, entries, sheds, eye, scratch)
	stays = sheets.kept(cache, "unseen-" + airframe.JET, key, look)
	for k, w in enumerate(WELLS):
		mine = np.flatnonzero(stays == 2 + k).tolist()
		if mine:
			soup.nodes[w] = None, (0.0, 0.0, 0.0)
			for i in mine:
				soup.node[i] = w
	return sheets.taken(soup, stays > 0)
