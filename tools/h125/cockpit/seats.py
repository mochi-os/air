# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The seats: the two crew seats, high-backed shells on grey legs and rails, and the four in a row across the back. Black
# cloth between grey sides, stitched and piped, with their belts. Shapes from ../interior.json. numpy only.
import numpy as np

from cockpit import front, kit
from cockpit.forms import Frame, buckle, sheet, smooth, stencil, strap, unit
from cockpit.kit import rectangle, rounded
from cockpit.place import CABIN, FITTINGS, FLOOR

LEVEL = Frame((0, 0, 0), 0.0)
CENTRE, BELT = FITTINGS["seats"]["centre"], FITTINGS["seats"]["belt"]


def pad(m, node, name, rows, centre, sides, split):
	# A stuffed pad through rows of points, one round section a row, open underneath: the columns between `split` wear the
	# middle's cloth, the rest the sides'
	a, b = split
	rows = np.asarray(rows, float)
	inside = rows.mean((0, 1))
	m.loft(node, name, rows, lambda i, j: centre if a <= j < b else sides, closed=True, inside=inside)
	ends(m, node, name, rows, sides)


def ends(m, node, name, rows, finish):
	# A pad's two ends, closed about a place half way down each, under its hollow
	for word, ring, other in (("a", rows[0], rows[1]), ("b", rows[-1], rows[-2])):
		m.cap(node, f"{name}.{word}", ring, finish, other.mean(0), smooth=True, middle=(ring[:-4].mean(0) + ring[-4:].mean(0)) / 2)


K = CENTRE
OVER = np.concatenate([np.linspace(0, K - 0.05, 7), [K - 0.025, K - 0.012, K, K + 0.012, K + 0.025], K + (1 - K) * np.sin(np.linspace(0.12, 1, 13) * np.pi / 2)])      # a pad's columns from its middle out, close at the seam and round the edge
OVER = np.concatenate([-OVER[:0:-1], OVER])
SPLIT = (int(np.argmin(np.abs(OVER + K))), int(np.argmin(np.abs(OVER - K))))      # the seams' columns


def section(half, thick, crown, channel):
	# A pad's section: (across, how far in from its own crest), wound over the top and back underneath. Its middle lies a
	# little lower than its sides' bolsters, a seam between them
	k = K
	top = []
	for t in OVER:
		if abs(t) > k:
			u = (abs(t) - k) / (1 - k)
			drop = -crown * np.sin(np.pi * min(u * 1.15, 1)) ** 0.8 + thick * 0.62 * max(0, (u - 0.62) / 0.38) ** 2.2
		else:
			drop = channel * (1 - (abs(t) / k) ** 6)
		seam = 3.0 * np.exp(-((abs(t) - k) * half / 4.0) ** 2)      # drawn down along it
		top.append((t * half, drop + seam))
	under = [(half * 0.97, thick * 0.9), (half * 0.8, thick), (-half * 0.8, thick), (-half * 0.97, thick * 0.9)]
	return np.array(top + under)


