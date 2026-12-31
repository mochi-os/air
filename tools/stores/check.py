# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built store back against its cited sizes and its points file against the model. Every cited size is measured
# or exempt with the reason. Exits non-zero on a miss past its tolerance.
#
# usage: python3 -I check.py KIND MODEL.glb POINTS.json
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import forms  # noqa: E402
import dispenser as dispensers  # noqa: E402
import jammer as jammers  # noqa: E402
import launcher as launchers  # noqa: E402
import probe as probes  # noqa: E402
import rack as racks  # noqa: E402
import tank as tanks  # noqa: E402
import triple as triples  # noqa: E402
import model as verify  # noqa: E402

INCH = forms.INCH
EXEMPT = {
	"weight": "a weight, not a shape: the store catalogue takes it",
	"inertia": "the store catalogue takes it",
	"load": "what it carries inside",
	"candle": "how bright it burns: the game's light takes it",
}

# What no source or photo shows is guessed without asking (user, 2026-12-21): every text of the facts saying so (verify's
# GUESS words) is listed here with how many guesses it holds and what was guessed, or test_stores fails
GUESSES = {
	"about": (1, "none: the words that say how a guess is marked"),
	"layout.cluster.raceway.where": (1, "how high the cable channel stands and where its clips are, by eye"),
	"layout.cluster.guided.bracket.where": (1, "how wide the clevis's base plate is, by eye"),
	"finishes.black.where": (1, "the cable channel's black, by eye"),
	"finishes.sensor.where": (1, "the sensor's red brown, by eye"),
	"finishes.rim.where": (1, "the sensor's ring, by eye"),
	"finishes.neck.where": (1, "the sensor's neck, by eye"),
	"finishes.steel.where": (1, "the squib's and bolts' shade, by eye"),
	"finishes.brass.where": (1, "the nuts' shade, by eye"),
	"layout.cluster.cuts.where": (1, "the lower of the three lines the case is cut open along"),
	"layout.cluster.guided.slot.where": (1, "how deep the slots the folded fins lie in run"),
	"layout.cluster.plain.rim.where": (1, "how far in the open tail's floor lies"),
	"layout.cluster.plain.blade.where": (1, "the folded leaves' inner edge"),
	"layout.cluster.plain.slot.where": (1, "the slots the folded leaves lie in"),
	"layout.cluster.plain.swing.where": (1, "that the plain tail's leaves open square to the axis, as the guided kit's do"),
	"finishes.about": (2, "how each finish shines, and how much lighter a bare metal is than the shade it mirrors"),
	"finishes.dark.where": (1, "what lies inside"),
	"layout.rack.across.bearing.where": (1, "the pads' length along the rack and their inner edge: no photo shows them square on"),
	"layout.rack.across.where": (2, "the rack's nose in plan, its tail, its trough, its keel and the plates ahead of its braces, by eye"),
	"layout.launcher.upright.where": (1, "the twin launcher's rail channel and its notches, the bosses under its lugs and the fittings on its noses, by eye"),
	"layout.triple.rail.where": (1, "how deep the slot between the triple launcher's bars is"),
	"layout.triple.tail.where": (1, "how its rails' ends are rounded, by eye"),
	"layout.triple.spring.where": (2, "the sizes of the coils along its rails' edges, by eye, and which edge the lower one's is on"),
	"layout.triple.lug.where": (1, "the bosses its lugs stand on, by eye"),
	"layout.triple.marks.where": (1, "its box's plate, by eye"),
	"layout.jammer.gravity.where": (1, "the pod's centre of gravity, midway between its lugs"),
	"tank.tank600.weight.where": (1, "what the empty drop tank weighs, by the gallon it holds"),
	"probe.probe.weight.where": (1, "what the refuelling probe weighs: one man carries it"),
	"layout.probe.nozzle.where": (1, "how deep its nozzle's groove and windows are, and that there are two of them"),
	"layout.probe.tube.where": (1, "how deep the pockets by its aft clamp are, and that it has them to starboard too"),
	"layout.probe.plate.where": (1, "how thick its plates are"),
	"layout.probe.bolt.where": (1, "how deep the cups its through bolts sit in are"),
	"layout.probe.lid.where": (1, "its raised plate's bevels, by eye"),
	"layout.probe.foot.where": (1, "its lugs' form, by eye"),
	"layout.probe.plug.where": (1, "how long the plug in the receptacle is and how it meets the tube: out of sight"),
	"layout.probe.gravity.where": (1, "its centre of gravity, from its form"),
	"layout.tank.body.where": (1, "how its two ends are rounded, by eye"),
	"layout.tank.fin.where": (1, "how thick its fins are, by eye"),
	"layout.tank.boss.where": (1, "how far the housings at its fins' roots stand out and their bolts, by eye"),
	"layout.tank.cap.where": (1, "its filler's lid and handle, by eye"),
	"layout.tank.coupling.where": (1, "the sizes of its fuel joint, by eye"),
	"layout.tank.lug.where": (1, "its lugs, the jammer pod's"),
	"layout.tank.marks.where": (1, "that its starboard half bears no more than the photos show"),
	"layout.jammer.tube.where": (1, "the size of the steel tip on its nose, by eye"),
	"layout.jammer.box.where": (1, "the block between the fins on the pod's raked front, by eye"),
	"layout.jammer.conduit.where": (1, "its conduit ahead of the connectors, by eye"),
	"layout.jammer.lugs.where": (1, "how wide its lugs' loops are across it, by eye"),
	"layout.jammer.marks.where": (1, "which way the jammer pods' marks repeat on the side no photo shows"),
	"finishes.pod.where": (1, "the jammer pods' grey, by eye"),
	"finishes.shade.where": (1, "their darker grey, by eye"),
	"finishes.radome.where": (1, "the gloss black of their covers, by eye"),
	"finishes.rail.where": (1, "the launchers' black rail, by eye"),
	"finishes.pale.where": (1, "the launchers' light grey, by eye"),
	"finishes.unit.where": (1, "the ejector units' soiled grey, by eye"),
	"finishes.arm.where": (1, "the brace arms' phosphate, by eye"),
	"finishes.bright.where": (1, "the pads' and nuts' bare steel, by eye"),
	"finishes.thread.where": (1, "the brace screws' steel, by eye"),
	"finishes.plug.where": (1, "the connectors' cadmium, by eye"),
	"finishes.hose.where": (1, "the cables' braid, by eye"),
	"finishes.placard.where": (1, "the name strips, by eye"),
	"layout.dispenser.door.where": (1, "the flare dispenser's port side, whose door no photo shows"),
	"layout.dispenser.marks.where": (2, "the dispenser's port labels and its own number"),
	"layout.dispenser.gravity.where": (1, "the dispenser's centre of gravity"),
	"layout.flare.chute.where": (1, "the flare's canopy: how it fills, its arms, its lines' length"),
	"layout.flare.bulkhead.where": (1, "the floor inside the flare's case"),
	"layout.flare.marks.where": (1, "what the flare's case is lettered with"),
	"finishes.bore.where": (1, "the dispenser's tubes inside, by eye"),
	"finishes.cream.where": (1, "the flares' rims, by eye"),
	"finishes.amber.where": (1, "the yellow plastic round the flares' timers, by eye"),
	"finishes.dial.where": (1, "the floor inside it, by eye"),
	"finishes.foil.where": (1, "the flare's case, by eye"),
	"finishes.nylon.where": (2, "its canopy's white"),
	"finishes.ash.where": (1, "its candle's face"),
}


