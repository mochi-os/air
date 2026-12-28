# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's arresting hook (facts.json `hook`), stowed in the ridge under its engine: the A's thin blade, and the C's banded
# shank with its joint half way; what carries it in its bay, and the ribs and arms its door has inside. In the measuring frame.
# numpy only.
import numpy as np

import airframe
import bays
import doors
from solids import beam, closed, eared, plate, quads, real, rings, tube, unit

H = airframe.FACTS.get("hook")        # the B has none
Y = np.array([0, 1.0, 0])


def flat(p, y=0.0):
	# A place [aft, up] in the body's middle plane, or so far to port of it
	return np.array([p[0], y, p[1]], float)


def carved(outline, half, bevel=0.2, y=0.0):
	# A solid cut to an outline [[aft, up], ...] in the middle plane, so far through to either side, its edges cut
	p = np.asarray(outline, float)
	small = doors.shrunk(p, bevel)
	at = lambda q, v: np.stack([q[:, 0], np.full(len(q), y + v), q[:, 1]], 1)
	rows = [at(small, -half), at(p, bevel - half), at(p, half - bevel), at(small, half)]
	i = eared(small)
	return closed(real(np.concatenate([rows[0][i], rows[-1][i][:, ::-1]] + [quads(a, b, np.roll(b, -1, 0), np.roll(a, -1, 0)) for a, b in zip(rows, rows[1:])])))


def ribbon(points, wide, high):
	# A rib along places on a surface: so wide, standing up from it and sunk a little into it
	p = np.asarray(points, float)
	d = np.gradient(p, axis=0)
	s = np.cross(d, [0, 0, 1.0])
	s /= np.linalg.norm(s, axis=1)[:, None]
	up = np.array([0, 0, 1.0])
	return rings(np.stack([p - s * wide / 2 - up * 0.15, p + s * wide / 2 - up * 0.15, p + s * wide / 2 + up * high, p - s * wide / 2 + up * high], 1))


def blade():
	# The A's: an eye, two bars drawn together into a thin blade, and the head
	a, u = flat(H["pivot"]), unit(flat(H["point"]) - flat(H["pivot"]))
	n = np.array([-u[2], 0, u[0]])        # up, stowed
	long, B, K = np.linalg.norm(flat(H["point"]) - a), H["blade"], H["head"]
	root = a + u * B["root"]
	white = [tube(a - Y * B["eye"][1], a + Y * B["eye"][1], B["eye"][0], bevel=0.15)]
	white += [beam(a + n * k, root + n * k * 0.25, Y, [(0, B["wide"][0], 0.7), (1, B["wide"][0], 0.6)], 0.12) for k in (-0.75, 0.75)]
	white.append(beam(root - u * 0.6, a + u * (long + K[0][0] + 1.0), Y, [(0, B["wide"][0], B["deep"][0]), (0.12, B["wide"][0], B["deep"][0]), (0.4, B["wide"][1], B["deep"][1]), (1, B["wide"][1], B["deep"][1])], 0.15))
	o = a + u * long
	at = lambda q: [(o + u * q[0] + n * q[1])[k] for k in (0, 2)]
	return [(np.concatenate(white + [carved([at(q) for q in K], B["head"], 0.35)]), "white")]


