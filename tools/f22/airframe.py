# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-22A's outer shape as functions and grids of points, in the working frame:
# inches aft of the nose's tip (station), up (waterline) and to starboard
# (buttline); claude/plans/air-f22.md, Contract. The numbers are shape.json's,
# which fit.py moves onto the photos. numpy only, so a shape is measured and
# drawn over a photo in seconds without Blender (look.py).
#
# The body is three skins that share the jet's sharp edge: `top`, everything
# above it from the nose to the engines' skirts, canopy included; `front`, the
# forward fuselage below it, which runs in between the inlets and ends in a
# point; and `cowl`, everything below it from the inlets' lips aft. A half
# section is a polygon of named lines run along the body. Each corner is rounded
# by its own share of the way to its neighbours: 0 is sharp, 1 a smooth curve
# through the sides' middles.
import json, os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SHAPE = json.load(open(os.path.join(HERE, "shape.json")))
SKINS = {
	"top": ("edge", "flank", "shoulder", "sill", "crown", "inner", "spine"),
	"front": ("keel", "belly", "bilge", "side", "edge"),
	"cowl": ("keel", "inner", "belly", "bilge", "wall", "edge"),
}
CENTRED = ("keel", "spine")        # lines on the centreline
SPLIT, RUN = 6, 4                  # columns round each corner, and along each flat between two