def row(fact, what, expected, measured, tolerance, unit="in"):
	return {"fact": fact, "what": what, "expected": float(expected), "measured": float(measured), "tolerance": tolerance, "unit": unit}


def cluster(kind, glb, points):
	facts, layout = {k: forms.value(v) for k, v in forms.FACTS["cluster"][kind].items()}, forms.FACTS["layout"]["cluster"]
	document = json.loads(Path(points).read_text())
	model, joints, p = verify.Model(glb), verify.joints(document), document["points"]
	shut, opened = (model.parts(verify.pose(joints, {"open": share})) for share in (0.0, 1.0))
	whole = np.concatenate([shut["body"], shut["tail"]]).reshape(-1, 3)
	station = lambda x: (p["nose"][0] - x) / INCH
	rows = []
	rows.append(row("length", "the sensor's tip to the tail's end", facts["length"], np.ptp(whole[:, 0]) / INCH, 0.5))
	# the case's own width, clear of what stands on its top and of its screws
	side = shut["body"].reshape(-1, 3)
	middle = side[(station(side[:, 0]) > 12) & (station(side[:, 0]) < 74)]
	rows.append(row("diameter", "across the case", facts["diameter"], np.ptp(middle[:, 2]) / INCH, 0.03))
	rows.append(row("diameter", "the axis to the case's foot, twice", facts["diameter"], -2 * middle[:, 1].min() / INCH, 0.03))
	# the lugs' eyes: what stands over the case by more than a lug's half
	crown = facts["diameter"] / 2 + 0.6 * forms.value(forms.FACTS["lug"]["height"])
	high = side[(side[:, 1] / INCH > crown) & (station(side[:, 0]) < 60)]
	order = np.sort(high[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	aft, fore = high[high[:, 0] <= split], high[high[:, 0] > split]
	centre = lambda q: (q[:, 0].min() + q[:, 0].max()) / 2 if len(q) else math.nan
	rows.append(row("lugs", "the lugs' middles apart", facts["lugs"], (centre(fore) - centre(aft)) / INCH, 0.03))
	rows.append(row("lugs", "the lugs' tops over the case", forms.value(forms.FACTS["lug"]["height"]), high[:, 1].max() / INCH - facts["diameter"] / 2, 0.03))
	rows.append(row("gravity", "the origin aft of the forward lug", facts["gravity"], centre(fore) / INCH, 0.03))
	rows.append(row("points", "the points file's nose off the sensor's tip", 0, p["nose"][0] / INCH - whole[:, 0].max() / INCH, 0.03))
	rows.append(row("points", "its mount off midway between the lugs", 0, (p["mount"][0] - (centre(fore) + centre(aft)) / 2) / INCH, 0.03))
	rows.append(row("points", "its mount off the case's top", 0, p["mount"][1] / INCH - facts["diameter"] / 2, 0.03))
	fins = sorted(n for n in shut if n.startswith("fin_"))
	tail = layout["guided" if facts["tail"] == "guided" else "plain"]
	pivot = forms.value(tail["pivot"])
	blade = forms.value(tail["fin"])["tip"] if facts["tail"] == "guided" else forms.value(tail["blade"])["tip"]
	rows.append(row("fins", "how many fins it has", 4, len(fins), 0, "fins"))
	for name in fins:
		fold, out = shut[name].reshape(-1, 3), opened[name].reshape(-1, 3)
		rows.append(row("fins", f"{name}'s tip off the axis, open", pivot["out"] + blade, np.hypot(out[:, 1], out[:, 2]).max() / INCH, 0.15))
		rows.append(row("fins", f"{name}'s reach forward, folded, aft of the tip", pivot["station"] - blade, station(fold[:, 0].max()), 0.05))
		way = np.array([1 if "right" in name else -1, 1 if "upper" in name else -1])
		at = out[:, [2, 1]].mean(0)
		rows.append(row("fins", f"{name} lies on its own quarter, degrees off", 0, math.degrees(math.acos(np.clip(at @ way / np.linalg.norm(at) / math.sqrt(2), -1, 1))), 3, "degrees"))
	return rows


def rack(kind, glb, points):
	facts, document = {k: forms.value(v) for k, v in forms.FACTS["rack"][kind].items()}, json.loads(Path(points).read_text())
	model, joints, p = verify.Model(glb), verify.joints(document), document["points"]
	body = model.parts(verify.pose(joints, {}))["body"].reshape(-1, 3) / INCH
	nose = p["nose"][0] / INCH
	station = nose - body[:, 0]
	rows = [row("length", "the nose's tip to the tail's end", facts["length"], np.ptp(body[:, 0]), 0.35)]
	# its hooks' housings are its widest and lowest, clear of the braces' arms, which the cited sizes leave out
	hooks = [float(racks.station(x)) for x in racks.D["hooks"]]
	near = lambda s, reach: np.abs(station - s) < reach
	at = near(hooks[0], 1.0)
	rows.append(row("width", "across the shoulders' housings", facts["width"], np.ptp(body[at][:, 2]), 0.15))
	boss = near(float(racks.station(racks.D["bosses"][1])), 0.5)
	rows.append(row("height", "the rail's bosses to the lower housing's foot", facts["height"], body[boss][:, 1].max() - body[at][:, 1].min(), 0.1))
	eyes = [body[near(float(racks.station(x)), 1.5) & (body[:, 1] > 0.3)] for x in racks.D["lugs"]]
	middle = lambda q: (q[:, 0].min() + q[:, 0].max()) / 2 if len(q) else math.nan
	rows.append(row("lugs", "the lugs' middles apart", facts["lugs"], middle(eyes[0]) - middle(eyes[1]), 0.1))
	rows.append(row("lugs", "the lugs' tops over the crown", forms.value(forms.FACTS["lug"]["height"]) - forms.ROOM, max(q[:, 1].max() for q in eyes), 0.03))
	low = (body[:, 1] < -facts["height"] + 0.03) & (np.abs(body[:, 2]) < 2)      # between the braces' eyes, which hang lower
	feet = [body[low & near(s, 2.6)] for s in hooks]
	rows.append(row("hooks", "the lower unit's housings apart", facts["hooks"], middle(feet[0]) - middle(feet[1]), 0.1))
	for side, seat in p["seats"].items():
		top, up = np.array(seat["top"]) / INCH, np.array(seat["up"])
		first, last = facts["stores"]
		for across in (first, (first + last) / 2, last):
			parts = model.parts(verify.pose(joints, {f"braces.{side}": across * INCH}))
			axis = top - up * across / 2
			held = []
			for name in ("outer", "inner"):
				q = parts[f"pads_{side}_{name}"].reshape(-1, 3) / INCH - axis
				q = q - np.outer(q @ np.array(seat["forward"]), seat["forward"])
				held.append(np.linalg.norm(q, axis=1).min() - across / 2)
			rows.append(row("stores", f"the {side} pads off a store {across:g} in across", 0, max(held, key=abs), 0.06))
		at_ = near(sum(hooks) / 2, 9)
		clear = (body[at_] - top) @ up
		out = np.linalg.norm(np.cross(body[at_] - top, seat["forward"]), axis=1)
		rows.append(row("stores", f"the {side} store's top under what holds it", 0.07, clear[out < 1.5].min(), 0.07))
	ends = body[:, 0]
	rows.append(row("points", "the points file's nose off the nose", 0, nose - ends.max(), 0.05))
	rows.append(row("points", "its tail off the tail's end", 0, p["tail"][0] / INCH - ends.min(), 0.05))
	return rows


def launcher(kind, glb, points):
	facts, layout = {k: forms.value(v) for k, v in forms.FACTS["launcher"][kind].items()}, forms.FACTS["layout"]["launcher"]
	document = json.loads(Path(points).read_text())
	p = document["points"]
	body = np.concatenate([v.reshape(-1, 3) for v in verify.Model(glb).parts({}).values()]) / INCH
	# into the launchers' own frame: aft of their tips, starboard, up
	q = launchers.hung(np.stack([launchers.P["middle"] - body[:, 0], body[:, 2], body[:, 1]], -1), back=True)
	rows = []
	half, notch, edges = layout["plan"]["adapter"]["half"], layout["plan"]["rail"], layout["upright"]["launcher"]
	for side, way in launchers.SIDES.items():
		one = q[q[:, 1] * way > half - 0.01]
		aft = one[(one[:, 0] > 85) & (one[:, 0] < 91.5)]
		rows.append(row("length", f"the {side} launcher, tip to tail", facts["length"], np.ptp(one[:, 0]), 0.1))
		rail = one[(one[:, 0] > notch - 0.05) & (np.abs(one[:, 1]) > half - 0.01)]
		rows.append(row("deep", f"the {side} launcher, its inner side to its rail's lips", facts["deep"], np.ptp(rail[:, 1]), 0.05))
		rows.append(row("thick", f"the {side} launcher, its under side to its upper, clear of rivets", facts["thick"], np.ptp(aft[np.abs(aft[:, 1]) > 11.5][:, 2]), 0.15))
		seat = p["seats"][side]
		top, up, forward = (np.array(seat[k]) for k in ("top", "up", "forward"))
		rows.append(row("points", f"the {side} round's place faces away from the rail, degrees off", 0, math.degrees(math.acos(np.clip(up @ [0, 0, -way], -1, 1))), 0.01, "degrees"))
		rows.append(row("points", f"the {side} round lies along the launcher, degrees nose up", layout["hang"]["pitch"], math.degrees(math.atan2(forward[1], forward[0])), 0.01, "degrees"))
		rows.append(row("points", f"the {side} round's side off the rail's lips", layout["plan"]["gap"], abs(top[2]) / INCH - np.abs(one[:, 1])[one[:, 0] > notch].max(), 0.03))
		at = launchers.hung([[launchers.P["middle"] - top[0] / INCH, top[2] / INCH, top[1] / INCH]], back=True)[0]
		rows.append(row("points", f"the {side} round's height off the rail's middle", sum(edges) / 2, at[2], 0.02))
	eyes = body[(body[:, 1] > 0.3) & (np.abs(body[:, 2]) < 1.2)]
	fore, aft = eyes[eyes[:, 0] > 0], eyes[eyes[:, 0] < 0]
	middle = lambda v: (v[:, 0].min() + v[:, 0].max()) / 2 if len(v) else math.nan
	rows.append(row("points", "midway between its lugs off the origin", 0, (middle(fore) + middle(aft)) / 2, 0.05))
	rows.append(row("points", "its lugs' middles apart", 14, middle(fore) - middle(aft), 0.1))
	near = body[(np.abs(body[:, 2]) < 1.2) & (body[:, 1] < 0.3)]
	rows.append(row("points", "nothing but its lugs above the pylon's foot", 0, near[:, 1].max(), 0.05))
	return rows


def dispenser(kind, glb, points):
	facts, layout = {k: forms.value(v) for k, v in forms.FACTS["dispenser"][kind].items() if k != "about"}, forms.FACTS["layout"]["dispenser"]
	document = json.loads(Path(points).read_text())
	model, joints, p = verify.Model(glb), verify.joints(document), document["points"]
	parts = {k: v.reshape(-1, 3) / INCH for k, v in model.parts(verify.pose(joints, {"flares": 8})).items()}
	body, nose = parts["body"], p["nose"][0] / INCH
	station, off = nose - body[:, 0], np.hypot(body[:, 1], body[:, 2])
	rows = [row("length", "the nose cover's tip to the after rim", facts["length"], np.ptp(body[:, 0]), 0.1)]
	bare = (np.abs(station - 65) < 0.6) & (off > 6.9)
	rows.append(row("diameter", "across its skin", facts["diameter"], np.ptp(body[bare][:, 2]), 0.03))
	high = body[(body[:, 1] > facts["diameter"] / 2 + 1.0) & (np.abs(body[:, 2]) < 1.5)]
	order = np.sort(high[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	middle = lambda q: (q[:, 0].min() + q[:, 0].max()) / 2 if len(q) else math.nan
	aft, fore = middle(high[high[:, 0] <= split]), middle(high[high[:, 0] > split])
	rows.append(row("lugs", "the lugs' middles apart", facts["lugs"], fore - aft, 0.05))
	rows.append(row("lugs", "the lugs' tops over the skin", forms.value(forms.FACTS["lug"]["height"]) + layout["lugs"]["lift"], high[:, 1].max() - facts["diameter"] / 2, 0.03))
	rows.append(row("points", "its mount off midway between the lugs", 0, p["mount"][0] / INCH - (fore + aft) / 2, 0.03))
	rows.append(row("points", "its mount off its lugs' seats", 0, p["mount"][1] / INCH - facts["diameter"] / 2 - layout["lugs"]["lift"], 0.03))
	# its tubes' walls ahead of what holds the flares in: what lies nearest each quarter's middle
	mouths = []
	for y, z in dispensers.TUBES.values():
		near = body[(np.hypot(body[:, 2] - y * layout["tubes"]["out"], body[:, 1] - z * layout["tubes"]["out"]) < 2.7) & (station > 30) & (station < 95)]
		mouths.append(2 * np.hypot(near[:, 2] - y * layout["tubes"]["out"], near[:, 1] - z * layout["tubes"]["out"]).min() if len(near) else math.nan)
	rows.append(row("tubes", "how many are open aft", facts["tubes"], sum(m > 5 for m in mouths), 0, "tubes"))
	size = forms.value(forms.FACTS["flare"]["luu2"]["diameter"])
	for word, wide in zip(dispensers.TUBES, mouths):
		rows.append(row("bore", f"the {word.replace('_', ' ')} tube's bore", facts["bore"], wide, 0.25))
		rows.append(row("bore", "what a flare has to spare in it", 0.3, wide - size, 0.2))
	flares = [k for k in parts if k.startswith("flare_")]
	rows.append(row("flares", "how many it holds", facts["flares"], len(flares), 0, "flares"))
	rows.append(row("flares", "how many its points file names, in the order they go", facts["flares"], len([f for f in p["flares"] if f["node"] in flares]), 0, "flares"))
	for left in range(9):
		shown = verify.pose(joints, {"flares": left})
		stays = [f["node"] for f in p["flares"] if shown[f["node"]][2] > 0.5]
		rows.append(row("flares", f"the last {left} of its list show with {left} left", 0, len(set(stays) ^ {f["node"] for f in p["flares"][8 - left :]}), 0, "wrong"))
	return rows


def flare(kind, glb, points):
	facts = {k: forms.value(v) for k, v in forms.FACTS["flare"][kind].items() if k != "about"}
	document = json.loads(Path(points).read_text())
	model, joints, p = verify.Model(glb), verify.joints(document), document["points"]
	parts = {k: v.reshape(-1, 3) / INCH for k, v in model.parts({}).items()}
	case = np.concatenate([parts["body"], parts["timer"]])
	rows = [row("length", "its lit end to its timer's", facts["length"], np.ptp(case[:, 0]), 0.05), row("diameter", "across its case", facts["diameter"], np.ptp(parts["body"][:, 2]), 0.03)]
	# its canopy laid flat: along an arm's middle from tip to tip, over the crown
	sheet = parts["parachute"][parts["parachute"][:, 0] < p["canopy"][0] / INCH - 150]
	arm = sheet[np.abs(sheet[:, 1]) < 0.2]
	arm = arm[np.argsort(arm[:, 2])]
	outer = {}
	for q in arm:
		k = round(q[2], 0)
		outer[k] = q if k not in outer or q[0] < outer[k][0] else outer[k]
	line = np.array([outer[k] for k in sorted(outer)])
	rows.append(row("canopy", "over its canopy from arm's end to arm's end", facts["canopy"] * 12, np.linalg.norm(np.diff(line, axis=0), axis=1).sum(), 2.0))
	low = sheet[:, 0].max()
	# its lines where a cut half way down them meets each one's three sides, two triangles a side
	t = model.triangles({}, include=["parachute"]) / INCH
	half = (low + p["canopy"][0] / INCH) / 2
	return rows + [row("lines", "how many lines it has", facts["lines"], len(verify.cut(t, (half, 0, 0), (1, 0, 0))) / 6, 0, "lines"),
		row("points", "the points file's flame off its lit end", 0, p["flame"][0] / INCH - case[:, 0].max(), 0.03), row("points", "its canopy reaches aft of its case", 1, float(low < case[:, 0].min()), 0, "")]


def jammer(kind, glb, points):
	facts = {k: forms.value(v) for k, v in forms.FACTS["jammer"][kind].items() if k != "about"}
	model, p = verify.Model(glb), json.loads(Path(points).read_text())["points"]
	body = np.concatenate([v.reshape(-1, 3) for v in model.parts({}).values()]) / INCH
	nose = p["nose"][0] / INCH
	rows = [row("length", "its tip to its tail", facts["length"], np.ptp(body[:, 0]), 0.1)]
	high = body[(body[:, 1] > jammers.P["lugs"]["top"] - 0.4) & (np.abs(body[:, 2]) < 1.3)]
	order = np.sort(high[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	middle = lambda q: (q[:, 0].min() + q[:, 0].max()) / 2 if len(q) else math.nan
	aft, fore = middle(high[high[:, 0] <= split]), middle(high[high[:, 0] > split])
	rows.append(row("lugs", "its lugs' middles apart", facts["lugs"], fore - aft, 0.05))
	joint = body[np.abs(nose - body[:, 0] - jammers.x(jammers.P["tube"]["cap"])) < 0.2]
	rows.append(row("shape", "across its tube where its tail cap joins", 2 * jammers.R, np.ptp(joint[:, 2]), 0.1))
	rows.append(row("points", "the points file's nose off its tip", 0, nose - body[:, 0].max(), 0.08))
	rows.append(row("points", "its tail off its end", 0, p["tail"][0] / INCH - body[:, 0].min(), 0.03))
	rows.append(row("points", "its mount off midway between the lugs", 0, p["mount"][0] / INCH - (fore + aft) / 2, 0.03))
	rows.append(row("points", "its lugs' crests over its mount", forms.value(forms.FACTS["lug"]["height"]), high[:, 1].max() - p["mount"][1] / INCH, 0.03))
	return rows


def tank(kind, glb, points):
	# Its own frame is the pylon's: it hangs with its nose a little up in it
	facts = {k: forms.value(v) for k, v in forms.FACTS["tank"][kind].items() if k != "about"}
	model, p = verify.Model(glb), json.loads(Path(points).read_text())["points"]
	corners = np.concatenate([v.reshape(-1, 3) for v in model.parts({}).values()]) / INCH
	own = lambda v: tanks.hung(np.stack([tanks.MIDDLE - v[..., 0], v[..., 2], v[..., 1]], -1), back=True)
	q, t = own(corners), own(model.triangles({}, include=["body"]) / INCH)
	out = np.hypot(q[:, 1], q[:, 2])
	rows = [row("length", "its tip to its tail along its axis", facts["length"], np.ptp(q[:, 0]), 0.15)]
	# round its middle, clear of its lugs, filler and fuel joint
	skin = (q[:, 0] > 95) & (q[:, 0] < 180) & (np.abs(q[:, 1]) > 5)
	rows.append(row("diameter", "across it at its widest", facts["diameter"], 2 * out[skin].max(), 0.05))
	rows.append(row("fins", "from a fin's tip through its axis to the other's", facts["fins"], 2 * out[q[:, 0] > 235].max(), 0.15))
	# the skin's own volume ahead of the fins: a cone from each face to a point on the axis, closed by the discs at its two ends
	reach = np.hypot(t[..., 1], t[..., 2])
	most = np.interp(t[..., 0], *np.array(tanks.SKIN).T)
	skin = (np.abs(reach - most) < 0.12).all(1) & (t[..., 0].max(1) < tanks.P["fin"]["root"][0] + 1)
	middle = np.array([120.0, 0, 0])
	s = t[skin] - middle
	last = s[..., 0].max()
	end = np.pi * np.interp(last + 120, *np.array(tanks.SKIN).T) ** 2 * last / 3
	rows.append(row("holds", "what its skin holds ahead of its fins", facts["holds"], (abs(np.einsum("ij,ij->i", s[:, 0], np.cross(s[:, 1], s[:, 2])).sum() / 6) + end) / 231, 15, "gallons"))
	high = corners[(corners[:, 1] > p["mount"][1] / INCH + 0.6) & (np.abs(corners[:, 2]) < 1.5)]
	order = np.sort(high[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	middles = [(v.min() + v.max()) / 2 if len(v) else math.nan for v in (high[high[:, 0] > split][:, 0], high[high[:, 0] <= split][:, 0])]
	rows.append(row("lugs", "its lugs' middles apart", facts["lugs"], middles[0] - middles[1], 0.05))
	rows.append(row("points", "its mount off midway between the lugs", 0, p["mount"][0] / INCH - sum(middles) / 2, 0.03))
	rows.append(row("points", "its lugs' crests over its mount", forms.value(forms.FACTS["lug"]["height"]), high[:, 1].max() - p["mount"][1] / INCH, 0.03))
	rows.append(row("points", "the points file's nose off its tip", 0, p["nose"][0] / INCH - corners[:, 0].max(), 0.08))
	rows.append(row("points", "its tail off its end", 0, p["tail"][0] / INCH - corners[:, 0].min(), 0.6))
	return rows


def probe(kind, glb, points):
	facts = {k: forms.value(v) for k, v in forms.FACTS["probe"][kind].items() if k != "about"}
	model, p = verify.Model(glb), json.loads(Path(points).read_text())["points"]
	v = np.concatenate([v.reshape(-1, 3) for v in model.parts({}).values()]) / INCH
	# aft, starboard, up, about the aircraft's own station and waterline its points file names
	q = np.stack([p["seat"][0] - v[:, 0], v[:, 2], p["seat"][1] + v[:, 1]], -1)
	tip, ahead = np.array(p["nozzle"]["tip"]) / INCH, np.array(p["nozzle"]["forward"])
	back = (tip - v) @ ahead
	out = np.linalg.norm(v - tip + back[:, None] * ahead, axis=1)
	nozzle = (back < 6.2) & (out < 3)
	rows = [row("nozzle", "across its nozzle at its widest", facts["nozzle"], 2 * out[nozzle].max(), 0.05)]
	bolts = []
	for x, y in (probes.P["foot"]["fore"]["at"], probes.P["foot"]["aft"]["at"]):
		near = np.hypot(q[:, 0] - x, np.abs(q[:, 1]) - y) < 0.7
		top = near & (q[:, 2] > q[near][:, 2].max() - 0.25)      # a bolt's own end
		bolts.append((q[top][:, 0].min() + q[top][:, 0].max()) / 2)
	rows.append(row("ahead", "its tip ahead of its fore bolts", facts["ahead"], bolts[0] - q[:, 0].min(), 0.4))
	rows.append(row("lugs", "its fore bolts to its aft ones along the jet", facts["lugs"], bolts[1] - bolts[0], 0.3))
	rows.append(row("aside", "its nozzle's middle to starboard", facts["aside"], (q[nozzle][:, 1].min() + q[nozzle][:, 1].max()) / 2, 0.4))
	# the long tube between its thicker ends, off the line through the middles of its two
	middles = [np.array([(r.min(0) + r.max(0)) / 2 for r in [q[np.abs((q - probes.ORIGIN - probes.ELBOW) @ probes.BACK - at) < 0.02]]])[0] if (np.abs((q - probes.ORIGIN - probes.ELBOW) @ probes.BACK - at) < 0.02).any() else np.full(3, math.nan) for at in probes.P["tube"]["steps"][1:3]]
	line = (middles[1] - middles[0]) / np.linalg.norm(middles[1] - middles[0])
	along = (q - middles[0]) @ line
	thin = (along > -0.03) & (along < np.linalg.norm(middles[1] - middles[0]) + 0.03)
	reach = np.linalg.norm(q[thin] - middles[0] - along[thin][:, None] * line, axis=1)
	rows.append(row("tube", "across its long tube", facts["tube"], 2 * reach[reach < 3].max(), 0.08))
	low = np.array(probes.P["plate"]["low"])
	foot = np.linalg.norm(q[:, [0, 2]] - low, axis=1) < 0.05
	rows.append(row("plates", "across its front plate's foot", facts["plates"], np.ptp(q[foot][:, 1]), 0.1))
	rows.append(row("points", "the points file's tip off its dome", 0, tip[0] - v[:, 0].max(), 0.05))
	return rows


def triple(kind, glb, points):
	facts, layout = {k: forms.value(v) for k, v in forms.FACTS["triple"][kind].items()}, forms.FACTS["layout"]["triple"]
	model, p = verify.Model(glb), json.loads(Path(points).read_text())["points"]
	body = np.concatenate([v.reshape(-1, 3) for v in model.parts({}).values()]) / INCH
	# aft of its rails' tips, starboard, up from its crown
	q = np.stack([triples.MIDDLE - body[:, 0], body[:, 2], body[:, 1]], -1)
	rows = [row(k, w, facts[k], np.ptp(q[:, i]), 0.03) for k, w, i in (("length", "its rails' tips to their tails' ends", 0), ("width", "across its connectors' housings", 1), ("height", "its lugs' tops to the lower housing", 2))]
	high = q[(q[:, 2] > 0.6) & (np.abs(q[:, 1]) < 1.5)]
	order = np.sort(high[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	middle = lambda v: (v.min() + v.max()) / 2 if len(v) else math.nan
	fore, aft = middle(high[high[:, 0] <= split][:, 0]), middle(high[high[:, 0] > split][:, 0])
	rows.append(row("lugs", "its lugs' middles apart", facts["lugs"], aft - fore, 0.03))
	rows.append(row("points", "midway between its lugs off the origin", 0, (fore + aft) / 2 - triples.MIDDLE + p["mount"][0] / INCH, 0.03))
	low, r = layout["tail"]["housing"]["low"], layout["rail"]
	# its rails cut across half way along
	section = verify.cut(model.triangles({}) / INCH, (triples.MIDDLE - 40, 0, 0), (1, 0, 0)).reshape(-1, 3)
	section = np.stack([triples.MIDDLE - section[:, 0], section[:, 2], section[:, 1]], -1)
	for side in triples.SIDES:
		seat = p["seats"][side]
		top, up, forward = (np.array(seat[k])[[0, 2, 1]] * [-1, 1, 1] for k in ("top", "up", "forward"))
		axis = top / INCH + [triples.MIDDLE, 0, 0] - triples.MOUNT[1] * up
		out, near = (q - axis) @ up, np.abs((q - axis) @ np.cross(up, [1.0, 0, 0])) < 2.5
		rows.append(row("points", f"the {side} round points forward, degrees off", 0, math.degrees(math.acos(np.clip(forward @ [-1, 0, 0], -1, 1))), 0.01, "degrees"))
		# what carries it, cut across: the frame's post or its pad, and the box or the after frame's pad, come down to its back
		for word, s in (("the forward frame", 30.0), ("the box" if side == "centre" else "the after frame", 65.0 if side == "centre" else 54.0)):
			across = verify.cut(model.triangles({}) / INCH, (triples.MIDDLE - s, 0, 0), (1, 0, 0))
			across = np.stack([triples.MIDDLE - across[..., 0], across[..., 2], across[..., 1]], -1) - axis
			rise = across @ up - r["back"]
			beside = (np.abs(across @ np.cross(up, [1.0, 0, 0])).max(1) < 4) & (rise.max(1) > 0.02) & (rise.min(1) < 1)
			rows.append(row("layout.triple.rail", f"the {side} rail's back to {word}, station {s:g}", 0, max(rise[beside].min(), 0) if beside.any() else math.nan, 0.02))
		reach = (section - axis) @ up
		bars = (np.abs((section - axis) @ np.cross(up, [1.0, 0, 0])) < 2.5) & (reach > 0) & (reach < 9)
		rows.append(row("points", f"the {side} round's axis to the bars its shoes hook on", r["face"], reach[bars].min() if bars.any() else math.nan, 0.02))
		tail = near & (q[:, 0] > 90) & (q[:, 0] < 91.5) & (out > 0)
		rows.append(row("points", f"the {side} round's axis to its connector's housing", low, out[tail].min() if tail.any() else math.nan, 0.02))
	return rows


TABLES = {"triple": triple, "cluster": cluster, "dispenser": dispenser, "flare": flare, "jammer": jammer, "launcher": launcher, "probe": probe, "rack": rack, "tank": tank}


def table(kind):
	# The table of the facts a kind is in
	return next(t for t in TABLES if kind in forms.FACTS[t])


def measure(kind, glb, points):
	return TABLES[table(kind)](kind, glb, points)


def failed(r):
	# past its tolerance, or nothing measured
	return not math.isfinite(r["measured"]) or abs(r["measured"] - r["expected"]) > r["tolerance"]


def unaccounted(facts, results):
	measured = {r["fact"] for r in results} | {"about", "tail"}
	return [k for k in facts if k not in measured and k not in EXEMPT]


def main():
	kind, glb, points = sys.argv[1:4]
	results = measure(kind, glb, points)
	failures = [r for r in results if failed(r)]
	for r in results:
		miss = r["measured"] - r["expected"]
		off = f"{miss:+.3f} in ({miss * 25.4:+.1f} mm; +-{r['tolerance']})" if r["unit"] == "in" else f"{miss:+.1f}"
		print(f"{'FAIL' if failed(r) else 'ok':5s} {r['fact']:9s} {r['what']:58s} {r['expected']:8.3f} {r['measured']:8.3f} {r['unit']}, off {off}")
	missing = unaccounted(forms.FACTS[table(kind)][kind], results)
	for name in missing:
		print(f"FAIL  {kind}.{name}: neither measured nor exempt")
	print(f"{len(results)} measurements, {len(failures)} outside tolerance, {len(missing)} unaccounted")
	sys.exit(1 if failures or missing else 0)


if __name__ == "__main__":
	main()
