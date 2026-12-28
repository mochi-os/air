# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The SUU-25 flare dispenser with the eight illumination flares in its four tubes, and the LUU-2 flare by itself: its case,
# its timer and its parachute. Sizes from facts.json. numpy only.
import numpy as np

import forms
from forms import FACTS, INCH, kit, value

LAYOUT = {"suu25": FACTS["layout"]["dispenser"], "luu2": FACTS["layout"]["flare"]}
KINDS = list(LAYOUT)
D, F = LAYOUT["suu25"], LAYOUT["luu2"]
LENGTH, RADIUS = value(FACTS["dispenser"]["suu25"]["length"]), value(FACTS["dispenser"]["suu25"]["diameter"]) / 2
LONG, ROUND = value(FACTS["flare"]["luu2"]["length"]), value(FACTS["flare"]["luu2"]["diameter"]) / 2
CANOPY = value(FACTS["flare"]["luu2"]["canopy"]) * 12
TUBES = {"upper_left": (-1, 1), "lower_right": (1, -1), "upper_right": (1, 1), "lower_left": (-1, -1)}      # in the order they throw


def build(kind):
	return {"suu25": pod, "luu2": flare}[kind]()


# --- the dispenser ---------------------------------------------------------------------
def pod():
	c, r = D["cover"], D["ring"]
	a = np.linspace(0, np.pi / 2, 13)
	dome = [(c["dome"] * (1 - np.cos(t)), (RADIUS + 0.02) * np.sin(t)) for t in a]
	m = forms.Store([*dome, (c["end"], RADIUS), (r["from"], RADIUS), (LENGTH, r["rim"])])
	m.part("body")
	m.revolved("body", "cover", [*dome, (c["end"] - 0.12, RADIUS + 0.02), (c["end"] - 0.04, RADIUS - 0.05), (c["end"], RADIUS - 0.05)], "olive", ends=(False, False), along=2, round_=2)
	m.revolved("body", "skin", [(s, RADIUS) for s in (c["end"], 36, 65, r["from"])], "rack", ends=(True, False), along=3, round_=2, columns=64)
	m.revolved("body", "ring", [(r["from"], RADIUS), (r["from"], RADIUS + 0.05), (r["from"] + 0.24, RADIUS + 0.05), (r["from"] + 0.3, r["rim"]), (LENGTH - 0.06, r["rim"]), (LENGTH, r["rim"] - 0.05)], "cast", ends=(False, False), smooth=False, columns=64)
	mouth(m)
	for name, side in TUBES.items():
		for k, word in enumerate(("aft", "fore")):
			node = f"flare_{word}_{name}"
			left = 7 - order(word, name)
			m.joint(node, place(name, word), None, "show", None, "flares", [[left, 0], [left + 1, 1]])
			end(m, node, side[0] * D["tubes"]["out"], side[1] * D["tubes"]["out"], D["flare"]["end"] - k * LONG)
	fittings(m)
	return m


def order(word, name):
	# When a flare is thrown, 0 the first: every tube's after one, then every fore one
	return list(TUBES).index(name) + 4 * (word == "fore")


def place(name, word):
	# A flare's middle in its tube
	side = TUBES[name]
	return (D["flare"]["end"] - LONG * (0.5 if word == "aft" else 1.5), side[0] * D["tubes"]["out"], side[1] * D["tubes"]["out"])


