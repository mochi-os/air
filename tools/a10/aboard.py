# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Whether what the glass shows from outside is whole: from all round and above, with the canopy shut and open, every
# opaque face a line of sight through the glass meets must face it. One seen from behind is not drawn by the game, and
# leaves a hole. No build needed.
#
# usage: python3 -B aboard.py [PICTURE_FOLDER]
# Exits 1 where any piece shows its back over more than LEAST pixels of a view, 800 wide over the cockpit's 9 feet, that
# have only backs round them: along a solid's outline a pixel's one sample can fall on the face just turned away.
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import numpy as np

import cabin
import crew
import exterior
import look
import rig

CLEAR = {"glass", "windscreen", "combiner"}
LEAST = 3
MIDDLE, AWAY, WIDE = np.array([249.0, 132.0, 0.0]), 420.0, 800
NEAR = 75 * 0.0254  # m from there: the backs that count; what stands further off still hides them
VIEWS = [(a, e) for e in (-4, 12, 30, 55) for a in range(0, 360, 30) if (a, e) != (180, -4)] + [(0, 80), (180, 80), (90, 80)]      # but from dead astern and low, inside the fuselage


def parts():
	m = exterior.Model()
	exterior.body(m), cabin.aboard(m), crew.aboard(m)
	return m


def gathered(m, drives):
	rested, joints = rig.rest(m.parts, m.joints)
	corner, names, clear = [], [], []
	for node, v in rig.posed(rested, joints, drives).items():
		part, v = m.parts[node], np.asarray(v, float)
		for f, finish, island in zip(part.faces, part.finishes, part.islands):
			for i in range(1, len(f) - 1):
				corner.append(v[[f[0], f[i], f[i + 1]]])
				names.append(f"{node}/{island}")
				clear.append(finish in CLEAR)
	corner = look.frame(np.array(corner)[..., [0, 2, 1]].reshape(-1, 3)).reshape(-1, 3, 3)
	return corner, np.array(names), np.array(clear)


def seen(corner, azimuth, elevation):
	"""The nearest face at each pixel of a view."""
	a, e, target = np.radians(azimuth), np.radians(elevation), look.frame(MIDDLE)
	eye = target + AWAY * 0.0254 * np.array([np.cos(a) * np.cos(e), np.sin(e), np.sin(a) * np.cos(e)])
	way = (target - eye) / np.linalg.norm(target - eye)
	right = np.cross(way, [0, 1, 0])
	right /= np.linalg.norm(right)
	up = np.cross(right, way)
	size, focal = (WIDE, WIDE * 5 // 8), WIDE * AWAY / 108

	def project(p):
		d = p - eye
		deep = d @ way
		return np.stack([size[0] / 2 + focal * (d @ right) / deep, size[1] / 2 - focal * (d @ up) / deep], 1), deep
	which, near = look.draw(corner, np.full((len(corner), 3), 200.0), project, eye, size, faces=True)
	return which, near, eye


def main():
	folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
	m, bad = parts(), {}
	for pose, drives in (("shut", {}), ("open", {"canopy": 1.0})):
		corner, names, clear = gathered(m, drives)
		solid = np.nonzero(~clear)[0]
		normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
		for azimuth, elevation in VIEWS:
			which, near, eye = seen(corner[solid], azimuth, elevation)
			hit = which >= 0
			face = solid[which[hit]]
			back = ((eye - corner[face].mean(1)) * normal[face]).sum(1) <= 0
			back &= np.linalg.norm(corner[face] - look.frame(MIDDLE), axis=2).min(1) < NEAR
			wide = np.zeros(which.shape, bool)
			wide[hit] = back
			full = np.pad(wide, 1)
			inner = np.logical_and.reduce([np.roll(full, (y, x), (0, 1)) for y in (-1, 0, 1) for x in (-1, 0, 1)])[1:-1, 1:-1]
			back = inner[hit]
			who, count = np.unique(names[face[back]], return_counts=True)
			for n, k in zip(who, count):
				if k > LEAST:
					bad.setdefault(n, []).append((int(k), pose, azimuth, elevation))
			if folder and back.any():
				from PIL import Image
				light = np.abs(normal[face] @ [0.3, 0.8, 0.5]) / np.maximum(np.linalg.norm(normal[face], axis=1), 1e-12)
				picture = np.full((*which.shape, 3), 210.0)
				picture[hit] = np.where(back[:, None], (230, 0, 230), (60 + 130 * light)[:, None])
				folder.mkdir(parents=True, exist_ok=True)
				Image.fromarray(picture.astype(np.uint8)).save(folder / f"{pose}-{azimuth}-{elevation}.png")
	for n, rows in sorted(bad.items(), key=lambda kv: -max(kv[1])[0]):
		k, pose, azimuth, elevation = max(rows)
		print(f"{n}: its back shows in {len(rows)} views, most {k} pixels, canopy {pose}, from {azimuth}, {elevation}")
	print("WHOLE" if not bad else f"NOT WHOLE: {len(bad)} pieces")
	return bool(bad)


if __name__ == "__main__":
	sys.exit(main())
