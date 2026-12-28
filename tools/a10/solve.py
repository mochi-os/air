# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Solves the photos' cameras and the marked points together, before there is a model to match: the shared solver
# (../verify/camera.py) started from the cited planform, pylons and three-views (facts.json).
#
# usage: python3 -I solve.py OUT.json [--marks DIR] [--only ID,ID] [--without ID,ID] [--fresh yes]
#
# MARKS are references/research/marks/<photo>.json (marking.md). A photo's entry may carry "sigma": pixels, and
# "distortion": true. references/research/aside.json holds the marks left out of the shared solve,
# {photo: {name: why}} (a doubtful mark, a part that stands elsewhere in that photo). Each photo's focal length in
# pixels comes from its own record of the lens and the sensor's pitch. Moving surfaces' corners are always left out and
# triangulated afterwards on the solved cameras. OUT holds the cameras (metres, the engine's axes) and the points in
# inches as [FS, WL, BL], BL positive to starboard, with each one's uncertainty.
import json, math, os, sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # small matrices: threads only fight a busy machine
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
sys.dont_write_bytecode = True
import camera  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
FACTS = json.loads((HERE / "facts.json").read_text())
INCH = 0.0254
ORIGIN = tuple(FACTS["datum"]["origin"]["value"])
MOVING = ("aileron_", "tab_", "elevator_", "rudder_tab", "fin_tip_aft", "fin_low_aft")
BENDING = ("tip_", "boom_")  # stand lower on the ground than in flight
LEGS = ("contact_",)
MIDDLE = ("receptacle_", "glass_foot", "bow_top", "canopy_", "mast_", "tail_eye", "tail_stub", "nose_tip")
UNPAIRED = ("scoop_fore", "scoop_aft", "hole_upper", "hole_lower", "star", "lamp_fore", "lamp_aft", "vent")  # not placed alike on the two sides: each side a point of its own
WIDE = 30  # a lens this short or shorter, in mm, has its bending of straight lines solved too
PITCH = {"NIKON Z 8": 230.13, "NIKON Z 7_2": 230.13, "NIKON Z 9": 230.13, "NIKON D850": 230.13, "NIKON Z 6": 168.31, "NIKON Z 6_2": 168.31,
	"NIKON Z6_3": 168.98, "NIKON D800": 204.84, "NIKON D500": 236.09}  # pixels to a millimetre of sensor, each camera's own record


def metres(at):
	"""[FS, WL, BL] in inches to the engine's axes: x forward, y up, z starboard."""
	return np.array([(ORIGIN[0] - at[0]) * INCH, (at[1] - ORIGIN[1]) * INCH, at[2] * INCH])


def inches(p):
	return [ORIGIN[0] - p[0] / INCH, p[1] / INCH + ORIGIN[1], p[2] / INCH]


def middle(name):
	return not name.endswith(("_left", "_right")) and name.startswith(MIDDLE)


def pylon(number):
	"""A pylon's lower front corner as cited, [FS, WL, BL]."""
	p = FACTS["pylons"]["corners"]["value"][str(min(number, 12 - number))]
	return [p[0], p[2], p[1] * (1 if number > 6 else -1)]


def wing(b, share):
	"""The wing's plan at a buttline: the station of a share of its chord."""
	w = FACTS["wing"]
	root, tip, crank, half = w["root"]["value"], w["tip"]["value"], w["crank"]["value"], w["span"]["value"] / 2
	chord = root if b <= crank else root + (tip - root) * (b - crank) / (half - crank)
	return w["spar"]["value"] + (share - 0.58) * chord


