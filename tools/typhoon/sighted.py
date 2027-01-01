# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built cockpit as the player's fixed eye and the renderer meet it: which controls something stands in front of
# (the pilot leans to those, cockpit.json "leaned", and the pointer picks them through what hides them), how much of each
# lamp the eye sees with the seat low, middle and high, whether a mark painted on a control is larger than it, and how far
# each corner's shading in the file leans off its own face.
#
# usage: python3 -B sighted.py COCKPIT.glb COCKPIT.json
import json, struct, sys
from pathlib import Path

import numpy as np

KINDS = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
SMALL = 20000     # cm²: a part smaller than this is judged as if it were this large
SEEN = 0.6     # the share of a lamp's face in sight, at the least, at every height of the seat
STICK = {"display_change_across", "display_change_left", "display_change_right", "mode_standby", "mode_takeoff", "sensor_1", "sensor_2", "mode_landing"}     # the lamps on the pedestal that the stick, upright, stands before from one of those heights
LEAN = 50     # degrees past which a corner's shading is not its own face's: a smooth edge turns no more than 32


class File:
	def __init__(self, path):
		raw = Path(path).read_bytes()
		size = struct.unpack_from("<I", raw, 12)[0]
		self.g, self.data = json.loads(raw[20 : 20 + size]), raw[28 + size :]
		nodes = self.g["nodes"]
		self.above = {c: i for i, node in enumerate(nodes) for c in node.get("children", [])}
		self.named = {node.get("name"): i for i, node in enumerate(nodes)}

	def read(self, i):
		a = self.g["accessors"][i]
		v, wide, kind = self.g["bufferViews"][a["bufferView"]], WIDE[a["type"]], np.dtype(KINDS[a["componentType"]])
		if v.get("byteStride", 0) not in (0, wide * kind.itemsize):
			raise ValueError(f"accessor {i} is interleaved")
		return np.frombuffer(self.data, kind, a["count"] * wide, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)

	def place(self, i):
		# A node's turn and place, every joint at rest
		turn, at = np.eye(3), np.zeros(3)
		while i is not None:
			node = self.g["nodes"][i]
			x, y, z, w = node.get("rotation", (0, 0, 0, 1))
			own = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * node.get("scale", (1, 1, 1))
			turn, at = own @ turn, own @ at + node.get("translation", (0, 0, 0))
			i = self.above.get(i)
		return turn, at

	def surfaces(self):
		# Each primitive: its node, its triangles where they stand at rest, the bone or node each rides on and its corners' normals
		for i, node in enumerate(self.g["nodes"]):
			for p in self.g["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
				a = p["attributes"]
				f = self.read(p["indices"]).reshape(-1, 3).astype(int)
				v, n = self.read(a["POSITION"]).astype(float), self.read(a["NORMAL"]).astype(float)
				if "skin" in node:     # a skinned mesh stands where its bones put it, at rest as written
					bones = np.array([self.g["nodes"][j]["name"] for j in self.g["skins"][node["skin"]]["joints"]])
					rides = bones[self.read(a["JOINTS_0"])[f[:, 0], 0]]
				else:
					turn, at = self.place(i)
					v, n, rides = v @ turn.T + at, n @ turn.T, np.full(len(f), node["name"])
				yield node["name"], v[f], rides, n[f]


def leaning(path):
	# {node: cm² of faces a corner of which is shaded off them}, and {node: its whole area}
	out, own = {}, {}
	for name, t, _, n in File(path).surfaces():
		face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		area = np.linalg.norm(face, axis=1)
		off = ((n * (face / np.maximum(area, 1e-15)[:, None])[:, None]).sum(-1) < np.cos(np.radians(LEAN)) * np.linalg.norm(n, axis=-1)).any(1)
		out[name] = out.get(name, 0) + area[off].sum() / 2 * 1e4
		own[name] = own.get(name, 0) + area.sum() / 2 * 1e4
	return out, own


def shaded(path):
	out, own = leaning(path)
	shares = {name: 1000 * off / max(own[name], SMALL) for name, off in out.items()}
	worst = max(shares, key=shares.get)
	return [("share of the surface shaded off its own faces, a thousandth", 0, 1000 * sum(out.values()) / sum(own.values()), 0.25), (f"the most of one part, a thousandth ({worst}, {out[worst]:.0f} cm²)", 0, shares[worst], 1.0)]


def hidden(path, document):
	# The controls something fixed stands in front of from the player's eye, a control's own guard aside
	file, pit = File(path), document["cockpit"]
	found = list(file.surfaces())
	t, rides = np.concatenate([s[1] for s in found]), np.concatenate([s[2] for s in found])
	eye, around = np.array(pit["eye"], float), set(pit["around"])
	first, one, two = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
	since = eye - first
	turned = np.cross(since, one)
	reach = (two * turned).sum(1)
	out = set()
	for name, grip in pit["grips"].items():
		turn, at = file.place(file.named[grip.get("on", name)])
		way = turn @ np.array(grip["centre"], float) + at - eye
		far = np.linalg.norm(way)
		way /= far
		across = np.cross(way, two)
		flat = (one * across).sum(1)
		with np.errstate(divide="ignore", invalid="ignore"):
			u, w, d = (since * across).sum(1) / flat, (turned @ way) / flat, reach / flat
			met = set(rides[(np.abs(flat) > 1e-14) & (u >= 0) & (w >= 0) & (u + w <= 1) & (d > 0) & (d < far - 0.003)])
		if met - around - {name, f"{name}_guard"}:
			out.add(name)
	return out, len(pit["grips"])


def lit(path, document):
	# Of each lamp, the share of its face in sight at the seat's worst height: past everything, and past everything but the
	# stick, the throttles and the seat
	pit, seat = document["cockpit"], document["joints"]["seat_bucket"]
	file = File(path)
	found = list(file.surfaces())
	t, rides = np.concatenate([s[1] for s in found]), np.concatenate([s[2] for s in found])
	aside, middle = np.isin(rides, list(pit["around"])), np.array(pit["eye"], float)
	travel = np.array(seat["axis"], float) * max(abs(by) for _, by in seat["keys"])
	grid = [(a, b) for a in np.linspace(-0.43, 0.43, 7) for b in np.linspace(-0.43, 0.43, 7)]
	whole, still = {}, {}
	for name, lamp in pit["lamps"].items():
		at, right, up, out = (np.array(lamp[k], float) for k in ("at", "right", "up", "normal"))
		turn, place = file.place(file.named[lamp["joint"]]) if lamp["joint"] in file.named else (np.eye(3), np.zeros(3))      # a key's lamp is written in the key's own frame
		face = np.array([at + out * 0.001 + right * a * lamp["size"][0] + up * b * lamp["size"][1] for a, b in grid]) @ turn.T + place
		shares = []
		for eye in (middle - travel, middle, middle + travel):
			low, high = np.minimum(face.min(0), eye) - 0.001, np.maximum(face.max(0), eye) + 0.001
			near = ((t.max(1) >= low) & (t.min(1) <= high)).all(1)
			first, one, two, moved = t[near, 0], t[near, 1] - t[near, 0], t[near, 2] - t[near, 0], aside[near]
			since = eye - first
			turned = np.cross(since, one)
			reach, clear = (two * turned).sum(1), []
			for point in face:
				way = point - eye
				far = np.linalg.norm(way)
				way /= far
				across = np.cross(way, two)
				flat = (one * across).sum(1)
				with np.errstate(divide="ignore", invalid="ignore"):
					u, w, d = (since * across).sum(1) / flat, (turned @ way) / flat, reach / flat
					met = (np.abs(flat) > 1e-14) & (u >= 0) & (w >= 0) & (u + w <= 1) & (d > 0) & (d < far - 0.0002)
				clear.append((not met.any(), not (met & ~moved).any()))
			shares.append(np.mean(clear, 0))
		whole[name], still[name] = np.min(shares, 0)
	return whole, still


def overrun(pit):
	# Millimetres the furthest line of a mark painted on a control reaches past the part a hand works, and which control's
	marks = [(max(np.hypot(*p) for line in row["strokes"] for p in line) * row["height"] - pit["grips"][row["joint"]]["radius"], row["joint"]) for row in pit["legends"] if row.get("strokes") and row["joint"] in pit["grips"]]
	return max(marks)[0] * 1000, max(marks)[1], len(marks)


def main():
	path, document = sys.argv[1], json.loads(Path(sys.argv[2]).read_text())
	found, count = hidden(path, document)
	whole, still = lit(path, document)
	for name in sorted(still):
		if still[name] < SEEN or (whole[name] < SEEN) != (name in STICK):
			print(f"  the lamp {name}: {whole[name]:.0%} of it in sight, {still[name]:.0%} but for the stick")
	past, widest, marks = overrun(document["cockpit"])
	behind = {name for name in whole if whole[name] < SEEN <= still[name]}
	leaned = set(document["cockpit"]["leaned"])
	for name in sorted(found ^ leaned):
		print(f"  {name}: {'hidden, and not among those he leans to' if name in found else 'in sight, and among those he leans to'}")
	rows = [("controls looked for", 243, count, 0), ("controls hidden that the points file does not name, or the other way", 0, len(found ^ leaned), 0), ("lamps looked for", 26, len(still), 0), (f"the least of a lamp in sight at any height of the seat, the stick aside, a hundredth ({min(still, key=still.get)})", 100, 100 * min(still.values()), 100 * (1 - SEEN)), ("lamps the stick stands before that are not named, or the other way", 0, len(behind ^ STICK), 0), ("marks painted on controls", 7, marks, 0), (f"the most one reaches past its control, mm ({widest})", 0, max(past, 0), 0.5), *shaded(path)]
	failed = 0
	for what, expected, measured, slack in rows:
		good = abs(measured - expected) <= slack
		failed += not good
		print(f"{'ok' if good else 'FAIL':5}{what}: {measured:.4g} against {expected:.4g} (+/- {slack:g})")
	sys.exit(1 if failed else 0)


if __name__ == "__main__":
	main()
