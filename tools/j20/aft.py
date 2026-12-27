# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-20's body round the engines: the round housings standing out of the deck between them and the shelves beside
# them, and the nozzles. In the facts' frame (metres aft of the nose tip, up, out), starboard. numpy only.
import math

import numpy as np

import airframe as shape
import mesh, surfaces
from airframe import FACTS
from surfaces import line

N = FACTS["nacelle"]
Z = FACTS["nozzle"]
FROM, TO, END = 15.6, 17.3, 18.43      # where the housings start to show in the skin, where they are its shape, where it parts
STEP = FACTS["wing"]["step"][0][0]      # the flap's cove, from where the body's edge runs into the boom's
SIDE = 16.6, 17.9                      # the same for the body's side, which the star's corners show flat for longer


def ease(x):
	x = np.clip(x, 0, 1)
	return x * x * (3 - 2 * x)


def flank(s):
	# How far out the body's side stands at the crease under the wing's root
	return float(shape.curved(N["flank"]["at"], 1)(s))


def beneath(s, edge):
	# The underside from the crease at the top of the body's side out to the shelf's edge, behind the step round the foot of
	# the boom's flank: (out, up)
	f = N["flank"]
	at = lambda key, k: float(shape.curved(f[key], k)(s))
	bend = [f["bend"]] if edge[0] > f["bend"][0] + 0.03 else []
	if s > STEP:
		k = FACTS["boom"]["flank"][0]
		low, t = at("under", 2), np.clip((s - STEP) / (k[0] - STEP), 0, 1)
		start = np.array([k[2], low + (edge[1] - low) * (k[2] - 2.05) / (edge[0] - 2.05)])      # on the wing's underside
		bend = [start + (surfaces.corners(s)["flank"][::-1] - start) * t]
	return np.array([[flank(s), at("crease", 1)], [flank(s) + 0.1, at("under", 1)], [2.05, at("under", 2)], *bend, edge], float)


def housing(s, count=96):
	# The engine housing's outline at a station: (out, up). Outboard and below it swells to the body's side, whose upper
	# part goes on into the boom
	up, out, wide, high = (float(shape.curved(N["at"], k)(s)) for k in (1, 2, 3, 4))
	t = np.arange(count) * 2 * math.pi / count
	swell = np.where(np.sin(t) > 0, 1 - ease((np.cos(t) - 0.45) / 0.2), 0) * (flank(s) - out - wide)
	return np.stack([out + (wide + swell) * np.sin(t), up + high * np.cos(t)], -1)


def trimmed(s, half, at):
	# A fitted half section with its side brought to the measured one, drawn in and over to the crease at its top, and the
	# underside from there
	corner, wall, under, bilge = (at[n] for n in ("corner", "wall", "edge_under", "bilge"))
	first = N["flank"]["at"][0][0]
	w = ease((s - first) / 0.7)
	if w <= 0:
		return half
	line_ = beneath(s, half[under])
	out, k, top = half.copy(), np.arange(bilge, wall + 1), line_[0, 1]
	out[k, 0] -= float(line(N["flank"]["in"])(s)) * ease((k - bilge) / (corner - bilge))
	last = int(np.flatnonzero(half[k, 1] < top)[-1]) + bilge                               # the last column under the crease
	t = (top - out[last, 1]) / (out[last + 1, 1] - out[last, 1])
	side = np.vstack([out[corner : last + 1], out[last] + (out[last + 1] - out[last]) * t])
	side[:, 0] += (line_[0, 0] - side[-1, 0]) * share(side) ** 2
	out[corner : wall + 1] = mesh.even(side, wall - corner + 1)
	out[wall : under + 1] = spread(s, line_, under - wall)
	return half * (1 - w) + out * w


def softened(points, reach):
	# A line's bends eased over a reach, both ends and their directions kept, each point at its own share of the way along
	fine = mesh.even(points, 400)
	step = np.hypot(*(fine[1] - fine[0]))
	n = int(3 * reach / step) + 1
	kernel = np.exp(-0.5 * (np.arange(-n, n + 1) * step / reach) ** 2)
	long = np.vstack([2 * fine[0] - fine[n:0:-1], fine, 2 * fine[-1] - fine[-2 : -n - 2 : -1]])
	eased = np.stack([np.convolve(long[:, k], kernel / kernel.sum(), "valid") for k in (0, 1)], -1)
	run, at = share(eased), share(points)
	return np.stack([np.interp(at, run, eased[:, k]) for k in (0, 1)], -1)


