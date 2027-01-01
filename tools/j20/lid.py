# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The inside of the canopy's lid: the channel under its frame with its ribs and the ends of its fasteners, the seal, the
# riveted band inside the opening and what is fixed to it, the arch and the two cords under the glass. The outside views have
# it as `cockpit_canopy` on the lid, the pilot's own as part of the cockpit's file. Places from facts.json canopy, metres:
# aft of the nose, up, out. numpy only.
import functools
import math

import numpy as np

import airframe as shape
import mesh
from mesh import Part
from seat import AFT, OUT, UP, smooth
from shapes import Maker

C = shape.FACTS["canopy"]
CLOSED = ("lid.channel", "lid.seal", "lid.rib", "lid.tongue", "lid.pin", "lid.pipe", "lid.feed", "lid.hexagon", "lid.lead", "lid.front")      # what shows only while the lid stands open
COVERED = (*CLOSED, "tub.ledge", "tub.lug", "tub.catch")      # and what it shuts down on: their shade is that pose's
RUNS = (34, 60, 34)      # sections along the front edge's half, a side and the aft edge's half


def resampled(line, corners):
	# A half line, apex to apex, at the sections: evenly along each of the three runs its corners part it into
	line, out = np.asarray(line, float), []
	ends = [0, *corners, len(line) - 1]
	for k, count in enumerate(RUNS):
		run = line[ends[k] : ends[k + 1] + 1]
		far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(run, axis=0), axis=1))])
		at = np.linspace(0, far[-1], count + 1)[: None if k == 2 else -1]
		out.append(np.stack([np.interp(at, far, run[:, i]) for i in range(3)], -1))
	return np.vstack(out)


def corners(line, front, back):
	return [int(np.abs(line[:, 0] - s).argmin()) for s in (front, back)]


@functools.lru_cache(maxsize=1)
def lines():
	# The lid's four edges, starboard, section by section from its front to its back (aft, up, out): the frame's foot on the
	# skin, the seal, the opening's own edge and the glass's
	import parts
	out = {}
	for name, front, back in (("frame", 3.3, 5.353), ("seal", 3.31, 5.44), ("opening", 3.285, 5.402), ("glass", 3.3, 5.3)):
		line = parts.foot() if name == "frame" else parts.rim(name)[:, [0, 2, 1]]
		out[name] = resampled(line, corners(line, front, back))
	for name in ("seal", "opening"):      # their corners are round
		p = out[name]
		for _ in range(6):
			p[1:-1] = p[1:-1] * 0.5 + (p[:-2] + p[2:]) * 0.25
	# the band inside the opening stands upright; a shelf goes on from its top to the glass
	into = (out["seal"] - out["frame"]) * [1, 0, 1]
	into /= np.linalg.norm(into, axis=1)[:, None]
	beyond = ((out["opening"] - out["glass"]) * into).sum(1)
	out["band"] = out["opening"] * [1, 0, 1] - into * np.minimum(beyond, 0.004)[:, None] + (out["glass"] - [0, 0.006, 0]) * [0, 1, 0]
	out["band"][:, 1] = np.minimum(out["band"][:, 1], framed(out["band"][:, 0], out["band"][:, 2]) - 0.004)
	return out


def glass(s, out):
	# The glass's height over a place
	import parts
	g = parts.rim("glass")
	s, out = np.asarray(s, float), np.abs(np.asarray(out, float))
	top, low, wide = shape.curved(C["crown"])(s), np.interp(s, g[:, 0], g[:, 2]), np.maximum(np.interp(s, g[:, 0], g[:, 1]), 1e-6)
	return top - (top - low) * np.minimum(out / wide, 1) ** C["arch"]


