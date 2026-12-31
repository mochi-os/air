# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-22A's exterior as gathered faces (mesh.py), one part a joint: inches, s aft of the nose's tip, y to starboard, z up
# (airframe.py's places with the last two swapped, so the frame is right-handed). numpy only, so it is looked at and measured
# without Blender (look.py --model); build.py makes the model of it. Model and the joints' pattern follow the Rafale's.
import numpy as np

import airframe as A
import mesh
import rig

SIDES = ((1, "right"), (-1, "left"))
WHOLE = [[-np.pi, -np.pi], [np.pi, np.pi]]   # a joint its drive turns as it reads
SHAPE = A.SHAPE


class Model:
	# parts: {joint: Part}; joints: {name: its place, parent and motion (rig.py)}; points: what the points file takes from the
	# parts, by name, `seats` how a round sits on each launcher: where its first lug or shoe meets it, which way it points, its lugs face
	def __init__(self):
		self.parts, self.joints, self.points = {}, {}, {}

	def part(self, node):
		return self.parts.setdefault(node, mesh.Part())

	def joint(self, name, at, parent=None, motion=None, axis=None, drive=None, keys=None, built=0.0):
		# A moving part's node: its hinge, the node it rides on and how it moves; `built` is the value of its drive it is drawn at
		self.joints[name] = {"at": np.asarray(at, float), "parent": parent}
		if motion:
			self.joints[name] |= {"motion": motion, "drive": drive, "keys": keys, "built": built} | ({"axis": np.asarray(axis, float) / np.linalg.norm(axis)} if axis is not None else {})
		return name

	def loft(self, node, name, rings, finish, **how):
		mesh.loft(self.part(node), name, rings, finish, **how)

	def cap(self, node, name, ring, finish, inside, **how):
		mesh.cap(self.part(node), name, ring, finish, inside, **how)

	def pair(self, node, name, rings, finish, inside=None, facing=None, **how):
		# A starboard sheet and its mirror image on one part
		for side, word in SIDES:
			other = lambda v: None if v is None else np.asarray(v, float) * [1, side, 1]
			self.loft(node, f"{name}.{word}", other(rings), finish, inside=other(inside), facing=other(facing), **how)

	def solid(self, node, name, rings, finish, ends=None, **how):
		# A closed tube of rings with both ends capped
		p = np.asarray(rings, float)
		self.loft(node, name, p, finish, closed=True, **how)
		for k, at, other in ((0, "a", 1), (-1, "b", -2)):
			self.cap(node, f"{name}.{at}", p[k], ends or (finish if isinstance(finish, str) else "gap"), p[other].mean(0), copy=how.get("copy", 0))

	def tube(self, node, name, points, radius, finish, columns=20, ends=True, copy=0):
		# A round tube along a line, its radius at each point
		p = np.asarray(points, float)
		r = np.broadcast_to(radius, len(p))
		rows, side = [], None
		for i in range(len(p)):
			a, b = p[max(i - 1, 0)], p[min(i + 1, len(p) - 1)]
			way = (b - a) / np.linalg.norm(b - a)
			side = np.cross(way, [0, 0, 1.0] if abs(way[2]) < 0.9 else [1.0, 0, 0]) if side is None else side - way * (side @ way)
			side /= np.linalg.norm(side)
			up = np.cross(way, side)
			t = np.linspace(0, 2 * np.pi, columns, endpoint=False)
			rows.append(p[i] + r[i] * (np.cos(t)[:, None] * side + np.sin(t)[:, None] * up))
		self.loft(node, name, np.array(rows), finish, closed=True, copy=copy)
		if ends:
			for k, other, tag in ((0, 1, "a"), (-1, -2, "b")):
				self.cap(node, f"{name}.{tag}", rows[k], finish, rows[other].mean(0), copy=copy)

	def box(self, node, name, at, half, finish, axes=None, bevel=0.1, copy=0):
		# A block with bevelled edges
		at, a = np.asarray(at, float), np.eye(3) if axes is None else np.array(axes, float)
		b = min(bevel, min(half) * 0.45)
		x, y, z = half
		line = [(x - b, -y), (x, b - y), (x, y - b), (x - b, y), (b - x, y), (-x, y - b), (-x, b - y), (b - x, -y)]
		shrunk = [(np.sign(u) * (abs(u) - b), np.sign(v) * (abs(v) - b)) for u, v in line]
		rows = [[at + u * a[0] + v * a[1] + h * a[2] for u, v in l] for l, h in ((shrunk, -z), (line, b - z), (line, z - b), (shrunk, z))]
		self.solid(node, name, np.array(rows), finish, copy=copy, smooth=False)

	def pairs(self, node, name, rings, finish, ends=None, **how):
		for side, word in SIDES:
			self.solid(node, f"{name}.{word}", np.asarray(rings, float) * [1, side, 1], finish, ends, **how)


def steps(a, b, step):
	return np.linspace(a, b, max(2, int(np.ceil(abs(b - a) / step)) + 1))


def through(*knots):
	# Straight runs through (at, value) knots, held past the ends
	k = np.array(knots, float)
	return lambda v: np.interp(v, k[:, 0], k[:, 1])


# --- flat surfaces ------------------------------------------------------------------------
class Surface:
	# A wing, tailplane or fin as points: at(along, station, face), face 1 its upper or outer side, -1 the other
	def __init__(self, name):
		self.panel = A.Panel(name)
		self.front, self.back = self.panel.line[0], self.panel.line[1]

	def at(self, along, station, face):
		s = np.asarray(station, float)
		lean, half = self.panel.section(along, s)
		lean = lean + face * half
		v = np.full(np.shape(s), float(along))
		return np.stack([s, lean, v] if self.panel.upright else [s, v, lean], -1)

	def middle(self, along, station):
		return (self.at(along, station, 1) + self.at(along, station, -1)) / 2

	def ring(self, along, a, b, fore=None, aft=None, count=20, round_=9, under=(0.0, 0.0)):
		# A section between two stations: its upper face from the back forward, its front, its lower face back, its back. fore, aft:
		# None the skin's own edge or a square cut, 1 rounded out about the middle, -1 hollowed the same. under: how far the lower face
		# stops short of each station, for a surface that turns down past it
		t = (1 - np.cos(np.linspace(0, np.pi, count))) / 2
		s = a + (b - a) * t
		top, low = self.at(along, s[::-1], 1), self.at(along, a + under[0] + (b - a - sum(under)) * t, -1)

		def turned(p, q, way, sign):
			# An arc from p to q about their middle, out along `way` or into the piece
			middle, half = (p + q) / 2, (p - q) / 2
			k = np.linspace(0, np.pi, round_ + 2)[1:-1, None]
			return middle + half * np.cos(k) + np.array([way * sign * np.linalg.norm(half), 0, 0]) * np.sin(k)

		front = turned(top[-1], low[0], -1, fore) if fore else np.empty((0, 3))
		back = turned(low[-1], top[0], 1, aft) if aft else np.empty((0, 3))
		return np.vstack([top, front, low, back])