def spread(s, line_, count):
	# The underside's points for so many columns and one: half of them out to its ridge, half from there to the edge, behind the
	# step cut as the boom's are
	k = count // 2
	outer = [mesh.even(line_[2:], count - k + 1)[1:]]
	if s > STEP:
		(_, flat), (_, side) = surfaces.FLOOR[1:]
		outer = [mesh.even(line_[2:4], flat + 1)[1:], mesh.even(line_[3:], side + 1)[1:]]
	return np.vstack([mesh.even(line_[:3], k + 1), *outer])


def edged(s, half, at):
	# Behind the step a half section's edge runs into the boom's steep outer face
	under, over = at["edge_under"], at["edge_over"]
	if s < STEP - 1e-6:
		return half
	c = surfaces.corners(s)
	t = np.clip((s - STEP) / (FACTS["boom"]["outer"][0][0] - STEP), 0, 1)
	low, high = (half[k] * (1 - t) + c[n][::-1] * t for k, n in ((under, "outer"), (over, "shoulder")))
	out, middle = half.copy(), (under + over) // 2
	out[under:middle], out[middle : over + 1] = low, high
	for k, share_ in zip((middle - 1, middle, middle + 1), surfaces.STEEP):
		out[k] = low + (high - low) * share_
	return out


def topped(s, line_, count):
	# The columns over the top, from the edge to the shelf's inner end: the boom's corners, those of the fairing's foot on the
	# line and its top over it, then even runs. line_: the top from the edge on
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line_, axis=0), axis=1))])
	fine = np.linspace(0, run[-1], 2400)
	dense = np.stack([np.interp(fine, run, line_[:, k]) for k in (0, 1)], -1)
	c = {n: v[::-1] for n, v in surfaces.corners(s).items()}
	arc = {n: float(fine[np.hypot(*(dense - c[n]).T).argmin()]) for n in ("fairing_outer", "fairing_near", "fairing_inner", "fairing_far", "high")}
	on = lambda r: np.array([np.interp(r, run, line_[:, k]) for k in (0, 1)])
	out = [line_[0], on(arc["fairing_outer"])]
	for n in ("fairing_top", "fairing_back"):
		level = dense[np.abs(dense[:, 0] - c[n][0]).argmin(), 1]
		out.append(np.array([c[n][0], max(c[n][1], level)]))
	foot = on(arc["fairing_inner"])
	out += [foot + (out[-1] - foot) * min(0.015 / max(np.hypot(*(out[-1] - foot)), 1e-9), 0.5), foot]
	out += [on(r) for r in np.linspace(arc["fairing_far"], arc["high"], count + 1 - len(out))]
	if s > END - 1e-6:      # the boom goes on from these
		out = surfaces.boom([s])[0][1 + len(surfaces.STEEP) :][: count + 2, :0:-1]
		out = np.delete(out, 1, 0)      # its brow, one with its shoulder here
	return np.array(out), arc["high"]


def runs(half):
	# A fitted half section's top and bottom, each a height at a distance out, from the middle line to its widest
	k = int(half[:, 0].argmax())
	top, low = half[k:][::-1], half[: k + 1]
	return (lambda z: np.interp(z, top[:, 0], top[:, 1])), (lambda z: np.interp(z, low[:, 0], low[:, 1]))


def valley(s, half):
	# The skin between the housings, above and below, out to their crests: the fitted section by the middle line, drawn onto
	# the housing on the way out. The one below keeps a level floor between two edges. (out, top, bottom)
	v = N["valley"]
	up, out, wide, high = (float(shape.curved(N["at"], k)(s)) for k in (1, 2, 3, 4))
	top, low = runs(half)
	z = np.linspace(0, out, 41)
	arc = high * np.sqrt(np.maximum(1 - ((z - out) / wide) ** 2, 0))
	w = ease((z - v["own"]) / (out - v["own"]))
	floor = np.where(z < v["own"], np.clip((z - v["floor"]) / (v["own"] - v["floor"]), 0, 1) * v["own"], z)
	return z, top(z) * (1 - w) + (up + arc) * w, low(floor) * (1 - w) + (up - arc) * w


