# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Solves the photos' cameras and the marked points together, before there is a model to match: the shared
# solver (../verify/camera.py) started from the cited planform and NASA TP-3355's three-view (facts.json).
#
# usage: python3 -I solve.py OUT.json [--marks DIR] [--only ID,ID] [--without ID,ID] [--fresh yes]
#
# MARKS are references/research/marks/*.json ({photo: {"marks", "edges", "note"}}, marking.md). A photo's
# entry may carry "sigma": pixels, and "distortion": true. references/research/aside.json holds the marks left
# out of the shared solve, {photo: {name: why}} (a part that stands elsewhere in that photo, a doubtful mark);
# lenses.json beside it holds each photo's focal length in pixels and the sigma of its log, from its EXIF.
# Moving surfaces' corners are always left out and triangulated afterwards, photo by photo, on the solved
# cameras. OUT holds the cameras (metres, the engine's axes) and
# the points in inches as [FS, WL, BL], BL positive to starboard, with each one's uncertainty.
import json, math, os, sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # small matrices: threads only fight a busy machine
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
sys.dont_write_bytecode = True
import camera  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
INCH = 0.0254
ORIGIN = (FACTS["datum"]["gravity"]["value"], FACTS["datum"]["waterline"]["value"], 0.0)
MOVING = ("tailplane_", "flaperon_", "slat_", "speedbrake_", "rudder_", "nozzle_end", "hook_", "nose_door", "main_door")
BENDING = ("wingtip_", "launcher_", "horn_", "new_horn_", "new_launcher_")  # stand lower on the ground than in flight
MIDDLE = ("probe_tip", "radome_tip", "radome_top", "radome_bottom", "canopy_foot", "canopy_crown", "bow_top", "glass_aft",
	"receptacle_", "finbase_", "fin_", "cap_", "rudder_", "lip_bottom", "splitter_top", "nozzle_ring_top", "nozzle_ring_bottom",
	"nozzle_end_top", "nozzle_end_bottom", "hook_point", "axle_nose", "contact_nose")


def metres(at):
	"""[FS, WL, BL] in inches to the engine's axes: x forward, y up, z starboard."""
	return np.array([(ORIGIN[0] - at[0]) * INCH, (at[1] - ORIGIN[1]) * INCH, at[2] * INCH])


def inches(p):
	return [ORIGIN[0] - p[0] / INCH, p[1] / INCH + ORIGIN[1], p[2] / INCH]


def middle(name):
	return not name.endswith(("_left", "_right")) and name.startswith(MIDDLE)


def starts():
	"""Rough places to begin from: the drawing's corners, the right side's; none of them holds a point."""
	c = FACTS["drawn"]["corners"]
	fin, ventral = c["side_fin"], c["side_ventral"]
	at = {
		"probe_tip": [-26.7, 97, 0], "radome_tip": [-2, 98, 0], "canopy_foot": [90, 124, 0], "canopy_crown": [150, 144, 0], "glass_aft": [215, 132, 0],
		"finbase_fore": [c["side_fin_base"][0][0], c["side_fin_base"][0][1], 0], "fin_foot_leading": [*fin[0], 0], "fin_tip_leading": [*fin[1], 0], "fin_tip_trailing": [*fin[2], 0],
		"lip_bottom": [155, 65.8, 0], "splitter_top": [155, 86, 0], "nozzle_ring_top": [516, 121, 0], "nozzle_ring_bottom": [516, 79, 0],
		"radome_top": [63, 117, 0], "radome_bottom": [63, 87, 0], "receptacle_fore": [262, 128, 0], "receptacle_aft": [285, 127, 0], "bow_top": [172, 143, 0],
		"strake_fore_right": [100, 105, 24], "strake_wing_right": [263, 99, 51], "shelf_wing_right": [409, 99, 39], "shelf_aft_out_right": [537, 99, 39],
		"nozzle_ring_outer_right": [516, 100, 21], "lip_corner_right": [155, 80, 25], "gunport_fore_left": [190, 112, -34], "gunport_aft_left": [205, 112, -36],
		"ventral_fore_root_right": [ventral[0][0], ventral[0][1], 26], "ventral_fore_tip_right": [ventral[1][0], ventral[1][1], 33], "ventral_aft_tip_right": [ventral[2][0], ventral[2][1], 31],
		"launcher_nose_right": [330, 99, 184], "launcher_tail_right": [420, 99, 184],
		"axle_nose": [150, 32, 0], "axle_main_right": [308, 32, 46], "contact_nose": [150, 24, 0], "contact_main_right": [308, 20, 46],
	}
	return {k: metres(v) for k, v in at.items()}


