# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands on the J-15T's skin or is cut into it: the gun, the louvres, the
# nose's probes and sensor, the refuelling probe, the speedbrake, the hook and
# the sting's fittings. Places are in the measuring frame (frame.py), metres,
# from facts.json; each is set on the built skin by casting onto its faces.
import math

import numpy as np

import mesh
import airframe as shape
import canopy
from airframe import BOOM_LOW, CREASE, FACTS, PART, curved, nook
from gear import Rig, point
from mesh import Part
from shapes import Maker, across
from wells import back, cut, leaf, lined, metres, rib

F = FACTS["fittings"]
UP, OUT, AFT = np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), np.array([1.0, 0, 0])


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


class Skin:
	# The skin's faces, for finding a place on them
	def __init__(self, part):
		v = back(np.array(part.vertices))
		tri = np.array([(f[0], f[i], f[i + 1]) for f, wear in zip(part.faces, part.finishes) if wear in ("skin", "metal", "radome") for i in range(1, len(f) - 1)])
		self.a, self.u, self.v = v[tri[:, 0]], v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]]
		stations = v[:, 0][tri]
		self.fore, self.aft = stations.min(1), stations.max(1)

	def cast(self, p, way):
		# Where a line from p along `way` first meets the skin, and the way out of it there
		p, way = np.asarray(p, float), unit(way)
		ends = sorted((p[0], p[0] + 3 * way[0]))
		near = np.flatnonzero((self.fore <= ends[1] + 1e-9) & (self.aft >= ends[0] - 1e-9))
		a_, u, v = self.a[near], self.u[near], self.v[near]
		h = np.cross(way, v)
		d = (u * h).sum(1)
		ok = np.abs(d) > 1e-14
		k = np.where(ok, 1 / np.where(ok, d, 1), 0)
		s = p - a_
		a = k * (s * h).sum(1)
		q = np.cross(s, u)
		b = k * (q @ way)
		t = k * (v * q).sum(1)
		t[~ok | (a < -1e-9) | (b < -1e-9) | (a + b > 1 + 1e-9) | (t < 1e-6)] = np.inf
		i = int(t.argmin())
		if not np.isfinite(t[i]):
			raise ValueError(f"no skin from {np.round(p, 3).tolist()} along {np.round(way, 2).tolist()}")
		n = unit(np.cross(u[i], v[i]))
		return p + way * t[i], -n * np.sign(n @ way)

	def down(self, s, z):
		return self.cast([s, 1.6, z], -UP)

	def up(self, s, z):
		return self.cast([s, -1.6, z], UP)

	def inward(self, s, h, far=1.3):
		return self.cast([s, h, far], -OUT)


def finished(part, pick, finish):
	# A part's faces that `pick` takes, in another finish
	v = np.array(part.vertices)
	middle = back(np.array([v[f].mean(0) for f in part.faces]))
	part.finishes = [finish if yes else f for yes, f in zip(pick(middle), part.finishes)]


# --- the gun -------------------------------------------------------------------
def gun(body, skin):
	# The trough in the strake's root with the barrel's end in it, and the raised fairing behind
	g = F["gun"]
	(s0, z0), (s1, z1) = g["fore"], g["aft"]
	fore, aft = skin.down(s0, z0)[0], skin.down(s1, z1)[0]
	u = unit(fore - aft)
	n = skin.down((s0 + s1) / 2, (z0 + z1) / 2)[1]
	n = unit(n - u * (n @ u))
	w = np.cross(u, n)
	long = float(np.linalg.norm(fore - aft))
	half = curved([(0, g["half"]), (0.2 * long, 0.97 * g["half"]), (0.5 * long, 0.84 * g["half"]), (0.75 * long, 0.62 * g["half"]), (0.92 * long, 0.34 * g["half"]), (long, 0.012)])
	at = lambda x, y: aft + u * x + w * y
	seat = lambda x, y: skin.cast(at(x, y) + n * 0.2, -n)[0]
	xs = np.concatenate([np.linspace(0, 0.92 * long, 16), [0.97 * long, long]])
	under = [(-0.08, 0.044)]      # and under the fairing, where the barrel runs back
	outline = under + [(x, float(half(x))) for x in xs] + [(x, -float(half(x))) for x in xs[::-1]] + [(x, -y) for x, y in under]
	flat = lambda v: np.stack([(back(v) - aft) @ u, (back(v) - aft) @ w], 1)
	_, rest = mesh.window(body, outline, flat, lambda m, _: (np.abs((back(m) - aft) @ n) < 0.12) & (np.abs((back(m) - aft) @ w) < 0.4) & ((back(m) - aft) @ u > -0.4) & ((back(m) - aft) @ u < long + 0.4))
	body.__dict__.update(rest.__dict__)
	make = Maker(body)
	turn = np.linspace(0, math.pi, 13)
	rows = []
	for x in xs:
		y = float(half(x))
		a, b = seat(x, y), seat(x, -y)
		deep = 0.085 * float(np.clip(1 - x / long, 0, 1)) ** 0.6
		rows.append([a + (b - a) * (1 - math.cos(t)) / 2 - n * deep * math.sin(t) ** 0.8 for t in turn])
	rows = np.array(rows)
	mesh.loft(body, "gun.trough", make.place(rows), "bare", facing=make.place(n) - make.place(np.zeros(3)))
	lip = np.array([seat(x, float(half(x)) * k) for k, line in ((1, xs), (-1, xs[::-1])) for x in line])
	make.tube("gun.lip", lip, 0.0035, "bare", sides=6)
	# the fairing: an arch over the barrel, running down into the skin
	back_ = float(np.linalg.norm(skin.down(g["fairing"], z1 + (g["fairing"] - s1) * 0.12)[0] - aft))
	arch = []
	for k in np.linspace(0, 1, 9):
		x, y = -back_ * k, float(half(0)) * (1 - k) ** 0.75 + 0.004
		rise = 0.043 * (1 - k) ** 1.1
		a, b = seat(x, y), seat(x, -y)
		arch.append([a + (b - a) * (1 - math.cos(t)) / 2 + n * (rise * math.sin(t) - 0.002) for t in turn])
	arch = np.array(arch)
	mesh.loft(body, "gun.fairing", make.place(arch), "skin", facing=make.place(n) - make.place(np.zeros(3)))
	mouth = np.vstack([rows[0], arch[0][::-1][1:-1]])
	middle = mouth.mean(0)
	inner = middle + (mouth - middle) * 0.72 - u * 0.07 - n * 0.012
	mesh.loft(body, "gun.port", make.place(np.array([mouth, inner])), "black", closed=True, inward=True)
	mesh.cap(body, "gun.back", make.place(inner), "black", make.place(middle - u * 0.5))
	out = float((np.array([g["muzzle"], *skin.down(g["muzzle"], z1)[0][1:]]) - aft) @ u)
	axis = middle - n * 0.004
	make.turned("gun.barrel", axis, u, [(-0.068, 0.027), (out - 0.02, 0.027), (out - 0.018, 0.031), (out, 0.031), (out, 0.0165)], "strut", ends=(False, False))
	make.bore("gun.bore", axis + u * out, u, 0.0165, 0.06, "black")
	return axis + u * out


def louvre(make, skin, corners):
	# A row of slits between two corners: each a dark cut under a small hood
	s0, z0, s1, z1, count = corners
	pitch = (s1 - s0) / count
	for i in range(count):
		s = s0 + pitch * (i + 0.5)
		a, n = skin.down(s - 0.007, z0)
		b, m = skin.down(s + 0.007, z1)
		n = unit(n + m)
		line = [a + (b - a) * t for t in np.linspace(0, 1, 5)]
		line = [skin.cast(p + n * 0.1, -n)[0] for p in line]
		way = unit(np.cross(b - a, n))
		way = way * np.sign(way[0])
		wide = 0.26 * pitch
		for p, q in zip(line, line[1:]):
			run = (q - p) / 2
			make.block("slit", (p + q) / 2 + n * 0.0005, run, way * wide, n * 0.002, "black", 0.0005)
		foot = np.array(line)
		make.rings("hood", np.stack([foot - way * (wide * 1.9) - n * 0.002, foot - way * wide * 0.9 + n * 0.0035, foot - way * wide * 0.1 + n * 0.0045, foot - way * wide * 0.4 + n * 0.002], 1), "skin", smooth=False)


