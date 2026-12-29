# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the detailed cockpit nobody in its seat can see, so that its build leaves them out, as the J-20's does
# (../../j20/seated.py): those no eye anywhere in the head's travel meets, with every control as it rests and at either end of
# its own travel, nor any from a dome over it, since the model viewer shows it from outside, through the backs of its walls.
# Glass hides nothing, and stays. So does what alone keeps the sun, in through the glass, off a face that
# stays: the game hides the exterior's plain cockpit. It works in processes of its own (kept() runs it), since Blender's
# cannot be split.
#
# usage: python3 cockpit/seated.py OUT.npz
import math
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
from cockpit import build  # noqa: E402
from cockpit import look  # noqa: E402
from cockpit import shell  # noqa: E402

TRAVEL = ((-150, -75, 0, 40), (-160, -80, 0, 80, 160), (-70, 0, 75))      # aft, out and up from the eye, mm: past where the head goes
SIZE = 1100          # pixels across a cube's face: 1.1 mm at arm's length
SIDES = ((0, 0), (90, 0), (180, 0), (270, 0), (0, 90), (0, -90))      # the cube's, by yaw and pitch
DOME = [(yaw, -pitch) for pitch in (0, 20, 40, 60) for yaw in range(0, 360, 30)] + [(0, -89)]      # the ways an eye outside looks, from
OUT, ACROSS, FINE = 3200.0, 50, 1600      # so many millimetres off the cockpit's middle, degrees wide, in pixels of 2 mm
CLEAR = ("glass", "clear")
SUNS, WIDE = 400, 3400.0      # directions the sun shines from, all round: 10 degrees apart; and the millimetres seen from each


def turning(axis, angle):
	x, y, z = axis
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k


def posed(joints, which):
	# How a node stands, (turn, shift), with every control as it is built (None) or at the least (0) or the most (1) of its travel
	out = {}

	def of(name):
		if name not in joints:
			return np.eye(3), np.zeros(3)
		if name not in out:
			j = joints[name]
			turn, shift = of(j["parent"])
			own = np.eye(3), np.zeros(3)
			if "keys" in j and which is not None:
				by = (min, max)[which](float(b) for _, b in j["keys"])
				own = (np.eye(3), j["axis"] * by) if j["motion"] == "slide" else (turning(j["axis"], by), np.zeros(3))
			at = np.asarray(j["at"], float)
			out[name] = turn @ own[0], turn @ (at - own[0] @ at + own[1]) + shift
		return out[name]
	return of


def looked(given):
	# The triangles an eye at one place sees, whichever way it turns
	places, eye = given
	seen = np.zeros(len(places) + 1, bool)
	for yaw, pitch in SIDES:
		seen[look.nearest(places, look.pinhole(eye, yaw, pitch, 90, (SIZE, SIZE)), (SIZE, SIZE), eye, 5.0)] = True
	return seen[:-1]


def outside(given):
	# The triangles seen from outside, looking one way at the cockpit's middle
	places, (yaw, pitch) = given
	y, p = math.radians(yaw), math.radians(pitch)
	ends = places.reshape(-1, 3)
	eye = (ends.min(0) + ends.max(0)) / 2 - OUT * np.array([-math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)])
	seen = np.zeros(len(places) + 1, bool)
	seen[look.nearest(places, look.pinhole(eye, yaw, pitch, ACROSS, (FINE, FINE)), (FINE, FINE), eye, 5.0)] = True
	return seen[:-1]


def shading(given):
	# The triangles left out that stand in the sun's way to one that stays. way: toward the sun, which gets in past the glass's foot alone
	places, seen, way = given
	middle = np.array([4150.0, 0, 900])
	side = np.cross(way, (1, 0, 0) if abs(way[0]) < 0.9 else (0, 1, 0))
	side /= np.linalg.norm(side)
	up, size = np.cross(side, way), 1300

	def see(p):
		d = p - middle
		return np.stack([size / 2 + size / WIDE * (d @ side), size / 2 - size / WIDE * (d @ up)], -1), 50000.0 - d @ way
	first = [np.where(hit >= 0, some[hit], -1) for some in (np.arange(len(places)), np.flatnonzero(seen)) for hit in [look.nearest(places[some], see, (size, size))]]
	s = np.linspace(shell.SILL[0, 0], shell.SILL[-1, 0], 60)
	rim = np.stack([s, shell.half(s, shell.sill(s), 0), shell.sill(s)], -1)
	into = Image.new("1", (size, size))
	ImageDraw.Draw(into).polygon([tuple(q) for q in see(np.concatenate([rim, rim[::-1] * [1, -1, 1]]))[0].tolist()], fill=1)
	out = np.zeros(len(places), bool)
	out[first[0][np.array(into).ravel() & (first[0] != first[1]) & (first[1] >= 0)]] = True
	return out


