# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the stores are made of: bodies of revolution, plates, blades, lugs, screws and bars, on the A-10C cockpit's kit
# (../a10/cockpit). It works in inches: aft along the store's stations, out to starboard, and up toward its lugs. numpy only.
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "a10"))
from cockpit import kit, mesh  # noqa: E402
from mesh import ears  # noqa: E402  the airframe's

INCH = 0.0254
FACTS = json.loads((HERE / "facts.json").read_text())
# The four fins of a store hung with its fins in an X, as seen from astern: (its side, up or down), and the names of their joints
FINS = {"upper_left": (-1, 1), "upper_right": (1, 1), "lower_right": (1, -1), "lower_left": (-1, -1)}


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


ROOM = value(FACTS["lug"]["room"])      # inches between the foot of an A-10C's pylon and the place its stores' `mount` takes


class Store(kit.Pit):
	# A store's parts and joints. profile: its skin as [(station, radius)], which what stands on it is seated by
	def __init__(self, profile):
		super().__init__()
		self.profile = np.asarray(profile, float)

	def radius(self, station):
		return np.interp(station, self.profile[:, 0], self.profile[:, 1])

	def on(self, station, port, out=0.0):
		# A place on the skin, `port` degrees round from its top toward its port side
		a, r = np.radians(port), self.radius(station) + out
		return np.array([station, -r * np.sin(a), r * np.cos(a)])

	def seat(self, station, port, out=0.0):
		# The face there, looking out: its right runs aft on the port side and forward on the starboard, its up toward the store's top
		d, a = 0.05, np.radians(port)
		lean = float(self.radius(station + d) - self.radius(station - d)) / (2 * d)
		aft = np.array([1, -lean * np.sin(a), lean * np.cos(a)])
		round_ = np.array([0, np.cos(a), np.sin(a)])      # toward the top on the port side
		return kit.Face(self.on(station, port, out), aft, round_) if port >= 0 else kit.Face(self.on(station, port, out), -aft, -round_)

	# --- solids ---
	def revolved(self, node, name, profile, finish, columns=48, along=1, round_=1, inward=False, ends=(True, True), start=0.0, smooth=True, axis=(0, 0)):
		# A body turned about the store's own axis, or one beside it: [(station, radius)], capped where an end is not on the axis
		p = np.asarray(profile, float)
		a = np.linspace(0, 2 * np.pi, columns, endpoint=False) + start
		rings = [np.stack([np.full(columns, s), axis[0] + max(r, 1e-3) * np.cos(a), axis[1] + max(r, 1e-3) * np.sin(a)], 1) for s, r in p]
		middle = np.array([p[:, 0].mean(), *axis])
		self.loft(node, name, rings, finish, closed=True, inside=middle if len(p) == 2 and p[0, 0] == p[1, 0] else None, inward=inward, along=along, round_=round_, smooth=smooth)
		for k, end, other in ((0, "fore", -1), (-1, "aft", 0)):
			if ends[k] and p[k, 1] > 0.02:
				away = np.array([p[other, 0], *axis]) if not inward else np.array([2 * p[k, 0] - p[other, 0], *axis])
				worn = finish(0 if k == 0 else len(p) - 2, 0) if callable(finish) else finish
				self.cap(node, f"{name}.{end}", rings[k], worn, away)
		return rings

	def disc(self, node, name, station, outer, inner, finish, aft=True, columns=48):
		# A flat ring across the store's axis, looking aft or forward
		a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
		rings = [np.stack([np.full(columns, station), r * np.cos(a), r * np.sin(a)], 1) for r in (outer, inner)]
		self.loft(node, name, rings, finish, closed=True, inside=np.array([station - (1000 if aft else -1000), 0, 0]), smooth=False)

	def prism(self, node, name, near, far, finish, bevel=None, sides=None, smooth=False):
		# A plate between two outlines of as many places, of any shape: near and far (n, 3), its edges `sides`; bevel:
		# (near's edge, far's edge) drawn in first, outlines of as many places again
		near, far = np.asarray(near, float), np.asarray(far, float)
		rings = [near, far] if bevel is None else [np.asarray(bevel[0], float), near, far, np.asarray(bevel[1], float)]
		self.loft(node, f"{name}.edge", rings, sides or finish, closed=True, smooth=smooth)
		for ring, other, side in ((rings[0], rings[-1], "near"), (rings[-1], rings[0], "far")):
			self.flatted(node, f"{name}.{side}", ring, finish, other.mean(0))

	def flatted(self, node, name, ring, finish, inside):
		# An outline of any shape closed with triangles, looking away from a place
		p = np.asarray(ring, float)
		normal = np.cross(p - p.mean(0), np.roll(p, -1, 0) - p.mean(0)).sum(0)
		normal /= np.linalg.norm(normal)
		if normal @ (p.mean(0) - np.asarray(inside, float)) < 0:
			normal = -normal
		u = np.cross(normal, np.eye(3)[np.argmin(np.abs(normal))])
		u /= np.linalg.norm(u)
		flat = np.stack([(p - p.mean(0)) @ u, (p - p.mean(0)) @ np.cross(normal, u)], 1)
		faces = ears(flat)
		turned = []
		for f in faces:
			q = flat[f]
			area = np.sum(q[:, 0] * np.roll(q[:, 1], -1) - q[:, 1] * np.roll(q[:, 0], -1))
			turned.append(f if area > 0 else f[::-1])
		self.part(node).add(p, turned, finish, [[tuple(flat[k]) for k in f] for f in turned], name, 0, False)

	def plate(self, node, name, face, outline, low, high, finish, bevel=0.0, sides=None):
		# A plate on a face between two heights over it, its outline of any shape, its edges bevelled both sides
		q = np.asarray(outline, float)
		if bevel:
			small = kit.inset(q, bevel)
			self.prism(node, name, face.ring(q, low + bevel), face.ring(q, high - bevel), finish, (face.ring(small, low), face.ring(small, high)), sides)
		else:
			self.prism(node, name, face.ring(q, low), face.ring(q, high), finish, None, sides)

	def bolt(self, node, name, face, radius=0.25, high=0.17, finish="screw", washer=0.0, sides=6, turn=0.0, thread=0.0):
		# A hexagonal head on a face, with its washer, and the end of its thread where it is a nut
		if washer:
			self.turned(node, f"{name}.washer", face, 0, 0, [(washer, -0.02), (washer, 0.05), (washer - 0.02, 0.07)], finish, 20, smooth=False)
		low = 0.07 if washer else 0.0
		self.solid(node, name, face, kit.circle(radius, sides, turn), low - 0.02, low + high, finish, bevel=radius * 0.12)
		if thread:
			self.turned(node, f"{name}.thread", face, 0, 0, [(radius * 0.55, low + high - 0.02), (radius * 0.55, low + high + thread - 0.04), (radius * 0.45, low + high + thread)], finish, 14, smooth=False)

	def lug(self, node, station, finish="lug", lift=0.0):
		# A 14 in suspension lug (MS3314: ../bombs/facts.json has its drawing's sizes): an arch over its eye on a round base
		spec = {k: value(v) for k, v in FACTS["lug"].items() if k != "about"}
		top = float(self.radius(station)) + lift
		half, eye, bail = spec["width"] / 2, spec["eye"] / 2, spec["blade"] / 2
		face = kit.Face((station, 0, top), (0, 1, 0), (0, 0, 1))      # looking along the store
		face = face if face.normal[0] > 0 else kit.Face((station, 0, top), (0, -1, 0), (0, 0, 1))
		steps = 9
		arc = np.linspace(0, np.pi, 2 * steps + 1)
		corner = spec["corner"]
		def arch(w, high, r):
			pts = [(w, -0.25)]
			pts += [(w - r + r * np.cos(a), high - r + r * np.sin(a)) for a in np.linspace(0, np.pi / 2, steps)]
			pts += [(-w + r + r * np.cos(a), high - r + r * np.sin(a)) for a in np.linspace(np.pi / 2, np.pi, steps)]
			return np.array(pts + [(-w, -0.25)])
		outer, inner = arch(half, spec["height"], corner), arch(eye, spec["crossbar"], eye * 0.98)
		middle = (outer + inner) / 2
		# the bail: a ring of the arch's section at each place along it, its edges rounded
		rings = []
		for o, i, m in zip(outer, inner, middle):
			way = (o - i) / np.linalg.norm(o - i)
			deep = np.linalg.norm(o - i) / 2
			section = [(deep * np.sign(np.cos(b)) * abs(np.cos(b)) ** 0.6, bail * np.sign(np.sin(b)) * abs(np.sin(b)) ** 0.6) for b in np.linspace(0, 2 * np.pi, 16, endpoint=False)]
			wide = 1.0 + 0.9 * np.clip((0.55 - m[1]) / 0.8, 0, 1) ** 1.5      # flared to its base
			rings.append([face.at(m[0] + way[0] * d, m[1] + way[1] * d, t * wide) for d, t in section])
		self.loft(node, f"lug.{station:g}", rings, finish, closed=True)
		up = kit.Face((station, 0, top), (1, 0, 0), (0, 1, 0))
		self.turned(node, f"lugbase.{station:g}", up, 0, 0, [(half, -0.35), (half, 0.06), (half - 0.06, 0.12)], finish, 28, smooth=False)

	def tall(self, node, name, station, base, spec, finish="lug"):
		# A suspension lug on a stem of its own: its loop across the store, its stem broad along it at the foot and drawn in to its crest,
		# `high` over the skin at `base`. A lug laid out from its class's drawing gives the radius of its outer corners (`corner`) and of
		# its eye's (`inside`), and its `waist`: how high its stem stops drawing in so fast, and how broad it is there
		half, eye, high, bar = spec["half"], spec["eye"] / 2, spec["high"], spec["bar"]
		turn = np.linspace(0, np.pi / 2, 7)
		corner, inside, lean, inset = spec.get("corner", 0.5), spec.get("inside", eye), 0.0 if "corner" in spec else 0.08, 0.0 if "corner" in spec else 0.12
		outer = [(half, -0.4), (half - lean, high * 0.45)] + [(half - inset - corner * (1 - np.cos(t)), high - corner * (1 - np.sin(t))) for t in turn]
		inner = [(eye, -0.35 if spec.get("bare") else 0.85), (eye, high * 0.45)] + [(eye - inside + inside * np.cos(t), high - bar - inside * (1 - np.sin(t))) for t in turn]
		levels, widths = zip((0, spec["foot"]), *([spec["waist"]] if "waist" in spec else []), (high, spec["crest"]))
		mirror = lambda p: p + [(-u, v) for u, v in p[::-1]]
		rings = []
		for (a, b), (c, d) in zip(mirror(outer), mirror(inner)):
			o, n = np.array([a, b]), np.array([c, d])
			thick = np.interp((b + d) / 2, levels, [w / 2 for w in widths])
			k = (o - n) * 0.12
			rings.append([(station + t, *(np.array([0.0, base]) + p)) for p, t in ((n, -thick * 0.82), (n + k, -thick), (o - k, -thick), (o, -thick * 0.82), (o, thick * 0.82), (o - k, thick), (n + k, thick), (n, thick * 0.82))])
		self.loft(node, name, rings, finish, closed=True)
		if spec.get("bare"):      # it stands straight on what carries it
			return
		face = kit.Face((station, 0, base), (1, 0, 0), (0, 1, 0))
		self.solid(node, f"{name}.foot", face, kit.rectangle(spec["foot"] + 0.35, 2 * half + 0.35, 0.3), -0.5, 0.9, finish, bevel=0.14)

	def strip(self, node, name, stations, section, finish, seated=True, ends=True):
		# A bar along the store on its top: section(station) -> [(starboard, height over the skin below it)], open at its foot
		rings = []
		for s in stations:
			q = np.asarray(section(s), float)
			r = float(self.radius(s))
			rings.append(np.stack([np.full(len(q), s), q[:, 0], np.sqrt(np.maximum(r * r - q[:, 0] ** 2, 0)) + q[:, 1]], 1))
		self.loft(node, name, rings, finish, closed=True, smooth=False)
		if ends:
			for k, other in ((0, 1), (-1, -2)):
				self.flatted(node, f"{name}.end{k}", rings[k], finish, rings[other].mean(0))

	# --- a fin's own frame ---
	def finned(self, fin, station, out):
		# place(forward, outward, across) -> places, about a pivot `out` from the axis on a fin's own 45 degree line: forward and
		# outward from it with the fin folded, and across its plane, positive toward the store's own port or starboard side
		side, up = FINS[fin]
		reach, over = np.array([0, side, up]) * 0.5 ** 0.5, np.array([0, side, -up]) * 0.5 ** 0.5

		def place(forward, outward, across=0.0):
			f, o, t = np.broadcast_arrays(np.asarray(forward, float), np.asarray(outward, float), np.asarray(across, float))
			return np.array([station, 0, 0]) - f[..., None] * np.array([1.0, 0, 0]) + (out + o)[..., None] * reach + t[..., None] * over
		return place, over

	def swung(self, fin):
		# The way a fin's joint turns to swing it out, forward toward outward
		side, up = FINS[fin]
		reach = np.array([0, side, up]) * 0.5 ** 0.5
		return np.cross(np.array([-1.0, 0, 0]), reach)


def blender(p):
	# The working frame (aft, starboard, up, inches) in Blender's axes, metres, still about the store's datum
	p = np.asarray(p, float)
	return np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) * INCH


def engine(p):
	# The same in the engine's: forward, up, starboard, metres
	p = np.asarray(p, float)
	return np.stack([-p[..., 0], p[..., 2], p[..., 1]], -1) * INCH
