# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Whether any moving part passes through another as it swings: each posed over its travel in the built model, and how deep its faces
# cross those of the parts it neither carries nor rides, past what crosses at rest.
#
# usage: python3 -I swing.py MODEL.glb POINTS.json     exits 1 where one crosses deeper than its row allows
import json, struct, sys
from pathlib import Path

import numpy as np

INCH, DEGREE = 0.0254, np.pi / 180
# the part, what it is swept against, its poses in degrees, and the inches it may cross by: a surface's rounded nose lies in its hinge's gap
CASES = [
	*((f"door_{s}", ("airframe", "cockpit", f"strap_cover_{s}"), [{f"door.{s}": a, f"handle.{s}": 45} for a in (1, 2, 5, 10, 20, 40, 60, 80)], 0.2) for s in ("right", "left")),
	*((f"door_{s}_handle", ("airframe",), [{f"handle.{s}": a} for a in (15, 30, 45)], 0.1) for s in ("right", "left")),
	("door_baggage", ("airframe", "cockpit", "strap_cover_left", "flap_left"), [{"door.baggage": a} for a in (1, 2, 5, 10, 30, 60, 80, 100)], 0.1),
	("elevator", ("airframe",), [{"elevator": a} for a in (-25, -12, 8, 15)], 0.3),
	("elevator", ("rudder",), [{"elevator": a, "rudder": r} for a in (-25, 0, 15) for r in (-20, 20)], 0.1),
	("rudder", ("airframe",), [{"rudder": a} for a in (-20, -10, 10, 20)], 0.4),
	*((f"flap_{s}", ("airframe", f"aileron_{s}"), [{f"trailing.{s}": a, f"aileron.{s}": b} for a in (8, 16, 35.5) for b in (-12.5, 12.5)], 0.1) for s in ("right", "left")),
	*((f"aileron_{s}", ("airframe",), [{f"aileron.{s}": a} for a in (-12.5, 12.5)], 0.1) for s in ("right", "left")),
]


class Model:
	def __init__(self, path, points):
		raw = Path(path).read_bytes()
		n = struct.unpack("<I", raw[12:16])[0]
		g, body = json.loads(raw[20:20 + n]), raw[28 + n:]
		self.joints, self.nodes = json.loads(Path(points).read_text())["joints"], g["nodes"]
		self.names = [x["name"] for x in self.nodes]
		self.parent = {c: i for i, x in enumerate(self.nodes) for c in x.get("children", [])}

		def read(k):
			a = g["accessors"][k]
			v, kind = g["bufferViews"][a["bufferView"]], {5126: np.float32, 5123: np.uint16, 5125: np.uint32}[a["componentType"]]
			wide = {"SCALAR": 1, "VEC3": 3}[a["type"]]
			step = v.get("byteStride", 0) or np.dtype(kind).itemsize * wide
			return np.ndarray((a["count"], wide), kind, body, v.get("byteOffset", 0) + a.get("byteOffset", 0), (step, np.dtype(kind).itemsize)).copy()
		self.faces = {}
		for x in self.nodes:
			if "mesh" in x:
				self.faces[x["name"]] = np.concatenate([read(p["attributes"]["POSITION"]).astype(float)[read(p["indices"]).reshape(-1, 3).astype(int)] for p in g["meshes"][x["mesh"]]["primitives"]])

	def placed(self, name, pose):
		"""A part's faces with its joints turned, in the model's metres."""
		i, turned, off = self.names.index(name), np.eye(3), np.zeros(3)
		while i is not None:
			j = self.joints.get(self.names[i])
			r = np.eye(3)
			if j and j["motion"] == "rotate":
				a, angle = np.array(j["axis"], float), np.interp(pose.get(j["drive"], 0) * DEGREE, *np.array(j["keys"], float).T)
				a /= np.linalg.norm(a)
				k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
				r = np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k
			turned, off = r @ turned, r @ off + np.array(self.nodes[i].get("translation", (0, 0, 0)))
			i = self.parent.get(i)
		return self.faces[name] @ turned.T + off


