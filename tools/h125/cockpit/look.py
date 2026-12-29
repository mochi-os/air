# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the cockpit without Blender, through a photo's solved camera or from the pilot's eye: flat colours under one light,
# every joint at rest. For judging places and forms; numpy and Pillow only.
import numpy as np

from cockpit import kit
from cockpit import lining
from cockpit.place import EYE

FACE = kit.GLYPHS


def strokes(text):
	# A legend's lines about its middle in its letters' heights, as the engine lays them (legends.ts)
	glyphs = [FACE[c] for c in text.upper()]
	x = -(sum(g["advance"] for g in glyphs) - glyphs[-1]["advance"] + glyphs[-1]["width"]) / 2
	out = []
	for g in glyphs:
		out += [[(x + a, b - 0.5) for a, b in line] for line in g["strokes"]]
		x += g["advance"]
	return out


def triangles(m, skip=(), named=False):
	# Every face cut into triangles, millimetres, with its colour: (n, 3, 3), (n, 3); named, whose part each is as well
	where, paint, names = [], [], {"legend": 0}
	for node, part in m.parts.items():
		if node in skip:
			continue
		v = np.asarray(part.vertices, float)
		for face, finish, island in zip(part.faces, part.finishes, part.islands):
			if finish == "glass":
				continue
			c = (*lining.SEEN[finish], names.setdefault(str(island), len(names)))
			for k in range(1, len(face) - 1):
				where.append(v[[face[0], face[k], face[k + 1]]])
				paint.append(c)
	for s in m.legends:
		at, right, up, h = (np.asarray(s[k], float) if k != "height" else s[k] for k in ("at", "right", "up", "height"))
		normal = np.cross(right, up)
		for line in s.get("strokes") or strokes(s["text"]):
			p = at + np.asarray(line, float) @ np.stack([right, up]) * h + normal * 0.1
			for a, b in zip(p[:-1], p[1:]):
				side = np.cross(normal, b - a)
				side *= h * 0.065 / max(np.linalg.norm(side), 1e-9)
				where += [np.array([a - side, b - side, b + side]), np.array([a - side, b + side, a + side])]
				paint += [(236, 238, 236, 0)] * 2
	where, paint = split(np.array(where), np.array(paint, float))
	return (where, paint[:, :3], np.array(list(names))[paint[:, 3].astype(int)]) if named else (where, paint[:, :3])


def split(where, paint, longest=130.0):
	# Triangles with a side over `longest` halved across it until none has
	done, colours = [], []
	while len(where):
		sides = np.linalg.norm(np.roll(where, -1, 1) - where, axis=2)
		k = sides.argmax(1)
		large = sides.max(1) > longest
		done.append(where[~large])
		colours.append(paint[~large])
		t, k, c = where[large], k[large], paint[large]
		i = np.arange(len(t))
		a, b, o = t[i, k], t[i, (k + 1) % 3], t[i, (k + 2) % 3]
		middle = (a + b) / 2
		where, paint = np.concatenate([np.stack([a, middle, o], 1), np.stack([middle, b, o], 1)]), np.concatenate([c, c])
	return np.concatenate(done), np.concatenate(colours)


def pinhole(eye, yaw, pitch, wide, size):
	# A camera at the eye, looking forward turned `yaw` degrees to starboard and `pitch` up: places -> pixels, depth
	y, p = np.radians([yaw, pitch])
	ahead = np.array([-np.cos(p) * np.cos(y), np.cos(p) * np.sin(y), np.sin(p)])
	right = np.array([np.sin(y), np.cos(y), 0.0])
	up = np.cross(right, ahead)
	up *= np.sign(up[2])
	f = size[0] / 2 / np.tan(np.radians(wide) / 2)

	def see(q):
		d = q - np.asarray(eye, float)
		z = d @ ahead
		k = np.maximum(z, 1e-6)
		return np.stack([size[0] / 2 + f * (d @ right) / k, size[1] / 2 - f * (d @ up) / k], -1), z
	return see


