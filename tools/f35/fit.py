# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# fit.py [--write [--far]]: moves the body's lines (facts.json `body`) onto the photos: the skin through the solved points and just
# touching each photo's outline cut from the sky, with bending along each line held down. Prints what is left: points by
# distance, outlines by photo. The points, cameras and outlines are in references/research (not in git).
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import airframe
import dorsal
import look
import parts

airframe.SPLIT, airframe.RUN = 4, 2     # half the columns are enough to fit by
CUTS = os.path.join(HERE, "references", "research", "outlines-2026-12-23")
SURFACE = os.path.join(HERE, "references", "research", "surface-2026-12-23")
RAISED = re.compile(r"^(wheel_panel_upper$|gun_door|gun_vent|gun_fairing_(vent|rear)|inlet_|fin_|pod_)")      # marked points that stand on fairings, not on the skin
SKY = ("commons-gerwing-020486", "dvids-8010652", "dvids-8445966", "dvids-8445969", "dvids-9394018", "dvids-9771838", "dvids-9771844")
SEAMS = (176.0, 186.0, 196.0, 206.0)      # where the hull above its edge and under the bilge is held to the cowl
CORNER = {"intake_inner": ("hull", "chine"), "chine_bend": ("cowl", "edge"), "wing_kink": ("cowl", "edge"), "intake_upper": ("cowl", "edge"), "intake_lower": ("cowl", "corner")}
OFF = re.compile(r"^(chin|probe|nose_window|canopy_glass_aft|shoulder_inlet_top|gun_|wing_|flap|fin_|strip_fin|tip_|tailplane|belly_light|insignia_wing|boom_|cowl_window|canopy_aft|bow_foot|drain_outer|gear_)")
SKINS = {"hull": np.arange(2.0, 178, 3), "cowl": np.arange(167.0, 516, 3)}
MASKED = ((36, 86, "keel"), (196, 300, "deck"))      # the chin's sensor, and the gun's and inlet's fairings: stretches of an outline that are not the skin's
FIRM = re.compile(r"^(collar|edge_line|shelf)")      # never set aside as an odd one out
APART = re.compile(r"^(nozzle|wing_|flap|fin_|rudder_|tailplane_)")      # the nodes that stand off the body; the canopy, the doors and what is stowed are cut from it or lie inside
CLEAR = 3.0         # inches round the other parts (fins, wings, tail, nozzle, booms) where an outline may be theirs
ROOT = airframe.BODY["root"]["from"], airframe.BODY["root"]["to"]
BAY = airframe.BODY["bay"]["from"], airframe.BODY["bay"]["to"]
RIDGE = airframe.BODY["ridge"]["from"], airframe.BODY["ridge"]["to"]
FREE = float(os.environ.get("FREE", 2))
BEND = 0.035        # a line's bend, one sigma: slope an inch, over an inch, times 39 (as the other aircraft's a metre)


