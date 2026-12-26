# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the parts shaded, without Blender: through a solved photo's camera with
# the photo beside it, or from a place given round the jet. Seconds a picture,
# for looking at a shape while it is made; render.py has the lit one.
#
# usage: python3 -B look.py OUT.jpg PHOTO|AZIMUTH,ELEVATION,DISTANCE,s,h,z[,LENS] [x0 y0 x1 y1]
#            [--nodes a,b] [--without a,b] [--pose drive=value,...] [--width W] [--blend] [--fresh] [--clear] [--stores launcher,rack,ejector]
#            [--backs] [--pick X,Y:X,Y]
#   --backs names the pieces seen from behind, --pick those at places in the picture; the box is in the photo's pixels; --clear looks through the glass;
#   --stores draws the pylons, and under them the launchers, the racks or neither (none); ejector, those under the belly
import glob, math, os, pickle, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
from PIL import Image

import frame, parts

Image.MAX_IMAGE_PIXELS = None
KEPT = os.path.join(HERE, "references", "parts.pickle")
COLOURS = {
	"panel": (84, 88, 96), "ledge": (178, 182, 184), "canvas": (120, 104, 78), "trim": (186, 176, 160), "screen": (24, 30, 30), "combiner": (70, 170, 120), "circuit": (40, 130, 80), "brown": (96, 62, 48), "cover": (44, 44, 48), "leather": (58, 50, 46), "cloth": (54, 56, 54),
	"suit": (92, 94, 66), "vest": (74, 78, 58), "webbing": (108, 106, 84), "helmet": (96, 158, 206), "visor": (30, 28, 34), "face": (180, 140, 116), "mask": (52, 54, 54), "glove": (70, 74, 56),
	"skin": (150, 156, 160), "rib": (156, 162, 156), "sash": (150, 156, 160), "radome": (140, 146, 150), "frame": (120, 125, 128), "metal": (128, 118, 108), "petal": (92, 88, 86), "lining": (150, 150, 152), "holder": (66, 84, 88), "flap": (64, 62, 60),
	"pipe": (46, 44, 42), "duct": (158, 160, 162), "ramp": (176, 182, 188), "dark": (22, 22, 24), "well": (150, 40, 34), "glass": (70, 84, 80), "windscreen": (76, 72, 84),
	"rubber": (36, 36, 38), "hub": (62, 104, 66), "strut": (92, 98, 106), "chrome": (196, 196, 200), "black": (34, 34, 36), "white": (222, 222, 218),
	"lens": (210, 206, 190), "lights": (232, 200, 90), "lamp": (214, 216, 208), "strobe": (214, 216, 208), "tail": (232, 232, 226), "starboard": (40, 190, 110), "port": (210, 40, 40), "bay": (74, 80, 84), "orange": (206, 104, 36), "primer": (120, 130, 90), "deck": (176, 196, 140), "green": (40, 150, 70), "amber": (220, 150, 30), "yellow": (214, 172, 40), "bare": (176, 172, 164), "red": (176, 36, 30),
}


def read(keys, value):
	if value <= keys[0][0]:
		return keys[0][1]
	for (a, p), (b, q) in zip(keys, keys[1:]):
		if value <= b:
			return p + (q - p) * (value - a) / (b - a)
	return keys[-1][1]


def places(rig, pose):
	# Each joint's turn and shift from rest, all it rides on included: (3x3, offset), measuring frame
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


def soup(nodes, rig, pose):
	# Every triangle, posed: corners (n, 3, 3) and colours
	corner, colour = [], []
	of = places(rig, pose)
	for name, part in nodes.items():
		if not part.faces or name in rig and rig[name].entry and rig[name].entry["motion"] == "show" and read(rig[name].entry["keys"], pose.get(rig[name].entry["drive"], rig[name].entry["drive"] == "stores")) <= 0.5:
			continue
		turn, shift = of(name if name in rig else None)
		v = np.array(part.vertices)
		for key, morph in (rig[name].entry.get("morphs", {}) if name in rig and rig[name].entry else {}).items():
			v = v + (part.shut[key] - np.array(part.vertices)) * read(morph["keys"], pose.get(morph["drive"], 0))
		v = parts.back(v) @ turn.T + shift
		tri, tone = [], []
		for face, finish in zip(part.faces, part.finishes):
			for i in range(1, len(face) - 1):
				tri.append((face[0], face[i], face[i + 1]))
				tone.append(COLOURS.get(finish, (255, 0, 255)))
		corner.append(v[np.array(tri)])
		colour.append(np.array(tone, float))
	return np.concatenate(corner), np.concatenate(colour)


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


