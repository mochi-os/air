# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-35's body behind its last ring, round the engines: the housings' toothed
# ends, the plates under them and the nozzles. In the facts' frame (metres aft of
# the nose tip, up, out), starboard. numpy only.
import math

import numpy as np

import airframe
import surfaces
from airframe import FACTS, curved

Z = FACTS["nozzle"]
F = FACTS["hook"]["fairing"]
END = 15.3         # the body's last ring


def round_(s, r, turn):
	# Points about the nozzle's axis: a turn of 0 at the top, going to starboard
	up, out = Z["middle"]
	return np.stack(np.broadcast_arrays(np.asarray(s, float), up + r * np.cos(turn), out + r * np.sin(turn)), -1)


def housing(count):
	# The engine housing's outline where the body's skin ends: (out, up), from the top round to starboard
	t = np.arange(count) * 2 * math.pi / count
	return round_(END, Z["radius"][0] + 0.004, t)[:, [2, 1]]


def reshaped(grid):
	# The cowl's half skin drawn onto the engines' housings over its last half metre, where it runs beside them
	out = np.array(grid, float)
	up, side = Z["middle"]
	r = Z["radius"][0] + 0.004
	k = np.clip((out[..., 0] - (END - 0.6)) / 0.6, 0, 1)
	k = k * k * (3 - 2 * k)
	d = out[..., 1:] - [up, side]
	away = np.linalg.norm(d, axis=-1)
	off = away - r
	near = np.clip((0.075 - off) / 0.035, 0, 1)             # beside the housing: all the way; off it on a boom or between: not at all
	near = near * near * (3 - 2 * near)
	move = -off * near * k / np.maximum(away, 1e-9)
	out[..., 1:] += d * move[..., None]
	return shelf(shoulder(valley(out)))


def eased(v, *stops):
	# A smooth rise from 0 to 1 between two places, and as smooth a fall between two more
	a, b, c, d = stops
	rise, fall = np.clip((v - a) / (b - a), 0, 1), np.clip((d - v) / (d - c), 0, 1)
	return rise * rise * (3 - 2 * rise) * fall * fall * (3 - 2 * fall)


def through(places, values, at):
	# Values at a table's places (its last axis) read smoothly between them: a cubic through each, its slope the neighbours' own
	places, at = np.asarray(places, float), np.clip(at, places[0], places[-1])
	slope = np.gradient(values, places, axis=-1)
	i = np.clip(np.searchsorted(places, at, "right") - 1, 0, len(places) - 2)
	h = places[i + 1] - places[i]
	t = (at - places[i]) / h
	take = lambda a, k: np.take_along_axis(np.broadcast_to(a, np.shape(at) + a.shape[-1:]), k[..., None], -1)[..., 0]
	return (2 * t**3 - 3 * t**2 + 1) * take(values, i) + (t**3 - 2 * t**2 + t) * h * take(slope, i) + (3 * t**2 - 2 * t**3) * take(values, i + 1) + (t**3 - t**2) * h * take(slope, i + 1)


def hump(s, up, z, edge):
	# How far the skin over the intake stands above the section the body's lines draw, at stations and that section's heights
	# and places out, the cowl's edge standing at `edge`: nothing where the hull hands over to the cowl along the intake's
	# lips, at the edge, by the body's side and from the aft end on
	f = FACTS["shoulder"]
	lip = airframe.lip(z, up)
	along, over = np.clip((s - lip) / (f["end"] - lip), 0, 1), np.clip((z - f["inner"]) / (edge - f["inner"]), 0, 1)
	rows = np.stack([through(f["over"], np.array(row, float), over) for row in f["high"]], -1)
	return through(f["along"], rows, along) / 1000