def priors():
	"""What holds the scale and the frame: cited planform corners, loosely in height, since a wing bends, and
	heights the drawing and the photos agree on from the canopy back to the nozzle. The drawing's nose stands
	about 5 in above the photos' and its fin tip about 4 in below, so neither holds the pitch."""
	span, trailing = FACTS["overall"]["span"]["wing"]["value"] / 2, FACTS["datum"]["gravity"]["value"] + 0.65 * FACTS["wing"]["chord"]["value"]
	root = 2 * FACTS["wing"]["area"]["value"] * 144 / FACTS["overall"]["span"]["wing"]["value"] / (1 + FACTS["wing"]["taper"]["value"])
	tip = root * FACTS["wing"]["taper"]["value"]
	nozzle, top = FACTS["drawn"]["corners"]["side_nozzle"], dict(FACTS["drawn"]["top"])
	held = {
		"wingtip_trailing_right": ([trailing, 99, span], [1.0, 6.0, 1.0]),
		"wingtip_leading_right": ([trailing - tip, 99, span], [1.5, 6.0, 1.0]),
		"probe_tip": ([FACTS["datum"]["probe"]["value"], None, 0], [2.0, None, 0.1]),
		"nozzle_ring_top": ([None, nozzle[0][1], 0], [None, 1.5, 0.1]),
		"nozzle_ring_bottom": ([None, nozzle[3][1], 0], [None, 1.5, 0.1]),
		"glass_aft": ([None, top[210], 0], [None, 1.5, 0.1]),
		"receptacle_fore": ([None, (top[300] + top[320]) / 2, 0], [None, 1.0, 0.1]),
		"receptacle_aft": ([None, (top[320] + top[340]) / 2, 0], [None, 1.0, 0.1]),
	}
	held |= {"parked_" + n: held[n] for n in ("wingtip_trailing_right", "wingtip_leading_right")}
	return held | {n: ([None, FACTS["datum"]["waterline"]["value"], None], [None, 1.5, None]) for n in ("strake_wing_right", "shelf_wing_right", "shelf_aft_out_right")}


def place(task):
	"""camera.solve(), its 192 starting views screened by a few steps each and only the best polished: a
	photo starts in a second or two instead of a minute."""
	points, pixels, centre, width = np.asarray(task[0], float), np.asarray(task[1], float), *task[2:4]

	def residual(c):
		return (camera.project(c, points, centre)[0] - pixels).ravel()

	def valid(c):
		return c[0] > 0 and (camera.project(c, points, centre)[1] > 0).all()

	tried = []
	for guess in camera.starts(points, width):
		if valid(guess):
			c, e = camera.levenberg(residual, guess, range(7), iterations=5, valid=valid)
			tried.append((float(e @ e), len(tried), c))
	best = min((camera.levenberg(residual, c, range(7), iterations=150, valid=valid) for *_, c in sorted(tried)[:6]), key=lambda r: float(r[1] @ r[1]))
	return best[0], best[1].reshape(-1, 2)


