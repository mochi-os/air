# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands round the panel and on the floor: the hood and the walls under it, the bar and trays, the floor and its
# sills, the boxes and knobs between the seats, the rear wall and the lining over it. Shapes from ../interior.json, held
# inside the airframe's own skin (place.py). numpy only.
import numpy as np

from cockpit import front, kit
from cockpit.forms import shell
from cockpit.kit import circle, rectangle, rounded
from cockpit.place import CABIN, FITTINGS, FLOOR, LAYOUT, PANEL, SKIN, half_floor, width

FEET = -CABIN["panel"]["outline"][0][0], CABIN["panel"]["outline"][-1][0]      # how far out the panel's foot reaches, to port and to starboard


def floor(m):
	aft = CABIN["floor"]["aft"]
	stations = [*np.arange(400, 1100, 25), *np.arange(1100, aft, 85), aft]
	edge = lambda x: min(half_floor(x), width(x, FLOOR) - 40)
	rows = np.array([[(x, y, FLOOR) for y in np.linspace(-edge(x), edge(x), 9)] for x in stations])
	m.loft("fixed", "floor", rows, "floor", facing=(0, 0, 1), smooth=False, along=4)
	for s, word in ((1, "right"), (-1, "left")):
		# a lip round the chin windows' edge, and the sill out and down to the skin under the doors
		line = np.array([(x, s * edge(x), FLOOR) for x in stations if x < 1010])
		m.loft("fixed", f"floor.lip.{word}", np.array([line + [0, 0, 5], line + [0, 5 * s, 4], line + [0, 7 * s, 0], line + [0, 7 * s, -30]]), "black", inside=(700, 0, FLOOR - 900))
		m.loft("fixed", f"floor.edge.{word}", np.array([line + [0, -12 * s, 1.0], line + [0, -11 * s, 5], line + [0, 0, 5]]), "black", inside=(700, 0, FLOOR - 900))
		sill = []
		for x in stations:
			if x > 930:
				y = edge(x)      # out to just short of the doors' own lining, which lies 15 mm in from the skin
				out = [max(width(x, FLOOR - d) - 21, y + 3) for d in (4, 60, 74)]
				sill.append([(x, s * y, FLOOR - 2), (x, s * y, FLOOR + 0.5), (x, s * out[0], FLOOR - 4), (x, s * out[1], FLOOR - 60), (x, s * (out[2] - 4), FLOOR - 74)])
		m.loft("fixed", f"sill.{word}", np.array(sill), "frame", inside=(1800, 0, FLOOR - 900), along=3)
		for k, x in enumerate(np.arange(1150, aft - 60, 160)):      # the carpet's binding is held down by domed screws
			m.turned("fixed", f"sill.screw.{word}.{k}", kit.Face((x, s * (edge(x) - 12), FLOOR), (0, 1, 0), (-1, 0, 0)), 0, 0, [(6, 0), (6, 1.4), (3, 2.8)], "steel", 10)


def hood(m, count=96):
	# One thin shell over the panel and down both its sides: its lining, its rounded free edge, its outside on to the
	# windscreen's foot, and the dark inside of that ahead of the panel, seen up through the chin windows
	edge, free, edge_, free_, outside, inside = shell(CABIN, PANEL.at, SKIN, count)
	middle = np.array([1000, 153, 1480.0])
	rows = [edge * (1 - t) + free * t for t in (0, 0.03, 0.2, 0.4, 0.6, 0.8, 0.97, 1.0)]
	m.loft("fixed", "hood.under", np.array(rows), "hood", inside=middle, inward=True, round_=3)
	m.loft("fixed", "hood.edge", np.array([free, free * 0.75 + free_ * 0.25 + [2, 0, 0], free * 0.25 + free_ * 0.75 + [2, 0, 0], free_]), "hood", inside=(800, 153, 1480))
	m.loft("fixed", "hood", np.array([free_, free_ * 0.5 + edge_ * 0.5, edge_, *outside]), "hood", inside=(800, 153, 1380), round_=3)
	m.loft("fixed", "hood.well", np.array([edge, *inside]), "dark", inside=(800, 153, 1380), inward=True)
	flood(m, rows, edge, free)
	fixtures(m, np.array([free_, edge_, *outside]))
	port, starboard = (y - 22 for y in FEET)
	low = PANEL.at(0, -229)[2]
	m.box("fixed", "housing", (800, (starboard - port) / 2, (low + 1570) / 2), (62, (starboard + port) / 2, (1570 - low) / 2), "dark", bevel=18)


