# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Panel lines marked by hand in solved photos, cast onto the model at rest.
# Each line is marked as a polyline of a few pixels in the photo that shows it
# most clearly: its corners, and enough points between them to follow a curve,
# never every wobble of a valley. Every two pixels along it is cast onto the
# model posed as the photo has it, and carried to the model at rest through the
# triangle it meets (the same corners' weights on the same triangle unposed),
# so a line marked on a deflected flap or a bent wing lands where the part
# rests. A line marked again in another photo ("also", its mirror twin's where
# "mirrored") is cast the same way and measured against the first: how far
# each of its points lies from it, in the frame's units.
#
# usage: python3 -I lines.py CATALOGUE MODEL.glb POINTS.json CAMERAS.json MARKS.json OUT.json [--sheets DIR] [--charts DIR]
#        [--views DIR [--known FACTS]]
#
# MARKS.json: {"lines": [{"name", "photo", "pixels": [[x, y], ...], "mirror": true if the jet carries its mirror
# image too, "also": [{"photo", "pixels", "mirrored": true if these mark the mirror twin}]}]}. OUT.json: each line
# with "points" (the frame's coordinates at rest, a point at least every SPACING units and at every marked
# pixel), "nodes" (the parts it lies on), "missed" (samples off the model), "jumps" (where one sample lies
# more than JUMP units from the last: the line ran over an edge onto something behind) and each "also"'s
# "median" and "largest" distance and how many of its samples were measured. --sheets draws each line on its
# photo (marked red) and on each also-photo (its marks red, the line cast from the first photo green);
# --charts draws every line on the charts rectify.py lays (CHARTS/<chart>/lines.json and mosaic.png); --views
# draws every photo the marks use, whole, with every cast line it sees (green, a point hidden behind the model
# left out), its own marks (red) and, with --known, the lines the facts already hold (blue).
import json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))   # run with -I, which leaves the script's own folder off the path
import camera as cam  # noqa: E402
import model as mod  # noqa: E402

STEP = 2.0      # pixels between samples along a marked polyline
SPACING = 2.0   # the frame's units between kept points along a cast line
JUMP = 3.0      # the frame's units one step may move before it counts as running onto something behind


def meet(triangles, origin, direction):
	# The nearest triangle ahead along a ray: (index, u, v) with the point
	# a + u (b - a) + v (c - a), or None
	a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
	e1, e2 = b - a, c - a
	p = np.cross(direction, e2)
	det = (e1 * p).sum(1)
	ok = np.abs(det) > 1e-12
	inverse = np.where(ok, 1 / np.where(ok, det, 1), 0)
	s = origin - a
	u = (s * p).sum(1) * inverse
	q = np.cross(s, e1)
	v = (q * direction).sum(1) * inverse
	t = (e2 * q).sum(1) * inverse
	good = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)
	if not good.any():
		return None
	i = int(np.flatnonzero(good)[np.argmin(t[good])])
	return i, float(u[i]), float(v[i])