def settle(bundle, robustness=10.0, iterations=60):
	"""Bundle.solve()'s own descent with its slopes measured in groups: one camera number of every photo at
	once, one coordinate of every point at once, since no row hangs on two of a group."""
	x = np.zeros(bundle.layout())
	bundle.focal = {k: tuple(bundle.photos[k]["focal"]) if bundle.photos[k].get("focal") else None for k in bundle.camera_slot}
	bundle.band = {k: (bundle.photos[k]["width"] / 2 / math.tan(math.radians(50)), bundle.photos[k]["width"] / 2 / math.tan(math.radians(0.5))) for k in bundle.camera_slot}
	for k, (at, width) in bundle.camera_slot.items():
		x[at : at + width] = bundle.photos[k]["camera"][:width]
	for name, at in bundle.point_slot.items():
		x[at : at + 3] = bundle.known[name]
	slot = lambda n: bundle.point_slot.get(bundle.twin.get(n, n), -1)  # noqa: E731
	photo_of, point_of = [], []  # each row's camera slot and point slot, in residuals()'s order
	_, points = bundle.unpack(x)
	for k, (at, _) in bundle.camera_slot.items():
		for n in bundle.photos[k]["marks"]:
			if n in points:
				photo_of += [at] * 2
				point_of += [slot(n)] * 2
	for n in points:
		rows = sum(1 for *_, s in bundle.points[n]["priors"] if s > 0)
		photo_of += [-1] * rows
		point_of += [slot(n)] * rows
	for at, _ in bundle.camera_slot.values():
		photo_of += [at] * 2
		point_of += [-1] * 2
	photo_of, point_of = np.array(photo_of), np.array(point_of)
	wide = max(w for _, w in bundle.camera_slot.values())
	groups = [(photo_of, [at + j for at, w in bundle.camera_slot.values() if j < w], j) for j in range(wide)]
	groups += [(point_of, [at + j for at in bundle.point_slot.values()], j) for j in range(3)]

	def residual(v):
		return bundle.residuals(v, robustness)

	def valid(v):
		cameras, points = bundle.unpack(v)
		return all(c[0] > 0 and (camera.project(c, np.array([points[n] for n in bundle.photos[i]["marks"] if n in points]), bundle.photos[i]["centre"])[1] > 0).all() for i, c in cameras.items())

	error, damping = residual(x), 1e-3
	if len(error) != len(photo_of):
		raise ValueError("the rows are not the ones residuals() gives")
	for _ in range(iterations):
		J = np.zeros((len(error), len(x)))
		for owner, moved, j in groups:
			step = np.zeros(len(x))
			step[moved] = 1e-6 * np.maximum(1.0, np.abs(x[moved]))
			change = residual(x + step) - error
			rows = np.flatnonzero((owner >= 0) & np.isin(owner + j, moved))
			J[rows, owner[rows] + j] = change[rows] / step[owner[rows] + j]
		A, g, gain = J.T @ J, J.T @ error, 0.0
		while damping < 1e12:
			trial = x - np.linalg.solve(A + damping * (np.diag(np.diag(A)) + 1e-9 * np.eye(len(x))), g)
			if valid(trial):
				after = residual(trial)
				if after @ after < error @ error:
					gain = error @ error - after @ after
					x, error, damping = trial, after, max(damping / 3, 1e-12)
					break
			damping *= 4
		if gain < 1e-10 * max(1.0, error @ error):
			break
	cameras, points = bundle.unpack(x)
	for k, c in cameras.items():
		bundle.photos[k]["camera"] = c
	bundle.known = points


def points_for(names):
	held, begin, axes = priors(), starts(), np.eye(3)
	out = {}
	for name in sorted(names):
		rows = []
		twin = name[:-5] + "_right" if name.endswith("_left") else name
		if name in held:
			at, sigma = held[name]
			p = metres([v or 0 for v in at])
			rows = [(axes[k], float(p[k]), sigma[k] * INCH) for k in range(3) if at[k] is not None]
		elif middle(name):
			rows = [(axes[2], 0.0, 0.1 * INCH)]
		name, whole = name.removeprefix("parked_"), name  # starts as the flying wing's does
		twin = twin.removeprefix("parked_")
		value = begin.get(name)
		if value is None and twin in begin:
			value = begin[twin] * [1, 1, -1]
		if value is None and name.endswith("_right") and name[:-6] + "_left" in begin:
			value = begin[name[:-6] + "_left"] * [1, 1, -1]
		out[whole] = {"priors": rows, "value": value}
	return out


def load(folder, only=None, without=()):
	files = {e["id"]: e["file"] for e in json.loads((HERE / "references.json").read_text())["references"]}
	entries, aside = {}, Path(folder).parent / "aside.json"
	aside = json.loads(aside.read_text()) if aside.exists() else {}
	lenses = Path(folder).parent / "lenses.json"
	lenses = json.loads(lenses.read_text()) if lenses.exists() else {}
	for path in sorted(Path(folder).glob("*.json")):
		for name, entry in json.loads(path.read_text()).items():
			name = name if name in files else "dvids" + name  # some marks give the catalogue's number alone
			if name in entries:
				raise ValueError(f"{name} is marked in two files")
			if (only is None or name in only) and name not in without:
				left = {*entry.get("aside", []), *aside.get(name, {})}
				if path.stem == "ground":  # the wing droops when it carries nothing: its outer part is a separate thing there
					parked = lambda n: "parked_" + n if n.startswith(BENDING) else n  # noqa: E731
					entry["marks"], left = {parked(n): p for n, p in entry["marks"].items()}, {parked(n) for n in left}
				entries[name] = {"focal": lenses.get(name, {}).get("focal")} | entry | {"aside": sorted(left), "size": Image.open(HERE / "references" / files[name]).size, "file": files[name]}
	return entries