def landed(rows, place, side):
	# The face on a shell's outside at a place: (aft, up) on its port (-1) or starboard (1) side, (aft, starboard) on its top (0)
	k, out = ([0, 2], 1) if side else ([0, 1], 2)
	q = np.stack([rows[:-1, :-1], rows[:-1, 1:], rows[1:, 1:], rows[1:, :-1]], 2).reshape(-1, 4, 3)
	t = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
	flat, p = t[:, :, k], np.asarray(place, float)
	turn = lambda i, j: (flat[:, j, 0] - flat[:, i, 0]) * (p[1] - flat[:, i, 1]) - (flat[:, j, 1] - flat[:, i, 1]) * (p[0] - flat[:, i, 0])
	w = np.stack([turn(1, 2), turn(2, 0), turn(0, 1)], 1)
	with np.errstate(divide="ignore", invalid="ignore"):
		w /= w.sum(1)[:, None]
	on = np.nonzero((w >= 0).all(1))[0]
	at = (t[on] * w[on][:, :, None]).sum(1)
	i = int(np.argmax(at[:, out] * (side or 1)))
	normal = np.cross(t[on[i], 1] - t[on[i], 0], t[on[i], 2] - t[on[i], 0])
	normal *= np.sign(normal[out]) * (side or 1)
	across = np.cross((0, 0, 1) if side else (-1, 0, 0), normal)      # its up is up on a side, forward on the top
	return kit.Face(at[i], across, np.cross(normal, across))


def fixtures(m, rows):
	# What stands on the hood's outside: its bolts, a charging socket each side and the windscreen's two air outlets
	h = FITTINGS["hood"]
	for k, (side, *place) in enumerate(h["bolts"]):
		front.bolt(m, f"hood.{k}", landed(rows, place, side), 0, 0, 5.2)
	for k, (side, *place) in enumerate(h["sockets"]):
		f = landed(rows, place, side)
		m.solid("fixed", f"hood.socket.{k}", f.moved(turn=-35), rounded(np.array([(-7, 19), (-14, 6), (-14, -6), (-7, -19), (7, -19), (14, -6), (14, 6), (7, 19)], float), 4), -0.4, 2.2, "black", 0.5)
		m.turned("fixed", f"hood.socket.{k}.rim", f, 0, 0, [(12, 2), (12, 4.6), (10.6, 5.2), (9.6, 4.6), (9.6, 2.6)], "black", 24, top="blue", smooth=False)
		for j in (-1, 1):
			front.cross(m, f"hood.socket.{k}.{j}", f.moved(0, 0, 2.1).moved(turn=-35), 0, j * 14.6, 2.4, "steel", 0.8)
	for k, place in enumerate(FITTINGS["outlets"]["at"]):
		f = landed(rows, place, 0)
		m.solid("fixed", f"hood.outlet.{k}", f, rounded(rectangle(98, 32), 9), -14, 9, "hood", 5)
		m.solid("fixed", f"hood.outlet.{k}.slot", f, rounded(rectangle(80, 9), 4), 8, 9.5, "dark", 0)


def flood(m, rows, panel, free):
	# the flood lights' round pucks under it, each on a short plate between two pairs of grooves
	normal = lambda i, j: np.cross(rows[j + 1][i] - rows[j][i], rows[j][i + 1] - rows[j][i - 1])
	for k, (y, share) in enumerate(FITTINGS["flood"]["at"]):
		i = int(np.argmin(np.abs(panel[:, 1] * (1 - share) + free[:, 1] * share - y) + 1e4 * (panel[:, 2] < 1640)))
		at, along, across = panel[i] * (1 - share) + free[i] * share, free[i] - panel[i], panel[i + 1] - panel[i - 1]
		f = kit.Face(at, across, along)
		f = f if f.normal[2] < 0 else kit.Face(at, -f.across, along)
		m.solid("fixed", f"hood.flood.{k}", f, rectangle(46, 30, 3), -3, 1.6, "black", 0.5)
		m.turned("fixed", f"hood.flood.{k}.lamp", f, 0, 0, [(13, 1), (13.5, 9), (11.5, 12), (6, 12), (5.4, 10.5)], "black", 24, top="lens", smooth=False)
		reach = np.linalg.norm(along)
		for s in (-1, 1):
			for d in (17, 25):
				m.solid("fixed", f"hood.groove.{k}.{s}.{d}", f, rectangle(2.4, reach * 0.62, 1.1) + [s * d, reach * (0.5 - share) * 0.9], -3, 0.5, "dark", 0.1)


