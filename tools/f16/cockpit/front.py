# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands ahead of the pilot: the glare shield with the lights along its edge, the head-up display, the two colour
# displays, the case round the up-front controls, the pedestal's box and the gear's handle. The shield and the head-up
# display are the exterior's own (../pit.py), so that both views see one shape. Places: FS, BL, WL, inches, off the two
# solved cockpit photos (panels.json's note); a light's lettering is flickr7323431476's and flickr7323432014's where the
# photos show it dark. numpy only.
import numpy as np

import airframe
import pit
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES

I = kit.I
FINISHES = {"pit_hood": "shield", "pit_slot": "dark", "pit_panel": "panel", "pit_grey": "frame", "pit_wall": "wall", "pit_plate": "plate", "pit_box": "black", "pit_screen": "screen", "pit_knob": "knob", "pit_metal": "metal", "pit_lens": "lens", "pit_cushion": "cushion", "pit_pack": "pack", "pit_strap": "webbing", "pit_yellow": "yellow", "pit_orange": "orange", "pit_bottle": "bottle", "pit_white": "white", "hud": "glass"}
SKIPPED = ("hood.under", "hood.slot.under")      # closed here in more detail


class Shared(kit.Inches):
	# The exterior's cockpit parts, standing in this one: its nodes are the fixed one's, and the head-up glass has its own
	def __init__(self, model, skipped=SKIPPED, joint="fixed"):
		super().__init__(model, FINISHES)
		self.skipped, self.joint_ = skipped, joint

	def loft(self, node, name, *rest, **how):
		if not name.startswith(self.skipped):
			super().loft("pane" if name == "hud.glass" else self.joint_, name, *rest, **how)

	def cap(self, node, name, *rest, **how):
		if not name.startswith(self.skipped):
			super().cap(self.joint_, name, *rest, **how)

	def tube(self, node, name, *rest, **how):
		if not name.startswith(self.skipped):
			super().tube(self.joint_, name, *rest, **how)

	def box(self, node, name, *rest, **how):
		if not name.startswith(self.skipped):
			super().box(self.joint_, name, *rest, **how)


def quad(m, name, corners, finish, toward, node="fixed"):
	kit.wall(m, node, name, np.asarray(corners, float) * I, finish, np.asarray(toward, float) * I)


# --- the displays ------------------------------------------------------------------
# Each a case 5.8 in square whose glass is 4.2: twenty keys, five a side at 0.7 in, a rocker at each corner
APART, RISE, CASE, GLASS = 6.95, -0.72, 5.8, 4.2
ROCKERS = (("gain", -1, 1, "GAIN"), ("symbol", 1, 1, "SYM"), ("bright", -1, -1, "BRT"), ("contrast", 1, -1, "CON"))


