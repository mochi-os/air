# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the detailed cockpit nobody in its seat can see, so that its build leaves them out: those no eye anywhere in
# the head's travel meets, with every control as it rests and at either end of its own travel, and the seat down and up. Glass hides nothing, and stays.
# So does what alone keeps the sun, in through the canopy, off a face that stays: the game hides the exterior's plain cockpit.
# It works in a process of its own (kept() runs it), since Blender's cannot be split.
#
# usage: python3 seated.py OUT.npz
import math
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import interior
import look
import parts as built

TRAVEL = ((-150, -75, 0, 40), (-160, -80, 0, 80, 160), (-70, 0, 75))      # aft, out and up from the eye, mm: past where the head goes
SIZE = 1100          # pixels across a cube's face: 1.1 mm at arm's length
CLEAR = ("glass", "combiner")
SUNS = 400           # directions the sun shines from, all round: 10 degrees apart
FLIP = np.array([[-1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])      # Blender's axes into aft, up, out


def turning(axis, angle):
	x, y, z = axis
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k


def posed(joints, which, lift=0):
	# {joint: (turn, shift)} in the working frame, millimetres, every control at rest or at the least or most of its travel, the
	# seat down (-1), in the middle or up (1); the lid open at most, never gone
	out = {}

	def of(name):
		if name not in joints:
			return np.eye(3), np.zeros(3)
		if name not in out:
			j = joints[name]
			by = lift * float(j["keys"][-1][1]) if name == "seat_bucket" else 0.0 if which is None or name == "canopy_gone" else (min, max)[which](float(b) for _, b in j["keys"])
			turn, shift = of(j["parent"])
			own = (np.eye(3), j["axis"] * by) if j["motion"] == "slide" else (turning(j["axis"], by), np.zeros(3))
			at = np.asarray(j["at"], float)
			out[name] = turn @ own[0], turn @ (at - own[0] @ at + own[1]) + shift
		return out[name]
	return of


def looked(given):
	places, solid, head = given
	eye, seen = (interior.EYE + head)[[0, 2, 1]] / 1000, np.zeros(len(places), bool)
	flat = np.zeros((int(solid.sum()), 3))
	for ahead, up in (((-1, 0, 0), (0, 1, 0)), ((1, 0, 0), (0, 1, 0)), ((0, 0, 1), (0, 1, 0)), ((0, 0, -1), (0, 1, 0)), ((0, -1, 0), (-1, 0, 0)), ((0, 1, 0), (-1, 0, 0))):
		ahead, up = np.array(ahead, float), np.array(up, float)
		right = np.cross(up, ahead)

		def project(p):
			d = p - eye
			deep = d @ ahead
			safe = np.where(np.abs(deep) < 1e-6, 1e-6, deep)
			return np.stack([SIZE / 2 * (1 + (d @ right) / safe), SIZE / 2 * (1 - (d @ up) / safe)], 1), deep
		look.draw(places[solid], flat, project, eye, (SIZE, SIZE), clear=0.005)
		hit = look.draw.map
		seen[np.flatnonzero(solid)[np.unique(hit[hit >= 0])]] = True
	return seen


def shading(given):
	# The faces left out that stand in the sun's way to one that stays. way: toward the sun, which gets in past the canopy's frame alone
	places, solid, seen, way = given
	size, wide, far = 1300, 3.4, 50.0      # pixels, and the metres and the distance they are seen across and from
	eye, side = np.array([4.4, 0.7, 0]) + far * way, np.cross(way, (1, 0, 0) if abs(way[0]) < 0.9 else (0, 1, 0))
	side /= np.linalg.norm(side)
	up = np.cross(side, way)

	def project(p):
		d = p - eye
		deep = -d @ way
		return np.stack([size / 2 + size * far / wide * (d @ side) / deep, size / 2 + size * far / wide * (d @ up) / deep], 1), deep
	first = []
	for some in (np.flatnonzero(solid), np.flatnonzero(solid & seen)):
		look.draw(places[some], np.zeros((len(some), 3)), project, eye, (size, size))
		hit = look.draw.map
		first.append(np.where(hit >= 0, some[hit], -1))
	half = np.array(built.rim("frame"))[:, [0, 2, 1]]
	edge = np.concatenate([half, half[::-1] * [1, 1, -1]])
	into = Image.new("1", (size, size))
	ImageDraw.Draw(into).polygon([tuple(q) for q in project(edge)[0].tolist()], fill=1)
	out = np.zeros(len(places), bool)
	out[first[0][np.array(into) & (first[0] != first[1]) & (first[1] >= 0)]] = True
	return out


def judged(parts, joints, tell=print, processes=4):
	# {node: whether each of its faces is kept}
	corner, node, face, clear = [], [], [], []
	for name, part in parts.items():
		v = np.array(part.vertices) @ FLIP.T + [interior.ORIGIN / 1000, 0, 0]
		for k, f in enumerate(part.faces):
			for i in range(1, len(f) - 1):
				corner.append(v[[f[0], f[i], f[i + 1]]])
				node.append(name)
				face.append(k)
				clear.append(part.finishes[k] in CLEAR)
	corner, node, face, clear = np.array(corner), np.array(node), np.array(face), np.array(clear)
	swap = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, 1.0, 0]])      # the working frame's aft, out, up into aft, up, out
	seen = clear.copy()
	jobs = []
	for which, lift in ((None, 0), (0, 0), (1, 0), (None, -1), (None, 1)):
		at, places, up = posed(joints, which, lift), corner.copy(), interior.lifted(lift)      # the eye rides the seat
		for name in parts:
			turn, shift = at(name)
			mine = node == name
			places[mine] = places[mine] @ (swap @ turn @ swap).T + swap @ shift / 1000
		jobs += [(places, ~clear, up + (a, o, u)) for a in TRAVEL[0] for o in TRAVEL[1] for u in TRAVEL[2]]
	with ProcessPoolExecutor(processes) as pool:
		for one in pool.map(looked, jobs):
			seen |= one
	tell(f"seated: {int((~seen).sum())} of {len(seen)} triangles seen from nowhere in the seat", flush=True)
	seen = beside(corner, seen)
	at, places = posed(joints, None), corner.copy()
	for name in parts:
		turn, shift = at(name)
		mine = node == name
		places[mine] = places[mine] @ (swap @ turn @ swap).T + swap @ shift / 1000
	up = 1 - (2 * np.arange(SUNS) + 1) / SUNS
	turn = np.arange(SUNS) * math.pi * (3 - math.sqrt(5))
	suns = np.stack([np.sqrt(1 - up**2) * np.cos(turn), up, np.sqrt(1 - up**2) * np.sin(turn)], 1)[up > 0]
	with ProcessPoolExecutor(processes) as pool:
		needed = np.any(list(pool.map(shading, [(places, ~clear, seen, way) for way in suns])), 0)
	tell(f"seated: {int(needed.sum())} more keep the sun off one of the rest", flush=True)
	seen |= needed
	tell(f"seated: {int((~seen).sum())} left out", flush=True)
	out = {}
	for name, part in parts.items():
		out[name] = np.zeros(len(part.faces), bool)
		np.logical_or.at(out[name], face[node == name], seen[node == name])
	return out


