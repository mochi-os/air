# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for rectify.py: solved photos laid onto charts of the skin at rest.
# Its steps that need no Blender (lookup(), window(), registered(), sample())
# are read out of the file and run here, on charts made up as arrays; the
# whole run renders in Blender a slab of skin with its top at WL 105, a flap
# beside it that the photos' pose slides up, a post and a turned block
# standing on it and a glass cover over it, photographed from above and from
# low down.
#
# usage: python3 -I test_rectify.py
import ast, json, math, re, subprocess, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import camera as cam  # noqa: E402
import model as mod  # noqa: E402
from test_verify import JET, box, glb  # noqa: E402

FRAME = mod.Frame(JET)
INCH = 0.0254


class Matrix(np.ndarray):
	# Just enough of mathutils.Matrix for rectify.py's GLTF, without Blender
	def __new__(cls, rows):
		return np.asarray(rows, float).view(cls)

	def transposed(self):
		return np.asarray(self).T


def steps():
	# rectify.py's constants and the steps that need no Blender, read out of
	# the file (it runs its main() in Blender as it is loaded)
	tree = ast.parse((HERE / "rectify.py").read_text())
	names = {"GLTF", "FACING", "MARGIN", "MOVED"}
	kept = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in ("lookup", "window", "registered", "sample"))
		or (isinstance(n, ast.Assign) and {t.id for t in n.targets if isinstance(t, ast.Name)} & names)]
	space = {"np": np, "cam": cam, "Matrix": Matrix}
	exec(compile(ast.Module(body=kept, type_ignores=[]), str(HERE / "rectify.py"), "exec"), space)
	return SimpleNamespace(**{k: space[k] for k in ("lookup", "window", "registered", "sample", *names)})


rectify = steps()
GLTF = np.asarray(rectify.GLTF)


def chart(rows=120, columns=80, outline=True, swell=True):
	# A top chart's places at rest at 2 px/in: row r at station 420.25 + r / 2,
	# column c at buttline -19.75 + c / 2, the skin over rows 10..109 and
	# columns 8..71 (NaN elsewhere) or the whole chart, its top at WL 105,
	# with a swell so that no two pixels hold the same place
	r, c = np.mgrid[0:rows, 0:columns].astype(float)
	height = 105 + (np.sin(r / 9) + np.cos(c / 7) if swell else 0 * r)
	rest = np.stack([420.25 + r / 2, height, -19.75 + c / 2], -1)
	if outline:
		rest[~((r >= 10) & (r < 110) & (c >= 8) & (c < 72))] = np.nan
	return rest.astype(np.float32)


def render(rest, row, column, height, width):
	# What Blender's render of a window shows: the chart's places from (row,
	# column) on, as glTF positions in Blender's frame, alpha 1 on the model
	# and 0 off it
	places = rest[row:row + height, column:column + width]
	out = np.zeros((height, width, 4), np.float32)
	on = np.isfinite(places[..., 0])
	out[on, :3] = FRAME.model(places[on]) @ GLTF.T
	out[on, 3] = 1
	return out


def flat():
	# The chart's skin flat at WL 105, and its normals straight up in the
	# glTF frame, as main() keeps them
	rest = chart(swell=False)
	normals = np.zeros(rest.shape, np.float16)
	normals[..., 1] = 1
	return rest, normals


def overhead(station, buttline, height=25.4, focal=1000.0):
	# A camera straight above the skin at (station, buttline), looking down:
	# 25.4 m up at 1000 px, a photo pixel spans an inch, the photo's x along
	# the buttlines and its y along the stations
	position = FRAME.model([station, 105 + height / INCH, buttline])
	return cam.looking(position, position - [0, height, 0], focal)


class LookupTest(unittest.TestCase):
	def test_a_schedule_is_linear_between_its_keys_and_held_past_them(self):
		keys = [[-1, -0.5], [0, 0], [2, 1]]
		self.assertEqual(rectify.lookup(keys, -3), -0.5)
		self.assertEqual(rectify.lookup(keys, 5), 1)
		self.assertAlmostEqual(rectify.lookup(keys, -0.5), -0.25)
		self.assertAlmostEqual(rectify.lookup(keys, 1), 0.5)

	def test_a_bends_schedule_gives_its_turn_and_its_slide(self):
		got = rectify.lookup([[0, 0, 0], [1, 0.2, 0.05]], 0.5)
		self.assertIsInstance(got, tuple)
		np.testing.assert_allclose(got, (0.1, 0.025))

	def test_poses_blender_as_the_checks_pose_the_model(self):
		# model.py's lookup() poses the checks' copy of the model: the charts'
		# poses must be the same
		for keys in ([[-1, -0.5], [0, 0], [2, 1]], [[0, 0, 0], [0.5, 0.3, 0.01], [1, 0.2, 0.05]]):
			for x in (-2, -1, -0.3, 0, 0.25, 0.7, 1, 1.5, 3):
				self.assertEqual(rectify.lookup(keys, x), mod.lookup(keys, x), (keys, x))