def crossing(one, two):
	"""The pairs of triangles that cross: which of each, how deep (the least that either stands past the other's plane, or the length they cross along if that is less), and where."""
	none = np.zeros(0, int), np.zeros(0, int), np.zeros(0), np.zeros((0, 3))
	(low, high), (under, over) = ((t.min(axis=1), t.max(axis=1)) for t in (one, two))
	if not len(one) or not len(two):
		return none
	mine = np.flatnonzero(((low <= over.max(0)) & (high >= under.min(0))).all(axis=1))
	other = np.flatnonzero(((under <= high.max(0)) & (over >= low.min(0))).all(axis=1))
	if not len(mine) or not len(other):
		return none
	mine, other = mine[np.argsort(low[mine, 0])], other[np.argsort(under[other, 0])]
	i, j = [], []
	for c in np.array_split(mine, max(len(mine) // 200, 1)):
		k = other[:np.searchsorted(under[other, 0], high[c, 0].max(), "right")]
		k = k[over[k, 0] >= low[c, 0].min()]
		near = np.ones((len(c), len(k)), bool)
		for q in range(3):
			near &= (low[c, q][:, None] <= over[k, q]) & (high[c, q][:, None] >= under[k, q])
		a, b = np.nonzero(near)
		i.append(c[a])
		j.append(k[b])
	i, j = np.concatenate(i), np.concatenate(j)
	p, q = one[i], two[j]

	def plane(t):
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		return n / np.maximum(np.linalg.norm(n, axis=1), 1e-15)[:, None]
	n, m = plane(p), plane(q)
	past, beyond = np.einsum("ijk,ik->ij", q - p[:, :1], n), np.einsum("ijk,ik->ij", p - q[:, :1], m)
	line = np.cross(n, m)
	size = np.linalg.norm(line, axis=1)
	ok = (past.max(1) > 1e-6) & (past.min(1) < -1e-6) & (beyond.max(1) > 1e-6) & (beyond.min(1) < -1e-6) & (size > 1e-4)
	i, j, p, q, past, beyond, line = i[ok], j[ok], p[ok], q[ok], past[ok], beyond[ok], line[ok] / size[ok][:, None]

	def span(t, d):
		near, far = np.full(len(t), np.inf), np.full(len(t), -np.inf)
		for a, b in ((0, 1), (1, 2), (2, 0)):
			cut = d[:, a] * d[:, b] < 0
			at = np.where(cut, d[:, a] / np.where(cut, d[:, a] - d[:, b], 1), 0)
			s = np.einsum("ij,ij->i", t[:, a] + at[:, None] * (t[:, b] - t[:, a]), line)
			near, far = np.where(cut, np.minimum(near, s), near), np.where(cut, np.maximum(far, s), far)
		return near, far
	(a, b), (c, d) = span(p, beyond), span(q, past)
	long = np.minimum(b, d) - np.maximum(a, c)
	ok = long > 1e-6
	deep = np.minimum.reduce([past.max(1), -past.min(1), beyond.max(1), -beyond.min(1), long])
	return i[ok], j[ok], deep[ok], p[ok].mean(axis=1)


def swept(model, part, against, poses):
	"""The deepest it crosses one of these parts by at any pose, in inches, by what it crosses nothing of at rest; the pose, and where, [FS, WL, BL]."""
	worst = (0.0, None, None, None)
	for other in against:
		if other not in model.faces:
			continue
		still = np.unique(crossing(model.placed(part, {}), model.placed(other, {}))[0])
		for pose in poses:
			i, _, deep, at = crossing(model.placed(part, pose), model.placed(other, pose))
			new = ~np.isin(i, still)
			if new.any():
				k = np.flatnonzero(new)[np.argmax(deep[new])]
				if deep[k] / INCH > worst[0]:
					worst = float(deep[k] / INCH), other, pose, [round(float(v), 1) for v in (145 - at[k][0] / INCH, 90 + at[k][1] / INCH, at[k][2] / INCH)]
	return worst


def main():
	model, bad = Model(*sys.argv[1:3]), 0
	for part, against, poses, most in CASES:
		if part not in model.faces:
			raise SystemExit(f"no {part} in the model")
		deep, other, pose, at = swept(model, part, against, poses)
		bad += deep > most
		print("FAIL" if deep > most else "ok  ", part, f"{deep:.2f} in ({deep * 25.4:.1f} mm)", f"through {other} at {pose}, FS WL BL {at}" if other else "", flush=True)
	return bool(bad)


if __name__ == "__main__":
	sys.exit(main())