def shank():
	# The C's: a banded arm and a clevis with its bolt and springs; and, turning in that, a second banded arm and the toe
	upper, lower = ({"white": [], "dark": [], "steel": []} for _ in range(2))
	out = upper
	a = flat(H["pivot"])
	out["white"].append(tube(a - Y * 3.0, a + Y * 3.0, 1.45, bevel=0.15))
	for arm, out in zip(H["arms"], (upper, lower)):
		p, q = flat(arm["from"]), flat(arm["to"])
		wide, deep = (np.array(arm[k], float) for k in ("wide", "deep"))
		last = 0.0
		for finish, end in arm["bands"]:
			out[finish].append(beam(p + (q - p) * last, p + (q - p) * end, Y, [(k, wide[0] + (wide[1] - wide[0]) * t, deep[0] + (deep[1] - deep[0]) * t) for k, t in ((0, last), (1, end))], 0.6))
			last = end
	out = upper
	for y in (-1, 1):
		out["white"].append(carved(H["cheek"], 0.42, 0.12, y=y * 2.35))
	for place, half, radius, finish in H["pins"]:
		out[finish].append(tube(flat(place, -half), flat(place, half), radius, bevel=0.15))
	d = H["damper"]
	p, q = flat(d["from"]), flat(d["to"])
	out["steel"] += [tube(p, p + (q - p) * 0.62, d["radius"], bevel=0.15), tube(p + (q - p) * 0.6, q, d["radius"] * 0.55)]
	out["white"].append(tube(p + (q - p) * 0.58, p + (q - p) * 0.66, d["radius"] * 1.15, bevel=0.12))
	lower["dark"].append(carved(H["toe"], 2.0, 0.45))
	return {n: [(np.concatenate(v), f) for f, v in o.items() if v] for n, o in (("hook", upper), ("hook_lower", lower))}


def nodes():
	if not H:
		return {}
	return shank() if "arms" in H else {"hook": blade()}


def bite():
	# Where the cable lies when the hook is down, as the whole hook's swing alone would bring it from rest
	p = flat(H["point"])
	if "knee" in H:
		k = flat(H["knee"]["pivot"])
		p = k + bays.turning([0, 1.0, 0] if (bays.turning([0, 1.0, 0], 0.1) @ [1.0, 0, 0])[2] > 0 else [0, -1.0, 0], np.radians(H["knee"]["turn"])) @ (p - k)
	return p


def fixed():
	# What the hook turns in: a bracket either side, down from its bay's roof
	if not H:
		return []
	a, r = flat(H["pivot"]), H["bracket"]
	roof = float(bays.hook_roof(a[0], 0.0))
	line = [[a[0] - 1.5, a[2] - 0.3], [a[0] - 0.8, a[2] - 1.0], [a[0] + 0.8, a[2] - 1.0], [a[0] + 1.5, a[2] - 0.3], [a[0] + 3.4, roof + 0.4], [a[0] - 3.4, roof + 0.4]]
	return [(np.concatenate([carved(line, 0.35, 0.1, y=y * r) for y in (-1, 1)]), "white")]


def door():
	# Ribs over the door's inner face, and the arms the C's hangs by
	out, h, thick = [], bays.F["hinges"]["hook"], bays.F["thick"]["hook"]
	line, inside = bays.OUTLINE["hook"], lambda s, y: float(bays.under(s, abs(y))) + thick
	whole = np.concatenate([line, line[-2:0:-1] * [1, -1]])
	small = doors.shrunk(whole, 1.1)
	for s in h["ribs"]["across"]:
		y = np.linspace(-9, 9, 73)
		y = y[doors.within(np.stack([np.full(len(y), s), y], 1), small)]
		if len(y) > 8:
			out.append(ribbon([[s, v, inside(s, v)] for v in np.linspace(y[0], y[-1], 13)], 0.3, h["ribs"]["high"]))
	for v in h["ribs"]["along"]:
		s = np.arange(line[:, 0].min(), line[:, 0].max(), 0.5)
		for y in (v, -v) if v else (0.0,):
			at = s[doors.within(np.stack([s, np.full(len(s), y)], 1), small)]
			out.append(ribbon([[q, y, inside(q, y)] for q in np.linspace(at[0], at[-1], 11)], 0.3, h["ribs"]["high"] * 0.85))
	for path in h.get("arms", []):
		for side in (-1, 1):
			p = np.array(path, float) * [1, side, 1]
			out += [beam(b, c, Y, [(0, 0.8, 1.2), (1, 0.8, 1.2)], 0.15) for b, c in zip(p, p[1:])]
	return [(np.concatenate(out), "white")]