GAP = 0.35                                     # the slot round a control surface, guessed from the photos' thin dark lines
WING, TAIL, FIN = Surface("wing"), Surface("tailplane"), Surface("fin")
# Read off charts of dvids9067683 (above), dvids8591854 (below) and dvids6549028 (fin's outside), 2026-12-23
FLAP_IN, FLAPERON_IN, SPLIT, AILERON_OUT, TIP = 97.4, 84.2, 176.8, 231.3, 267.0      # the flaperon starts clear of the body's edge, which hides its last inches
BREAK = 118.6                                                   # how far out a wing that is shot through parts: where the flight core's strips that go begin, just inboard of the pylon
LEADING = lambda y: float(WING.front(y)) + 19.5                 # the leading-edge flap's hinge
FLAPERON = through((80.2, 577.3), (176.8, 547.3))               # the flaperon's front edge
AILERON = through((176.8, 560.8), (231.3, 545.0))               # and the aileron's
CUT = lambda y: 587.0 + (y - 80.5) * 0.9                        # the flaperon's inner corner, cut along the tailplane's leading edge
RUDDER = through((29.0, 639.0), (130.0, 582.0))                 # the rudder's hinge, by height
RUDDER_FOOT = 29.0
PIVOT = (659.3, 11.0)                                           # where the tailplane turns (references/research/pivot.py)


def lined(p, count, fore, round_=9):
	# A section from Surface.ring() drawn in by the skins' thickness, point for point: (the inside's outline, the heights of the skins over
	# and under any station). It stops short of an edge too thin to be hollow
	top, front, low, rear = np.split(p, np.cumsum([count, round_ if fore else 0, count]))
	over, under = (lambda s, line=line[np.argsort(line[:, 0])]: np.interp(s, line[:, 0], line[:, 2]) for line in (top, low))
	first, last = max(top[:, 0].min(), low[:, 0].min(), *front[:, 0]), min(top[:, 0].max(), low[:, 0].max(), *rear[:, 0])
	room = np.linspace(first, last, 400)
	room = room[over(room) - under(room) > 4 * SKIN]
	first, last = room.min() + SKIN, room.max() - SKIN
	along = lambda line: first + (last - first) * (line[:, 0] - line[:, 0].min()) / np.ptp(line[:, 0])
	inner = p.copy()
	inner[:, 0] = np.concatenate([along(top), np.full(len(front), first), along(low), np.full(len(rear), last)])
	share = np.concatenate([np.ones(count), np.linspace(1, 0, len(front) + 2)[1:-1], np.zeros(count), np.linspace(0, 1, len(rear) + 2)[1:-1]])
	roof, floor = over(inner[:, 0]) - SKIN, under(inner[:, 0]) + SKIN
	inner[:, 2] = floor + (roof - floor) * share
	return inner, over, under


def torn(m, node, name, section, mirror, way, deep, webs, count, fore):
	# The end of a piece where the wing parts, hidden while it is whole: the skins' cut edge, a hollow behind it `deep` along `way`
	# (1 outboard, -1 inboard) into the piece, its walls along the piece's own, and the spars' broken ends at `webs`. No face lies in
	# the cut's own plane, where it would flicker through the joint
	p = section(BREAK)
	near, back = (lined(section(BREAK + way * by), count, fore)[0] for by in (0.2, deep))
	out = np.array([0, way, 0]) * mirror
	m.loft(node, f"{name}.lip", np.array([p, near]) * mirror, "torn", closed=True, smooth=False, facing=-out)
	m.loft(node, f"{name}.hollow", np.array([near, back]) * mirror, "gap", closed=True, inward=True, smooth=False)
	m.cap(node, f"{name}.end", back * mirror, "gap", back.mean(0) * mirror + out)
	for k, (s, short, wide) in enumerate(webs):         # each spar's web and its two flanges, broken off a little way in, no two quite alike
		ends = []
		for by in (short, deep + 0.1):
			_, over, under = lined(section(BREAK + way * by), count, fore)
			ends.append((BREAK + way * by, float(under(s)) + SKIN, float(over(s)) - SKIN))
		for tag, across in (("web", 0.16), ("low", wide), ("high", wide)):
			rows = []
			for y, z0, z1 in ends:
				foot, top = {"web": (z0 - 0.05, z1 + 0.05), "low": (z0 - 0.05, z0 + 0.2), "high": (z1 - 0.2, z1 + 0.05)}[tag]
				rows.append([(s - across, y, foot), (s + across, y, foot), (s + across, y, top), (s - across, y, top)])
			rows = np.array(rows, float)
			rows[0, :, 1] -= way * short * (0.0 if tag == "web" else 0.45)
			rows[0, 2:, 1] += way * 0.35 * (k % 2)
			m.solid(node, f"{name}.spar.{k}.{tag}", rows * mirror, "torn", smooth=False)


SKIN = 0.28                                    # how thick the wing's skins read at the break, and where its spars' broken ends stand in it: station, how far in, half a flange's width. Guessed
WEBS = ((394.0, 0.9, 1.0), (420.0, 1.8, 1.3), (446.0, 0.7, 1.3), (472.0, 2.2, 1.3), (498.0, 1.1, 1.3), (524.0, 1.7, 1.3), (548.0, 0.8, 1.0))


def skin(count, round_=9, fore=False):
	# The finish of a ring() by column: the faces painted, what a slot hides in the gap's own
	return lambda i, j: "paint" if j < count - 1 or count + (round_ if fore else 0) <= j < 2 * count + (round_ if fore else 0) - 1 else "gap"


