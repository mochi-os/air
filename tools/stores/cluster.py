# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Air Force's cluster bombs: the CBU-87/B and CBU-97/B on their plain tail, and the CBU-103/B and CBU-105/B, the same two
# with the wind corrected munitions dispenser's tail kit. One dispenser, two tails, whose fins swing out on the `open` drive.
# Sizes from facts.json. numpy only.
import numpy as np

import forms
from forms import FACTS, FINS, INCH, kit, mesh, value

KINDS = list(FACTS["cluster"])
LAYOUT = {k: value(v) for k, v in FACTS["layout"]["cluster"].items()}
GUIDED = {k: value(v) for k, v in LAYOUT["guided"].items()}
PLAIN = {k: value(v) for k, v in LAYOUT["plain"].items()}


def guided(kind):
	return FACTS["cluster"][kind]["tail"] == "guided"


def build(kind):
	tail = GUIDED if guided(kind) else PLAIN
	m = forms.Store([*LAYOUT["profile"][1:], *tail["profile"]])
	dispenser(m)
	raceway(m, guided(kind))
	(corrected if guided(kind) else plain)(m)
	return m


# --- the dispenser -----------------------------------------------------------------
def dispenser(m):
	joint = LAYOUT["joint"]
	profile = np.array(LAYOUT["profile"])
	# the nose cap and the case, a ring either side of their seam
	stations = np.unique(np.concatenate([profile[1:, 0], [joint - 0.03, joint + 0.03, 4.55, 4.95, 5.25, 5.95, 6.5, 7.2, 8.0, 9.0, 10.3], np.linspace(11, 76.4, 13)]))
	stations = stations[stations > 4.5]
	case = [(4.5, 2.4), (4.5, m.radius(4.5001)), *((s, float(m.radius(s))) for s in stations)]
	m.revolved("body", "case", case, lambda i, j: "cap" if case[i + 1][0] <= joint else "olive", 72, along=1, round_=4, ends=(False, False), start=np.pi / 4)
	m.disc("body", "case.aft", 76.4, 7.8, 7.0, "olive", True, 72)
	# the proximity sensor in the nose
	ring, tube, flange = (LAYOUT["neck"][k] for k in ("ring", "tube", "flange"))
	m.revolved("body", "sensor.cap", LAYOUT["sensor"], "sensor", 40, ends=(False, False))
	a, b, r = ring
	m.revolved("body", "sensor.ring", [(a - 0.02, 2.6), (a - 0.02, r - 0.12), (a + 0.1, r), (b - 0.1, r), (b, r - 0.1), (b, 2.5)], "rim", 40, ends=(False, False))
	a, b, r = tube
	m.revolved("body", "sensor.tube", [(a - 0.05, r), (b + 0.1, r)], "neck", 40, ends=(False, False))
	a, b, r = flange
	face = kit.Face((a, 0, 0), (0, -1, 0), (0, 0, 1))      # looking forward: its right to port
	face = face if face.normal[0] < 0 else kit.Face((a, 0, 0), (0, 1, 0), (0, 0, 1))
	ears = np.array([(r * np.cos(t), r * np.sin(t)) for t in np.radians([90, 210, 330])])
	outline = kit.rounded(ears * 1.72, 1.55, 7)
	outline = outline * min(1.0, r / np.abs(np.linalg.norm(outline, axis=1)).max())
	m.plate("body", "flange", face, outline, -(b + 0.05 - a), 0.0, "neck", 0.04)
	for k, t in enumerate((90, 210, 330)):
		m.bolt("body", f"flange.bolt.{k}", face.moved(*(np.array([np.cos(np.radians(t)), np.sin(np.radians(t))]) * (r - 0.55))), 0.2, 0.16)
	screws = LAYOUT["screws"]
	for k in range(screws["count"]):
		port = (k + 0.5) * 360 / screws["count"]
		port = port if port <= 180 else port - 360
		m.bolt("body", f"screw.{k}", m.seat(screws["stations"][k % 2], port), 0.235, 0.17, turn=k * 0.7)