class SampleTest(unittest.TestCase):
	# A photo whose brightness rises 0.01 a pixel rightward and 0.003 a pixel
	# downward; pixel (column i, row j) has its centre at (i + 0.5, j + 0.5)
	def setUp(self):
		j, i = np.mgrid[0:12, 0:16].astype(np.float32)
		self.grey = 0.01 * i + 0.003 * j

	def test_a_pixels_centre_reads_its_own_brightness(self):
		pixels = np.array([[i + 0.5, j + 0.5] for j in range(11) for i in range(15)])
		np.testing.assert_allclose(rectify.sample(self.grey, pixels), [self.grey[j, i] for j in range(11) for i in range(15)], atol=1e-6)

	def test_between_centres_the_brightness_is_interpolated(self):
		pixels = np.random.default_rng(3).uniform([0.5, 0.5], [15.49, 11.49], (200, 2))
		np.testing.assert_allclose(rectify.sample(self.grey, pixels), 0.01 * (pixels[:, 0] - 0.5) + 0.003 * (pixels[:, 1] - 0.5), atol=1e-6)

	def test_off_the_photo_or_past_its_outer_centres_is_nan(self):
		# a 16 x 12 photo interpolates from the first pixel's centre (0.5) up to
		# but not including the last one's (15.5 across, 11.5 down)
		pixels = np.array([[0.49, 5], [0.5, 5], [15.49, 5], [15.5, 5], [7, 0.49], [7, 0.5], [7, 11.49], [7, 11.5],
			[-3, 5], [40, 5], [7, -3], [7, 40], [np.nan, np.nan], [np.inf, 5]])
		got = rectify.sample(self.grey, pixels)
		self.assertEqual(list(np.isfinite(got)), [False, True, True, False, False, True, True, False, False, False, False, False, False, False])


class WindowTest(unittest.TestCase):
	# The chart pixels a photo sees: a 20 x 16 photo from straight above,
	# each of its pixels an inch, so it sees 20 in of buttline and 16 in of
	# station round where it stands
	SIZE = [20, 16]
	CENTRE = np.array(SIZE, float) / 2

	def window(self, camera, rest=None, normals=None):
		flat_rest, flat_normals = flat()
		rest = flat_rest if rest is None else rest
		return rectify.window(FRAME, rest, flat_normals if normals is None else normals, camera, self.CENTRE, self.SIZE)

	def test_the_window_frames_the_pixels_the_photo_sees_with_a_margin(self):
		# above BL 0.1, station 450.1: the photo's x 0..20 is BL -9.9..10.1,
		# columns 20..59; its y 0..16 is stations 442.1..458.1, rows 44..75
		m = rectify.MARGIN
		self.assertGreater(m, 0)
		self.assertEqual(self.window(overhead(450.1, 0.1)), (44 - m, 76 + m, 20 - m, 60 + m))

	def test_the_margin_stops_at_the_charts_edges(self):
		m = rectify.MARGIN
		# above BL -12.4, station 432.1: BL -22.4..-2.4 (the skin from column 8
		# up to 34), stations 424.1..440.1 (the skin from row 10 up to 39)
		self.assertEqual(self.window(overhead(432.1, -12.4)), (0, 40 + m, 0, 35 + m))
		# above BL 12.1, station 470.1: columns 44 up to the skin's last, 71;
		# rows 84 up to its last, 109
		self.assertEqual(self.window(overhead(470.1, 12.1)), (84 - m, 120, 44 - m, 80))

	def test_a_photo_that_sees_none_of_the_skin_has_no_window(self):
		self.assertIsNotNone(self.window(overhead(450.1, 0.1)))
		# standing past each of the photo's four edges in turn: off its top,
		# its bottom, its left and its right
		for station, buttline in ((520.0, 0.1), (380.0, 0.1), (450.1, 40.0), (450.1, -40.0)):
			self.assertIsNone(self.window(overhead(station, buttline)), (station, buttline))
		# and a chart with no skin on it
		self.assertIsNone(self.window(overhead(450.1, 0.1), rest=np.full((120, 80, 3), np.nan, np.float32)))

	def test_skin_behind_the_camera_is_not_seen(self):
		# looking straight up from above the skin: the skin projects into the
		# photo turned about, behind the lens, and faces the camera
		down = overhead(450.1, 0.1)
		position = cam.eye(down)
		up = cam.looking(position, position + [0, 25.4, 0], 1000.0)
		self.assertIsNotNone(self.window(down))
		self.assertIsNone(self.window(up))

	def test_skin_seen_at_a_glance_under_facing_is_not_seen(self):
		# from 100 m off, aimed at the skin's middle from `rise` (the sine of
		# its elevation) above its plane: the skin faces the camera by about
		# that much
		self.assertGreater(rectify.FACING, 0.13)
		self.assertLess(rectify.FACING, 0.17)
		target = FRAME.model([450.0, 105.0, 0.0])
		for rise, seen in ((0.13, False), (0.17, True)):
			camera = cam.looking(target + 100 * np.array([math.sqrt(1 - rise ** 2), rise, 0.0]), target, 20000.0)
			got = rectify.window(FRAME, *flat(), camera, np.array([200.0, 200.0]), [400, 400])
			self.assertEqual(got is not None, seen, rise)

	def test_skin_turned_from_the_camera_is_not_seen(self):
		# the same skin with its normals turned down, as the underside's are
		rest, normals = flat()
		self.assertIsNone(self.window(overhead(450.1, 0.1), normals=-normals))


