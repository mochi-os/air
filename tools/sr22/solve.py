# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Solves the photos' cameras and the marked points together, before there is a model to match: the shared
# solver (../verify/camera.py) started from the flight manual's three-view (outlines.json, drawing.py), as
# ../f16/solve.py does for the F-16.
#
# usage: python3 -I solve.py OUT.json [--marks FILE] [--only ID,ID] [--without ID,ID] [--fresh yes]
#
# FILE is photos.json. Its `marks` are the photos', by group (marking.md); `names` what each group
# calls a feature by another name than the rest, {group: {name: shared name}}, a * at its end where the shared
# name has no side; `aside` the marks left out of the solve, {photo or *: {name, or the start of names: why}};
# `lenses`, per photo, its focal length in pixels and
# the sigma of its log, from its EXIF, "flying" for one in the air, and "sigma" (pixels) or "distortion" where
# it needs them. OUT holds the cameras (metres, the engine's axes) and the points in inches as [FS, WL, BL], BL
# positive to starboard, with each one's uncertainty.
import json, math, os, sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # small matrices: threads only fight a busy machine
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
sys.dont_write_bytecode = True
import camera  # noqa: E402

INCH = 0.0254
ORIGIN = (145.0, 90.0, 0.0)  # FS, WL, BL of the model's origin (claude/plans/air-sr22.md, the contract)
GEAR = ("contact_", "pant_")  # stand lower in flight than on the ground


def wing(bl):
	"""The middle of the wing's thickness in the front view."""
	return 91.2 + (bl - 110) * 0.074


# Where the three-view has each point, [FS, WL, BL], the right side's for a pair, and how firmly it holds it
# (inches; None leaves that coordinate to the photos). A coordinate no view shows is only a place to begin.
DRAWN = {
	"spinner_tip": ([35.7, 100, 0], [1, 1, 0.1]),
	"windscreen_foot": ([102.8, 113.5, 0], [1.5, 1.5, 0.1]),
	"cap_leading": ([324.2, 159.1, 0], [1, 1, 0.1]),
	"cap_trailing": ([349.0, 162.3, 0], [1.5, 1.5, 0.1]),
	"fin_top_trailing": ([349.5, 164.6, 0], [1, 1, 0.1]),
	"rudder_foot_hinge": ([317.8, 94.1, 0], [1, 1, 0.1]),
	"rudder_foot_trailing": ([337.8, 105.0, 0], [1.5, 1.5, 0.1]),
	"split_aft": ([99.4, 100, 24.4], [1, 1, 1]),
	"window_door_fore_low": ([132.8, 110.1, 24.9], [1, 1, 2]),
	"window_door_fore_top": ([139.8, 129.2, 19.5], [1.5, 1.5, None]),
	"window_door_aft_top": ([165.5, 129.2, 19.5], [1.5, 1.5, None]),
	"window_door_aft_low": ([159.6, 110.1, 24.9], [1, 1, 2]),
	"window_rear_fore_low": ([166.9, 109.8, 24.4], [1, 1, 2]),
	"window_rear_fore_top": ([172.6, 128.2, 19.5], [1.5, 1.5, None]),
	"window_rear_aft": ([200.0, 119.0, 18.7], [1, 2, None]),
	"baggage_fore_low": ([195.0, 86.7, 20.0], [1, 1, None]),
	"baggage_aft_low": ([219.4, 86.7, 15.0], [1, 1, None]),
	"baggage_aft_top": ([219.4, 111.1, 15.0], [1, 1, None]),
	"cuff": ([133.8, wing(130.3), 130.3], [1, 3, 1]),
	"tip_joint_leading": ([136.7, wing(216), 215.9], [1, 3, 1]),
	"tip_joint_trailing": ([167.7, wing(216), 215.9], [1, 3, 1]),
	"tip_aft": ([168.1, wing(229), 228.8], [1, 3, 1.5]),
	"aileron_out": ([169.7, wing(198), 197.8], [1, 3, 1]),
	"aileron_in": ([175.8, wing(143), 143.0], [1, 3, 1]),
	"flap_in": ([187.3, wing(38), 37.4], [1, 3, 1]),
	"fuel_cap": ([154.4, wing(105) + 3.5, 105.2], [1, 3, 1]),
	"fillet_aft": ([197.2, 80.0, 22.4], [2, 3, 2]),
	"tail_tip_leading": ([298.0, 106.2, 76.0], [2, 1.5, 2]),
	"tail_tip_trailing": ([317.5, 106.2, 77.0], [1.5, 1.5, 1.5]),
	"tail_hinge_tip": ([311.2, 106.2, 77.0], [1, 1.5, 2]),
	"inlet_low": ([56.5, 97.2, 13.3], [1.5, 1, 1]),
	"inlet_out": ([57.5, 100.3, 17.8], [2, 1, 1]),
	# the gear: the views disagree on its height, so only its stations and its track hold
	"contact_nose": ([75.0, 53, 0], [1.5, None, 0.5]),
	"contact_main": ([156.5, 53, 63.0], [1.5, None, 2]),
	"pant_nose_aft_top": ([98.9, 60, 0], [1.5, None, None]),
	"pant_nose_aft_low": ([98.3, 57, 0], [1.5, None, None]),
	"pant_main_aft_top": ([178.6, 62, 62.0], [1.5, None, None]),
	"pant_main_aft_low": ([178.0, 58, 62.0], [1.5, None, None]),
	# begun only
	"whip_foot": ([190, 131, 0], [None, None, None]),
	"whip_tip": ([210, 150, 0], [None, None, None]),
	"dome_top": ([160, 137, 0], [None, None, None]),
	"tiedown": ([310, 92, 0], [None, None, 1]),
	"cowl_square": ([106, 91, 25], [None, None, None]),
	"handle_fore": ([148, 101, 25], [None, None, None]),
	"handle_aft": ([158, 101, 25], [None, None, None]),
	"fin_plate": ([332, 150, 1.5], [None, None, 1]),
	"bracket_in": ([178, wing(50) - 7, 50], [None, None, None]),
	"bracket_middle": ([172, wing(125) - 7, 125], [None, None, None]),
	"bracket_out": ([168, wing(175) - 7, 175], [None, None, None]),
	"step_foot": ([204, 74, 20], [None, None, None]),
	"exhaust": ([104, 75, 8], [None, None, None]),
}