def louvres(body, skin, mirrored):
	make = Maker(body)
	for corners in F["louvres"]["starboard"]:
		louvre(make, skin, corners)
	port = Maker(body, -1)
	for corners in F["louvres"]["port"]:
		louvre(port, mirrored, corners)
	for maker, face, (s0, z0, s1, z1), wide in ((make, skin, F["slots"]["starboard"], 0.011), (port, mirrored, F["slots"]["port"], 0.02)):
		a, n = face.down(s0, z0)
		b, m = face.down(s1, z1)
		run, n = (b - a) / 2, unit(n + m)
		maker.block("slot", (a + b) / 2, run, unit(np.cross(run, n)) * wide, n * 0.003, "black", 0.003)


# --- the nose --------------------------------------------------------------------
def nose(body, skin):
	make = Maker(body)
	d = F["disc"]
	at, n = skin.down(d["at"][0], d["at"][1])
	r, h = d["radius"], d["stand"]
	make.turned("disc", at, n, [(-0.012, r * 0.9), (h * 0.35, r * 0.93), (h * 0.55, r), (h * 0.9, r), (h, r * 0.94)], "frame", sides=40, ends=(False, True))
	b = F["box"]
	at, n = skin.down(*b["at"])
	n = unit(n + UP * 2.5)
	along, tall, wide = b["size"]
	run = unit(AFT - n * (AFT @ n))
	low, high = at - n * 0.03, at + n * tall
	make.rings("box", [[p + run * x * along + OUT * z * wide for x, z in ((0, 0), (0.28, 0.62), (1, 0.62), (1, -0.38), (0.22, -0.38))] for p in (low, high)], "skin", smooth=False)
	for side_, face in ((1, skin), (-1, skin)):
		make = Maker(body, side_)
		upper(make, face)
		lower(make, face)
		vane(make, face)
	t = F["sniffer"]
	make = Maker(body, -1)
	at, n = skin.inward(*t["at"])
	make.turned("sniffer.base", at, n, [(-0.01, 0.022), (0.004, 0.022), (0.006, 0.018)], "bare", sides=16, ends=(False, True))
	make.block("sniffer.stalk", at + n * 0.022, AFT * 0.014, n * 0.028, np.cross(AFT, n) * 0.004, "strut", 0.003)
	make.tube("sniffer", [at + n * 0.05 - AFT * 0.026, at + n * 0.05 + AFT * 0.024], 0.0075, "strut", sides=10)


def upper(make, skin):
	# An upper probe: a swept mast on a plate and the tube it holds into the wind
	p = F["pitot"]
	(s, h, z), elbow, tip = p["foot"], np.array(p["elbow"]), np.array(p["tip"])
	foot, n = skin.inward(s, h)
	run = unit(AFT - n * (AFT @ n))
	over = np.cross(run, n)
	make.block("pitot.plate", foot + n * 0.001, run * 0.036, over * 0.026, n * 0.003, "strut", 0.004)
	rows = []
	for k, long, thick in ((-0.08, 0.030, 0.008), (0.5, 0.024, 0.007), (1.0, 0.016, 0.0085)):
		c = foot + (elbow - foot) * k
		rows.append([c + run * long * math.cos(t) + over * thick * math.sin(t) for t in np.arange(12) * math.pi / 6])
	make.rings("pitot.mast", rows, "strut")
	ahead = unit(tip - elbow)
	make.tube("pitot.tube", [elbow - ahead * 0.018, elbow, tip + ahead * -0.02, tip], [0.006, 0.0095, 0.0085, 0.0055], "strut", sides=12)


def lower(make, skin):
	# A lower probe: a blade out of a slot, and its long tube
	p = F["probe_low"]
	feet = [skin.cast([s, h - 0.4, z + 0.4], [0, 1, -1]) for s, h, z in p["foot"]]
	(a, n), (b, _) = feet
	n = unit(n)
	run = unit(b - a)
	over = np.cross(run, n)
	middle = (a + b) / 2
	make.block("probe.slot", middle, run * 0.058, over * 0.017, n * 0.0025, "black", 0.003)
	elbow, tip = np.array(p["elbow"]), np.array(p["tip"])
	ahead = unit(tip - elbow)
	rows = []
	for c, long, thick in ((middle - n * 0.02, 0.046, 0.010), (middle + (elbow + AFT * 0.035 - middle) * 0.5, 0.042, 0.008), (elbow + AFT * 0.035, 0.036, 0.0075)):
		rows.append([c + run * long * math.cos(t) + over * thick * math.sin(t) for t in np.arange(12) * math.pi / 6])
	make.rings("probe.blade", rows, "bare")
	make.tube("probe.tube", [elbow - ahead * 0.045, elbow, elbow + ahead * 0.10, tip - ahead * 0.03, tip], [0.006, 0.012, 0.0105, 0.008, 0.005], "bare", sides=12)


def vane(make, skin):
	# The angle of attack vane on its disc, lying along the wind
	v = F["vane"]
	at, n = skin.inward(*v["at"])
	run = unit(AFT - n * (AFT @ n))
	over = np.cross(run, n)
	make.turned("vane.disc", at, n, [(-0.01, v["radius"]), (0.003, v["radius"]), (0.005, v["radius"] * 0.9), (0.005, 0.012), (0.03, 0.010)], "bare", sides=24, ends=(False, True))
	make.plate("vane", [at + n * y + run * x for x, y in ((-0.018, 0.022), (0.012, 0.018), (0.088, 0.030), (0.088, 0.074), (0.030, 0.078), (-0.012, 0.050))], over * 0.007, "strut")


def belly(body, skin):
	b, make = F["belly"], Maker(body)
	at, n = skin.up(*b["tee"])
	make.block("tee.plate", at, AFT * 0.030, OUT * 0.020, n * 0.003, "black", 0.005)
	make.tube("tee", [at + AFT * 0.012, at + n * 0.04, at + n * 0.055 - AFT * 0.012, at + n * 0.056 - AFT * 0.055], [0.011, 0.011, 0.012, 0.010], "black", sides=12)
	for s, z, long, tall, wear in b["blades"]:
		at, n = skin.up(s, z)
		make.block("blade.plate", at, AFT * (long * 0.75), OUT * 0.022, n * 0.004, wear, 0.01)
		make.rings("blade", [[at + n * y + AFT * (x0 + long * c) + OUT * (thick * d) for c, d in ((-0.5, 0), (-0.25, 1), (0.2, 0.8), (0.5, 0), (0.2, -0.8), (-0.25, -1))] for y, x0, thick in ((-0.01, 0, 0.012), (tall * 0.6, long * 0.16, 0.009), (tall, long * 0.28, 0.005))], wear)
	s, z = b["lamp"]
	at, n = skin.up(s, z)
	run = unit(AFT - n * (AFT @ n))
	over = np.cross(run, n)
	ring = lambda k, lift: [at + n * lift + run * (0.055 * np.sign(math.cos(t)) + 0.034 * k * math.cos(t)) + over * 0.034 * k * math.sin(t) for t in (np.arange(16) + 0.5) * math.pi / 8]
	make.rings("belly.lamp", [ring(1, -0.012), ring(1, 0.012), ring(0.86, 0.019)], "white", ends=(False, False))
	make.rings("belly.lamp.glass", [ring(0.86, 0.019), ring(0.85, 0.0195)], "strobe", ends=(False, True))
	for x in (-0.05, 0, 0.05):
		for y in (-0.018, 0.018):
			make.turned("belly.lamp.bolt", at + run * x + over * y + n * 0.017, n, [(0, 0.0045), (0.004, 0.004)], "strut", sides=6, ends=(False, True))
	for s, h, z in b["tell"]:
		side = 1 if z > 0 else -1
		at, n = skin.cast([s, h - 0.5, abs(z) + 0.3], [0, 0.5, -0.3])
		Maker(body, side).turned("tell", at, n, [(-0.005, 0.012), (0.006, 0.011), (0.009, 0.006)], "yellow", sides=14, ends=(False, True))