def union(s, half, edge):
	# The section at a station: the housings and the valley between them, which is its shape below; and with the shelf outboard,
	# its corners filled, which is its shape above. half: the fitted half section there, keel to spine; edge: the shelf's
	# outer edge, its foot and its top. The fairing under the fin is laid on after (topped)
	z, top, low = valley(s, half)
	round_ = np.concatenate([np.stack([z, low], -1), np.stack([z, top], -1)[::-1]])
	deck = np.concatenate([round_, round_[::-1] * [-1, 1]])
	c = {n: v[::-1] for n, v in surfaces.corners(s).items()}
	high, low = c["high"], edge[0][1]
	shelf = [(0.8, high[1] + 0.05), tuple(high), tuple(c["fairing_inner"]), tuple(c["fairing_outer"]), tuple(edge[1]), tuple(edge[0]), (1.45, low), (0.8, low)]
	return mesh.joined([([housing(s), deck], 0.02)]), mesh.joined([([housing(s), deck], 0.02), ([shelf], float(line(N["fillet"])(s)))])


def share(points):
	# How far along a line each of its points lies, 0 to 1
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
	return run / run[-1]


def pinned(half, target, pins):
	# The target line's points for each column of a half section: at the pins (column, place) the line's nearest point, and
	# between two pins by the columns' own spacing
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(target, axis=0), axis=1))])
	fine = np.linspace(0, run[-1], 1200)
	dense = np.stack([np.interp(fine, run, target[:, k]) for k in (0, 1)], -1)
	own = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(half, axis=0), axis=1))])
	known = [(0, 0.0)]
	for column, place in pins:
		known.append((column, float(fine[np.hypot(*(dense - place).T).argmin()])))
	known.append((len(half) - 1, run[-1]))
	at = np.interp(own, [own[c] for c, _ in known], [r for _, r in known])
	return np.stack([np.interp(at, run, target[:, k]) for k in (0, 1)], -1)


def reshaped(grid, at):
	# The cowl's half skin with the housings in it: each ring behind FROM is drawn onto the union, more and more until TO.
	# at: the columns of the named corners. The boom's corners each keep a column, so its creases run true
	out = grid.copy()
	under, over, wall, chine, bilge, corner = (at[n] for n in ("edge_under", "edge_over", "wall", "chine", "bilge", "corner"))
	foot = (wall + under) // 2
	for i, s in enumerate(grid[:, 0, 0]):
		w = float(ease((s - FROM) / (TO - FROM)))
		half = trimmed(float(s), edged(float(s), grid[i][:, [2, 1]], at), at)
		new = half
		if w > 0:
			below, above = (ring[::-1] for ring in union(float(s), half, (half[under], half[over])))      # keel to spine
			line_ = beneath(float(s), half[under])
			cut = [int(np.hypot(*(ring - place).T).argmin()) for ring, place in ((below, line_[0]), (above, half[over]))]
			low = np.vstack([pinned(half[: wall + 1], np.vstack([below[: cut[0]], line_[:1]]), []), spread(float(s), line_, under - wall)[1:]])
			over_ = np.vstack([half[over], above[cut[1] + 1 :]])
			top, past = topped(float(s), over_, chine - over)
			run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(over_, axis=0), axis=1))])
			high = pinned(half[chine:], np.vstack([top[-1:], over_[run > past + 1e-6]]), [])
			new = np.vstack([low, half[under + 1 : over], top, high[1:]])
			new[0, 0] = new[-1, 0] = 0
		# the side goes over to the housing later than the rest: from the bilge up to the wall and off again under the wing
		k = np.arange(len(half))
		side = np.where(k <= wall, ease((k - bilge + 6) / (corner - bilge + 6)), 1 - ease((k - wall) / (foot - wall)))
		w = (w + (float(ease((s - SIDE[0]) / (SIDE[1] - SIDE[0]))) - w) * side)[:, None]
		mixed = half * (1 - w) + new * w
		reach = 0.07 * float(ease((s - SIDE[0] + 0.5) / 0.5) * ease((SIDE[1] + 0.4 - s) / 0.5))
		if reach > 0.004:
			mixed[at["belly"] : wall + 1] = softened(mixed[at["belly"] : wall + 1], reach)
		out[i][:, 2], out[i][:, 1] = mixed[:, 0], mixed[:, 1]
	return out