def raceway(m, hooded):
	spec = LAYOUT["raceway"]
	near, far = spec["starboard"]
	high = spec["high"]
	channel = lambda s: [(near, -0.12), (near + 0.03, high - 0.06), (near + 0.1, high), (near + 0.62, high), (near + 0.66, high - 0.07), (far - 0.66, high - 0.07), (far - 0.62, high), (far - 0.1, high), (far - 0.03, high - 0.06), (far, -0.12)]
	a, b = spec["plate"]
	plate = lambda s: [(a, -0.1), (a + 0.05, 0.12), (-0.9, 0.12), (0.0, 0.12), (0.9, 0.12), (b - 0.05, 0.12), (b, -0.1)]
	for name in ("forward", "aft"):
		low, end = spec[name]
		m.strip("body", f"raceway.{name}", np.linspace(low, end, 4), channel, "black")
	low, end = spec["middle"]
	m.strip("body", "strongback", np.linspace(low, end, 4), plate, "black")
	m.strip("body", "raceway.middle", np.linspace(low + 0.6, end - 0.6, 4), lambda s: [(y + 0.12, h + (0.08 if h > 0 else 0)) for y, h in channel(s)], "black")
	a, b = spec["rail"]
	m.strip("body", "rail", np.linspace(end, spec["aft"][1] - 1.0, 4), lambda s: [(a, -0.1), (a + 0.06, 0.18), (b - 0.06, 0.18), (b, -0.1)], "black")
	for k, s in enumerate(spec["clips"]):      # the clips its cables' lanyards leave by
		r = float(m.radius(s))
		for j, y in enumerate((near + 0.2, far - 0.2) if k % 2 else (far - 0.2,)):
			face = kit.Face((s, y, np.sqrt(r * r - y * y) + high + (0.1 if spec["middle"][0] < s < spec["middle"][1] else 0)), (1, 0, 0), (0, 1, 0))
			m.bolt("body", f"clip.{k}.{j}", face, 0.16, 0.1, "steel")
	first = LAYOUT["lug"]
	for s in (first, first + value(FACTS["cluster"]["cbu87"]["lugs"])):
		m.lug("body", s)
	if not hooded:
		return
	spec = LAYOUT["hood"]
	s, h, w = (np.array(spec[k]) for k in ("stations", "high", "half"))
	stations = np.unique(np.concatenate([np.linspace(s[0], s[-1], 14), s]))
	def cover(x):
		high_, half = float(np.interp(x, s, h)), float(np.interp(x, s, w))
		r = float(m.radius(min(x, 76.4)))
		drop = np.sqrt(m.radius(x) ** 2 - half**2) - np.sqrt(r * r - half**2)      # its top runs on level past the joint
		top = np.maximum(high_ - (0 if x <= 76.4 else drop), 0.12)
		return [(-half - 0.1, -0.15), (-half, top - 0.12), (-half + 0.12, top), (half - 0.12, top), (half, top - 0.12), (half + 0.1, -0.15)]
	m.strip("body", "hood", stations, cover, "black")
	at, r, high_ = spec["cap"]
	top = float(m.radius(at)) + float(np.interp(at, s, h))
	face = kit.Face((at, 0, top), (1, 0, 0), (0, 1, 0))
	m.turned("body", "connector", face, 0, 0, [(r - 0.08, -0.05), (r - 0.08, 0.3), (r, 0.32), (r, high_ - 0.06), (r - 0.07, high_)], "gold", 28, smooth=False)