class Sight:
	# One solved photo: the model posed as the photo shows it, and each
	# posed triangle's place at rest beside it
	def __init__(self, catalogue, model, points, cameras, photo):
		self.frame = mod.Frame(catalogue["frame"])
		entry = {c["photo"]: c for c in cameras}[photo]
		self.camera = np.array(entry["camera"], float)
		self.centre = np.array(entry["size"], float) / 2
		posed = mod.pose(mod.joints(points) if "joints" in points else {}, entry.get("pose", {}))
		moved, rest = model.parts(posed), model.parts()
		names = [n for n in moved if n in rest and len(moved[n]) == len(rest[n])]
		self.posed = np.concatenate([moved[n] for n in names])
		self.rest = np.concatenate([rest[n] for n in names])
		self.names = names
		self.node = np.concatenate([np.full(len(moved[n]), i) for i, n in enumerate(names)])
		# each triangle's box in the photo's pixels, those in front of the camera only
		flat, depth = cam.project(self.camera, self.posed.reshape(-1, 3), self.centre)
		flat, depth = flat.reshape(-1, 3, 2), depth.reshape(-1, 3)
		self.ahead = (depth > 0).all(1)
		self.low, self.high = flat.min(1), flat.max(1)

	def cast(self, pixel):
		# (the frame's coordinates at rest, the part's name) where the pixel's
		# sight line meets the model, or None
		pixel = np.asarray(pixel, float)
		pick = np.flatnonzero(self.ahead & (self.low <= pixel + 1).all(1) & (self.high >= pixel - 1).all(1))
		if not len(pick):
			return None
		found = meet(self.posed[pick], cam.eye(self.camera), cam.ray(self.camera, pixel, self.centre))
		if found is None:
			return None
		i, u, v = found
		a, b, c = self.rest[pick[i]]
		return self.frame.source(a + u * (b - a) + v * (c - a)), self.names[self.node[pick[i]]]

	def facing(self, pixel):
		# The rest normal (model frame) of the triangle the pixel meets, or None
		pixel = np.asarray(pixel, float)
		pick = np.flatnonzero(self.ahead & (self.low <= pixel + 1).all(1) & (self.high >= pixel - 1).all(1))
		found = meet(self.posed[pick], cam.eye(self.camera), cam.ray(self.camera, pixel, self.centre)) if len(pick) else None
		if found is None:
			return None
		a, b, c = self.rest[pick[found[0]]]
		n = np.cross(b - a, c - a)
		return n / max(np.linalg.norm(n), 1e-12)

	def project(self, coordinates):
		# The pixels of points in the frame's coordinates, on the model at rest
		# (a line drawn back into the photo it was marked in, or another)
		return cam.project(self.camera, self.frame.model(np.asarray(coordinates, float)), self.centre)[0]


def samples(pixels, step=STEP):
	# Points every `step` pixels along a polyline, every marked pixel among
	# them: (points (N, 2), the index of each marked pixel among them)
	pixels = np.asarray(pixels, float)
	out, marks = [pixels[0]], [0]
	for a, b in zip(pixels, pixels[1:]):
		n = max(1, int(np.ceil(np.linalg.norm(b - a) / step)))
		out += [a + (b - a) * k / n for k in range(1, n + 1)]
		marks.append(len(out) - 1)
	return np.array(out), marks


def trace(sight, pixels, mirrored=False):
	# A marked polyline cast every STEP pixels: (points (N, 3) or None for a
	# sample off the model, each sample's part or None, the marked pixels'
	# indices among the samples, their normals at rest); a mirror twin's
	# points carried back across the mirror
	at, marks = samples(pixels)
	points, nodes, normals = [], [], []
	for p in at:
		hit = sight.cast(p)
		points.append(None if hit is None else np.asarray(hit[0], float))
		nodes.append(None if hit is None else hit[1])
		normals.append(sight.facing(p) if hit is not None else None)
	if mirrored:
		k = sight.frame.mirror
		for p in points:
			if p is not None:
				p[k] = -p[k]
	return points, nodes, marks, normals


def kept(points, marks, spacing=SPACING, jump=JUMP):
	# The cast samples a line keeps: every marked pixel's and one at least
	# every `spacing` between, and the jumps (index, distance) where one
	# sample lies more than `jump` from the last found
	out, jumps, last, since = [], [], None, 0.0
	marked = set(marks)
	for i, p in enumerate(points):
		if p is None:
			continue
		if last is not None:
			d = float(np.linalg.norm(p - points[last]))
			if d > jump:
				jumps.append((i, round(d, 2)))
			since += d
		if last is None or i in marked or since >= spacing or i == len(points) - 1:
			out.append(p)
			since = 0.0
		last = i
	return out, jumps


def distances(points, line):
	# Each point's distance from a polyline
	line = np.asarray(line, float)
	if len(line) < 2:
		return np.linalg.norm(np.asarray(points, float)[:, None] - line[None], axis=2).min(1)
	a, b = line[:-1], line[1:]
	d = b - a
	out = []
	for p in np.asarray(points, float):
		t = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
		out.append(np.linalg.norm(a + t[:, None] * d - p, axis=1).min())
	return np.array(out)