def wedge(last):
	# The valley carried on behind the skin's end: its floor above and below run together to a point between the nozzles, its
	# sides lying on the housings, then parting from the last tooth in to the point. last: the skin's last half section
	f = N["wedge"]
	half = last[:, [2, 1]]
	k = int(half[:, 0].argmax())
	crest = float(shape.curved(N["at"], 2)(END))
	above, below = (r[r[:, 0] <= crest] for r in (half[k:][::-1], half[: k + 1]))
	tip, (tooth, out) = f["tip"], f["tooth"]
	rings = []
	for s in np.concatenate([[END], np.arange(18.46, tooth, 0.04), np.linspace(tooth, tip[0], 8)]):
		up, middle_, wide, high = (float(shape.curved(N["at"], n)(min(s, Z["skin_end"]))) for n in (1, 2, 3, 4))
		edge = max(out * (tip[0] - s) / (tip[0] - tooth), 0.003) if s > tooth else crest
		x, length = s - END, tip[0] - END
		sheets = []
		for run, sign, end, slope in ((above, 1, tip[1], f["slope"][0]), (below, -1, tip[2], f["slope"][1])):
			floor = run[0, 1]
			fall = slope * x + (end - floor - slope * length) * (x / length) ** 2
			z = np.linspace(0, crest, 400)
			lies = sign * (np.interp(z, run[:, 0], run[:, 1]) + fall)
			arc = sign * up + high * np.sqrt(np.maximum(1 - ((z - middle_) / wide) ** 2, 0))
			soft = f["soft"] * ease(x / 0.12)
			gap = np.where(z > middle_ - wide, lies - arc, 9.0)
			near = np.clip(0.5 + gap / max(2 * soft, 1e-6), 0, 1)
			eased = np.where(near < 1, lies * near + arc * (1 - near) + soft * near * (1 - near), lies)      # eased onto the housing
			in_ = np.flatnonzero(gap < -soft)
			far = crest
			if x > 0 and len(in_):
				n = in_[0]
				far = float(np.interp(0, [-gap[n - 1] - soft, -gap[n] - soft], [z[n - 1], z[n]]))
			keep = min(N["valley"]["own"], far)               # the columns by the middle line stay where they are, and run the edges true
			own = run[:, 0]
			own = np.where(own < keep, own, keep + (own - keep) * (far - keep) / max(run[-1, 0] - keep, 1e-6)) if x > 0 else own
			own = np.minimum(own, edge)
			lies = np.interp(own, z, eased) if x > 0 else sign * run[:, 1]
			lies[-1] -= f["sunk"] if 0 < x and far < edge else 0
			sheets.append(np.stack([own, sign * lies], -1))
		(zt, yt), (zb, yb) = sheets[0][-1], sheets[1][-1]
		u = np.linspace(yt, yb, 11)[1:-1]
		wall = middle_ - wide * np.sqrt(np.maximum(1 - ((u - up) / high) ** 2, 0)) + 0.012 - 0.02 * ease((s - 18.78) / 0.1)
		side = np.stack([np.minimum(wall, np.linspace(zt, zb, 11)[1:-1]) if s > tooth else wall, u], -1)
		line_ = np.concatenate([sheets[0], side, sheets[1][::-1]])
		ring = np.concatenate([line_, line_[::-1][1:-1] * [-1, 1]])
		rings.append(np.column_stack([np.full(len(ring), s), ring[:, 1], ring[:, 0]]))
	return np.array(rings)


# --- nozzles --------------------------------------------------------------------------------------------------------


def middle(s):
	# The nozzle's axis: level to the housing's end, then falling to the exit's middle
	t = np.maximum((np.asarray(s, float) - Z["skin_end"]) / (Z["tip"] - Z["skin_end"]), 0)
	return Z["middle"][0] + (Z["lean"][0] - Z["middle"][0]) * t, Z["middle"][1] + (Z["lean"][1] - Z["middle"][1]) * t