def beside(places, seen):
	# The faces seen, and those that share an edge with one: a sliver or a rim can fall between two pixels from every place looked from
	_, corner = np.unique(np.round(places.reshape(-1, 3), 2), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	edge = np.sort(np.stack([corner, np.roll(corner, -1, 1)], -1), -1).reshape(-1, 2)
	_, number = np.unique(edge[:, 0].astype(np.int64) * (int(corner.max()) + 1) + edge[:, 1], return_inverse=True)
	touched = np.zeros(int(number.max()) + 1, bool)
	touched[number[np.repeat(seen, 3)]] = True
	return seen | touched[number].reshape(-1, 3).any(1)


def judged(m, processes=4, few=False):
	# {node: whether each of its faces is kept}
	names, corner, node, face, clear = sorted(n for n, p in m.parts.items() if p.faces), [], [], [], []
	for i, name in enumerate(names):
		part = m.parts[name]
		v = np.asarray(part.vertices, float)
		for k, f in enumerate(part.faces):
			corner += [v[[f[0], f[j], f[j + 1]]] for j in range(1, len(f) - 1)]
			node += [i] * (len(f) - 2)
			face += [k] * (len(f) - 2)
			clear += [part.finishes[k] in CLEAR] * (len(f) - 2)
	corner, node, face, clear = np.array(corner), np.array(node), np.array(face), np.array(clear)
	solid = np.flatnonzero(~clear)

	def stood(which):      # the solid ones, the long ones in pieces, and which each piece is of
		at, places = posed(m.joints, which), corner.copy()
		for i, name in enumerate(names):
			turn, shift = at(name)
			places[node == i] = places[node == i] @ turn.T + shift
		pieces, of = look.split(places[solid], np.repeat(solid[:, None], 3, 1).astype(float))
		return pieces, of[:, 0].round().astype(int)
	poses, seen, jobs = [stood(which) for which in (None, 0, 1)], clear.copy(), []
	for k in range(3):      # every place with the controls as built, every other one with them at their ends
		heads = [(a, o, u) for a in TRAVEL[0] for o in TRAVEL[1] for u in TRAVEL[2]]
		jobs += [(k, shell.EYE + head) for head in (heads[k::9] if few else heads if k == 0 else heads[k - 1 :: 2])]
	with ProcessPoolExecutor(processes) as pool:
		for (k, _), one in zip(jobs, pool.map(looked, [(poses[k][0], eye) for k, eye in jobs])):
			seen[poses[k][1][one]] = True
	print(f"seated: {int((~seen).sum())} of {len(seen)} triangles seen from nowhere in the seat", flush=True)
	with ProcessPoolExecutor(processes) as pool:
		for one in pool.map(outside, [(poses[0][0], way) for way in DOME]):
			seen[poses[0][1][one]] = True
	print(f"seated: {int((~seen).sum())} of them from nowhere outside either", flush=True)
	seen = beside(corner, seen)
	up = 1 - (2 * np.arange(SUNS) + 1) / SUNS
	turn = np.arange(SUNS) * math.pi * (3 - math.sqrt(5))
	suns = np.stack([np.sqrt(1 - up**2) * np.cos(turn), np.sqrt(1 - up**2) * np.sin(turn), up], 1)[up > 0]
	with ProcessPoolExecutor(processes) as pool:
		needed = np.any(list(pool.map(shading, [(corner[solid], seen[solid], way) for way in (suns[::9] if few else suns)])), 0)
	print(f"seated: {int(needed.sum())} more keep the sun off one of the rest", flush=True)
	seen[solid[needed]] = True
	print(f"seated: {int((~seen).sum())} left out", flush=True)
	out = {}
	for i, name in enumerate(names):
		out[name] = np.zeros(len(m.parts[name].faces), bool)
		np.logical_or.at(out[name], face[node == i], seen[node == i])
	return out


def kept(m, target):
	# The same for the model its build has just assembled, which comes out alike every time
	subprocess.run(["python3", "-B", str(Path(__file__).resolve()), str(target)], check=True)
	found = np.load(target)
	if {n: len(p.faces) for n, p in m.parts.items() if p.faces} != {n: len(found[n]) for n in found.files}:
		raise RuntimeError("seated: it judged other parts than these")
	return {n: found[n] for n in found.files}


if __name__ == "__main__":
	np.savez(sys.argv[1], **judged(build.model(), min(os.cpu_count(), 4), "--few" in sys.argv))