def draw(where, paint, see, size, sun=(0.35, -0.25, 1.0), eye=None, back=(150, 180, 215), bare=False):
	# A depth-buffered picture; triangles crossing the near plane are left out
	wide, tall = size
	px, z = see(where.reshape(-1, 3))
	px, z = px.reshape(-1, 3, 2), z.reshape(-1, 3)
	normal = np.cross(where[:, 1] - where[:, 0], where[:, 2] - where[:, 0])
	normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
	good = (z > 40).all(1) & (px.max(1) >= 0).all(1) & (px[:, :, 0].min(1) < wide) & (px[:, :, 1].min(1) < tall)
	if eye is not None:      # single-sided, as the game draws them
		good &= ((np.asarray(eye, float) - where[:, 0]) * normal).sum(1) > 0
	px, z, normal, paint = px[good], z[good], normal[good], paint[good]
	light = np.asarray(sun, float) / np.linalg.norm(sun)
	shade = 0.42 + 0.20 * normal[:, 2] + 0.45 * np.clip(normal @ light, 0, 1)
	colour = np.clip(paint * shade[:, None] * 1.25, 0, 255)
	owner = nearest(px, z, wide, tall)
	out = np.broadcast_to(np.array(back, float), (wide * tall, 3)).copy()
	out[owner >= 0] = colour[owner[owner >= 0]]
	picture = out.reshape(tall, wide, 3).astype(np.uint8)
	return (picture, (owner < 0).reshape(tall, wide)) if bare else picture


def nearest(px, z, wide, tall):
	# The triangle nearest at each pixel, -1 for none
	depth, owner = np.full(wide * tall, np.inf), np.full(wide * tall, -1)
	low = np.clip(np.floor(px.min(1)), 0, [wide - 1, tall - 1]).astype(int)
	high = np.clip(np.ceil(px.max(1)), 0, [wide - 1, tall - 1]).astype(int)
	span = (high - low).max(1) + 1
	area = (px[:, 1, 0] - px[:, 0, 0]) * (px[:, 2, 1] - px[:, 0, 1]) - (px[:, 2, 0] - px[:, 0, 0]) * (px[:, 1, 1] - px[:, 0, 1])
	solid = np.abs(area) > 1e-9
	edge, sizes = 0, [2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096]
	for reach in sizes:
		own = np.nonzero(solid & (span > edge) & (span <= reach))[0]
		edge = reach
		batch = max(1, 1_500_000 // reach ** 2)
		gy, gx = np.mgrid[:reach, :reach]
		gx, gy = gx.ravel(), gy.ravel()
		for i in range(0, len(own), batch):
			t = own[i:i + batch]
			x, y = low[t, 0:1] + gx, low[t, 1:2] + gy
			a, b, c = px[t, 0], px[t, 1], px[t, 2]
			w1 = ((x - a[:, :1]) * (c[:, 1:] - a[:, 1:]) - (y - a[:, 1:]) * (c[:, :1] - a[:, :1])) / area[t, None]
			w2 = ((y - a[:, 1:]) * (b[:, :1] - a[:, :1]) - (x - a[:, :1]) * (b[:, 1:] - a[:, 1:])) / area[t, None]
			hit = (w1 >= 0) & (w2 >= 0) & (w1 + w2 <= 1) & (x < wide) & (y < tall)
			r, k = np.nonzero(hit)
			d = 1 / ((1 - w1[r, k] - w2[r, k]) / z[t[r], 0] + w1[r, k] / z[t[r], 1] + w2[r, k] / z[t[r], 2])
			at = y[r, k] * wide + x[r, k]
			order = np.lexsort((d, at))
			at, d, r = at[order], d[order], r[order]
			first = np.concatenate([[True], at[1:] != at[:-1]]) if len(at) else np.zeros(0, bool)
			at, d, r = at[first], d[first], r[first]
			near = d < depth[at]
			depth[at[near]], owner[at[near]] = d[near], t[r[near]]
	return owner


def owners(where, see, size):
	# The triangle each pixel's line meets first, whichever way it faces, by its place in `where`, -1 for none
	wide, tall = size
	px, z = see(where.reshape(-1, 3))
	px, z = px.reshape(-1, 3, 2), z.reshape(-1, 3)
	kept = np.nonzero((z > 40).all(1) & (px.max(1) >= 0).all(1) & (px[:, :, 0].min(1) < wide) & (px[:, :, 1].min(1) < tall))[0]
	own = nearest(px[kept], z[kept], wide, tall)
	return np.where(own >= 0, np.append(kept, -1)[own], -1)
