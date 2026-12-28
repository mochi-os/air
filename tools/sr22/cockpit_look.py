# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the cockpit (cockpit.py) shaded and lettered, without Blender: from the pilot's eye, or through a brochure picture's solved
# camera beside the picture.
#
# usage: python3 -I cockpit_look.py OUT.jpg VIEW [VIEW ...] [--width W] [--drive NAME=VALUE,...] [--only PART,...] [--gain G] [--scratch FOLDER]
#   VIEW: YAW,PITCH,LENS[,aft,up,starboard] (degrees right and up of ahead, the lens in mm, the eye moved by inches); or
#   PICTURE[:x0,y0,x1,y1] in its pixels. --only: parts of cockpit.PARTS to build
import json, os, sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
import numpy as np
from PIL import Image, ImageDraw

import cockpit
import look
from kit import turning

FOLDER = os.path.join(HERE, "references")
GLYPHS = json.load(open(os.path.join(HERE, "..", "..", "web", "src", "assets", "ms33558.json")))
encoded = lambda c: tuple(int(round(255 * (12.92 * v if v < 0.0031 else 1.055 * v ** (1 / 2.4) - 0.055))) for v in c)


def poses(m, drives):
	"""{joint: its matrix} with drives {name: value}, a control not named at its rest."""
	out = {"fixed": np.eye(4)}

	def matrix(name):
		if name is None or name in out:
			return out[name or "fixed"]
		j = m.joints[name]
		value = drives.get(j["drive"].removeprefix("cockpit."), j["how"].get("rest", 0))
		amount, own = np.interp(value, *np.array(j["keys"], float).T), np.eye(4)
		if j["motion"] == "slide":
			own[:3, 3] = j["axis"] * amount
		elif j["motion"] == "rotate":
			own[:3, :3] = turning(j["axis"], amount)
			own[:3, 3] = j["place"] - own[:3, :3] @ j["place"]
		out[name] = matrix(j["parent"]) @ own
		return out[name]
	for n in m.joints:
		matrix(n)
	return out


def pictured(name):
	"""A brochure picture's camera: (a projection of places in the working frame, its eye)."""
	c = json.load(open(os.path.join(HERE, "photos.json")))["cockpit"][name]
	turn, eye = np.array(c["turn"]), np.array(c["eye"])

	def project(p):
		q = (p - eye) @ turn.T
		return np.array(c["middle"]) + c["focal"] * np.stack([q[..., 0], -q[..., 1]], -1) / np.where(-q[..., 2:] > 1, -q[..., 2:], 1), -q[..., 2]
	return project, eye