def wings(m):
	n = 24
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		home = m.joint(f"wing_{word}", (0, 0, 0), None, "morph")
		outer = m.joint(f"wing_outer_{word}", (0, 0, 0), None, "morph")          # what comes away when the wing is torn, with all that hangs on it
		flex = {}
		for name, y, tag, parent in (("leading", 180.0, "leading", None), ("leading", 180.0, "leading_outer", outer), ("flaperon", 128.0, "flaperon", None), ("flaperon", 128.0, "flaperon_outer", outer), ("aileron", 204.0, "aileron", outer)):
			at = {"leading": LEADING, "flaperon": FLAPERON, "aileron": AILERON}[name](y)
			flex[tag] = m.joint(f"flex_{tag}_{word}", WING.middle(y, at) * mirror, parent, "bend")      # the two halves of one turn on the same hinge, so that no crack opens between them

		def piece(node, name, section, stations, finish, ends, cut, deep=0.0, webs=(), fore=False):
			# A tube of sections with its ends closed; cut: the end where the wing parts, 0 the first, -1 the last
			rows = np.array([section(y) for y in stations]) * mirror
			if cut is None:
				return m.solid(node, name, rows, finish, ends)
			m.loft(node, name, rows, finish, closed=True)
			far = -1 - cut
			m.cap(node, f"{name}.{'a' if far == 0 else 'b'}", rows[far], ends or "gap", rows[1 if far == 0 else -2].mean(0))
			torn(m, node, f"break.{name}", section, mirror, 1 if cut == 0 else -1, deep, webs, n, fore)

		def block(name, y0, y1, fore, aft, step=9.0, under=0.0, node=home, cut=None):
			def section(y):
				a = LEADING(y) + GAP if fore else float(WING.front(y))
				b = aft(y) if aft else float(WING.back(y))
				return WING.ring(y, a, b, -1 if fore else None, -1 if aft and name != "root" else None, n, under=(1.0 if fore else 0.0, under))

			piece(node, f"wing.{name}.{word}", section, steps(y0, y1, step), skin(n, fore=fore), "gap" if name != "tip" else "paint", cut, 5.0, WEBS, fore)

		block("root", 62.0, FLAPERON_IN - 0.6, False, lambda y: 577.0)
		block("heel", FLAPERON_IN - 0.6, FLAP_IN - GAP, False, lambda y: FLAPERON(y) - GAP, under=1.2)
		block("inner", FLAP_IN - GAP, BREAK, True, lambda y: FLAPERON(y) - GAP, under=1.2, cut=-1)
		block("middle", BREAK, SPLIT, True, lambda y: FLAPERON(y) - GAP, under=1.2, node=outer, cut=0)
		block("outer", SPLIT, AILERON_OUT + GAP, True, lambda y: AILERON(y) - GAP, under=0.7, node=outer)
		block("tip", AILERON_OUT + GAP, TIP, True, None, 5.0, node=outer)

		def control(name, joint, y0, y1, a, b, front, step=9.0, cut=None):
			# A piece that turns: front says whether it hangs ahead of its hinge
			piece(joint, f"{name}.{word}", lambda y: WING.ring(y, a(y), b(y), None if front else 1, 1 if front else None, n), steps(y0, y1, step), skin(n, fore=not front), "paint", cut, 1.6, fore=not front)

		pin = lambda at, y: WING.middle(y, at(y)) * mirror
		for tag, y0, y1, cut in (("leading", FLAP_IN + GAP, BREAK, -1), ("leading_outer", BREAK, TIP - 0.1, 0)):
			joint = m.joint(f"flap_{tag}_{word}", pin(LEADING, FLAP_IN), flex[tag], "rotate", -side * (pin(LEADING, TIP) - pin(LEADING, FLAP_IN)), "slat", WHOLE)
			control(tag.replace("_", "."), joint, y0, y1, lambda y: float(WING.front(y)), LEADING, True, cut=cut)
		joint, beyond = (m.joint(f"{tag}_{word}", pin(FLAPERON, FLAPERON_IN), flex[tag], "rotate", side * (pin(FLAPERON, SPLIT) - pin(FLAPERON, FLAPERON_IN)), f"trailing.{word}", WHOLE) for tag in ("flaperon", "flaperon_outer"))
		corner = 80.5 + (611.4 - 587.0) / 0.9       # where the cut meets the trailing edge
		stations = np.unique(np.concatenate([steps(FLAPERON_IN + GAP, corner, 4.5), steps(corner, BREAK, 9.0)]))
		piece(joint, f"flaperon.{word}", lambda y: WING.ring(y, FLAPERON(y), min(float(WING.back(y)), CUT(y)), 1, None, n), stations, skin(n, fore=True), "paint", -1, 1.6, fore=True)
		control("flaperon.outer", beyond, BREAK, SPLIT - GAP, FLAPERON, lambda y: float(WING.back(y)), False, cut=0)
		joint = m.joint(f"aileron_{word}", pin(AILERON, SPLIT), flex["aileron"], "rotate", side * (pin(AILERON, AILERON_OUT) - pin(AILERON, SPLIT)), f"aileron.{word}", WHOLE)
		control("aileron", joint, SPLIT + GAP, AILERON_OUT - GAP, AILERON, lambda y: float(WING.back(y)), False)


def tail(m):
	n = 24
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		joint = m.joint(f"tailplane_{word}", np.array([PIVOT[0], 77.5, PIVOT[1]]) * mirror, None, "rotate", (0, 1, 0), f"stabilator.{word}", WHOLE)
		# its inner end keeps off the body's edge and the boom's side, which draw in toward the tail
		x = (1 - np.cos(np.linspace(0, np.pi, n))) / 2
		chord = np.concatenate([x[::-1], x])
		clear = through((585.0, 83.5), (600.0, 82.4), (712.0, 75.1))
		y0 = np.full(2 * n, 80.0)
		for _ in range(12):
			y0 = clear(TAIL.front(y0) + chord * (TAIL.back(y0) - TAIL.front(y0)))
		rows = []
		for k in np.linspace(0, 1, 4)[:-1]:
			y = y0 + (92.0 - y0) * k
			rows.append([TAIL.at(v, float(TAIL.front(v)) + c * float(TAIL.back(v) - TAIL.front(v)), 1 if i < n else -1) for i, (v, c) in enumerate(zip(y, chord))])
		rows += [TAIL.ring(v, float(TAIL.front(v)), float(TAIL.back(v)), None, None, n) for v in np.concatenate([steps(92.0, 109.2, 5.0), steps(109.2, 174.0, 9.0)[1:]])]
		m.solid(joint, f"tailplane.{word}", np.array(rows) * mirror, skin(n), "paint")
		# the fin stands on the boom, its foot inside the skin; the rudder hangs behind its hinge down to the stub
		low = np.array([FIN.ring(z, float(FIN.front(z)), float(FIN.back(z)), None, None, n) for z in steps(14.0, RUDDER_FOOT - GAP, 5.0)])
		foot = low[0] + (low[0] - low[1]) * 1.2
		m.solid("airframe", f"fin.stub.{word}", np.concatenate([[foot], low]) * mirror, skin(n), "paint")
		high = np.array([FIN.ring(z, float(FIN.front(z)), RUDDER(z) - GAP, None, -1, n) for z in steps(RUDDER_FOOT - GAP, 130.0, 9.0)])
		m.solid("airframe", f"fin.{word}", high * mirror, skin(n), "paint")
		pin = lambda z: FIN.middle(z, RUDDER(z)) * mirror
		joint = m.joint(f"rudder_{word}", pin(RUDDER_FOOT), None, "rotate", pin(RUDDER_FOOT) - pin(130.0), f"rudder.{word}", WHOLE)
		m.solid(joint, f"rudder.{word}", np.array([FIN.ring(z, RUDDER(z), float(FIN.back(z)), 1, None, n) for z in steps(RUDDER_FOOT + GAP, 129.9, 9.0)]) * mirror, skin(n, fore=True), "paint")


# --- body aft of the wing: the engines' skirts, the booms, the nozzles ------------------------
PART = 600.0                                   # where the body's skin parts into the engines' and the booms'
INNER, BEAM, ENGINE = 45.2, 7.9, 25.55         # the booms' inner sides, half the middle beam's width, the engines' middles
TOOTH, NOTCH = 616.8, 608.4                    # the skirts' saw edges
FLAP, HALF = 628.0, 17.2                       # the nozzle flaps' hinges, half their width
# The booms' swept aft edges: buttline, station and height at the inner end, the middle and the outer end (solved points)
BOOM = {"inner": (45.1, 685.5, 8.0), "middle": (60.0, 698.5, 9.3), "outer": (74.4, 710.8, 10.5)}
# The middle beam: station, half width, its top and its underside; the fairing under it: station, half width, bottom, top
STINGER = ((604.0, 7.9, 19.0, -8.0), (616.0, 7.8, 18.8, -8.0), (640.0, 7.4, 17.8, -5.0), (660.0, 6.7, 14.6, 0.5), (684.0, 5.6, 9.6, 7.0), (690.4, 0.3, 8.4, 7.8))
KEEL = ((552.5, 0.3, -16.6, -15.0), (562.0, 2.6, -17.6, -10.0), (580.0, 3.6, -18.0, -6.0), (605.0, 3.8, -16.0, -6.0), (622.0, 3.4, -12.5, -5.0), (645.0, 1.2, -5.5, -3.0))
# The flaps: height of the foot at its sides and middle, of the mouth at the hinge, and the point's station and height; the
# walls between them: station and height round their edge. Heights from dvids6737733 (astern), plan from dvids8591854 and 9067683
NOZZLE = {
	"upper": {"foot": (22.5, 29.5), "mouth": 16.5, "tip": (662.0, 18.5), "swell": 2.0},
	"lower": {"foot": (-7.5, -13.5), "mouth": -1.5, "tip": (662.0, -3.0), "swell": 1.5},
	"wall": ((612.0, -8.0), (612.0, 23.0), (640.0, 19.5), (655.0, 12.5), (655.0, 3.5), (640.0, -3.0)),
	"open": 0.16,
}