def starts():
	"""Rough places to begin from, off the three-views; the right side's. None of them holds a point."""
	at = {
		"muzzle": [124, 72.5, 0], "nose_tip": [130, 88, 0], "receptacle_fore": [146, 104, 0], "receptacle_aft": [172, 108, 0], "glass_foot": [186, 114, 0],
		"bow_top": [226, 148, 0], "canopy_crown": [240, 148, 0], "canopy_aft": [300, 135, 0], "mast_fore": [352, 146, 0], "mast_aft": [366, 146, 0],
		"tail_eye": [765, 98, 0], "tail_stub": [763, 80, 0], "belly_mast_fore": [640, 58, 0],
		"disc_right": [140, 90, 12], "bow_foot_right": [236, 120, 22], "window_fore_right": [192, 116, 12], "window_low_right": [228, 121, 21], "window_top_right": [222, 142, 12],
		"scoop_fore_right": [300, 122, 23], "scoop_aft_right": [345, 116, 26], "hole_upper_right": [280, 122, 22], "hole_lower_right": [310, 114, 26], "star_right": [320, 104, 26.4],
		"lamp_fore_right": [268, 88, 26.4], "lamp_aft_right": [280, 88, 26.4], "strake_fore_right": [325, 72, 26], "strake_low_right": [352, 58, 32], "strake_aft_right": [385, 55, 36],
		"vent_right": [560, 82, 24], "pod_nose_right": [353, 68, 103], "pod_tail_right": [505, 72, 103], "slat_in_right": [392, 74, 27], "slat_out_right": [392, 74, 86],
		"step_fore_right": [396, 76, 114], "tip_fore_right": [417, 100, 325], "tip_aft_right": [496, 100, 344], "tip_disc_right": [420, 98, 340], "tip_light_right": [450, 100, 345],
		"boom_tip_right": [385, 98, 318], "boom_root_right": [415, 98, 318],
		"flap_in_trailing_right": [513, 78, 40], "flap_break_trailing_right": [513, 80, 108], "flap_out_trailing_right": [508, 88, 194],
		"spinner_right": [530, 122, 56.6], "core_end_top_right": [641, 130, 56.6], "core_end_bottom_right": [641, 105, 56.6],
		"fin_tip_fore_right": [693, 170, 113], "fin_low_right": [700, 56.5, 113], "fin_low_fore_right": [669, 68, 113], "rudder_top_right": [721, 177, 113], "rudder_low_right": [731, 66, 113],
		"rod_fore_right": [712, 76, 118], "tail_in_fore_right": [678, 84, 17], "tail_out_fore_right": [678, 84, 110],
		"axle_nose": [241.4, 13.5, 13], "axle_main_right": [455.7, 16.6, 103.4], "contact_nose": [241.4, 2.3, 13], "contact_main_right": [455.7, 2.3, 103.4],
	}
	at |= {f"pylon_{n}_fore": pylon(n) for n in range(1, 12)}
	at |= {f"pylon_{n}_aft": [pylon(n)[0] + 78, pylon(n)[1] + 5, pylon(n)[2]] for n in range(1, 12)}
	return {k: metres(v) for k, v in at.items()}


def priors():
	"""What holds the scale and the frame: the wing's cited plan, loosely in height since a wing bends; the pylons'
	cited corners; the nose, the gun, the nacelles' and the fins' cited places; the hubs. Not the fins' height: figure 1
	draws their tops some 6 in above where fifteen photos meet."""
	half, root, tip = FACTS["wing"]["span"]["value"] / 2, FACTS["wing"]["root"]["value"], FACTS["wing"]["tip"]["value"]
	held = {
		"tip_aft_right": ([wing(half, 1.0), None, half], [2.0, None, 1.0]),
		"flap_in_trailing_right": ([wing(40, 1.0), None, None], [1.0, None, None]),
		"flap_break_trailing_right": ([wing(108, 1.0), None, None], [1.0, None, None]),
		"nose_tip": ([FACTS["datum"]["nose"]["value"], None, 0], [1.0, None, 0.1]),
		"muzzle": ([FACTS["datum"]["muzzle"]["value"], None, None], [2.0, None, None]),
		"tail_eye": ([FACTS["datum"]["tail"]["value"], None, None], [3.0, None, None]), "tail_stub": ([FACTS["datum"]["tail"]["value"], None, None], [3.0, None, None]),   # the views from astern look along them
		"spinner_right": ([None, None, FACTS["nacelle"]["middle"]["value"]], [None, None, 1.0]),
		"fin_low_fore_right": ([None, None, FACTS["fin"]["apart"]["value"] / 2], [None, None, 2.0]),
	}
	for n in range(1, 12):
		held[f"pylon_{n}_fore"] = (pylon(n), [1.0, 1.0, 0.6] if 2 < n < 10 else [1.0, 3.0, 0.8])
	# the hubs as the three-view stands them on the ground, the only cited heights well forward; the marked middle is the face the photo sees
	held["axle_nose"] = ([241.4, 13.5, 12.0], [1.5, 1.0, 3.0])
	for side, word in ((1, "right"), (-1, "left")):
		held[f"axle_main_{word}"] = ([455.7, 16.6, 107.5 * side], [1.5, 1.0, 1.5])
	return held | {"parked_" + n: held[n] for n in ("tip_aft_right",)}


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
		if name in held:
			at, sigma = held[name]
			p = metres([v or 0 for v in at])
			rows = [(axes[k], float(p[[0, 1, 2][k]]), sigma[k] * INCH) for k in range(3) if at[k] is not None]
		elif middle(name):
			rows = [(axes[2], 0.0, 0.1 * INCH)]
		plain = name.removeprefix("parked_")  # starts as the flying wing's does
		value = begin.get(plain)
		if value is None and plain.endswith("_left"):
			value = begin.get(plain[:-5] + "_right")
			value = None if value is None else value * [1, 1, -1]
		out[name] = {"priors": rows, "value": value}
	return out


