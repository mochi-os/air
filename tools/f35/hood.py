# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's glare shield: flat plates between crisp edges, a box ahead of the seam and a shell from it to the rim over the display
# (interior.json `hood`: its corners, triangulated from dvSim7797785, dvDem5529869, dvFms2390272, dvDem5993320 and dvDem5993323, its
# form as the jet of dvPit1140340 has it). In the measuring frame, inches. numpy only.
import numpy as np

from kit import Face, rectangle, rounded
from solids import box, quads, real, rings, round_, triangles, unit

X, Y, Z = np.eye(3)
RIGHT = -Y
FLAT = 9.0        # degrees: two plates that turn less than this meet without an edge


def facing(t, way):
	# Faces turned to look along a direction
	return np.where((np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) @ way < 0)[:, None, None], t[:, ::-1], t)


def bevelled(points, faces, wide, soft=(), count=3):
	# Flat faces with every edge between them rounded: points {name: place}, faces of names wound to face out, edges that only one face
	# has left sharp, and none between two that share an edge named in `soft`. Triangles, facing as the faces do
	p = {k: np.asarray(v, float) for k, v in points.items()}
	faces = [list(f) for f in faces]
	normal = [unit(sum(np.cross(p[b] - p[f[0]], p[c] - p[f[0]]) for b, c in zip(f[1:-1], f[2:]))) for f in faces]
	owner = {(a, b): k for k, f in enumerate(faces) for a, b in zip(f, f[1:] + f[:1])}

	def width(k, a, b):        # how far a face draws back from one of its edges
		other = owner.get((b, a))
		if other is None or {a, b} in soft or normal[k] @ normal[other] > np.cos(np.radians(FLAT)):
			return 0.0
		return min(wide, 0.3 * np.linalg.norm(p[a] - p[b]))
	around = {}
	for v in p:        # the faces round each corner in turn, each sharing with the next the edge that runs into the corner in it
		some = [k for k, f in enumerate(faces) if v in f]
		if not some:
			continue
		after = lambda k: faces[k][(faces[k].index(v) + 1) % len(faces[k])]
		before = lambda k: faces[k][faces[k].index(v) - 1]
		ring = [next((k for k in some if (after(k), v) not in owner), next((k for k in some if width(k, v, after(k))), some[0]))]
		while (k := owner.get((v, before(ring[-1])))) is not None and k != ring[0]:
			ring.append(k)
		around[v] = ring, k is not None
	corner = {}
	for v, (ring, _) in around.items():        # faces that meet without an edge keep one corner between them
		groups = [[ring[0]]]
		for k in ring[1:]:
			if width(k, v, faces[k][(faces[k].index(v) + 1) % len(faces[k])]):
				groups.append([])
			groups[-1].append(k)
		for some in groups:
			(f, i), (g, j) = ((faces[k], faces[k].index(v)) for k in (some[0], some[-1]))
			after, before = f[(i + 1) % len(f)], g[j - 1]
			a, b = unit(p[v] - p[before]), unit(p[after] - p[v])
			m, n, up = np.cross(normal[some[-1]], a), np.cross(normal[some[0]], b), unit(sum(normal[k] for k in some))
			w0, w1 = width(some[-1], before, v), width(some[0], v, after)
			if not w0 and not w1:
				place = p[v]
			elif abs(np.cross(a, b) @ up) < 0.08:
				place = p[v] + unit(m + n) * max(w0, w1)
			else:
				place = p[v] + np.linalg.solve(np.array([m, n, up]), [w0, w1, 0.0])
			for k in some:
				corner[k, v] = place
	out, arcs = [], {}
	for k, f in enumerate(faces):
		q = np.array([corner[k, v] for v in f])
		out.append(np.stack([np.broadcast_to(q[0], q[1:-1].shape), q[1:-1], q[2:]], 1))
	for (a, b), k in owner.items():
		other = owner.get((b, a))
		if other is None or k > other:
			continue
		way = unit(p[b] - p[a])
		for v in (a, b):
			u0, u1 = corner[k, v], corner[other, v]
			top = p[a] + way * (((u0 + u1) / 2 - p[a]) @ way)
			t = np.linspace(0, 1, count + 1)[:, None]
			arcs[k, other, v] = u0 * (1 - t) ** 2 + 2 * top * t * (1 - t) + u1 * t * t
		one, two = arcs[k, other, a], arcs[k, other, b]
		t = quads(one[:-1], one[1:], two[1:], two[:-1])
		out.append(facing(t, normal[k] + normal[other]))
	for v, (ring, whole) in around.items():        # what is left at each corner
		places = []
		for k, other in zip(ring, ring[1:] + (ring[:1] if whole else [])):
			arc = arcs[k, other, v] if k < other else arcs[other, k, v][::-1]
			places += list(arc[:-1])
		q = np.array(places if whole else [*places, corner[ring[-1], v]])
		t = np.concatenate([np.broadcast_to(q.mean(0) * 0.86 + p[v] * 0.14 if whole else q.mean(0), (len(q), 1, 3)), np.stack([q, np.roll(q, -1, 0)], 1)], 1)
		out.append(facing(t, np.mean([normal[k] for k in ring], 0)))
	return real(np.concatenate(out))