def saw(y):
	# How far aft the engines' skin runs, by how far out: two teeth an engine
	y = np.abs(np.asarray(y, float))
	slope = (TOOTH - NOTCH) / 10.0
	return np.maximum(TOOTH - slope * np.minimum(np.abs(y - (ENGINE - 10.0)), np.abs(y - (ENGINE + 10.0))), PART + 0.5)


def across(name, s):
	# A skin's height by distance out at one station: (out, up) from the middle to the sharp edge
	g = A.Skin(name).grid(np.array([s]))[0]
	p = g[:, [2, 1]]
	return p[::-1] if name == "top" else p


# The hollow between the engines and the booms: depth, the stations it grows between, middle and half width across, fitted to
# surface.py's readings there. The swelling under each boom behind it, over what turns the tailplane: depth, station, reach
# ahead and behind, buttline, half width and lean, fitted to its outlines in dvids6158900 and dvids9067672
HOLLOW = (6.35, 520.0, 625.0, 78.0, 24.0)
SWELL = (12.2, 656.0, 50.0, 76.0, 64.0, 13.75, 0.122)
bump = lambda x: (1 - np.clip(np.square(x), 0, 1)) ** 2


def hollow(s, y, edge):
	# How far the underside rises into the hollow, by its distance in from the sharp edge
	high, start, end, middle, half = HOLLOW
	t, f = np.clip((s - start) / (end - start), 0, 1), np.clip((edge - y) / 6, 0, 1)
	return high * t * t * (3 - 2 * t) * bump((y - middle) / half) * f * (2 - f)


def least(thick, floor):
	# A thickness held above a floor, rounded where the two meet
	d = thick - floor
	return floor + (d + np.sqrt(d * d + 0.81 * floor * floor)) / 2


def raised(low, top):
	# The underside's rings with the hollow in them, stopped short of the upper skin's
	s, z, y = low[..., 0], low[..., 1], low[..., 2]
	edge = low[:, -1:, 2]
	crown = np.array([np.interp(a, b[::-1, 2], b[::-1, 1]) for a, b in zip(y, top)])
	z = np.where(s > HOLLOW[1], crown - least(crown - z - hollow(s, y, edge), np.minimum(0.4 * np.clip(edge - y, 0, None), 2.0) * np.clip((s - HOLLOW[1]) / 40, 0, 1)), z)
	return np.stack([s, z, y], -1)


def swell(s, y, end, side):
	# How far the boom's underside hangs, dying away at its aft edge and its outer side
	deep, peak, fore, behind, middle, half, lean = SWELL
	f, g = np.clip((end - s) / 20, 0, 1), np.clip((side - y) / 5, 0, 1)
	return deep * bump((s - peak) / np.where(s < peak, fore, behind)) * bump((y - middle - lean * (s - 640)) / half) * f * (2 - f) * g * (2 - g)


TABLES = {}


def table(name):
	# A skin's heights on a net of stations and distances out an inch and a quarter inch apart, made once
	if name not in TABLES:
		s = np.arange({"front": 60.0, "cowl": 226.0, "top": 60.0}[name], {"front": 266.5, "cowl": 616.5, "top": 616.5}[name])
		out = np.arange(0, 112.01, 0.25)
		grid = A.Skin(name).grid(s)
		if name == "cowl":
			grid = raised(grid, A.Skin("top").grid(s))
		rows = [np.interp(out, *(g[:, [2, 1]][::-1] if name == "top" else g[:, [2, 1]]).T) for g in grid]
		TABLES[name] = s, out, np.array(rows)
	return TABLES[name]