def where(*arguments):
	# registered()'s offset, its miss aside
	return rectify.registered(*arguments)[0]


class RegisteredTest(unittest.TestCase):
	# Blender renders a window cut from the chart at (row, column) up to a
	# pixel off either way; registered() finds where it lies by its places,
	# and how far they miss the chart's there

	def test_a_render_within_a_pixel_meets_the_chart_and_one_two_pixels_off_misses_by_a_pixel(self):
		# at 2 px/in a render where it was cut, or one pixel off, meets the
		# chart's places at its best offset; one two pixels off misses by a
		# whole pixel at best, past the half pixel main() refuses
		rest = chart()
		for dy, dx in ((0, 0), (1, 0), (-1, 1)):
			self.assertLess(rectify.registered(FRAME, render(rest, 40 + dy, 30 + dx, 30, 30), rest, 40, 30)[1], 0.01, (dy, dx))
		for dy, dx in ((2, 0), (0, 2), (2, 2), (-2, 1)):
			self.assertGreater(rectify.registered(FRAME, render(rest, 40 + dy, 30 + dx, 30, 30), rest, 40, 30)[1], 0.25, (dy, dx))
		# nothing on the model: no miss
		shown = render(rest, 40, 30, 20, 20)
		shown[..., 3] = 0
		self.assertEqual(rectify.registered(FRAME, shown, rest, 40, 30), ((40, 30), 0.0))

	def test_a_render_a_pixel_off_either_way_is_registered_where_it_lies(self):
		rest = chart()
		for row, column in ((40, 30), (5, 4)):   # inside the skin, and across its outline
			for dy in (-1, 0, 1):
				for dx in (-1, 0, 1):
					got = where(FRAME, render(rest, row + dy, column + dx, 30, 30), rest, row, column)
					self.assertEqual(got, (row + dy, column + dx), (row, column, dy, dx))

	def test_a_render_showing_nothing_on_the_model_stays_where_it_was_cut(self):
		rest = chart()
		shown = render(rest, 41, 31, 20, 20)
		self.assertEqual(where(FRAME, shown, rest, 40, 30), (41, 31))
		# alpha at a half or under is off the model
		shown[..., 3] = 0.5
		self.assertEqual(where(FRAME, shown, rest, 40, 30), (40, 30))
		shown[..., 3] = 0
		self.assertEqual(where(FRAME, shown, rest, 40, 30), (40, 30))

	def test_a_part_shown_where_the_chart_has_no_skin_is_left_out_of_the_match(self):
		# a window cut across the skin's corner whose render shows a part (the
		# gear, lowered) in the air beside it, where the chart at rest is NaN:
		# a quarter of the window
		rest = chart()
		shown = render(rest, 5, 4, 30, 30)
		air = shown[..., 3] == 0
		self.assertGreater(air.mean(), 0.2)
		shown[air, :3] = FRAME.model([440.0, 98.0, -14.0]) @ GLTF.T
		shown[air, 3] = 1
		self.assertEqual(where(FRAME, shown, rest, 4, 3), (5, 4))

	def test_a_window_at_the_charts_edge_is_matched_on_the_chart_alone(self):
		# skin to the chart's edges: a window at the top left corner and one at
		# the bottom right, where the one-pixel-on trials reach past the chart
		rest = chart(outline=False)
		self.assertEqual(where(FRAME, render(rest, 0, 0, 30, 30), rest, 0, 0), (0, 0))
		self.assertEqual(where(FRAME, render(rest, 90, 50, 30, 30), rest, 90, 50), (90, 50))
		self.assertEqual(where(FRAME, render(rest, 89, 49, 31, 31), rest, 90, 50), (89, 49))


# The run in Blender: a slab of skin 1 x 0.82 m, its top at WL 105, a flap
# 0.2 m beyond its x = 0.5 m edge that a slide joint raises 0.1 m, a post
# standing on it, a block turned 30 degrees toward +x, and a glass cover
# floating over it; charts of the top and the bottom at 2 px/in

