# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the parts shaded, without Blender: through a solved photo's camera with
# the photo beside it, or from a place given round the jet. Seconds a picture,
# for looking at a shape while it is made; render.py has the lit one.
#
# usage: python3 -B look.py OUT.jpg PHOTO|AZIMUTH,ELEVATION,DISTANCE,s,h,z[,LENS] [x0 y0 x1 y1]
#            [--nodes a,b] [--without a,b] [--pose ground|hanging|drive=value,...] [--width W] [--blend] [--paint] [--fresh]
#   the box is in the photo's pixels; --paint lays every finish on as the build paints it, as fine as the picture
import hashlib
import json, math, os, pickle, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
from PIL import Image

sys.path.append(os.path.join(HERE, "..", "verify"))
sys.dont_write_bytecode = True
import camera, parts, thin  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
KEPT = os.path.join(HERE, "references", "parts.pickle")
SOLVED = json.load(open(os.path.join(HERE, "photos.json")))
SOLVED["cameras"].update(SOLVED["close"])
FILES = {e["id"]: e["file"] for e in json.load(open(os.path.join(HERE, "references.json")))["references"] if e.get("file")}
COLOURS = {"store": (176, 184, 182), "black": (34, 34, 36), "white": (226, 226, 222), "bare": (170, 166, 158), "window": (120, 132, 130), 
	"skin": (150, 156, 160), "edge": (176, 180, 180), "radome": (138, 144, 148), "aerial": (184, 186, 180), "glass": (84, 80, 70), "frame": (124, 130, 134), "sensor": (196, 172, 132), "housing": (132, 122, 112), "slat": (110, 104, 98),
	"petal": (82, 80, 80), "seal": (120, 112, 104), "petal_inner": (150, 146, 138), "burner": (60, 54, 50), "duct": (38, 39, 42), "well": (214, 214, 208), "leg": (200, 202, 202), "tyre": (36, 36, 38), "wheel": (170, 174, 176),
	"chrome": (196, 196, 200), "lens": (196, 206, 214), "red": (190, 60, 50), "yellow": (206, 176, 60), "strip": (190, 200, 150), "dark": (26, 26, 28), "metal": (128, 120, 112), "lamp_red": (176, 36, 30), "lamp_green": (40, 150, 70), "lamp_white": (222, 222, 210), "green": (52, 110, 84), "orange": (222, 140, 40), "blue": (60, 176, 206), "glass_amber": (150, 110, 50), "glass_red": (120, 50, 56),
}


# How the jet stands in the photos: on its wheels, or climbing away with them hanging
STANCES = {
	"ground": "gear.nose=1,gear.main=1,gear.doors=1,oleo.nose=0.18,oleo.left=0.218,oleo.right=0.218",
	"hanging": "gear.nose=1,gear.main=1,gear.doors=1",
}


def shown(finish):
	# A finish of the facts as the screen shows it, a little lifted so that a black part's form can be read
	wear = parts.FACTS["paint"]["finishes"]["value"].get(finish)
	return tuple(int(255 * (0.03 + c) ** (1 / 2.2)) for c in wear[0]) if wear else (255, 0, 255)


def read(keys, value):
	if value <= keys[0][0]:
		return keys[0][1]
	for (a, p), (b, q) in zip(keys, keys[1:]):
		if value <= b:
			return p + (q - p) * (value - a) / (b - a)
	return keys[-1][1]


def places(rig, pose):
	# Each joint's turn and shift from rest, all it rides on included: (3x3, offset), facts' frame
	out = {None: (np.eye(3), np.zeros(3))}

	def of(name):
		if name in out:
			return out[name]
		joint = rig[name]
		turn, shift = of(joint.parent)
		value = pose.get(joint.entry.get("drive")) if joint.entry else None
		if value is not None and joint.entry["motion"] in ("rotate", "slide"):
			x, y, z = joint.entry["axis"]
			axis, amount = np.array([-x, y, z]), read(joint.entry["keys"], value)
			if joint.entry["motion"] == "slide":
				shift = shift + turn @ (axis * amount)
			else:   # the frame is left-handed beside the engine's, so the turn runs the other way
				k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
				own = np.eye(3) + math.sin(-amount) * k + (1 - math.cos(amount)) * k @ k
				shift, turn = shift + turn @ (joint.origin - own @ joint.origin), turn @ own
		out[name] = (turn, shift)
		return out[name]

	return of