class Cloth:
	# A cushion's upper side, to lay a belt on: the place and the way it faces, by station and how far across
	def __init__(self, rows):
		self.rows = np.asarray(rows)[:, : len(OVER)]
		self.across = self.rows[len(self.rows) // 2, :, 1]

	def at(self, x, u):
		j = np.clip(np.interp(u, self.across, np.arange(len(OVER))), 0, len(OVER) - 1.001)
		a = int(j)
		line = self.rows[:, a] * (1 - j + a) + self.rows[:, a + 1] * (j - a)
		order = np.argsort(line[:, 0])
		return np.array([np.interp(x, line[order, 0], line[order, k]) for k in range(3)])

	def faces(self, x, u, step=7.0):
		n = np.cross(self.at(x + step, u) - self.at(x - step, u), self.at(x, u + step) - self.at(x, u - step))
		return unit(n if n[2] > 0 else -n)


def piping(m, node, name, rows):
	# The seams between a pad's cloths
	for w, j in zip("ab", SPLIT):
		m.tube(node, f"{name}.piping.{w}", np.asarray(rows)[1:-1, j], 1.7, "seat_side", 6, ends=False)


def cushion(m, node, name, upper, under, half, side):
	# A seat's cushion between its side view's two lines
	n = 40
	up, low = (smooth(np.array([(x, 0, z) for x, z in line], float), n, closed=False) for line in (upper, under))
	nose = int(np.argmin(up[:, 0]))      # below its foremost point it is drawn back under itself
	rows = []
	for i in range(nose, n):
		thick = min(max(up[i, 2] - low[i, 2], 6), 10 + 2 * (up[i, 0] - up[nose, 0]))
		q = section(half - 14 * np.exp((up[nose, 0] - up[i, 0]) / 12), thick, min(thick * 0.16, 11), min(thick * 0.1, 7))
		rows.append([up[i] + np.array([0, u + side, 0]) - np.array([0, 0, 1.0]) * d for u, d in q])
	rows = np.array(rows)
	pad(m, node, name, rows, "seat", "seat_side", SPLIT)
	piping(m, node, name, rows)
	# stitching across the middle cloth, two lines along it
	for k, share in enumerate((-0.3, 0.3)):
		m.tube(node, f"{name}.stitch.{k}", up[nose + 2 : -1] + [0, side + share * half, -min(6, half) + 0.6], 1.1, "seat_side", 5, ends=False)
	return Cloth(rows)


def band(m, node, name, cloth, foot, line, thick=2.4):
	# A belt from the place that holds it, up over a cushion's edge and along its cloth: `line` its places there, station and
	# how far across
	path = smooth(np.array([(x, u, 0) for x, u in line], float), 30, closed=False)[:, :2]
	face = np.array([cloth.faces(x, u) for x, u in path])
	edge = np.abs(path[:, 1:] - cloth.across.mean()) / np.ptp(cloth.across) * 2
	p = np.array([cloth.at(x, u) for x, u in path]) + face * (3.2 + 5 * np.clip((edge - 0.72) / 0.2, 0, 1))      # further off over the edge, where it is drawn tight
	foot = np.asarray(foot, float)
	lead = np.array([foot + (p[0] - foot) * t for t in (0, 0.35, 0.7)])
	p, face = np.concatenate([lead, p]), np.concatenate([np.repeat(face[:1], 3, 0), face])
	for _ in range(3):      # bent no sharper than webbing bends
		p[1:-1], face[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4, (face[:-2] + 2 * face[1:-1] + face[2:]) / 4
	# twice as many rows, and a line down its middle: where it twists over the cushion's edge its two sides are cut into
	# triangles by opposite corners, and pass through each other if one row to the next turns by more than its thickness
	fine = lambda q: np.stack([np.interp(np.arange(2 * len(q) - 1) / 2, np.arange(len(q)), q[:, k]) for k in range(3)], 1)
	p, face = fine(p), fine(face)
	p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
	way = np.gradient(p, axis=0)
	way /= np.linalg.norm(way, axis=1)[:, None]
	face -= way * (face * way).sum(1)[:, None]
	face /= np.linalg.norm(face, axis=1)[:, None]
	side = np.cross(way, face) * BELT / 2
	rows = np.stack([p + side * s + face * t * thick / 2 for s, t in ((1, 1), (0, 1), (-1, 1), (-1, -1), (0, -1), (1, -1))], 1)
	m.loft(node, name, rows, "webbing", closed=True, smooth=False)
	m.cap(node, f"{name}.a", rows[0], "webbing", p[1])
	m.cap(node, f"{name}.b", rows[-1], "webbing", p[-2])
	return p, way, face


def crew(m, side, word):
	s = CABIN["seat"]
	y = side * s["across"]
	node = m.control(f"seat_{word}_travel", (1600, y, FLOOR), "slide", (-1, 0, 0), [[-1, -90], [0, 0], [1, 90]], smooth=True, flown=True)
	cloth = cushion(m, node, f"cushion.{word}.cushion", [*s["cushion"], [1816, 1206]], [*s["under"], [1816, 1146]], s["cushion_half"], y)      # its aft end tucked under the back
	# the back: its pad's face along the side view's line, the shell behind it
	low = [[2 * s["back"][0][0] - s["back"][1][0] + 26, s["back"][0][1] - 42]]      # tucked down behind the cushion
	face = np.array([(x, 0, z) for x, z in low + s["back"]], float)
	way = np.gradient(face, axis=0)
	way /= np.linalg.norm(way, axis=1)[:, None]
	aft = np.stack([way[:, 2], np.zeros(len(way)), -way[:, 0]], 1)
	table = smooth(np.hstack([face, aft, np.array(s["half"][:1] + s["half"], float)[:, None], np.array(s["deep"][:1] + s["deep"], float)[:, None]]), 46, closed=False)
	top = table[-1].copy()      # its top turned over with a radius
	run = unit(table[-1, :3] - table[-2, :3])
	round_ = []
	for t in np.radians((18, 36, 52, 66, 78, 87)):
		r = top.copy()
		r[:3] += run * 24 * np.sin(t) + unit(top[3:6]) * 13 * (1 - np.cos(t))
		r[6], r[7] = top[6] - 17 * np.sin(t) - 9 * (1 - np.cos(t)), top[7] - 12 * np.sin(t) - 9 * (1 - np.cos(t))      # drawn in as it was drawing in
		round_.append(r)
	table = np.vstack([table, round_])
	rows, shell = [], []
	for r in table:
		p, a, half, deep = r[:3], unit(r[3:6]), r[6], r[7]
		q = section(half, deep * 0.66, min(deep * 0.12, 9), min(deep * 0.1, 7))
		rows.append([p + a * d + np.array([0, u + y, 0]) for u, d in q])
		shell.append([p + a * d * deep + np.array([0, u * half + y, 0]) for u, d in ((-1.03, 0.5), (-1.035, 0.62), (-1.01, 0.84), (-0.86, 1.02), (-0.5, 1.12), (0, 1.14), (0.5, 1.12), (0.86, 1.02), (1.01, 0.84), (1.035, 0.62), (1.03, 0.5), (0.98, 0.52), (0.95, 0.68), (0, 0.72), (-0.95, 0.68), (-0.98, 0.52))])
	pad(m, node, f"cushion.{word}.back", rows, "seat", "seat_side", SPLIT)
	piping(m, node, f"cushion.{word}.back", rows)
	m.loft(node, f"shell.{word}", np.array(shell), "shell", closed=True)
	for k, other in ((0, 1), (-1, -2)):
		m.cap(node, f"shell.{word}.{k}", shell[k], "shell", np.mean(shell[other], 0), smooth=True)
	# a grab handle down each side of the shell
	at = lambda z: np.array([np.interp(z, table[:, 2], table[:, k]) for k in range(8)])
	for t in (-1, 1):
		line = []
		for z, out in ((1660, 2), (1650, 22), (1610, 34), (1520, 36), (1450, 26), (1430, 2)):
			r = at(z)
			line.append(r[:3] + unit(r[3:6]) * r[7] * 0.7 + np.array([0, y + t * (r[6] + out), 0]))
		m.tube(node, f"shell.{word}.handle.{t}", smooth(np.array(line), 22, closed=False), 9.5, "rubber", 10)
	# the legs, cut from grey plate, with the plate across behind them; then the rails they ride on
	outline = np.array(s["leg"], float)
	for k, rail in enumerate(s["rails"]):
		v = rail - s["across"]
		v = y + v
		a = np.array([[(x, v + t, z) for x, z in outline] for t in (-4.5, 4.5)])
		m.loft(node, f"leg.{word}.{k}", a, "trim", closed=True, smooth=False)
		for t, ring in zip((-1, 1), a):
			sheet(m, node, f"leg.{word}.{k}.{t}", ring, (0, t, 0), "trim")
		f = kit.Face((0, v + (4.5 if v > y else -4.5), 0), (-1 if v > y else 1, 0, 0), (0, 0, 1))
		sign = -1 if v > y else 1
		for j, (x, z) in enumerate(((1868, 1310), (1846, 1120))):
			m.turned(node, f"leg.{word}.{k}.bolt.{j}", f, sign * x, z, [(11, 0), (11, 2), (7, 3), (7, 6), (4, 6)], "steel", 16, smooth=False)
		stencil(m, node, f"leg.{word}.{k}.words", "DO NOT STOW ANYTHING", f, sign * 1700, 990, 8, "black")
		stencil(m, node, f"leg.{word}.{k}.words", "UNDER THIS SEAT", f, sign * 1700, 978, 8, "black")
		x0, x1 = s["rail"]
		profile = [(-17, 0), (17, 0), (17, 5), (9, 7), (9, 14), (-9, 14), (-9, 7), (-17, 5)]
		ends = np.array([[(x, v + a_, FLOOR + b_) for a_, b_ in profile] for x in (x0, x1)])
		m.loft("fixed", f"rail.{word}.{k}", ends, "frame", closed=True, smooth=False)
		for e, ring in zip((x0, x1), ends):
			m.cap("fixed", f"rail.{word}.{k}.{e}", ring, "frame", ((x0 + x1) / 2, v, FLOOR + 5))
		g = kit.Face((0, v, FLOOR + 5), (0, 1, 0), (-1, 0, 0))
		for j, x in enumerate(np.linspace(x0 + 30, x1 - 30, 6)):
			for t in (-1, 1):
				m.turned("fixed", f"rail.{word}.{k}.bolt.{j}.{t}", g, t * 13, -x, [(3.4, 0), (3.4, 2.4), (2.2, 3)], "brass", 8, smooth=False)
	m.box(node, f"leg.{word}.plate", (1905, y, 1290), (4, 146, 158), "trim", np.array([(np.cos(0.26), 0, -np.sin(0.26)), (0, 1.0, 0), (np.sin(0.26), 0, np.cos(0.26))]), 2)
	# the belts: the shoulder pair down the pad, the lap pair lying open over the cushion's sides
	for t in (-1, 1):
		down = []
		for z, share, out in ((1756, 0.22, -34), (1752, 0.22, -8), (1742, 0.224, 4), (1700, 0.24, 3), (1640, 0.28, 3), (1500, 0.36, 3), (1380, 0.42, 3), (1290, 0.52, 3)):      # out through a slit in the pad
			r = at(z)
			down.append(r[:3] - unit(r[3:6]) * out + np.array([0, y + t * share * 190, 0]))
		r = at(1752)
		slit = kit.Face(r[:3] - unit(r[3:6]) * -6 + np.array([0, y + t * 0.22 * 190, 0]), (0, 1.0, 0), np.cross(-unit(r[3:6]), (0, 1.0, 0)))
		m.solid(node, f"belt.{word}.slit.{t}", slit, rounded(rectangle(BELT + 14, 20), 6), -4, 8, "black", 2.0)
		strap(m, LEVEL, node, f"belt.{word}.shoulder.{t}", down, BELT * 0.92, "webbing", over=(-1, 0, 0.25))
		half = s["cushion_half"]
		lap = [(1772, y + t * half * 0.995), (1764, y + t * half * 0.95), (1750, y + t * half * 0.86), (1715, y + t * 146), (1650, y + t * 112), (1585, y + t * 78), (1540, y + t * 55)]
		p, way_, face_ = band(m, node, f"belt.{word}.lap.{t}", cloth, (1836, y + t * (half + 1), 1092), lap)
		m.box(node, f"belt.{word}.anchor.{t}", (1838, y + t * (half + 152) / 2, 1090), (12, (half - 142) / 2, 2), "steel", bevel=1)      # its plate, bolted to the leg
		i = int(len(p) * 0.68)
		buckle(m, LEVEL, node, f"belt.{word}.slide.{t}", p[i] + face_[i] * 1.5, way_[i], face_[i], BELT + 12, 34)
	c = kit.Face(cloth.at(1512, y) + [0, 0, 4], (0, 1, 0), np.cross(cloth.faces(1512, y), (0, 1, 0)))
	m.turned(node, f"belt.{word}.buckle", c, 0, 0, [(33, -2), (34, 6), (31, 12), (24, 13), (22, 17), (15, 18), (12, 16)], "black", 36)
	for k in range(4):
		a = np.pi / 4 + k * np.pi / 2
		m.box(node, f"belt.{word}.buckle.{k}", c.at(38 * np.cos(a), 38 * np.sin(a), 5), (8, 9, 2.4), "steel", np.array([c.across * np.cos(a) + c.up * np.sin(a), -c.across * np.sin(a) + c.up * np.cos(a), c.normal]), 0.8)


def bench(m):
	b = CABIN["bench"]
	fore, aft = (np.array([(x, 0, z) for x, z in b[k]], float) for k in ("back", "aft"))
	table = smooth(np.hstack([fore, aft, np.array(b["width"], float)[:, None]]), 34, closed=False)
	for k, y in enumerate(b["across"]):
		cushion(m, "fixed", f"cushion.bench.{k}.cushion", b["cushion"], b["under"], b["half"], y)
		rows = []
		for r in table:
			f, a, half = r[:3], r[3:6], r[6]
			deep = np.linalg.norm(a - f)
			q = section(half, deep, min(deep * 0.12, 9), min(deep * 0.1, 7))
			rows.append([f + (a - f) / deep * d + np.array([0, u + y, 0]) for u, d in q])
		head = int(np.argmin(np.abs(table[:, 2] - 1775)))
		low, high = SPLIT
		rows = np.array(rows)
		# the headrest's cloths change places: grey between black sides
		m.loft("fixed", f"cushion.bench.{k}.back", rows, lambda i, j: ("seat" if (low <= j < high) != (i >= head) else "seat_side"), closed=True, inside=rows.mean((0, 1)))
		ends(m, "fixed", f"cushion.bench.{k}.back", rows, "seat_side")
		at = lambda z: np.array([np.interp(z, table[:, 2], table[:, c]) for c in range(7)])
		s = 1 if y > 0 else -1
		down = []
		for z, u in ((1740, 0.35), (1640, 0.42), (1500, 0.5), (1380, 0.56), (1260, 0.62)):
			r = at(z)
			down.append(r[:3] + np.array([-6, y + s * u * 190, 0]))
		strap(m, LEVEL, "fixed", f"belt.bench.{k}.shoulder", down, BELT, "webbing", over=(-1, 0, 0.25))
		lap = [(2690, y + s * 120, 1215), (2600, y + s * 100, 1232), (2500, y + s * 40, 1264), (2420, y - s * 30, 1288)]
		strap(m, LEVEL, "fixed", f"belt.bench.{k}.lap", lap, BELT, "webbing", over=(0, 0, 1))
		buckle(m, LEVEL, "fixed", f"belt.bench.{k}.buckle", (2410, y - s * 38, 1291), unit(np.array([-80, -s * 70, 20.0])), (0, 0, 1), 60, 52)
	m.box("fixed", "leg.bench.frame", (2480, 0, 1112), (280, 770, 15), "frame", np.array([unit((1, 0, -0.17)), (0, 1.0, 0), unit((0.17, 0, 1))]), 6)
	foot, head, high = b["leg"]
	for k, y in enumerate((-672, -224, 224, 672)):
		m.tube("fixed", f"leg.bench.{k}", [(foot, y, FLOOR + 2), (head, y, high)], 10, "black", 10)
		m.box("fixed", f"leg.bench.{k}.foot", (foot + 6, y, FLOOR + 5), (22, 14, 5), "black", bevel=2)


def build(m):
	crew(m, 1, "right")
	crew(m, -1, "left")
	bench(m)