def seated(view, width):
	yaw, pitch, lens, *off = (float(v) for v in view.split(","))
	eye = np.array(cockpit.F["eye"]["at"]) + (off or [0, 0, 0])
	a, b = np.radians(yaw), np.radians(pitch)
	ahead = np.array([-np.cos(a) * np.cos(b), np.sin(b), np.sin(a) * np.cos(b)])
	right = np.array([np.sin(a), 0, np.cos(a)])
	up = np.array([np.cos(a) * np.sin(b), np.cos(b), -np.sin(a) * np.sin(b)])
	focal, size = width * lens / 36, (width, width * 2 // 3)

	def project(p):
		d = p - eye
		deep = d @ ahead
		return np.stack([size[0] / 2 + focal * (d @ right) / np.where(deep > 0.5, deep, 0.5), size[1] / 2 - focal * (d @ up) / np.where(deep > 0.5, deep, 0.5)], -1), deep
	return project, eye, size


def drawn(m, matrices, project, eye, size, gain=1.0):
	corners, colours = [], []
	for node, items in m.nodes.items():
		k = matrices[node]
		for t, finish in items:
			corners.append((t @ k[:3, :3].T + k[:3, 3])[:, ::-1])
			colours.append(np.tile(np.array(encoded(np.clip(np.array(cockpit.FINISHES[finish][0]) * gain, 0, 1)), float), (len(t), 1)))
	inch = lambda q: np.stack([145 - q[..., 0] / look.INCH, q[..., 1] / look.INCH + 90, q[..., 2] / look.INCH], -1)
	image, _, near = look.draw(look.metres(np.concatenate(corners)), np.concatenate(colours), lambda p: project(inch(p)), look.metres(eye), size, (-0.3, 0.9, -0.3))
	pen = ImageDraw.Draw(image)
	for row in m.legends:
		k = matrices[row["joint"] or "fixed"]
		at, right, up = k[:3, :3] @ row["at"] + k[:3, 3], k[:3, :3] @ row["right"], k[:3, :3] @ row["up"]
		normal = np.cross(up, right)
		if (eye - at) @ normal < 0:
			continue
		tall = float(np.linalg.norm(np.subtract(*project(np.array([at, at + up * row["height"]]))[0])))
		for line in strokes(row):
			p = np.array([at + (x * right + y * up) * row["height"] for x, y in line])
			uv, deep = project(p)
			for (a, da), (b, db) in zip(zip(uv[:-1], deep[:-1]), zip(uv[1:], deep[1:])):
				x, y = ((a + b) / 2).astype(int)
				if 0 <= x < size[0] and 0 <= y < size[1] and near[y, x] > (da + db) / 2 - 0.25:
					pen.line([tuple(a), tuple(b)], fill=(236, 238, 240), width=max(1, round(tall * 0.13)))
	return image


def strokes(row):
	"""A legend's lines in heights of its capitals from its middle."""
	if "strokes" in row:
		return row["strokes"]
	out, x, end = [], 0.0, 0.0
	for c in row["text"].upper():
		if c not in GLYPHS["glyphs"]:
			raise ValueError(f"{row['text']!r}: no {c!r}")
		g = GLYPHS["glyphs"][c]
		out += [[(x + u, v - 0.5) for u, v in line] for line in g.get("strokes", [])]
		end = x + g.get("width", 0)
		x += g["advance"]
	return [[(u - end / 2, v) for u, v in line] for line in out]


def made(only, folder):
	"""The cockpit, kept in a folder between pictures while nothing that makes it changes."""
	if not folder:
		return cockpit.assemble(only)
	import hashlib, pickle
	key = hashlib.sha256(b"".join(open(os.path.join(HERE, f), "rb").read() for f in ("cockpit.py", "kit.py", "exterior.py", "airframe.py", "cockpit.json", "facts.json")) + repr(only).encode()).hexdigest()[:16]
	file = os.path.join(folder, f"cockpit-{key}.pickle")
	if not os.path.exists(file):
		m = cockpit.assemble(only)
		with open(file + str(os.getpid()), "wb") as f:
			pickle.dump(m.__dict__, f)
		os.replace(file + str(os.getpid()), file)
	m = cockpit.Pit()
	m.__dict__.update(pickle.load(open(file, "rb")))
	return m


def main():
	args, options, words = [], {}, iter(sys.argv[1:])
	for a in words:
		if a.startswith("--"):
			options[a[2:]] = next(words)
		else:
			args.append(a)
	m = made(options["only"].split(",") if "only" in options else None, options.get("scratch"))
	matrices = poses(m, {k: float(v) for k, v in (one.split("=") for one in options.get("drive", "").split(",") if one)})
	width, gain, views = int(options.get("width", 1000)), float(options.get("gain", 1)), []
	for view in args[1:]:
		name, _, box = view.partition(":")
		if name.replace(",", "").replace("-", "").replace(".", "").isdigit():
			views.append(drawn(m, matrices, *seated(name, width), gain=gain))
			continue
		photo = Image.open(os.path.join(FOLDER, "photos", f"cirrus-bro25-{name}.jpg")).convert("RGB")
		x0, y0, x1, y1 = (float(v) for v in box.split(",")) if box else (0, 0, *photo.size)
		k = width / (x1 - x0)
		size = width, int((y1 - y0) * k)
		project, eye = pictured(name)
		own = drawn(m, matrices, lambda p: ((lambda uv, deep: ((uv - [x0, y0]) * k, deep))(*project(p))), eye, size, gain)
		both = Image.new("RGB", (width * 2 + 6, size[1]), "white")
		both.paste(photo.crop((int(x0), int(y0), int(x1), int(y1))).resize(size, Image.LANCZOS), (0, 0))
		both.paste(own, (width + 6, 0))
		views.append(both)
	sheet = Image.new("RGB", (max(v.width for v in views), sum(v.height + 4 for v in views)), "white")
	y = 0
	for v in views:
		sheet.paste(v, (0, y))
		y += v.height + 4
	sheet.save(args[0], quality=90)
	print(sheet.size, sum(len(t) for v in m.nodes.values() for t, _ in v), "triangles", len(m.joints), "joints")


if __name__ == "__main__":
	main()
