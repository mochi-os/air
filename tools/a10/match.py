# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Finds one small feature in a second photo, now that the cameras are solved: a pixel in photo A lies on one line
# in photo B, and this draws that line; and measures features matched in several photos.
#
# usage: python3 -B match.py find A X Y B OUT.jpg [HALF]     A's crop with the pixel, B's with its line, FS numbered along it
#        python3 -B match.py where FS WL BL OUT.jpg A [B ...] [--half N]    a place on the jet, in each photo
#        python3 -B match.py check FILE.json                {name: {photo: [x, y]}}: each one's place (FS, WL, BL) and misses
# Photo ids go without "dvids". BL is positive to starboard. Reads references/research/solved.json.
import json, os, sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import numpy as np
from PIL import Image, ImageDraw
import camera, solve  # noqa: E402

REFERENCES = Path(os.environ.get("REFERENCES", HERE / "references"))     # another folder holding only what the pictures need, for another machine
RESEARCH = REFERENCES / "research"
FILES = {e["id"]: e["file"] for e in json.loads((HERE / "references.json").read_text())["references"] if e.get("file")}


def cameras():
	out = {k: (np.array(c["camera"]), c["centre"]) for k, c in json.loads((RESEARCH / "solved.json").read_text())["cameras"].items()}
	tanks = RESEARCH / "tanks.json"
	if tanks.exists():
		out |= {k: (np.array(c["camera"]), c["centre"]) for k, c in json.loads(tanks.read_text())["cameras"].items()}
	for more in sorted(RESEARCH.glob("*/cameras.json")):     # single photos resected on the solved points (research/resect.py)
		out |= {k: (np.array(c["camera"]), c["centre"]) for k, c in json.loads(more.read_text()).items()}
	return out


CAMERAS = cameras()


def named(a):
	return a if a in CAMERAS else "dvids" + a


def crop(photo, middle, half, width=900):
	im = Image.open(REFERENCES / FILES[photo]).convert("RGB")
	x0, y0 = int(middle[0] - half), int(middle[1] - half)
	z = width / (2 * half)
	return im.crop((x0, y0, x0 + 2 * half, y0 + 2 * half)).resize((width, width), Image.LANCZOS), lambda p: ((p[0] - x0) * z, (p[1] - y0) * z)


def cross(draw, p, colour, size=9, gap=3):
	x, y = p
	for a, b in (((x - size, y), (x - gap, y)), ((x + gap, y), (x + size, y)), ((x, y - size), (x, y - gap)), ((x, y + gap), (x, y + size))):
		draw.line([a, b], fill=colour, width=1)


def find(a, x, y, b, out, half=None):
	a, b = named(a), named(b)
	(ca, ma), (cb, mb) = CAMERAS[a], CAMERAS[b]
	eye, way = camera.eye(ca), camera.ray(ca, [x, y], ma)
	far = float(np.linalg.norm(eye))
	along = np.linspace(max(0.5, far - 9), far + 9, 3601)
	at = eye + along[:, None] * way
	place = np.array([solve.inches(p) for p in at])
	on = (place[:, 0] > 110) & (place[:, 0] < 780) & (abs(place[:, 2]) < 350) & (place[:, 1] > -5) & (place[:, 1] < 185)
	near = on & (abs(place[:, 2]) < 45) if (on & (abs(place[:, 2]) < 45)).any() else on
	if not on.any():
		raise SystemExit("that pixel's ray misses the jet")
	line, _ = camera.project(cb, at[near], mb)
	here = place[near]
	middle = line[len(line) // 2]
	half = int(half) if half else int(min(900, max(120, np.abs(line - middle).max() * 1.15)))
	left, fa = crop(a, (x, y), max(60, half // 2))
	right, fb = crop(b, middle, half)
	cross(ImageDraw.Draw(left), fa((x, y)), (255, 40, 40))
	d = ImageDraw.Draw(right)
	d.line([fb(p) for p in line[:: max(1, len(line) // 200)]], fill=(255, 220, 0), width=1)
	for k in np.unique(np.linspace(0, len(line) - 1, 9).astype(int)):
		p = fb(line[k])
		d.ellipse((p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2), outline=(0, 220, 255))
		d.text((p[0] + 4, p[1] + 3), f"FS{here[k][0]:.0f} WL{here[k][1]:.0f} BL{here[k][2]:.0f}", fill=(0, 220, 255))
	sheet = Image.new("RGB", (1806, 900))
	sheet.paste(left, (0, 0)), sheet.paste(right, (906, 0))
	sheet.save(out, quality=90)
	print(f"{b}: the crop's left top is pixel ({middle[0] - half:.0f}, {middle[1] - half:.0f}), {2 * half / 900:.3f} px a drawn dot; it starts at x 906 of the picture")


def where(fs, wl, bl, out, photos, half=200):
	sheet = Image.new("RGB", (606 * len(photos), 600))
	for i, name in enumerate(map(named, photos)):
		c, m = CAMERAS[name]
		p = camera.project(c, solve.metres([fs, wl, bl])[None], m)[0][0]
		im, f = crop(name, p, half, 600)
		cross(ImageDraw.Draw(im), f(p), (255, 40, 40))
		sheet.paste(im, (606 * i, 0))
		print(f"{name}: ({p[0]:.1f}, {p[1]:.1f})")
	sheet.save(out, quality=90)


def triangulated(seen):
	"""{photo: pixel}: the place (FS, WL, BL), each photo's miss and the widest angle between two rays."""
	rays = [(camera.eye(CAMERAS[named(k)][0]), camera.ray(CAMERAS[named(k)][0], p, CAMERAS[named(k)][1])) for k, p in seen.items()]
	w = np.ones(len(rays))
	for _ in range(30):
		planes = [np.eye(3) - np.outer(d, d) for _, d in rays]
		x = np.linalg.solve(sum(a * p for a, p in zip(w, planes)), sum(a * p @ o for a, p, (o, _) in zip(w, planes, rays)))
		off = np.array([np.linalg.norm(np.cross(x - o, d)) for o, d in rays]) / solve.INCH
		w = 1 / (1 + (off / 1.0) ** 2)
	apart = max((np.degrees(np.arccos(min(1, abs(a[1] @ b[1])))) for i, a in enumerate(rays) for b in rays[:i]), default=0)
	return solve.inches(x), off, apart


def check(path):
	for name, seen in json.loads(Path(path).read_text()).items():
		if len(seen) < 2:
			print(f"{name:34} one photo only")
			continue
		at, off, apart = triangulated(seen)
		print(f"{name:34} FS {at[0]:6.1f} WL {at[1]:6.1f} BL {at[2]:6.1f}  {apart:3.0f} deg apart  " + " ".join(f"{k} {v:.2f}" for k, v in zip(seen, off)) + ("   <-- look again" if off.max() > 0.8 or apart < 12 else ""))


if __name__ == "__main__":
	word, *rest = sys.argv[1:]
	if word == "find":
		find(rest[0], float(rest[1]), float(rest[2]), rest[3], rest[4], rest[5] if len(rest) > 5 else None)
	elif word == "where":
		half = int(rest[rest.index("--half") + 1]) if "--half" in rest else 200
		rest = rest[: rest.index("--half")] if "--half" in rest else rest
		where(*map(float, rest[:3]), rest[3], rest[4:], half)
	else:
		check(rest[0])