def shoulder(grid):
	# The skin over the intake, from its top lip aft: a rounded hump from the body's side out to the cowl's edge. The columns
	# from the edge in to the chine's corner are laid closer together toward the edge, where it turns most
	f = FACTS["shoulder"]
	out = np.array(grid, float)
	at = airframe.slot(airframe.COWL)
	first, corner = at["edge_over"] + 3, at["chine"] - 3
	t = np.linspace(0, 1, corner - first + 1)
	t = t * (f["near"] + (1 - f["near"]) * t)
	for ring in out:
		s = ring[0, 0]
		if s >= f["end"]:
			continue
		upper = ring[first:][::-1].copy()
		k = eased(s, -1, 0, *f["laid"])
		z = ring[first:, 2].copy()
		z[: len(t)] = z[: len(t)] * (1 - k) + (z[0] + (z[len(t) - 1] - z[0]) * t) * k
		ring[first : first + len(t), 1] = np.interp(z[: len(t)], upper[:, 2], upper[:, 1])
		ring[first:, 2] = z
		ring[first:, 1] += hump(s, ring[first:, 1], z, z[0])
	return out


def hollow(s, z):
	# How far the shelf between the body's side and the wing lies under the section the body's lines draw: the photos' own
	# table ahead of the fin, and from there aft the hollow beside the fin's foot, which the duct along it empties into
	f, g = FACTS["shelf"]["hollow"], FACTS["fittings"]["duct"]["trough"]
	s, z = np.broadcast_arrays(np.asarray(s, float), np.asarray(z, float))
	table = np.array(f["deep"], float) / 1000
	rows = np.stack([curved(np.stack([f["out"], r], -1))(np.clip(z, f["out"][0], f["out"][-1])) for r in table], -1)
	at, stations = np.clip(s, f["aft"][0], f["aft"][-1]), np.array(f["aft"], float)
	i = np.clip(np.searchsorted(stations, at, "right") - 1, 0, len(stations) - 2)
	t = (at - stations[i]) / (stations[i + 1] - stations[i])
	slope = np.gradient(rows, stations, axis=-1)
	slope[..., 0] = 0
	take = lambda a, k: np.take_along_axis(a, k[..., None], -1)[..., 0]
	h = stations[i + 1] - stations[i]
	ahead = (2 * t**3 - 3 * t**2 + 1) * take(rows, i) + (t**3 - 2 * t**2 + t) * h * take(slope, i) + (3 * t**2 - 2 * t**3) * take(rows, i + 1) + (t**3 - t**2) * h * take(slope, i + 1)
	a, b, c, d = g["along"]
	k = eased(s, a, b, c, d)
	return np.where(s < b, ahead * (1 - k), 0) + g["deep"] * k * eased(z, *g["across"])


