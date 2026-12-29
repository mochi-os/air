# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the parts shaded, without Blender: through a solved photo's camera with
# the photo beside it, or from a place given round the jet. Seconds a picture,
# for looking at a shape while it is made; render.py has the lit one.
#
# usage: python3 -B look.py OUT.jpg PHOTO|AZIMUTH,ELEVATION,DISTANCE,s,h,z[,LENS] [x0 y0 x1 y1]
#            [--nodes a,b] [--without a,b] [--pose ground|hanging|drive=value,...] [--width W] [--blend] [--fresh]
#   the box is in the photo's pixels
import errno, hashlib
import json, math, os, pickle, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
from PIL import Image

sys.path.append(os.path.join(HERE, "..", "verify"))
sys.dont_write_bytecode = True
import camera, flex, parts  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
KEPT = os.path.join(HERE, "references") if os.path.isdir(os.path.join(HERE, "references")) else tempfile.gettempdir()      # where the scripts are sent without their references, a folder of the run's own
KEPT = os.path.join(KEPT, "parts.pickle")
SOLVED = json.load(open(os.path.join(HERE, "photos.json")))
FILES = {e["id"]: e["file"] for e in json.load(open(os.path.join(HERE, "references.json")))["references"] if e.get("file")}
COLOURS = {
	"skin": (150, 156, 160), "tip": (176, 180, 182), "edge": (176, 180, 180), "radome": (138, 144, 148), "aerial": (184, 186, 180), "glass": (84, 80, 70), "frame": (124, 130, 134), "sensor": (60, 58, 70),
	"petal": (82, 80, 80), "seal": (120, 112, 104), "petal_inner": (150, 146, 138), "burner": (60, 54, 50), "duct": (164, 166, 168), "well": (214, 214, 208), "leg": (200, 202, 202), "tyre": (36, 36, 38), "wheel": (170, 174, 176),
	"chrome": (196, 196, 200), "lens": (196, 206, 214), "lamp_warm": (226, 150, 90), "red": (190, 60, 50), "yellow": (206, 176, 60), "white": (232, 230, 220), "black": (30, 30, 32), "strip": (190, 200, 150), "dark": (26, 26, 28), "metal": (128, 120, 112), "lamp_red": (176, 36, 30), "lamp_green": (40, 150, 70), "lamp_white": (222, 222, 210), "green": (52, 110, 84), "orange": (222, 140, 40), "blue": (60, 176, 206), "coated": (168, 108, 52), "petal_strip": (70, 66, 62), "starboard": (40, 150, 70), "port": (176, 36, 30), "strut": (150, 150, 150), "bare": (170, 170, 170), "panel": (48, 50, 54), "ledge": (170, 172, 170), "leather": (60, 58, 54), "suit": (70, 82, 60), "vest": (60, 70, 52), "cover": (46, 48, 46), "bay": (110, 112, 112), "cloth": (66, 70, 60), "webbing": (120, 112, 90), "circuit": (60, 110, 70), "combiner": (110, 130, 120), "screen": (20, 40, 36), "trim": (140, 140, 136), "helmet": (60, 120, 200), "visor": (24, 22, 26), "mask": (60, 62, 60), "glove": (76, 82, 60), "glass_amber": (150, 110, 50), "glass_red": (120, 50, 56),
}


# How the jet stands in the photos: on its wheels, or climbing away with them hanging
STANCES = {
	"ground": "gear.nose=1,gear.main=1,gear.doors=1,oleo.nose=0.12,oleo.left=0.16,oleo.right=0.16",
	"hanging": "gear.nose=1,gear.main=1,gear.doors=1",
	"clean": "gear.nose=0",
}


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


def soup(nodes, rig, pose):
	# Every triangle, posed: corners (n, 3, 3) and colours
	corner, colour = [], []
	of = places(rig, pose)
	for name, part in nodes.items():
		if not part.faces:
			continue
		turn, shift = of(name if name in rig else None)
		v = parts.back(np.array(part.vertices))
		for key, places_ in getattr(part, "shut", {}).items():
			morph = rig[name].entry["morphs"][key] if name in rig else None
			v = v + (parts.back(np.array(places_)) - v) * (read(morph["keys"], pose.get(morph["drive"], 0.0)) if morph else 0.0)
		v = v @ turn.T + shift
		tri, tone = [], []
		for face, finish in zip(part.faces, part.finishes):
			for i in range(1, len(face) - 1):
				tri.append((face[0], face[i], face[i + 1]))
				tone.append(COLOURS.get(finish, (255, 0, 255)))
		corner.append(v[np.array(tri)])
		colour.append(np.array(tone, float))
	return np.concatenate(corner), np.concatenate(colour)