def round_(s, r, turn):
	# Points about the axis on a ring square to it: a turn of 0 at the top, going outboard
	up, out = middle(s)
	return np.stack(np.broadcast_arrays(s + leaning(s) * r * np.cos(turn), up + r * np.cos(turn), out + r * np.sin(turn)), -1)


def leaning(s):
	# How far aft a ring's top stands for each metre up
	return Z["slope"] * ease((np.asarray(s, float) - Z["level"]) / (Z["skin_end"] - Z["level"]))


def about(p):
	# The same undone: a point's station along the axis, its turn and how far off the axis it is
	s = p[:, 0]
	for _ in range(3):
		s = p[:, 0] - leaning(s) * (p[:, 1] - middle(s)[0])
	up, out = middle(s)
	up, out = p[:, 1] - up, np.abs(p[:, 2]) - out
	return s, np.arctan2(out, up), np.hypot(up, out)


def collar():
	# Behind the skin: the housing's own end, toothed, and the seal ring under it with finer teeth: two closed sheets of rings
	teeth = Z["skin_teeth"]
	t = np.arange(teeth * 8) * 2 * math.pi / (teeth * 8)
	saw = 1 - np.abs(((t / (2 * math.pi) * teeth) % 1) - 0.5) * 2                   # 1 at a tooth's root, 0 at its tip: one stands at the top
	skin = []
	for s in (18.36, 18.43, 18.55, 18.70):
		h = housing(s, len(t))
		skin.append(np.stack([np.full(len(t), s), h[:, 1], h[:, 0]], -1))
	h, end = housing(Z["skin_end"], len(t)), Z["skin_end"] + Z["skin_depth"] * (0.5 - saw)
	lies = end + Z["slope"] * (h[:, 1] - Z["middle"][0])
	h = np.array([housing(s, len(t))[k] for k, s in enumerate(lies)])      # every tooth lies along the housing
	skin.append(np.stack([lies, h[:, 1], h[:, 0]], -1))
	inner = round_(end - 0.002, Z["seal_radius"][0] - 0.004, t)
	skin.append(inner)
	teeth = Z["seal_teeth"]
	t = np.arange(teeth * 4) * 2 * math.pi / (teeth * 4)
	saw = np.abs(((t / (2 * math.pi) * teeth) % 1) - 0.5) * 2
	(a, b), (r, q) = Z["seal"], Z["seal_radius"]
	seal = [round_(18.60, r - 0.012, t), round_(a + 0.1, r, t), round_((a + b) / 2, r * 0.6 + q * 0.4, t)]
	end = b - 0.04 * saw
	seal += [round_(end, q, t), round_(end - 0.003, q - 0.007, t), round_(a, q - 0.03, t)]
	return np.array(skin), np.array(seal)


def hinged(root, tip, radius):
	# How far aft a petal's tip stands with its end drawn in to a radius, its length kept: tip is (aft, radius) as it stands open
	return root[0] + math.sqrt((tip[0] - root[0]) ** 2 + (tip[1] - root[1]) ** 2 - (radius - root[1]) ** 2)


def petal(turn, shut=False):
	# One outer petal and the strip beside it that slides under the next: closed solids, open or shut. (petal, strip)
	pitch = 2 * math.pi / Z["petals"]
	(s0, r0), end = Z["hinge"], Z["shut" if shut else "open"]
	s1 = hinged(Z["hinge"], (Z["tip"], Z["open"]), end)
	out = []
	for low, high, drop, thick in ((-0.42, 0.42, 0.0, 0.010), (0.30, 0.74, 0.012, 0.005)):
		across = np.linspace(low, high, 9 if low < 0 else 5) * pitch
		u = (across - across[0]) / (across[-1] - across[0])
		# the petal's point stands off its middle; the strip's end is notched
		tip = Z["petal_point"] * np.where(u < 0.62, u / 0.62, (1 - u) / 0.38) if low < 0 else Z["notch"][0] - Z["notch"][1] * (1 - np.abs(2 * u - 1))
		tops, unders = [], []
		for t in np.linspace(0, 1, 7):
			s = s0 + (s1 - s0) * t + tip * t
			r = r0 + (end - r0) * ((s - s0) / (s1 - s0)) + 0.012 * math.sin(math.pi * t) - drop
			tops.append(round_(s, r, turn + across))
			unders.append(round_(s, r - thick, turn + across))
		out.append(np.array([np.vstack([a, b[::-1]]) for a, b in zip(tops, unders)]))
	return out


