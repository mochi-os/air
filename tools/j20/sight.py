# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Looks out of the cockpit every way from the head's travel, the seat down, in the middle and up, and fails any line of sight that meets the inside of the
# exterior's skin, or nothing at all below the sill, without crossing the canopy's glass: the game draws no face from
# behind, so there the ground would show through. Fails too any control or lettering that no place of the head sees most
# of, lettering that something fixed lies over or that stands on nothing, and any lamp the eye at rest does not see most of
# wherever the throttles stand. Without Blender.
#
# usage: python3 -P sight.py [OUT.jpg]
import copy, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
sys.dont_write_bytecode = True
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import interior  # noqa: E402
import look  # noqa: E402
import sit  # noqa: E402

HEADS = [(0, 0, 0), (0, 0, 45), (0, 0, -45), (-110, 0, 10), (-60, -120, 0), (-60, 120, 0), (30, -90, 30), (30, 90, 30)]      # aft, out and up from the eye, mm: the head's travel
SIZE = 700
OUTSIDE = ("glass", "combiner")
MOST, GRIPPED = 0.6, 0.05      # the share of a control or of lettering one place of the head must see; of a button on a grip, which the hand finds


def soup():
	# Every triangle, aft, up, out: corners, and whose: inside the cockpit or the exterior's (its node and finish)
	pit, _ = sit.shared()
	corner, owner = [], []
	for name, part in interior.whole(interior.assemble(), pit).items():
		v = np.array(part.vertices) @ np.array([[-1.0, 0, 0], [0, 0, -1], [0, 1, 0]]) + [interior.ORIGIN / 1000, 0, 0]
		corner.append(v[np.array([(f[0], f[i], f[i + 1]) for f in part.faces for i in range(1, len(f) - 1)])])
		owner += [("", f"{name} {i} {c}") for f, c, i in zip(part.faces, part.finishes, part.islands) for _ in range(len(f) - 2)]
	nodes, rig = look.built()
	of = look.places(rig, {})
	import parts
	for name, part in nodes.items():
		if not part.faces or name.startswith(("cockpit", "pilot")):
			continue
		turn, shift = of(name if name in rig else None)
		v = parts.back(np.array(part.vertices)) @ turn.T + shift
		near = [(f, c) for f, c in zip(part.faces, part.finishes) if v[f][:, 0].min() < 9 and c not in OUTSIDE]
		if near:
			corner.append(v[np.array([(f[0], f[i], f[i + 1]) for f, _ in near for i in range(1, len(f) - 1)])])
			owner += [(name, c) for f, c in near for _ in range(len(f) - 2)]
	corner = np.concatenate(corner)
	while True:      # the largest halved until the renderer's points cover them close up
		edge = np.linalg.norm(corner - np.roll(corner, -1, 1), axis=2)
		large = np.flatnonzero(edge.max(1) > 0.3)
		if not len(large):
			return corner, owner
		k = edge[large].argmax(1)
		a, b, c = (corner[large, (k + i) % 3] for i in range(3))
		corner[large] = np.stack([a, (a + b) / 2, c], 1)
		corner = np.concatenate([corner, np.stack([(a + b) / 2, b, c], 1)])
		owner += [owner[i] for i in large]


class Lines:
	# Every triangle of the cockpit at rest, mm aft, out, up, and what the line from a place meets first
	def __init__(self, m):
		pit, _ = sit.shared()
		corner, self.owner = [], []
		for name, part in interior.whole(m, pit).items():
			v = np.array(part.vertices) @ np.array([[-1.0, 0, 0], [0, -1, 0], [0, 0, 1]]) * 1000 + [interior.ORIGIN, 0, 0]
			corner.append(v[np.array([(f[0], f[i], f[i + 1]) for f in part.faces for i in range(1, len(f) - 1)], int).reshape(-1, 3)])
			self.owner += [name] * len(corner[-1])
		self.owner, self.corner = np.array(self.owner), np.concatenate(corner)
		self.middle = self.corner.mean(1)
		self.reach = np.linalg.norm(self.corner - self.middle[:, None], axis=2).max(1)
		self.normal = np.cross(self.corner[:, 1] - self.corner[:, 0], self.corner[:, 2] - self.corner[:, 0])

	def only(self, which):
		# Some of the triangles by themselves
		some = copy.copy(self)
		some.owner, some.corner, some.middle, some.reach, some.normal = (v[which] for v in (self.owner, self.corner, self.middle, self.reach, self.normal))
		return some

	def meets(self, at, way, near, far, but=None):
		# How far along a line it first meets a face, and whose; None where it meets none between near and far
		w = self.middle - at
		along, slope = w @ way, self.normal @ way
		by = (np.linalg.norm(w - along[:, None] * way, axis=1) < self.reach) & (along > near - self.reach) & (along < far + self.reach) & (np.abs(slope) > 1e-9)
		k = np.flatnonzero(by if but is None else by & ~but)
		q, n = self.corner[k], self.normal[k]
		t = np.einsum("ij,ij->i", q[:, 0] - at, n) / slope[k]
		h, hit = at + t[:, None] * way, (t > near) & (t < far)
		for i in range(3):
			hit &= np.einsum("ij,ij->i", np.cross(q[:, (i + 1) % 3] - q[:, i], h - q[:, i]), n) >= -1e-9
		return (float(t[hit].min()), str(self.owner[k[hit][t[hit].argmin()]])) if hit.any() else None

	def seen(self, points, but):
		# The largest share of the points that one place of the head sees, and what stands before the rest
		most, before = 0.0, set()
		for head in HEADS:
			eye = np.array(interior.EYE, float) + head
			way = eye - points
			far = np.linalg.norm(way, axis=1)
			met = [self.meets(p, w / f, 0.3, f - 20, but) for p, w, f in zip(points, way, far)]
			most = max(most, sum(x is None for x in met) / len(met))
			before |= {x[1] for x in met if x}
			if most > MOST:
				break
		return most, sorted(before)