def kept(parts, target):
	# The same for the parts its build has just assembled, which come out alike every time
	subprocess.run(["python3", "-B", str(Path(__file__).resolve()), str(target)], check=True)
	found = np.load(target)
	if {n: len(p.faces) for n, p in parts.items()} != {n: len(found[n]) for n in found.files}:
		raise RuntimeError("seated: it judged other parts than these")
	return {n: found[n] for n in found.files}


def beside(places, seen):
	# The faces seen, and those that share an edge with one: a sliver or a rim can fall between two pixels from every place looked from
	_, corner = np.unique(np.round(places.reshape(-1, 3), 5), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	edge = np.sort(np.stack([corner, np.roll(corner, -1, 1)], -1), -1).reshape(-1, 2)
	key = edge[:, 0].astype(np.int64) * (int(corner.max()) + 1) + edge[:, 1]
	_, number = np.unique(key, return_inverse=True)
	touched = np.zeros(int(number.max()) + 1, bool)
	touched[number[np.repeat(seen, 3)]] = True
	return seen | touched[number].reshape(-1, 3).any(1)


def main():
	pit, _ = interior.given()
	m = interior.assemble()
	parts = {n: p for n, p in sorted(interior.whole(m, pit).items()) if p.faces}
	np.savez(sys.argv[1], **judged(parts, m.joints, processes=min(os.cpu_count(), 4)))


if __name__ == "__main__":
	main()