def run(catalogue, model, points, cameras, marks):
	# Every marked line cast and checked: the OUT document
	sights = {}

	def sight(photo):
		if photo not in sights:
			sights[photo] = Sight(catalogue, model, points, cameras, photo)
		return sights[photo]

	out = []
	for line in marks["lines"]:
		s = sight(line["photo"])
		cast, nodes, marked, normals = trace(s, line["pixels"])
		chosen, jumps = kept(cast, marked)
		entry = {"name": line["name"], "photo": line["photo"], "pixels": line["pixels"], "mirror": bool(line.get("mirror")),
			"points": [[round(float(v), 2) for v in p] for p in chosen], "nodes": sorted({n for n in nodes if n}),
			"missed": sum(p is None for p in cast), "samples": len(cast), "jumps": jumps,
			"facing": [None if n is None else [round(float(v), 3) for v in n] for n, p in zip(normals, cast) if p is not None][::4]}
		checks = []
		for other in line.get("also", []):
			o = sight(other["photo"])
			theirs, _, _, _ = trace(o, other["pixels"], other.get("mirrored", False))
			found = [p for p in theirs if p is not None]
			d = distances(found, chosen) if found and chosen else np.array([])
			checks.append({"photo": other["photo"], "mirrored": bool(other.get("mirrored")), "count": int(len(d)),
				"median": round(float(np.median(d)), 2) if len(d) else None, "largest": round(float(d.max()), 2) if len(d) else None})
		if checks:
			entry["also"] = checks
		out.append(entry)
	return {"lines": out}, sights


def sheets(document, marks, sights, catalogue, folder, root):
	# Each line drawn on its photo, and on each also-photo with the line cast
	# from the first drawn back into it (green)
	from PIL import Image, ImageDraw
	folder = Path(folder)
	folder.mkdir(parents=True, exist_ok=True)
	photos = catalogue["photos"]

	def crop(photo, drawn):
		image = Image.open(Path(root) / photos[photo]["file"]).convert("RGB")
		every = np.concatenate([np.asarray(p, float) for p, _ in drawn if len(p)])
		x0, y0 = np.maximum(every.min(0) - 120, 0)
		x1, y1 = np.minimum(every.max(0) + 120, image.size)
		piece = image.crop((int(x0), int(y0), int(x1), int(y1)))
		zoom = max(1.0, min(3.0, 900 / max(piece.size)))
		piece = piece.resize((int(piece.width * zoom), int(piece.height * zoom)))
		pen = ImageDraw.Draw(piece)
		for p, colour in drawn:
			q = [((x - x0) * zoom, (y - y0) * zoom) for x, y in np.asarray(p, float)]
			if len(q) > 1:
				pen.line(q, fill=colour, width=1)
			if colour == (255, 0, 0):
				for x, y in q:
					pen.ellipse((x - 3, y - 3, x + 3, y + 3), outline=colour)
		return piece

	given = {m["name"]: m for m in marks["lines"]}
	for line in document["lines"]:
		mark = given[line["name"]]
		pieces = [crop(line["photo"], [(mark["pixels"], (255, 0, 0))])]
		for other in mark.get("also", []):
			back = np.asarray(line["points"], float)
			if other.get("mirrored"):
				back = back.copy()
				back[:, sights[other["photo"]].frame.mirror] *= -1
			pieces.append(crop(other["photo"], [(other["pixels"], (255, 0, 0)), (sights[other["photo"]].project(back), (0, 255, 0))]))
		width = sum(p.width for p in pieces) + 10 * (len(pieces) - 1)
		sheet = Image.new("RGB", (width, max(p.height for p in pieces)), (0, 0, 0))
		x = 0
		for p in pieces:
			sheet.paste(p, (x, 0))
			x += p.width + 10
		sheet.save(folder / f"{line['name']}.jpg", quality=90)


def known(facts):
	# The panel lines the facts already hold, cast by hand (layout.panels
	# lines, mirrored and their mirror images): [points (N, 3)]
	p = json.loads(Path(facts).read_text())["layout"]["panels"]
	out = [np.asarray(line, float) for line in p.get("lines", []) + p.get("mirrored", [])]
	for line in p.get("mirrored", []):
		twin = np.asarray(line, float).copy()
		twin[:, 2] *= -1
		out.append(twin)
	return out


def visible(sight, points, far=1.5):
	# The pixels of the points the photo sees (the sight line through each
	# meets the model within `far` of it), each run of seen points apart
	pixels = sight.project(points)
	runs, run = [], []
	for p, q in zip(points, pixels):
		hit = sight.cast(q)
		if hit is not None and np.linalg.norm(np.asarray(hit[0]) - p) < far:
			run.append(q)
		elif run:
			runs.append(run)
			run = []
	if run:
		runs.append(run)
	return runs