def unlit(m, lines):
	# The lamps the eye at rest does not see most of, over the throttles' travel: nobody leans to look for a light
	found, slides = [], ("throttle_left", "throttle_right")
	stands = [(lines.only(~np.isin(lines.owner, slides)), np.zeros(3))]      # whose faces, and how far they have moved
	for name in slides:
		joint, own = m.joints[name], lines.only(lines.owner == name)
		if joint["motion"] != "slide" or not len(own.owner):
			raise RuntimeError(f"{name}: no faces that slide")
		keys = np.asarray(joint["keys"], float)
		stands += [(own, np.asarray(joint["axis"], float) * np.interp(at, *keys.T)) for at in np.linspace(keys[0, 0], keys[-1, 0], 12)]
	across = np.linspace(-0.45, 0.45, 5)
	for name, lamp in sorted(m.lamps.items()):
		at, right, up, out = (np.asarray(lamp[k], float) for k in ("at", "right", "up", "normal"))
		wide, tall = lamp["size"]
		points = [at + right * wide * a + up * tall * b + out * 0.3 for a in across for b in across if a * a + b * b < 0.25]      # a round lamp's square corners lie under its rim
		clear, before = 0, set()
		for p in points:
			way = np.array(interior.EYE, float) - p
			far = np.linalg.norm(way)
			met = [some.meets(p - by, way / far, 0.3, far - 20) for some, by in stands]      # what has moved one way is met by the line moved the other
			clear += not any(met)
			before |= {x[1] for x in met if x}
		if clear < MOST * len(points):
			found.append(f"{name}: {clear / len(points):.0%} of the lamp is seen from the eye at rest, past {', '.join(sorted(before))}")
	return found


def ink(row, face):
	# Places over a legend's lettering, in each language: heights across and up from its middle
	if "strokes" in row:
		return [np.concatenate([(np.asarray(q)[:-1] + np.asarray(q)[1:]) / 2 for q in row["strokes"] if len(q) > 1])]
	glyphs = [face[c.upper()] for c in row["text"]]
	sizes = [(sum(g["advance"] for g in glyphs) - glyphs[-1]["advance"] + glyphs[-1]["width"], 1.0)] + ([(1.45 * len(row["chinese"]), 1.4)] if row.get("chinese") else [])
	return [np.stack(np.meshgrid(np.linspace(-w / 2, w / 2, 5), np.linspace(-t / 2, t / 2, 3)), -1).reshape(-1, 2) for w, t in sizes]


def buried():
	# The controls, the lamps and the lettering nobody in the seat can see or read, and why
	m, found = interior.assemble(), []
	lines, face = Lines(m), json.load(open(os.path.join(HERE, "../../web/src/assets/ms33558.json")))["glyphs"]
	fixed = ~np.isin(lines.owner, [n for n in m.joints if n != "seat_bucket"])
	held = {m.joints[n]["drive"]: n for n in m.joints}
	guards = {held[c["holds"]["drive"]]: n for n, c in m.controls.items() if c.get("holds")}      # a guarded switch is seen with its guard up
	chance = np.random.default_rng(1)

	def rides(name, top):
		while name in m.joints:
			if name == top:
				return True
			name = m.joints[name]["parent"]
		return False

	for name in sorted(m.grips):
		own = np.isin(lines.owner, [n for n in m.joints if rides(n, name)])
		but = own | np.isin(lines.owner, [n for n in m.joints if name in guards and rides(n, guards[name])])
		k = np.flatnonzero(own & (((np.array(interior.EYE, float) - lines.middle) * lines.normal).sum(1) > 0))
		size = np.linalg.norm(lines.normal[k], axis=1)
		pick = chance.choice(len(k), 16, p=size / size.sum())
		most, before = lines.seen(lines.middle[k[pick]] + lines.normal[k[pick]] / size[pick, None] * 0.05, but)
		if most < (GRIPPED if name.startswith(interior.AROUND) else MOST):
			found.append(f"{name}: at most {most:.0%} of it is seen, past {', '.join(before)}")
	for row in m.legends:
		at, right, up = (np.asarray(row[k], float) for k in ("at", "right", "up"))
		out = np.cross(right, up)
		for tongue, q in zip(("English", "Chinese"), ink(row, face)):
			points = at + row["height"] * (q[:, :1] * right + q[:, 1:] * up)
			over = [x for x in (lines.meets(p, out, 0.05, 10, ~fixed) for p in points) if x]
			empty = sum(lines.meets(p, -out, -0.3, 1.0) is None for p in points)
			most, before = lines.seen(points, ~fixed)
			said = f"{row['text'] or 'marks'} at {at.round().astype(int).tolist()}, {tongue}"
			if over:
				found.append(f"{said}: {len(over) / len(points):.0%} of it lies under something, by up to {max(x[0] for x in over):.1f} mm")
			if empty:
				found.append(f"{said}: {empty / len(points):.0%} of it stands on nothing")
			if most < MOST:
				found.append(f"{said}: at most {most:.0%} of it is seen, past {', '.join(before)}")
	return found + unlit(m, lines), len(m.grips), len(m.legends), len(m.lamps)