def display(m, name, side):
	f = panels.face(panels.FACTS["main"]).moved(side * APART * I, RISE * I)
	half = CASE / 2 * I
	outer, inner = kit.star(kit.rounded([(half, -half * 0.86), (half, half * 0.86), (half * 0.86, half), (-half * 0.86, half), (-half, half * 0.86), (-half, -half * 0.86), (-half * 0.86, -half), (half * 0.86, -half)], 2), kit.rectangle(GLASS * I, GLASS * I, 1.5))
	m.frame("fixed", name, f, outer, inner, -20, 11, "bezel", 4.0, 1.4, "dark")
	m.flat("fixed", f"{name}.glass", f, kit.rectangle(GLASS * I + 0.6, GLASS * I + 0.6), 5.0, "screen")
	reach = GLASS / 2 * I
	m.screens[name] = [f.at(x * reach, y * reach, 5.0) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	top = f.moved(0, 0, 11)
	edge = (GLASS + CASE) / 4 * I + 0.8
	for row, (way, upright) in {"top": (1, False), "bottom": (-1, False), "left": (-1, True), "right": (1, True)}.items():
		for k in range(5):
			run = (k - 2) * 0.7 * I
			u, v = (way * edge, -run) if upright else (run, way * edge)
			m.key(f"{name}_{row}_{k + 1}", top, u, v, size=8.8, tall=8.8, rim=0.7, proud=2.6, travel=1.0, finish="key_grey")
			a, b = way * (reach + 1.2), way * (edge - 6.2)      # the white line from the key to the glass
			m.mark([[(a / 3, -run / 3), (b / 3, -run / 3)] if upright else [(run / 3, a / 3), (run / 3, b / 3)]], top, 3.0)
	for kind, x, y, words in ROCKERS:      # a rocker rides at each side's end: up is more, down is less
		u, v = x * edge, y * 2.33 * I
		own = f"{name}_{kind}"
		g = top.moved(u, v)
		m.frame("fixed", f"well.{own}", g, kit.rectangle(10.0, 16.0, 1.6), kit.rectangle(8.4, 14.2, 1.0), -0.5, 0.8, "black", 0.2)
		m.control(own, g.at(0, 0, 0), "rotate", g.across, [[-1, 0.13], [0, 0], [1, -0.13]], momentary=True, grip=(g.at(0, 0, 3), 7))
		m.solid(own, f"key.{own}", g, kit.rectangle(8.0, 13.8, 1.2), -3, 2.8, "key_grey", 0.8)
		m.mark([[(0, 1.6), (0, 0.9)], [(-0.45, 1.25), (0, 1.6), (0.45, 1.25)], [(0, -1.6), (0, -0.9)], [(-0.45, -1.25), (0, -1.6), (0.45, -1.25)]], g.moved(0, 0, 2.9), 3.0, own)
		m.text(words, top, x * (edge - 9.5), v + y * 6.4, 1.9)
	for u, v in ((-1, 1), (1, 1), (1, -1), (-1, -1)):
		m.screw("fixed", f"{name}.screw.{u}.{v}", top, u * (half - 4.2), v * (half - 7.0) * 1.06, 1.9, "steel", 0.5)


# --- the shield's inside, and the lights along its edge ----------------------------------
RED, AMBER, GREEN, BLUE = "red", "amber", "green", "blue"
FIRE, OIL, CONTROLS, GEAR, HATCH = ((("engine_fire", "ENG FIRE", RED), ("engine", "ENGINE", RED)), (("hydraulic", "HYD/OIL", RED), ("oil", "PRESS", RED)),
	(("flight_control", "FLCS", RED), ("backup", "DBU ON", RED)), (("landing_configuration", "TO/LDG\nCONFIG", RED), None), (("canopy", "CANOPY", RED), ("oxygen_low", "OXY LOW", RED)))
LIGHTS = {      # from inboard, each block's lenses, and whether they lie side by side along the rim or one over the other
	"left": (((("master_caution", "MASTER\nCAUTION", AMBER),), "along"), ((None, ("terrain_fail", "TF FAIL", RED)), "along"), ((("fault_acknowledge", "F-ACK", GREEN),), "along"), ((None,), "along"), ((None,), "along"), ((("identify_position", "IFF\nIDENT", GREEN),), "along")),
	"right": tuple((pair, "across") for pair in (FIRE, OIL, CONTROLS, GEAR, HATCH)),
}
PRESSED = {"master_caution_reset": "master_caution", "fault_reset": "fault_acknowledge", "identify_key": "identify_position"}      # the lights that are pressed as well


def bent(points, radii, n=5):
	# An open run of (across, up) with its corners turned on a curve: each corner's reach along its two sides, inches
	p = np.asarray(points, float)
	out = [p[0]]
	for i in range(1, len(p) - 1):
		if not radii[i - 1]:
			out.append(p[i])
			continue
		a, b = (p[k] + (p[i] - p[k]) * (1 - radii[i - 1] / np.linalg.norm(p[i] - p[k])) for k in (i - 1, i + 1))
		out.extend(a * (1 - u) ** 2 + p[i] * 2 * u * (1 - u) + b * u * u for u in np.linspace(0, 1, n))
	return np.array(out + [p[-1]])


SHIELD = panels.FACTS["shield"]
REAR, LIP = SHIELD["rear"], SHIELD["lip"]
LINING = 0.15      # how far within its skin the shield's inside stands, inches: thin enough that the switch panel's top corner shows past it, as flickr6949384472 has it
foot = lambda v: float(pit.SILL(v)) + float(np.interp(v, [112.6, REAR], SHIELD["foot"]))      # where its side ends: on the ledge, and rising clear of it over the side panel


def splay(v):
	# How far the shield's side leans out by its foot, inches: none at the rear edge, and wide enough ahead of it to clear the plates beside the displays
	s = np.array(SHIELD["splay"], float)
	i = int(np.clip(np.searchsorted(s[:, 0], v) - 1, 0, len(s) - 2))
	t = np.clip((v - s[i, 0]) / (s[i + 1, 0] - s[i, 0]), 0, 1)
	return float(s[i, 1] + (s[i + 1, 1] - s[i, 1]) * t * t * (3 - 2 * t))


def swell(v):
	# How far the shield's shoulder stands out past the exterior's own crease, inches: beside the switch panels, whose outer edges stand past that crease
	s = np.array(SHIELD["swell"], float)
	i = int(np.clip(np.searchsorted(s[:, 0], v) - 1, 0, len(s) - 2))
	t = np.clip((v - s[i, 0]) / (s[i + 1, 0] - s[i, 0]), 0, 1)
	return float(s[i, 1] + (s[i + 1, 1] - s[i, 1]) * t * t * (3 - 2 * t))


def slot(v):
	# Half the width of the opening the head-up display stands in, inches: it draws in aft of the display's knobs
	return float(np.interp(v, *np.transpose(SHIELD["slot"])))


def shelf(v):
	# Half the width of the well under that opening: the same as far as the knobs, then in to the up-front controls' case
	return float(np.interp(v, *np.transpose(SHIELD["shelf"])))


def section(v, inset=0.0, top=None):
	# The shield's half section at a station, from the slot's edge over and down to its foot; `inset` within its outside, `top` under its level top
	top = inset if top is None else top
	f = pit.FACTS["hood"]
	(eb, ew), (cb, cw) = pit.table(f["edge"]), pit.table(f["crease"])
	x = min(v, 121.0)
	e, c = np.array([eb(x), ew(x)], float), np.array([cb(x), cw(x)], float)
	e_, c_ = e + np.array([-0.4 * inset, -top]), c + np.array([-1, -0.45]) * inset      # each side drawn in by the inset, near enough
	low = foot(v) + inset * 0.5
	return bent([(slot(v), e[1] - top), e_, c_ + (swell(v), 0), (c_[0] + 0.1 + splay(v), low)], (0.5, 0.9))


def under(v, b, deep=0.5):
	# The height that stands `deep` under the skin at a station and a buttline, or under the glass aft of its foot
	glazed = v >= float(airframe.curved(pit.WHOLE["canopy"]["front"])(abs(b)))
	h = airframe.Skin("glass" if glazed else "nose").half(np.array([float(v)]))[0]
	h = h[np.isfinite(h).all(1)]
	over = h[h[:, 0].argmax():][::-1]      # from the top down to the widest place
	return float(np.interp(abs(b), over[:, 0], over[:, 1])) - deep


def rim(side):
	# The flange round the shield's opening, (its outer edge, its inner), each (BL, WL) from the slot out: a thin edge along
	# the level top, and past a step a plate down the leaning side that the lights stand on
	p, q, (b, drop), (c, low) = section(REAR), section(REAR, LIP), SHIELD["step"], SHIELD["corner"]
	top, thin = p[0, 1], SHIELD["edge"][side]
	assert abs(p[1, 0] - b) < 0.25, "the rim's step has left the bend it stands at"
	way = (p[6] - p[5]) / np.linalg.norm(p[6] - p[5])
	past = p[5] + way * 0.9
	pairs = [(p[0], (p[0, 0], top - thin)), (p[1], (p[1, 0], top - thin))]
	pairs += [(p[1] + (1e-3, 0), (p[1, 0] + 1e-3, top - drop))]
	pairs += [(p[i], np.array([p[1, 0], top - drop]) * (1 - t) + np.array([c, top - low]) * t) for i, t in zip(range(2, 6), (0.25, 0.5, 0.75, 1.0))]
	pairs += [(past, past + np.array([way[1], -way[0]]) * LIP)] + [(p[i], q[i]) for i in range(6, len(p))]
	return np.array([a for a, _ in pairs], float), np.array([b for _, b in pairs], float)


def shield(m):
	f = pit.FACTS["hood"]
	first, half = f["slot"]
	x = np.unique(np.concatenate([np.linspace(95.5, first, 5), np.linspace(first, REAR, 13)]))
	deep = lambda v: float(pit.table(f["edge"])[1](v)) - 3.4
	for side, word in SIDES:
		put = lambda rows: np.array([[(v, side * b, w) for b, w in line] for v, line in rows], float) * I
		m.loft("fixed", f"hood.{word}", put([(v, section(v)) for v in x]), "shield", inside=np.array([110, 0, 112]) * I)
		q = section(x[0])      # its nose rolled down over the ledge, and across ahead of the slot
		m.loft("fixed", f"hood.nose.{word}", put([(f["nose"], np.stack([q[:, 0] * 0.93, [min(w - 1.6, 117.6, under(f["nose"], b * 0.93)) for b, w in q]], 1)), (x[0], q)]), "shield", inside=np.array([110, 0, 112]) * I)
		m.loft("fixed", f"hood.crown.{word}", put([(v, np.array([(0, section(v)[0, 1] + 0.1), (half, section(v)[0, 1])])) for v in x[x <= first]]), "shield", inside=np.array([110, 0, 112]) * I)
		m.loft("fixed", f"hood.crown.nose.{word}", put([(f["nose"], np.array([(0, min(117.6, under(f["nose"], 0))), (half * 0.93, min(q[0, 1] - 1.6, 117.6, under(f["nose"], half * 0.93)))])), (x[0], np.array([(0, q[0, 1] + 0.1), (half, q[0, 1])]))]), "shield", inside=np.array([110, 0, 112]) * I)
		low = lambda b: float(np.interp(b, [10.4, pit.wall(f["nose"], float(pit.SILL(f["nose"]))) - 0.1], [113.45, float(pit.SILL(89.6)) + 0.15])) - 0.05
		nose = np.stack([q[:, 0] * 0.93, [min(w - 1.6, 117.6, under(f["nose"], b * 0.93)) for b, w in q]], 1)      # its open front closed down to the deck ahead of it
		nose = np.vstack([[0, min(117.6, under(f["nose"], 0))], nose])
		m.loft("fixed", f"hood.front.{word}", put([(f["nose"], nose), (f["nose"], np.array([(b, low(b)) for b, _ in nose]))]), "shield", facing=(-1, 0, 0), smooth=False)
		# the rim: a flange facing the pilot, its corners eased, then the lining a little within the skin on to the panel
		outer, inner = rim(word)
		across = (inner - outer) / np.linalg.norm(inner - outer, axis=1)[:, None] * 0.06
		eased, flat = outer + across, inner - across
		m.loft("fixed", f"hood.rim.{word}", put([(REAR, outer), (REAR + 0.07, eased), (REAR + 0.07, flat), (REAR, inner)]), "shield", facing=(1, 0, 0), smooth=False)
		m.loft("fixed", f"hood.rim.back.{word}", put([(REAR, inner), (REAR - 0.5, inner)]), "shield", inside=np.array([112, 0, 116.0]) * I, inward=True, smooth=False)
		m.loft("fixed", f"hood.lining.{word}", put([(v, section(v, LINING, 0.1)) for v in np.linspace(REAR - 0.02, 108.6, 9)]), "shield", inside=np.array([112, 0, 116.0]) * I, inward=True, smooth=False)
		gap = section(108.65, LINING, 0.1)[:8]      # what shows over the main plate, between it and the shield
		m.loft("fixed", f"hood.lining.front.{word}", np.array([[(108.65, side * b, w + 0.05) for b, w in gap], [(108.65, side * b, w - 1.6) for b, w in gap]]) * I, "dark", facing=(1, 0, 0), smooth=False)
		ends = [np.array([(v, side * p[-1, 0], p[-1, 1]) for v, p in ((v, section(v, i)) for v in np.linspace(REAR, 108.6, 9))]) for i in (0, LINING)]
		m.loft("fixed", f"hood.foot.{word}", np.array(ends) * I, "shield", facing=(0, 0, -1), smooth=False)
		over = lambda v: section(v)[0, 1]
		# the well the head-up display stands in: past its knobs a shelf draws its sides in to the case, clear of the sight of the displays beside it
		at = np.unique([*np.linspace(first, REAR, 8), *(s for s, _ in SHIELD["slot"] if first < s < REAR), 108.6])
		well = lambda v, out, down: [(v, side * (slot(v) + out), over(v) - (0.05 if out else 0)), (v, side * (slot(v) + out), over(v) - 0.8 - down), (v, side * (shelf(v) + out), over(v) - 0.8 - down), (v, side * (shelf(v) + out), deep(v) - down), (v, 0, deep(v) - down)]
		m.loft("fixed", f"hood.box.wall.{word}", np.array([well(v, 0, 0) for v in at]) * I, "dark", inside=np.array([110, 0, 130]) * I, inward=True, smooth=False)
		m.loft("fixed", f"hood.box.side.{word}", np.array([well(v, 0.08, 0.08) for v in at[at >= 108.6]]) * I, "black", inside=np.array([112, 0, 123.0]) * I, smooth=False)
		m.loft("fixed", f"hood.box.lip.{word}", np.array([well(REAR, 0, 0), well(REAR, 0.08, 0.08)]) * I, "black", facing=(1, 0, 0), smooth=False)
		quad(m, f"hood.box.end.{word}", [(first, 0, over(first) + 0.1), (first, side * slot(first), over(first)), (first, side * slot(first), deep(first)), (first, 0, deep(first))], "dark", (118, 0, 123))
		for i, v in enumerate(np.linspace(98.2, 106.6, 13)):      # the defogging slots along the slope's foot
			p = section(v)
			k = np.argmin(np.abs(p[:, 0] - (p[-1, 0] - 0.35)))
			m.box("fixed", f"hood.vent.{word}.{i}", np.array([v, side * p[k, 0], p[k, 1]]) * I, np.array([0.24, 0.05, 0.09]) * I, "dark")
		for i, (v, k) in enumerate(((109.2, 0.2), (109.8, 0.62), (112.4, 0.3), (113.0, 0.75), (116.0, 0.3), (116.6, 0.75))):      # and its fasteners
			p = section(v)[5:7]
			b, w = p[0] + (p[1] - p[0]) * k
			g = kit.Face(np.array([v, side * b, w]) * I, (1, 0, 0), np.array([0, side * (p[0] - p[1])[0], (p[0] - p[1])[1]]))
			g = g if g.normal[2] > 0 else kit.Face(g.middle, -g.across, g.up)
			m.screw("fixed", f"hood.screw.{word}.{i}", g, 0, 0, 3.0)
	pit.headup(Shared(m), pit.table(f["edge"])[1])
	# the lights: black blocks standing on the rim's slope and over its inner edge, their lenses toward the eyes; to port
	# the last two stand upright under the bend
	p, spec, grips = section(REAR), SHIELD["lights"], {}
	way = (p[6] - p[5]) / np.linalg.norm(p[6] - p[5])
	for side, word in SIDES:
		for k, ((lenses, run), (u, v, wide)) in enumerate(zip(LIGHTS[word], spec[word])):
			upright = u > 6      # a place across and up, where the rest are given down the slope and in from its edge
			b, w = (u, v) if upright else p[5] + way * u + np.array([way[1], -way[0]]) * v
			look = np.array([0.95, -side * 0.2, 0.22])
			across = np.array([0, 1.0, 0]) if upright else np.array([0, way[0], side * way[1]])
			g = kit.Face(np.array([REAR + 0.1, side * b, w]) * I, across - look * (across @ look), np.cross(look, across))
			g = g if g.normal @ look > 0 else kit.Face(g.middle, g.across, -g.up)
			g, wide, tall = g.moved(0, 0, 5), wide * I - 0.8, (wide if wide < 0.6 else spec["tall"]) * I
			m.solid("fixed", f"hood.light.{word}.{k}", g, kit.rectangle(wide, tall, 1.2), -9, 0, "black", 0.8, foot=True)
			n = len(lenses)
			size = np.array([(wide - 1.6) / n - 0.4, tall - 2.0] if run == "along" else [wide - 2.0, (tall - 1.6) / n - 0.4])
			for i, lens in enumerate(lenses):
				at = (i - (n - 1) / 2) * (size + 0.4) * ((1, 0) if run == "along" else (0, -1))
				if lens is None:
					m.solid("fixed", f"hood.light.{word}.{k}.{i}", g, kit.rectangle(*size, 0.8) + at, -0.5, 1.2, "key", 0.4)
					continue
				name, words, colour = lens
				m.lamp(name, g, *at, *size, colour, proud=1.2)
				panels.rows(m, g, "fixed", name, *at, words, (0.13 if wide > I and n == 1 else spec["letters"]) * I, 1.3, out=1.35, lamp=name, colour=colour)
				grips[name] = g.moved(*at)
	for name, lamp in PRESSED.items():
		g = grips[lamp]
		m.control(name, g.middle, "slide", g.normal, [[0, 0], [1, -1.2]], momentary=True, grip=(g.at(0, 0, 2), 8 if lamp != "master_caution" else 12))
	indicators(m)
	combiner(m)


def indicators(m):
	# The two small boxes beside the head-up glass: the angle of attack's three marks to port, refuelling's three words to starboard
	(a, b), (y0, y1), (z0, z1) = pit.FACTS["hud"]["box"]
	pitch, wide, tall = pit.FACTS["hud"]["lamps"]
	marks = {"left": (("approach_slow", RED, ()), ("approach_right", GREEN, ()), ("approach_fast", AMBER, ())), "right": (("refuel_ready", BLUE, ("RDY",)), ("refuel_latched", GREEN, ("AR", "NWS")), ("refuel_disconnect", AMBER, ("DISC",)))}
	shapes = {"approach_slow": [[(-0.8, 0.6), (0, -0.6), (0.8, 0.6)]], "approach_right": [[(0.7 * np.cos(t), 0.7 * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 17)]], "approach_fast": [[(-0.8, -0.6), (0, 0.6), (0.8, -0.6)]]}
	for side, word in SIDES:
		for i, (name, colour, words) in enumerate(marks[word]):
			g = kit.Face(np.array([b + 0.075, side * (y0 + y1) / 2, (z0 + 0.27 + z1) / 2 + pitch * (1 - i)]) * I, (0, 1, 0), (0, 0, 1))
			m.lamps[name] = {"at": g.at(0, 0, 0.1), "normal": g.normal, "right": g.across, "up": g.up, "size": [round(wide * I, 1), round(tall * I, 1)], "colour": colour, "joint": None}
			for k, text in enumerate(words):
				m.text(text, g, 0, 3.8 * ((len(words) - 1) / 2 - k), 3.4 if len(words) == 1 else 2.9, lamp=name, colour=colour, out=0.25)
			if not words:
				m.mark(shapes[name], g, 4.4, out=0.25)
				m.legends[-1] |= {"lamp": name, "colour": colour}


def bow(y, z):
	# The head-up glass's near side, millimetres: how far aft it stands at a place across and up it
	f = pit.FACTS["hud"]
	(s0, w0, _), (s1, w1, h1) = f["base"], f["top"]
	t = np.clip((np.asarray(z, float) / I - w0) / (w1 - w0), 0, 1.1)
	return (s0 + t * (s1 - s0 + 0.25 * (1 - np.square(np.asarray(y, float) / I / h1)))) * I


def combiner(m):
	f = pit.FACTS["hud"]
	(s0, w0, h0), (s1, w1, h1) = f["base"], f["top"]
	k = np.linspace(-1, 1, 11)
	low = np.array([[s0, b * (h0 - 0.35), w0] for b in k])
	high = np.array([[s1 + 0.25 * (1 - b * b), b * (h1 - 0.25), w1 + (f["crown"] - w1) * (1 - b * b)] for b in k])
	m.combiner.append(np.concatenate([low, high[::-1]]) * I)


# --- the case round the up-front controls, and the pedestal under it -----------------------
def middle(m):
	c = panels.face(panels.FACTS["controller"])
	back = c.moved(0, 0, -1.4 * I + 2)
	m.solid("fixed", "case", back, kit.rounded(np.array([(2.66, -3.15), (2.66, 1.62), (2.4, 1.92), (1.7, 2.06), (-1.7, 2.06), (-2.4, 1.92), (-2.66, 1.62), (-2.66, -3.15)]) * I, 4), -30, 28, "black", 2.0, foot=True)      # the same each side of the plate and rising over it, as flickr4133245772 and flickr6949384472 have it; how far its front stands behind the plate's is guessed
	p = panels.face(panels.FACTS["pedestal"])
	foot, crest = p.at(0, -5.45 * I) / I, p.at(0, 6.75 * I) / I
	under = back.at(0, -3.15 * I, 10) / I
	for side, word in SIDES:
		h = side * 3.42
		# the cheek from the case's corner down to the pedestal's shoulder, its edge a hand's breadth aft of the instruments, and up beside the displays to the shield (flickr51284201813)
		shoulder = p.at(0, 1.0 * I, 0.55 * I) / I
		q = np.array([(under[0], side * 2.74, under[2]), (shoulder[0], side * 3.5, shoulder[2]), (crest[0], side * 3.5, crest[2]), (110.2, side * 3.4, 117.6), (109.7, side * 3.1, 121.4), (109.8, side * 2.98, 123.0), (118.2, side * 2.8, 124.7), (119.7, side * 2.74, 125.3)])
		for tag, off, toward in (("in", -0.09, 0), ("out", 0.09, 9)):
			quad(m, f"case.cheek.{tag}.{word}", q + [0, side * off, 0], "black", (115, side * toward, 117))
		ring = np.stack([q + [0, -side * 0.09, 0], q + [0, side * 0.09, 0]])
		m.loft("fixed", f"case.cheek.edge.{word}", ring * I, "black", closed=True, smooth=False)
		quad(m, f"pedestal.side.{word}", [(crest[0], h, crest[2]), (foot[0] - 0.2, h, foot[2]), (foot[0] + 0.3, h, pit.LAYOUT["floor"]), (107.5, h, pit.LAYOUT["floor"]), (107.5, h, crest[2])], "frame", (113, side * 9, 105))
		quad(m, f"pedestal.side.in.{word}", [(crest[0], h - side * 0.01, crest[2]), (foot[0] - 0.2, h - side * 0.01, foot[2]), (foot[0] + 0.3, h - side * 0.01, pit.LAYOUT["floor"]), (107.5, h - side * 0.01, pit.LAYOUT["floor"]), (107.5, h - side * 0.01, crest[2])], "frame", (113, 0, 105))      # seen down the slit beside the plate
	quad(m, "case.back", [(110.75, -3.5, 113.0), (110.75, 3.5, 113.0), (109.75, 3.5, 121.0), (109.75, -3.5, 121.0)], "black", (125, 0, 118))
	quad(m, "pedestal.front", [(foot[0] - 0.2, -3.42, foot[2]), (foot[0] - 0.2, 3.42, foot[2]), (foot[0] + 0.3, 3.42, pit.LAYOUT["floor"]), (foot[0] + 0.3, -3.42, pit.LAYOUT["floor"])], "frame", (130, 0, 100))
	# the shelf under the controls and the label rolled on it
	m.box("fixed", "case.shelf", np.array([111.6, 0, 118.4]) * I, np.array([1.4, 3.35, 0.12]) * I, "black", bevel=1)
	m.tube("fixed", "case.label", np.array([[112.6, -1.25, 118.95], [112.6, 1.35, 118.95]]) * I, 0.42 * I, "tan", columns=18)
	for k, y in enumerate((-1.45, 1.55)):
		m.box("fixed", f"case.label.lug.{k}", np.array([112.3, y, 118.8]) * I, np.array([0.5, 0.12, 0.42]) * I, "metal", bevel=1)
	# the handle that lets the pedals run fore and aft
	g = p.moved(-2.45 * I, -5.3 * I)
	node = m.control("pedal_release", g.at(0, 0, 0), "slide", g.normal, [[0, 0], [1, 22]], positions=2, rest=0, grip=(g.at(0, 0, 14), 14))
	m.solid(node, "pedal.release", g, kit.rounded([(17, -9), (17, 7), (11, 11), (-15, 11), (-17, -9)], 4), -2, 16, "plate", 2.0, foot=True)
	m.tube(node, "pedal.release.stem", [g.at(0, 0, -30), g.at(0, 0, 0)], 4, "metal", columns=12)
	m.text("PEDAL ADJ", g, 0, 0, 2.6, node, out=16.2)


# --- the gear's handle --------------------------------------------------------------------
def gear(m):
	# A clear wheel with a red light in it, on a pale arm out of a slot in the panel's inboard edge; down as the model stands
	f = panels.face(panels.FACTS["gear"]).moved(3.0 * I, 0.1 * I)
	m.flat("fixed", "gear.slot", f, kit.rectangle(0.5 * I, 3.6 * I, 3), 0.15 * I, "dark")
	pivot = f.at(0, 0, -4.6 * I)
	low, high = -0.225, 0.225
	reach = lambda a, r: pivot + (f.normal * np.cos(a) + f.up * np.sin(a)) * r * I
	node = m.control("gear", pivot, "rotate", -f.across, [[0, 0], [1, high - low]], positions=2, rest=0, grip=(reach(low, 7.4), 22))
	m.loft(node, "gear.arm", np.array([[reach(low, r) + f.across * x * I + (reach(low + np.pi / 2, 1) - pivot) * y for x, y in ((w, 0.2), (0.6 * w, 0.32), (-0.6 * w, 0.32), (-w, 0.2), (-w, -0.2), (-0.6 * w, -0.32), (0.6 * w, -0.32), (w, -0.2))] for r, w in ((1.0, 0.16), (5.4, 0.18), (6.3, 0.3), (7.4, 0.34))]), "plate", closed=True, smooth=False)
	wheel = kit.Face(reach(low, 7.5), reach(low, 1) - pivot, reach(low + np.pi / 2, 1) - pivot)
	ring = [(0.8, -0.46), (0.93, -0.3), (0.96, 0), (0.93, 0.3), (0.8, 0.46), (0.42, 0.5)]
	m.loft(node, "gear.wheel", np.array([wheel.ring(kit.circle(r * I, 36), o * I) for r, o in ring]), "clear", closed=True, smooth=True)
	for s in (1, -1):
		m.cap(node, f"gear.wheel.{s}", wheel.ring(kit.circle((0.42 if s > 0 else 0.8) * I, 36), (0.5 if s > 0 else -0.46) * I), "clear", wheel.middle)
	face = kit.Face(reach(low, 7.5 + 0.93), f.across, reach(low + np.pi / 2, 1) - pivot)
	m.lamp("gear_handle", face, 0, 0, 0.5 * I, 0.62 * I, "red", node=node, proud=1.4)
	# the button that frees the downlock is the panel's own


def lamps(m):
	# The two small lights hung from the shield under its corners, their ends toward the pilot
	for side, word in SIDES:
		c = np.array(SHIELD["lamps"][word], float) * I
		way = np.array([0.94, -0.1 * side, -0.32]) / np.linalg.norm([0.94, 0.1, 0.32])
		m.tube("fixed", f"utility.light.{word}", [c - way * r for r in (26, 24, 14, 13, 2, 0)], [5.5, 7.0, 7.0, 8.0, 8.0, 6.8], "black", columns=20)
		m.tube("fixed", f"utility.lens.{word}", [c - way * 1, c + way * 0.6], 5.6, "lens", columns=20)
		at = c - way * 18
		m.tube("fixed", f"utility.stem.{word}", [at, at * [1, 1, 0] + [0, 0, (float(np.interp(abs(at[1]) / I, *section(at[0] / I, 0.0).T)) - 0.05) * I]], 2.6, "black", columns=10)


def build(m):
	shield(m)
	display(m, "display_left", -1)
	display(m, "display_right", 1)
	middle(m)
	gear(m)
	lamps(m)
