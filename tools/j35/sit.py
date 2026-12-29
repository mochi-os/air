# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the cockpit from the seat, without Blender, its lettering laid on: for looking at a panel while it is made.
#
# usage: python3 -P sit.py OUT.jpg WIDTH HEIGHT [english] VIEW...
#   VIEW: right,down,across[,aft,out,up]  degrees the head turns and tips, the degrees seen across, and the eye if not the design one (mm)
import errno, math, os, pickle, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
sys.dont_write_bytecode = True
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import interior  # noqa: E402
import look  # noqa: E402

KEPT = HERE / "references" / "tub.pickle"
TONES = look.COLOURS | {
	"grey": (118, 126, 134), "wall": (74, 80, 88), "black": (38, 39, 41), "bezel_black": (44, 45, 48), "dark": (20, 21, 23), "key": (24, 25, 27), "knob": (56, 58, 60), "metal": (170, 171, 172), "steel": (118, 120, 123),
	"screw": (150, 151, 152), "bronze": (150, 122, 80), "grip": (32, 32, 34), "rubber": (28, 28, 29), "brush": (60, 50, 40), "hose": (90, 94, 98), "lens": (60, 66, 62), "white": (208, 208, 204), "screen": (14, 22, 26), "yellow": (214, 158, 28), "red": (176, 32, 24),
}
INK = (214, 216, 208)


def shared():
	# cockpit.py's part, which takes longest and changes least
	newest = max(os.path.getmtime(HERE / f) for f in ("cockpit.py", "facts.json", "parts.py", "airframe.py", "probe.py"))
	if KEPT.exists() and KEPT.stat().st_mtime > newest:
		return pickle.loads(KEPT.read_bytes())
	made = interior.given()
	try:
		KEPT.write_bytes(pickle.dumps(made))
	except OSError as fault:      # on another machine (remote.py) the folder is read only: made afresh each time there
		if fault.errno != errno.EROFS:
			raise
	return made


