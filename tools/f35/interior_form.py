# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Checks the form of each control in the detailed cockpit (interior.py), which interior_check.py's sight lines and clearances cannot see:
# soft: seen from where most of it shows, it has no square-cut corner and no coarse facet (corners), but for a share of its size
# whole: from the eye, over the head's travel, at rest and thrown, no control nor what stands by it shows the back of a face: an open underside, a foot short of
#   what carries it, a rim that crosses itself
# cut: every outline cut into faces is covered by them once: one that crosses itself has faces over its holes, or gaps, a fraction of an inch wide
# shows: from there each kind shows the parts its photos do (SHOWS), each over a share of what is seen of it
# wedge: the throttle has the two flat faces the photos show, meeting in a firm ridge, and its button faces as they show it
#
# usage: python3 -B interior_form.py [CONTROL ...] [--list]
import multiprocessing, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np

import interior
import kit
from interior_check import groups
from interior_look import poses

CORNER, SOFT, COVER = 0.02, 0.25, 1e-4        # inches a corner may stand out, and how long those over it may be together, for the size of the control; the share of an outline its faces may miss
EYES = ((0, 0, 0), (-6.0, 4.0, 0.5), (-6.0, -4.0, 0.5), (0.5, 4.0, -2.5), (0.5, -4.0, -2.5))        # inches aft, to port and up of the design eye
SIZE = 150        # pixels across a control


def corners(t):
	# The convex edges of some triangles: each one's length, and how far it stands out of the smooth curve through the faces beside it, inches:
	# half the narrower face's width by the tangent of half the turn. An edge rolled in steps or a fine curve stands out by hundredths at
	# most, a square-cut one or a coarse polygon's by its faces' size
	points, i = np.unique(np.round(t.reshape(-1, 3), 4), axis=0, return_inverse=True)
	i = i.reshape(-1, 3)
	i = i[(i[:, 0] != i[:, 1]) & (i[:, 1] != i[:, 2]) & (i[:, 2] != i[:, 0])]
	q = points[i]
	n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
	area = np.linalg.norm(n, axis=1)
	i, q, n = i[area > 1e-7], q[area > 1e-7], n[area > 1e-7] / area[area > 1e-7][:, None]
	a, b = np.concatenate([i[:, [k, (k + 1) % 3]] for k in range(3)]).T
	face = np.tile(np.arange(len(i)), 3)
	order = np.lexsort((face, np.maximum(a, b), np.minimum(a, b)))
	key = (np.minimum(a, b) * len(points) + np.maximum(a, b))[order]
	pair = np.flatnonzero((key[1:] == key[:-1]) & (np.append(key[2:], -1) != key[1:]) & (np.insert(key[:-2], 0, -1) != key[1:]))        # edges two faces share
	e = order[pair]
	one, two = face[e], face[order[pair + 1]]
	long = np.linalg.norm(points[a[e]] - points[b[e]], axis=1)
	turn = np.arccos(np.clip((n[one] * n[two]).sum(1), -1, 1))
	wide = 2 * np.minimum(*(np.linalg.norm(np.cross(q[k, 1] - q[k, 0], q[k, 2] - q[k, 0]), axis=1) / 2 for k in (one, two))) / long
	out = ((n[one] * (q[two].mean(1) - q[one].mean(1))).sum(1) < 0) & (turn > np.radians(4))
	return long[out], (wide / 2 * np.tan(np.minimum(turn, 3.0) / 2))[out], (points[a[e]] + points[b[e]])[out] / 2


def view(eye, middle, half):
	forward = middle - eye
	far = np.linalg.norm(forward)
	forward = forward / far
	right = np.cross([0.0, 0.0, 1.0], forward)
	right /= np.linalg.norm(right)
	up = np.cross(forward, right)
	scale = SIZE / 2 * far / half

	def project(p):
		d = np.asarray(p, float) - eye
		z = d @ forward
		with np.errstate(divide="ignore", invalid="ignore"):
			return np.stack([d @ right / z * scale + SIZE / 2, SIZE / 2 - d @ up / z * scale], -1), z
	return project