def shelf(grid):
	# The shelf the fin stands on. Ahead of the fin it is one hollow from the body's side to the wing. From the fin's front
	# corner aft the boom's side stands out of the wing beside it, from a crease up to the fin's foot; inboard the hollow runs
	# on. The columns between the wing's root and the valley are laid afresh: the wing's strip, the crease, the boom's side,
	# the two sides of the fin's foot, a little inside it, and the hollow's floor
	f = FACTS["shelf"]
	out = np.array(grid, float)
	at = airframe.slot(airframe.COWL)
	first, last = at["edge_over"] + 3, at["valley"] - 2         # the last column at the wing's root, the first left at its place
	crease, foot = first + 3, first + 8
	corner, wing, gone = f["foot"][0][0], f["crease"][-1][0], f["gone"]
	high, (rise, side) = curved(f["foot"]), (curved(f["crease"], k) for k in (1, 2))
	low, (start, full) = f["foot"][0][1], f["spread"]
	for ring in out:
		s = ring[0, 0]
		if not f["hollow"]["aft"][0] < s < gone[1]:
			continue
		upper = ring[first:][::-1]
		old = lambda z: np.interp(z, upper[:, 2], upper[:, 1])
		floor = lambda z: old(z) - hollow(s, z)
		new = ring.copy()
		new[last:, 1] -= hollow(s, new[last:, 2]) * (new[last:, 1] > 0.2)
		root, join = ring[first, 2], ring[last, 2]
		if s <= corner:
			# the columns draw together toward the fin's front corner
			mid = f["foot"][0][2]
			drawn = np.concatenate([np.linspace(root, mid + 0.03, crease - first + 1)[:-1], np.linspace(mid + 0.03, mid - 0.025, foot + 2 - crease), np.linspace(mid - 0.025, join, last - foot)[1:-1]])
			k = eased(s, start, full, 99, 100)
			z = ring[first:last, 2] * (1 - k) + drawn * k
			new[first:last, 1], new[first:last, 2] = floor(z), z
			new[first] = ring[first]
		else:
			k = eased(s, 0, 1, *gone)                                        # the boom's own section comes back over its last stretch
			up = float(high(s))
			top = np.array([up, float(surfaces.face(s, up, 1))])
			bend = np.array([float(rise(s)), float(side(s))])
			if s > wing:                                                     # behind the wing the crease sinks into the boom's side
				t = eased(s, 0, 1, wing, f["fade"])
				bend[0] = bend[0] * t + float(old(bend[1])) * (1 - t)
			way = (top - bend) / np.linalg.norm(top - bend)
			half = top[1] - float(surfaces.face(s, up, 0))
			inside = min(0.012, half * 0.5)
			z = float(surfaces.face(s, low, -1))
			for _ in range(6):
				z = float(surfaces.face(s, float(floor(z)), -1))
			z += inside
			line = [np.linspace([ring[first, 1], root], bend, crease - first + 1)[:-1]]
			run = np.linspace(bend, top + way * inside, foot + 1 - crease)
			t = np.linspace(0, 1, len(run))[:, None]
			line.append(run + np.array([-way[1], way[0]]) * np.sign(way[0]) * 4 * t * (1 - t) * f["bulge"] * np.linalg.norm(top - bend))
			across = np.linspace(z, join, last - foot)[:-1]
			line.append(np.stack([floor(across), across], -1))
			new[first:last, 1:] = np.concatenate(line)
			new[:] = ring + (new - ring) * k
		ring[:] = new
	return out


def floor(s):
	# How high the hook's fairing stands along the middle line
	return np.interp(s, *np.array(F["floor"], float).T)