def bar(m):
	b, t = CABIN["bar"], CABIN["tray"]
	f = kit.Face((b["station"] + b["wide"] / 2, 0, b["height"]), (0, 1, 0), (0, 0, 1))
	half = min(b["half"], width(b["station"], b["height"]) - 25)
	for s, edge in zip((-1, 1), FEET):      # it meets the panel's foot at each side, and runs on behind it
		m.box("fixed", f"bar.{s}", (b["station"], s * (edge + half) / 2, b["height"]), ((half - edge) / 2, b["wide"] / 2, b["deep"] / 2), "hood", np.array([(0, 1.0, 0), (1.0, 0, 0), (0, 0, 1.0)]), 6)
		for k, y in enumerate((250, 400, 530, 650) if s < 0 else (560, 630, 665)):
			front.cross(m, f"bar.{s}.{k}", f, s * y, 0, 5.0, "steel", 1.6)
		word = "right" if s > 0 else "left"
		rows, lip = [], FITTINGS["trays"]["lip"]
		for x in np.linspace(b["station"] - 8, 600, 14):
			inner = edge - 8
			out = max(width(x, t["height"]) - 30, inner + 30)
			high = t["rim"] + (b["station"] - x) * 0.12
			rows.append([(x, s * inner, t["height"] + 6), (x, s * (inner + 8), t["height"]), (x, s * (out - 34), t["height"]), (x, s * (out - 18), t["height"] + 10), (x, s * (out - 10), high - 8), (x, s * (out - 4), high), (x, s * (out + 4), high - 2), (x, s * (out + 6), high - 26)])
		m.loft("fixed", f"tray.{word}", np.array(rows), "hood", facing=(0, 0, 1))
		m.cap("fixed", f"tray.{word}.end", np.array(rows[0][3:]), "hood", np.mean(rows[1][3:], 0))      # its rim's end
		# its rolled lip along the bar, and the port one's divider
		m.tube("fixed", f"tray.{word}.lip", [(b["station"] - 14, s * (edge - 6), t["height"] + lip), (b["station"] - 14, s * (half - 8), t["height"] + lip)], 9, "hood", 12)
		m.box("fixed", f"tray.{word}.front", (b["station"] - 14, s * (edge + half - 14) / 2, t["height"] + lip / 2), (4, (half - edge - 2) / 2, lip / 2), "hood", bevel=1)
	y = FITTINGS["trays"]["divider"]
	line = np.array([(x, y * (1 - 0.82e-3 * (b["station"] - x)), t["height"]) for x in np.linspace(b["station"] - 16, 650, 8)])
	m.loft("fixed", "tray.divider", np.array([[p + [0, -11, 0], p + [0, -7, 24], p + [0, 0, 31], p + [0, 7, 24], p + [0, 11, 0]] for p in line]), "hood", inside=(line.mean(0) - [0, 0, 40]))