# --- both tails --------------------------------------------------------------------
def slotted(m, tail, finish, columns=96):
	# The casting with a slot let in along each fin's line, its walls and floor dark: the skin's faces cut at each slot's edges
	profile = np.array(tail["profile"])
	stations = np.unique(np.concatenate([profile[:, 0], np.linspace(profile[0, 0], profile[-1, 0], 22)]))
	shell = forms.Store(m.profile)
	shell.revolved("tail", "casting", [(s, float(m.radius(s))) for s in stations], finish, columns, ends=(False, False), start=np.pi / 4, round_=4)
	skin = shell.part("tail")
	low, high = tail["slot"]["stations"]
	half = tail["half"]
	for side, up in FINS.values():
		reach = np.array([0, side, up]) * 0.5**0.5
		over = np.array([0, side, -up]) * 0.5**0.5
		mesh.cut(skin, [(low, -half), (high, -half), (high, half), (low, half)], lambda p: np.stack([p[:, 0], p @ over], 1), lambda finish, normal, middle: middle @ reach > 2)
	mesh.tidy(skin)
	part = m.part("tail")
	mesh.merge(part, skin)
	floor = tail["slot"]["floor"]
	for name, (side, up) in FINS.items():
		reach = np.array([0, side, up]) * 0.5**0.5
		over = np.array([0, side, -up]) * 0.5**0.5
		at = lambda s, r, t: np.array([s, 0, 0]) + r * reach + t * over
		middle = at((low + high) / 2, 6.0, 0)
		walls = [("side.a", [(low, floor, -half), (high, floor, -half)]), ("side.b", [(low, floor, half), (high, floor, half)]), ("fore", [(low, floor, -half), (low, floor, half)]), ("aft", [(high, floor, -half), (high, floor, half)])]
		for word, ends in walls:
			n = 12 if word.startswith("side") else 2
			foot = np.array([[ends[0][k] + (ends[1][k] - ends[0][k]) * i / (n - 1) for k in range(3)] for i in range(n)])
			top = [np.sqrt(max(float(m.radius(s)) ** 2 - t * t, 0)) + 0.02 for s, _, t in foot]
			rings = [[at(s, r, t) for s, r, t in foot], [at(s, h, t) for (s, _, t), h in zip(foot, top)]]
			m.loft("tail", f"slot.{name}.{word}", rings, "dark", inside=2 * np.mean(rings, (0, 1)) - middle, smooth=False)
		m.flatted("tail", f"slot.{name}.floor", [at(low, floor, -half), at(high, floor, -half), at(high, floor, half), at(low, floor, half)], "dark", at((low + high) / 2, floor - 5, 0))


def hinged(m, name, station, out, degrees):
	# A fin's joint about its pivot, on the `open` drive
	place, _ = m.finned(name, station, out)
	turn = np.radians(degrees)
	return m.joint(f"fin_{name}", place(0, 0), None, "rotate", m.swung(name), "open", [[0, 0], [1, turn]]), place


