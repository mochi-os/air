# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's tail as parts (exterior.py's Model): each half of the tailplane with its elevator and tab, and each fin with its
# rudder. A half and a fin are nodes of their own, since either can be shot away; the fin rides the tailplane's end. In
# exterior.py's order: FS, BL, WL. The numbers are facts.json's `tailplane` and `fin`.
import numpy as np

import surfaces

SIDES = ((1, "right"), (-1, "left"))
FIN, PLANE = surfaces.FACTS["fin"], surfaces.FACTS["tailplane"]
CLEAR = 0.3         # between a hinged surface's round nose and the hollow it turns in
plane = surfaces.Plate(PLANE)


def half(x):
	"""The tail section's half thickness, a share of its chord."""
	x = np.clip(x, 0, 1)
	return np.maximum(np.interp(np.sqrt(x), np.sqrt(surfaces.THICKNESS[:, 0]), surfaces.THICKNESS[:, 1]) * 1.3, surfaces.EDGE * x)


def along(line, count, ease=None):
	"""Points evenly along a line (or at the shares `ease` gives), its corners rounded by a cubic through them."""
	p = np.asarray(line, float)
	s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	t = (np.linspace(0, 1, count) if ease is None else ease) * s[-1]
	m = np.gradient(p, s, axis=0) if len(p) > 2 else np.tile((p[1] - p[0]) / s[-1], (2, 1))
	i = np.clip(np.searchsorted(s, t, side="right") - 1, 0, len(s) - 2)
	h = (s[i + 1] - s[i])[:, None]
	u = ((t - s[i]) / h[:, 0])[:, None]
	return (2 * u**3 - 3 * u**2 + 1) * p[i] + (u**3 - 2 * u**2 + u) * h * m[i] + (3 * u**2 - 2 * u**3) * p[i + 1] + (u**3 - u**2) * h * m[i + 1]


def off(p, line):
	"""How far places lie from a line through many points, measured to its runs: to its points alone, the edge between two of them would stand open."""
	a, way = line[:-1], np.diff(line, axis=0)
	u = np.clip(((p[..., None, :] - a) * way).sum(-1) / (way * way).sum(-1), 0, 1)
	return np.linalg.norm(p[..., None, :] - a - u[..., None] * way, axis=-1).min(-1)


ENDS = (0.0012, 0.005, 0.012)     # further rows by a fin's foot and tip, as shares of its height, so its round there follows the rudder's