def views(document, marks, sights, catalogue, root, folder, given=()):
	# Every photo the marks use, whole, with the lines the facts hold (blue),
	# every cast line it sees (green) and its own marks (red)
	from PIL import Image, ImageDraw
	folder = Path(folder)
	folder.mkdir(parents=True, exist_ok=True)
	used = {}
	for m in marks["lines"]:
		used.setdefault(m["photo"], []).append(m["pixels"])
		for other in m.get("also", []):
			used.setdefault(other["photo"], []).append(other["pixels"])
	lines = [np.asarray(line["points"], float) for line in document["lines"]]
	for line in document["lines"]:
		if line["mirror"]:
			twin = np.asarray(line["points"], float).copy()
			twin[:, 2] *= -1
			lines.append(twin)
	for photo, drawn in used.items():
		sight = sights[photo]
		image = Image.open(Path(root) / catalogue["photos"][photo]["file"]).convert("RGB")
		pen = ImageDraw.Draw(image)
		for points, colour in [(p, (60, 120, 255)) for p in given] + [(p, (0, 255, 0)) for p in lines]:
			for run in visible(sight, points):
				if len(run) > 1:
					pen.line([tuple(q) for q in run], fill=colour, width=2)
		for pixels in drawn:
			pen.line([tuple(q) for q in pixels], fill=(255, 0, 0), width=1)
		image.save(folder / f"{photo}.jpg", quality=88)


def charts(document, folder, out):
	# Every line on the rectified charts (rectify.py): each point on the chart
	# whose view its triangle faces most squarely
	from PIL import Image, ImageDraw
	out = Path(out)
	out.mkdir(parents=True, exist_ok=True)
	for chart in sorted(p for p in Path(folder).iterdir() if (p / "lines.json").exists()):
		grid = json.loads((chart / "lines.json").read_text())["grid"]
		grid = eval(grid) if isinstance(grid, str) else grid   # noqa: S307 - written by charts.py as a dict's repr
		o, r, d, normal = (np.asarray(grid[k], float) for k in ("origin", "right", "down", "normal"))
		image = Image.open(chart / "mosaic.png").convert("RGB")
		pen = ImageDraw.Draw(image)
		for line in document["lines"]:
			copies = [np.asarray(line["points"], float)]
			if line["mirror"]:
				twin = copies[0].copy()
				twin[:, 2] *= -1
				copies.append(twin)
			for points in copies:
				px = np.stack([((points - o) @ r) / (r @ r), ((points - o) @ d) / (d @ d)], 1)
				pen.line([tuple(p) for p in px], fill=(255, 60, 60), width=2)
				pen.text(tuple(px[len(px) // 2]), line["name"], fill=(255, 255, 0))
		image.save(out / f"{chart.name}.jpg", quality=85)


def main():
	args = sys.argv[1:]
	options = {}
	for flag in ("--sheets", "--charts", "--views", "--known"):
		if flag in args:
			i = args.index(flag)
			options[flag] = args[i + 1]
			del args[i: i + 2]
	catalogue_path, model_path, points_path, cameras_path, marks_path, out_path = args
	catalogue = json.loads(Path(catalogue_path).read_text())
	marks = json.loads(Path(marks_path).read_text())
	document, sights = run(catalogue, mod.Model(model_path), json.loads(Path(points_path).read_text()),
		json.loads(Path(cameras_path).read_text()), marks)
	Path(out_path).write_text(json.dumps(document, indent=1))
	for line in document["lines"]:
		checks = "  ".join(f"{c['photo']}{' (mirror)' if c['mirrored'] else ''} median {c['median']} largest {c['largest']} ({c['count']})"
			for c in line.get("also", []))
		flags = (f"  missed {line['missed']}/{line['samples']}" if line["missed"] else "") + (f"  jumps {line['jumps']}" if line["jumps"] else "")
		print(f"{line['name']:36s} {len(line['points']):4d} points on {','.join(line['nodes'])}{flags}  {checks}")
	if "--sheets" in options:
		sheets(document, marks, sights, catalogue, options["--sheets"], Path(catalogue_path).parent / "references")
	if "--charts" in options:
		charts(document, options["--charts"], Path(options.get("--sheets", Path(out_path).parent)) / "charts")
	if "--views" in options:
		views(document, marks, sights, catalogue, Path(catalogue_path).parent / "references", options["--views"],
			known(options["--known"]) if "--known" in options else ())


if __name__ == "__main__":
	main()
