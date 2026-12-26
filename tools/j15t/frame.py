# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-15T's measuring frame, and the solved cameras read in it. A point is
# (station aft of the radome's tip, height over the reference line, side to
# starboard), metres. The reference line is level with the wing's plane at the
# fold and passes through the tip of the tail's sting.
import json, math, os

import numpy as np
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "verify"))
import camera as C

LENGTH = 21.9                 # radome's tip to the sting's, the solve's one given size
TILT = math.radians(1.4)      # the wing's plane at the fold against the line from tip to tip
PHOTOS = os.path.join(HERE, "photos.json")


def level(p):
	# From the solve's frame (x forward, y up, z starboard, the nose at the origin)
	p = np.asarray(p, float)
	x, y, z = p[..., 0], p[..., 1], p[..., 2]
	c, s = math.cos(TILT), math.sin(TILT)
	return np.stack([-(x * c + y * s), y * c - x * s - LENGTH * s, z], -1)


def solve(p):
	# Back to the solve's frame
	p = np.asarray(p, float)
	c, s = math.cos(TILT), math.sin(TILT)
	a, b = -p[..., 0], p[..., 1] + LENGTH * s
	return np.stack([a * c - b * s, a * s + b * c, p[..., 2]], -1)


class Match:
	def __init__(self, path=PHOTOS):
		data = json.load(open(path))
		self.cameras = {k: np.array(v["camera"]) for k, v in data["photos"].items()}
		self.points = {k: level(v) for k, v in data["points"].items()}
		self.spread = data["spread"]

	def project(self, photo, points, size):
		uv, depth = C.project(self.cameras[photo], solve(points), (size[0] / 2, size[1] / 2))
		return uv, depth

	def cast(self, photo, pixels, size, plane, value):
		# Pixels cast onto a plane of the measuring frame: "side", "height" or "station" at a value
		axis = {"station": 0, "height": 1, "side": 2}[plane]
		camera, centre = self.cameras[photo], (size[0] / 2, size[1] / 2)
		eye = level(C.eye(camera))
		out = []
		for pixel in np.asarray(pixels, float):
			d = level(C.eye(camera) + C.ray(camera, pixel, centre)) - eye
			out.append(eye + d * (value - eye[axis]) / d[axis])
		return np.array(out)

	def bearing(self, photo):
		# Where the camera stands, from the jet's middle: (degrees round from ahead, + starboard; degrees up)
		e = level(C.eye(self.cameras[photo])) - np.array([11.0, 0, 0])
		return math.degrees(math.atan2(e[2], -e[0])), math.degrees(math.atan2(e[1], math.hypot(e[0], e[2])))