# --- the wind corrected munitions dispenser's kit ------------------------------------
def corrected(m):
	spec = GUIDED
	web = spec["web"]
	slotted(m, spec | {"half": (web["across"][0] + web["across"][1]) / 2}, "cast")
	last = np.array(spec["profile"])[-1]
	plate = spec["plate"]
	s0, s1 = plate["stations"]
	m.disc("tail", "end", last[0], last[1], 1.0, "cast", True, 72)
	ears = np.radians(np.arange(0, 360, 5.0))
	disc = np.stack([plate["radius"] * np.cos(ears), plate["radius"] * np.sin(ears)], 1)
	face = kit.Face((s1, 0, 0), (0, 1, 0), (0, 0, 1))      # its right to starboard, as seen from astern, looking aft
	m.solid("tail", "plate", face, disc, -(s1 - s0) - 0.02, 0.0, "gold", bevel=0.03)
	for side in (1, -1):
		m.plate("tail", f"plate.ear.{side}", face.moved(side * (plate["radius"] + 0.05), 0.0), kit.rounded(kit.rectangle(0.75, 1.0), 0.3), -(s1 - s0) - 0.02, 0.0, "gold", 0.03)
		m.bolt("tail", f"plate.ear.bolt.{side}", face.moved(side * (plate["radius"] + 0.12), 0.0), 0.1, 0.03, "screw")
	for k in range(plate["screws"]):
		a = 2 * np.pi * (k + 0.5) / plate["screws"]
		m.turned("tail", f"plate.screw.{k}", face, (plate["radius"] - 0.38) * np.cos(a), (plate["radius"] - 0.38) * np.sin(a), [(0.15, -0.01), (0.15, 0.012), (0.12, 0.02)], "screw", 10, smooth=False)
	low, high = spec["rib"]["stations"]
	for port in spec["rib"]["ports"]:
		way = 1 if port > 0 else -1
		stations = np.linspace(low, high, 14)
		rings = []
		for s in stations:
			lift = 0.07 * min(1.0, (s - low + 0.02) / 0.5, (high - s + 0.02) / 0.5)
			rings.append([m.on(s, port - 2.2 * way, -0.03), m.on(s, port - 1.4 * way, lift), m.on(s, port + 1.4 * way, 0.012), m.on(s, port + 1.5 * way, -0.03)])
		m.loft("tail", f"rib.{port}", rings, "cast", inside=np.array([82.0, 0, 0]), smooth=False)
	stub = spec["stub"]
	seat = m.seat(stub["station"], stub["port"])
	m.turned("tail", "stub", seat, 0, 0, [(stub["radius"] + 0.12, -0.05), (stub["radius"] + 0.1, 0.08), (stub["radius"], 0.1), (stub["radius"], stub["reach"] - 0.08), (stub["radius"] - 0.1, stub["reach"])], "steel", 24, smooth=False)
	m.turned("tail", "stub.pin", seat, 0.22, 0.1, [(0.17, stub["reach"] - 0.02), (0.17, stub["reach"] + 0.06), (0.13, stub["reach"] + 0.09)], "screw", 14, smooth=False)
	for k, (s, port) in enumerate(spec["holes"]):
		m.flat("tail", f"hole.{k}", m.seat(s, port), kit.circle(0.17, 14), 0.012, "dark")
	outline = np.array(web["outline"])
	bracket, pivot = spec["bracket"], spec["pivot"]
	for name in FINS:
		flank = lambda q, t: np.array([m.finned(name, 0, 0)[0](-s, r, t) for s, r in np.asarray(q, float)])
		easy = kit.rounded(outline, [0, 0.05, 0.5, 0.8, 0], 5)
		inner, outer = web["across"]
		seat_ = np.array(kit.rounded(bracket["outline"], [0.1, 0, 0, 0.15, 0.3, 0.3, 0.3, 0.3], 3))
		for side in (1, -1):
			m.prism("tail", f"web.{name}.{side}", flank(easy, side * inner), flank(easy, side * outer), "cast")
			a, b = bracket["across"]
			m.prism("tail", f"bracket.{name}.{side}", flank(seat_, side * a), flank(seat_, side * b), "bracket")
		place, over = m.finned(name, pivot["station"], pivot["out"])
		low, high, half = bracket["base"]
		base = [flank([(low, 5.42), (high, 5.42)], t) for t in (-half, half)]
		foot = [flank([(low, 4.9), (high, 4.9)], t) for t in (-half - 0.1, half + 0.1)]
		ring = lambda q: np.array([q[0][0], q[0][1], q[1][1], q[1][0]])
		m.prism("tail", f"bracket.{name}.base", ring(foot), ring(base), "bracket")
		reach = place(0, 1) - place(0, 0)
		seated = kit.Face(flank([(91.25, 5.42)], 0)[0], np.array([1.0, 0, 0]), np.cross(reach, np.array([1.0, 0, 0])))
		seated = seated if seated.normal @ reach > 0 else kit.Face(seated.middle, -seated.across, seated.up)
		m.bolt("tail", f"bracket.{name}.bolt", seated, 0.28, 0.24, "steel", 0.36)
		# the pivot: a nut on the side toward the store's own side, a slotted head on the other
		for side in (1, -1):
			at = place(0, 0, side * bracket["across"][1])
			face = kit.Face(at, np.array([1.0, 0, 0]), np.cross(side * over, np.array([1.0, 0, 0])))
			if side > 0:
				m.bolt("tail", f"pivot.{name}.nut", face, pivot["nut"], 0.36, "brass", 0.68, turn=0.35, thread=pivot["tip"] - bracket["across"][1] - 0.43)
			else:
				m.turned("tail", f"pivot.{name}.head", face, 0, 0, [(0.62, -0.02), (0.62, 0.14), (0.54, 0.2)], "bracket", 24, smooth=False)
				m.flat("tail", f"pivot.{name}.slot", face, kit.rectangle(0.98, 0.14), 0.206, "dark")
		joint, place = hinged(m, name, pivot["station"], pivot["out"], spec["swing"])
		vane(m, joint, name, place, over)