def mouth(m):
	# The after end inside its rim: an end plate round four tubes, whose edges stand a little over it
	r, t, columns = D["ring"], D["tubes"], 36
	at, out, wall = r["plate"], t["out"], r["wall"]
	m.disc("body", "rim", LENGTH, r["rim"] - 0.05, wall, "cast", columns=64)
	m.revolved("body", "rim.inside", [(at, wall), (LENGTH, wall)], "cast", ends=(False, False), inward=True, columns=64)
	spokes = np.unique(np.round(np.concatenate([np.linspace(0, 2 * np.pi, columns, endpoint=False), np.arctan2([-out, wall - out, -out], [-out, -out, wall - out]) % (2 * np.pi)]), 6))
	way = np.stack([np.cos(spokes), np.sin(spokes)], 1)

	def edge(d):
		# from a tube's middle out to its own quarter of the plate: the middle lines, or the rim
		reach = [out / -v for v in d if v < -1e-9]
		b = (d[0] + d[1]) * out
		reach.append(-b + np.sqrt(b * b - 2 * out * out + wall * wall))
		return min(reach)
	quarter = np.array([[out + edge(d) * v for v in d] for d in way])
	for name, (y, z) in TUBES.items():
		axis = (y * out, z * out)
		hole = way * t["outer"] + out
		rings = [np.stack([np.full(len(q), at), q[:, 0] * y, q[:, 1] * z], 1) for q in (quarter, hole)]
		m.loft("body", f"plate.{name}", rings, "cast", closed=True, inside=np.array([at - 1000, 0, 0]), smooth=False)
		m.revolved("body", f"tube.{name}.edge", [(at - 0.02, t["outer"]), (at + 0.08, t["outer"])], "cast", axis=axis, ends=(False, False), columns=columns)
		a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
		lip = [np.stack([np.full(columns, at + 0.08), axis[0] + q * np.cos(a), axis[1] + q * np.sin(a)], 1) for q in (t["outer"], t["bore"])]
		m.loft("body", f"tube.{name}.lip", lip, "cast", closed=True, inside=np.array([at - 1000, 0, 0]), smooth=False)
		m.revolved("body", f"tube.{name}.bore", [(t["fore"], t["bore"]), (60, t["bore"]), (at + 0.08, t["bore"])], "bore", axis=axis, ends=(False, False), inward=True, columns=columns)
		m.cap("body", f"tube.{name}.floor", [(t["fore"], axis[0] + t["bore"] * np.cos(b), axis[1] + t["bore"] * np.sin(b)) for b in a], "dark", (t["fore"] - 1000, 0, 0))
	face = kit.Face((at, 0, 0), (0, 1, 0), (0, 0, 1))      # looking aft, its right to starboard
	(far, turn), near = D["screws"]["rim"], D["screws"]["inner"]
	for i, about in enumerate((0, 90, 270)):
		for j, (reach, b) in enumerate(((far, about - turn), (far, about + turn), (near, about))):
			b = np.radians(b)
			m.turned("body", f"plate.screw.{i}.{j}", face, reach * np.sin(b), reach * np.cos(b), [(0.2, -0.05), (0.2, 0.08), (0.17, 0.13)], "steel", 12, smooth=False)
	for i, level in enumerate(D["links"]["levels"]):
		link(m, face, i, level)


def link(m, face, i, level):
	# What keeps two tubes' flares in: a plate bolted between the tubes, and two arms turned out over the flares' rims
	name, (wide, tall) = f"link.{i}", D["links"]["reach"]
	if i == 0:
		foot = np.array([(0.22, 1.5), (-0.22, 1.5), (-1.5, 0.22), (-1.5, -0.22), (-0.22, -1.5), (0.22, -1.5), (1.5, -0.22), (1.5, 0.22)])
		bolts = ((1.22, 0), (-1.22, 0), (0, -1.22))
	else:
		foot = np.array([(0.25, 1.35), (-0.25, 1.35), (-0.8, 0.5), (-1.9, -0.35), (-1.2, -0.95), (1.2, -0.95), (1.9, -0.35), (0.8, 0.5)])
		bolts = ((1.3, -0.42), (-1.3, -0.42))
	m.solid("body", f"{name}.foot", face.moved(0, level), foot, -0.05, 0.16, "arm", bevel=0.05)
	for k, (u, v) in enumerate(bolts):
		m.bolt("body", f"{name}.bolt.{k}", face.moved(u, level + v, 0.16), 0.2, 0.15, "bright", washer=0.24)
	pivot = level - 0.35
	for word, side in (("left", -1), ("right", 1)):
		# an arm: a web between two upstanding edges, from its knuckle out over the rim
		tip, root = np.array([side * wide, level + tall]), np.array([side * 0.16, pivot])
		way = (tip - root) / np.linalg.norm(tip - root)
		over = np.array([-way[1], way[0]])
		far = np.linalg.norm(tip - root)
		web = np.array([root - over * 0.3, root + way * far * 0.8 - over * 0.3, tip - over * 0.16, tip + over * 0.16, root + way * far * 0.8 + over * 0.3, root + over * 0.3])
		web = web if np.cross(np.append(web[1] - web[0], 0), np.append(web[2] - web[1], 0))[2] > 0 else web[::-1]
		m.solid("body", f"{name}.arm.{word}", face, web, 0.2, 0.36, "bright", bevel=0.03, foot=True)
		for k in (-1, 1):
			rib = [root + over * k * 0.3, root + way * far * 0.8 + over * k * 0.3, root + way * far * 0.8 + over * k * 0.2, root + over * k * 0.2]
			rib = np.array(rib) if np.cross(np.append(rib[1] - rib[0], 0), np.append(rib[2] - rib[1], 0))[2] > 0 else np.array(rib[::-1])
			m.solid("body", f"{name}.rib.{word}.{k}", face, rib, 0.34, 0.54, "bright", bevel=0.03)
	at = lambda u, out: face.at(u, pivot, out)
	m.tube("body", f"{name}.knuckle", [at(-0.62, 0.42), at(0.62, 0.42)], 0.2, "arm", 14)
	m.box("body", f"{name}.stand", at(0, 0.24), (0.22, 0.3, 0.14), "arm")