# --- the search and track ball -----------------------------------------------------
def sensor(body, skin):
	# The ball ahead of its housing, to starboard of the windscreen, whose own
	# metal runs beside it and whose glass cuts its end off. Its node's rig
	f = F["sensor"]
	(s0, z0), R, wide, brow, mouth, foot = f["axis"], f["radius"], f["widest"], f["brow"], f["mouth"], f["foot"]
	roof, middle = curved(f["roof"]), curved(f["middle"])
	up_, across_, draw = f["shape"]
	tail = f["tail"]
	GAP = 0.004

	def reach(h, s=None):
		# Half the width at a height: the ball's own, or at a station of its housing, which turns round and higher aft
		w = 0.0 if s is None else float(shape.ease(s, mouth, f["seam"]))
		top = f["top"] if s is None else float(roof(s))
		mid, a, b = wide + 0.018 * w, up_ + (2 - up_) * w, across_ + (2 - across_) * w
		if h < mid:
			return R - draw * (1 - 0.4 * w) * (mid - h) ** 2
		u = min((h - mid) / (top - mid), 1.0)
		return R * (1 - u**a) ** (1 / b)

	make = Maker(body)
	# The housing: rings along the jet over one set of heights, the brow's among them, port foot to starboard
	ahead = s0 - mouth
	low = np.linspace(0.555, brow + GAP, 15)
	share = np.sin(np.linspace(0, math.pi / 2, 12))[1:]

	def ring(s):
		off = max(s0 - s, 0.0)
		top = float(roof(max(s, s0)))
		if off:      # ahead of the ball's axis its top falls with the ball's own turn
			levels = np.linspace(brow, top, 400)
			top = float(levels[np.nonzero([reach(h) >= off for h in levels])[0][-1]])
		hs = np.concatenate([low, low[-1] + (top - low[-1]) * share])
		half = np.array([math.sqrt(max(reach(h, max(s, mouth)) ** 2 - off**2, 0)) for h in hs])
		half[-1] = 0
		k = (1 - np.clip((s - tail[0]) / (tail[1] - tail[0]), 0, 1) ** 2.5) ** 0.4      # rounded off behind
		hs, half = wide + (hs - wide) * np.where(hs > wide, k**0.4, 1), half * k
		c = float(middle(s))
		return np.vstack([np.stack([np.full(len(hs), s), hs, c - half], 1), np.stack([np.full(len(hs), s), hs, c + half], 1)[-2::-1]])

	stations = np.concatenate([np.linspace(mouth, f["seam"], 9), np.linspace(f["seam"] + 0.04, tail[0], 6), tail[0] + (tail[1] - tail[0]) * np.sin(np.linspace(0, math.pi / 2, 13))[1:]])
	rings = np.array([ring(s) for s in stations])
	shell = mesh.Part()
	mesh.loft(shell, "sensor.housing", make.place(rings), "skin", inside=make.place([3.7, 0.7, z0]))
	n = len(low)
	over = rings[0][n - 1 : -(n - 1) or None]      # the mouth's edge over the brow: the cap ahead of it meets it there
	cap = []
	for k in range(len(share) + 1):
		left, right = over[k], over[len(over) - 1 - k]
		half = (right[2] - left[2]) / 2
		r = math.hypot(half, ahead)
		v = np.linspace(-math.asin(min(half / r, 1)), math.asin(min(half / r, 1)), 25)
		cap.append(np.stack([s0 - r * np.cos(v), np.full(25, left[1]), z0 + r * np.sin(v)], 1))
	mesh.loft(shell, "sensor.cap", make.place(np.array(cap)), "skin", inside=make.place([s0 + 0.02, 0.7, z0]))
	under = [cap[0], np.stack([np.full(25, s0 + 0.30), cap[0][:, 1], cap[0][:, 2]], 1)]
	mesh.loft(shell, "sensor.brow", make.place(np.array(under)), "black", facing=make.place(-UP) - make.place(np.zeros(3)), smooth=False)
	line = []      # the seal round the mouth, proud of the ball by a hair
	for s in (mouth - 0.008, mouth):
		half = np.array([math.sqrt(max((reach(h) - 0.001) ** 2 - (s0 - s) ** 2, 0)) for h in low[low > foot]])
		line.append(np.stack([np.full(len(half), s), low[low > foot], half], 1))
	for way in (-1, 1):
		mesh.loft(shell, "sensor.mouth", make.place(np.array(line) * [1, 1, way] + [0, 0, z0]), "black", inside=make.place([s0 + 0.02, 0.7, z0]))

	def outside(v):      # below zero under the windscreen's own outline
		q = back(v)
		half, mid, top, square, _, _ = canopy.section(np.maximum(q[:, 0], shape.CANOPY["front"] + 0.01))
		in_ = 1 - (np.abs(q[:, 2]) / half) ** square - np.clip((q[:, 1] - mid) / (top - mid), 0, None) ** square
		return np.where(q[:, 0] < shape.CANOPY["front"] + 0.03, 1.0, -in_ + 0.02)

	_, shell = mesh.clip(shell, outside)
	body.__dict__.update(mesh.joining(body, shell).__dict__)
	make = Maker(body)
	# The flat ring round the ball's foot, its seal, and the skin's rise to it
	v = np.linspace(-0.5 * math.pi, 0.5 * math.pi, 33)
	ways = [-AFT * math.cos(a) + OUT * math.sin(a) for a in v]
	c0 = np.array([s0, 0, z0])
	flange, seal, rise = [], [], []

	def climb(first, out, height, share=1.0):      # the skin's rise to a place on the foot, easing down outward
		lift = height - skin.down(first[0], first[2])[0][1]
		feet = []
		for u in (0.0, 0.02, 0.05, 0.09, 0.14):
			p = first + out * u
			feet.append([p[0], skin.down(p[0], p[2])[0][1] + lift * share * (1 - u / 0.14) ** 2 - 0.002, p[2]])
		return feet

	for out in ways:
		at = lambda r, h: c0 + out * r + UP * h
		flange.append([at(reach(foot) - 0.01, foot + 0.003), at(R + 0.006, foot + 0.003), at(R + 0.009, foot), at(R + 0.009, foot - 0.004)])
		seal.append([at(R + 0.009, foot - 0.004), at(R + 0.006, foot - 0.012)])
		rise.append(climb(at(R + 0.004, 0), out, foot - 0.010))
	side = curved(f["side"])
	for s in np.concatenate([np.linspace(s0 + 0.03, 3.9, 14), np.linspace(3.93, 4.06, 5)]):      # and on along the housing's outboard side
		rise.append(climb(np.array([s, 0, float(middle(s)) + R - 0.012]), OUT, float(side(s)), 1 - float(shape.ease(s, 3.9, 4.06))))
	mesh.loft(body, "sensor.flange", make.place(np.array(flange)), "skin", inside=make.place(c0 + UP * 0.5))
	mesh.loft(body, "sensor.seal", make.place(np.array(seal)), "black", inside=make.place(c0 + UP * 0.6))
	mesh.loft(body, "sensor.rise", make.place(np.array(rise)), "skin", inside=make.place(c0 + UP * 0.3))
	rig = Rig(1)
	centre = [s0, wide, z0]
	ball = rig.add("sensor", None, UP, centre, drive="sensor", keys=[[-math.pi, math.pi], [math.pi, -math.pi]])
	heights = np.concatenate([np.linspace(foot, wide, 9), np.linspace(wide, brow - GAP, 9)[1:]])
	ball.turned("ball", centre, UP, [(h - wide, reach(h) - 0.003) for h in heights] + [(brow - GAP - wide, 0.02)], "skin", sides=64, ends=(False, True))
	# Its window, turned aft into the housing at rest: on a flat cut across the ball, so that nothing of it stands past the ball's own round
	flat = 0.088
	_, cut = mesh.clip(ball.part, lambda v: flat - (back(v)[:, 0] - s0))
	ball.part.__dict__.update(cut.__dict__)
	half = [math.sqrt((reach(h) - 0.003) ** 2 - flat**2) for h in heights]
	mesh.loft(ball.part, "ball.face", ball.place(np.array([[[s0 + flat, h, z0 - w], [s0 + flat, h, z0 + w]] for h, w in zip(heights, half)])), "skin", facing=ball.place(AFT) - ball.place(np.zeros(3)), smooth=False)
	pane = point(s0 + flat, wide - 0.002, z0)
	ball.turned("ball.rim", pane, AFT, [(-0.002, 0.078), (0.006, 0.078), (0.007, 0.070)], "strut", sides=36, ends=(False, False))
	ball.turned("ball.glass", pane, AFT, [(0.007, 0.070), (0.0075, 0.020)], "lens", sides=36, ends=(False, True))
	return rig