def vane(m, node, name, place, over):
	# One of the kit's fins: a thin curved blade, thickened to its root, with a tab at its tip and a pad beside its root
	spec = GUIDED["fin"]
	tip, heel, outer, (deep, shallow) = spec["tip"], spec["heel"], spec["outer"], spec["inner"]
	half, thick, level = spec["thick"] / 2, spec["thick"], 0.26      # level: how far over the fin's plane the blade's edges stand
	def section(f):
		# round the blade at a distance out from its pivot: [(outward, across)]
		inner = deep + (shallow - deep) * (f - heel) / (tip - heel)
		inner = max(inner, -np.sqrt(max(spec["sweep"] ** 2 - f * f, 0.5)))      # its corner clears the slot's end as it swings
		edge = outer - 0.12 * max(0.0, 1 - (tip - f) / 0.45) ** 2
		o = np.linspace(inner, edge, 9)
		k = (o - inner) / (edge - inner)
		mean = level - spec["camber"] * 4 * k * (1 - k)
		t = half * np.minimum(1, np.minimum(k, 1 - k) * 14 + 0.35)
		return [*zip(o, mean + t), *zip(o[::-1], (mean - t)[::-1])]
	stations = [heel, heel + 0.4, 5.5, 7.5, 9.5, 11.5, 13.0, 13.15, 13.27, 13.36, 13.44, tip]
	rings = [[place(f, o, t) for o, t in section(f)] for f in stations]
	m.loft(node, f"blade.{name}", rings, "chromate", closed=True)
	for k, other in ((0, 1), (-1, -2)):
		m.flatted(node, f"blade.{name}.end{k}", rings[k], "chromate", np.mean(rings[other], 0))
	# its root, whose near face lies level and whose far one falls away to the blade
	neck = kit.rounded(spec["neck"], [0, 0.12, 0.35, 0.15, 0.5, 0.5, 0.6, 0.5, 0.8, 0], 4)
	near = np.full(len(neck), spec["half"] - 0.06)
	near = near + (level + half + 0.02 - near) * np.clip((neck[:, 0] - 1.8) / 1.9, 0, 1)
	k = np.clip((neck[:, 0] - 1.2) / 2.5, 0, 1)
	far = -spec["half"] + (level - half + 0.02 + spec["half"]) * k * k * (3 - 2 * k)
	edge = kit.inset(neck, 0.05)
	m.prism(node, f"root.{name}", [place(f, o, t) for (f, o), t in zip(neck, far + 0.05)], [place(f, o, t) for (f, o), t in zip(neck, near - 0.05)], "chromate", ([place(f, o, t) for (f, o), t in zip(edge, far)], [place(f, o, t) for (f, o), t in zip(edge, near)]))
	low, high, inner = spec["tab"]
	tab = np.array([(low, outer + 0.03), (low + 0.75, inner), (high - 0.35, inner), (high + 0.01, inner + 0.3), (high + 0.01, outer + 0.03)])
	m.prism(node, f"tab.{name}", [place(f, o, level - half - 0.02) for f, o in tab], [place(f, o, 0.66) for f, o in kit.inset(tab, 0.06)], "chromate")
	low, high, a, b = spec["pad"]
	pad = np.array([(low, a), (high, a), (high, b), (low, b)])
	m.prism(node, f"pad.{name}", [place(f, o, 0.2) for f, o in pad], [place(f, o, 0.53) for f, o in kit.inset(pad, 0.06)], "chromate")
	# the lightening pocket in its root's aft face
	a_, b_ = np.array([-0.6, 2.2]), np.array([-0.92, -0.3])
	way = (a_ - b_) / np.linalg.norm(a_ - b_)
	normal = np.array([-way[1], way[0]])
	normal = normal if normal[0] < 0 else -normal
	middle = b_ + way * 1.35
	oval = [(middle + way * 0.72 * np.cos(q) + normal * 0.012, 0.27 * np.sin(q)) for q in np.linspace(0, 2 * np.pi, 20, endpoint=False)]
	m.cap(node, f"pocket.{name}", [place(p[0], p[1], t) for p, t in oval], "dark", place(0.5, 1.0, 0))