SIZE = [240, 180]
POST = (np.array([-0.05, 0.0, -0.25]), np.array([0.05, 0.2, -0.15]))
BLOCK = (np.array([-0.1, -0.02, -0.1]), np.array([0.1, 0.02, 0.1]))   # in its own frame
TURN = mod.rotation([0, 0, 1], -math.radians(30))   # the block's top faces +x
CENTRE = np.array([-0.3, 0.06, 0.0])   # where the block's middle stands
GLASS = (np.array([-0.1, 0.02, 0.1]), np.array([0.1, 0.08, 0.3]))
RAISE = 0.1   # metres: the flap's slide at drive 1
CAMERAS = {
	"above": ((0.55, 1.6, 0.05), (0.25, 0.0, -0.05), 380.0, {"flap": 1}),
	"unnamed": ((0.0, 1.6, 0.0), (0.0, 0.0, 0.0), 380.0, {}),
	"away": ((0.0, 1.5, 0.0), (0.0, 1.5, 5.0), 380.0, {}),
	"lifted": ((0.2, 1.5, 0.35), (0.45, 0.0, 0.0), 380.0, {"flap": 0.5}),
	"low": ((3.0, 0.3, 0.0), (-0.3, 0.05, 0.0), 900.0, {}),
}
NAMED = ["lifted", "above", "low", "away"]   # the photos the run is given, in its order
TOP = {"name": "top", "normal": [0, 1, 0], "up": [-1, 0, 0], "box": [[420, 480], [95, 115], [-20, 20]], "scale": 2}
BOTTOM = {"name": "bottom", "normal": [0, -1, 0], "up": [-1, 0, 0], "box": [[420, 480], [95, 115], [-20, 20]], "scale": 2}


def brightness(pixels, size):
	# The test photos' brightness at photo pixels: a ramp rising rightward
	# and downward, which bilinear sampling reproduces exactly
	pixels = np.asarray(pixels, float)
	return 0.05 + 0.9 * (0.7 * pixels[..., 0] / size[0] + 0.3 * pixels[..., 1] / size[1])


def photo(path, size):
	# A 16-bit grey photo of the ramp, each pixel the ramp at its centre
	j, i = np.mgrid[0:size[1], 0:size[0]] + 0.5
	path.parent.mkdir(parents=True, exist_ok=True)
	Image.fromarray(np.round(brightness(np.stack([i, j], -1), size) * 65535).astype(np.uint16)).save(path)


def blocked(start, end, lo, hi, turn=np.eye(3), centre=np.zeros(3)):
	# Whether each segment start -> end (N, 3) passes through the box lo..hi,
	# the box turned by `turn` and moved to `centre`
	a, b = (start - centre) @ turn, (end - centre) @ turn
	d = b - a
	with np.errstate(divide="ignore", invalid="ignore"):
		t0, t1 = (lo - a) / d, (hi - a) / d
	near, far = np.minimum(t0, t1).max(1), np.maximum(t0, t1).min(1)
	return (near <= far) & (far >= 0) & (near <= 1)


def rectified(folder, names):
	# rectify.py run in Blender over the files in folder: (exit code, what it printed)
	done = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE / "rectify.py"), "--",
		*(str(folder / n) for n in ("catalogue.json", "model.glb", "points.json", "cameras.json", "charts.json", "charts")), *names],
		capture_output=True, text=True, timeout=600, cwd=folder)
	return done.returncode, done.stdout + done.stderr


def grid(spec):
	# Each chart pixel's source coordinates at the box's middle depth (rows, columns, 3)
	columns, rows = spec["size"]
	r, c = np.mgrid[0:rows, 0:columns]
	return np.array(spec["origin"]) + c[..., None] * np.array(spec["right"]) + r[..., None] * np.array(spec["down"])


class RunTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		root = cls.root = Path(cls.folder.name)
		v, f = box(*BLOCK)
		glb(root / "model.glb", [
			{"name": "skin", "mesh": box((-0.5, -0.1, -0.41), (0.5, 0.0, 0.41))},
			{"name": "flap", "translation": (0.5, 0, 0), "mesh": box((0, -0.05, -0.3), (0.2, 0.0, 0.3))},
			{"name": "post", "mesh": box(*POST)},
			{"name": "block", "mesh": (v @ TURN.T + CENTRE, f)},
			{"name": "glass", "mesh": box(*GLASS), "material": "glass"},
		])
		(root / "points.json").write_text(json.dumps({"joints": {"flap": {"motion": "slide", "axis": [0, 1, 0], "drive": "flap", "keys": [[0, 0], [1, RAISE]]}}}))
		(root / "catalogue.json").write_text(json.dumps({"frame": JET}))
		cls.cameras = {}
		entries = []
		for name, (eye, target, focal, pose) in CAMERAS.items():
			camera = cam.looking(np.array(eye, float), np.array(target, float), focal)
			cls.cameras[name] = camera
			entries.append({"photo": name, "file": f"photos/{name}.png", "size": SIZE, "camera": list(camera), "pose": pose})
			if name != "unnamed":   # never read: the run is not given it
				photo(root / "references" / "photos" / f"{name}.png", SIZE)
		(root / "cameras.json").write_text(json.dumps(entries))
		(root / "charts.json").write_text(json.dumps({"charts": [TOP, BOTTOM]}))
		cls.code, cls.printed = rectified(root, NAMED)
		if cls.code:
			raise RuntimeError(cls.printed[-4000:])
		out = root / "charts"
		cls.grids = {c: json.loads((out / c / "chart.json").read_text()) for c in ("top", "bottom")}
		cls.places = {c: np.load(out / c / "place.npy") for c in ("top", "bottom")}
		cls.laid = {(c, p.stem): dict(np.load(p)) for c in ("top", "bottom") for p in (out / c).glob("*.npz")}

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def seen(self, name):
		# A photo's npz on the top chart, at full chart size: grey, facing and
		# reach, NaN outside its window
		d = self.laid[("top", name)]
		x0, y0 = (int(v) for v in d["origin"])
		h, w = d["grey"].shape
		out = {}
		for key in ("grey", "facing", "reach"):
			full = np.full(self.places["top"].shape[:2], np.nan, np.float32)
			full[y0:y0 + h, x0:x0 + w] = d[key]
			out[key] = full
		return out

	def surfaces(self):
		# The top chart's pixels on each surface at rest, by their places
		place = self.places["top"]
		station, height, buttline = place[..., 0], place[..., 1], place[..., 2]
		on = np.isfinite(height)
		skin = on & (np.abs(height - 105) < 0.01) & (station > 436.32)
		flap = on & (np.abs(height - 105) < 0.01) & (station < 436.31)
		post = on & (np.abs(height - (105 + POST[1][1] / INCH)) < 0.01)
		return SimpleNamespace(on=on, skin=skin, flap=flap, post=post, block=on & ~skin & ~flap & ~post)

	def projected(self, name, places):
		# Where places (source, (N, 3)) fall in a photo, and its eye
		camera = self.cameras[name]
		return cam.project(camera, FRAME.model(places), np.array(SIZE, float) / 2)[0], cam.eye(camera)

	def test_the_chart_frames_its_box_at_its_scale(self):
		# looking down with the nose up the chart: right is toward BL +, a
		# pixel down half an inch aft; 40 in across and 60 down at 2 px/in,
		# the top left pixel's centre a quarter inch in from the box's corner
		top = self.grids["top"]
		self.assertEqual(top["size"], [80, 120])
		np.testing.assert_allclose(top["origin"], [420.25, 105.0, -19.75], atol=1e-4)
		np.testing.assert_allclose(top["right"], [0, 0, 0.5], atol=1e-6)
		np.testing.assert_allclose(top["down"], [0.5, 0, 0], atol=1e-6)
		self.assertEqual((top["normal"], top["scale"]), ([0.0, 1.0, 0.0], 2))
		# and from below, right is toward BL -
		bottom = self.grids["bottom"]
		self.assertEqual(bottom["size"], [80, 120])
		np.testing.assert_allclose(bottom["origin"], [420.25, 105.0, 19.75], atol=1e-4)
		np.testing.assert_allclose(bottom["right"], [0, 0, -0.5], atol=1e-6)

	def test_each_chart_pixel_holds_the_skin_it_shows_at_rest(self):
		for name, depth in (("top", 1), ("bottom", 1)):
			place, at = self.places[name], grid(self.grids[name])
			on = np.isfinite(place[..., 0])
			self.assertGreater(on.sum(), 4000, name)
			# each place lies on its pixel's centre, up to its depth
			miss = (place - at)[on]
			np.testing.assert_allclose(np.delete(miss, depth, 1), 0, atol=0.01, err_msg=name)
			# and the chart is NaN wherever its pixel's centre misses the model
			station, buttline = at[..., 0], at[..., 2]
			flap = (station > 428.45) & (station < 436.3) & (np.abs(buttline) < 11.8)
			model = ((station > 436.32) & (station < 475.68) & (np.abs(buttline) < 16.14)) | flap
			off = ~((station > 428.0) & (station < 476.0) & (np.abs(buttline) < 16.5))
			self.assertTrue(on[model].all(), name)
			self.assertFalse(on[off].any(), name)
		# the top's places: WL 105 on the skin, 112.87 on the post's top; the
		# bottom's on the slab's underside, WL 101.06, and the flap's, 103.03
		top, bottom = self.places["top"], self.places["bottom"]
		at = grid(self.grids["top"])
		post = (at[..., 0] > 454.1) & (at[..., 0] < 457.9) & (at[..., 2] > -9.8) & (at[..., 2] < -5.95)
		np.testing.assert_allclose(top[post][:, 1], 105 + POST[1][1] / INCH, atol=0.01)
		self.assertEqual(int(post.sum()), 8 * 8)
		skin = self.surfaces().skin
		self.assertGreater(skin.sum(), 3000)
		heights = sorted(set(np.round(bottom[np.isfinite(bottom[..., 1])][:, 1], 2)))
		self.assertEqual(heights, [round(105 - 0.1 / INCH, 2), round(105 - 0.05 / INCH, 2)])

	def test_glass_is_left_out_of_every_render(self):
		# the chart and the photo see through the glass to the skin under it
		at = grid(self.grids["top"])
		under = (at[..., 0] > 452.2) & (at[..., 0] < 459.8) & (at[..., 2] > 4.0) & (at[..., 2] < 11.8)
		self.assertEqual(int(under.sum()), 16 * 16)
		np.testing.assert_allclose(self.places["top"][under][:, 1], 105, atol=0.01)
		self.assertTrue(np.isfinite(self.seen("above")["grey"][under]).all())

	def test_a_photo_lays_its_brightness_where_its_camera_sees_each_pixels_skin(self):
		# every pixel laid off a still part holds the photo's brightness where
		# the camera sees its place: a pixel out reads 0.008 off
		on = self.surfaces()
		for name in ("above", "lifted"):
			grey = self.seen(name)["grey"]
			kept = np.isfinite(grey) & ~on.flap
			self.assertGreater(kept.sum(), 2000, name)
			pixels, _ = self.projected(name, self.places["top"][kept])
			np.testing.assert_allclose(grey[kept], brightness(pixels, SIZE), atol=0.0006, err_msg=name)

	def test_the_skin_the_photo_sees_is_laid(self):
		# every pixel of skin the photo sees squarely, with nothing between it
		# and the camera, is laid: all of it inside the photo bar a pixel's rim
		on = self.surfaces()
		grey = self.seen("above")["grey"]
		place = self.places["top"]
		pixels, eye = self.projected("above", place[on.skin])
		inside = (pixels[:, 0] > 2) & (pixels[:, 1] > 2) & (pixels[:, 0] < SIZE[0] - 2) & (pixels[:, 1] < SIZE[1] - 2)
		points = FRAME.model(place[on.skin])
		eyes = np.broadcast_to(eye, points.shape)
		grown = 0.02
		flap = (np.array([0.5, RAISE - 0.05, -0.3]), np.array([0.7, RAISE, 0.3]))   # slid up, as the photo poses it
		clear = ~blocked(points, eyes, POST[0] - grown, POST[1] + grown) & ~blocked(points, eyes, flap[0] - grown, flap[1] + grown) & \
			~blocked(points, eyes, BLOCK[0] - grown, BLOCK[1] + grown, TURN, CENTRE)
		self.assertGreater((inside & clear).sum(), 2000)
		self.assertTrue(np.isfinite(grey[on.skin][inside & clear]).all())

	def test_skin_hidden_from_the_camera_behind_a_part_is_left_out(self):
		# the post stands between the camera and a strip of skin behind it
		on = self.surfaces()
		grey = self.seen("above")["grey"]
		place = self.places["top"]
		points = FRAME.model(place[on.skin])
		_, eye = self.projected("above", place[on.skin])
		shrunk = 0.015
		hidden = blocked(points, np.broadcast_to(eye, points.shape), POST[0] + shrunk, POST[1] - shrunk)
		self.assertGreater(hidden.sum(), 25)
		self.assertFalse(np.isfinite(grey[on.skin][hidden]).any())

	def test_the_photo_lays_how_squarely_it_sees_each_pixel_and_how_many_of_its_pixels_each_spans(self):
		on = self.surfaces()
		laid = self.seen("above")
		place = self.places["top"]
		kept = np.isfinite(laid["grey"]) & on.skin
		# inside the skin, its neighbours each way on the skin too
		interior = kept & np.roll(kept, -1, 0) & np.roll(kept, -1, 1) & np.roll(kept, 1, 0) & np.roll(kept, 1, 1)
		interior[-1, :] = interior[:, -1] = interior[0, :] = interior[:, 0] = False
		self.assertGreater(interior.sum(), 2000)
		points = FRAME.model(place[interior])
		_, eye = self.projected("above", place[interior])
		towards = eye - points
		np.testing.assert_allclose(laid["facing"][interior], towards[:, 1] / np.linalg.norm(towards, axis=1), atol=0.002)
		rows, columns = np.nonzero(interior)
		here, _ = self.projected("above", place[rows, columns])
		reach = np.zeros(len(rows))
		for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
			there, _ = self.projected("above", place[rows + dy, columns + dx])
			reach = np.maximum(reach, np.linalg.norm(there - here, axis=1))
		self.assertGreater(reach.min(), 2.0)
		np.testing.assert_allclose(laid["reach"][interior], reach, atol=0.01)

	def test_a_part_posed_further_from_its_rest_than_moved_is_left_out(self):
		# the flap slid up 0.1 m (3.9 in) in one photo is left out; slid 0.05 m
		# (2.0 in) in the other, it is laid, from where the camera sees it
		self.assertGreater(rectify.MOVED, 0.05 / INCH)
		self.assertLess(rectify.MOVED, RAISE / INCH)
		on = self.surfaces()
		above, lifted = self.seen("above")["grey"], self.seen("lifted")["grey"]
		pixels, _ = self.projected("above", self.places["top"][on.flap])
		inside = (pixels[:, 0] > 2) & (pixels[:, 1] > 2) & (pixels[:, 0] < SIZE[0] - 2) & (pixels[:, 1] < SIZE[1] - 2)
		self.assertGreater(inside.sum(), 100)
		self.assertFalse(np.isfinite(above[on.flap]).any())
		kept = np.isfinite(lifted) & on.flap
		self.assertGreater(kept.sum(), 500)
		posed = self.places["top"][kept] + [0, 0.05 / INCH, 0]
		pixels, _ = self.projected("lifted", posed)
		np.testing.assert_allclose(lifted[kept], brightness(pixels, SIZE), atol=0.0006)

	def test_skin_seen_at_a_glance_is_left_out(self):
		# from low down the skin faces the camera by 0.09-0.12, under FACING,
		# the block's top, turned toward it, by 0.55: only the block is laid
		on = self.surfaces()
		grey = self.seen("low")["grey"]
		self.assertGreater(np.isfinite(grey[on.block]).sum(), 150)
		place = self.places["top"]
		pixels, _ = self.projected("low", place[on.skin])
		inside = (pixels[:, 0] > 2) & (pixels[:, 1] > 2) & (pixels[:, 0] < SIZE[0] - 2) & (pixels[:, 1] < SIZE[1] - 2)
		self.assertGreater(inside.sum(), 1000)
		self.assertFalse(np.isfinite(grey[on.skin | on.post | on.flap]).any())

	def test_only_the_photos_named_are_laid_in_the_order_given(self):
		self.assertEqual(sorted(self.laid), [("top", "above"), ("top", "lifted"), ("top", "low")])
		order = [m[1] for m in re.finditer(r"^(\w+) on top: ", self.printed, re.M)]
		self.assertEqual(order, ["lifted", "above", "low"])

	def test_a_chart_the_camera_stands_behind_is_not_laid(self):
		# every camera stands above the slab: none lays the bottom chart
		self.assertFalse([k for k in self.laid if k[0] == "bottom"])