def draw(corner, colour, project, eye, size, sun=(-0.35, 0.8, 0.5), smooth=None, clear=0.1):
	# The nearest face at each pixel's middle, flat, or shaded by its corners' normals `smooth`; clear: what stands nearer than this is left out
	w, h = size
	uv, depth = project(corner.reshape(-1, 3))
	uv, depth = uv.reshape(-1, 3, 2), depth.reshape(-1, 3)
	seen = (depth > clear).all(1) & (uv.max(1) > 0).all(1) & (uv[:, :, 0].min(1) < w) & (uv[:, :, 1].min(1) < h)
	normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
	size_ = np.linalg.norm(normal, axis=1)
	seen &= size_ > 1e-12
	normal = -normal / np.maximum(size_, 1e-12)[:, None]          # the frame mirrors the engine's
	facing = ((eye - corner.mean(1)) * normal).sum(1) > 0

	def lit(normal, at):
		light = np.clip(normal @ (np.array(sun) / np.linalg.norm(sun)), 0, 1)
		away = eye - at
		head = ((away / np.linalg.norm(away, axis=1)[:, None]) * normal).sum(1).clip(0, 1)
		side = np.clip(normal @ (np.array([-0.5, -0.45, 0.74])), 0, 1)
		return 0.22 + 0.14 * (normal[:, 1] * 0.5 + 0.5) + 0.38 * light + 0.3 * head + 0.22 * side

	shade = np.where(facing, lit(normal, corner.mean(1)), 0)[:, None] * colour
	shade[~facing] = (190, 60, 190)                               # a face seen from behind shows up
	near, which, share = np.full(w * h, -np.inf), np.full(w * h, -1), np.zeros((w * h, 2))
	rows = np.nonzero(seen)[0]
	for some in np.array_split(rows, max(1, len(rows) // 60000)):
		owner, x, y, close, s, r = spans(uv[some], 1 / depth[some], w, h)
		cell = y * w + x
		best = np.full(w * h, -np.inf)
		np.maximum.at(best, cell, close)
		front = (close == best[cell]) & (close > near[cell])
		near[cell[front]], which[cell[front]], share[cell[front]] = close[front], some[owner[front]], np.stack([s, r], 1)[front]
	image = np.full((w * h, 3), (196, 208, 222), float)
	hit = which >= 0
	draw.last = which[hit], facing
	draw.map, draw.near = which.reshape(h, w), near.reshape(h, w)          # which triangle, and one over how far
	image[hit] = shade[which[hit]]
	if smooth is not None:
		mine = np.nonzero(hit)[0]
		mine = mine[facing[which[mine]]]
		own, (s, r) = which[mine], np.clip(share[mine], 0, 1).T[:, :, None]
		n = smooth[own, 0] * (1 - s - r) + smooth[own, 1] * s + smooth[own, 2] * r
		image[mine] = lit(n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None], corner[own].mean(1))[:, None] * colour[own]
	return Image.fromarray(np.clip(image, 0, 255).reshape(h, w, 3).astype(np.uint8)), hit.reshape(h, w)


def nearer(corner, eye, way, clear=0.05, reach=0.04):
	# What passes the eye, cut until what is left out beside it is small: the triangles, and which one each came from
	corner, whose = np.array(corner, float), np.arange(len(corner))
	while True:
		deep = (corner - eye) @ way
		edge = np.linalg.norm(corner - np.roll(corner, -1, 1), axis=2)
		cut = np.flatnonzero((deep.min(1) < clear) & (deep.max(1) > clear) & (edge.max(1) > reach))
		if not len(cut):
			return corner, whose
		k = edge[cut].argmax(1)
		a, b, c = (corner[cut, (k + i) % 3] for i in range(3))
		corner[cut] = np.stack([a, (a + b) / 2, c], 1)
		corner, whose = np.concatenate([corner, np.stack([(a + b) / 2, b, c], 1)]), np.concatenate([whose, whose[cut]])


def seen(nodes, rig, pose, project, eye, size, clear):
	# The picture; clear: the glass laid thinly over what stands behind it
	picture, hit = draw(*soup(nodes, rig, pose), project, eye, size)
	draw.nodes = nodes
	if not clear:
		return picture, hit
	solid = {}
	for name, part in nodes.items():
		keep = [i for i, w in enumerate(part.finishes) if w not in ("glass", "windscreen", "combiner")]
		if len(keep) == len(part.finishes):
			solid[name] = part
			continue
		solid[name] = p = parts.Part()
		p.vertices, p.faces, p.finishes = part.vertices, [part.faces[i] for i in keep], [part.finishes[i] for i in keep]
		p.islands = [part.islands[i] for i in keep]
	through, _ = draw(*soup(solid, rig, pose), project, eye, size)
	draw.nodes = solid
	return Image.blend(through, picture, 0.25), hit


def built(fresh=False):
	newest = max(os.path.getmtime(os.path.join(HERE, f)) for f in os.listdir(HERE) if f.endswith(".py") and f not in ("look.py", "render.py", "build.py", "overlay.py", "flat.py", "sheets.py", "paint.py", "check.py", "clear.py", "cracks.py", "kit.py", "panels.py", "hands.py", "interior.py", "interior_build.py", "interior_render.py", "lining.py", "sit.py", "sight.py") or f == "facts.json")
	if not fresh and os.path.exists(KEPT) and os.path.getmtime(KEPT) > newest:
		return pickle.load(open(KEPT, "rb"))
	made = parts.assemble()
	made = made, parts.joints()
	pickle.dump(made, open(KEPT, "wb"))
	return made


def owners(nodes):
	return [(name, island, finish) for name, part in nodes.items() for face, island, finish in zip(part.faces, part.islands, part.finishes) for _ in range(len(face) - 2)]


def picked(nodes, rig, pose, places):
	# What stands at places in the last picture, x,y:x,y in its own pixels
	nodes = draw.nodes
	owner, corner = owners(nodes), soup(nodes, rig, pose)[0]
	for place in places.split(":"):
		x, y = (int(v) for v in place.split(","))
		i = draw.map[y, x]
		print(place, *((*owner[i], np.round(corner[i].mean(0), 3)) if i >= 0 else ("nothing",)))


def backs(nodes, rig, pose):
	# The pieces the last picture shows from behind, by how much of it they take
	(which, facing), nodes = draw.last, draw.nodes
	corner, _ = soup(nodes, rig, pose)
	owner = owners(nodes)
	seen_ = {}
	for i in which[~facing[which]]:
		seen_.setdefault(owner[i], []).append(i)
	for key, rows in sorted(seen_.items(), key=lambda q: -len(q[1]))[:14]:
		p = corner[rows].reshape(-1, 3)
		print(*key, len(rows), "px, stations %.2f-%.2f heights %.2f-%.2f sides %.2f-%.2f" % tuple(np.stack([p.min(0), p.max(0)], 1).ravel()))


def main():
	args, options = [], {"blend": False, "fresh": False, "clear": False, "backs": False}
	words = iter(sys.argv[1:])
	for a in words:
		if a in ("--blend", "--fresh", "--clear", "--backs"):
			options[a[2:]] = True
		elif a.startswith("--"):
			options[a[2:]] = next(words)
		else:
			args.append(a)
	out, view, box = args[0], args[1], [float(v) for v in args[2:6]]
	nodes, rig = built(options["fresh"])
	pose = {k: float(v) for k, v in (p.split("=") for p in options.get("pose", "").split(",") if p)}
	if "nodes" in options:
		nodes = {k: v for k, v in nodes.items() if any(k.startswith(n) for n in options["nodes"].split(","))}
	for name in options.get("without", "").split(","):
		nodes = {k: v for k, v in nodes.items() if not name or not k.startswith(name)}
	hung = options.get("stores", "").split(",")
	nodes = {k: v for k, v in nodes.items() if k.split("_")[0] not in ("pylon", "launcher", "rack", "ejector") or k.split("_")[0] in hung or hung[0] and k.startswith("pylon")}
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

		picture, _ = seen(nodes, rig, pose, project, eye, size, options["clear"])
		if options["backs"]:
			backs(nodes, rig, pose)
		picture.save(out, quality=90)
		if "pick" in options:
			picked(nodes, rig, pose, options["pick"])
		return
	photo = Image.open(glob.glob(os.path.join(HERE, "references", "exterior", "photos", view + ".*"))[0]).convert("RGB")
	match = frame.Match()
	x0, y0, x1, y1 = box or (0, 0, *photo.size)
	scale = width / (x1 - x0)
	size = (width, round((y1 - y0) * scale))

	def project(p):
		uv, deep = match.project(view, p, photo.size)
		return (uv - [x0, y0]) * scale, deep

	eye = frame.level(frame.C.eye(match.cameras[view]))
	picture, hit = seen(nodes, rig, pose, project, eye, size, options["clear"])
	if options["backs"]:
		backs(nodes, rig, pose)
	if "pick" in options:
		picked(nodes, rig, pose, options["pick"])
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
