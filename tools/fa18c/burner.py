# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The sheet the afterburner's parts draw (layout.burner finish), in plain
# numpy: their colour, and how brightly each glows in reheat. The engine
# lights the whole finish with one glow (engine.ts), which the glow's sheet
# shares out: the flameholder's rings and the liner by them bright, the
# turbine behind them dark.
#
# Across, the sheet is a sixth of a turn round the engine's axis, repeated
# round it, so 60 deg, which holds two of the flameholder's twelve panels;
# but a blade or a strut lies on it by its own width. Down, it is cut into
# bands, a part each (BANDS). build.py lays each face on it by place().
import math

import numpy as np

WIDTH, HEIGHT = 512, 1024
TURN = math.radians(60)
# each part's rows, first and last, from the top: the pipe's run by station,
# the outer ring's panels by radius, the rest by the share of their own width
BANDS = {"liner": (4, 500), "ring": (512, 632), "gutter": (644, 700), "lobe": (712, 768), "blade": (780, 860), "cone": (872, 968), "strut": (980, 996), "dark": (1004, 1020)}
TILES = 8   # the blades' band's, across: each a blade, lighter or darker than the next


def place(band, across, down):
	# A point's place on the sheet, (u, v) in Blender's sense, v up: `across`
	# in turns of the sheet's width, `down` its share of the band from its
	# first row to its last
	first, last = BANDS[band]
	return across, 1 - (first + (last - first) * down) / HEIGHT


def linear(colour):
	c = np.asarray(colour, float) / 255
	return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def encoded(values):
	v = np.clip(values, 0, 1)
	return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055)


def smooth(edge0, edge1, x):
	t = np.clip((x - edge0) / (edge1 - edge0), 0, 1)
	return t * t * (3 - 2 * t)


def mottle(seed, height, width, cells):
	# Smooth noise, 0 to 1, repeating across: a grid of values, eased between
	grid = np.random.default_rng(seed).random((cells[0] + 1, cells[1]))
	y, x = np.linspace(0, cells[0], height, endpoint=False), np.linspace(0, cells[1], width, endpoint=False)
	i, j = y.astype(int), x.astype(int)
	fy, fx = smooth(0, 1, y - i)[:, None], smooth(0, 1, x - j)[None]
	k = (j + 1) % cells[1]
	return (grid[i][:, j] * (1 - fx) + grid[i][:, k] * fx) * (1 - fy) + (grid[i + 1][:, j] * (1 - fx) + grid[i + 1][:, k] * fx) * fy