def outward(t, core):
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	return np.where(((n * (t.mean(1) - core)).sum(1) < 0)[:, None, None], t[:, ::-1], t)


def filleted(q, wide, count=4):
	# A section's corners rounded: its places, and where each stands between the corners, in corners
	out, along = [q[0]], [0.0]
	for k in range(1, len(q) - 1):
		a, b = np.linalg.norm(q[k - 1] - q[k]), np.linalg.norm(q[k + 1] - q[k])
		ra, rb = min(wide, a * 0.42), min(wide, b * 0.42)
		p0, p1 = q[k] + (q[k - 1] - q[k]) * ra / a, q[k] + (q[k + 1] - q[k]) * rb / b
		for t in np.linspace(0, 1, count):
			out.append(p0 * (1 - t) ** 2 + 2 * q[k] * t * (1 - t) + p1 * t * t)
			along.append(k - ra / a * (1 - t) ** 2 + rb / b * t * t)
	return np.array([*out, q[-1]]), np.array([*along, len(q) - 1.0])


def on(p, names, weights):
	# A place on a flat face between some of its corners, as a face to put things on
	q = np.array([p[k] for k in names], float)
	n = unit(np.cross(q[1] - q[0], q[2] - q[0]))
	place = (q * np.reshape(weights, (-1, 1))).sum(0) / sum(weights)
	n = n if n @ (place - [place[0], 0, 24.0]) > 0 else -n
	return place, n


def seated(place, normal, up=X, sign=1):
	# A face there and its mirror twin's
	p, n = np.asarray(place, float) * [1, sign, 1], np.asarray(normal, float) * [1, sign, 1]
	up = np.asarray(up, float) * [1, sign, 1]
	f = Face(p, np.cross(n, up), up)
	return f if f.normal @ n > 0 else Face(p, -np.cross(n, up), up)


