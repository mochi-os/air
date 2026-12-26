# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays marks read in a photo onto the shape: where the ray through each pixel
# first meets one of the parts named (station, height, side).
#
# usage: python3 -B lay.py PHOTO x0 y0 SCALE PART[,PART] X,Y [X,Y ...]
#   X,Y in a crop whose corner is x0 y0 and whose pixels are SCALE to the photo's one
import glob, os, sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
import airframe  # noqa: E402
import camera as C  # noqa: E402
import overlay  # noqa: E402
from frame import Match, level  # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def triangles(pieces, names):
	out = []
	for name, (grid, closed) in pieces.items():
		if any(name.startswith(n) for n in names):
			g = np.concatenate([grid, grid[:, :1]], 1) if closed else grid
			a, b, c, d = (v.reshape(-1, 3) for v in (g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]))
			out += [np.stack([a, b, c], 1), np.stack([a, c, d], 1)]
	return np.concatenate(out)


def first(eye, ray, faces):
	# The nearest face a ray meets: the point, and how square the face stands to the ray
	a, u, v = faces[:, 0], faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]
	p = np.cross(ray, v)
	across = (u * p).sum(1)
	across = np.where(np.abs(across) < 1e-14, 1e-14, across)
	t = eye - a
	one = (t * p).sum(1) / across
	q = np.cross(t, u)
	two = (q * ray).sum(1) / across
	far = (q * v).sum(1) / across
	hit = (one >= -1e-7) & (two >= -1e-7) & (one + two <= 1 + 1e-7) & (far > 0)
	if not hit.any():
		return None, 0
	k = np.where(hit, far, np.inf).argmin()
	n = np.cross(u[k], v[k])
	return eye + far[k] * ray, abs(n @ ray) / np.linalg.norm(n)


def lay(match, photo, pixels, faces):
	size = Image.open(glob.glob(os.path.join(overlay.PHOTOS, photo + ".*"))[0]).size
	camera = match.cameras[photo]
	eye = level(C.eye(camera))
	out = []
	for p in pixels:
		ray = level(C.eye(camera) + C.ray(camera, p, (size[0] / 2, size[1] / 2))) - eye
		out.append(first(eye, ray / np.linalg.norm(ray), faces))
	return out


def main():
	photo, x0, y0, scale, names = sys.argv[1], *map(float, sys.argv[2:5]), sys.argv[5].split(",")
	pixels = [(x0 + float(a) / scale, y0 + float(b) / scale) for a, b in (v.split(",") for v in sys.argv[6:])]
	canard, tailplane = overlay.POSES.get(photo, ((0, 0), (0, 0)))
	faces = triangles(airframe.pieces(canard, tailplane, overlay.skin(False)), names)
	for word, (point, square) in zip(sys.argv[6:], lay(Match(), photo, pixels, faces)):
		print(f"{word:>12s}  " + ("misses" if point is None else "s %7.3f  h %+.3f  z %+.3f   square %.2f" % (*point, square)))


if __name__ == "__main__":
	main()