def end(m, node, y, z, s):
	# A flare's timer end as its tube shows it: a rim, a yellow wall inside it and a pale floor
	outer, inner = D["flare"]["rim"]
	a = np.linspace(0, 2 * np.pi, 32, endpoint=False)
	ring = lambda at, r: np.stack([np.full(32, at), y + r * np.cos(a), z + r * np.sin(a)], 1)
	name = node.replace("flare_", "flare.")
	m.loft(node, f"{name}.side", [ring(s - 1.6, outer), ring(s - 0.05, outer), ring(s, outer - 0.05)], "cream", closed=True, inside=np.array([s - 0.8, y, z]))
	m.loft(node, f"{name}.rim", [ring(s, outer - 0.05), ring(s, inner)], "cream", closed=True, inside=np.array([s - 1000, y, z]), smooth=False)
	m.loft(node, f"{name}.wall", [ring(s, inner), ring(s - D["flare"]["deep"], inner - 0.06)], "amber", closed=True, inside=np.array([s - 0.5, y, z]), inward=True)
	m.cap(node, f"{name}.dial", ring(s - D["flare"]["deep"], inner - 0.06), "dial", (s - 1000, y, z))


def fittings(m):
	# What stands on its skin: lugs, receptacles, the strengthened plate, rivets, both doors' latches and the safety switch
	crown = lambda s, out=0.0: kit.Face((s, 0, RADIUS + out), (1, 0, 0), (0, 1, 0))

	def eight(long, wide, cut):
		a, b = long / 2, wide / 2
		return np.array([(a, -b + cut), (a, b - cut), (a - cut, b), (-a + cut, b), (-a, b - cut), (-a, -b + cut), (-a + cut, -b), (a - cut, -b)])
	q = D["strengthened"]
	turn = np.radians(np.linspace(-q["round"], q["round"], 25))
	arc = lambda s, r: [(s, r * np.sin(t), r * np.cos(t)) for t in turn]
	rings = [arc(s, RADIUS + h) for s, h in ((q["from"], -0.03), (q["from"], 0.045), (q["to"], 0.045), (q["to"], -0.03))]
	m.loft("body", "strengthened", rings, "rack", inside=np.array([37, 0, 0]), smooth=False)
	for k in (0, -1):
		t = turn[k]
		side = [[(s, (RADIUS + h) * np.sin(t), (RADIUS + h) * np.cos(t)) for h in (-0.03, 0.045)] for s in (q["from"], q["to"])]
		m.loft("body", f"strengthened.edge.{k}", side, "rack", inside=np.array([37, 0, 0]), smooth=False)
	lift, base = D["lugs"]["lift"], D["lugs"]["base"]
	for i in range(2):
		s = D["lugs"]["first"] + i * value(FACTS["dispenser"]["suu25"]["lugs"])
		m.solid("body", f"base.{i}", crown(s), eight(*base, 0.75), -0.25, lift, "rack", bevel=0.05)
		m.lug("body", s, "lug", lift)
	for word in ("fore", "aft"):
		s, long, wide = D["receptacles"][word]
		m.solid("body", f"receptacle.{word}.foot", crown(s), eight(long, wide, 0.7), -0.2, 0.17, "rack", bevel=0.04)
		face = crown(s, 0.17)
		ring = kit.circle(0.86, 28), kit.circle(0.7, 28)
		m.frame("body", f"receptacle.{word}", face, *ring, -0.02, 0.24, "steel", deep=-0.1, bevel=0.04, lining="black")
		m.flat("body", f"receptacle.{word}.floor", face, kit.circle(0.72, 28), 0.02, "black")
		for k, (u, v) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1))):
			m.turned("body", f"receptacle.{word}.screw.{k}", face, u * (long / 2 - 0.42), v * (wide / 2 - 0.42), [(0.13, -0.02), (0.13, 0.03), (0.09, 0.05)], "steel", 10, smooth=False)
	for word in ("fore", "aft"):
		for i, (s, pitch) in enumerate(D["rows"][word]):
			size = 0.13 if pitch > 10 else 0.10
			for t in np.arange(-180 + pitch / 2, 180, pitch):
				m.turned("body", f"rivet.{word}.{i}.{t:g}", m.seat(s, t), 0, 0, [(size, -0.04), (size * 0.92, 0.03), (size * 0.5, 0.06)], "rack", 8)
	for port in (1, -1):
		for i, (s, t) in enumerate(D["door"]["latches"]):
			face, word = m.seat(s, port * t), f"latch.{'port' if port > 0 else 'starboard'}.{i}"
			m.turned("body", word, face, 0, 0, [(0.42, -0.04), (0.42, 0.05), (0.36, 0.08)], "steel", 20, smooth=False)
			m.box("body", f"{word}.bar", face.at(0, 0, 0.13), (0.34, 0.09, 0.07), "bright", axes=[face.at(1, 0) - face.at(0, 0), face.at(0, 1) - face.at(0, 0), face.normal], bevel=0.03)
		for i, (s, t) in enumerate(D["door"]["screws"]):
			m.turned("body", f"door.screw.{port}.{i}", m.seat(s, port * t), 0, 0, [(0.17, -0.04), (0.17, 0.03), (0.12, 0.05)], "steel", 12, smooth=False)
	switch(m)