def hood(m, d, screen, lit):
	# d: its numbers; screen: the display's face; lit: how wide and tall the display is
	p = {k: np.array(v, float) for k, v in d["corners"].items()}
	wide = d["round"]
	for k, base in (("Mo", "T"), ("Nm", "N"), ("Pm", "P"), ("Fm", "F"), ("Cm", "C"), ("Em", "E1")):        # on the middle line, a little higher
		p[k] = p[base] * [1, 0, 1] + [0, 0, d["crown"] if k in ("Mo", "Cm", "Em") else 0.0]
	half = ["Mo T C Cm", "Cm C E1 Em", "Nm N T Mo", "Pm P N Nm", "Fm F P Pm", "T N B", "T B C", "N P A B", "P F G A", "A G H D", "B A D C", "D H R0 R3", "D R3 R2", "D R2 R1", "D R1 C",
		"C R1 E2", "C E2 E1", "R1 R2 E3", "R1 E3 E2", "R2 R3 E4", "R2 E4 E3", "R3 R0 E0", "R3 E0 E4"]
	faces, core = [], np.array([95.0, 0, 24.0])
	for row in half:
		f = row.split()
		q = np.array([p[k] for k in f])
		n = np.cross(q[1] - q[0], q[2] - q[0])
		faces.append(f if n @ (q.mean(0) - [q[:, 0].mean() if abs(unit(n)[0]) < 0.7 else core[0], 0, 24.0]) > 0 else f[::-1])
	twin = lambda k: k if abs(p[k][1]) < 1e-6 else k + "-"
	whole = dict(p) | {twin(k): v * [1, -1, 1] for k, v in list(p.items())}
	faces += [[twin(k) for k in f][::-1] for f in faces]
	soft = [set(k.split()) for k in ("T B", "D R1", "D R2", "C E2", "R1 E3", "R2 E4", "R3 E0")]        # where a face is cut in two only because it is not quite flat
	t = bevelled(whole, faces, wide, soft + [{twin(k) for k in e} for e in soft])
	m.put("fixed", t, "hood")

	# --- the shell, from the seam to the rim
	seam = np.array([p[k] for k in ("Em", "E1", "E2", "E3", "E4", "E0")]) + [d["gap"], 0, 0]
	rim = np.array(d["rim"]["corners"], float)
	knee, share = np.array(d["knee"], float), (d["knee"][0] - seam[4, 0]) / (rim[4, 0] - seam[4, 0])

	def section(t):
		q = seam + (rim - seam) * t
		q[4] = seam[4] + (knee - seam[4]) * t / share if t < share else knee + (rim[4] - knee) * (t - share) / (1 - share)
		q[5, 1] = q[4, 1] + 0.2
		return filleted(q, wide)
	drawn = [section(t) for t in sorted({*np.linspace(0, 1, 7), share})]
	along = drawn[0][1]
	g = np.array([q for q, _ in drawn])
	shell = outward(triangles(g), np.array([105.0, 0, 24.0]))
	both(m, shell, "hood")
	groove = np.stack([g[0] * [1, 0.985, 1] + [e, 0, -0.12] for e in (-d["gap"] - 0.35, 0.25)])        # the seam: a dark gap between the two
	both(m, outward(triangles(groove), np.array([101.0, 0, 24.0])), "dark")
	# --- the rim: a thin lip, then in to the display's frame
	e = d["rim"]
	last, mine = g[-1], along <= 3.0001
	upper, mine = last[mine], along[mine]
	down = np.interp(mine, (0, 1, 2, 3), (1, 1, 0.6, 0.0))
	draw = lambda by: np.stack([upper[:, 1] - np.minimum(by, upper[:, 1]), upper[:, 2] - by * down], 1)
	rows = [upper]
	for angle in np.radians((30, 60, 90)):
		rows.append(np.column_stack([upper[:, 0] + e["round"] * np.sin(angle), draw(e["round"] * (1 - np.cos(angle)))]))
	rows += [np.column_stack([upper[:, 0] + e["round"], draw(e["thick"] - 0.04)]), np.column_stack([upper[:, 0] + e["round"] - 0.05, draw(e["thick"])]), np.column_stack([upper[:, 0] - 0.35, draw(e["thick"] + 0.02)])]
	w, h = lit[0] / 2 + 0.8, lit[1] / 2 + 0.67
	back = np.array([screen.at(*q, 0.05) for q in ((0, h), (w - 0.7, h), (w, h - 0.8), (w, 0.4))]) * [1, -1, 1]
	rows.append(np.stack([np.interp(mine, np.arange(4), back[:, k]) for k in range(3)], 1))
	r = np.array(rows)
	lip, inside = triangles(r[:7]), triangles(r[6:])
	core, places = (r[0] + r[6]) / 2, np.linspace(0, len(r[0]) - 1, 120)
	core = np.stack([np.interp(places, np.arange(len(core)), core[:, k]) for k in range(3)], 1)
	both(m, outward(lip, core[np.linalg.norm(lip.mean(1)[:, None] - core, axis=2).argmin(1)]), "satin")
	n = np.cross(inside[:, 1] - inside[:, 0], inside[:, 2] - inside[:, 0])
	inside = np.where(((n * ([111.0, 0, 33.0] - inside.mean(1))).sum(1) < 0)[:, None, None], inside[:, ::-1], inside)
	both(m, inside, "hood")        # the same rough charcoal as outside (dvSim7797785, dvDem5529869)
	low = last[along >= 2.9999]        # from the rim's foot down to the panels: the shell's own edge, thick
	skirt = triangles(np.stack([low, low + [0.0, -0.4, -0.18]]))
	n = np.cross(skirt[:, 1] - skirt[:, 0], skirt[:, 2] - skirt[:, 0])
	both(m, np.where((n[:, 0] < 0)[:, None, None], skirt[:, ::-1], skirt), "hood")

	# --- what hangs under the lip: a pale strip across it, and a bracket with two bright studs at each corner
	b = d["strip"]
	f = Face(b["at"], RIGHT, unit([0.35, 0, 1.0]))
	m.solid("fixed", f, rounded(rectangle(2 * b["half"], b["tall"]), 0.08), -0.35, 0.06, "satin", 0.03)
	m.solid("fixed", f, rounded(rectangle(2 * b["half"] - 0.3, b["tall"] - 0.2), 0.06), 0.0, 0.1, "fitting", 0.03)
	for x in (-b["half"] + 0.35, 0.0, b["half"] - 0.35):
		m.screw("fixed", f.moved(0, 0, 0.1), x, 0, 0.09, "steel")
	c = d["studs"]
	for sign in (1, -1):
		q = np.array(c["at"], float) * [1, sign, 1]
		middle = q.mean(0)
		f = Face(middle, RIGHT, unit([0.1, 0, 1.0]))
		m.solid("fixed", f, rounded(rectangle(0.86, 1.5) + [sign * -0.08, 0.0], 0.16), -0.5, -0.03, "satin", 0.05)
		for k, place in enumerate(q):
			u, v = (place - middle) @ f.across, (place - middle) @ f.up
			size = c["radius"] * (1.0 if k < 2 else 0.8)
			m.turned("fixed", f, u, v, [(size * 1.25, -0.05), (size * 1.25, 0.03), (size, 0.05), (size, 0.16), (size * 0.72, 0.24), (size * 0.2, 0.26)], "metal" if k < 2 else "steel", 18)

	# --- fasteners along the seam and the rim, the cooling slots, a ringed port, the camera's dome and its tab
	for names, weights, radius in d["screws"]:
		at, n = placed(names, weights, seam, rim, p)
		for sign in (1, -1) if abs(at[1]) > 0.1 else (1,):
			m.screw("fixed", seated(at, n, sign=sign), 0, 0, radius, "steel")
	line = unit(p["C"] - p["B"])
	at, n = on(p, ("B", "A", "D", "C"), (1, 0, 1, 1))
	for start, long in d["slots"]:
		for sign in (1, -1):
			middle = p["B"] + (p["C"] - p["B"]) * start - unit(np.cross(n, line)) * np.sign(np.cross(n, line)[2]) * d["drop"]
			middle = middle - n * ((middle - at) @ n)
			f = seated(middle, n, line, sign)
			m.frame("fixed", f, rounded(rectangle(0.36, long + 0.22), 0.16), rounded(rectangle(0.2, long), 0.09), -0.02, 0.025, "hood", -0.02, 0.01, "dark")
			m.flat("fixed", f, rounded(rectangle(0.2, long), 0.09), 0.012, "dark")
	at, n = on(p, ("R3", "R0", "E0", "E4"), d["port"]["share"])
	for sign in (1, -1):
		f, size = seated(at, n, Z, sign), d["port"]["radius"]
		m.turned("fixed", f, 0, 0, [(size * 1.2, -0.02), (size * 1.2, 0.05), (size * 1.1, 0.09), (size, 0.05), (size * 0.98, 0.01)], "steel", 32)
		m.flat("fixed", f, np.stack([np.cos(a := np.linspace(0, 2 * np.pi, 32, endpoint=False)), np.sin(a)], 1) * size, 0.014, "dark")
	camera(m, d["camera"], p)