def folded(v, faces):
	# Which faces a fan from their first corner folds over, their outlines being hollow, by the triangles that come before each: thin.cut parts those as the build does
	before = np.cumsum([0] + [len(f) - 2 for f in faces])
	sides, out = np.array([len(f) for f in faces]), set()
	for n in np.unique(sides[sides > 3]):
		at = np.flatnonzero(sides == n)
		p = v[np.array([faces[k] for k in at])]
		way = np.cross(p[:, 1:-1] - p[:, :1], p[:, 2:] - p[:, :1])
		total = way.sum(1)
		out.update(before[at[np.einsum("nkc,nc->nk", way, total).min(1) < -1e-6 * (total ** 2).sum(1)]].tolist())
	return out


def soup(nodes, rig, pose):
	# Every triangle, posed: corners (n, 3, 3) and colours
	corner, colour, rest = [], [], []
	of = places(rig, pose)
	for name, part in nodes.items():
		if not part.faces or (name in rig and (rig[name].entry or {}).get("motion") == "show" and not pose.get(name.split("_")[0])):      # a store shows where the pose names its kind: --pose pylon=1,tank=1
			continue
		turn, shift = of(name if name in rig else None)
		still = parts.back(np.array(part.vertices))
		v = still @ turn.T + shift
		tri, tone, hollow = [], [], folded(still, part.faces)
		for face, finish in zip(part.faces, part.finishes):
			for a, b, c in thin.cut(still[list(face)]) if len(tone) in hollow else ((0, i, i + 1) for i in range(1, len(face) - 1)):
				tri.append((face[a], face[b], face[c]))
				tone.append(COLOURS.get(finish) or shown(finish))
		corner.append(v[np.array(tri)])
		colour.append(np.array(tone, float))
		rest.append((name, still[np.array(tri)], np.array([f for face, f in zip(part.faces, part.finishes) for _ in face[2:]])))
	soup.rest = rest
	return np.concatenate(corner), np.concatenate(colour)


LAID = ("skin", "edge", "radome", "frame", "aerial", "window")      # what wears the charts, as in build.py