def curved(points, column, breaks=()):
	# A monotone cubic (Fritsch-Carlson) through points, held level past its ends, its slope free to jump at the breaks
	p = np.asarray(points, float)
	x, y = p[:, 0], p[:, column]
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	product, total = d[:-1] * d[1:], d[:-1] + d[1:]
	inner = np.where(product > 0, 2 * product / np.where(total == 0, 1, total), 0)
	left, right = np.concatenate([[d[0]], inner]), np.concatenate([inner, [d[-1]]])     # each piece's slope at its start, at its end
	for k in np.flatnonzero(np.isin(np.round(x[1:-1], 3), np.round(breaks, 3))):
		right[k], left[k + 1] = d[k], d[k + 1]

	def at(v):
		v = np.clip(np.asarray(v, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, v, side="right") - 1, 0, len(h) - 1)
		t = (v - x[i]) / h[i]
		return (1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h[i] * left[i] + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h[i] * right[i]

	return at


class Skin:
	# One skin from its table: {line: [[station, buttline, waterline, round], ...]}
	def __init__(self, name, shape=None):
		self.name, self.names = name, SKINS[name]
		shape = shape or SHAPE
		breaks = shape["breaks"]
		table = dict(shape["body"][name])
		if name != "top":      # the sharp edge is one line, the top skin's own; the front's follows the fuselage's side behind the lip
			table["edge"] = [k for k in shape["body"]["top"]["edge"] if name == "cowl" or k[0] <= breaks[0]] + [k for k in table.get("edge", ()) if k[0] > breaks[0]]
		self.lines = {n: [curved(table[n], k, breaks if n == "edge" else ()) for k in (1, 2, 3)] for n in self.names}

	def corners(self, s):
		return np.stack([np.stack([f(s) for f in self.lines[n]], -1) for n in self.names], -2)

	def half(self, s):
		# The starboard half sections at stations, first line to last: (..., columns, 2), out and up
		c = self.corners(s)
		p, r = c[..., :2], np.clip(c[..., 2:], 0, 1)
		count, mirror = p.shape[-2], np.array([-1.0, 1.0])
		first, last = self.names[0] in CENTRED, self.names[-1] in CENTRED
		before = np.concatenate([p[..., 1:2, :] * mirror if first else p[..., :1, :], p[..., :-1, :]], -2)
		after = np.concatenate([p[..., 1:, :], p[..., -2:-1, :] * mirror if last else p[..., -1:, :]], -2)
		start, end, out = p + (before - p) * r / 2, p + (after - p) * r / 2, []
		for k in range(count):
			span = np.linspace(0, 1, SPLIT + 1)
			if k == 0:
				span = span[SPLIT // 2 :] if first else span[:1]
			elif k == count - 1:
				span = span[: SPLIT // 2 + 1] if last else span[:1]
			for t in span:
				if (k == 0 and not first) or (k == count - 1 and not last):
					out.append(p[..., k, :])
				else:
					out.append((1 - t) ** 2 * start[..., k, :] + 2 * t * (1 - t) * p[..., k, :] + t * t * end[..., k, :])
			if k < count - 1:
				a = p[..., k, :] if k == 0 and not first else end[..., k, :]
				b = p[..., k + 1, :] if k + 1 == count - 1 and not last else start[..., k + 1, :]
				for t in np.linspace(0, 1, RUN + 1)[1:-1]:
					out.append(a * (1 - t) + b * t)
		return np.stack(out, -2)

	def slots(self):
		# Each named line's middle column in a half section
		out, at = {}, 0
		for i, n in enumerate(self.names):
			end = i in (0, len(self.names) - 1)
			sharp = end and n not in CENTRED
			out[n] = at if sharp or i == 0 else at + SPLIT // 2
			at += (1 if sharp else SPLIT // 2 + 1 if end else SPLIT + 1) + RUN - 1
		return out

	def grid(self, stations):
		# The starboard half skin: (stations, columns, 3), station, waterline, buttline
		s = np.asarray(stations, float)
		h = self.half(s)
		return np.concatenate([np.broadcast_to(s[:, None], h.shape[:-1])[..., None], h[..., ::-1]], -1)


# --- the inlets' lips ---------------------------------------------------------
class Mouth:
	# The lips run round four corners, which do not lie in one plane: their station over the plane across the body is the
	# bilinear surface through the four
	def __init__(self, shape=None):
		self.corner = {n: np.array(v, float) for n, v in (shape or SHAPE)["mouth"].items()}
		c = np.array([self.corner[n] for n in ("upper_inner", "upper_outer", "lower_outer", "lower_inner")])
		self.k = np.linalg.solve(np.stack([np.ones(4), c[:, 1], c[:, 2], c[:, 1] * c[:, 2]], 1), c[:, 0])

	def station(self, waterline, buttline):
		b = np.abs(buttline)
		return self.k[0] + self.k[1] * waterline + self.k[2] * b + self.k[3] * waterline * b

	def behind(self, p):
		p = np.asarray(p, float)
		return p[..., 0] - self.station(p[..., 1], p[..., 2])


# --- flat surfaces ------------------------------------------------------------
def aerofoil(x, crest=0.45):
	# Half thickness along a chord as a share of its crest: a thin section, its nose nearly sharp and its tail closed
	x = np.clip(np.asarray(x, float), 0, 1) ** (np.log(0.3) / np.log(crest))
	return np.maximum(2.969 * np.sqrt(x) - 1.26 * x - 3.516 * x**2 + 2.843 * x**3 - 1.036 * x**4, 0) / 1.0003


class Panel:
	# A wing, tailplane or fin by stations along its span: [along, front, back, middle, thickness as a share of the chord, twist
	# in degrees, nose up]. `along` is the buttline, the middle a waterline; for a fin `along` is height and the middle its
	# buttline there. `nose`: how far its front is turned down below that, [along, inches], easing out over `reach` inches.
	# `smooth`: all but the front and back run between stations on a curve, not straight
	def __init__(self, name, shape=None):
		self.facts = (shape or SHAPE)[name]
		at = np.array(self.facts["stations"], float)
		self.nose = np.array(self.facts.get("nose", [[0, 0], [1, 0]]), float)
		straight = lambda table, k: lambda v: np.interp(v, table[:, 0], table[:, k])
		self.line = [straight(at, 1), straight(at, 2), *((curved if self.facts.get("smooth") else straight)(at, k) for k in (3, 4, 5))]
		self.turned = (curved if self.facts.get("smooth") else straight)(self.nose, 1)
		self.breaks, self.upright = at[:, 0], bool(self.facts.get("upright"))

	def section(self, v, s):
		# At one place along the span, by station: the middle of the section, and half its thickness
		front, back, middle, thick, twist = (float(f(v)) for f in self.line)
		s = np.asarray(s, float)
		x = np.clip((s - front) / (back - front), 0, 1)
		half = np.maximum(aerofoil(x, self.facts.get("crest", 0.45)) * thick * (back - front) / 2, self.facts.get("least", 0.08))
		turned = float(self.turned(v)) * np.clip(1 - (s - front) / self.facts.get("reach", 1), 0, 1) ** 2
		return middle - np.tan(np.radians(twist)) * (x - 0.5) * (back - front) - turned, half

	def ring(self, v, count=24):
		# The section at one place along the span: closed, upper (or outer) face front to back, then the lower one forward
		front, back = (float(f(v)) for f in self.line[:2])
		s = front + (1 - np.cos(np.linspace(0, np.pi, count))) / 2 * (back - front)
		lean, half = self.section(v, s)
		return np.concatenate([np.stack([s, lean + half], -1), np.stack([s, lean - half], -1)[::-1]])

	def grid(self, spacing=8.0, count=24):
		v = np.unique(np.concatenate([np.linspace(a, b, max(2, int(np.ceil((b - a) / spacing)) + 1)) for a, b in zip(self.breaks, self.breaks[1:])]))
		rings = np.stack([self.ring(t, count) for t in v])
		along = np.broadcast_to(v[:, None], rings.shape[:2])
		return np.stack([rings[..., 0], along, rings[..., 1]] if self.upright else [rings[..., 0], rings[..., 1], along], -1)
