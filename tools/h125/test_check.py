# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Negative controls for check.py: each row must pass on the model as built and
# fail once the thing it measures is broken in a copy of that model.
#
# usage: python3 -I test_check.py MODEL.glb MODEL.json [--only GROUP,...]
# (--only painted takes the model paint.py made)
import contextlib
import io
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np  # noqa: E402

import check  # noqa: E402

DOORS = ("door_front_left", "door_front_right", "door_rear_left", "door_rear_right", "door_hold_left", "door_hold_right", "door_hold_rear")


def moved(craft, names, change, target=None):
	# The faces of some nodes put through `change`, which takes corners in the
	# engine's axes from the model's origin
	touched = 0
	for k, (i, paint, corners, normals, targets) in enumerate(craft.model.pieces):
		if craft.names[i] in names:
			place = craft.model.place[i]
			new = change((corners + place).astype(float).copy(), paint) - place
			touched += int(new.shape != corners.shape or not np.allclose(new, corners, atol=1e-7))
			craft.model.pieces[k] = (i, paint, new, normals, targets)
	assert touched, f"nothing changed in {names}"


def shifted(*by):
	return lambda p, paint: p + np.array(by)


def stretched(k, factor):
	def change(p, paint):
		p[:, k] *= factor
		return p
	return change


def beyond(k, limit, by):
	# Points past a limit along an axis, pushed on
	def change(p, paint):
		p[np.sign(limit) * p[:, k] > abs(limit), k] += by
		return p
	return change


def joint(name, **values):
	def change(craft):
		craft.data["joints"][name].update({k: v(craft.data["joints"][name][k]) if callable(v) else v for k, v in values.items()})
	return change


def flipped(p, paint):
	# Every face turned to look the other way
	return p.reshape(-1, 3, 3)[:, ::-1].reshape(-1, 3)


def fewer(p, paint):
	# Starboard's faces ahead of the mast dropped, three in four
	t = p.reshape(-1, 3, 3)
	drop = (t[:, :, 2].mean(1) > 0) & (t[:, :, 0].mean(1) > 2.4) & (np.arange(len(t)) % 4 > 0) & (paint == "paint" or paint == "skin")
	return t[~drop].reshape(-1, 3)


def unlit(name):
	# A part's inside read from its sheet's darkest place
	def change(craft):
		from PIL import Image
		d, model = craft.model.document, craft.model
		slot = next(p for n in d["nodes"] if n["name"] == name for p in d["meshes"][n["mesh"]]["primitives"] if d["materials"][p["material"]]["name"] == "trim")
		v = d["bufferViews"][d["images"][d["textures"][d["materials"][slot["material"]]["occlusionTexture"]["index"]]["source"]]["bufferView"]]
		light = np.asarray(Image.open(io.BytesIO(bytes(model.data[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]))).convert("RGB"))[:, :, 0]
		y, x = np.unravel_index(light.argmin(), light.shape)
		read, spot = model.read, np.array(((x + 0.5) / light.shape[1], (y + 0.5) / light.shape[0]), np.float32)
		model.read = lambda i: np.tile(spot, (len(read(i)), 1)) if i == slot["attributes"]["TEXCOORD_0"] else read(i)
	return change


def dented(p, paint):
	low = (p[:, 2] > 0) & (p[:, 0] > 2.4)
	p[low, 2] -= 0.03
	return p


def scrapped(p, paint):
	# One of a pane's faces again, clear of the rest
	return np.concatenate([p, p[:3] + 0.02]) if paint in check.THROUGH else p


def open_ended(side, low, high):
	# A hold's lining on one side without the faces that lie between two places along the aircraft
	def change(p, paint):
		t = p.reshape(-1, 3, 3)
		return t[~((t[:, :, 2].mean(1) * side > 0) & (t[:, :, 0] > low).all(1) & (t[:, :, 0] < high).all(1))].reshape(-1, 3)
	return change


def model(*arguments):
	return lambda craft: moved(craft, *arguments)