# --- the fins ----------------------------------------------------------------------------------------------------------
class Fin:
	"""Half a fin's thickness over its plane, and grids of places on it bounded by four lines."""

	def __init__(self):
		o = {k: np.array(v, float) for k, v in FIN["outline"].items()}
		self.fore, self.foot, self.aft, self.top, self.gap = (o[k] for k in ("fore", "foot", "aft", "top", "gap"))
		self.hinge = np.array(FIN["hinge"], float)
		straight = self.fore[np.argsort(self.fore[:, 1])]
		self.lead = np.polyfit(straight[2:, 1], straight[2:, 0], 1)       # the leading edge's straight run, carried on past its corners
		self.trail = np.polyfit(self.aft[:, 1], self.aft[:, 0], 1)
		self.foot_line, self.top_line = along(self.foot, 160), along(self.top, 160)
		self.round = FIN["rounding"]

	def thick(self, p):
		"""Half the thickness at places [FS, WL], falling to nothing round the foot and the tip."""
		s, w = p[..., 0], p[..., 1]
		a, b = np.polyval(self.lead, w), np.polyval(self.trail, w)
		t = half(np.maximum((s - a) / (b - a), 0.0)) * (b - a)
		for line, r in ((self.foot_line, self.round["foot"]), (self.top_line, self.round["top"])):
			d = off(p, line)
			t = np.where(d < r, np.minimum(t, np.maximum(t, 0.9) * np.sqrt(np.clip(1 - (1 - np.clip(d / r, 0, 1)) ** 2, 0, 1))), t)
		return t

	def patch(self, rear, rows, columns, front=None):
		"""Places between a front line and a rear one, foot to tip: (rows, columns, 2)."""
		v = surfaces.spread(rows, True)
		cut = lambda line, s: np.interp(s, line[:, 0], line[:, 1])
		if front is None:      # the whole front, from where the foot's straight run ends round to where the tip's begins, by straight rows
			foot, tip = self.foot_line, self.top_line[::-1]
			low, high = np.argmin(np.abs(foot[:, 0] - FIN["rounding"]["runs"][0])), np.argmin(np.abs(tip[:, 0] - FIN["rounding"]["runs"][1]))
			v = np.unique(np.concatenate([np.linspace(0, 1, rows), ENDS, 1 - np.array(ENDS)]))
			lead = along(np.concatenate([foot[: low + 1][::-1], along(self.fore, 80)[::-1][1:-1], tip[: high + 1]])[::4], len(v), v)
			lead[:, 0] = np.maximum(lead[:, 0], np.polyval(self.lead, lead[:, 1]))      # no sheet of nothing ahead of where the thickness starts
			back = rear(v)
			u = surfaces.spread(columns, False)[None, :, None]
			return lead[:, None] + (back - lead)[:, None] * u
		low, high = self.foot_line, self.top_line[::-1]
		a, b = front(len(v)), rear(v)
		u = surfaces.spread(columns, False)[None, :, None]
		end = lambda line, p, q: np.column_stack([p[0] + (q[0] - p[0]) * u[0, :, 0], cut(line, p[0] + (q[0] - p[0]) * u[0, :, 0])])
		low, high = end(low, a[0], b[0]), end(high, a[-1], b[-1])
		k = v[:, None, None]
		return (1 - u) * a[:, None] + u * b[:, None] + (1 - k) * low[None] + k * high[None] - ((1 - u) * ((1 - k) * a[0] + k * a[-1]) + u * ((1 - k) * b[0] + k * b[-1]))

	def seam(self, v, by=0.0):
		"""The line where fin and rudder part, foot to tip at shares of its height, moved aft."""
		g = self.gap[::-1]
		p = along(np.concatenate([g]), len(v), v) + [by, 0]
		p[0, 1], p[-1, 1] = np.interp(p[0, 0], *self.foot_line[np.argsort(self.foot_line[:, 0])].T), np.interp(p[-1, 0], *self.top_line[np.argsort(self.top_line[:, 0])].T)
		return p

	def pin(self, w):
		"""The hinge's station at a waterline."""
		(a, b), (c, d) = self.hinge
		return a + (c - a) * (np.asarray(w) - b) / (d - b)

	def nose(self, line, out, count=11):
		"""The round nose about the hinge between a seam's two skins, starboard to port: (rows, count, 3) as FS, off the plane, WL."""
		t = self.thick(line)
		t[[0, -1]] = 0.0
		back = np.maximum(self.pin(line[:, 1]) - line[:, 0], 0.15)
		r, a = np.hypot(back, t) + out, np.arctan2(t, back)
		turn = np.linspace(1, -1, count)[None] * a[:, None]
		# drawn between the two skins' own edges, so it meets them whatever the clearance
		s = line[:, :1] + back[:, None] - r[:, None] * np.cos(turn)
		off = r[:, None] * np.sin(turn)
		ends = np.abs(np.linspace(1, -1, count))[None] ** 6
		s, off = s + (line[:, :1] - s) * ends, off + (np.linspace(1, -1, count)[None] * t[:, None] - off) * ends
		return np.stack([s, off, np.broadcast_to(line[:, 1:], s.shape)], -1)


fin = Fin()