class Fit:
	def __init__(self):
		self.body = json.loads(json.dumps(airframe.BODY))
		self.crowned()
		self.first = json.loads(json.dumps(self.body))
		self.moves = [(w, n, k, c) for w in SKINS for n in self.body[w] for k, v in enumerate(self.body[w][n]) if v[0] > 1 for c in ((2,) if n in ("keel", "spine") else (1, 2)) if (n != "chine" or c == 1) and not (n == "root" and ROOT[0] < v[0] < ROOT[1])]
		self.where = {m: i for i, m in enumerate(self.moves)}
		self.points = {w: [] for w in SKINS}
		for n, p in json.load(open(look.SOLVED))["points"].items():
			if OFF.match(n):
				continue
			w, line = CORNER.get(n, (None, None))
			w = w or ("hull" if airframe.behind([p])[0] < 0 or p[0] < 180 else "cowl")
			if n == "nose_tip" or n.startswith("intake_") and not line and n != "intake_triangle_foot":
				continue
			self.points[w].append((re.sub("_(port|starboard)$", "", n), p[0], np.array([abs(p[1]), p[2]]), line, 0.5))
		marked = json.load(open(os.path.join(SURFACE, "points.json")))
		self.sure = {n for n, e in marked.items() if e["views"] >= 3 and e["miss"] < 0.7 and e["sigma"] < 0.8} | {n for n, *_ in self.points["hull"] + self.points["cowl"]}        # seen well enough never to be set aside
		for n, e in marked.items():
			if not RAISED.match(n):
				p = e["at"]
				self.points["hull" if airframe.behind([p])[0] < 0 or p[0] < 180 else "cowl"].append((n, p[0], np.abs(p[1:]) * [1, np.sign(p[2])], None, float(np.hypot(0.4, 0.3 * e["sigma"]))))
		r, axis = airframe.FACTS["nozzle"]["collar"]["radius"], airframe.FACTS["nozzle"]["axis"]
		self.points["cowl"] += [(f"collar_{a}", 520.0, np.array([r * np.sin(np.radians(a)), axis - r * np.cos(np.radians(a))]), None, 0.2) for a in (*range(4, 58, 6), *range(130, 180, 6))]
		self.points["cowl"] += [("edge_line", s, np.array([y, z]), "edge", 0.2) for s, y, z in self.body["edge_line"]["points"]]
		self.points["cowl"] += [("shelf", s, np.array([y, z]), "root", 0.2) for s, y, z in self.body["flank"]["shelf"]] + [("shelf_" + n, s, np.array([y, z]), n, 0.4) for n, v in self.body["flank"]["lines"].items() for s, y, z in v] + [("flank_wall", s, np.array([y, z]), None, 0.6) for s, y, z in self.body["flank"]["wall"]]
		shade = json.load(open(os.path.join(SURFACE, "shading.json")))        # the bay doors' bulges, read from their shading
		self.points["cowl"] += [("shade", s, np.array([shade["out"][j], h[j]]), None, 0.5) for s, h in zip(shade["stations"], shade["height"]) if BAY[0] + 4 < s < 388 for j in range(6, 46, 3)]
		mouth = self.body["mouth"]
		self.points["cowl"] += [(f"lip_{n}", mouth[n][0], np.array(mouth[n][1:]), None, 0.5) for n in ("lower_inner", "inner")]
		self.points["cowl"] = [(n, s, p, {"engine_seam_foot": "foot"}.get(n, line), slack) for n, s, p, line, slack in self.points["cowl"]]
		self.points["hull"] += [("lip_lower_inner", mouth["lower_inner"][0], np.array(mouth["lower_inner"][1:]), None, 0.5)]
		self.points["hull"] += [("seal", s, np.array([y, z]), None, 0.15) for s, y, z in json.load(open(os.path.join(SURFACE, "seal.json")))["points"]]
		self.points["hull"] += [("rear_" + n, s, np.array([y, z]), None, 0.5 if y < 3 else 0.15) for n, v in json.load(open(os.path.join(SURFACE, "rear.json"))).items() if n != "about" for s, y, z in v]
		self.points["cowl"] += [(n, s, p, line, max(slack, 0.3)) for n, s, p, line, slack in self.points["hull"] if n.startswith("rear_") and s > 175]        # the skin eases onto the cowl's from there
		brow = json.load(open(os.path.join(SURFACE, "brow.json")))
		self.points["hull"] += [("glass_front", s, np.array([y, z]), None, 0.15) for s, y, z in brow["front"]] + [("brow_" + n, p[0], np.array(p[1:]), None, 0.12) for n, p in brow["corners"].items()]
		self.sure |= {"seal", "rear_glass", "rear_frame", "glass_front"} | {"brow_" + n for n in brow["corners"]}
		self.lumps = np.concatenate([airframe.lump("blister").reshape(-1, 3), dorsal.reflectors()[0][0].reshape(-1, 3)])
		self.rims = self.outlines()
		self.bump = []        # the bump's edge against the inside of the intake, port or starboard (research intake-2026-12-23/bump.py)
		for n, e in json.load(open(os.path.join(SURFACE, "bump.json"))).items():
			name, side = n.split(":")
			p = np.array(e["points"])[::3]
			t = np.gradient(p, axis=0)
			out = np.stack([t[:, 1], -t[:, 0]], 1) / np.hypot(*t.T)[:, None]
			project = look.through(name)[0]
			toward = np.diff(project(np.array([[186.0, 34.0 * int(side), 0], [186.0, 50.0 * int(side), 0]]))[0], axis=0)[0]
			if "9734590" in n:        # grazes the bump: its edge there turns on the camera
				continue
			self.bump.append((n, p, out * np.sign(out @ toward)[:, None], int(side), project))

	def upper(self):
		# The lines nearest the centreline on top, knot by knot, each with the least room it keeps to the next: (skin, [line, ...], knot, room)
		for w, names, side in (("hull", ("sill", "shoulder", "crown", "spine"), "chine"), ("cowl", ("shoulder", "crown", "spine"), "edge")):
			for k, knot in enumerate(self.body[w]["crown"]):
				if knot[0] < 1 or w == "hull" and knot[0] > 230:
					continue
				own = [next((i for i, r in enumerate(self.body[w][n]) if r[0] == knot[0]), None) for n in names]
				if None not in own:
					yield w, names, own, min(0.08 * float(airframe.curved(self.body[w][side], 1)(knot[0])), 3.0)

	def crowned(self):
		# Lines that have crossed the centreline, or dip toward it, start again from the outline the photos can have seen: the section's
		# hull, level across the middle. No photo sees into a trough, so a fit left free makes one
		found = []
		for w, names, own, room in self.upper():
			p = [self.body[w][n][i] for n, i in zip(names, own)]
			if all(a[1] - b[1] > 0.5 * room and b[2] > a[2] - 0.02 for a, b in zip(p, p[1:])):
				continue
			h = self.section(w, np.array([p[0][0]]))[0]
			h = h[h[:, 0].argmax():]
			f = np.concatenate([np.linspace(a, b, 12) for a, b in zip(h, h[1:])])
			f = f[f[:, 0] < max(14.0, 5 * room)]
			f = np.concatenate([f, f * [-1, 1]])
			f = f[np.lexsort((f[:, 1], f[:, 0]))]
			top = []        # the upper hull
			for q in f:
				while len(top) > 1 and (top[-1][0] - top[-2][0]) * (q[1] - top[-2][1]) >= (top[-1][1] - top[-2][1]) * (q[0] - top[-2][0]):
					top.pop()
				top.append(q)
			top = np.array(top)
			for j, (n, i) in enumerate(zip(names, own)):
				rank = len(names) - 1 - j
				if n == "sill" and p[0][0] > 70:
					continue
				y = 0.0 if n == "spine" else max(p[j][1], rank * room * 1.6)
				self.body[w][n][i][1:3] = [y, float(np.interp(y, *top.T))]
			found.append(f"{w} {p[0][0]:.0f}")
		if found:
			print("started again at the crown:", ", ".join(found), flush=True)

	def others(self, project, size, shape):
		# Where the photo may show a part that is not the body: the other parts' triangles, drawn CLEAR inches wider
		k = shape[1] / size[0]
		im = Image.new("L", (shape[1], shape[0]))
		d = ImageDraw.Draw(im)
		for name, faces in self.apart.items():
			for t in faces:
				q, z = project(t.reshape(-1, 3))
				q = (q * k).reshape(-1, 3, 2)
				for a in q[(z.reshape(-1, 3) > 10).all(1)]:
					d.polygon([tuple(p) for p in a], fill=255)
		inch = np.linalg.norm(np.diff(project(np.array([[400.0, 0, 0], [400, 1, 0], [400, 0, 0], [401, 0, 0], [400, 0, 0], [400, 0, 1]]))[0], axis=0)[::2], axis=1).max() * k
		r = max(1, int(round(CLEAR * inch)))
		small = im.resize((max(1, im.width * 3 // r), max(1, im.height * 3 // r)), Image.BOX).point(lambda v: 255 if v else 0) if r > 3 else im
		return np.asarray(small.filter(ImageFilter.MaxFilter(7 if r > 3 else 2 * r + 1)).resize(im.size)) > 0

	def outlines(self):
		out, self.slack = {}, {}
		self.apart = {n: [t for t, _ in v] for n, v in parts.nodes(0.5).items() if APART.match(n)}
		boom = parts.triangles(airframe.boom())
		self.apart["boom"] = [boom, boom * [1, -1, 1]]
		for name in SKY:
			m = np.asarray(Image.open(os.path.join(CUTS, name + ".png"))) > 0
			project, eye, size = look.through(name)
			f = m.astype(np.float32)
			for _ in range(4):
				f = (f + np.roll(f, 1, 0) + np.roll(f, -1, 0) + np.roll(f, 1, 1) + np.roll(f, -1, 1)) / 5
			gy, gx = (np.roll(f, -1, 0) - np.roll(f, 1, 0)) / 2, (np.roll(f, -1, 1) - np.roll(f, 1, 1)) / 2
			rim = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
			rim[:3], rim[-3:], rim[:, :3], rim[:, -3:] = 0, 0, 0, 0
			y, x = np.nonzero(rim)
			keep = ((x + 2 * y) % 5 == 0) & ~self.others(project, size, m.shape)[y, x]
			y, x = y[keep], x[keep]
			n = -np.stack([gx[y, x], gy[y, x]], -1)
			long = np.hypot(*n.T)
			good, k = long > 1e-3, size[0] / m.shape[1]
			out[name] = (np.stack([x + 0.5, y + 0.5], -1)[good] * k, n[good] / long[good][:, None], project, k)
		for name, arcs in json.load(open(os.path.join(SURFACE, "arcs.json"))).items():        # outlines traced against sky or sea in other photos
			place, normal = [], []
			for arc in arcs:
				p = np.array(arc["points"])
				t = np.gradient(p, axis=0)
				n = np.stack([t[:, 1], -t[:, 0]], 1)
				n *= np.sign(n @ np.array(arc["outside"], float))[:, None]
				place.append(p), normal.append(n / np.linalg.norm(n, axis=1)[:, None])
			out[name] = (np.concatenate(place), np.concatenate(normal), look.through(name)[0], 1.0)
			self.slack[name] = arcs[0].get("slack", 0.6)
		return out

	def section(self, w, s):
		return airframe.Body(w, self.body).half(s)

	def slopes(self, w, s, base):
		# How sections move with each knot of their skin: (stations, columns, 2, moves). A section is linear in its corners
		out = np.zeros(base.shape + (len(self.moves),), np.float32)
		body = airframe.Body(w, self.body)
		c = body.corners(s)
		share = np.zeros((len(body.names),) + base.shape)
		for m in range(len(body.names)):
			unit = np.zeros_like(c)
			unit[..., 2], unit[..., m, :2] = c[..., 2], 1
			share[m] = body.rounded(unit)
		for (v, n, k, c), i in self.where.items():
			if v != w:
				continue
			at = self.body[w][n]
			held = (s >= at[max(k - 2, 0)][0]) & (s <= at[min(k + 2, len(at) - 1)][0])
			if held.any():
				was = airframe.curved(at, c)(s[held])
				at[k][c] += 1e-3
				out[held, :, c - 1, i] = share[body.names.index(n)][held, :, c - 1] * ((airframe.curved(at, c)(s[held]) - was) / 1e-3)[:, None]
				at[k][c] -= 1e-3
		return out

	def rows(self, near):
		value, wide, note = [], [], []
		def add(v, j, what):
			value.append(float(v)), wide.append(j), note.append(what)
		grids = {}
		for w, s in SKINS.items():
			h = self.section(w, s)
			grids[w] = (s, h, self.slopes(w, s, h))
			if not self.points[w]:
				continue
			t = np.array([p[1] for p in self.points[w]])
			skin = self.section(w, t)
			for i, (name, at, p, line, slack) in enumerate(self.points[w]):
				if i % 40 == 0:        # forty at a time: a quarter of a gigabyte for all of them at once
					slope = self.slopes(w, t[i : i + 40], skin[i : i + 40])
				if line:        # held to a named line
					k = [self.where.get((w, line, j, 1)) for j in range(len(self.body[w][line]))]
					corner = airframe.Body(w, self.body).corners(np.array([at]))[0, airframe.Body(w, self.body).names.index(line), :2]
					for c in (0, 1):
						row = np.zeros(len(self.moves))
						for j in range(len(self.body[w][line])):
							if (w, line, j, c + 1) in self.where:
								self.body[w][line][j][c + 1] += 1e-3
								row[self.where[(w, line, j, c + 1)]] = (airframe.curved(self.body[w][line], c + 1)(at) - corner[c]) / 1e-3
								self.body[w][line][j][c + 1] -= 1e-3
						add((corner[c] - p[c]) / slack, row / slack, ("point", name, at, slack))
					continue
				a, b = skin[i, :-1], skin[i, 1:]
				d = b - a
				f = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
				q = a + d * f[:, None]
				k = np.hypot(*(p - q).T).argmin()
				n = np.array([d[k, 1], -d[k, 0]]) / max(np.hypot(*d[k]), 1e-9)
				add((q[k] - p) @ n / slack, n @ (slope[i % 40, k] * (1 - f[k]) + slope[i % 40, k + 1] * f[k]) / slack, ("point", name, at, slack))
		for w in SKINS:
			for k, (low, high) in enumerate(zip(self.body[w]["crown"], self.body[w]["spine"])):
				if (w, "spine", k, 2) in self.where and low[2] - high[2] > -0.02 * low[1]:
					row = np.zeros(len(self.moves))
					row[self.where[(w, "spine", k, 2)]], row[self.where[(w, "crown", k, 2)]] = -1 / 0.2, 1 / 0.2
					add((low[2] - high[2] + 0.02 * low[1]) / 0.2, row, ("top", w, low[0]))
		s = np.array(SEAMS)
		a, b, at = self.section("hull", s), self.section("cowl", s), airframe.slot(airframe.HULL)
		ja, jb = self.slopes("hull", s, a), self.slopes("cowl", s, b)
		for i in range(len(s)):
			for c in range(a.shape[1]):
				if at["bilge"] < c < at["chine"]:
					continue
				u, d = b[i, :-1], np.diff(b[i], axis=0)
				f = np.clip(((a[i, c] - u) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
				q = u + d * f[:, None]
				k = np.hypot(*(a[i, c] - q).T).argmin()
				n = np.array([d[k, 1], -d[k, 0]]) / max(np.hypot(*d[k]), 1e-9)
				add((q[k] - a[i, c]) @ n / 0.6, n @ (jb[i, k] * (1 - f[k]) + jb[i, k + 1] * f[k] - ja[i, c]) / 0.6, ("seam", str(s[i]), s[i]))
		for name, (pixel, normal, project, scale) in list(self.rims.items()):
			every, tag = [], []
			for w, (s, h, _) in grids.items():
				g = np.concatenate([np.broadcast_to(s[:, None, None], (*h.shape[:2], 1)), h], -1)
				ahead = airframe.behind(g) < 0
				i, j = np.nonzero(ahead if w == "hull" else ~ahead)
				for flip in (1, -1):
					every.append(g[i, j] * [1, flip, 1]), tag.extend((w, a, b, flip) for a, b in zip(i, j))
			every = np.vstack(every)
			q, _ = project(every)
			per = np.stack([(project(every + np.eye(3)[a] * 0.01)[0] - q) / 0.01 for a in range(3)], -1)
			inch = np.linalg.norm(per, axis=1).max(1).mean()
			kept = []
			proud, _ = project(self.lumps)
			furthest = []        # the model's furthest point out across each place on the outline
			small, place, out = q.astype(np.float32), pixel.astype(np.float32), normal.astype(np.float32)
			for i in range(0, len(place), 48):
				p, n = place[i : i + 48], out[i : i + 48]
				across = np.outer(n[:, 1], small[:, 0]) - np.outer(n[:, 0], small[:, 1]) - (p[:, 0] * n[:, 1] - p[:, 1] * n[:, 0])[:, None]
				along = np.where(np.abs(across) < 1.8 * inch, n @ small.T, -np.inf)
				k = along.argmax(1)
				furthest += [int(b) if np.isfinite(along[a, b]) else -1 for a, b in enumerate(k)]
			for p, n, k in zip(pixel, normal, furthest):
				if k < 0:
					continue
				miss = float((q[k] - p) @ n) / inch
				lump = proud - p
				lump = lump[np.abs(lump[:, 0] * n[1] - lump[:, 1] * n[0]) < 1.8 * inch]
				if len(lump) and (lump @ n).max() / inch > miss - 0.5:        # the belly's blister or a pod may make this outline
					continue
				if abs(miss) < 10:
					kept.append((p, n))
				if abs(miss) > (near if name in SKY else 10):        # a traced arc is known to be the skin's
					continue
				w, a, b, flip = tag[k]
				s = grids[w][0][a]
				low = grids[w][1][a, b, 1] < 0
				if low and w == "hull" and MASKED[0][0] < s < MASKED[0][1] or not low and w == "cowl" and MASKED[1][0] < s < MASKED[1][1] and grids[w][1][a, b, 0] > 40:
					continue
				sigma = max(self.slack.get(name, 0.6), 1.0 * scale / inch)
				if name in self.slack:        # a near camera draws the canopy larger than the tail
					sigma *= np.linalg.norm(per[k], axis=0).max() / inch
				add(miss / sigma, (grids[w][2][a, b, 0] * (per[k][:, 1] @ n) * flip + grids[w][2][a, b, 1] * (per[k][:, 2] @ n)) / inch / sigma / 1.5, ("outline", name, s))
				value[-1] /= 1.5
			self.rims[name] = np.array([p for p, _ in kept]), np.array([n for _, n in kept]), project, scale
		at, s = airframe.slot(airframe.HULL), np.arange(152.0, 207, 2)
		c = slice(at["bilge"], at["chine"] + 1)
		h = self.section("hull", s)
		slope = self.slopes("hull", s, h)[:, c].reshape(-1, 2, len(self.moves))
		g = np.concatenate([np.broadcast_to(s[:, None, None], (*h.shape[:2], 1)), h], -1)[:, c].reshape(-1, 3)
		for name, place, normal, side, project in self.bump:
			every = g * [1, side, 1]
			q = project(every)[0]
			per = np.stack([(project(every + np.eye(3)[a] * 0.01)[0] - q) / 0.01 for a in range(3)], -1)
			inch = np.linalg.norm(per, axis=1).max(1).mean()
			for p, n in zip(place, normal):
				across = (q - p) @ np.array([n[1], -n[0]])
				along = np.where(np.abs(across) < 1.5 * inch, (q - p) @ n, -np.inf)
				k = int(along.argmax())
				if not np.isfinite(along[k]):
					continue
				here = np.linalg.norm(per[k], axis=0).max()
				add(along[k] / here, (slope[k, 0] * (per[k][:, 1] @ n) * side + slope[k, 1] * (per[k][:, 2] @ n)) / here, ("bump", name, g[k, 0], g[k].round(1).tolist()))
		return np.array(value), np.array(wide), note

	def bends(self):
		# What holds the lines where no photo does: little bending along each, and the first shape's place
		value, wide = [], []
		for (w, n, k, c), i in self.where.items():
			at, was = self.body[w][n], self.first[w][n]
			row = np.zeros(len(self.moves))
			row[i] = 1 / 5.0
			value.append((at[k][c] - was[k][c]) / 5.0), wide.append(row)
			if 0 < k < len(at) - 1 and not (n in ("edge", "root", "deck") and at[k - 1][0] < ROOT[1] < at[k + 1][0]):        # the side steps in at the flaperon's hinge
				a, b, d = (at[m][0] for m in (k - 1, k, k + 1))
				e = np.array([1 / (b - a), -1 / (b - a) - 1 / (d - b), 1 / (d - b)]) / np.sqrt((d - a) / 2) * 39 ** 0.5 / BEND / FREE / (4 if n in ("keel", "spine") or n in ("crown", "shoulder", "sill") and w == "hull" else 1)
				row, v = np.zeros(len(self.moves)), 0.0
				for m, x in zip((k - 1, k, k + 1), e):
					v += x * at[m][c]
					if (w, n, m, c) in self.where:
						row[self.where[(w, n, m, c)]] += x
				value.append(v), wide.append(row)
		# Neighbouring lines stay apart across the body: one crowding its neighbour turns a round corner into a sharp one
		for w in SKINS:
			names = list(self.body[w])
			for m, (n, low, high) in enumerate(zip(names[1:-1], names, names[2:]), 1):
				if n in ("chine", "edge", "root", "sill") or w == "cowl" and n == "deck":
					continue
				for k, knot in enumerate(self.body[w][n]):
					below, above = (next((i for i, q in enumerate(self.body[w][m]) if q[0] == knot[0]), None) for m in (low, high))
					if below is None or above is None or n in ("crest", "foot") and RIDGE[0] < knot[0] < RIDGE[1]:
						continue
					p, a, b = (np.array(self.body[w][q][i][1:3], float) for q, i in ((n, k), (low, below), (high, above)))
					long = np.hypot(*(b - a))
					if long < 4:
						continue
					t = (b - a) / long
					share = (p - a) @ t / long
					want = min(max(share, 0.28), 0.72)
					if want == share:
						continue
					row = np.zeros(len(self.moves))
					for q, i, x in ((n, k, 1.0), (low, below, want - 1), (high, above, -want)):
						for c in (1, 2):
							if (w, q, i, c) in self.where:
								row[self.where[(w, q, i, c)]] += x * t[c - 1] / 0.5
					value.append((share - want) * long / 0.5), wide.append(row)
		# Away from the hook's ridge its two lines lie on the skin, a third and two thirds of the way from the keel to the trough
		# (and away from the wing's root, that line lies between the sharp edge and the deck)
		for n, t, low, high, zone in (("crest", 1 / 3, "keel", "trough", RIDGE), ("foot", 2 / 3, "keel", "trough", RIDGE), ("root", 0.3, "edge", "deck", ROOT), ("split", 0.5, "belly", "bilge", BAY)):
			for k, knot in enumerate(self.body["cowl"][n]):
				if zone[0] < knot[0] < zone[1] or n == "root" and knot[0] > zone[1]:        # behind the wing that line is the shelf's sharp edge
					continue
				for c in (1, 2):
					if n == "foot" and c == 2 and BAY[0] < knot[0] < BAY[1]:        # there the shading gives it
						continue
					row, left = np.zeros(len(self.moves)), 0.0
					for q, x in ((n, 1.0), (low, t - 1), (high, -t)):
						at = self.body["cowl"][q]
						left += x * float(airframe.curved(at, c)(knot[0]))
						near = [i for i, r in enumerate(at) if abs(r[0] - knot[0]) < 1e-6]
						if near and ("cowl", q, near[0], c) in self.where:
							row[self.where[("cowl", q, near[0], c)]] += x / 0.6
					value.append(left / 0.6), wide.append(row)
		# The side wall keeps near the plane from the corner under it to the sharp edge where no mark says otherwise
		C = self.body["cowl"]
		for k, knot in enumerate(C["wall"]):
			if not 230 < knot[0] < 310:
				continue
			p, a, b = np.array(knot[1:3], float), *(np.array([float(airframe.curved(C[n], c)(knot[0])) for c in (1, 2)]) for n in ("corner", "edge"))
			t = (b - a) / np.hypot(*(b - a))
			out, share = np.array([-t[1], t[0]]), float(np.clip((p - a) @ t / np.hypot(*(b - a)), 0, 1))
			row = np.zeros(len(self.moves))
			for n, x in (("wall", 1.0), ("corner", share - 1), ("edge", -share)):
				near = [i for i, r in enumerate(C[n]) if abs(r[0] - knot[0]) < 1e-6]
				for c in (1, 2):
					if near and ("cowl", n, near[0], c) in self.where:
						row[self.where[("cowl", n, near[0], c)]] += x * out[c - 1] / 1.5
			value.append((p - a) @ out / 1.5), wide.append(row)
		# The deck's outer line stays inboard of the sharp edge, or the skin folds over it
		for k, knot in enumerate(C["deck"]):
			short = 5 - float(airframe.curved(C["edge"], 1)(knot[0])) + knot[1]
			if 190 < knot[0] < 320 and short > 0:
				row = np.zeros(len(self.moves))
				row[self.where[("cowl", "deck", k, 1)]] = 1 / 0.2
				value.append(short / 0.2), wide.append(row)
		# On top each line lies inboard of the last and no lower: the section rises to the centreline and crosses it level
		for w, names, own, room in self.upper():
			for m in range(len(names) - 1):
				(low, i), (high, j) = (names[m], own[m]), (names[m + 1], own[m + 1])
				a, b = self.body[w][low][i], self.body[w][high][j]
				if low == "sill" and a[0] > 70:
					continue
				for short, slack, c, sign in ((room - a[1] + b[1], 0.15, 1, -1.0), (a[2] - b[2] + 0.02 * (a[1] - b[1]), 0.08, 2, 1.0)):
					if short > 0:
						row = np.zeros(len(self.moves))
						for n, q, x in ((low, i, sign), (high, j, -sign)):
							if (w, n, q, c) in self.where:
								row[self.where[(w, n, q, c)]] = x / slack
						value.append(short / slack), wide.append(row)
		# The nose, the canopy and the sharp edge bulge: none of their lines falls inside its neighbours
		names = list(self.body["hull"])
		for m, (n, low, high) in enumerate(zip(names[1:-1], names, names[2:]), 1):
			for k, knot in enumerate(self.body["hull"][n]):
				if knot[0] > (70 if n in ("brow", "sill", "lower") else 230 if n in ("shoulder", "crown") else 170) or knot[0] < 1:
					continue
				p, a, b = (np.array(self.body["hull"][q][k][1:3], float) for q in (n, low, high))
				long = np.hypot(*(b - a))
				if long < 0.5:
					continue
				t = (b - a) / long
				out, share = np.array([t[1], -t[0]]), float(np.clip((p - a) @ t / long, 0.2, 0.8))
				short = (0.14 if n == "chine" else 0.09) * long - (p - a - share * (b - a)) @ out
				if short <= 0:
					continue
				row, slack = np.zeros(len(self.moves)), 0.05 + 0.01 * long
				for q, x in ((n, 1.0), (low, share - 1), (high, -share)):
					for c in (1, 2):
						if ("hull", q, k, c) in self.where:
							row[self.where[("hull", q, k, c)]] -= x * out[c - 1] / slack
				value.append(short / slack), wide.append(row)
		return np.array(value), np.array(wide)

	def run(self, turns=14):
		for turn in range(turns):
			v, j, note = self.rows(6 if turn < 2 else 3)
			w = np.where([n[0] in ("top", "seam") or n[0] == "outline" and n[1] not in SKY or n[0] == "point" and (n[1] in self.sure or bool(FIRM.match(n[1]))) for n in note], 1, 1 / (1 + (v / 2.5) ** 2))
			b, k = self.bends()
			step = np.linalg.solve((j * w[:, None]).T @ j + k.T @ k + 0.15 * np.eye(len(self.moves)), -(j.T @ (v * w)) - k.T @ b)
			step = np.clip(step, -2.5, 2.5) * (1 if turn < 6 else 0.5)        # shorter later on, or the bump's edge swings to and fro
			for (s, n, i, c), x in zip(self.moves, step):
				self.body[s][n][i][c] += float(x)
			print(f"turn {turn}: {len(v)} rows, rms {np.sqrt((w * v * v).sum() / w.sum()):.2f} sigma, moved {np.abs(step).max():.2f} in at most", flush=True)
		return self.rows(6)


def moved(which, first, body):
	# How far each section of the skin moved, square to itself, and where: (inches, skin, s, y, z), the most of each station.
	# A line that slides along the skin it lies on moves nothing
	at = SKINS[which][::2]
	was, now = (airframe.Body(which, {**body, which: b[which]}).half(at) for b in (first, body))
	for s, old, new in zip(at, was, now):
		a, d = old[:-1], np.diff(old, axis=0)
		t = np.clip(((new[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
		far = np.linalg.norm(new[:, None] - a - t[..., None] * d, axis=2).min(1)
		k = int(far.argmax())
		yield far[k], which, float(s), *map(float, new[k])


def main():
	fit = Fit()
	v, _, note = fit.run()
	left = sorted(((abs(e) * n[3], n[1], n[2]) for e, n in zip(v, note) if n[0] == "point" and n[1] != "shade"), reverse=True)
	shade = [abs(e) * n[3] for e, n in zip(v, note) if n[0] == "point" and n[1] == "shade"]
	print(f"the doors' shading: {len(shade)} places, median {np.median(shade):.2f} in, nine in ten under {np.quantile(shade, 0.9):.2f}")
	print(f"{len(left)} point rows: median {np.median([m for m, *_ in left]):.2f} in, nine in ten under {np.quantile([m for m, *_ in left], 0.9):.2f}; worst " + ", ".join(f"{n} {m:.1f} at {s:.0f}" for m, n, s in left[:12]))
	seam = np.array([abs(e) * 0.6 for e, n in zip(v, note) if n[0] == "seam"])
	print(f"the skins part at the seam by {np.median(seam):.2f} in (median), {seam.max():.2f} at most")
	for name, *_ in fit.bump:
		m = [(e * 1.0, n[3]) for e, n in zip(v, note) if n[0] == "bump" and n[1] == name]
		print(f"bump {name:26s} {len(m):3d} places, median {np.median([abs(e) for e, _ in m]):.2f} in, worst {max(m, key=lambda r: abs(r[0]))}; " + " ".join(f"{e:+.1f}" for e, _ in m))
	for name in fit.rims:
		scale = max(fit.slack.get(name, 0.6), fit.rims[name][3] / np.linalg.norm(np.diff(fit.rims[name][2](np.array([[300.0, 0, 0], [301.0, 0, 0], [300.0, 1, 0], [300.0, 0, 1]]))[0], axis=0), axis=1).max())
		m = np.array([(abs(e) * 1.5 * scale, n[2]) for e, n in zip(v, note) if n[0] == "outline" and n[1] == name])
		if len(m):
			print(f"outline {name:24s} {len(m):4d} places, median {np.median(m[:, 0]):.2f} in, nine in ten under {np.quantile(m[:, 0], 0.9):.2f}, worst near {m[m[:, 0].argmax(), 1]:.0f}")
	worst = [(max(b[1] - a[1], a[2] - b[2]), w, a[0], n) for w, names, own, _ in fit.upper() for n, a, b in zip(names, *([fit.body[w][q][i] for q, i in zip(names[z:], own[z:])] for z in (0, 1)))]
	print("on top, the most a line lies outboard of or above the next one in: {:.2f} in ({} at {:.0f}, {})".format(*max(worst)))
	far = sorted((r for w in SKINS for r in moved(w, fit.first, fit.body)), reverse=True)
	print("the skin moved most: " + ", ".join(f"{w} at [{s:.0f}, {y:.1f}, {z:.1f}] by {m:.1f} in" for m, w, s, y, z in far[:12]))
	if "--keep" in sys.argv:        # the lines as fitted, to look at before they are taken
		with open(sys.argv[sys.argv.index("--keep") + 1], "w") as f:
			json.dump({w: fit.body[w] for w in SKINS}, f)
	if far[0][0] > 1.5 and "--far" not in sys.argv:        # a skin no photo holds any more comes loose
		sys.exit("not written: the skin moved over 1.5 in (--far to take it)")
	if "--write" in sys.argv and airframe.JET != "f35a":
		sys.exit("the fit writes the A's own lines (facts.json): a variant's go in its file by hand")
	if "--write" in sys.argv:
		path = os.path.join(HERE, "facts.json")
		facts = json.load(open(path))
		for w in SKINS:
			facts["body"][w] = {n: [[round(float(c), 3) for c in k] for k in at] for n, at in fit.body[w].items()}
		with open(path + ".edit", "w") as f:
			json.dump(facts, f, indent=1, ensure_ascii=False)
		os.replace(path + ".edit", path)


if __name__ == "__main__":
	main()