# --- the spine and the fins' feet ----------------------------------------------------
def spine(body, skin):
	p, make = F["spine"], Maker(body)
	s, r = p["circle"]
	at, n = skin.down(s, 0.0)
	make.turned("spine.disc", at, n, [(-0.01, r), (0.004, r), (0.010, r * 0.8)], "frame", sides=28, ends=(False, True))
	s, half = p["square"]
	at, n = skin.down(s, 0.0)
	run = unit(AFT - n * (AFT @ n))
	make.block("spine.square", at, run * half, OUT * half, n * 0.004, "skin", 0.008)
	s, long, wide = p["lamp"]
	at, n = skin.down(s, 0.0)
	run = unit(AFT - n * (AFT @ n))
	t = (np.arange(20) + 0.5) * math.pi / 10
	ring = lambda k, lift: [at + n * lift + run * ((long - wide) * np.sign(math.cos(v)) + wide * k * math.cos(v)) + OUT * wide * k * math.sin(v) for v in t]
	make.rings("spine.lamp", [ring(1, -0.015), ring(1, 0.014), ring(0.88, 0.034), ring(0.6, 0.045), ring(0.2, 0.05)], lambda i, j: "white" if i < 1 else "strobe")


def strips(body, skin):
	# The nose's formation lights: a thin plate each side, laid on the skin
	for name, side in (("starboard", 1), ("port", -1)):
		a, b, c, d = np.array(F["strips"]["nose"][name])
		rows = []
		for t in np.linspace(0, 1, 9):
			top, low = a + (b - a) * t, d + (c - d) * t
			seats = [skin.inward(*(top + (low - top) * v)) for v in (0, 0.33, 0.67, 1)]
			rows.append([p + n * 0.0015 for p, n in seats] + [p - n * 0.004 for p, n in seats[::-1]])
		Maker(body, side).rings("strip", rows, "lights", smooth=False)


def scoop(body, side):
	# The small box intake at the foot of a fin's leading edge, about the fin's own plane
	c, make = F["scoop"], Maker(body, side)
	z = FACTS["fin"]["side"][0][1]
	fore, aft, top, low = c["fore"], c["aft"], c["top"], c["low"]
	box = lambda s, half, a, b: [[s, a, z - half], [s, b - 0.02, z - half], [s, b, z - half + 0.02], [s, b, z + half - 0.02], [s, b - 0.02, z + half], [s, a, z + half]]
	rows = [box(fore, 0.066, low - 0.12, top), box(fore + 0.16, 0.066, low - 0.16, top), box(aft, 0.040, low - 0.2, top + 0.002)]
	make.rings("scoop", rows, "skin", ends=(False, True), smooth=False)
	middle = np.array([fore, (top + low) / 2, z])
	mouth = np.array(rows[0])
	inner = middle + (mouth - middle) * [1, 0.9, 0.84]
	mesh.loft(body, make.name("scoop.lip"), make.place(np.array([mouth, inner])), "skin", closed=True, facing=make.place(-AFT) - make.place(np.zeros(3)), smooth=False)
	deep = inner + AFT * 0.14
	mesh.loft(body, make.name("scoop.throat"), make.place(np.array([inner, deep])), "dark", closed=True, inward=True, smooth=False)
	mesh.cap(body, make.name("scoop.back"), make.place(deep), "dark", make.place(middle + AFT))


# --- the intakes ------------------------------------------------------------------------
def intake(body, skin, side):
	# The spring loaded louvres in the cowl's floor over their box, and the slots behind the lower lip
	f, make = F["intake"], Maker(body, side)
	(fore, aft), (near, far) = f["louvre"]
	flat = lambda v: back(v)[:, ::2] * [1, side]
	outline = [(fore, near), (aft, near), (aft, far), (fore, far)]
	_, rest = mesh.window(body, outline, flat, lambda m, n: (np.asarray(n)[:, 2] < -0.5) & (back(m)[:, 1] < -0.8) & (back(m)[:, 0] > fore - 0.3) & (back(m)[:, 0] < aft + 0.3) & (back(m)[:, 2] * side > 0.4))
	body.__dict__.update(rest.__dict__)
	places = np.linspace(near, far, 7)
	seat = lambda s: np.array([skin.up(s, z)[0] if side > 0 else skin.up(s, -z)[0] * [1, 1, -1] for z in places])
	stations = np.linspace(fore, aft, 9)
	floor = np.array([seat(float(s)) for s in stations])
	deep = f["deep"]
	mesh.loft(body, make.name("louvre.back"), make.place(floor + UP * deep), "dark", facing=make.place(-UP) - make.place(np.zeros(3)))
	for edge, way in ((floor[0], AFT), (floor[-1], -AFT), (floor[:, 0], OUT), (floor[:, -1], -OUT)):
		mesh.loft(body, make.name("louvre.wall"), make.place(np.array([edge, edge + UP * deep])), "dark", facing=make.place(way) - make.place(np.zeros(3)))
	pitch = (aft - fore) / f["count"]
	for i in range(f["count"]):
		a, b = fore + pitch * i + 0.002, fore + pitch * (i + 1) - 0.004
		drawn = f["open"] * float(np.clip((i - 1.5) / 3, 0, 1))      # shut ahead, drawn in further aft
		u, v = seat(a), seat(b) + UP * deep * 0.92 * drawn
		v = v - AFT * (pitch * 0.30 * drawn)
		thick = UP * 0.004
		make.rings("louvre", np.stack([u, v, v + thick, u + thick], 1), "skin", smooth=False)
	# The slot in each side wall just behind the lower lip, which it turns up into
	for way, top, foot in ((1, shape.MOUTH[1], shape.MOUTH[2]), (-1, shape.MOUTH[4], shape.MOUTH[3])):
		at = lambda s, h: point(s, h, float(shape.cheek(s, h, way)[0]) - way * 0.030)
		s, high, low = foot[0] + 0.041, top[1] + 0.055, foot[1] + 0.05
		make.block("lip.slot", (at(s, high) + at(s, low)) / 2, AFT * 0.024, (at(s, high) - at(s, low)) / 2, OUT * 0.003, "black", 0.0)


# --- the main legs' lock pockets --------------------------------------------------------
def latch(body, skin, side):
	# The bulge under a nacelle, open outboard where the hanging leg's lug locks into it
	f, make = F["latch"], Maker(body, side)
	(fore, aft), (first, last) = f["window"], f["tips"]
	middle, foot = f["middle"], f["foot"]
	across_ = np.unique(np.concatenate([np.linspace(0, foot, 6), np.linspace(foot, 1, 12)]))
	stations = np.unique(np.concatenate([first + (fore - first) * np.linspace(0, 1, 16) ** 1.4, [fore, aft], last - (last - aft) * np.linspace(0, 1, 14) ** 1.4]))

	def point_(s, t, inside=0.0):
		# Across it from its outboard foot (0) to its inboard one (1), hanging from the skin
		k = 1.0 if fore <= s <= aft else math.sin(max((s - first) / (fore - first) if s < fore else (last - s) / (last - aft), 0) * math.pi / 2) ** 1.25
		wide = 0.10 + 0.90 * min(k * 1.25, 1.0)
		z = f["outboard"] + (f["inboard"] - f["outboard"]) * t
		z = middle + (z - middle) * wide
		return skin.up(s, z)[0] + UP * 0.003 - UP * max(f["hang"] * k * math.sin(math.pi * t**0.62) - inside, 0)

	rows = np.array([[point_(s, t) for t in across_] for s in stations])
	inner = [i for i, s in enumerate(stations) if fore - 1e-9 <= s < aft - 1e-9]
	mesh.loft(body, make.name("latch"), make.place(rows), lambda i, j: None if i in inner and across_[j + 1] <= foot + 1e-9 else "skin", inside=make.place(np.array([14.7, -0.6, 1.5])))
	# the pocket behind the opening, between the nacelle and the bulge's own floor
	room = lambda s: [point_(s, t) for t in across_[across_ <= foot + 1e-9]] + [point_(s, t, 0.006) for t in (0.45, 0.62)] + [point_(s, t, 1.0) - UP * 0.008 for t in (0.62, 0.45, 0.25, 0.1)]
	ends = np.array([room(s) for s in np.linspace(fore, aft, 5)])
	count = int((across_ <= foot + 1e-9).sum())
	mesh.loft(body, make.name("latch.pocket"), make.place(ends), lambda i, j: None if j < count - 1 else "black", closed=True, inward=True, smooth=False)
	for ring, off in ((ends[0], -1), (ends[-1], 1)):
		mesh.cap(body, make.name("latch.pocket.end"), make.place(ring), "black", make.place(ring.mean(0) + AFT * off))
	c = (point_(aft - 0.1, 0.3) + point_(aft - 0.1, 0.3, 1.0)) / 2 - OUT * 0.05
	make.tube("latch.jack", [c + AFT * 0.085, c - AFT * 0.10], [0.034, 0.034], "strut", sides=18)
	make.tube("latch.rod", [c - AFT * 0.09, c - AFT * 0.22], [0.016, 0.016], "chrome", sides=14)
	make.block("latch.hook", c - AFT * 0.25 - UP * 0.005, AFT * 0.045, UP * 0.038, OUT * 0.022, "strut", 0.02)
	make.tube("latch.hose", [c + AFT * 0.07 + UP * 0.03, c + UP * 0.045 + OUT * 0.03, c - AFT * 0.12 + UP * 0.040 + OUT * 0.02, c - AFT * 0.24 + UP * 0.03], 0.007, "black", sides=8)