def fins(m):
	rows = 44
	fixed = fin.patch(lambda v: fin.seam(v, -0.12), rows, 26)
	turning = fin.patch(lambda v: along(fin.aft, len(v), v), rows, 16, lambda n: fin.seam(surfaces.spread(n, True), 0.12))
	apart = FIN["apart"]["value"] / 2
	for side, word in SIDES:
		m.joint(f"fin_{word}", (fin.pin(PLANE["place"]["value"][0]), side * apart, PLANE["place"]["value"][0]), f"tailplane_{word}")
		foot, head = fin.hinge[np.argsort(fin.hinge[:, 1])]
		at = np.array([foot[0], side * apart, foot[1]])
		way = np.array([head[0], side * apart, head[1]]) - at
		# turned about its hinge upward, the trailing edge goes to port
		m.joint(f"rudder_{word}", at, f"fin_{word}", "rotate", way, "rudder", [[-1.0, -1.0], [1.0, 1.0]])
		for node, name, grid, shut in ((f"fin_{word}", "fin", fixed, None), (f"rudder_{word}", "rudder", turning, "edge")):
			t = fin.thick(grid)
			t[[0, -1]] = 0.0      # its two sides meet along the foot and the tip
			lay = lambda q, sign: np.stack([q[..., 0], side * apart + sign * t, q[..., 1]], -1)
			if name == "fin":
				ring = np.concatenate([lay(grid, 1)[:, ::-1], lay(grid, -1)[:, 1:]], 1)
				inside = lay(grid, 0)[len(grid) // 2, 12]
				m.loft(node, f"{name}.{word}", ring, "paint", inside=inside, round_=2)
				hollow = fin.nose(grid[:, -1], CLEAR) * [1, 1, 1] + [0, side * apart, 0]
				m.loft(node, f"{name}.hollow.{word}", hollow, "gap", inside=inside - [30, 0, 0])
			else:
				nose = fin.nose(grid[:, 0], 0.0) + [0, side * apart, 0]
				ring = np.concatenate([lay(grid, -1)[:, 1:], lay(grid, 1)[:, ::-1][:, :-1], nose[:, :-1]], 1)
				m.loft(node, f"{name}.{word}", ring, "paint", closed=True)


# --- the tailplane --------------------------------------------------------------------------------------------------------
def skin(b, first, last, side, count, close=1.0):
	"""One skin between two stations at buttlines: (stations, columns, 3); each bound a number or one a column of buttlines."""
	t = np.linspace(0, 1, count) ** close
	first, last = (np.broadcast_to(np.asarray(v, float), len(b)) for v in (first, last))
	a, c = plane.fore[0, 1], plane.aft[0, 1]
	s = first[:, None] + (last - first)[:, None] * t
	return plane.point((s - a) / (c - a), np.asarray(b, float)[:, None], side)[..., [0, 2, 1]]


def tailplane(m):
	e = PLANE["elevator"]
	pin, inner, end = e["hinge"], e["inner"], np.array(e["outer"])
	outer = end[0, 1]
	(a, c), front = e["tab"]["span"], e["tab"]["front"]
	trailing = plane.aft[0, 1]
	b = np.linspace(0, PLANE["end"], 16)
	middle = lambda s, y: skin(np.array([y]), s, s, 0, 1)[0, 0]
	r = lambda s: (skin(np.array([40.0]), s, s, 1, 1)[0, 0, 2] - skin(np.array([40.0]), s, s, -1, 1)[0, 0, 2]) / 2
	lip = pin - 1.0          # far enough ahead of the hinge that the round nose turns clear under it
	lead = plane.fore[0, 1]
	under, over = skin(b, lip, lead, -1, 26, 1 / 1.8)[:, :], skin(b, lead, lip, 1, 26, 1.8)[:, 1:]
	fixed = np.concatenate([under, over], 1)
	clear = lambda p: np.where(p[..., 0] > pin - 5, np.minimum(p[..., 1], PLANE["clear"]), p[..., 1])          # inboard of the rudder's sweep
	fixed[..., 1] = clear(fixed)
	heart = lambda b: skin(np.asarray(b, float), pin, pin, 0, 1)[:, 0]
	def arc(b, radius, first, last, count=12):
		h, q = heart(b), np.linspace(first, last, count)
		return np.stack([h[:, :1] - radius * np.cos(q), np.broadcast_to(h[:, 1:2], (len(b), count)), h[:, 2:] + radius * np.sin(q)], -1)
	most = np.arcsin((r(lip) - 0.2) / (r(pin) + CLEAR))      # kept under the lips it stands behind
	hollow = arc(b, r(pin) + CLEAR, most, -most)
	hollow = np.concatenate([over[:, -1:] - [0, 0, 0.1], hollow, under[:, :1] + [0, 0, 0.1]], 1)
	hollow[..., 1] = clear(hollow)
	low = PLANE["place"]["value"][0]
	for side, word in SIDES:
		k = np.array([1, side, 1])
		m.joint(f"tailplane_{word}", np.array([pin, 0, low]))
		node = f"tailplane_{word}"
		inside = fixed.mean((0, 1)) * k
		m.loft(node, f"tailplane.{word}", fixed * k, "paint", inside=inside, round_=2)
		m.loft(node, f"tailplane.hollow.{word}", np.concatenate([fixed[:, -1:], hollow, fixed[:, :1]], 1) * k, "gap", inside=inside - [30, 0, 0])
		m.cap(node, f"tailplane.in.{word}", np.concatenate([fixed[0], hollow[0]]) * k, "gap", (fixed[0].mean(0) + [0, 20, 0]) * k)
		m.cap(node, f"tailplane.out.{word}", np.concatenate([fixed[-1], hollow[-1]]) * k, "gap", (fixed[-1].mean(0) - [0, 20, 0]) * k)
		at = [middle(pin, v) * k for v in (inner[0], outer)]
		m.joint(f"elevator_{word}", at[0], node, "rotate", (at[1] - at[0]) * side, "elevator", [[-1.0, -1.0], [1.0, 1.0]])
		tab = [middle(front, v) * k for v in (a, c)]
		m.joint(f"elevator_tab_{word}", tab[0], f"elevator_{word}", "rotate", (tab[1] - tab[0]) * side, "elevator_tab", [[-1.0, -1.0], [1.0, 1.0]])
		def piece(node, name, rows, begin, end, cut=None, start=None, finish="paint"):
			# a hinged stretch: skins between two stations, a round nose ahead when it begins on the hinge, an edge or a wall behind
			over, under = skin(rows, begin, end, 1, 14), skin(rows, begin, end, -1, 14)
			nose = arc(rows, r(pin), -1.4, 1.4)[:, 1:-1] if begin == pin else np.zeros((len(rows), 0, 3))
			ring = np.concatenate([over, under[:, ::-1], nose], 1)
			if cut is not None or start is not None:      # both ends slant in toward the trailing edge, the inner one along the body
				share = np.clip((ring[..., 0] - pin) / (trailing - pin), 0, 1)
				run = ((rows - rows[0]) / (rows[-1] - rows[0]))[:, None]
				one = rows[0] if start is None else start[0] + (start[1] - start[0]) * share
				two = rows[-1] if cut is None else np.interp(ring[..., 0], cut[:, 0], cut[:, 1])
				ring[..., 1] = one + run * (two - one)
			m.loft(node, f"{name}.{word}", ring * k, finish, closed=True)
			for i, way, end_ in ((0, 1, "in"), (-1, -1, "out")):
				m.cap(node, f"{name}.{end_}.{word}", ring[i] * k, finish, (ring[i].mean(0) + [0, way, 0]) * k)
		node = f"elevator_{word}"
		piece(node, "elevator.inner", np.linspace(inner[0], a, 6), pin, trailing, start=inner)
		piece(node, "elevator.middle", np.linspace(a, c, 5), pin, front - 0.12)
		piece(node, "elevator.outer", np.linspace(c, outer, 3), pin, trailing, cut=end)
		piece(f"elevator_tab_{word}", "elevator.tab", np.linspace(a + 0.12, c - 0.12, 5), front, trailing)


def fit(m):
	tailplane(m)
	fins(m)