def sheet(burner, run):
	# The colour and the glow, (HEIGHT, WIDTH, 3) and (HEIGHT, WIDTH), linear,
	# rows from the top. `burner` is layout.burner; `run` the stations the
	# liner's band runs between, from the nozzle forward
	finish, holder, turbine = burner["finish"], burner["holder"], burner["turbine"]
	glow_ = finish["glow"]
	colour, glow = np.zeros((HEIGHT, WIDTH, 3)), np.zeros((HEIGHT, WIDTH))
	stations, shares = np.array(finish["shade"], float)[::-1].T
	shade = lambda station: np.interp(station, stations, shares)
	tone = {k: linear(finish[k]) for k in ("ring", "liner", "cone", "blade", "lobe", "dark")}
	across = (np.arange(WIDTH) + 0.5) / WIDTH

	def rows(band):
		first, last = BANDS[band]
		return slice(first - 4, last + 4), np.clip((np.arange(first - 4, last + 4) + 0.5 - first) / (last - first), 0, 1)

	def lay(band, shares_, light, hue):
		# a band's texels: its hue by a share of light, and its glow
		at, _ = rows(band)
		colour[at] = shares_[..., None] * hue
		glow[at] = light

	# the pipe: ribbed behind, pierced by rows of holes ahead, dark ahead of
	# the liner's forward end; streaked with soot along it
	at, down = rows("liner")
	station = run[0] + (run[1] - run[0]) * down
	front = burner["liner"][0]
	ribs = 0.78 + 0.22 * np.cos(2 * math.pi * station / RIB)
	ribbed = smooth(front + 11, front + 13, station)
	pitch = 1.1
	row = np.floor(station / pitch)
	holes = (np.abs((across[None] * 14 + 0.5 * (row % 2)[:, None]) % 1 - 0.5) < 0.17) & (np.abs(station / pitch - row - 0.5) < 0.24)[:, None]
	pierced = np.where(holes, 0.45, 1.05) * (0.8 + 0.4 * mottle(2, len(station), WIDTH, (9, 5)))
	soot = 0.8 + 0.4 * mottle(1, len(station), WIDTH, (3, 24))
	wall = (ribs[:, None] * ribbed[:, None] + pierced * (1 - ribbed[:, None])) * soot
	inside = smooth(front - 0.3, front + 0.1, station)[:, None]
	hue = tone["liner"] * inside[..., None] + tone["dark"] * (1 - inside[..., None])
	near, far = glow_["liner"]
	heat = np.interp(station, [front, run[0]], [far, near])[:, None] * (0.75 + 0.25 * np.clip(wall, 0, 1))
	lay("liner", np.where(inside > 0, wall * inside + (1 - inside), 1) * shade(station)[:, None], heat * inside + glow_["dark"] * (1 - inside), hue)

	# the outer ring: two panels across, each its raised edge, ten columns of
	# three slots staggered, and the lap beside the next panel
	at, down = rows("ring")
	panel = (across * holder["panels"] * TURN / (2 * math.pi)) % 1
	x, y = panel[None], down[:, None]
	edge = np.minimum(np.minimum(x, 1 - x) / 0.035, np.minimum(y, 1 - y) / 0.10)
	face = 0.72 + 0.28 * smooth(0.6, 1.5, edge)
	seam = 1 - 0.75 * np.exp(-((np.minimum(x, 1 - x) / 0.012) ** 2)) - 0.45 * np.exp(-(((edge - 1.0) / 0.35) ** 2))
	column = (x - 0.10) / 0.082
	lone = np.abs(column % 1 - 0.5) < 0.12
	shift = np.where(np.floor(column) % 2 == 0, 0.0, 0.11)
	slots = np.zeros((len(down), WIDTH), bool)
	for k in range(3):
		slots |= lone & (column > 0) & (column < 10) & (np.abs(y - (0.24 + 0.21 * k + shift)) < 0.075)
	plate = np.clip(face * seam, 0.1, 1) * np.where(slots, 0.42, 1.0) * (0.92 + 0.16 * mottle(3, len(down), WIDTH, (3, 12)))
	lay("ring", plate * shade(burner["flameholder"]), glow_["ring"] * np.clip(0.55 + 0.45 * plate, 0, 1), tone["ring"])

	# the inner ring's gutter and the walls: smooth, a little darker at its edges
	at, down = rows("gutter")
	round_ = (0.7 + 0.3 * np.sin(math.pi * down))[:, None] * (0.94 + 0.12 * mottle(4, len(down), WIDTH, (2, 10)))
	lay("gutter", round_ * shade(holder["aft"]), np.full_like(round_, glow_["ring"]), tone["ring"])

	# the mixer's plates, four across: each darker at its edges, its boss's
	# ring, and the light pin beside it
	at, down = rows("lobe")
	count = holder["lobes"]["count"] * TURN / (2 * math.pi)
	x, y = (across * count % 1)[None], down[:, None]
	boss = np.hypot((x - 0.45) * 3.1, y - 0.55)
	plate = (0.75 + 0.6 * np.exp(-(((boss - 0.22) / 0.06) ** 2))) * smooth(0.0, 0.10, np.minimum(x, 1 - x))
	pin = np.abs(x - 0.86) < 0.022
	hue = np.where(pin[..., None] & (y < 0.62)[..., None], tone["ring"], tone["lobe"])
	lay("lobe", np.where(pin & (y < 0.62), 1.0, plate) * shade(burner["flameholder"]), np.full_like(plate, glow_["lobe"]), hue)

	# the turbine's blades, eight across, from the leading edge (dark, under
	# the next blade) to the trailing edge's light line, rooted at the bottom
	at, down = rows("blade")
	tile = np.floor(across * TILES).astype(int)
	own = (0.72 + 0.56 * np.random.default_rng(5).random(TILES))[tile]
	chord = across * TILES % 1
	blade = (0.22 + 0.68 * smooth(0.1, 0.8, chord) + 0.4 * smooth(0.9, 0.97, chord)) * own
	blade = blade[None] * (0.75 + 0.25 * smooth(1.0, 0.7, down))[:, None]
	lay("blade", blade * shade(turbine["blades"]["stations"][1]), glow_["blade"] * np.clip(0.4 + blade, 0, 1), tone["blade"])

	# the cone, from its tip to the platform's edge, stained
	at, down = rows("cone")
	stain = (0.65 + 0.7 * mottle(6, len(down), WIDTH, (4, 5))) * (1 - 0.35 * smooth(0.6, 1.0, down))[:, None]
	lay("cone", stain * shade(turbine["cone"][1]), np.full_like(stain, glow_["cone"]), tone["cone"])

	at, down = rows("strut")
	strut = 0.55 + 0.45 * np.abs(across - 0.5)[None] * 2 * np.ones((len(down), 1))
	lay("strut", strut * shade(turbine["frame"]["stations"][1]), np.full_like(strut, glow_["cone"]), tone["cone"])
	at, down = rows("dark")
	plain = np.ones((len(down), WIDTH))
	lay("dark", plain * shade(burner["back"]), plain * glow_["dark"], tone["dark"])
	return np.clip(colour, 0, 1), np.clip(glow, 0, 1)


RIB = 1.65   # in: the pipe's ribs' pitch (navy100119N3327M031: FS 669.9 to 676.6, five of them)


def pictures(burner, run):
	# The sheet as 8 bit sRGB, rows from the top: the colour, and the glow at
	# half its size, each finely grained, so that neither encodes as bands
	colour, glow = sheet(burner, run)
	grain = np.random.default_rng(7).normal(0, 1.0, (HEIGHT, WIDTH, 1))
	small = glow.reshape(HEIGHT // 2, 2, WIDTH // 2, 2).mean((1, 3))[..., None]
	shown = [encoded(colour) * 255 + grain, np.repeat(encoded(small) * 255 + grain[::2, ::2], 3, -1)]
	return [(np.clip(p, 0, 255) + 0.5).astype(np.uint8) for p in shown]