def lens(path):
	"""A photo's focal length in its own pixels and the sigma of its log: a crop keeps the sensor's pixels."""
	record = Image.open(path).getexif()
	length, pitch = record.get_ifd(0x8769).get(0x920A), PITCH.get(str(record.get(0x110)).strip("\0 "))
	return (float(length) * pitch, 0.03) if length and pitch else None


def load(folder, only=None, without=()):
	research = Path(folder).parent
	aside = json.loads((research / "aside.json").read_text()) if (research / "aside.json").exists() else {}
	entries = {}
	for path in sorted(Path(folder).glob("*.json")):
		name, entry = path.stem, json.loads(path.read_text())
		if (only is not None and name not in only) or name in without:
			continue
		photo = HERE / "references" / "photos" / f"{name}.jpg"
		left = {*entry.get("doubt", {}), *aside.get(name, {})} - set(entry.get("sure", []))
		if any(n.startswith("contact_") for n in entry["marks"]) and not entry.get("flying"):
			parked = lambda n: "parked_" + n if n.startswith(BENDING) else n  # noqa: E731
			entry["marks"], left = {parked(n): p for n, p in entry["marks"].items()}, {parked(n) for n in left}
		apart = lambda n: n[:-5] + "starboard" if n.endswith("_right") and n[:-6] in UNPAIRED else n[:-4] + "port" if n.endswith("_left") and n[:-5] in UNPAIRED else n  # noqa: E731
		entry["marks"], left = {apart(n): p for n, p in entry["marks"].items()}, {apart(n) for n in left}
		length = Image.open(photo).getexif().get_ifd(0x8769).get(0x920A)
		entry.setdefault("distortion", bool(length and float(length) <= WIDE))
		entries[name] = {"focal": lens(photo)} | entry | {"aside": sorted(left), "size": Image.open(photo).size}
	return entries


def solve(entries, before=None):
	ids, photos = [], []
	for name, entry in entries.items():
		aside = set(entry["aside"])
		marks = {n: tuple(map(float, p)) for n, p in entry["marks"].items() if n not in aside and not n.startswith(MOVING + LEGS)}
		width, height = entry["size"]
		ids.append(name)
		photos.append({"centre": (width / 2, height / 2), "width": width, "marks": marks, "camera": np.array(before[name]["camera"]) if before and name in before else None, "distortion": bool(entry.get("distortion")), "sigma": entry.get("sigma", max(1.5, width / 2500)), "focal": entry.get("focal")})
	names = {n for p in photos for n in p["marks"]}
	pairs = [(n, n[:-5] + "_right") for n in sorted(names) if n.endswith("_left")]
	for n in range(1, 6):  # the pylons are pairs by number
		pairs += [(f"pylon_{n}_{end}", f"pylon_{12 - n}_{end}") for end in ("fore", "aft") if f"pylon_{n}_{end}" in names]
	names |= {r for _, r in pairs}
	bundle = camera.Bundle(photos, points_for(names), mirror=(np.diag([1.0, 1.0, -1.0]), pairs))
	camera.solved = place
	missing = bundle.initialise(log=lambda t: None)
	for photo in photos:  # begin at the lens's own focal length, as far off as keeps the size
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