def draw(corner, colour, project, eye, size, sun=(-0.35, 0.8, 0.5)):
	# The nearest face at each pixel, by points laid over each triangle about a pixel apart
	w, h = size
	uv, depth = project(corner.reshape(-1, 3))
	uv, depth = uv.reshape(-1, 3, 2), depth.reshape(-1, 3)
	seen = (depth > 0.1).all(1) & (uv.max(1) > 0).all(1) & (uv[:, :, 0].min(1) < w) & (uv[:, :, 1].min(1) < h)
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
	# Points in rows along the longest side, no two of a row or of neighbouring rows more than two thirds of a pixel apart: a long thin face takes few
	edge = np.linalg.norm(uv - np.roll(uv, -1, 1), axis=2)
	longest = edge.argmax(1)
	turn = (longest[:, None] + np.arange(3)) % 3
	uv, depth = np.take_along_axis(uv, turn[:, :, None], 1), np.take_along_axis(depth, turn, 1)
	(ax, ay), (bx, by) = (uv[:, 1] - uv[:, 0]).T, (uv[:, 2] - uv[:, 0]).T
	along = edge.max(1)
	steps = [np.where(seen, np.ceil(1.25 ** np.ceil(np.log(np.clip(q * 1.5, 1, 4000)) / math.log(1.25))), 0).astype(int) for q in (along, np.abs(ax * by - ay * bx) / np.maximum(along, 1e-9))]
	near, which = np.full(w * h, np.inf), np.full(w * h, -1)
	for n, m in np.unique(np.stack(steps, 1)[seen], axis=0):
		rows = np.nonzero((steps[0] == n) & (steps[1] == m))[0]
		t, s = np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(m) + 0.5) / m)
		t, s = t.ravel(), s.ravel()
		weight = np.stack([(1 - s) * (1 - t), (1 - s) * t, s], 1)
		for some in np.array_split(rows, max(1, len(rows) * len(t) // 3000000)):
			at = np.einsum("pk,tkc->tpc", weight, uv[some]).reshape(-1, 2)
			far = (1 / np.einsum("pk,tk->tp", weight, 1 / depth[some])).reshape(-1)
			x, y = np.floor(at[:, 0]).astype(int), np.floor(at[:, 1]).astype(int)
			ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
			cell, far, owner = (y * w + x)[ok], far[ok], np.repeat(some, len(t))[ok]
			order = np.lexsort((far, cell))
			cell, far, owner = cell[order], far[order], owner[order]
			first = np.concatenate([[True], cell[1:] != cell[:-1]]) if len(cell) else np.zeros(0, bool)
			cell, far, owner = cell[first], far[first], owner[first]
			closer = far < near[cell]
			near[cell[closer]], which[cell[closer]] = far[closer], owner[closer]
	draw.map = which.reshape(h, w)
	image = np.full((w * h, 3), (196, 208, 222), float)
	hit = which >= 0
	image[hit] = shade[which[hit]]
	return Image.fromarray(np.clip(image, 0, 255).reshape(h, w, 3).astype(np.uint8)), hit.reshape(h, w)


def keep(made, path):
	# whole or not at all: a run stopped as it writes leaves the last one
	try:
		with open(f"{path}.{os.getpid()}", "wb") as file:
			pickle.dump(made, file)
	except OSError as fault:
		if fault.errno != errno.EROFS:
			raise
		return      # on another machine (remote.py) the folder is read only: made afresh each time there
	os.replace(f"{path}.{os.getpid()}", path)


def built(fresh=False):
	newest = max(os.path.getmtime(os.path.join(HERE, f)) for f in os.listdir(HERE) if f.endswith(".py") and f not in ("look.py", "render.py", "build.py", "overlay.py", "fit.py", "check.py", "points.py", "thin.py", "unseen.py", "unseen_seat.py", "paint.py", "sheets.py", "solids.py", "sweep.py", "kit.py", "panels.py", "hands.py", "interior.py", "sit.py", "lining.py", "interior_build.py", "interior_render.py", "sight.py", "far.py") or f == "facts.json")
	if not fresh and os.path.exists(KEPT) and os.path.getmtime(KEPT) > newest:
		return pickle.load(open(KEPT, "rb"))
	# the skin before its wells are cut, kept apart under what it is made from: it takes longest and changes least
	skin = os.path.join(os.path.dirname(KEPT), "closed.pickle")
	facts = {k: v for k, v in json.load(open(os.path.join(HERE, "facts.json"))).items() if k not in ("wells", "gear", "bay", "probe", "paint", "stores", "performance", "motion", "flex", "vitals")}
	facts["hook"] = facts["hook"]["fairing"]
	code = [open(os.path.join(HERE, f)).read().split("def rigs()")[0] for f in ("airframe.py", "aft.py", "surfaces.py", "mesh.py", "parts.py", "shapes.py", "cockpit.py", "fittings.py", "folds.py", "stores.py")]
	key = hashlib.sha256(json.dumps([facts, code], sort_keys=True).encode()).hexdigest()
	was, kept = pickle.load(open(skin, "rb")) if os.path.exists(skin) else (None, None)
	if was != key:
		kept = parts.closed()
		keep((key, kept), skin)
	parts.closed = lambda: kept
	made = parts.assemble()
	made = made, flex.join(parts.joints(), {name: flex.ahead(parts.back(np.array(part.vertices))) for name, part in made.items() if part.faces}, parts.Joint)
	keep(made, KEPT)
	return made


def uncut():
	# The parts before anything was cut in them, as the last built() kept them
	return pickle.load(open(os.path.join(os.path.dirname(KEPT), "closed.pickle"), "rb"))[1]


def main():
	args, options = [], {"blend": False, "fresh": False}
	words = iter(sys.argv[1:])
	for a in words:
		if a in ("--blend", "--fresh"):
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

		picture, _ = draw(*soup(nodes, rig, pose), project, eye, size)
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
	picture, hit = draw(*soup(nodes, rig, pose), project, eye, size)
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