def solve(entries, before=None):
	ids, photos, everything = [], [], {}
	for name, entry in entries.items():
		aside = set(entry.get("aside", []))
		marks = {n: tuple(map(float, p)) for n, p in entry["marks"].items() if n not in aside and not n.startswith(MOVING)}
		width, height = entry["size"]
		ids.append(name)
		everything[name] = entry
		photos.append({"centre": (width / 2, height / 2), "width": width, "marks": marks, "camera": np.array(before[name]["camera"]) if before and name in before else None, "distortion": bool(entry.get("distortion")), "sigma": entry.get("sigma", max(1.5, width / 2500)), "focal": entry.get("focal")})
	names = {n for p in photos for n in p["marks"]}
	pairs = [(n, n[:-5] + "_right") for n in sorted(names) if n.endswith("_left")]
	names |= {r for _, r in pairs}
	bundle = camera.Bundle(photos, points_for(names), mirror=(np.diag([1.0, 1.0, -1.0]), pairs))
	camera.solved = place
	missing = bundle.initialise(log=lambda t: None)
	for photo in photos:  # begin at the lens's own focal length, as far off as keeps the size: a camera run off to infinity has no slope to come back by
		if photo.get("focal") and photo["camera"] is not None:
			scale = photo["focal"][0] / photo["camera"][0]
			if abs(math.log(scale)) > 2 * photo["focal"][1]:
				photo["camera"] = np.array([photo["focal"][0], *photo["camera"][1:6], photo["camera"][6] * scale, *photo["camera"][7:]])
	settle(bundle)
	bundle.solve(iterations=2)  # its last steps, and each point's uncertainty
	return ids, photos, bundle, [ids[k] for k in missing]


def report(ids, photos, bundle, missing, log=print):
	misses = bundle.misses()
	out = {"cameras": {}, "points": {}, "misses": {}}
	for k, name in enumerate(ids):
		if name in missing:
			log(f"{name}: not solved, {len(photos[k]['marks'])} marks")
			continue
		c, miss = bundle.cameras[k], misses[k]
		rms = math.sqrt(sum(u * u + v * v for u, v, _ in miss.values()) / len(miss))
		far = float(np.linalg.norm(camera.eye(c)))
		scale = float(np.median([d for *_, d in miss.values()])) / c[0] / INCH
		worst = sorted(miss.items(), key=lambda m: -math.hypot(*m[1][:2]))[:4]
		out["cameras"][name] = {"camera": [float(v) for v in c], "centre": photos[k]["centre"], "rms": rms}
		out["misses"][name] = {n: [round(float(u) * scale, 2), round(float(v) * scale, 2)] for n, (u, v, _) in miss.items()}  # inches, across and down the photo
		log(f"{name}: {len(miss)} marks, rms {rms:.1f} px ({rms * scale:.2f} in), {far:.0f} m off, field {math.degrees(2 * math.atan(photos[k]['width'] / 2 / c[0])):.1f} deg; worst " + ", ".join(f"{n} {math.hypot(u, v) * scale:.1f} in" for n, (u, v, _) in worst))
	for name in sorted(bundle.solved):
		seen = [ids[k] for k in misses if name in misses[k]]
		if not seen and name not in bundle.twin.values():
			continue
		spread = np.sqrt(np.diag(bundle.spread[name])) / INCH if name in bundle.spread else np.zeros(3)
		loose = len(bundle.loose.get(name, []))
		out["points"][name] = {"at": [round(float(v), 2) for v in inches(bundle.solved[name])], "sigma": [round(float(v), 2) for v in spread], "photos": seen, "loose": loose}
	return out


def main():
	args, flags = [], {"--marks": str(HERE / "references" / "research" / "marks")}
	rest = iter(sys.argv[1:])
	for a in rest:
		if a.startswith("--"):
			flags[a] = next(rest)
		else:
			args.append(a)
	entries = load(flags["--marks"], set(flags["--only"].split(",")) if "--only" in flags else None, set(flags.get("--without", "").split(",")))
	last = Path(args[0])  # begin at the last run's cameras, unless --fresh yes
	before = json.loads(last.read_text())["cameras"] if last.exists() and "--fresh" not in flags else None
	out = report(*solve(entries, before))
	for name, p in out["points"].items():
		if name.endswith("_left") and name[:-5] + "_right" in out["points"]:
			continue
		print(f"  {name:28} FS {p['at'][0]:7.1f}  WL {p['at'][1]:6.1f}  BL {p['at'][2]:7.1f}  +-{p['sigma'][0]:.1f} {p['sigma'][1]:.1f} {p['sigma'][2]:.1f}  {len(p['photos'])} photos{'  loose' if p['loose'] else ''}")
	Path(args[0]).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
	main()