class PastTest(unittest.TestCase):
	# A slab tilted to rise 1.5 in per inch of buttline, wider than a top
	# chart at 1 px/in, photographed from above with the whole chart in view:
	# its window is the whole chart. Slid up 1.5 in as one photo poses it, its
	# render's places match the chart's best one column on (the slope carries
	# the rise a column along), a column past the chart's right edge, and miss
	# them by the column's inch there: refused as a match past half a pixel
	# before it would run past the chart
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.runs = {}
		for lift in (0, 1):
			root = Path(cls.folder.name) / str(lift)
			root.mkdir()
			v, f = box((-0.45, -0.02, -0.3), (0.5, 0.0, 0.3))
			v[:, 1] += 1.5 * v[:, 2]
			glb(root / "model.glb", [{"name": "slope", "mesh": (v, f)}])
			(root / "points.json").write_text(json.dumps({"joints": {"slope": {"motion": "slide", "axis": [0, 1, 0], "drive": "lift", "keys": [[0, 0], [1, 1.5 * INCH]]}}}))
			(root / "catalogue.json").write_text(json.dumps({"frame": JET}))
			camera = cam.looking(np.array([0.0, 1.2, -1.2]), np.zeros(3), 400.0)
			(root / "cameras.json").write_text(json.dumps([{"photo": "tilted", "file": "tilted.png", "size": [480, 360], "camera": list(camera), "pose": {"lift": lift}}]))
			photo(root / "references" / "tilted.png", [480, 360])
			(root / "charts.json").write_text(json.dumps({"charts": [{"name": "top", "normal": [0, 1, 0], "up": [-1, 0, 0], "box": [[440, 470], [80, 130], [-10, 10]], "scale": 1}]}))
			cls.runs[lift] = (root, *rectified(root, []))

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_a_window_the_size_of_the_chart_at_rest_lies_on_it(self):
		root, code, printed = self.runs[0]
		self.assertEqual(code, 0, printed[-3000:])
		laid = np.load(root / "charts" / "top" / "tilted.npz")
		self.assertEqual(list(laid["origin"]), [0, 0])
		self.assertEqual(laid["grey"].shape, (30, 20))
		self.assertTrue(np.isfinite(laid["grey"]).all())

	def test_its_last_row_and_column_reach_as_far_as_the_rest(self):
		# the slab's even slope lands every chart pixel about as far from its
		# neighbours in the photo; its last row and column, and the corner
		# with no neighbour after it, read the same (forward steps alone read
		# the last column at about half and the corner at 0)
		root, code, printed = self.runs[0]
		reach = np.load(root / "charts" / "top" / "tilted.npz")["reach"].astype(float)
		middle = float(np.median(reach))
		self.assertGreater(middle, 1.0)
		for name, edge in (("last row", reach[-1]), ("last column", reach[:, -1]), ("corner", reach[-1:, -1])):
			self.assertTrue(np.all(np.abs(edge / middle - 1) < 0.15), (name, edge, middle))

	def test_a_render_its_pose_pulls_a_pixel_off_is_refused(self):
		root, code, printed = self.runs[1]
		self.assertNotEqual(code, 0)
		self.assertIn("tilted on top: the window's render misses the chart's places by 1.00 at best, past half a pixel (0.50), at (0, 1) for its cut at (0, 0)", printed)
		self.assertFalse((root / "charts" / "top" / "tilted.npz").exists())