# --- the plain tail ------------------------------------------------------------------
def plain(m):
	spec = PLAIN
	across, cheek = spec["cheek"]["across"], spec["cheek"]
	slotted(m, spec | {"half": across[0] + 0.1}, "olive")
	last = np.array(spec["profile"])[-1]
	rim = spec["rim"]
	m.disc("tail", "rim", last[0], last[1], rim["inner"], "olive", True, 72)
	m.revolved("tail", "bore", [(rim["floor"], rim["inner"] - 0.1), (last[0], rim["inner"])], "dark", 72, inward=True, ends=(False, False))
	m.disc("tail", "floor", rim["floor"], rim["inner"], 0.02, "dark", True, 48)
	outer, inner, fore, aft = spec["spider"]["hub"]
	m.revolved("tail", "hub", [(fore, outer), (aft - 0.06, outer), (aft, outer - 0.05), (aft, inner + 0.04), (aft - 0.05, inner)], "olive", 36, ends=(True, False))
	m.revolved("tail", "hub.bore", [(fore + 0.3, inner), (aft - 0.05, inner)], "dark", 36, inward=True, ends=(False, False))
	m.disc("tail", "hub.floor", fore + 0.3, inner, 0.02, "dark", True, 36)
	spider(m)
	pivot, blade = spec["pivot"], spec["blade"]
	outline = np.array(cheek["outline"])
	for name in FINS:
		joint, place = hinged(m, name, pivot["station"], pivot["out"], spec["swing"])
		_, over = m.finned(name, pivot["station"], pivot["out"])
		flank = lambda q, t: np.array([place(pivot["station"] - s, r - pivot["out"], u) for (s, r), u in zip(q, np.broadcast_to(t, len(q)))])
		lean = lambda q: 1 - cheek["lean"] * np.clip(cheek["crease"] - q[:, 0], 0, None)
		for side in (1, -1):
			a, b = across
			creased(m, f"cheek.{name}.{side}", outline, cheek["crease"], lambda q: flank(q, side * a), lambda q, low=0.0: flank(q, side * (a + (b - a - low) * lean(q))))
			at = place(0, 0, side * (b - 0.02))
			face = kit.Face(at, np.array([1.0, 0, 0]), np.cross(side * over, np.array([1.0, 0, 0])))
			r, h = pivot["cap"], pivot["reach"]
			m.turned("tail", f"pivot.{name}.{side}", face, 0, 0, [(r + 0.12, -0.05), (r + 0.1, 0.05), (r, 0.07), (r * 0.94, h * 0.55), (r * 0.7, h * 0.85), (r * 0.35, h * 0.98), (0.02, h)], "olive", 26)
			m.turned("tail", f"cheek.{name}.{side}.pin", kit.Face(place(0.9, 1.45, side * (b - 0.01)), face.across, face.up), 0, 0, [(0.13, -0.05), (0.13, 0.03), (0.09, 0.05)], "steel", 10, smooth=False)
		base = spec["base"]
		ring = lambda s, r, t: np.array([flank([(x, y)], z)[0] for x, y, z in ((s[0], r, t[0]), (s[1], r, t[0]), (s[1], r, t[1]), (s[0], r, t[1]))])
		(a, b), clock = base["out"], -np.sign(side_of(name))      # the ear lies clockwise of the fin as seen from astern
		m.prism("tail", f"base.{name}", ring(base["stations"], a, (-across[1], across[1])), ring(base["stations"], b, (-across[1], across[1])), "olive")
		m.prism("tail", f"ear.{name}", ring(base["lug"], a, (clock * across[0], clock * base["ear"])), ring(base["lug"], b, (clock * across[0], clock * base["ear"])), "olive")
		station, off, radius = base["stud"]
		m.tube("tail", f"stud.{name}", flank([(station, a - 0.55), (station, a + 0.05)], clock * off), radius, "steel", 14)
		m.tube("tail", f"stud.{name}.washer", flank([(station, a - 0.3), (station, a - 0.2)], clock * off), radius + 0.16, "steel", 16)
		leaves(m, joint, name, place)
		boss(m, name)
	strap(m)