def main():
	out, wide, tall, *views = sys.argv[1:]
	size, english = (int(wide), int(tall)), "english" in views
	views = [v for v in views if v != "english"]
	pit, glass = shared()
	m = interior.assemble()
	corner, colour, owner = [], [], []
	for name, part in interior.whole(m, pit).items():
		v = np.array(part.vertices) @ np.array([[-1.0, 0, 0], [0, 0, -1], [0, 1, 0]]) + [interior.ORIGIN / 1000, 0, 0]      # aft, up, out, as look.py has it
		tri = [(f[0], f[i], f[i + 1]) for f in part.faces for i in range(1, len(f) - 1)]
		colour.append(np.array([TONES.get(c, (255, 0, 255)) for f, c in zip(part.faces, part.finishes) for _ in range(len(f) - 2)], float))
		corner.append(v[np.array(tri)])
		owner += [f"{name}.{c}" for f, c in zip(part.faces, part.finishes) for _ in range(len(f) - 2)]
	corner, colour = np.concatenate(corner), np.concatenate(colour)
	while True:      # the largest halved until the renderer's points cover them close up
		edge = np.linalg.norm(corner - np.roll(corner, -1, 1), axis=2)
		large = np.flatnonzero(edge.max(1) > 0.3)
		if not len(large):
			break
		k = edge[large].argmax(1)
		a, b, c = (corner[large, (k + i) % 3] for i in range(3))
		corner[large] = np.stack([a, (a + b) / 2, c], 1)
		corner = np.concatenate([corner, np.stack([(a + b) / 2, b, c], 1)])
		colour = np.concatenate([colour, colour[large]])
		owner += [owner[i] for i in large]
	strange = {c for p in interior.whole(m, pit).values() for c in p.finishes} - set(TONES)
	print(f"{len(corner)} triangles, {len(m.joints)} joints, {len(m.legends)} legends; without a tone: {sorted(strange)}")
	sheet = Image.new("RGB", (size[0], (size[1] + 4) * len(views)))
	fonts = {}
	for k, view in enumerate(views):
		right_, down, angle, *at = (float(v) for v in view.split(","))
		a, b = math.radians(right_), math.radians(down)
		eye = np.array(at or interior.EYE)[[0, 2, 1]] / 1000
		way = np.array([-math.cos(a) * math.cos(b), -math.sin(b), math.sin(a) * math.cos(b)])
		right = np.array([math.sin(a), 0, math.cos(a)])
		up = np.array([-math.cos(a) * math.sin(b), math.cos(b), math.sin(a) * math.sin(b)])
		focal = size[0] / 2 / math.tan(math.radians(angle) / 2)

		def project(p):
			d = p - eye
			deep = d @ way
			safe = np.where(np.abs(deep) < 1e-6, 1e-6, deep)
			return np.stack([size[0] / 2 + focal * (d @ right) / safe, size[1] / 2 - focal * (d @ up) / safe], 1), deep
		picture, _ = look.draw(corner, colour, project, eye, size, sun=(0.35, 0.9, 0.25))
		pen, seen = ImageDraw.Draw(picture), look.draw.map
		hit = seen[seen >= 0]      # faces seen from behind, but for the odd pixel along an edge
		t = corner[hit]
		n = -np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		wrong = {}
		for i in hit[((eye - t.mean(1)) * n).sum(1) <= 0]:
			wrong.setdefault(owner[i], []).append(i)
		for name, them in sorted(wrong.items(), key=lambda w: -len(w[1]))[:8]:
			if len(them) > 60:
				print(f"  {view}: {name} from behind, {len(them)} pixels, about", (np.median(corner[them].mean(1), 0)[[0, 2, 1]] * 1000).round().tolist())
		def clear(p):
			# Whether a mark's place is in the picture, with no nearer face before it
			(c,), deep = project(p[None])
			i, j = int(c[0]), int(c[1])
			if deep[0] < 0.05 or not (0 <= i < size[0] and 0 <= j < size[1]):
				return False
			hit = seen[j, i]
			if hit < 0:
				return True
			t = corner[hit]
			q, ray = np.cross(t[1] - t[0], t[2] - t[0]), p - eye
			return abs(ray @ q) <= 1e-15 or (t[0] - eye) @ q / (ray @ q) >= 0.985
		for row in m.legends:
			p = np.asarray(row["at"], float)[[0, 2, 1]] / 1000
			u, v, n = (np.asarray(q, float)[[0, 2, 1]] for q in (row["right"], row["up"], np.cross(row["right"], row["up"])))
			if (eye - p) @ n <= 0:
				continue
			high = row["height"] / 1000
			(c, x, y), deep = project(np.array([p, p + u * high, p + v * high]))
			if "strokes" in row:
				for line in row["strokes"]:
					drawn = np.array([p + (u * s[0] + v * s[1]) * high for s in line])
					if clear(drawn.mean(0) if len(drawn) == 2 else drawn[0]):
						points, _ = project(drawn)
						pen.line([tuple(q) for q in points], fill=INK, width=max(1, round(focal * high * 0.15 / deep[0])))
				continue
			if not clear(p):
				continue
			words = row["text"] if english or "chinese" not in row else row["chinese"]
			drawn = np.linalg.norm(y - c) * (1.38 if english or "chinese" not in row else 1.5)
			pixels = max(4, round(drawn * 4))
			font = fonts.setdefault(pixels, ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", pixels, index=2))
			box = font.getbbox(words)
			ink = Image.new("L", (box[2] - box[0] + 8, box[3] - box[1] + 8))
			ImageDraw.Draw(ink).text((4 - box[0], 4 - box[1]), words, font=font, fill=255)
			ex, ey = (x - c) / np.linalg.norm(y - c), (c - y) / np.linalg.norm(y - c)
			turn = np.array([[ex[0], ey[0]], [ex[1], ey[1]]]) / 4      # the lettering's own pixels to the picture's
			if abs(np.linalg.det(turn)) < 1e-4:
				continue
			back, half = np.linalg.inv(turn), np.array(ink.size) / 2
			reach = np.abs(turn) @ half + 2
			x0, y0 = np.floor(c - reach).astype(int)
			w, h = np.ceil(2 * reach).astype(int) + 1
			move = half - back @ (c - [x0, y0])
			laid = ink.resize(ink.size).transform((int(w), int(h)), Image.AFFINE, (back[0, 0], back[0, 1], move[0], back[1, 0], back[1, 1], move[1]), Image.BILINEAR)
			tone = {"green": (120, 230, 130), "red": (240, 90, 80), "yellow": (240, 200, 80), "orange": (240, 150, 70)}.get(row.get("colour"), INK)
			picture.paste(tone, (int(x0), int(y0)), laid)
		sheet.paste(picture, (0, k * (size[1] + 4)))
	sheet.save(out, quality=91)


if __name__ == "__main__":
	main()