# --- the sting ---------------------------------------------------------------------------
def sting(body, skin, side):
	f, make = F["sting"], Maker(body, side)
	s, h = f["sensor"]
	at, n = skin.inward(s, h, 0.95)
	axis = unit(n + AFT * 0.35)
	c = at + n * 0.004
	make.torus("window.sleeve", c, axis, [(-0.10, 0.075), (-0.004, 0.075), (-0.001, 0.0725), (-0.004, 0.070), (-0.10, 0.070)], "skin", 40)
	make.turned("window.ring", c, axis, [(-0.10, 0.065), (0.014, 0.065), (0.018, 0.062), (0.018, 0.034), (0.010, 0.030)], "chrome", sides=40, ends=(False, False))
	make.turned("window.lens", c, axis, [(0.010, 0.030), (0.015, 0.022), (0.018, 0.010)], "lens", sides=24, ends=(False, True))
	make.bolts("window.bolt", c + axis * 0.018, axis, 0.050, 4, 0.004, 0.002, "strut", 0.6)


# --- the hook ------------------------------------------------------------------------------
def hook():
	# The arresting hook at rest along the belly: a box of a shaft, forked at its fore end
	# round a block which swings on an upright pin, the block on the pivot across the jet
	f, rig = F["hook"], Rig(1)
	pivot = point(*f["pivot"])
	(s0, h0), (s1, h1) = f["low"]
	make = rig.add("hook", None, OUT, pivot, drive="hook", keys=[[0, 0], [1, -f["angle"]]])
	run = unit(point(s1, h1) - point(s0, h0))
	tall = np.cross(OUT, run)
	tall *= np.sign(tall[1])
	w, h = f["width"] / 2, f["height"]
	line = lambda s: point(s, h0 + (s - s0) * run[1] / run[0])      # the shaft's lower face
	c = 0.007
	section = [(-w + c, 0), (w - c, 0), (w, c), (w, h - c), (w - c, h), (-w + c, h), (-w, h - c), (-w, c)]
	at = lambda s, k=1.0: [line(s) + tall * (h / 2 + (y - h / 2) * k) + OUT * z * k for z, y in section]
	fork = f["pin"][0] + 0.15
	edges, tones = [fork], []
	for a, b in f["bands"]:
		edges += [a, b]
		tones += ["white", "black"]
	size = [1.0] * (len(edges) - 1) + [0.80]
	edges.insert(-1, edges[-2] + 0.075)
	tones.append("black")
	size.insert(-1, 0.98)
	make.rings("shaft", [at(x, k) for x, k in zip(edges, size)], lambda i, j: tones[i], smooth=False)
	pin = point(*f["pin"])
	for low, high in ((-0.012, 0.030), (h - 0.020, h + 0.006)):      # the fork's two cheeks, over and under the block
		cheek = lambda y: [line(fork + 0.004) + tall * y - OUT * w] + [line(pin[0]) + tall * y + (run * -math.cos(t) + OUT * math.sin(t)) * 0.058 for t in np.linspace(-1.25, 1.25, 13)] + [line(fork + 0.004) + tall * y + OUT * w]
		make.rings("fork", [cheek(low), cheek(high)], "white", smooth=False)
	make.turned("fork.pin", line(pin[0]) - tall * 0.016, tall, [(0, 0.024), (h + 0.028, 0.024)], "strut", sides=20)
	make.turned("fork.nut", line(pin[0]) - tall * 0.013, -tall, [(0, 0.030), (0.004, 0.030)], "white", sides=20, ends=(False, False))
	make.turned("fork.bolt", line(fork - 0.02) - OUT * 0.02, -tall, [(0.0, 0.011), (0.016, 0.011)], "strut", sides=8, ends=(False, True))
	block = lambda s, k: [line(pin[0]) * [0, 1, 0] + point(s, 0) + tall * (0.034 + (h - 0.058) * y) + OUT * z * k for z, y in ((-1, 0), (1, 0), (1, 1), (-1, 1))]
	make.rings("swivel", [block(pin[0] + 0.045, 0.030), block(pin[0], 0.044), block(pivot[0] + 0.05, 0.046)], "strut", smooth=False)
	make.turned("swivel.eye", pivot - OUT * 0.046, OUT, [(0, 0.060), (0.092, 0.060)], "strut", sides=24)
	make.turned("pivot", pivot - OUT * 0.15, OUT, [(0, 0.026), (0.30, 0.026)], "chrome", sides=20)
	end = line(f["end"]) + tall * (h / 2)
	long = (f["head"] - f["end"]) / run[0]
	c = end + tall * 0.012
	make.turned("head", c, run, [(-0.02, 0.050), (0.0, 0.066), (0.03, 0.074), (long - 0.012, 0.074), (long, 0.066), (long, 0.044)], "white", sides=28, ends=(True, False))
	make.bore("head.bore", c + run * long, run, 0.044, 0.08, "bare", 28)
	for z in (-1, 1):
		make.turned("boss", c + run * (long * 0.45) + OUT * z * 0.066, OUT * z, [(0, 0.032), (0.022, 0.032), (0.024, 0.012), (0.014, 0.010)], "white", sides=18, ends=(False, True))
	outer = [(long, -0.052), (long - 0.004, -0.095), (long - 0.035, -0.128), (long - 0.085, -0.145), (long - 0.150, -0.150)]
	inner = [(long - 0.146, -0.132), (long - 0.095, -0.120), (long - 0.068, -0.096), (long - 0.075, -0.062), (long - 0.11, -0.045)]
	rows = []
	for z, k in ((-0.105, 0.80), (-0.092, 0.94), (-0.05, 1.0), (0.05, 1.0), (0.092, 0.94), (0.105, 0.80)):
		rows.append([end + run * (long - 0.07 + (x - long + 0.07) * k) + tall * (-0.05 + (y + 0.05) * k) + OUT * z for x, y in outer + inner])
	make.rings("claw", rows, "white")
	for y in (-0.085, -0.110):
		make.block("claw.slot", end + run * (long - 0.006 - (0.016 if y < -0.1 else 0)) + tall * y, OUT * 0.055, tall * 0.006, run * 0.006, "strut", 0.003)
	# the lug the uplock holds
	base = line(20.36) + OUT * (w * 0.55) + tall * (h * 0.95)
	make.plate("uplock.lug", [base + run * a + tall * b for a, b in ((-0.11, 0.055), (-0.06, 0.062), (0.075, 0.0), (0.075, -0.03), (-0.03, -0.055), (-0.075, -0.02))], OUT * 0.030, "white")
	for a, b in ((0.045, -0.008), (-0.02, -0.030), (-0.075, 0.035)):
		make.turned("uplock.bolt", base + run * a + tall * b, OUT, [(-0.022, 0.013), (0.022, 0.013)], "strut", sides=10)
	return rig