def switch(m):
	# The safety switch's box on the starboard side, and the socket its pin goes into on the ground
	(s, t), (long, tall) = D["switch"]["at"], D["switch"]["size"]
	face = m.seat(s, -t)
	m.solid("body", "switch.foot", face, kit.rectangle(long, tall, 0.25), -0.12, 0.1, "rack", bevel=0.03)
	m.solid("body", "switch.box", face.moved(0.1, -0.15), kit.rectangle(1.75, 1.5, 0.12), 0.05, 0.55, "rack", bevel=0.12)
	m.solid("body", "switch.lip", face.moved(0, tall / 2 - 0.22), kit.rectangle(1.9, 0.3, 0.1), 0.05, 0.3, "rack", bevel=0.06)
	for k, (u, v) in enumerate(((1.1, 0.9), (-1.1, 0.9), (1.1, -0.9), (-1.1, -0.9))):
		m.turned("body", f"switch.screw.{k}", face, u, v, [(0.13, 0.05), (0.13, 0.13), (0.09, 0.16)], "steel", 10, smooth=False)
	m.solid("body", "switch.slide", face.moved(0.45, -0.1), kit.rectangle(0.42, 1.0, 0.08), 0.5, 0.66, "bright", bevel=0.05)
	m.turned("body", "switch.toggle", face.moved(0.5, -0.86, 0.1), 0, 0, [(0.12, -0.02), (0.12, 0.2), (0.08, 0.26)], "bright", 12)
	s, t = D["switch"]["socket"]
	face = m.seat(s, -t)
	m.frame("body", "socket", face, kit.circle(0.4, 24), kit.circle(0.24, 24), -0.05, 0.2, "black", deep=-0.15, bevel=0.05, lining="black")
	m.flat("body", "socket.floor", face, kit.circle(0.26, 24), 0.03, "dark")


# --- the flare -------------------------------------------------------------------------
def flare():
	# Laid as it flies out of its tube, its lit end forward; under its canopy it hangs that end down
	c, columns = F["case"], 36
	m = forms.Store([(0, ROUND), (LONG, ROUND)])
	m.part("body")
	joint, top = c["joint"], c["housing"]
	skin = [(0, ROUND - 0.06), (0.06, ROUND), (c["dark"], ROUND), (c["bright"], ROUND), (joint - 0.06, ROUND), (joint, ROUND - 0.05), (joint + 0.06, ROUND), (top, ROUND)]
	wears = ["black", "black", "foil", "foil", "foil", "foil", "foil"]
	m.revolved("body", "case", skin, lambda i, j: wears[i], ends=(False, False), columns=columns, along=7, smooth=False)
	m.disc("body", "candle.rim", 0, ROUND - 0.06, ROUND - 0.3, "black", aft=False, columns=columns)
	m.revolved("body", "candle.wall", [(0, ROUND - 0.3), (0.5, ROUND - 0.3)], "black", ends=(False, False), inward=True, columns=columns)
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	ring = lambda s, r: np.stack([np.full(columns, s), r * np.cos(a), r * np.sin(a)], 1)
	m.cap("body", "candle.face", ring(0.5, ROUND - 0.3), "ash", (1000, 0, 0))
	floor = F["bulkhead"]["at"]
	m.disc("body", "case.rim", top, ROUND, ROUND - 0.08, "foil", columns=columns)
	m.revolved("body", "case.inside", [(floor, ROUND - 0.08), (top, ROUND - 0.08)], "bore", ends=(False, False), inward=True, columns=columns)
	m.cap("body", "case.floor", ring(floor, ROUND - 0.08), "bore", (floor - 1000, 0, 0))
	# its timer: a plastic housing with the dial at its bottom, gone once the parachute is out
	m.joint("timer", (LONG, 0, 0), None, "show", None, "open", [[0, 1], [0.05, 0]])
	end(m, "timer", 0, 0, LONG)
	parachute(m, floor)
	return m