def metres(at):
	"""[FS, WL, BL] in inches to the engine's axes: x forward, y up, z starboard."""
	return np.array([(ORIGIN[0] - at[0]) * INCH, (at[1] - ORIGIN[1]) * INCH, at[2] * INCH])


def inches(p):
	return [ORIGIN[0] - p[0] / INCH, p[1] / INCH + ORIGIN[1], p[2] / INCH]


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
	axes, out = np.eye(3), {}
	for whole in sorted(names):
		name = whole.removeprefix("flying_")
		stem = name.removesuffix("_left").removesuffix("_right")
		if stem not in DRAWN:  # a name of the marker's own: it begins where its first camera puts it
			out[whole] = {"priors": [], "value": None}
			continue
		at, held = DRAWN[stem]
		p, left = metres(at), name.endswith("_left")
		rows = [] if left else [(axes[k], float(p[k]), held[k] * INCH) for k in range(3) if held[k] is not None]
		out[whole] = {"priors": rows, "value": p * [1, 1, -1] if left else p}  # a pair is one point: its right side holds it
	return out


def load(catalogue, only=None, without=()):
	files = {e["id"]: e["file"] for e in json.loads((HERE / "references.json").read_text())["references"] if e.get("file")}
	held = json.loads(Path(catalogue).read_text())
	aside, lenses, shared, entries = held.get("aside", {}), held.get("lenses", {}), held.get("names", {}), {}
	for group, marked in sorted(held["marks"].items()):
		for name, entry in marked.items():
			if name == "names":
				continue
			if name in entries:
				raise ValueError(f"{name} is marked in two groups")
			if (only is None or name in only) and name not in without:
				renamed = {}
				for whole, at in entry["marks"].items():
					stem, side = next(((whole[: -len(s)], s) for s in ("_left", "_right") if whole.endswith(s)), (whole, ""))
					new = shared.get(group, {}).get(stem, stem)
					new = new[:-1] if new.endswith("*") else new if new.endswith(("_left", "_right")) else new + side
					if new in renamed:
						raise ValueError(f"{name} has {new} twice")
					renamed[new] = at
				entry["marks"] = renamed
				lens, starts = lenses.get(name, {}), tuple({**aside.get("*", {}), **aside.get(name, {})})
				left = {n for n in renamed if starts and n.startswith(starts)}
				if lens.get("flying"):  # its legs hang: another height than on the ground
					hang = lambda n: "flying_" + n if n.startswith(GEAR) else n  # noqa: E731
					entry["marks"], left = {hang(n): p for n, p in entry["marks"].items()}, {hang(n) for n in left}
				kept = {k: v for k, v in lens.items() if k in ("focal", "sigma", "distortion")}
				entries[name] = kept | entry | {"aside": sorted(left), "size": Image.open(HERE / "references" / files[name]).size, "file": files[name]}
	return entries


def solve(entries, before=None):
	ids, photos, everything = [], [], {}
	for name, entry in entries.items():
		aside = set(entry.get("aside", []))
		marks = {n: tuple(map(float, p)) for n, p in entry["marks"].items() if n not in aside}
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
	args, flags = [], {"--marks": str(HERE / "photos.json")}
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
		at, drawn = p["at"], DRAWN.get(name.removeprefix("flying_").removesuffix("_left").removesuffix("_right"))
		off = ""
		if drawn:  # how far the photos stand from the drawing, where it has a say
			off = "  off the drawing " + " ".join("    -" if h is None else f"{a - b:+5.1f}" for a, b, h in zip(at, *drawn, strict=True))
		spread = " ".join(f"{v:.1f}" for v in p["sigma"])
		print(f"  {name:28} FS {at[0]:7.1f}  WL {at[1]:6.1f}  BL {at[2]:7.1f}  +-{spread}  {len(p['photos'])} photos{'  loose' if p['loose'] else ''}{off}")
	last.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
	main()