def side_of(name):
	# Which way a fin's own across runs round the tail as seen from astern: 1 anticlockwise, toward port at the top
	side, up = FINS[name]
	reach, over = np.array([side, up]), np.array([side, -up])      # to starboard and up, as seen from astern
	return np.sign(reach[0] * over[1] - reach[1] * over[0])


def spider(m):
	spec = PLAIN["spider"]
	low, high = spec["station"]
	turned = lambda q, a: np.array([(x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)) for x, y in q])      # clockwise
	outline = []
	for k in range(4):      # round the clock: an arm's anticlockwise side out, its end, its clockwise side in, the hollow after it
		a = np.radians(45 + 90 * k - spec["turn"])
		outline += [*turned(spec["other"][::-1], a), *turned(spec["arm"], a), *turned([(0, spec["arch"])], a + np.pi / 4)]
	radii = ([1.2, 0.5, 0.12, 0.12, 0.3, 0.5, 0.8, 2.0]) * 4
	face = kit.Face((high, 0, 0), (0, 1, 0), (0, 0, 1))      # as seen from astern
	m.plate("tail", "spider", face, kit.rounded(outline, radii, 5), low - high, 0.0, "olive", 0.07)
	for k in range(4):      # the thick block each arm ends in
		a = np.radians(45 + 90 * k - spec["turn"])
		end = turned([(-0.72, 4.15), (0.95, 4.35), (0.98, 5.0), (-0.72, 5.0)], a)
		m.solid("tail", f"spider.end.{k}", face, end, -0.05, 0.22, "olive", bevel=0.14)


def boss(m, name):
	# A block standing on the casting beside a fin, its screw looking aft
	spec = PLAIN["boss"]
	side, up = FINS[name]
	port = np.degrees(np.arctan2(-side, up)) + spec["turn"]
	low, high = spec["station"]
	foot, top, half = float(m.radius(high)) - 0.35, float(m.radius(high)) + spec["high"] - 0.35, spec["half"]
	face = kit.Face((high, 0, 0), (0, 1, 0), (0, 0, 1)).moved(turn=-port)
	outline = [(-half, foot), (half, foot), (half, top - 0.55), (half - 0.45, top), (-half + 0.45, top), (-half, top - 0.55)]
	m.solid("tail", f"boss.{name}", face, outline, low - high, 0.0, "olive", bevel=0.07)
	m.cap("tail", f"boss.{name}.fore", face.ring(outline, low - high), "olive", face.at(0, (foot + top) / 2, 5))
	middle, radius = foot + spec["screw"][0], spec["screw"][1]
	m.turned("tail", f"boss.{name}.screw", face, 0, middle, [(radius, -0.02), (radius, 0.42), (radius - 0.05, 0.47)], "olive", 20, smooth=False)
	m.flat("tail", f"boss.{name}.socket", face.moved(0, middle), kit.circle(0.17, 6), 0.476, "dark")


def creased(m, name, outline, station, near, far):
	# A plate whose far face bends along a line across it: near(outline) and far(outline, how far short) -> its faces' places
	q = np.asarray(outline, float)
	line = []
	for p, r in zip(q, np.roll(q, -1, 0)):
		line.append(p)
		if (p[0] - station) * (r[0] - station) < 0:
			line.append(p + (r - p) * (station - p[0]) / (r[0] - p[0]))
	q = np.array(line)
	on = np.isclose(q[:, 0], station)
	small = kit.inset(q, 0.05)
	small[on, 0] = station
	top = far(small)
	m.loft("tail", f"{name}.edge", [near(q), far(q, 0.05), top], "olive", closed=True, smooth=False)
	m.flatted("tail", f"{name}.near", near(q), "olive", top.mean(0))
	for word, own in (("fore", q[:, 0] < station), ("aft", q[:, 0] > station)):
		m.flatted("tail", f"{name}.{word}", top[own | on], "olive", near(q).mean(0))