def parachute(m, floor):
	# A cross canopy, full: four arms bent down from its crown over the lines' ends, and its lines to one riser. It opens by
	# growing from the case's floor, on its joint's scale
	c = F["chute"]
	m.joint("parachute", (floor, 0, 0), None, "scale", (1, 1, 1), "open", [[0, 0.001], [0.05, 0.02], [1, 1]])
	flat, half = CANOPY / 2, CANOPY * c["arm"] / 2
	lip = CANOPY * c["inflated"] / 2
	bend = 1.4      # how far an arm turns down, solved below from its length and how wide the canopy fills
	for _ in range(30):
		bend -= (np.sin(bend) / bend - lip / flat) / ((bend * np.cos(bend) - np.sin(bend)) / bend**2)
	r = flat / bend
	drop = np.sqrt((CANOPY * c["line"]) ** 2 - lip**2)
	join = floor + F["chute"]["riser"]
	crown = join + drop + r * (1 - np.cos(bend))

	def at(along, across):
		# a place on the canopy, flat (out along an arm, over it), on the sphere it fills
		reach = np.hypot(along, across)
		t = reach / r
		way = np.array([along, across]) / max(reach, 1e-9)
		return np.array([crown - r * (1 - np.cos(t)), *(way * r * np.sin(t))])

	def sheet(name, grid):
		# its two sides a tenth of an inch apart, or they are one sheet when the build joins what meets
		for word, share, inward in (("outer", 1.0, False), ("inner", 1 - 0.1 / r, True)):
			m.loft("parachute", f"canopy.{name}.{word}", (grid - [crown - r, 0, 0]) * share + [crown - r, 0, 0], "nylon", inside=np.array([crown - r, 0, 0]), inward=inward)
	steps = np.linspace(-half, half, 9)
	sheet("middle", np.array([[at(x, y) for y in steps] for x in steps]))
	corners = []
	for i, (u, v) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
		grid = np.array([[(lambda p: np.array([p[0], p[1] * u - p[2] * v, p[1] * v + p[2] * u]))(at(x, y * (1 - 0.10 * (x - half) / (flat - half)))) for y in steps] for x in np.linspace(half, flat, 9)])
		sheet(f"arm.{i}", grid)
		corners += [grid[-1][k] for k in ((0, 2, 4, 6, 8) if i % 2 == 0 else (0, 3, 5, 8))]
	for i, p in enumerate(corners):
		m.tube("parachute", f"line.{i}", [p, (join, 0, 0)], 0.09, "nylon", 3, ends=False)
	m.tube("parachute", "riser", [(join + 0.4, 0, 0), (floor, 0, 0)], 0.3, "nylon", 8)
	m.tube("parachute", "riser.knot", [(join - 1.2, 0, 0), (join, 0, 0), (join + 1.2, 0, 0)], [0.35, 0.6, 0.35], "nylon", 10)
	return len(corners)


# --- what the game reads ---------------------------------------------------------------
ABOUT = "at its centre of gravity; stations are inches aft of its nose, a flare's its lit end"


def gravity(kind):
	return D["gravity"]["at"] if kind == "suu25" else 14.0


def points(kind, where, turned):
	if kind == "luu2":
		return {
			"length": round(LONG * INCH, 5), "diameter": round(2 * ROUND * INCH, 5), "nose": where((0, 0, 0)), "tail": where((LONG, 0, 0)),
			"gravity": [0.0, 0.0, 0.0], "mount": [0.0, 0.0, 0.0], "flame": where((0, 0, 0)), "canopy": where((F["bulkhead"]["at"], 0, 0)),
		}
	first, apart = D["lugs"]["first"], value(FACTS["dispenser"]["suu25"]["lugs"])
	top = lambda s: where((s, 0, RADIUS + D["lugs"]["lift"]))
	flares = sorted(((order(word, name), word, name) for word in ("aft", "fore") for name in TUBES))
	return {
		"length": round(LENGTH * INCH, 5), "diameter": round(2 * RADIUS * INCH, 5), "nose": where((0, 0, 0)), "tail": where((LENGTH, 0, 0)),
		"gravity": [0.0, 0.0, 0.0], "mount": top(first + apart / 2), "lugs": [top(first), top(first + apart)],
		"flares": [{"node": f"flare_{word}_{name}", "place": where(place(name, word))} for _, word, name in flares],
	}