def height(name, s, y):
	# The skin's height at places: s and y broadcast together; past 616 carried on along its slope
	s, y = np.broadcast_arrays(np.asarray(s, float), np.asarray(y, float))
	grid, out, z = table(name)
	i = np.clip(((s - grid[0]) // 1).astype(int), 0, len(grid) - 2)
	j = np.clip((y // 0.25).astype(int), 0, len(out) - 2)
	u, v = np.where(s > grid[-1], s - grid[i], np.clip(s - grid[i], 0, 1)), np.clip(y / 0.25 - j, 0, 1)
	return (z[i, j] * (1 - v) + z[i, j + 1] * v) * (1 - u) + (z[i + 1, j] * (1 - v) + z[i + 1, j + 1] * v) * u


def aft(m):
	# The engines' skirts: the skin carried on from PART to the saw edge, above and below
	for name, sign in (("top", 1), ("cowl", -1)):
		line = across(name, PART)[:, 0]
		out = np.unique(np.round(np.concatenate([line[(line > 0) & (line < INNER)], [0.0, BEAM, ENGINE - 10, ENGINE, ENGINE + 10, INNER]]), 4))
		end = saw(out)
		s = PART + (end - PART) * np.linspace(0, 1, 7)[:, None]
		y = np.broadcast_to(out, s.shape)
		z = height(name, s, y)
		m.pair("airframe", f"skirt.{name}", np.stack([s, y, z], -1), "paint", inside=(605, ENGINE, 5))
		m.pair("airframe", f"skirt.{name}.edge", np.stack([np.stack([end, out, z[-1]], -1), np.stack([end - 0.4, out, z[-1] - sign * 1.7], -1)]), "gap", facing=(1, 0, 0), smooth=False)
	booms(m)
	beam(m)
	# what closes the slots between the nozzles' walls and the booms and beam, inside the skirts
	for name, a, b in (("inner", 0.0, ENGINE - HALF + 0.3), ("outer", ENGINE + HALF - 0.3, INNER + 0.2)):
		y = np.linspace(a, b, 5)
		s = saw(y) - 2.5                                                  # along the skirts' teeth, so that it meets the walls' front ends
		m.pair("airframe", f"slot.{name}", np.stack([np.stack([s, y, height(k, s, y) - d], -1) for k, d in (("top", 0.2), ("cowl", -0.2))]), "gap", facing=(1, 0, 0), smooth=False)
	for side, word in SIDES:
		nozzle(m, side, word)


def booms(m):
	# Each boom a wedge from the body's skin to its swept aft edge, its inner side a flat wall beside the nozzle
	b = BOOM
	edge = lambda y, k: np.interp(y, [b[n][0] for n in ("inner", "middle", "outer")], [b[n][k] for n in ("inner", "middle", "outer")])
	top, low = across("top", PART), across("cowl", PART)
	out = np.unique(np.round(np.concatenate([[INNER], top[top[:, 0] > INNER + 0.5][:, 0], low[low[:, 0] > INNER + 0.5][:, 0]]), 4))
	out = out[np.concatenate([[True], np.diff(out) > 0.4])]
	last = max(top[-1, 0], low[-1, 0])
	out = np.unique(np.round(np.concatenate([out, np.arange(50, 80, 2.0)]), 4))
	out = out[np.concatenate([[True], np.diff(out) > 0.4])]
	t = np.linspace(0, 1, 24)[:, None]
	rows = {}
	for name in ("top", "cowl"):
		z0 = height(name, PART, out)
		slope = (z0 - height(name, PART - 6, out)) / 6
		y = out + (np.interp(out, [INNER, last], [b["inner"][0], b["outer"][0]]) - out) * t       # its outer side draws in to the edge's end
		end, tip = edge(y[-1], 1), edge(y[-1], 2)
		s = PART + (end - PART) * t
		long = end - PART
		# leaves with the skin's own slope and arrives at the edge along a straight line
		bow = (slope * long - (tip - z0)) * t * (1 - t) ** 2
		z = z0 + (tip - z0) * t + bow
		if name == "cowl":
			z = z - swell(s, y, end, y[:, -1:])
			crown = rows["top"][..., 2]
			z = crown - least(crown - z, np.minimum(np.minimum(0.4 * (y[:, -1:] - y), 2.0), 0.1 * long * (1 - t)) * eased(t, 0, 0.2))
		rows[name] = np.stack([s, y, z + (0.07 if name == "top" else -0.07) * t], -1)
	m.pair("airframe", "boom.top", rows["top"], "paint", inside=(640, 60, 6))
	m.pair("airframe", "boom.low", rows["cowl"], "paint", inside=(640, 60, 6))
	m.pair("airframe", "boom.edge", np.stack([rows["top"][-1], rows["cowl"][-1]]), "paint", facing=(1, 0, 0), smooth=False)
	wall = np.stack([rows["top"][:, 0] * (1 - k) + rows["cowl"][:, 0] * k for k in np.linspace(0, 1, 5)], 1)
	m.pair("airframe", "boom.wall", wall, "paint", facing=(0, -1, 0), smooth=False)
	side = np.stack([rows["top"][:, -1], rows["cowl"][:, -1]], 1)
	m.pair("airframe", "boom.side", side, "paint", facing=(0, 1, 0), smooth=False)
	# the skirt's own underside where it reaches out over the slot between the nozzle and the boom's wall
	y = np.linspace(ENGINE + HALF - 0.2, INNER + 0.1, 4)
	for name, sign in (("top", 1), ("cowl", -1)):
		s = saw(y) + np.array([-9.0, -0.05])[:, None]
		m.pair("airframe", f"skirt.under.{name}", np.stack(np.broadcast_arrays(s, y, height(name, s, np.broadcast_to(y, s.shape)) - sign * 0.15), -1), "gap", facing=(0, 0, -sign), smooth=False)


def beam(m):
	# The middle beam between the nozzles, a six-sided wedge to its point, and the shallow fairing under it
	rows = []
	for s, half, up, low in STINGER:
		d = min(0.8, 0.35 * (up - low))                                  # its bevels, no deeper than its thin tip leaves room for
		rows.append([[s, half * 0.86, up], [s, half, up - d], [s, half, low + d], [s, half * 0.8, low], [s, -half * 0.8, low], [s, -half, low + d], [s, -half, up - d], [s, -half * 0.86, up]])
	m.solid("airframe", "beam", np.array(rows), "paint", smooth=False)
	rows = []
	for s, half, low, high in KEEL:
		rows.append([[s, half, high], [s, half * 0.7, low], [s, -half * 0.7, low], [s, -half, high]])
	m.solid("airframe", "keel", np.array(rows), "paint", smooth=False)


def nozzle(m, side, word):
	# One engine's: the plates behind the skirt, the two flaps that turn, the fixed walls between them, and what shows inside
	n = NOZZLE
	mirror = np.array([1, side, 1])
	x = np.linspace(-1, 1, 17)
	place = lambda s, x, z: np.stack(np.broadcast_arrays(np.asarray(s, float), ENGINE + np.asarray(x) * HALF, np.asarray(z, float)), -1)
	edges = {}
	for name, sign in (("upper", 1), ("lower", -1)):
		f = n[name]
		crown = lambda k: f["foot"][0] + (f["foot"][1] - f["foot"][0]) * (1 - np.abs(x) ** 2.2) if k == 1 else None
		skirt = height("top" if sign > 0 else "cowl", saw(ENGINE + x * HALF), ENGINE + x * HALF) - sign * 1.5
		foot = crown(1)
		rows = [place(saw(ENGINE + x * HALF) - 3, x, skirt)]
		for t in (0.35, 0.7, 1.0):
			rows.append(place(saw(ENGINE + x * HALF) * (1 - t) + (FLAP - 0.4) * t, x, skirt * (1 - t) + foot * t))
		m.loft("airframe", f"nozzle.plate.{name}.{word}", np.array(rows) * mirror, "nozzle", inside=(620, side * ENGINE, 7))
		edges[name] = np.array(rows)[:, [0, -1]][..., [0, 2]]
		# the flap: its outer face rises from the foot, folds along the middle and ends in a point; its inner face is flat
		end = f["tip"][0] - np.abs(x) * HALF * 0.985
		outer, inner = [], []
		for t in np.linspace(0, 1, 9):
			s = FLAP + (end - FLAP) * t
			run = (s - FLAP) / (f["tip"][0] - FLAP)
			ridge = foot + (f["tip"][1] - f["foot"][1]) * run + sign * f["swell"] * np.sin(np.pi * np.clip(run, 0, 1)) * (1 - np.abs(x))
			line = f["mouth"] + (f["tip"][1] - f["mouth"]) * run
			outer.append(place(s, x, line + sign * 0.12 + sign * np.maximum(sign * (ridge - line), 0.0) * (1 - t ** 3)))
			inner.append(place(s, x, line - sign * 0.12))
		hinge = np.array([FLAP, side * ENGINE, f["foot"][1] - sign * 6.0])
		vector = m.joint(f"vector_{word}_{name}", hinge, None, "rotate", (0, 1, 0), f"vector.{word}", WHOLE)
		joint = m.joint(f"nozzle_{word}_{name}", hinge, vector, "rotate", (0, -sign, 0), "nozzle", [[0, 0], [1, n["open"]]])
		ring = np.concatenate([np.array(outer), np.array(inner)[:, ::-1]], 1) * mirror
		m.solid(joint, f"nozzle.flap.{name}.{word}", ring, lambda i, j: "nozzle" if j < 17 else "liner")
		# its apron, which slides under the plate and closes the joint as it turns
		apron = np.array([place(FLAP + 0.3 - d, x * 0.985, foot - sign * k) for d, k in ((0.0, 0.3), (1.2, 0.76), (2.4, 1.21), (3.4, 1.6), (3.7, 3.4))])      # its front end turned in, behind the joint however steeply it is looked into
		m.loft(joint, f"nozzle.apron.{name}.{word}", apron * mirror, "nozzle", inside=(620, side * ENGINE, 7))
		m.loft(joint, f"nozzle.apron.lining.{name}.{word}", (apron - [0, 0, sign * 0.1]) * mirror, "gap", inside=(620, side * ENGINE, 7), inward=True)      # looked into past the flap's side
		# and its seal, an arc about the hinge just behind the throat's end, which closes the mouth however far it has turned
		reach = abs(hinge[2] - f["mouth"]) - 0.08
		seal = np.array([place(FLAP - reach * np.sin(a), x * 0.985, hinge[2] - sign * reach * np.cos(a)) for a in np.radians(np.linspace(-2, 34, 9))])
		m.loft(joint, f"nozzle.seal.{name}.{word}", seal * mirror, "liner", inside=(620, side * ENGINE, 7.5), inward=True)
		throat = np.array([place(s, x, z) for s, z in ((596.0, sign * 11 + 7.5), (612.0, sign * 9.5 + 7.6), (FLAP + 0.2, f["mouth"]))])
		# what the slots round the turned flap look into: the plate's own inside, and a wall across ahead of all that turns
		under = [saw(ENGINE + x * HALF) * (1 - t) + (FLAP - 0.4) * t for t in (0.55, 0.8, 1.0)], [skirt * (1 - t) + foot * t - sign * 0.1 for t in (0.55, 0.8, 1.0)]
		m.loft("airframe", f"nozzle.plate.lining.{name}.{word}", np.array([place(s, x, z) for s, z in zip(*under)]) * mirror, "gap", inside=(620, side * ENGINE, 7), inward=True)
		t = (621.5 - saw(ENGINE + x * HALF)) / (FLAP - 0.4 - saw(ENGINE + x * HALF))
		low = np.interp(621.5, throat[:, 0, 0], throat[:, 0, 2])
		m.loft("airframe", f"nozzle.bulkhead.{name}.{word}", np.array([place(621.5, x, np.full(len(x), low)), place(621.5, x, skirt * (1 - t) + foot * t)]) * mirror, "gap", facing=(1, 0, 0), smooth=False)
		m.loft("airframe", f"nozzle.throat.{name}.{word}", throat * mirror, "liner", inside=(610, side * ENGINE, 7.5), inward=True)
	for k in (-1, 1):                             # the throat's sides, from the duct to where the fixed walls begin
		sides = np.array([place(s, k * 0.998, 7.55 + z * np.linspace(-1, 1, 5)) for s, z in ((596.0, 11.0), (604.0, 10.2), (613.0, 9.4))])
		m.loft("airframe", f"nozzle.side.{k}.{word}", sides * mirror, "liner", inside=(604, side * ENGINE, 7.5), inward=True)
	for k, wall in ((-1, n["wall"]), (1, n["wall"])):
		line = np.array(wall, float)          # up its front, back along its top, down to its point and forward along its foot
		above, below = (edges[q][:, 0 if k < 0 else 1] for q in ("upper", "lower"))
		line = np.vstack([below[::-1], above, line[(line[:, 0] > FLAP)]])
		near = np.where(line[:, 0] > FLAP - 0.01, 0.25, -0.1)               # into the plates' edges ahead of the flaps, clear of the flaps themselves
		faces = np.array([np.stack([line[:, 0], ENGINE + k * (HALF + d), line[:, 1]], -1) for d in (near, np.full(len(line), 1.1))]) * mirror
		m.solid("airframe", f"nozzle.wall.{k}.{word}", faces, "nozzle", smooth=False)
	turn = np.linspace(0, 2 * np.pi, 33)[:-1]
	square = lambda a, p: np.sign(a) * np.abs(a) ** p
	tube = np.array([[[s, ENGINE + w * square(np.sin(a), p), 7.5 + h * square(np.cos(a), p)] for a in turn] for s, w, h, p in ((598.0, HALF, 11.0, 0.25), (580.0, 18.5, 14.0, 0.6), (560.0, 19.5, 19.0, 1.0), (505.0, 19.5, 19.0, 1.0))]) * mirror
	wide = np.maximum(np.abs(np.sin(turn)), np.abs(np.cos(turn)))
	tube[0] = np.stack([np.full(len(turn), 598.0), ENGINE + HALF * np.sin(turn) / wide, 7.5 + 11.0 * np.cos(turn) / wide], -1) * mirror      # square where the throat's flat sides take over
	m.loft("airframe", f"nozzle.duct.{word}", tube[:2], "liner", closed=True, inward=True)
	m.loft("airframe", f"nozzle.burner.{word}", tube[1:], "burner", closed=True, inward=True)
	m.cap("airframe", f"nozzle.back.{word}", tube[-1], "burner", tube[-1].mean(0) - [40, 0, 0])
	# across its front the turbine's cone and the vanes behind it, dark against the flame
	middle = np.array([505.0, side * ENGINE, 7.5])
	m.tube("airframe", f"nozzle.cone.{word}", [middle + [d, 0, 0] for d in (-1.0, 4.0, 12.0, 19.0, 21.0)], [7.2, 7.2, 5.4, 2.0, 0.2], "dark", columns=24)
	for i in range(15):
		a = 2 * np.pi * i / 15
		out, across = np.array([0, np.cos(a), np.sin(a)]), np.array([0, -np.sin(a), np.cos(a)])
		vane = [[middle + [s, 0, 0] + out * r + across * w for s, w in ((1.0, -0.2), (5.0, -0.9), (9.0, 0.0), (5.0, 0.9), (1.0, 0.2))] for r in (5.0, 19.2)]
		m.solid("airframe", f"nozzle.vane.{word}", vane, "dark", copy=i, smooth=False)


DIMPLE = (88.7, 5.0, 1.25)                     # the hollow round the nose's upper sensor: station, radius and depth. The photos' point lies that far under the crown the outlines give


# --- body ---------------------------------------------------------------------------------------
def E(grid):
	return np.asarray(grid, float)[..., [0, 2, 1]]


def body(m):
	import parts
	fine = 3.0
	g, slot = parts.top(SHAPE, fine, PART, tuple(np.arange(DIMPLE[0] - DIMPLE[1], DIMPLE[0] + DIMPLE[1] + 0.1, 0.75)))
	near = np.clip(np.hypot(g[..., 0] - DIMPLE[0], g[..., 2]) / DIMPLE[1], 0, 1)
	g[..., 1] -= DIMPLE[2] * (1 - near ** 2) ** 2                          # the sensor ahead of the windscreen sits in a hollow
	m.pair("airframe", "top", E(g), "paint", inside=(300, 10, -5))
	low, _ = parts.cowl(SHAPE, fine, PART)
	low = raised(low, A.Skin("top").grid(low[:, 0, 0]))
	m.pair("airframe", "cowl", E(low), "paint", inside=(400, 30, 8))
	lip, duct, inner = inlets(m, low, g[:, 0, 0])
	front = E(A.Skin("front").grid(np.unique(np.concatenate([[0, .6, 1.5, 3, 5, 8], parts.stations(12, 266, fine, SHAPE["breaks"])]))))      # a ring where the edge turns out to the inlet, or the slot's wall cuts across the corner
	front[..., 1] = beside(front, lip, duct)
	m.pair("airframe", "front", front, "paint", inside=(150, 5, 5))
	wall = shoulder(front, lip, duct)
	m.pair("airframe", "shoulder", wall[wall[:, 0, 0] < 241], "paint", inside=(230, 5, 5))
	aft = front[len(front) - len(wall):]
	diverter(m, E(low[0]), inner, np.concatenate([aft, wall[:, 1:]], 1), wall, E(g))


# --- inlets ---------------------------------------------------------------------------------------
OVER = 11.0                                    # the height of the ducts' middles over the weapon bays
BAYS = (-8.6, 51.8)                             # what they must clear there: the main bay's roof, and the side bay's back where w = b - this
FACE = (446.0, 25.55, 8.0, 19.5)               # the engine's front face: station, middle and radius, guessed from its length and the room the ducts and the main legs leave


def spaced(line, count):
	# A line of points read again at even distances along it
	p = np.asarray(line, float)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	want = np.linspace(0, step[-1], count)
	return np.stack([np.interp(want, step, p[:, k]) for k in range(3)], 1)


def alike(a, b):
	# Two lines between the same ends, each read at both lines' own points
	way = [np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]) for q in (a, b)]
	way = [w / w[-1] for w in way]
	t = np.unique(np.round(np.concatenate(way), 6))
	return [np.stack([np.interp(t, w, q[:, k]) for k in range(3)], 1) for w, q in zip(way, (a, b))]


def eased(x, a, b):
	t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


def mitred(ring, corner):
	# A ring drawn inward past a sharp corner, where its two sides cross: each ends where they meet, its points spread again
	flat = ring[:, 1:]
	turn = lambda a, b: a[0] * b[1] - a[1] * b[0]
	found = None
	for reach in range(2, 24):                                 # the crossing farthest from the corner is looked for last, so it wins
		for i in range(max(corner - reach, 0), corner):
			j = i + reach
			if j < corner or j + 1 >= len(ring):
				continue
			a, b, c = flat[i + 1] - flat[i], flat[j + 1] - flat[j], flat[j] - flat[i]
			if abs(turn(a, b)) < 1e-9:
				continue
			u, v = turn(c, b) / turn(a, b), turn(c, a) / turn(a, b)
			if 0 <= u <= 1 and 0 <= v <= 1:
				found = i, j, (ring[i] + u * (ring[i + 1] - ring[i]) + ring[j] + v * (ring[j + 1] - ring[j])) / 2
	if found is None:
		return ring
	i, j, meet = found
	first, last = max(i - 6, 0), min(j + 7, len(ring) - 1)     # spread over a few points beyond, so none crowd
	out = ring.copy()
	out[first:corner + 1] = spaced(np.vstack([ring[first:i + 1], meet]), corner + 1 - first)
	out[corner:last + 1] = spaced(np.vstack([meet, ring[j + 1:last + 1]]), last + 1 - corner)
	return out


def inlets(m, low, stations):
	c = {k: np.array(v)[[0, 2, 1]] for k, v in SHAPE["mouth"].items()}
	fore = np.array([213.3, 18.4, -17.4])      # the bottom inner corner is cut across: its forward end
	start = E(low[0])
	outer = start[start[:, 1] >= c["lower_inner"][1]]
	edge = [A.curved(SHAPE["body"]["top"]["edge"], k, SHAPE["breaks"]) for k in (1, 2)]
	upper = np.stack([np.array([v, edge[0](v), edge[1](v)]) for v in np.linspace(225.7, 194.1, 12)])
	inner = np.array([upper[-1], fore, c["lower_inner"]])
	# the lip's outline, from the bottom inner corner round by the outer side and the top, then its bevel in to the opening
	sides = [spaced(outer, 34), spaced(upper, 14), spaced(inner[:2], 14), spaced(inner[1:], 4)]
	ring = np.vstack([*(q[:-1] for q in sides[:3]), sides[3]])                  # the bottom inner corner stands off the belly's own points
	n = len(ring)
	middle = ring.mean(0)
	along = np.roll(ring, -1, 0) - np.roll(ring, 1, 0)
	inward = np.stack([np.zeros(n), along[:, 2], -along[:, 1]], 1)
	for _ in range(3):
		inward = np.roll(inward, 1, 0) + 2 * inward + np.roll(inward, -1, 0)
	inward /= np.linalg.norm(inward, axis=1, keepdims=True)
	inward *= np.sign(((middle - ring) * inward).sum(1).mean())
	# how wide the bevel is all round, as dvids8603275 shows it: 5 in outboard, 2 to 3 below and above, 1.5 beside the body
	wide = np.repeat([5.0, 2.2, 1.6, 2.2], [33, 13, 13, 4]).astype(float)
	low_ = slice(0, 14)
	wide[low_] = 2.6
	for _ in range(6):
		wide = (np.roll(wide, 1) + 2 * wide + np.roll(wide, -1)) / 4
	rows = [ring]
	for t, back in ((0.12, 0.2), (0.5, 3.5), (0.85, 7.0), (1.0, 10.5)):
		rows.append(mitred(ring + inward * (wide * t)[:, None] + [back, 0, 0], 33))
	lip = np.array(rows)
	mouth = lip[-1]
	hub = mouth[:, 1:].mean(0)
	turn = np.arctan2(mouth[:, 2] - hub[1], mouth[:, 1] - hub[0])
	# The duct climbs over the main bay and draws in past the side one on its way to the engine
	over = lambda s: hub[1] + (OVER - hub[1]) * eased(s, 226, 300) + (FACE[2] - OVER) * eased(s, 400, FACE[0])
	path = lambda s: np.stack([hub[0] + (FACE[1] - hub[0]) * eased(s, 226, 335), over(s)], -1)
	begin, sill = mouth[:, 0], mouth[:, 2] - 3.0
	climb = lambda s, last: 0.5 * np.clip((s - begin) / (last - begin), 0, 1) + 0.5 * eased((s - begin) / (last - begin), 0, 1)
	duct = [mouth]
	for t in np.concatenate([np.linspace(0, 0.09, 10)[1:], np.linspace(0.09, 1, 28)[1:]]):
		s = mouth[:, 0] + (FACE[0] - mouth[:, 0]) * t
		run = np.full(n, 226.0 + (FACE[0] - 226.0) * t)                      # how far it has come, the same all round the ring
		k = eased(run, 226, 335)[:, None]
		p = path(run) + (mouth[:, 1:] - hub) * (1 - k) + FACE[3] * np.stack([np.cos(turn), np.sin(turn)], 1) * k
		floor = BAYS[0] - 6 * eased(s, 412, 445)                             # over the main bay's roof
		slope = p[:, 0] - BAYS[1] - 40 * eased(s, 404, 430)                  # and inside the side bay's back
		for wall, last in ((floor, np.maximum(258.5, begin + 14)), (slope, 272.0)):      # climbing to them from the mouth
			wall = np.where(wall > sill, sill + (wall - sill) * climb(s, last), wall)
			d = p[:, 1] - wall
			p[:, 1] = wall + (d + np.sqrt(d * d + 2.0 + 14.0 * eased(run, 226, 250))) / 2      # a rounded maximum
		duct.append(np.column_stack([s, p]))
	duct = np.array(duct)
	# between the lip's straight steps and the skins', which turn at other points along the same two edges: else slits open there
	held = np.concatenate([[225.7], stations[(stations > 194.2) & (stations < 225.6)][::-1], [194.1]])
	seams = [("outer", alike(ring[:len(sides[0])], outer), (-1, 0, 0)), ("upper", alike(sides[1], np.array([[v, edge[0](v), edge[1](v)] for v in held])), (0, 0, -1))]
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		m.loft("airframe", f"lip.{word}", lip * mirror, "paint", closed=True, facing=(-1, 0, 0))
		for name, (a, b), facing in seams:
			m.loft("airframe", f"lip.{name}.{word}", np.array([a, b]) * mirror, "paint", facing=facing, smooth=False)
		m.loft("airframe", f"duct.{word}", duct * mirror, "duct", closed=True, inward=True)
		m.cap("airframe", f"fan.{word}", duct[-1] * mirror, "dark", duct[-1].mean(0) * mirror + [60, 0, 0])
	return lip, duct, inner


def beside(front, lip, duct, roofed=False):
	# The forward body's half width, held inboard of the inlet beside it: behind the lip its own lines swell out past the duct's inner wall.
	# roofed: up in the slot as well, where the body's own section has ended
	s, y, w = front[..., 0], front[..., 1], front[..., 2]
	edge = lip[0][(lip[0][:, 0] < 213.5) & (lip[0][:, 1] < lip[0][lip[0][:, 0].argmin(), 1] + 0.01)]      # its inner side alone
	edge = edge[np.argsort(edge[:, 2])]
	edge = edge[edge[:, 2] > -17.5]
	limit = np.interp(w, edge[:, 2], edge[:, 1]) - 2.3
	begun = np.interp(w, edge[:, 2], edge[:, 0])
	for i, at in enumerate(s[:, 0]):
		if at < duct[0][:, 0].min():
			continue
		there = duct[0][:, 0] <= at
		ring = np.array([[np.interp(at, q[:, 0], q[:, k]) for k in (1, 2)] for q in duct[:, there].transpose(1, 0, 2)])
		if len(ring) < 3:
			continue
		a, b = ring, np.roll(ring, -1, 0)
		for j, up in enumerate(w[i]):
			hit = (a[:, 1] > up) != (b[:, 1] > up)
			if hit.any():
				limit[i, j] = min(limit[i, j], (a[hit, 0] + (up - a[hit, 1]) / (b[hit, 1] - a[hit, 1]) * (b[hit, 0] - a[hit, 0])).min() - 1.5)
	free = 30 * (1 - eased(s, begun - 14, begun - 2)) + 30 * (1 - eased(w, -19.5, -16.5))
	if not roofed:
		free = free + 30 * eased(w, edge[-1, 2] - 1.5, edge[-1, 2] + 0.5)
	d = limit + free - y
	return np.where(s > 180, np.maximum(y + (d - np.sqrt(d * d + 0.3)) / 2, 0), y)


def under(s, y):
	# Just under the upper skin, closing on it at its front edge
	return height("top", s, y) - 0.05 - 0.55 * eased(s, 189.0, 194.0)


def ruled(grid, s, y):
	# The height of the skin's own flat faces, which cut the corners of the surface they were taken from
	k = int(np.clip(np.searchsorted(grid[:, 0, 0], s, "right") - 1, 0, len(grid) - 2))
	u = (s - grid[k, 0, 0]) / (grid[k + 1, 0, 0] - grid[k, 0, 0])
	row = grid[k] * (1 - u) + grid[k + 1] * u
	row = row[np.argsort(row[:, 1], kind="stable")]
	return np.interp(y, row[:, 1], row[:, 2])


def shoulder(front, lip, duct):
	# The forward body's side carried on up from its section's top edge to the upper skin, behind the chine's corner: the slot's inner wall
	rows = front[front[:, 0, 0] > 188]
	foot, back = rows[:, -1], rows[:, -4]
	lean = np.clip((foot[:, 1] - back[:, 1]) / (foot[:, 2] - back[:, 2]), 0, 1)
	share = np.linspace(0, 1, 9)
	top = np.maximum(foot[:, 2] + 0.02, 12.0)
	for _ in range(12):
		w = foot[:, 2:] + (top - foot[:, 2])[:, None] * share
		wall = np.stack([np.repeat(foot[:, :1], len(share), 1), foot[:, 1:2] + lean[:, None] * (w - foot[:, 2:]), w], -1)
		wall[..., 1] = beside(wall, lip, duct, roofed=True)
		top = np.maximum(foot[:, 2] + 0.02, (top + under(wall[:, -1, 0], wall[:, -1, 1])) / 2)
	past = foot[:, 0] > 241                                            # behind the ramp's end nothing stands on the body's side
	wall[past] = foot[past][:, None] + share[:, None] * [0, 0, 0.1]
	wall[:, 0] = foot
	return wall


def diverter(m, start, inner, front, wall, skin):
	# What closes the slot between the forward body and each inlet: a ramp from the inlet's inner lip and the belly's notch back to the body's side
	notch = start[start[:, 1] < inner[-1][1]]
	line = np.vstack([spaced(inner[:2], 16), spaced(inner[1:], 4)[1:], spaced(np.vstack([[inner[-1]], notch[::-1]]), 20)[1:]])
	rows = []
	for t in np.linspace(0, 1, 6):
		row = []
		for p in line:
			s = min(p[0] + 26.0, 262.0)
			i = int(np.clip(np.searchsorted(front[:, 0, 0], s) - 1, 0, len(front) - 2))
			g = front[i] + (front[i + 1] - front[i]) * (s - front[i, 0, 0]) / (front[i + 1, 0, 0] - front[i, 0, 0])
			y = np.interp(p[2], g[:, 2], g[:, 1])
			q = np.array([s, max(y - 0.8, 0.0), max(p[2], g[0, 2] + 0.3)])
			row.append(p + (q - p) * t)
		rows.append([[*row[0][:2], under(*row[0][:2])], *row])         # on up from the lip's corner to the roof
	# the slot's roof, under the upper skin from the body's side to the inlet
	corner = np.array([inner[-1], notch[-1], start[start[:, 1] >= inner[-1][1]][0]])
	for side, word in SIDES:                                           # the belly's skin out to the lip's bottom corner
		m.cap("airframe", f"slot.corner.{word}", corner * [1, side, 1], "paint", (230, side * 20, 0))
	own = skin[np.arange(len(skin)), np.abs(skin[..., 1]).argmax(1)]      # the skin's edge, which turns out to the lip's corner where the slot begins
	start, corner = SHAPE["breaks"][0], inner[0]
	held = np.unique(np.round(np.concatenate([own[(own[:, 0] >= start) & (own[:, 0] < corner[0]), 0], np.linspace(start, corner[0], 8)]), 6))
	own = np.stack([held] + [np.interp(held, own[:, 0], own[:, k]) for k in (1, 2)], -1)
	own[-1] = corner
	s = np.concatenate([held, np.linspace(corner[0], 226, 19)[1:]])
	last = np.concatenate([own[:, 1], np.interp(s[len(held):], [corner[0], 226.0], [corner[1], corner[1] + 1.0])]) - 0.03
	y = np.array([np.linspace(min(np.interp(v, wall[:, -1, 0], wall[:, -1, 1]) - 0.3, b - 0.1), b, 10) for v, b in zip(s, last)])
	s = np.broadcast_to(s[:, None], y.shape)
	deep = 0.03 + 0.3 * np.clip((last[:, None] - y) / 0.4, 0, 1)         # in from its edge it hangs clear of the skin, whose facets turn elsewhere
	roof = np.minimum(under(s, y), np.array([ruled(skin, a[0], b) for a, b in zip(s, y)]) - deep)
	roof[:len(held), -1] = own[:, 2] + 0.02                              # ahead of the lip its outer edge lies on the skin's
	m.pair("airframe", "slot.roof", np.stack([s, y, roof], -1), "gap", facing=(0, 0, -1))
	rim = np.stack([s[:, -1], y[:, -1], roof[:, -1]], -1)[:len(held)]
	m.pair("airframe", "slot.edge", np.array([rim, own]), "gap", facing=(0, 0, -1), smooth=False)
	rows[0][0] = rim[-1]
	m.pair("airframe", "diverter", np.array(rows), "gap", facing=(-0.6, -1, 0))      # black inside (dvids8603275)


def assemble():
	# Doors are cut last, once all that lies on the skin is there
	import bays
	import canopy
	import crew
	import fittings
	import gear
	import stores
	m = Model()
	for make in (body, wings, tail, aft, bays.fit, gear.fit, canopy.fit, crew.fit, fittings.fit, stores.fit):
		make(m)
	return m