def keel(body, skin):
	# The box under the belly between the engines, which holds the hook's pivot in its round aft end
	f, make = F["keel"], Maker(body)
	floor, wide = curved(f["floor"]), curved(f["half"])
	(fore, front), (aft, back) = f["fore"], f["aft"]      # where the floor ends and where the ends meet the belly
	top, r = -0.24, 0.012

	def layer(up, drop=0.0, inset=0.0, across=1.0):
		# The outline at a share `up` of the way from the floor to its top inside the belly, blunt
		# ahead and round behind; drop and inset take it round the floor's edge
		a, b = fore + (front - fore) * up + inset, aft + (back - aft) * up - inset
		nose, tail = 0.03 + 0.03 * up, wide(aft) * 1.05
		turn = np.linspace(0, math.pi / 2, 9)
		half = [(a + nose * (1 - math.cos(t)), math.sin(t)) for t in turn] + [(s, 1.0) for s in np.linspace(a + nose, b - tail, 26)[1:-1]] + [(b - tail * (1 - math.sin(t)), math.cos(t)) for t in turn]
		side = []
		for s, k in half:
			low = float(floor(s))
			side.append([s, low + (top - low) * up + drop, across * max(k * (float(wide(s)) + f["lean"] * (top - low) * up - inset), 0.0005)])
		return side + [[s, h, -z] for s, h, z in side[::-1]]

	rows = [layer(up) for up in (1.0, 0.75, 0.5, 0.25)] + [layer(0.0, r * (1 - math.sin(t)), r * (1 - math.cos(t))) for t in (0.0, math.pi / 6, math.pi / 3, math.pi / 2)] + [layer(0.0, 0.0, r, k) for k in (0.6, 0.2, 0.0)]
	mesh.loft(body, make.name("keel"), make.place(np.array(rows)), "skin", closed=True, inside=make.place(np.array([17.5, -0.3, 0.0])))
	low = lambda s, z=0.0: point(s, float(floor(s)), z)
	for s, z in f["lugs"]:
		for side in (-1, 1):
			c = low(s, side * z) - UP * (f["tall"] * 0.56)
			make.block("keel.lug.foot", low(s, side * z) - UP * 0.004, AFT * 0.040, OUT * 0.016, UP * 0.008, "black", 0.004)
			ring = lambda r, t: c + AFT * r * math.cos(t) * 0.80 + UP * r * math.sin(t)
			turn = np.arange(17) * math.pi / 8
			out = lambda t: f["tall"] * 0.5 / (abs(math.cos(t)) ** 1.35 + abs(math.sin(t)) ** 1.35) ** (1 / 1.35)
			grid = np.array([[ring(out(t) * k, t) + OUT * d for k, d in ((1, 0.009), (0.48, 0.009), (0.48, -0.009), (1, -0.009))] for t in turn])
			mesh.loft(body, make.name("keel.lug"), make.place(grid), "black", closed=True, smooth=False)
	a, b, z = f["groove"]      # the slot the hook's spring rods lie in, a dark run let into the floor
	make.rings("keel.groove", [[low(s, z + d) - UP * u for d, u in ((-k, -0.01), (-k, 0.0015), (k, 0.0015), (k, -0.01))] for s, k in ((a, 0.004), (a + 0.16, 0.020), (b, 0.028))], "black", smooth=False)
	pivot = point(*F["hook"]["pivot"])
	for side in (-1, 1):      # the pivot's cheeks and the coil springs which centre the hook
		make.block("keel.cheek", pivot + OUT * side * 0.115 + UP * 0.03, AFT * 0.075, UP * 0.095, OUT * 0.014, "strut", 0.03)
		c = pivot + OUT * side * 0.078 + AFT * 0.02
		coil = [c + AFT * (0.012 + 0.10 * k) + 0.026 * (UP * math.cos(k * 10 * math.pi) + OUT * math.sin(k * 10 * math.pi)) for k in np.linspace(0, 1, 61)]
		make.tube("keel.spring", coil, 0.0065, "black", sides=7)


def heat(body):
	# The nacelles' bare metal cut out of the skin along its measured edges: over
	# the top between the sting's shelf and the boom's shoulder, and beneath in a
	# ring and, on both sides of each engine, a panel ahead of it
	f = F["heat"]
	h0, z0 = f["axis"]
	s0, low, high = f["panel"]
	low, high = math.radians(low), math.radians(high)
	table = np.linspace(f["top"] - 0.4, PART + 0.02, 40)
	along = [nook(float(s)) for s in table]
	shelf = lambda s: np.interp(s, table, along)
	for side in (1, -1):
		def turn(q):      # from straight down toward either side
			return np.abs(np.arctan2(q[:, 2] - z0 * side, h0 - q[:, 1]))

		def near(m, _):
			q = back(m)
			return (np.hypot(q[:, 2] - z0 * side, q[:, 1] - h0) < f["reach"]) & (q[:, 0] > min(s0, f["top"]) - 0.3) & (q[:, 0] < PART + 0.01) & (np.abs(q[:, 2]) > 0.3)

		def under(v):     # beneath, to the boom's underside outboard and the belly's inboard
			q = back(v)
			return q[:, 1] - np.where(q[:, 2] * side > z0, BOOM_LOW(q[:, 0]) + 0.012, f["belly"])

		some, rest = mesh.chosen(body, near)
		some, plain = mesh.chosen(some, lambda m, _: np.isin(np.array(some.finishes), ("skin", "metal")))
		out, bare = [rest], []
		lower, upper = mesh.clip(some, lambda v: back(v)[:, 1] - f["divide"])
		for field in (lambda v: f["top"] - back(v)[:, 0], lambda v: back(v)[:, 2] * side - CREASE(back(v)[:, 0]) + 0.003, lambda v: shelf(back(v)[:, 0]) + 0.003 - back(v)[:, 2] * side):
			upper, off = mesh.clip(upper, field)
			out.append(off)
		lower, off = mesh.clip(lower, under)
		out.append(off)
		aft, lower = mesh.clip(lower, lambda v: f["ring"] - back(v)[:, 0])
		def fore(v):      # its front edge, clipped at the corner under the tunnel's roof
			q = back(v)
			return s0 - q[:, 0] + np.where(q[:, 2] * side < z0, np.maximum(q[:, 1] - f["clip"][0], 0) * f["clip"][1], 0)

		def over(v):      # its upper edge outboard; inboard it runs on up to the belly
			q = back(v)
			return np.where(q[:, 2] * side > z0, turn(q) - high, -1.0)

		for field in (fore, lambda v: low - turn(back(v)), over):
			lower, off = mesh.clip(lower, field)
			out.append(off)
		for piece, finish in [(p, "skin") for p in out[1:]] + [(p, "metal") for p in (upper, aft, lower)]:
			piece.finishes = [finish] * len(piece.faces)
		body = mesh.joining(*out, plain, upper, aft, lower)
	return body


def uplock(body, skin):
	# What holds the hook up, under the sting
	make = Maker(body)
	at, n = skin.up(20.24, 0.05)
	make.block("uplock.base", at + n * 0.012, AFT * 0.07, OUT * 0.035, n * 0.016, "strut", 0.008)
	make.block("uplock.jaw", at + n * 0.05 + AFT * 0.02, AFT * 0.035 + n * 0.02, OUT * 0.018, n * 0.028, "black", 0.008)
	make.tube("uplock.jack", [at + n * 0.02 - AFT * 0.05, at + n * 0.13 - AFT * 0.075], [0.016, 0.018], "strut", sides=12)
	make.turned("uplock.cap", at + n * 0.02 + AFT * 0.055, n, [(0, 0.014), (0.03, 0.014), (0.034, 0.008)], "orange", sides=12, ends=(False, True))


def notch(body, side):
	# (the skin with it cut): the opening in the body's face at the slat's end, and the bracket in it
	f = F["notch"]
	(fore, aft), (low, top) = f["stations"], f["heights"]
	near = lambda m, _: (np.abs(back(m)[:, 2] - f["side"] * side) < 0.09) & (np.abs(back(m)[:, 0] - (fore + aft) / 2) < 0.2) & (np.abs(back(m)[:, 1]) < 0.2)
	panel, rest = mesh.window(body, [(fore, low), (aft + 0.004, low), (aft, top - 0.008), (fore, top)], lambda v: back(v)[:, [0, 1]], near)
	panel = mesh.stitched(panel)
	chain = np.array(panel.vertices)[max(mesh.rims(panel), key=lambda c: len(c[0]))[0]]
	q = back(chain)
	floor = metres(np.stack([q[:, 0], q[:, 1], q[:, 2] - f["deep"] * side], 1))
	well = Part()
	mesh.walls(well, "notch.wall", chain, True, floor, "bay", metres([q[:, 0].mean(), q[:, 1].mean(), q[:, 2].mean() - f["deep"] * side / 2]))
	inner = {tuple(np.round(p, 6)) for p in floor}
	mesh.bridge(well, "notch.floor", lambda v: np.array([tuple(np.round(p, 6)) in inner for p in v]), [-1, 0, 0], [0, 0, 1], "black", [0, -side, 0])
	rest = mesh.joining(rest, well)
	make = Maker(rest, side)
	make.block("notch.bracket", [fore + 0.014, (low + top) / 2 - 0.022, f["side"] - 0.025], AFT * 0.012, UP * 0.016, OUT * 0.018, "duct", 0.004)
	return rest