def valley(grid):
	# The cowl's underside between the housings: it rises off the belly's line as the housings part, and the hook's
	# fairing stands out of it, flat under its doors, its corners taken off
	out = np.array(grid, float)
	last = airframe.slot(airframe.COWL)["heel"]
	up, side = Z["middle"]
	r = Z["radius"][0] + 0.004
	flat, (wide, rise), steep = F["flat"], F["chamfer"], F["steep"]
	foot = min(np.linspace(wide, side, 4000), key=lambda z: abs(rise + steep * (z - wide) + float(floor(END)) - (up - math.sqrt(max(r * r - (z - side) ** 2, 0)))))
	low = out[:, :last]
	first = int(np.flatnonzero(low[-1, :, 2] > 0.2499)[0])
	count = int((np.abs(low[-1, :, 2] - low[-1, first, 2]) < 1e-3).sum())      # columns the intake's corner ahead leaves standing together
	goal = low[-1, :, 2].copy()
	goal[: first] = np.linspace(0, flat, first)
	goal[first : first + count] = np.where(np.arange(count) < count // 2, wide, foot)
	for ring in out:
		s = ring[0, 0]
		if s <= F["start"]:
			continue
		e = min((s - F["start"]) / (END - F["start"]), 1.0)
		e = e * e * (3 - 2 * e)
		own = ring[:last]
		beside = own[:, 2] < side
		z = own[:, 2] + (goal - own[:, 2]) * e * (goal < 0.30)
		h = np.interp(z, own[:, 2], own[:, 1])
		keel = float(floor(s)) if s > F["floor"][0][0] else own[0, 1] + (F["floor"][0][1] - own[0, 1]) * e
		fairing = keel + np.interp(z, [flat, wide], [0, rise]) + steep * np.maximum(z - wide, 0)
		drop = np.interp(side, own[:, 2], own[:, 1]) - (up - r)                 # the housing's arc, as far below its place as the belly is
		arc = up - np.sqrt(np.maximum(r * r - (np.minimum(z, side) - side) ** 2, 0)) + drop
		goal_ = np.minimum(fairing, arc)
		made = np.where(beside, h * (1 - e) + goal_ * e, h)
		made = np.where(z < flat + 1e-6, keel, np.where(z < 0.30, np.maximum(made, keel), made))
		own[:, 1], own[:, 2] = made, z
	return out


def wedge(low, high):
	# The strip between the housings, its top falling and the hook's fairing under it rising to one point: closed rings
	stations = np.unique(np.round(np.concatenate([[END], np.linspace(END + 0.04, 16.3, 24), np.linspace(16.36, 16.5, 4)]), 5))
	top = np.interp(stations, [END, 15.4, 16.4, 16.5], [high, high - 0.02, 0.140, 0.132])
	bottom = floor(stations)
	wide = np.interp(stations, *np.array(F["wide"], float).T)
	out = []
	for s, a, b, w in zip(stations, top, bottom, wide):
		one, two = min(0.012, (a - b) * 0.15), min(F["chamfer"][1], (a - b) * 0.30)      # how far its corners fall and rise
		flat = min(F["flat"], w * 0.86)
		out.append([[s, a, 0], [s, a - one, w * 0.93], [s, a - (a - b) * 0.3, w], [s, b + two, w], [s, b, flat], [s, b, 0], [s, b, -flat], [s, b + two, -w], [s, a - (a - b) * 0.3, -w], [s, a - one, -w * 0.93]])
	return np.array(out)


def saw(t, count):
	# 0 at each plate's middle, 1 where two meet
	return np.abs((t / (2 * math.pi) * count + 0.5) % 1 - 0.5) * 2


def collar():
	# The housing's end, toothed forward and aft between plates, and the ring of plates under it: closed rings of points
	n = Z["plates"]
	t = np.arange(n * 6) * 2 * math.pi / (n * 6) + math.radians(Z["turn"])
	k = saw(t - math.radians(Z["turn"]), n)
	a, b, c = Z["radius"]
	(s0, s1), (p0, p1) = Z["skin"], Z["plate"]
	end = s0 + (s1 - s0) * k                                                         # the skin reaches aft between two plates
	skin = [round_(END - 0.02, a + 0.004, t), round_(END + 0.03, a + 0.003, t), round_(end, a, t), round_(end + 0.001, a - 0.006, t)]
	back = p1 - (p1 - p0) * k
	plate = [round_(end - 0.03, a - 0.007, t), round_(end + 0.001, a - 0.007, t), round_(back, b, t), round_(back - 0.002, b - 0.005, t), round_(p0 - 0.1, b - 0.02, t)]
	return np.array(skin), np.array(plate)


def petal(k, shut=False):
	# One outer petal and the strip beside it that slides under the next: closed solids, as open as on the ground or shut
	pitch = 2 * math.pi / Z["petals"]
	turn = math.radians(Z["turn"]) + k * pitch
	s0, r0 = Z["plate"][0] - 0.05, Z["radius"][2]
	out = []
	# the petal widens aft, and the strip between two shows as a wedge that narrows
	for fore, aft, drop, thick in (((-0.34, 0.34), (-0.43, 0.43), 0.0, 0.010), ((0.28, 0.72), (0.36, 0.64), 0.016, 0.005)):
		tops, unders = [], []
		u = np.linspace(-1, 1, 9 if drop == 0 else 5)
		point = 1 - np.abs(u)
		for x in np.linspace(0, 1, 7):
			low, high = (a + (b - a) * x for a, b in zip(fore, aft))
			turnings = turn + ((low + high) / 2 + u * (high - low) / 2) * pitch
			s = s0 + (Z["tip"][0] - s0 - (0.03 if drop else 0)) * x + (Z["tip"][1] - Z["tip"][0]) * point * x
			r = r0 + (Z["shut" if shut else "open"] - r0) * x + 0.008 * math.sin(math.pi * x) - drop
			ridge = 0.004 * (1 - u * u) if drop == 0 else 0
			tops.append(round_(s, r + ridge, turnings))
			unders.append(round_(s, r - thick, turnings))
		out.append(np.array([np.vstack([a, b[::-1]]) for a, b in zip(tops, unders)]))
	return out


def inner(k, shut=False):
	# One inner petal behind the throat, and the strip beside it: closed solids, open or shut
	pitch = 2 * math.pi / Z["petals"]
	turn = math.radians(Z["turn"]) + k * pitch
	(s0, r0), s1 = Z["throat"], Z["inner_tip"]
	out = []
	for low, high, drop, thick in ((-0.40, 0.40, 0.0, 0.008), (0.30, 0.70, 0.010, 0.005)):
		u = np.linspace(-1, 1, 7 if drop == 0 else 5)
		across = turn + ((low + high) / 2 + u * (high - low) / 2) * pitch
		tip = 1 - np.abs(u)
		insides, backs = [], []
		for x in np.linspace(0, 1, 7):
			s = s0 + (s1 - s0) * x + 0.04 * tip * x
			r = r0 + (Z["inner_shut" if shut else "inner_open"] - r0) * x + drop
			insides.append(round_(s, r, across))
			backs.append(round_(s, r + thick, across))
		out.append(np.array([np.vstack([a, b[::-1]]) for a, b in zip(backs, insides)]))
	return out


def pipe():
	# Inside: from the inner petals' roots in to the throat and up the pipe, rings facing in; and the back of the space
	# between the two rows of petals
	t = np.arange(72) * 2 * math.pi / 72
	s0, r0 = Z["throat"]
	inside = [round_(s, r, t) for s, r in ((s0 + 0.02, r0 + 0.004), (s0, r0), (15.7, 0.425), (15.5, 0.45), (15.2, 0.465), (14.5, 0.47), (13.2, 0.47))]
	c = Z["radius"][2]
	shelf = [round_(s, r, t) for s, r in ((Z["plate"][0] - 0.02, c - 0.03), (Z["plate"][0] - 0.04, c - 0.05), (15.55, 0.455), (s0 - 0.02, r0 + 0.02), (s0 + 0.02, r0 + 0.012))]
	return np.array(inside), np.array(shelf)


def burner():
	# The flame holder: gutter rings, open aft, the struts that hold them and the cone in the middle: closed rings and solids
	b = FACTS["burner"]
	s, t = b["at"], np.arange(48) * 2 * math.pi / 48
	hoops = [np.array([round_(s + a, r + o, t) for a, o in ((0.0, 0.0), (0.05, w), (0.055, w - 0.004), (0.012, 0.0), (0.055, 0.004 - w), (0.05, -w))]) for r, w in b["rings"]]
	r, long = b["cone"]
	cone = np.array([round_(s - 0.10 + x, max(q, 0.002), t) for x, q in ((0, r * 0.98), (0.10, r), (0.10 + long * 0.4, r * 0.82), (0.10 + long * 0.75, r * 0.45), (0.10 + long, 0.0))])
	struts = []
	for k in range(b["struts"]):
		a = 2 * math.pi * k / b["struts"]
		struts.append(np.array([np.array([round_(s + x, q, np.array([a + y * 0.009 / q]))[0] for x, y in ((0.0, 0), (0.045, 1), (0.045, -1))]) for q in (r - 0.02, 0.465)]))
	return hoops, cone, struts