class Pit:
	# Every triangle of the cockpit where some drives put it, with its joint and finish
	def __init__(self, m, drives):
		stand = poses(m, drives)
		rows = [(n, k, t @ stand[n][:3, :3].T + stand[n][:3, 3]) for n, items in m.nodes.items() for t, k in items if len(t)]
		self.parent = {n: j["parent"] for n, j in m.joints.items()}
		self.t = np.concatenate([t for _, _, t in rows])
		self.node = np.repeat([n for n, _, _ in rows], [len(t) for _, _, t in rows])
		self.finish = np.repeat([k for _, k, _ in rows], [len(t) for _, _, t in rows])
		names = sorted(set(zip(self.node.tolist(), self.finish.tolist())))
		self.names, number = names, {n: i for i, n in enumerate(names)}
		self.kind = np.array([number[n] for n in zip(self.node.tolist(), self.finish.tolist())])
		self.normal = np.cross(self.t[:, 1] - self.t[:, 0], self.t[:, 2] - self.t[:, 0])

	def near(self, eye, middle, half):
		# What may be seen of a place from an eye, and which of it faces the eye
		way = middle - eye
		far = np.linalg.norm(way)
		way = way / far
		d = self.t - eye
		z = d @ way
		off = np.linalg.norm(d - z[..., None] * way, axis=2)
		k = np.flatnonzero((z.max(1) > 1) & (z.min(1) < far + half * 3) & ((off - z * half * 1.5 / far).min(1) < np.linalg.norm(self.t[:, 1] - self.t[:, 0], axis=1) + np.linalg.norm(self.t[:, 2] - self.t[:, 0], axis=1)))
		return k, (self.normal[k] * (eye - self.t[k, 0])).sum(1) > 0

	def open(self, eye, points, k):
		# Which places an eye sees past some triangles, by exact lines: a corner a hundredth of an inch under another part is hidden
		a, u, v = self.t[k, 0], self.t[k, 1] - self.t[k, 0], self.t[k, 2] - self.t[k, 0]
		s = eye - a
		q = np.cross(s, u)
		far = (v * q).sum(1)
		out = np.ones(len(points), bool)
		for i, d in enumerate(points - eye):
			p = np.cross(d, v)
			whole = (u * p).sum(1)
			with np.errstate(divide="ignore", invalid="ignore"):
				b, c, w = (s * p).sum(1) / whole, (q @ d) / whole, far / whole
			out[i] = not ((b >= 0) & (c >= 0) & (b + c <= 1) & (w > 0.01) & (w < 1 - 0.008 / np.linalg.norm(d))).any()
		return out

	def seen(self, eye, middle, half):
		# A picture of a place from an eye: which triangle is nearest at each pixel, or -1, and how far. Backs count too
		k, front = self.near(eye, middle, half)
		project = view(eye, middle, half)
		uv, deep = project(self.t[k].reshape(-1, 3))
		uv, deep = uv.reshape(-1, 3, 2), deep.reshape(-1, 3)
		on = (deep > 1).all(1) & (uv.max(1) > 0).all(1) & (uv.min(1) < SIZE).all(1)
		uv, deep, tag = uv[on], deep[on], (self.kind[k] * 2 + ~front)[on]
		near = np.full(SIZE * SIZE, np.iinfo(np.int64).max)        # the nearest sample's distance and what it lies on, as one number
		over = 1 / deep
		wide = np.ceil(np.linalg.norm(uv - np.roll(uv, 1, 1), axis=2).max(1) * 1.1)
		pack = lambda far, tag: ((far + 0.01 * (tag % 2)) * 1e4).astype(np.int64) * 4096 + tag        # a back lying on a front is not seen
		n = np.clip(wide, 1, 24).astype(int)
		for c in np.unique(n[wide <= 24]):        # small ones by samples closer than a pixel, many at once
			rows = np.flatnonzero((n == c) & (wide <= 24))
			i, j = np.meshgrid(np.arange(c), np.arange(c), indexing="ij")
			w = np.stack([(i + 1 / 3) / c, (j + 1 / 3) / c], -1)[i + j < c]
			w = np.concatenate([1 - w.sum(1, keepdims=True), w], 1)
			at = np.einsum("pk,tkc->tpc", w, uv[rows]).reshape(-1, 2)
			value = pack(1 / np.einsum("pk,tk->tp", w, over[rows]), tag[rows][:, None]).reshape(-1)
			inside = ((at >= 0) & (at < SIZE)).all(1)
			x, y = at[inside].astype(int).T
			np.minimum.at(near, y * SIZE + x, value[inside])
		for r in np.flatnonzero(wide > 24):        # large ones pixel by pixel, over what of them the picture holds
			(a, b, c), low, high = uv[r], np.maximum(np.floor(uv[r].min(0)), 0).astype(int), np.minimum(np.ceil(uv[r].max(0)), SIZE).astype(int)
			whole = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
			if abs(whole) < 1e-9:
				continue
			x, y = np.arange(low[0], high[0])[None] + 0.5, np.arange(low[1], high[1])[:, None] + 0.5
			two = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / whole
			three = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / whole
			one = 1 - two - three
			iy, ix = np.nonzero((one >= 0) & (two >= 0) & (three >= 0))
			if len(iy):
				w = np.stack([one[iy, ix], two[iy, ix], three[iy, ix]], 1)
				cell = (iy + low[1]) * SIZE + ix + low[0]
				near[cell] = np.minimum(near[cell], pack(1 / (w @ over[r]), tag[r]))
		best = np.where(near == np.iinfo(np.int64).max, np.inf, near // 4096 / 1e4).reshape(SIZE, SIZE)
		which = np.where(near == np.iinfo(np.int64).max, -1, near % 4096).reshape(SIZE, SIZE)
		return best, which, project


# The parts each kind of control shows the pilot, by finish, and the least share of what is seen of it, its fixed parts within reach counted
# ("fixed metal": those alone, a collar or a hinge's pin and lugs)
SWITCH = {"metal": 0.08, "fixed metal": 0.04, "red": 0.03}
SHOWS = {
	"gear_handle": {"black": 0.3, "white": 0.05, "lens": 0.08},
	"parking_brake": {"metal": 0.15, "rubber": 0.02}, "radio_backup": {"metal": 0.1, "red": 0.03, "fitting": 0.03}, "trim_rudder": {"metal": 0.08, "red": 0.03, "black": 0.03}, "flight_reset": {"metal": 0.08, "red": 0.03, "black": 0.03},
	**{n: SWITCH for n in ("battery", "power_package", "engine_start", "canopy_switch", "oxygen_flow", "lights_position", "ice_engine")},
	"lights_landing": {"metal": 0.3, "red": 0.03},
	"gear_extension_guard": {"red": 0.3, "metal": 0.2}, "recovery_automatic_guard": {"red": 0.3, "metal": 0.06}, "cipher_fill_guard": {"red": 0.3, "metal": 0.06},
	"canopy_latch": {"satin": 0.1, "pale": 0.05}, "canopy_crank": {"satin": 0.3, "metal": 0.1},
	"volume_weapon": {"pale": 0.2, "fitting": 0.1}, "volume_warning": {"pale": 0.2, "fitting": 0.1},
}

STRUCTURE = ("canopy_frame", "seat_bucket")        # no controls: too wide for a picture of 150 pixels, and interior_check.py casts its lines over them

PITS, SHARES = {}, []


def judged(job):
	# One control's findings, and its corners as the pilot sees them
	n, eye = job
	failed, listed = [], None
	for pose, pit in PITS.items():
		t = pit.t[pit.node == n]
		if not len(t) or np.abs(t[..., 2]).max() > interior.GONE / 2:        # one this variant lacks
			continue
		low, high = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
		middle, half = (low + high) / 2, max(np.linalg.norm(high - low) / 2, 0.3)
		own = [i for i, (a, _) in enumerate(pit.names) if a == n]
		about = own + [i for i, (a, _) in enumerate(pit.names) if a in ("fixed", pit.parent.get(n))]
		first, most = None, -1
		for off in EYES:
			best, which, project = pit.seen(eye + off, middle, half)
			count = np.isin(which, [i * 2 for i in own]).sum()
			if count > most:        # judged from where most of it shows
				first, most = (best, which, project, eye + off), count
			back = np.zeros_like(which, bool)
			for patch in groups((which >= 0) & (which % 2 == 1) & (best < np.linalg.norm(middle - eye - off) + half)):        # an outline shows a pixel of what lies behind it here and there; a hole shows a patch
				back[tuple(patch.T)] = True
			if back.any():
				failed.append(f"whole: {n} {pose}: {int(back.sum())} of {SIZE * SIZE} pixels show the back of " + ", ".join(sorted({" ".join(pit.names[i]) for i in np.unique(which[back] // 2)})) + f" from {off}")
				break
		if pose != "at rest":
			continue
		best, which, project, at_ = first
		on = np.isin(which, [i * 2 for i in own])
		front = (pit.normal[pit.node == n] * (at_ - t[:, 0])).sum(1) > 0
		long, stand, at = corners(t[front])
		bare = stand > CORNER
		bare[bare] = pit.open(at_, at[bare], pit.near(at_, middle, half)[0])
		share, worst = float(long[bare].sum() / (2 * half)), float(stand[bare].max()) if bare.any() else 0.0
		listed = share, n, int(on.sum()), round(worst, 3)
		if share > SOFT:
			failed.append(f"soft: {n}: corners standing out by up to {worst:.2f} in ({worst * 25.4:.1f} mm) run {share:.2f} times its size")
		box = np.zeros_like(on)
		ys, xs = np.nonzero(on)
		if len(ys):        # its own pixels, and its collar and pin beside them
			box[max(ys.min() - 8, 0):ys.max() + 9, max(xs.min() - 8, 0):xs.max() + 9] = True
		for finish, least in SHOWS.get(n, {}).items():
			kind = finish.removeprefix("fixed ")
			got = (box & np.isin(which, [i * 2 for i in about if pit.names[i][1] == kind and (kind == finish or i not in own)])).sum() / max(on.sum(), 1)
			SHARES.append((n, finish, round(float(got), 3), least))
			if got < least:
				failed.append(f"shows: {n}: {finish} over {got:.3f} of it, wanted {least}")
	return failed, listed


def covered(outline, faces):
	# How far the faces an outline was cut into fall short of its own area, or run over it, as a share of it
	q = np.asarray(outline, float)
	t, n = q[faces], np.roll(q, -1, 0)
	area = lambda a, b: a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
	whole = abs(area(q, n).sum())
	return float(np.abs(area(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])).sum() / whole - 1) if whole > 1e-6 else 0.0


def assembled():
	# The cockpit, and the outlines in it that their faces do not cover: each one's miss and where it was drawn
	cut, missed, count = kit.eared, [], [0]

	def eared(outline):
		faces = cut(outline)
		miss = covered(outline, faces)
		count[0] += 1
		if abs(miss) > COVER:
			frame = sys._getframe(1)
			while os.path.basename(frame.f_code.co_filename) == "kit.py":
				frame = frame.f_back
			missed.append((miss, f"{os.path.basename(frame.f_code.co_filename)}:{frame.f_lineno}"))
		return faces
	kit.eared = eared
	try:
		return interior.assemble(), missed, count[0]
	finally:
		kit.eared = cut


def wedge(m):
	# The throttle's measured faces and ridge on its built skin. A rounded shell, or a button facing ahead, fits the photos' outline and no other row sees it
	d, failed = interior.F["throttle"], []
	front = np.array(d["front"], float)
	t = np.concatenate([t for t, finish in m.nodes["throttle"] if finish == "grip"]) - front
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	area = np.linalg.norm(n, axis=1) / 2
	n, middle = n / np.maximum(area, 1e-12)[:, None] / 2, t.mean(1)
	ways, planes = [], []
	for name, least in (("button", 0.65), ("slope", 0.6)):        # square inches of each that must lie flat
		place, way = (np.array(v, float) for v in d[name])
		way /= np.linalg.norm(way)
		on = (n @ way > np.cos(np.radians(4))) & (np.abs((middle - place) @ way) < 0.02) & (np.linalg.norm(middle - place, axis=1) < 2.6)
		if area[on].sum() < least:
			failed.append(f"wedge: {area[on].sum():.2f} square inches of the throttle's {name} face lie flat, not {least}")
		ways.append(way)
		planes.append(way @ place)
	along = np.cross(*ways)
	along /= np.linalg.norm(along)
	for part in (0.3, 0.6, 0.9):        # inches down the ridge from its top
		p = np.array(d["slope"][0], float) + part * along * np.sign(along[0])
		p += np.linalg.lstsq(np.array(ways), np.array(planes) - np.array(ways) @ p, rcond=None)[0]        # onto both faces' planes
		short = np.linalg.norm(t.reshape(-1, 3) - p, axis=1).min()
		if short > 0.045:
			failed.append(f"wedge: the throttle's ridge stands {short:.2f} in off where its two faces meet, {part} in down it")
	press = np.array(m.joints["throttle_cage"]["axis"], float)
	lean = np.degrees(np.arccos(np.clip(press @ ways[0] / np.linalg.norm(press), -1, 1)))
	if lean > 3:
		failed.append(f"wedge: the throttle's button faces {lean:.0f} degrees off its face")
	return failed


def main():
	wanted = [a for a in sys.argv[1:] if not a.startswith("-")]
	m, missed, outlines = assembled()
	eye = np.array(interior.F["eye"]["at"], float)
	names = [n for n in m.nodes if n in m.joints and n not in STRUCTURE and (not wanted or n in wanted)]
	thrown = {j["drive"].removeprefix("cockpit."): float(max(j["keys"], key=lambda k: abs(k[1] - np.interp(j["how"].get("rest", 0), *np.array(j["keys"], float).T)))[0]) for n, j in m.joints.items() if j["drive"]}
	pits = {"at rest": Pit(m, {}), "thrown": Pit(m, thrown)}
	with multiprocessing.get_context("fork").Pool(4, initializer=PITS.update, initargs=(pits,)) as pool:
		rows = pool.map(judged, [(n, eye) for n in names], chunksize=2)
	failed, listed = [f for r, _ in rows for f in r], [l for _, l in rows if l]
	if "--list" in sys.argv:
		for share, n, seen, most in sorted(listed, reverse=True):
			print(f"{n}: corners {share:.2f}, up to {most} in, {seen} pixels seen")
	failed += [f"cut: the faces of the outline drawn at {at} cover {1 + miss:.4f} of it" for miss, at in missed]
	if not wanted or "throttle" in wanted:
		failed += wedge(m)
	missing = [n for n in SHOWS if n not in m.nodes]
	failed += [f"shows: no control {n}" for n in missing if not wanted]
	print("\n".join(failed))
	print(f"form: {len(listed)} controls, {outlines} outlines,", "held" if not failed else f"{len(failed)} findings")
	sys.exit(1 if failed or not listed or not outlines else 0)


if __name__ == "__main__":
	main()