def boxes(m):
	b = CABIN["box"]
	for name, s in b["tubs"].items():
		tub(m, name, s["rim"], s["foot"], s["high"])
	# the power socket's box: a leaning aft face with the socket's cap and its number of volts, a lid folded over its top
	s = b["socket"]
	y0, y1 = s["across"]
	profile = np.array(s["side"], float)
	rows = np.array([[(x, y, z) for x, z in profile] for y in (y0, y1)])
	m.loft("fixed", "socket", rows, "crackle", closed=True, smooth=False)
	for y, r in zip((y0, y1), rows):
		m.cap("fixed", f"socket.{y}", r, "crackle", ((y0 + y1) / 2 * 0 + r[:, 0].mean(), (y0 + y1) / 2, r[:, 2].mean()))
	low, high = profile[0], profile[1]
	f = kit.Face(((low[0] + high[0]) / 2, (y0 + y1) / 2, (low[1] + high[1]) / 2), (0, 1, 0), (high[0] - low[0], 0, high[1] - low[1]))
	tall, half = np.linalg.norm(high - low) / 2, (y1 - y0) / 2
	m.solid("fixed", "socket.lid", f, np.array([(-half - 1, tall - 26), (8, tall - 26), (half + 1, tall), (-half - 1, tall)]), -0.5, 1.6, "black", 0.5)
	over = kit.Face(((high[0] + profile[2][0]) / 2, (y0 + y1) / 2, (high[1] + profile[2][1]) / 2), (0, 1, 0), (profile[2][0] - high[0], 0, profile[2][1] - high[1]))
	long = np.linalg.norm(np.array(profile[2]) - high) / 2
	m.solid("fixed", "socket.lid.top", over, rounded(rectangle(2 * half + 2, 2 * long + 2), 2), -0.5, 1.6, "black", 0.5)
	m.lit = "console"
	m.text("28V", f, -28, 14, 6.0)
	m.text("400W", f, 3, 14, 6.0)
	for u in (-26, 6):
		front.cross(m, f"socket.{u}", f, u, tall - 18, 3.0, "steel", 3.0)
	m.turned("fixed", "socket.cap", f, -1, -33, [(21, -2), (21, 9), (18, 12), (8, 12)], "black", 6, smooth=False)
	# heating and demisting: five-lobed knobs on the floor, a round card on each
	for name, (x, y) in zip(("demisting", "heating"), b["knobs"]):
		k = kit.Face((x, y, FLOOR), (0, 1, 0), (-1, 0, 0))
		m.turned("fixed", f"seat.{name}", k, 0, 0, [(33, 0), (33, 3), (28, 6), (20, 9), (15, 16)], "black", 32)
		m.control(name, k.at(0, 0, 12), "rotate", k.normal, [[0, 0.0], [1, -np.radians(270)]], smooth=True, rest=0, grip=(k.at(0, 0, 34), 24))
		a = np.linspace(0, 2 * np.pi, 60, endpoint=False)
		way = np.stack([np.sin(a), np.cos(a)], 1) * (21.5 + 3.5 * np.cos(5 * a))[:, None]
		rows = [k.ring(way * s, z) for s, z in ((0.55, 14), (0.7, 20), (0.96, 22), (1, 25), (1, 36), (0.95, 39), (0.86, 40))]
		m.loft(name, f"knob.{name}", np.array(rows), "black", closed=True, inside=k.at(0, 0, 30))
		m.cap(name, f"knob.{name}.top", rows[-1], "black", k.middle)
		m.flat(name, f"knob.{name}.card", k, circle(16, 28), 40.2, "white")
		red = [(13.6 * np.cos(t), 13.6 * np.sin(t)) for t in np.radians(np.linspace(-120, 30, 14))]
		inner = [(p[0] * (0.96 - 0.32 * i / 13), p[1] * (0.96 - 0.32 * i / 13)) for i, p in enumerate(red)]
		for i in range(13):
			m.flat(name, f"knob.{name}.arc.{i}", k, np.array([inner[i], red[i], red[i + 1], inner[i + 1]]), 40.3, "red")
		if name == "heating":      # a sun
			m.flat(name, "knob.heating.sun", k, circle(3.4, 14) + [-2, 3], 40.3, "red")
			for i in range(8):
				d = np.array([np.cos(i * np.pi / 4), np.sin(i * np.pi / 4)])
				n = np.array([-d[1], d[0]]) * 0.6
				m.flat(name, f"knob.heating.ray.{i}", k, np.array([d * 4.6 + n, d * 4.6 - n, d * 7.2 - n, d * 7.2 + n])[::-1] + [-2, 3], 40.3, "red")
		else:      # a windscreen
			q = np.array([(-9, 0), (4, 0), (6, 9), (-11, 9)], float) + [0, 0]
			for i in range(4):
				u, v = q[i], q[(i + 1) % 4]
				n = np.array([u[1] - v[1], v[0] - u[0]]) / np.linalg.norm(v - u) * 0.6
				m.flat(name, f"knob.demisting.line.{i}", k, np.array([u - n, v - n, v + n, u + n]), 40.3, "dark")