class BelowTest(unittest.TestCase):
	# A level slab at WL 105 seen from 0.25 m over it (WL 114.8) and 1.2 m
	# off, on a top chart whose box reaches WL 160: the box's middle (WL 120)
	# stands above the camera, which still sees the skin, and it is laid
	# (skipped as "behind the chart's middle", it laid nothing)
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		root = cls.root = Path(cls.folder.name)
		glb(root / "model.glb", [{"name": "level", "mesh": box((-0.45, -0.02, -0.3), (0.5, 0.0, 0.3))}])
		(root / "points.json").write_text(json.dumps({"joints": {}}))
		(root / "catalogue.json").write_text(json.dumps({"frame": JET}))
		camera = cam.looking(np.array([0.0, 0.25, -1.2]), np.zeros(3), 400.0)
		(root / "cameras.json").write_text(json.dumps([{"photo": "low", "file": "low.png", "size": [480, 360], "camera": list(camera), "pose": {}}]))
		photo(root / "references" / "low.png", [480, 360])
		(root / "charts.json").write_text(json.dumps({"charts": [{"name": "top", "normal": [0, 1, 0], "up": [-1, 0, 0], "box": [[440, 470], [80, 160], [-10, 10]], "scale": 1}]}))
		cls.code, cls.printed = rectified(root, [])

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_a_camera_under_the_boxs_middle_but_over_the_skin_is_laid(self):
		self.assertEqual(self.code, 0, self.printed[-3000:])
		laid = self.root / "charts" / "top" / "low.npz"
		self.assertTrue(laid.exists(), self.printed[-2000:])
		self.assertGreater(int(np.isfinite(np.load(laid)["grey"]).sum()), 100)