def leaves(m, node, name, place):
	spec = PLAIN["blade"]
	tip, (aft, foot, bend) = spec["tip"], spec["root"]
	(high, thin), (heel, deep) = spec["outer"], spec["inner"]
	corner = [(aft + bend - bend * np.sin(a), foot + bend - bend * np.cos(a)) for a in np.linspace(0, np.pi / 2, 7)]
	line = [*corner, (aft, high - 0.25), (aft + 0.25, high), (3.5, high), (tip - 0.9, thin + 0.25), (tip - 0.25, thin - 0.05), (tip, thin - 0.7), (tip, deep + 0.6), (tip - 0.6, deep), (6.2, deep), (4.4, -1.9), (3.0, heel)]
	q = np.array(line)
	edge = kit.inset(q, 0.05)
	for k, (a, b) in enumerate(spec["across"]):
		sheet = lambda p, t: np.array([place(f, o, u) for (f, o), u in zip(p, np.broadcast_to(t, len(p)))])
		# full depth at its root, thinned to a sheet beyond it
		k_ = np.clip((q[:, 0] - 3.0) / 3.0, 0, 1)
		thinned = (b - a - 0.18) * k_ * k_ * (3 - 2 * k_)
		low, high_ = a + (thinned if k else 0 * thinned), b - (0 * thinned if k else thinned)
		m.prism(node, f"leaf.{name}.{k}", sheet(q, low + 0.03), sheet(q, high_ - 0.03), "olive", (sheet(edge, low), sheet(edge, high_)))


def strap(m):
	# The band round the folded fins' tips, gone once they swing
	spec = PLAIN["strap"]
	m.joint("strap", (np.mean(spec["stations"]), 0, 0), None, "show", None, "open", [[0, 1], [0.01, 0]])
	low, high = spec["stations"]
	pivot, blade = PLAIN["pivot"], PLAIN["blade"]
	corner = pivot["out"] + blade["outer"][1] + 0.24      # how far out the leaves' tips stand there
	places = []
	for port in np.arange(0, 360, 3.0):
		off = abs((port % 90) - 45)      # degrees from a fin's line
		r = float(m.radius((low + high) / 2)) + 0.02
		wide = np.radians(off) * corner
		raised = np.sqrt(max(corner**2 - (corner * np.sin(np.radians(off))) ** 2, 0))
		span = np.degrees(np.arccos(np.clip(r / corner, -1, 1)))      # a taut band leaves the skin on its tangent
		start = np.degrees(np.arctan2(0.55, corner))
		if off <= start:
			reach = corner / np.cos(np.radians(off)) if wide < 0.55 else raised
		elif off <= start + span:
			reach = r / np.cos(np.radians(start + span - off))
		else:
			reach = r
		places.append((port, max(reach, r)))
	rings = [[np.array([s, -(r + h) * np.sin(np.radians(p)), (r + h) * np.cos(np.radians(p))]) for p, r in places] for s, h in ((low, 0.0), (low + 0.02, spec["high"]), (high - 0.02, spec["high"]), (high, 0.0))]
	m.loft("strap", "strap", rings, "steel", closed=True, smooth=False)
	seat = m.seat((low + high) / 2, 78, 0.02)
	m.plate("strap", "clamp", seat, kit.rounded(kit.rectangle(1.0, 2.2), 0.15), 0.05, 0.42, "steel", 0.05)
	m.bolt("strap", "clamp.bolt", seat.moved(0, 0.4, 0.42), 0.24, 0.2, "steel")


# --- what the game reads ---------------------------------------------------------------
ABOUT = "on the axis at the centre of gravity; stations are inches aft of the sensor's tip"


def gravity(kind):
	# The station of its centre of gravity: so far aft of its forward lug
	return LAYOUT["lug"] + value(FACTS["cluster"][kind]["gravity"])


def points(kind, place, turned):
	facts = FACTS["cluster"][kind]
	length, diameter = value(facts["length"]), value(facts["diameter"])
	first, apart = LAYOUT["lug"], value(facts["lugs"])
	top = lambda s: place((s, 0, diameter / 2))
	return {
		"length": round(length * INCH, 5), "diameter": round(diameter * INCH, 5), "nose": place((0, 0, 0)), "tail": place((length, 0, 0)),
		"gravity": [0.0, 0.0, 0.0], "mount": top(first + apart / 2), "lugs": [top(first), top(first + apart)],
	}