# --- the speedbrake ---------------------------------------------------------------------------
def speedbrake(body, skin):
	# (its rig, the skin with its bay cut): the panel on the spine, its two arms, and the jack under it
	f = F["speedbrake"]
	plan = [(s, z) for s, z in f["outline"]] + [(s, -z) for s, z in f["outline"][::-1]]
	start, z0, z1 = f["arms"]
	flat = lambda v: back(v)[:, [0, 2]]
	near = lambda m, _: (back(m)[:, 1] > 0.3) & (np.abs(back(m)[:, 2]) < 0.75) & (back(m)[:, 0] > start - 0.4) & (back(m)[:, 0] < f["outline"][-1][0] + 0.4) & np.array([w == "skin" for w in body.finishes])
	panel, rest = mesh.window(body, plan, flat, near)
	pieces = [panel]
	for side in (1, -1):
		join = f["outline"][0][0]
		strip = [(start, z0 * side), (join, z0 * side), (join, z1 * side), (start, z1 * side)]
		body = rest
		one, rest = mesh.window(rest, strip, flat, near)
		pieces.append(one)
	pieces = [mesh.stitched(p) for p in pieces]
	inside = lambda p: "green" if p[0] > 11.75 else "bay"
	floor = curved([(9.76, 0.56), (10.4, 0.50), (11.2, 0.40), (12.0, 0.33), (12.65, 0.27)])
	# one hole under the panel and its arms: walls down from its edge, and a floor that runs on under them
	join, reach = f["outline"][0][0], curved([(s, z) for s, z in f["outline"]])
	sunk = lambda s, z: 0.62 if s < join - 0.001 else min(float(floor(s)), skin.down(s, z)[0][1] - 0.05)
	hole = mesh.stitched(mesh.joining(*pieces))
	chain = np.array(hole.vertices)[max(mesh.rims(hole), key=lambda c: len(c[0]))[0]]
	q = back(chain)
	well = Part()
	def foot(s, h, z):      # the lip's foot, square to the skin; at the hinge it stands back under the skin, for the arms' ends to turn, and beside the arms it stops short of them
		if s < start + 0.002:
			return [s - 0.05, h - 0.018, z]
		normal, beside_ = skin.down(s, z)[1], s < join - 0.001 or s < join + 0.001 and abs(z) > z0 - 0.001
		w = shape.ease(s, 9.38, 9.44) if beside_ else 1.0      # straight down about the hinge, where the arm's fore end dips as it swings
		return np.array([s, h, z]) - unit(UP + (normal - UP) * w) * (0.018 - 0.007 * w if beside_ else 0.020)
	feet = np.array([foot(*p) for p in q])
	mesh.walls(well, "speedbrake.bay.lip", chain, True, metres(feet), "skin", metres([11.0, 0.5, 0.0]))      # the skin's paint to the lip's foot
	# the ledge the panel shuts on, along its sides and its aft edge: without it the crack round the shut panel looks straight into the bay
	along = (q[:, 0] > join + 0.001) | (np.abs(q[:, 2]) > z1 + 0.002)
	first = next(k for k in range(len(q)) if along[k] and not along[k - 1])
	run = [(first + k) % len(q) for k in range(-1, int(along.sum()) + 1)]      # from the corner before it to the one after, where it has no width
	assert along[run[1:-1]].all(), "the ledge's run is broken"
	brink = feet.copy()
	for k in run[1:-1]:
		aside = unit(np.cross(skin.down(q[k][0], q[k][2])[1], feet[(k + 1) % len(q)] - feet[k - 1]))
		brink[k] = feet[k] + aside * 0.008 * np.sign(aside @ (np.array([11.2, 0.6, 0.0]) - feet[k]))
	mesh.walls(well, "speedbrake.bay.ledge", metres(feet[run]), False, metres(brink[run]), "bay", metres([11.2, 3.0, 0.0]))
	mesh.walls(well, "speedbrake.bay.wall", metres(brink), True, metres([[f_[0], sunk(s, z) - 0.02 - (0.08 if s < join + 0.001 else 0), z] for f_, (s, _, z) in zip(feet, q)]), lambda i, j: inside(q[j % len(q)]), metres([11.0, 0.5, 0.0]))
	rows = np.array([[[s, sunk(max(s, join), min(abs(k), 0.99) * float(reach(s)) * np.sign(k)), k * float(reach(s))] for k in (-1.02, -0.8, -0.4, 0, 0.4, 0.8, 1.02)] for s in np.linspace(join - 0.004, f["outline"][-1][0] + 0.004, 24)])
	mesh.loft(well, "speedbrake.bay.floor", metres(rows), lambda i, j: inside(rows[i, j]), facing=[0, 0, 1])
	for side in (1, -1):      # the arms' slots, their floors a step above the bay's
		step = [[[s, h, z * side] for z in (z0 - 0.004, z1 + 0.004)] for s, h in ((start - 0.004, 0.62), (join, 0.62), (join, 0.52))]
		mesh.loft(well, f"speedbrake.arm.floor.{side}", metres(np.array(step)), "bay", facing=[-0.3, 0, 1], smooth=False)
	rest = mesh.joining(rest, well)
	make = Maker(rest)
	for side in (1, -1):      # the bay's fore wall carried on to each arm, or the slot looks in under the whole panel
		high = lambda z: skin.down(join, z * side)[0][1] - 0.0225
		make.rings("speedbrake.bay.tab", [[[s, high(z) - low, z * side] for s, z in ((join + 0.001, z0 - 0.012), (join + 0.001, z0 + 0.011), (join + 0.005, z0 + 0.011), (join + 0.005, z0 - 0.012))] for low in (0, 0.12)], "bay", smooth=False, tip="bay")
	make.rings("speedbrake.cover", [[[s, 0.40 + (top - 0.40) * math.sin(t) ** 0.7, wide * math.cos(t)] for t in np.linspace(0, math.pi, 15)] for s, top, wide in ((9.80, 0.76, 0.27), (10.08, 0.765, 0.27), (10.24, 0.72, 0.25), (10.32, 0.60, 0.20))], "frame")
	rig = Rig(1)
	hinge = point(*f["hinge"])
	make = rig.add("speedbrake", None, OUT, hinge, drive="speedbrake", keys=[[0, 0], [1, f["angle"]]])
	door = make.part
	shrink, beside = 0.004, 0.002      # the cracks at its ends and along its sides
	inner = [(s + (shrink if k == 0 else -shrink if k == 2 else 0), z - beside) for k, (s, z) in enumerate(f["outline"])]
	inner = inner + [(s, -z) for s, z in inner[::-1]]
	every = lambda m, _: np.ones(len(m), bool)
	cuts = [(pieces[0], inner)]
	for piece, side in zip(pieces[1:], (1, -1)):
		cuts.append((piece, [(start + shrink, (z0 + 0.0045) * side), (f["outline"][0][0] + 0.02, (z0 + 0.0045) * side), (f["outline"][0][0] + 0.02, (z1 - beside) * side), (start + shrink, (z1 - beside) * side)]))
	for k, (piece, edge) in enumerate(cuts):
		leaf_ = mesh.thick(mesh.stitched(mesh.window(piece, edge, flat, every)[0]), f"speedbrake.leaf.{k}", 0.005 if k else 0.016, "red", "skin")      # the arms' skins thin: a thick one's edge, square to the sloping skin, leans under the slot's and catches it as it swings
		door.__dict__.update(mesh.joining(door, leaf_).__dict__)
	under = lambda s, z, d=0.016: skin.down(s, z)[0] - skin.down(s, z)[1] * d
	stations = np.linspace(9.83, 12.62, 20)      # from the first rib: nearer the front, the arms' slots show their ends
	for z, wide, deep in ((lambda s: float(reach(s)) - 0.03, 0.035, 0.055), (lambda s: 0.13, 0.035, 0.07)):      # the edges' and the middle channel's frames
		for side in (1, -1):
			line = np.array([under(s, z(s) * side) for s in stations])
			rib(make, "speedbrake.frame", line, [-skin.down(s, z(s) * side)[1] for s in stations], wide, deep, "red")
	for s in (9.82, 10.35, 10.75, 11.35, 11.9, 12.61):      # the first far enough in that the arms' slots do not show it
		span = np.linspace(-float(reach(s)) + 0.03, float(reach(s)) - 0.03, 13)
		if 10.0 < s < 11.6:      # the jack's channel stays open
			span = np.concatenate([span[span > 0.12]])
			for side in (1, -1):
				rib(make, "speedbrake.rib", [under(s, z * side) for z in span], [-skin.down(s, z * side)[1] for z in span], 0.02, 0.045, "red")
		else:
			rib(make, "speedbrake.rib", [under(s, z) for z in span], [-skin.down(s, z)[1] for z in span], 0.02, 0.045, "red")
	for side in (1, -1):      # the arms down to the hinge
		z = (z0 + z1) / 2 * side
		tops = [[np.array([s, skin.down(s, z + 0.022 * k)[0][1] - 0.006, z + 0.022 * k]) for k in (-1, 1)] for s in (*np.linspace(start + 0.02, 9.76, 8), 9.95)]      # each corner under the skin over it, which slopes across them
		rows = [[*t, t[1] - UP * 0.026, *([p[0], min(q[1] for q in t) - float(np.interp(p[0], [start + 0.02, 9.5, 9.76, 9.95], [0.075, 0.10, 0.10, 0.05])), p[2]] for p in t[::-1]), t[0] - UP * 0.026] for t in tops]
		make.rings("speedbrake.arm", rows, lambda i, j: "skin" if j == 0 or i < 2 or i < 7 and j in (1, 5) else "green", smooth=False, tip="green")      # green from 26 mm down, so that the shut panel's crack shows none, and from the hinge on, which stays under the skin
		make.turned("speedbrake.pin", [hinge[0], hinge[1], z - 0.04], OUT, [(0, 0.026), (0.08, 0.026)], "strut", sides=16)
	# the jack: its body turns on the bay's floor, its rod slides out of it to the leaf
	base = point(*f["actuator"])
	s, below = f["eye"]
	eye = skin.down(s, 0.0)[0] * [1, 1, 0] - UP * below
	run, reach_ = unit(eye - base), float(np.linalg.norm(eye - base))
	drives = np.linspace(0, 1, 13)
	turns, slides = [], []
	for u in drives:
		a = f["angle"] * u      # the leaf's aft end rises
		d = eye - hinge
		at = hinge + [d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a), 0]
		way = at - base
		turns.append(math.atan2(run[0] * way[1] - run[1] * way[0], run[:2] @ way[:2]))
		slides.append(float(np.linalg.norm(way)) - reach_)
	make = rig.add("speedbrake_actuator", None, OUT, base, drive="speedbrake", keys=[[u, v] for u, v in zip(drives, turns)])
	over = np.cross(run, OUT)
	make.turned("jack.eye", base - OUT * 0.03, OUT, [(0, 0.045), (0.06, 0.045)], "bare", sides=20)
	make.tube("jack.body", [base, base + run * 0.08, base + run * 0.10, base + run * (reach_ - 0.13)], [0.034, 0.040, 0.044, 0.044], "skin", sides=20)
	make.turned("jack.collar", base + run * (reach_ - 0.13), run, [(-0.02, 0.050), (0.03, 0.050), (0.04, 0.036)], "skin", sides=20)
	make = rig.add("speedbrake_rod", "speedbrake_actuator", run, base, drive="speedbrake", keys=[[u, v] for u, v in zip(drives, slides)], motion="slide")
	make.tube("jack.rod", [base + run * 0.14, base + run * (reach_ - 0.02)], 0.026, "chrome", sides=18)
	make.turned("jack.rod.eye", eye - OUT * 0.025, OUT, [(0, 0.036), (0.05, 0.036)], "strut", sides=18)
	make = Maker(rest)
	for side in (1, -1):
		make.plate("jack.lug", [base + [x, y, 0.045 * side] for x, y in ((-0.07, -0.10), (0.08, -0.10), (0.03, 0.04), (-0.03, 0.04))], OUT * 0.018, "green")
	return rig, rest