class MissedTest(unittest.TestCase):
	# A level slab, its window the whole chart at 1 px/in, lifted 1 in as its
	# photo poses it: no offset within a pixel brings its places onto the
	# chart's, which they miss by the inch at best, past half a pixel, and the
	# photo is refused rather than laid where the best of nine fell
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.runs = {}
		for lift in (0, 1):
			root = Path(cls.folder.name) / str(lift)
			root.mkdir()
			glb(root / "model.glb", [{"name": "level", "mesh": box((-0.45, -0.02, -0.3), (0.5, 0.0, 0.3))}])
			(root / "points.json").write_text(json.dumps({"joints": {"level": {"motion": "slide", "axis": [0, 1, 0], "drive": "lift", "keys": [[0, 0], [1, INCH]]}}}))
			(root / "catalogue.json").write_text(json.dumps({"frame": JET}))
			camera = cam.looking(np.array([0.0, 1.2, -1.2]), np.zeros(3), 400.0)
			(root / "cameras.json").write_text(json.dumps([{"photo": "level", "file": "level.png", "size": [480, 360], "camera": list(camera), "pose": {"lift": lift}}]))
			photo(root / "references" / "level.png", [480, 360])
			(root / "charts.json").write_text(json.dumps({"charts": [{"name": "top", "normal": [0, 1, 0], "up": [-1, 0, 0], "box": [[440, 470], [80, 130], [-10, 10]], "scale": 1}]}))
			cls.runs[lift] = (root, *rectified(root, []))

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_at_rest_it_is_laid(self):
		root, code, printed = self.runs[0]
		self.assertEqual(code, 0, printed[-3000:])
		self.assertTrue((root / "charts" / "top" / "level.npz").exists())

	def test_lifted_past_half_a_pixel_it_is_refused(self):
		root, code, printed = self.runs[1]
		self.assertNotEqual(code, 0)
		self.assertIn("level on top: the window's render misses the chart's places by 1.00 at best, past half a pixel (0.50)", printed)
		self.assertFalse((root / "charts" / "top" / "level.npz").exists())


if __name__ == "__main__":
	unittest.main()