def placed(names, weights, seam, rim, p):
	# A place on the box (named corners) or on the shell (`seam0`.. and `rim0`..)
	q = dict(p) | {f"seam{k}": v for k, v in enumerate(seam)} | {f"rim{k}": v for k, v in enumerate(rim)}
	return on(q, names, weights)


def both(m, t, finish):
	m.put("fixed", t, finish)
	m.put("fixed", (t * [1, -1, 1])[:, ::-1], finish)


def camera(m, c, p):
	# The lens in its collar and the tab beside it, on the top plate's slope
	(s, y, _), r = c["at"], c["radius"]
	rise = lambda s: np.interp(s, [p["Mo"][0], p["Cm"][0], p["Em"][0]], [p["Mo"][2], p["Cm"][2], p["Em"][2]])
	slope = float((rise(s + 0.5) - rise(s - 0.5)))
	up, ground = unit([-slope, 0, 1.0]), float(rise(s))
	m.put("fixed", round_([s, y, ground - 0.1], up, [(0, r * 1.2), (0.12, r * 1.2), (0.16, r * 1.08), (0.45, r * 1.05), (0.75, r * 0.85)], 28), "hood")
	way = unit([-0.75, 0, 0.65])
	o = np.array([s - 0.2, y, ground + 0.35])
	m.put("fixed", round_(o, way, [(0, r * 0.95), (0.42, r * 0.95), (0.52, r * 0.84)], 28), "hood")
	m.put("fixed", round_(o + 0.5 * way, way, [(0, r * 0.8), (0.04, r * 0.74), (0.1, r * 0.5), (0.13, r * 0.2)], 28), "glassy")
	s, y, _ = c["tab"]
	tab = Face([s, y, float(rise(s))], RIGHT, unit([0.93, 0, 0.36]))        # a tongue leaning back off the hood, its end round
	line = np.concatenate([[[0.95, -0.3], [0.95, 1.9]], [[0.95 * np.cos(a), 1.9 + 0.95 * np.sin(a)] for a in np.linspace(0, np.pi, 13)[1:-1]], [[-0.95, 1.9], [-0.95, -0.3]]])
	m.solid_through("fixed", tab, line[::-1], 0.0, 0.3, "hood", 0.06)