def main():
	hidden, controls, legends, lamps = buried()
	for line in hidden:
		print(line)
	print(f"{len(hidden)} faults in what is seen of {controls} controls, {lamps} lamps and {legends} pieces of lettering", flush=True)
	corner, owner = soup()
	exterior = np.array([bool(o[0]) for o in owner])
	grey, sheet, failed = np.zeros((len(corner), 3)), [], {}
	rides = np.array([not o[0] and o[1].split()[0] in ("seat_bucket", "seat_ejection", "seat_safety") for o in owner])
	still, stands = corner, [(lift, head) for lift in (0, -1, 1) for head in HEADS]
	for lift, head in stands:
		up = interior.lifted(lift)[[0, 2, 1]] / 1000
		corner = still + rides[:, None, None] * up
		eye = (interior.EYE + head)[[0, 2, 1]] / 1000 + up
		row = []
		for right_, down in ((0, 0), (90, 0), (180, 0), (270, 0), (0, 90)):      # a cube's faces but its top
			a, b = math.radians(right_), math.radians(down)
			way = np.array([-math.cos(a) * math.cos(b), -math.sin(b), math.sin(a) * math.cos(b)])
			right = np.array([math.sin(a), 0, math.cos(a)])
			up = np.array([-math.cos(a) * math.sin(b), math.cos(b), math.sin(a) * math.sin(b)])

			def project(p):
				d = p - eye
				deep = d @ way
				safe = np.where(np.abs(deep) < 1e-6, 1e-6, deep)
				return np.stack([SIZE / 2 + SIZE / 2 * (d @ right) / safe, SIZE / 2 - SIZE / 2 * (d @ up) / safe], 1), deep
			look.draw(corner, grey, project, eye, (SIZE, SIZE), clear=0.01)
			seen = look.draw.map
			t = corner[np.maximum(seen, 0)]
			n = -np.cross(t[..., 1, :] - t[..., 0, :], t[..., 2, :] - t[..., 0, :])
			behind = ((eye - t.mean(2)) * n).sum(-1) <= 0
			bad = (seen >= 0) & behind
			core = np.zeros_like(bad)      # a gap three pixels wide each way, 3.5 mm at arm's length: fewer are where faces meet
			core[1:-1, 1:-1] = bad[1:-1, 1:-1] & (sum(bad[1 + i : SIZE - 1 + i, 1 + j : SIZE - 1 + j].astype(int) for i in (-1, 0, 1) for j in (-1, 0, 1)) == 9)
			for i in seen[core]:
				failed.setdefault(" ".join(owner[i]), []).append((corner[i].mean(0), (lift, *head)))
			picture = np.full((SIZE, SIZE, 3), (196, 208, 222), np.uint8)
			picture[(seen >= 0) & exterior[np.maximum(seen, 0)]] = (120, 150, 120)
			picture[(seen >= 0) & ~exterior[np.maximum(seen, 0)]] = (70, 70, 74)
			picture[bad] = (230, 40, 200)
			row.append(picture)
		sheet.append(np.hstack(row))
	for name, them in sorted(failed.items(), key=lambda f: -len(f[1]))[:30]:
		at = np.array([p for p, _ in them])[:, [0, 2, 1]] * 1000
		print(f"{name}: {len(them)} pixels, {at.min(0).round().tolist()} to {at.max(0).round().tolist()}, from {sorted({h for _, h in them})[:3]}")
	print(f"{sum(map(len, failed.values()))} of {len(stands) * 5 * SIZE * SIZE} lines of sight reach the back of a face")
	if len(sys.argv) > 1:
		whole = Image.fromarray(np.vstack(sheet))
		whole.resize((whole.width // 2, whole.height // 2), Image.LANCZOS).save(sys.argv[1], quality=88)
	return bool(failed or hidden)


if __name__ == "__main__":
	sys.exit(main())