def hinges(shut=False):
	# An inner petal's line, [aft, radius]: its root, the throat and its end, each half keeping its length as the throat closes
	throat = Z["throat"]
	if not shut:
		return Z["root"], throat, [Z["inner_tip"], Z["inner_open"]]
	near = [hinged(Z["root"], throat, Z["throat_shut"]), Z["throat_shut"]]
	return Z["root"], near, [hinged(near, [near[0] + Z["inner_tip"] - throat[0], near[1] + Z["inner_open"] - throat[1]], Z["inner_shut"]), Z["inner_shut"]]


def inner(turn, shut=False):
	# One inner petal, in from its root to the throat and out behind it, and the strip beside it: closed solids, open or shut
	pitch = 2 * math.pi / Z["petals"]
	line = np.array(hinges(shut))
	at = np.concatenate([np.linspace(line[k], line[k + 1], n, endpoint=k == 1) for k, n in ((0, 3), (1, 7))])
	out = []
	for low, high, drop, thick in ((-0.29, 0.29, 0.0, 0.008), (0.22, 0.78, 0.010, 0.005)):
		across = np.linspace(low, high, 7 if low < 0 else 4) * pitch
		u = (across - across[0]) / (across[-1] - across[0])
		tip = Z["inner_point"] * (1 - np.abs(2 * u - 1))
		insides, backs = [], []
		for k, (s, r) in enumerate(at):
			s, r = s + tip * (k == len(at) - 1), r + drop
			insides.append(round_(s, r, turn + across))
			backs.append(round_(s, r + thick, turn + across))
		out.append(np.array([np.vstack([a, b[::-1]]) for a, b in zip(backs, insides)]))
	return out


def pipe():
	# Inside: from the inner petals' roots up the pipe, its liner in waves, rings facing in; and what closes the space between
	# the two rows of petals: forward under the seal ring, round the outer petals' roots and in to the pipe's rim
	t = np.arange(72) * 2 * math.pi / 72
	s0, r0 = Z["root"]
	waves = np.arange(s0 - 0.12, s0 - 1.13, -0.025)
	inside = [round_(s, r, t) for s, r in ((s0 + 0.03, r0 + 0.004), (s0, r0 + 0.008), (s0 - 0.08, r0 + 0.018), *((s, r0 + 0.022 + 0.008 * (k % 2)) for k, s in enumerate(waves)), (17.8, 0.5), (16.2, 0.5))]      # narrower ahead: the parachutes' bay lies between the two
	hs, hr = Z["hinge"]
	shelf = [round_(s, r, t) for s, r in ((Z["seal"][0] + 0.04, hr - 0.02), (hs - 0.012, hr - 0.005), (hs - 0.012, hr - 0.018), (hs - 0.03, 0.555), (s0, r0 + 0.045), (s0 + 0.02, r0 + 0.022), (s0 + 0.03, r0 + 0.004))]
	return np.array(inside), np.array(shelf)


def burner():
	# The flame holder: gutter rings, open aft, the struts that hold them and the cone in the middle. Closed rings of
	# rings, and solids
	b = FACTS["burner"]
	s, t = b["at"], np.arange(48) * 2 * math.pi / 48
	hoops = []
	for r, w in b["rings"]:
		hoops.append(np.array([round_(s + a, r + o, t) for a, o in ((0.0, 0.0), (0.05, w), (0.055, w - 0.004), (0.012, 0.0), (0.055, 0.004 - w), (0.05, -w))]))
	r, long = b["cone"]
	cone = np.array([round_(s - 0.10 + x, max(q, 0.002), t) for x, q in ((0, r * 0.98), (0.10, r), (0.10 + long * 0.4, r * 0.82), (0.10 + long * 0.75, r * 0.45), (0.10 + long, 0.0))])
	struts = []
	for k in range(b["struts"]):
		a = 2 * math.pi * k / b["struts"]
		half = lambda q: 0.009 / q
		struts.append(np.array([np.array([round_(s + x, q, np.array([a + y * half(q)]))[0] for x, y in ((0.0, 0), (0.045, 1), (0.045, -1))]) for q in (r - 0.02, 0.503)]))
	return hoops, cone, struts