BLADES = [f"rotor_main_blade_{k}_pitch" for k in (1, 2, 3)]
TAIL_BLADES = ["rotor_tail_blade_1", "rotor_tail_blade_2"]
# group, the row's words, what breaks it
CASES = [
	("rest", "joints without a node", lambda c: c.data["joints"].update(ghost={"motion": "rotate", "axis": [1, 0, 0], "drive": "ghost", "keys": [[0, 0], [1, 1]]})),
	("rest", "off unit length", joint("rotor_main", axis=lambda a: [1.01 * v for v in a])),
	("rest", "not at rest", joint("door_front_left", keys=[[0, 0.1], [1, 1.4]])),
	("rest", "running backward", joint("door_front_left", keys=[[0, 0], [1, 1.4], [0.5, 1.5]])),
	("rest", "a motion the engine has not", joint("skid_left", motion="translate")),
	("rest", "driven but not there", joint("cross_tubes", morphs=lambda m: {**m, "front": m["left"]})),
	("rest", "the main rotor's blades and disc", joint("rotor_main_disc", keys=[[0, 1], [1, 0]])),
	("rest", "the tail rotor's blades and disc", joint("rotor_tail_blades", keys=[[0, 1], [300, 1]])),
	*[("rest", f"{n} off the lamp", lambda c, n=n: c.data["points"]["lights"][n]["position"].__setitem__(1, c.data["points"]["lights"][n]["position"][1] + 0.08 * (-1 if n == "landing" else 1))) for n in ("landing", "position_left", "position_right", "position_tail", "strobe")],
	("sizes", "fuselage length", model(["airframe"], beyond(0, 2.9, 0.05))),
	("sizes", "fuselage width", model(["airframe", *DOORS], stretched(2, 1.12))),
	("sizes", "stabiliser span", model(["tail"], beyond(2, 1.2, 0.05))),
	("sizes", "underside off", model(["skid_left"], shifted(0, -0.08, 0))),
	("sizes", "rotor head's top", model(["rotor_main"], shifted(0, 0.05, 0))),
	("sizes", "top of the strobe", model(["lamps"], shifted(0, 0.05, 0))),
	("sizes", "tail guard's foot", model(["tail", "fittings"], shifted(0, 0.09, 0))),
	("sizes", "belly against", model(["airframe"], shifted(0, -0.08, 0))),
	("sizes", "skids' width", model(["skid_left"], shifted(0, 0, -0.13))),
	("sizes", "main rotor's radius", model(BLADES[:1], lambda p, paint: p + (p[:, :1] < -4) * np.array((-0.03, 0, 0)))),
	("alike", "nose: faces' share", model(["airframe"], fewer)),
	("alike", "nose: the skin off", model(["airframe"], dented)),
	("inside", "at rest", model(["skid_left"], flipped)),
	("inside", "doors open", model(["rooms"], flipped)),   # the seats, seen through the doors alone
	("inside", "with the sling hook", model(["hook_side"], flipped)),
	*[("holds", f"{d}:", model(["holds"], open_ended(*end))) for d, end in (("door_hold_right", (1, -0.86, -0.78)), ("door_hold_left", (-1, -0.86, -0.78)), ("door_hold_rear", (-1, -1.04, -0.98)))],
	*[("holds", f"door_hold_{d}:", model(["holds"], shifted(0, 0, by))) for d, by in (("right", -0.02), ("left", 0.02), ("rear", 0.02))],      # its rim out of the doorway's edge
	("sling", "without them", joint("sling", keys=[[0, 1], [1, 1]])),
	("sling", "missing when fitted", joint("sling", keys=[[0, 0], [1, 0]])),
	("sling", "anything else", lambda c: c.data["joints"].update(slip_string={**c.data["joints"]["sling"]})),
	("sling", "over the ground", model(["hook_side"], shifted(0, -0.05, 0))),      # its plates hang the lowest
	("doubled", "widest face", model(["tail"], lambda p, paint: np.concatenate([p, p[:3 * (len(p) // 6)]]))),
	("panes", "glass in scraps", model(["window_front_right"], scrapped)),
	("panes", "panes missing", model(["window_front_right"], lambda p, paint: p * 0.01 if paint in check.THROUGH else p)),
	("through", "roof", model(["fittings"], shifted(0, -0.05, 0))),
	("through", "belly", model(["fittings"], shifted(0, 0.05, 0))),
	*[("sweeps", f"{d}:", joint(d if d != "door_rear_left" else "door_rear_left_out", axis=lambda a: [-v for v in a])) for d in DOORS],
	*[("sweeps", f"window_front_{s}: {w}", joint(f"window_front_{s}", keys=lambda k, f=f: [[0, 0], [1, f * k[1][1]]])) for s in ("left", "right") for w, f in (("off", -1), ("into", 3))],
	("rotors", "stopped and sagging", model(BLADES, shifted(0, -1.0, 0))),
	("rotors", "at speed", model(BLADES, shifted(0, -1.0, 0))),
	("rotors", "tail rotor's radius", model(TAIL_BLADES, stretched(1, 1.2))),
	("rotors", "tail rotor's lowest", lambda c: c.data["points"]["rotors"]["tail"]["hub"].__setitem__(1, 0.25)),
	("guesses", "not in the ledger", lambda c: check.GUESSES.pop("fins")),
	("guesses", "no note tells of", lambda c: check.GUESSES.update(nothing="a guess nobody made")),
	# the painted model's
	("painted", "above the split not red", model(["airframe"], shifted(0, 0.3, 0))),
	("painted", "below it not white", model(["airframe"], shifted(0, -0.3, 0))),
	("painted", "white between the red", model(["airframe"], shifted(0, 0.04, 0))),
	("painted", "skin a texel covers", model(["tail"], stretched(0, 1.5))),
	*[("painted", f"{n} rotor's disc: {w}", model([f"rotor_{n}_disc"], change)) for n, w, change in (("main", "its rim", stretched(0, 1.01)), ("main", "its cover", stretched(0, 0.9)), ("tail", "its rim", stretched(1, 1.05)), ("tail", "its cover", stretched(1, 0.9)))],
	*[("painted", f"{n}: its inside", unlit(n)) for n in ("door_hold_right", "door_hold_left", "door_hold_rear")],
	("painted", "registration to port: its patch", model(["registration"], stretched(0, 1.1))),
	("painted", "registration to starboard: its places", model(["registration"], lambda p, paint: p * (1, 1, -1))),
	("painted", "registration to port: off the skin", model(["registration"], shifted(0, 0, -0.01))),
	("painted", "registration to starboard: skin behind", model(["airframe"], shifted(0, -0.3, 0))),
]


def rows(group, craft):
	check.ROWS.clear()
	with contextlib.redirect_stdout(io.StringIO()):
		{**check.GROUPS, **check.PAINTED}[group](craft)
	return list(check.ROWS)


def main():
	words = sys.argv[1:]
	only = words.pop(words.index("--only") + 1).split(",") if "--only" in words else list(check.GROUPS)
	glb, points = [w for w in words if w != "--only"]
	wrong, clean = 0, {}
	for group, words, change in CASES:
		if group not in only:
			continue
		if group not in clean:
			clean[group] = rows(group, check.Craft(glb, points))
		before = [r for r in clean[group] if words in r[1]]
		kept, craft = dict(check.GUESSES), check.Craft(glb, points)
		change(craft)
		after = [r for r in rows(group, craft) if words in r[1]]
		check.GUESSES.clear()
		check.GUESSES.update(kept)
		good = len(before) == len(after) == 1 and before[0][-1] and not after[0][-1]
		wrong += not good
		print(f"{'ok  ' if good else 'FAIL'} {group}: {words}: {before[0][2] if before else float('nan'):.2f} as built, {after[0][2] if after else float('nan'):.2f} broken, of {after[0][3] if after else float('nan'):g}", flush=True)
	print(f"{wrong} of the controls are wrong")
	return 1 if wrong or not clean else 0


if __name__ == "__main__":
	sys.exit(main())