# --- the refuelling probe --------------------------------------------------------------------------
def probe(body, skin):
	# (its rig, the skin with its slot cut): the head lies in a slot to port with its
	# nose showing, and slides out on a strut with the slot's after cover on it.
	# `skin` is the starboard side's, which the port one mirrors ahead of the wing
	f = F["probe"]
	line = np.array(f["line"])
	outline = [(s, h + r) for s, h, r in line] + [(s, h - r) for s, h, r in line[::-1][1:-1]]
	flat = lambda v: back(v)[:, :2]
	near = lambda m, _: (back(m)[:, 2] < -0.2) & (back(m)[:, 1] > 0.15) & (back(m)[:, 0] > 3.0) & (back(m)[:, 0] < 4.6) & np.array([w == "skin" for w in body.finishes])
	panel, rest = mesh.window(body, outline, flat, near)
	panel = mesh.stitched(panel)
	middle = lambda s: skin.inward(s, float(np.interp(s, line[:, 0], line[:, 1])))
	n = unit(middle(3.9)[1])
	k = np.array([1, 1, -1])
	chain = back(np.array(panel.vertices)[max(mesh.rims(panel), key=lambda c: len(c[0]))[0]])
	depth = np.interp(chain[:, 0], [3.33, 3.45, 3.6], [0.09, 0.13, 0.15])[:, None]
	floor = chain - n * k * depth
	centre = (chain.mean(0) + floor.mean(0)) / 2
	mesh.walls(rest, "probe.slot", metres(chain), True, metres(floor), "bay", metres(centre))
	mesh.cap(rest, "probe.floor", metres(floor), "bay", metres(centre - n * k))
	rig = Rig(-1)
	way = unit(n + AFT * 0.16)
	make = rig.add("probe", None, way, [4.03, *middle(4.03)[0][1:]], drive="probe", keys=[[0, 0], [1, f["travel"]]], motion="slide")
	cover = mesh.clip(panel, lambda v: f["cover"] + 0.003 - back(v)[:, 0])[0]
	small = lambda c: [(s, h + r * 0.965) for s, h, r in line if s >= f["cover"]] + [(s, h - r * 0.965) for s, h, r in line[::-1][1:] if s >= f["cover"]]
	cover = mesh.window(cover, small(0), flat, lambda m, _: np.ones(len(m), bool))[0]
	make.part.__dict__.update(mesh.thick(mesh.stitched(cover), "probe.cover", 0.010, "bay", "skin").__dict__)
	tip, tail = middle(3.375)[0] - n * 0.052, middle(4.02)[0] - n * 0.066
	run = unit(tail - tip)
	long = float(np.linalg.norm(tail - tip))
	make.turned("probe.nose", tip, run, [(0, 0.006), (0.03, 0.017), (0.055, 0.024), (0.062, 0.0255), (0.066, 0.029), (0.092, 0.030)], "white", sides=24, ends=(True, False))
	make.turned("probe.head", tip, run, [(0.092, 0.030), (0.094, 0.034), (0.17, 0.036), (0.172, 0.040), (0.30, 0.040), (0.302, 0.043)], "strut", sides=24, ends=(False, False))
	make.turned("probe.ring", tip, run, [(0.302, 0.043), (0.304, 0.045), (0.322, 0.045), (0.324, 0.042)], "chrome", sides=24, ends=(False, False))
	make.turned("probe.body", tip, run, [(0.324, 0.042), (long - 0.08, 0.042), (long - 0.06, 0.050), (long + 0.04, 0.050), (long + 0.06, 0.036)], "strut", sides=24, ends=(False, True))
	make.block("probe.saddle", (tail + middle(4.0)[0]) / 2 - run * 0.02, run * 0.11, np.cross(run, n) * 0.026, n * 0.028, "strut", 0.01)
	make.tube("probe.strut", [tail, tail - way * (f["travel"] + 0.10)], 0.036, "strut", sides=20)
	make = Maker(rest, -1)
	make.torus("probe.collar", middle(4.03)[0] - way * 0.145, way, [(-0.02, 0.037), (-0.02, 0.056), (0.012, 0.056), (0.012, 0.037)], "strut", 24)
	return rig, rest


def fit(body):
	# Everything on or in the skin: (the skin, [rigs of what moves])
	finished(body, lambda q: (q[:, 0] > F["sting"]["cone"]) & (np.abs(q[:, 2]) < 0.5), "radome")
	body = heat(body)
	skin = Skin(body)
	rigs = [hook()]
	rig, body = speedbrake(body, skin)
	rigs.append(rig)
	rig, body = probe(body, skin)
	rigs.append(rig)
	gun(body, skin)
	louvres(body, skin, skin)
	nose(body, skin)
	belly(body, skin)
	rigs.append(sensor(body, skin))
	spine(body, skin)
	strips(body, skin)
	uplock(body, skin)
	keel(body, skin)
	for side in (1, -1):
		body = notch(body, side)
		scoop(body, side)
		intake(body, skin, side)
		latch(body, skin, side)
		sting(body, skin, side)
	return body, rigs