def tub(m, name, rim, foot, high):
	# An open box standing on the floor, its rim rolled: outlines (aft, across) of its rim and its foot
	def ring(by, z, k=1.0):
		# the outline at a share `k` of the way up, drawn in
		q = np.array(foot, float) * (1 - k) + np.array(rim, float) * k
		q = rounded(kit.inset(q, by), 11 - min(by, 6) * 0.6, 4)
		return np.column_stack([q, np.full(len(q), z)])
	at = lambda k: FLOOR + (high - FLOOR) * k
	middle = np.append(np.array(rim, float).mean(0), at(0.5))
	outer = [ring(2, at(0), 0), ring(2.4, at(0.5), 0.5), ring(3, high - 9), ring(0, high - 7), ring(0, high - 2), ring(1.6, high), ring(4.6, high), ring(6, high - 3)]
	m.loft("fixed", name, np.array(outer), "rubber", closed=True, inside=middle)
	deep = [ring(6, high - 3), ring(7, at(0.5), 0.5), ring(9, at(0.04), 0.04)]
	m.loft("fixed", f"{name}.inside", np.array(deep), "rubber", closed=True, inside=middle, inward=True)
	m.cap("fixed", f"{name}.floor", deep[-1], "rubber", middle - [0, 0, 1000])


def trimmed(x, turn, depth=33.5):
	# The trim's face at a station: places round the skin's ring, moved in along the way it faces
	ring = SKIN.ring(x, turn, cowling=False)
	near = [SKIN.ring(x, turn + s, cowling=False) for s in (-0.02, 0.02)]
	way = near[1] - near[0]
	n = np.stack([np.zeros(len(ring)), way[:, 2], -way[:, 1]], 1)
	n *= np.sign((n * (ring - [x, 0, float(SKIN.centre(x))])).sum(1))[:, None] / np.linalg.norm(n, axis=1)[:, None]
	return ring - n * depth


def crossings(edge, z):
	# The stations where an outline on the skin crosses a height
	out = []
	for a, b in zip(edge, edge[1:] + edge[:1]):
		if (a[2] - z) * (b[2] - z) < 0:
			out.append(a[0] + (b[0] - a[0]) * (z - a[2]) / (b[2] - a[2]))
	return out


def rear(m):
	# The wall behind the seats, and the lining round and over them, flush with the trim round the doors, which the exterior
	# sets 32 inside the skin
	station = CABIN["wall"]["station"]
	centre = np.array((station, 0, float(SKIN.centre(station))))
	turn = np.radians(np.arange(0, 360, 3))
	last = trimmed(station, turn)
	m.cap("fixed", "wall", last, "lining", centre + [500, 0, 0], middle=centre)
	# round the wall it runs forward to the rear doors' edges and a little behind them, over the baggage holds' fronts
	first = np.full(len(turn), station - 25.0)
	for i, (_, y, z) in enumerate(last):
		edge = LAYOUT["outlines"]["door_rear_right" if y > 0 else "door_slide_left"]
		low, high = min(p[2] for p in edge), max(p[2] for p in edge)
		if z < high:
			first[i] = min(first[i], max(crossings(edge, max(z, low + 2))) - 26)
	rows = [np.array([trimmed(a + (station - a) * t, turn[i : i + 1])[0] for i, a in enumerate(first)]) for t in (0, 0.33, 0.67, 1)]
	m.loft("fixed", "wall.side", np.array(rows), "lining", closed=True, inside=centre - [60, 0, 0], inward=True, round_=4)
	m.loft("fixed", "roof", np.array([trimmed(x, np.radians(np.arange(40, 141, 4))) for x in np.linspace(1840, station, 14)]), "lining", facing=(0, 0, -1), along=2)


def build(m):
	floor(m)
	hood(m)
	bar(m)
	boxes(m)
	rear(m)