def markings(corner, colour, project, size):
	# After a draw: the painted skin's own colours at each pixel, lit as the draw lit their faces
	import paint
	coat, (w, h), first = paint.Paint(), size, 0
	which, image = draw.map.ravel(), draw.shade.copy()
	for name, still, finish in soup.rest:
		mine = np.flatnonzero((which >= first) & (which < first + len(still)))
		of = which[mine] - first
		first += len(still)
		for one in np.unique(finish[of]):
			if one not in paint.FINISH or one.startswith("glass"):
				continue
			at, t = mine[finish[of] == one], of[finish[of] == one]
			if not len(at):
				continue
			uv, depth = project(corner[which[at]].reshape(-1, 3))
			(a, b, c), deep = uv.reshape(-1, 3, 2).transpose(1, 0, 2), depth.reshape(-1, 3)
			pixel = np.stack([at % w + 0.5, at // w + 0.5], 1)
			cross = lambda p, q: p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]
			whole = cross(b - a, c - a)
			share = np.stack([cross(b - pixel, c - pixel), cross(c - pixel, a - pixel), cross(a - pixel, b - pixel)], 1) / np.where(np.abs(whole) < 1e-9, 1e-9, whole)[:, None]
			share = np.clip(share, 0, 1) / deep
			share /= np.maximum(share.sum(1), 1e-12)[:, None]
			tri = still[t]
			normal = -np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
			normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
			at_ = np.einsum("nk,nkc->nc", share, tri)
			paint_, *_ = coat.skin(at_, normal, name, one, 0.002) if one in LAID else coat.fitting(at_, one, 0.002)
			light = image[at].sum(1) / np.maximum(colour[which[at]].sum(1), 1)
			image[at] = np.where((draw.shade[at] == (190, 60, 190)).all(1)[:, None], image[at], np.clip(light[:, None] * 330 * paint.encoded(paint_), 0, 255))
	return Image.fromarray(image.reshape(h, w, 3).clip(0, 255).astype(np.uint8))


def runs(first, last):
	# Every whole number from each first to its last: (whose it is, the number)
	count = np.maximum(last - first + 1, 0)
	owner = np.repeat(np.arange(len(count)), count)
	return owner, first[owner] + np.arange(len(owner)) - np.repeat(np.cumsum(count) - count, count)


def spans(uv, close, w, h):
	# The pixels whose middles lie in each triangle, row by row: (which triangle, x, y, one over the depth there, how far along its first and its last edge)
	low, high = uv[:, :, 1].min(1), uv[:, :, 1].max(1)
	owner, y = runs(np.maximum(np.ceil(low - 0.5), 0).astype(int), np.minimum(np.floor(high - 0.5), h - 1).astype(int))
	at, left, right = y + 0.5, np.full(len(y), np.inf), np.full(len(y), -np.inf)
	for i in range(3):
		(ax, ay), (bx, by) = uv[owner, i].T, uv[owner, (i + 1) % 3].T
		cut = (np.minimum(ay, by) <= at) & (at <= np.maximum(ay, by)) & (ay != by)
		x = ax + (at - ay) / np.where(cut, by - ay, 1) * (bx - ax)
		left, right = np.where(cut, np.minimum(left, x), left), np.where(cut, np.maximum(right, x), right)
	left, right = np.where(np.isfinite(left), left, 1e9), np.where(np.isfinite(right), right, -1e9)
	line, x = runs(np.maximum(np.ceil(left - 0.5 - 1e-7), 0).astype(int), np.minimum(np.floor(right - 0.5 + 1e-7), w - 1).astype(int))
	owner, y = owner[line], y[line]
	a, u, v = uv[:, 0], uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
	area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
	area = np.where(np.abs(area) < 1e-9, np.inf, area)
	p, q = x + 0.5 - a[owner, 0], y + 0.5 - a[owner, 1]
	s = (p * v[owner, 1] - q * v[owner, 0]) / area[owner]
	r = (q * u[owner, 0] - p * u[owner, 1]) / area[owner]
	level = close[owner, 0] + s * (close[owner, 1] - close[owner, 0]) + r * (close[owner, 2] - close[owner, 0])
	return owner, x, y, np.clip(level, close.min(1)[owner], close.max(1)[owner]), s, r


def draw(corner, colour, project, eye, size, sun=(-0.35, 0.8, 0.5), clear=0.1):
	# The nearest face at each pixel's middle. clear: what stands nearer than this is left out
	w, h = size
	uv, depth = project(corner.reshape(-1, 3))
	uv, depth = uv.reshape(-1, 3, 2), depth.reshape(-1, 3)
	seen = (depth > clear).all(1) & (uv.max(1) > 0).all(1) & (uv[:, :, 0].min(1) < w) & (uv[:, :, 1].min(1) < h)
	normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
	size_ = np.linalg.norm(normal, axis=1)
	seen &= size_ > 1e-12
	normal = -normal / np.maximum(size_, 1e-12)[:, None]          # the frame mirrors the engine's
	facing = ((eye - corner.mean(1)) * normal).sum(1) > 0
	light = np.clip(normal @ (np.array(sun) / np.linalg.norm(sun)), 0, 1)
	away = eye - corner.mean(1)
	head = ((away / np.linalg.norm(away, axis=1)[:, None]) * normal).sum(1).clip(0, 1)
	side = np.clip(normal @ (np.array([-0.5, -0.45, 0.74])), 0, 1)
	shade = np.where(facing, 0.22 + 0.14 * (normal[:, 1] * 0.5 + 0.5) + 0.38 * light + 0.3 * head + 0.22 * side, 0)[:, None] * colour
	shade[~facing] = (190, 60, 190)                               # a face seen from behind shows up
	near, which = np.full(w * h, -np.inf), np.full(w * h, -1)
	rows = np.nonzero(seen)[0]
	for some in np.array_split(rows, max(1, len(rows) // 60000)):
		owner, x, y, close, *_ = spans(uv[some], 1 / depth[some], w, h)
		close = close * (1 + 1e-6 * facing[some[owner]])          # of two that meet there, the one that faces the eye
		cell = y * w + x
		best = np.full(w * h, -np.inf)
		np.maximum.at(best, cell, close)
		front = (close == best[cell]) & (close > near[cell])
		near[cell[front]], which[cell[front]] = close[front], some[owner[front]]
	near = np.where(which >= 0, 1 / np.maximum(near, 1e-9), np.inf)
	image = np.full((w * h, 3), (196, 208, 222), float)
	hit = which >= 0
	image[hit] = shade[which[hit]]
	draw.map, draw.near, draw.shade = which.reshape(h, w), near.reshape(h, w), image
	return Image.fromarray(np.clip(image, 0, 255).reshape(h, w, 3).astype(np.uint8)), hit.reshape(h, w)


def built(fresh=False):
	newest = max(os.path.getmtime(os.path.join(HERE, f)) for f in os.listdir(HERE) if f.endswith(".py") and f not in ("look.py", "render.py", "build.py", "thin.py", "unseen.py", "cracks.py", "overlay.py", "clear.py", "fit.py", "paint.py", "sheets.py", "points.py", "flat.py", "check.py") or f == "facts.json")
	if not fresh and os.path.exists(KEPT) and os.path.getmtime(KEPT) > newest:
		return pickle.load(open(KEPT, "rb"))
	# the skin before its wells are cut, kept apart under what it is made from: it takes longest and changes least
	skin = os.path.join(os.path.dirname(KEPT), "closed.pickle")
	facts = {k: v for k, v in json.load(open(os.path.join(HERE, "facts.json"))).items() if k not in ("wells", "gear", "bays", "fittings", "stores", "paint", "cockpit")}
	code = [open(os.path.join(HERE, f)).read().split("def whole()")[0] for f in ("airframe.py", "aft.py", "nose.py", "surfaces.py", "fairings.py", "mesh.py", "parts.py")]
	key = hashlib.sha256(json.dumps([facts, code], sort_keys=True).encode()).hexdigest()
	was, kept = pickle.load(open(skin, "rb")) if os.path.exists(skin) else (None, None)
	if was != key:
		kept = parts.closed()
		pickle.dump((key, kept), open(skin, "wb"))
	parts.closed = lambda: kept
	made = parts.assemble()
	made = made, parts.joints()
	pickle.dump(made, open(KEPT, "wb"))
	return made


def uncut():
	# The parts before anything was cut in them, as the last built() kept them
	return pickle.load(open(os.path.join(os.path.dirname(KEPT), "closed.pickle"), "rb"))[1]


def main():
	args, options = [], {"blend": False, "fresh": False, "paint": False}
	words = iter(sys.argv[1:])
	for a in words:
		if a in ("--blend", "--fresh", "--paint"):
			options[a[2:]] = True
		elif a.startswith("--"):
			options[a[2:]] = next(words)
		else:
			args.append(a)
	out, view, box = args[0], args[1], [float(v) for v in args[2:6]]
	nodes, rig = built(options["fresh"])
	pose = {k: float(v) for k, v in (p.split("=") for p in ",".join(STANCES.get(w, w) for w in options.get("pose", "ground").split(",")).split(",") if p)}
	if "nodes" in options:
		nodes = {k: v for k, v in nodes.items() if any(k.startswith(n) for n in options["nodes"].split(","))}
	for name in options.get("without", "").split(","):
		nodes = {k: v for k, v in nodes.items() if not name or not k.startswith(name)}
	width = int(options.get("width", 1000))
	if "," in view:
		azimuth, elevation, away, s, h, z, *lens = (float(v) for v in view.split(","))
		a, e, target = math.radians(azimuth), math.radians(elevation), np.array([s, h, z])
		eye = target + away * np.array([-math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
		look = (target - eye) / away
		right = np.cross(look, [0, 1, 0])
		right /= -np.linalg.norm(right)
		up = np.cross(look, right)
		up *= np.sign(up[1]) or 1
		focal, size = width * (lens[0] if lens else 85) / 36, (width, width * 5 // 8)

		def project(p):
			d = p - eye
			deep = d @ look
			return np.stack([size[0] / 2 + focal * (d @ right) / deep, size[1] / 2 - focal * (d @ up) / deep], 1), deep

		scene = soup(nodes, rig, pose)
		picture, _ = draw(*scene, project, eye, size)
		if options["paint"]:
			picture = markings(*scene, project, size)
		picture.save(out, quality=90)
		return
	photo = Image.open(os.path.join(HERE, "references", FILES[view])).convert("RGB")
	seen = np.array(SOLVED["cameras"][view])
	x0, y0, x1, y1 = box or (0, 0, *photo.size)
	scale = width / (x1 - x0)
	size = (width, round((y1 - y0) * scale))

	def project(p):
		uv, deep = camera.project(seen, p * [-1, 1, 1], (photo.size[0] / 2, photo.size[1] / 2))
		return (uv - [x0, y0]) * scale, deep

	eye = camera.eye(seen) * [-1, 1, 1]
	scene = soup(nodes, rig, pose)
	picture, hit = draw(*scene, project, eye, size)
	if options["paint"]:
		picture = markings(*scene, project, size)
	beside = photo.crop((round(x0), round(y0), round(x1), round(y1))).resize(size, Image.LANCZOS)
	if options["blend"]:
		edge = np.zeros_like(hit)
		tone = np.asarray(picture.convert("L"), float)
		edge[1:] |= np.abs(np.diff(tone, axis=0)) > 14
		edge[:, 1:] |= np.abs(np.diff(tone, axis=1)) > 14
		mixed = np.array(beside)
		mixed[edge] = (255, 40, 40)
		beside = Image.fromarray(mixed)
	both = Image.new("RGB", (2 * width + 6, size[1]))
	both.paste(beside, (0, 0))
	both.paste(picture, (width + 6, 0))
	both.save(out, quality=90)


if __name__ == "__main__":
	main()