@functools.lru_cache(maxsize=1)
def outside():
	# The faces of the canopy's outside, starboard, cut into triangles as the canopy is, across the shorter corners
	import parts
	r, _ = parts.lidded()
	a, b, c, d = (q.reshape(-1, 3) for q in (r[:-1, :-1], r[1:, :-1], r[1:, 1:], r[:-1, 1:]))
	short = (np.linalg.norm(a - c, axis=1) <= np.linalg.norm(b - d, axis=1))[:, None, None]
	pair = lambda u, v: np.where(short, np.stack(u, 1), np.stack(v, 1))
	t = np.concatenate([pair((a, b, c), (a, b, d)), pair((a, c, d), (b, c, d))])
	level = lambda q, w: q[:, 0] * w[:, 2] - q[:, 2] * w[:, 0]
	size = level(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	return t[np.abs(size) > 1e-12], size[np.abs(size) > 1e-12]


def framed(s, out):
	# How high the outside of the frame, or of the glass past it, stands over places: on its faces, whose rings draw in fast toward
	# the canopy's ends, so that a line straight along the jet between two rings runs over them
	import parts
	rings, _ = parts.lidded()
	at = rings[:, 0, 0]
	s, out = np.asarray(s, float), np.abs(np.asarray(out, float))
	k = np.clip(np.searchsorted(at, s) - 1, 0, len(at) - 2)
	t = np.clip((s - at[k]) / (at[k + 1] - at[k]), 0, 1)
	up = lambda i, z: np.interp(z, rings[i, ::-1, 2], rings[i, ::-1, 1])
	past = np.array([up(i, z) * (1 - u) + up(i + 1, z) * u for i, z, u in zip(k, out, t)])      # beside the canopy: its foot's own height
	(a, b, c), size = outside()[0].transpose(1, 0, 2), outside()[1]
	x, z = s[:, None] - a[:, 0], out[:, None] - a[:, 2]
	u = (x * (c - a)[:, 2] - z * (c - a)[:, 0]) / size
	v = (z * (b - a)[:, 0] - x * (b - a)[:, 2]) / size
	on = (u > -1e-6) & (v > -1e-6) & (u + v < 1 + 1e-6)
	high = np.where(on, a[:, 1] + u * (b - a)[:, 1] + v * (c - a)[:, 1], -np.inf).max(1)
	return np.where(on.any(1), high, past)


def side(name, s):
	# An edge at a station along the lid's side
	p = lines()[name][RUNS[0] - 1 : RUNS[0] + RUNS[1] + 2]
	return np.array([np.interp(s, p[:, 0], p[:, i]) for i in range(3)])


def wall(s, share, off=0.0):
	# A place on the band inside the opening, from its lower edge (0) to its top (1), off it toward the pilot
	low, high = side("opening", s), side("band", s)
	d = (high - low) / np.linalg.norm(high - low)
	return low + (high - low) * share + np.array([0, d[2], -d[1]]) * off


def sections():
	# The rings of the lining, from the frame's foot in to the glass's edge, and the way in at each
	l = lines()
	f, s, o, b, g = (l[k] for k in ("frame", "seal", "opening", "band", "glass"))
	into = (s - f) * [1, 0, 1]
	reach = np.linalg.norm(into, axis=1)
	into /= reach[:, None]
	skin = lambda by: framed(f[:, 0] + into[:, 0] * by, f[:, 2] + into[:, 2] * by)      # the frame's face over a place that far in
	roof = lambda by, deep: np.minimum(skin(by) - 0.010, f[:, 1] + deep)
	at = lambda by, up: np.stack([f[:, 0] + into[:, 0] * by, up, f[:, 2] + into[:, 2] * by], -1)
	deep, tall = C["lining"]["deep"], np.maximum(s[:, 1], f[:, 1])
	near = 0.018 - 0.011 * np.clip((f[:, 1] - s[:, 1]) / 0.08, 0, 1)      # the seal's wall ahead of its ridge: closer where it stands deep, at the front, for the pipe
	broad = np.minimum(0.036, reach - near - 0.024)
	wide = lambda p, by: np.stack([p[:, 0] + into[:, 0] * by, p[:, 1], p[:, 2] + into[:, 2] * by], -1)
	rows = [
		at(0.003, f[:, 1] - 0.001), at(0.012, f[:, 1] - 0.001), at(0.0135, np.minimum(skin(0.0135) - 0.006, f[:, 1] + 0.012)), at(broad, roof(broad, deep)),
		at(reach - near - 0.012, np.minimum(skin(reach - near - 0.012) - 0.010, tall + deep)), at(reach - near, np.minimum(skin(reach - near) - 0.010, tall + deep - 0.006)),
		wide(s, 0.003 - near), wide(s, 0.010) + UP * 0.001, o, o + (b - o) * 0.06, b, wide(g, 0.004),      # a little past the glass's edge, so that no eye finds the frame's back between them
	]
	rows[-1][:, 1] = framed(rows[-1][:, 0], rows[-1][:, 2]) - 0.003      # close under the glass
	return np.stack(rows, 1), into


def under(line):
	# The seal over each point of the opening's edge in the skin, front to back, and the way in there
	l, (_, into) = lines(), sections()
	arc = lambda p: np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	at, far = arc(line), arc(l["frame"])
	take = lambda v: np.stack([np.interp(at / at[-1], far / far[-1], v[:, i]) for i in range(3)], -1)
	return take(l["seal"]), take(into)


def mirrored(p):
	return np.vstack([p, p[-2:0:-1] * [1, 1, -1]])


def lining(part):
	# The frame's underside and the inside of the opening, one sheet all the way round: the frame's lip, the dark channel, the
	# seal's land, the band and its shelf out to the glass
	rows, _ = sections()
	name = Maker(part)
	whole = np.stack([mirrored(rows[:, k]) for k in range(rows.shape[1])])
	mesh.loft(part, name.name("lid.channel"), name.place(whole[:9]), "black", round_=12, closed=True, facing=[0, 0, -1])      # its roof and lips look down
	mesh.loft(part, name.name("lid.band"), name.place(whole[8:]), "satin", round_=12, closed=True, inward=True)
	# the seal's rubber ridge on its land
	line = mirrored(lines()["seal"] - UP * 0.0005)
	run = np.roll(line, -1, 0) - np.roll(line, 1, 0)
	across = np.cross(run, UP)
	across /= np.linalg.norm(across, axis=1)[:, None]
	bead = [(-0.0095, 0.004), (-0.0080, -0.0045), (-0.0025, -0.0075), (0.0025, -0.0075), (0.0080, -0.0045), (0.0095, 0.004)]
	grid = np.stack([line + across * a + UP * b for a, b in bead])
	mesh.loft(part, name.name("lid.seal"), name.place(grid), "pit", round_=12, closed=True, inside=name.place([4.3, 1.2, 0]))


def web(make, name, foot, into, roof, seal, thick, finish="black"):
	# A rib across the channel, from the frame's lip to the seal's wall, scooped along its lower edge
	along = np.cross(UP, into)
	low = foot + into * 0.013 + UP * min(0.004, roof[0][1] - foot[1] - 0.003)
	scoop = [foot + (seal - foot) * t + UP * (0.016 * math.sin(math.pi * t) + 0.003) for t in (0.25, 0.5, 0.75)]
	for p in scoop:      # under the roof everywhere
		p[1] = min(p[1], np.interp((p - foot) @ into, (roof - foot) @ into, roof[:, 1]) - 0.005)
	ring = [low, *scoop, seal + UP * 0.004, *roof[::-1]]
	make.slab(name, [[p + along * k for p in ring] for k in (-thick / 2, thick / 2)], finish)


def channel(part):
	# The ribs and the fasteners' points in the channel
	c, l, (rows, into) = C["lining"], lines(), sections()
	first, last = RUNS[0], RUNS[0] + RUNS[1]
	at = lambda s: first + int(np.abs(l["frame"][first : last + 1, 0] - s).argmin())
	places = [at(s) for s in c["ribs"]] + [int(RUNS[0] * t) for t in (0.72, 0.88)] + [last + int(RUNS[2] * t) for t in (0.10, 0.28, 0.46, 0.66, 0.86)]
	for z in (1, -1):
		make = Maker(part, z)
		for i in places:
			web(make, "lid.rib", l["frame"][i], into[i], rows[i, 2:6], rows[i, 6], 0.003)
		for s in c["pins"]:
			i = at(s)
			f, d, wide = l["frame"][i], into[i], float(np.linalg.norm((rows[i, 6] - l["frame"][i]) * [1, 0, 1]))
			run = np.cross(UP, d)
			hub = f + d * c["in"]      # a tongue off the seal's wall, the fastener's point through it
			hub[1] = max(f[1] + 0.020, l["seal"][i, 1] + 0.004)
			tongue = [hub + d * (0.024 * math.cos(t)) + run * (0.024 * math.sin(t)) for t in np.linspace(math.pi / 2, 3 * math.pi / 2, 11)]
			root = d * (wide - c["in"] + 0.004)
			make.plate("lid.tongue", [hub + root + run * 0.024, *tongue, hub + root - run * 0.024], UP * 0.004, "black")
			make.turned("lid.pin", hub, -UP, [(-0.012, 0.0085), (0.004, 0.0085), (0.0045, 0.0065), (0.009, 0.0060), (0.016, 0.0008)], "bare", 12)


def band(part):
	# What is fixed to the band inside the opening
	c = C["lining"]
	for z, which in ((1, "right"), (-1, "left")):
		make = Maker(part, z)
		out = lambda s, t: wall(s, t, 1.0) - wall(s, t, 0.0)
		for s in np.arange(3.40, 5.28, 0.042):      # its rivets
			for t in (0.13, 0.87):
				make.turned("lid.rivet", wall(s, t), out(s, t), [(-0.001, 0.0034), (0.0010, 0.0030), (0.0018, 0.0016)], "satin", 6, (False, True))
		for s in (3.62, 3.70, 4.30, 4.36, 4.42, 4.86, 5.12, 5.20):      # and the screws of what stands behind it
			make.turned("lid.screw", wall(s, 0.5), out(s, 0.5), [(-0.001, 0.0050), (0.0015, 0.0050), (0.0024, 0.0036)], "bare", 8, (False, True))
		loops = c["loops"]
		for (s, t), (e, u) in loops[which]:
			a, b, off = wall(s, t), wall(e, u), out(s, t) * loops["off"]
			run = (b - a) / np.linalg.norm(b - a)
			line = [a, a + off * 0.55, a + off + run * 0.016, b + off - run * 0.016, b + off * 0.55, b]
			make.tube("lid.loop", rounded(line, 0.016), loops["radius"], "black", 14)
			for p in (a, b):
				make.turned("lid.loop.foot", p, off, [(-0.001, 0.0150), (0.0035, 0.0150), (0.0050, 0.0130), (0.0090, 0.0105)], "black", 16, (False, True))
		for (s, t), (e, u) in c["stubs"][which]:
			r = c["stubs"]["radius"]
			a, b = wall(s, t, r + 0.012), wall(e, u, r + 0.012)
			d = b - a
			make.turned("lid.stub", a, d, [(0, r - 0.004), (0.003, r), (np.linalg.norm(d) * 0.62, r), (np.linalg.norm(d) * 0.64, r - 0.0025), (np.linalg.norm(d) - 0.002, r - 0.0025), (np.linalg.norm(d), r - 0.005)], "black", 18)
			m = wall((s + e) / 2, (t + u) / 2, 0.006)
			make.block("lid.stub.clamp", m, AFT * 0.017, UP * 0.015, OUT * 0.008, "black", 0.003)
			make.band("lid.stub.strap", a + d * 0.42, d, [(-0.007, r + 0.0018), (0.007, r + 0.0018)], "satin", 18)
		s, t = c["wedge"]
		p, n = wall(s, t), out(s, t)
		make.slab("lid.wedge", [[p + n * k + AFT * x + UP * y for x, y in ((-0.012, -0.014), (0.012, -0.014), (0.012, 0.016))] for k in (-0.001, 0.009)], "label")
		# the hose along its top, from an open mouth at the front to the fitting it ends in
		h = c["hose"]
		on = lambda s, up=0.0, off=0.012: wall(s, 1.0, off) + UP * up
		first, last = h["ends"]
		line = [on(s, 0.002) for s in np.linspace(first + 0.03, last, 34)]
		mouth = on(first, -0.024, 0.020)
		make.tube("lid.hose", np.vstack([smooth([mouth + [-0.004, -0.004, 0], on(first + 0.008, -0.008, 0.016), line[0]], 7)[:-1], line]), h["radius"], "black", 14)
		make.turned("lid.mouth", mouth, [-0.55, -0.75, 0], [(-0.022, 0.0115), (-0.018, 0.0175), (0.018, 0.0185), (0.018, 0.0145), (-0.004, 0.0135)], "black", 20, recess="dark")
		make.block("lid.mouth.foot", (mouth + wall(first, 0.8)) / 2, AFT * 0.012, UP * 0.012, OUT * (abs(mouth[2] - wall(first, 0.8)[2]) / 2 + 0.002), "black", 0.003)
		for s in h["clips"]:
			d = on(s + 0.01, 0.002) - on(s - 0.01, 0.002)
			make.band("lid.hose.clip", on(s, 0.002), d, [(-0.0085, h["radius"] + 0.0012), (-0.0075, h["radius"] + 0.0030), (-0.0020, h["radius"] + 0.0030), (-0.0010, h["radius"] + 0.0018), (0.0010, h["radius"] + 0.0018), (0.0020, h["radius"] + 0.0030), (0.0075, h["radius"] + 0.0030), (0.0085, h["radius"] + 0.0012)], "yellow", 18, 0.001)
		end = on(last, 0.002)
		d = on(last, 0.002) - on(last - 0.02, 0.002)
		make.turned("lid.hose.end", end, d, [(-0.030, 0.0125), (-0.026, 0.0175), (0.030, 0.0175), (0.034, 0.0140), (0.040, 0.0140), (0.040, 0.0100)], "satin", 20)


def rounded(line, radius, steps=5):
	# A line's inner corners, each a quarter of a round
	p = np.asarray(line, float)
	out = [p[0]]
	for a, b, c in zip(p, p[1:], p[2:]):
		u, v = (a - b), (c - b)
		r = min(radius, 0.45 * np.linalg.norm(u), 0.45 * np.linalg.norm(v))
		one, two = b + u / np.linalg.norm(u) * r, b + v / np.linalg.norm(v) * r
		out += [one * (1 - t) ** 2 + b * 2 * t * (1 - t) + two * t * t for t in np.linspace(0, 1, steps)]
	return np.array([*out, p[-1]])


def front(part):
	# The cream pipe in the front of the channel, two arms from a cross in the middle to a mouth each, and the leads beside it
	c, l = C["lining"], lines()
	p, r = c["pipe"], c["pipe"]["radius"]
	middle, turn = (np.array([p[k][0], p[k][2], p[k][1]]) for k in ("middle", "turn"))
	make = Maker(part)
	make.turned("lid.pipe.hub", middle * [1, 1, 0] - UP * (r + 0.001), UP, [(0, r * 0.90), (0.004, r * 1.02), (2 * r - 0.002, r * 1.02), (2 * r + 0.002, r * 0.90)], "cream", 28)
	for way in ([1, 0, 0], [0, 0, 1]):
		w = np.array(way, float)
		make.block("lid.pipe.cross", middle * [1, 1, 0] - UP * (r + 0.004), w * r * 0.86, np.cross(UP, w) * 0.0022, UP * 0.004, "cream", 0.0005)
	for z in (1, -1):
		make = Maker(part, z)
		d = turn - middle
		d /= np.linalg.norm(d)
		down = np.array([0.62, -0.78, 0.0])
		start, end = middle + d * r * 0.3, turn + d * 0.004
		make.tube("lid.pipe", [start, start + (end - start) * 0.5, end], r, "cream", 28)
		elbow = rounded([end - d * 0.003, turn + d * 0.030, turn + d * 0.030 + down * 0.050], 0.030, 8)
		make.tube("lid.pipe.elbow", elbow, [r, *[r - 0.0005 * k for k in range(len(elbow) - 1)]], "cream", 28)
		tip = turn + d * 0.030 + down * 0.050
		make.turned("lid.pipe.mouth", tip, down, [(-0.010, r - 0.005), (-0.006, r - 0.001), (0.006, r - 0.001), (0.006, r - 0.006), (-0.004, r - 0.007)], "cream", 28, (False, True), recess="cream")
		for t in (0.70, 0.86):
			make.band("lid.pipe.collar", middle + (turn - middle) * t, d, [(-0.007, r + 0.0008), (-0.006, r + 0.0032), (0.006, r + 0.0032), (0.007, r + 0.0008)], "cream", 28, 0.001)
		stub = middle * [1, 1, 0] + [-0.052, 0.004, 0.033]      # the two short feeds ahead of it
		make.turned("lid.feed", stub, AFT, [(-0.030, 0.0125), (-0.028, 0.0150), (0.004, 0.0150), (0.030, 0.0150)], "cream", 18)
		make.band("lid.feed.clip", stub - AFT * 0.014, AFT, [(-0.003, 0.0165), (0.003, 0.0165)], "bare", 18, 0.002)
		clips, hexagon = [np.array(p, float) for p in c["clips"]], np.array(c["hexagon"], float)
		make.turned("lid.hexagon", hexagon + UP * 0.080, -UP, [(0, 0.0175), (0.086, 0.0175), (0.088, 0.0155)], "satin", 6, (False, True))
		make.turned("lid.hexagon.plug", hexagon - UP * 0.008, -UP, [(-0.002, 0.0070), (0.005, 0.0070), (0.006, 0.0050)], "black", 12, (False, True))
		lead = smooth([hexagon - UP * 0.010, hexagon - UP * 0.017 + (clips[0] - hexagon) * 0.25, *clips, stub + [-0.028, 0.004, 0.006]], 40)
		make.tube("lid.lead", lead, 0.0032, "black", 8)
		for k, q in enumerate(clips):
			i = int(np.linalg.norm(lead - q, axis=1).argmin())
			d_ = lead[min(i + 1, len(lead) - 1)] - lead[i - 1]
			make.band("lid.lead.clip", q, d_, [(-0.006, 0.0050), (0.006, 0.0050)], "yellow", 10, 0.003)
			make.block("lid.lead.foot", q + UP * 0.012, AFT * 0.005, UP * 0.011, OUT * 0.005, "yellow", 0.001)
	bolt = np.array([l["seal"][0, 0] - 0.026, l["seal"][0, 1] + 0.030, 0.0])      # the one fastener's point ahead of the seal's middle
	make = Maker(part)
	make.block("lid.front.lug", bolt + UP * 0.014, AFT * 0.022, OUT * 0.020, UP * 0.013, "black", 0.004)
	make.turned("lid.pin", bolt, -UP, [(-0.004, 0.0100), (0.004, 0.0100), (0.005, 0.0070), (0.012, 0.0062), (0.019, 0.0010)], "bare", 12)


def back(part):
	# What is fixed to the wall behind the headrest
	c = C["lining"]["back"]
	make = Maker(part)
	line = smooth(c["lead"], 48)
	for by, r in ((np.zeros(3), 0.0068), (np.array([-0.010, 0.013, 0.004]), 0.0050)):
		make.tube("lid.back.lead", line + by, r, "black", 10)
	for k in c["clips"]:
		p = np.array(c["lead"][k])
		i = int(np.linalg.norm(line - p, axis=1).argmin())
		make.band("lid.back.clip", line[i] + [-0.004, 0.005, 0.002], line[i + 1] - line[i - 1], [(-0.009, 0.0165), (-0.008, 0.0185), (0.008, 0.0185), (0.009, 0.0165)], "yellow", 16, 0.009)
	for z in (1, -1):
		make = Maker(part, z)
		p = np.array(c["hexagon"])
		make.turned("lid.back.hexagon", p + AFT * 0.02, -AFT, [(0, 0.0230), (0.030, 0.0230), (0.033, 0.0205)], "black", 6, (False, True))
		make.turned("lid.back.plug", p - AFT * 0.012, -AFT, [(-0.002, 0.0070), (0.004, 0.0070), (0.005, 0.0050)], "bare", 12, (False, True))


def arch(part):
	# The hoop against the glass that parts it in two: a band, and a thinner lip along its aft edge
	b = C["bow"]
	import parts
	g = parts.rim("glass")
	w = np.sin(np.linspace(-np.pi / 2, np.pi / 2, 65))
	s = b["top"][0] + (b["foot"][0] - b["top"][0]) * w * w
	half, (far, thin) = b["wide"] / 2, b["lip"]
	wide = lambda a: np.interp(a, g[:, 0], g[:, 1])
	place = lambda a, k: np.stack([a, glass(a, wide(a) * np.abs(k)), wide(a) * k], -1)
	run = np.gradient(place(s, w), axis=0) * [0, 1, 1]
	run /= np.linalg.norm(run, axis=1)[:, None]
	down = np.stack([0 * s, -run[:, 2], run[:, 1]], -1)
	down *= -np.sign(down[len(w) // 2, 1])
	rows = lambda edges: np.stack([place(s + a, w) + down * (0.004 + deep) for a, deep in edges], 1)
	make = Maker(part)
	mid = (far - 0) / 2      # the pair of them middled on the arch's own line
	make.rings("lid.arch", rows([(-half - mid, 0), (half - mid, 0), (half - mid, b["deep"]), (half - mid - 0.004, b["deep"] + 0.002), (-half - mid + 0.004, b["deep"] + 0.002), (-half - mid, b["deep"])]), "black")
	make.rings("lid.arch.lip", rows([(half - mid - 0.001, 0), (half - mid + far, 0), (half - mid + far, thin), (half - mid - 0.001, thin)]), "satin")
	for z in (1, -1):      # the plate each foot is bolted to
		make = Maker(part, z)
		p = side("band", float(s[0])) + [0, 0.004, 0.026]
		make.block("lid.arch.foot", p, AFT * 0.052, UP * 0.005, OUT * 0.028, "black", 0.004)
		for x in (-0.036, 0.036):
			make.turned("lid.arch.bolt", p + [x, 0.004, -0.012], UP, [(0, 0.0075), (0.006, 0.0075), (0.0075, 0.0055)], "bare", 6, (False, True))


def cords(part):
	# The pair of cords stuck under the glass, stepping aft from the bow and out to the sills, their corners rounded
	c = C["cord"]
	bent = rounded(c["path"], 0.014, 4)
	far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(bent, axis=0).T))])
	at = np.unique(np.concatenate([far, np.arange(0, far[-1], 0.03)]))      # finer than its corners alone, to follow the glass
	s, y = (np.interp(at, far, bent[:, i]) for i in range(2))
	h, e = glass(s, y), 1e-3
	normal = np.stack([(glass(s + e, y) - h) / e, -np.ones(len(s)), (glass(s, y + e) - h) / e], -1)      # down through the glass, into the cockpit
	normal /= np.linalg.norm(normal, axis=1)[:, None]
	for z in (1, -1):
		make = Maker(part, z)
		line = np.stack([s, h, y], -1) + normal * (c["radius"] + 0.003)
		first = len(part.faces)
		make.tube("lid.cord", line, c["radius"], "metal", 8)
		v, way = np.array(part.vertices), make.place(line + normal) - make.place(line)
		for k in range(first, len(part.faces)):      # bright toward the pilot, dark against the glass
			a, b, d = v[part.faces[k][:3]]
			near = way[int(np.linalg.norm(make.place(line) - a, axis=1).argmin())]
			if np.cross(b - a, d - a) @ near < 0:
				part.finishes[k] = "black"
		make.turned("lid.cord.end", line[-1] - UP * 0.012, line[-1] - line[-4], [(-0.028, 0.0075), (0.012, 0.0075), (0.014, 0.0050)], "bare", 12)


def build():
	part = Part()
	for each in (lining, channel, band, front, back, arch, cords):
		each(part)
	return part
