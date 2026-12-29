# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The console between the seats' feet: the switches and buttons at its head, Garmin's radio and audio panel, the plate over
# the autopilot's place, the column of buttons down its starboard edge and the breakers in its starboard side. Places are
# millimetres on its sloping top (place.CONSOLE): across from the airframe's middle, up from its aft edge. numpy only.
import numpy as np

from cockpit import front, kit
from cockpit.forms import sheet
from cockpit.kit import circle, rectangle, rounded
from cockpit.place import CABIN, CONSOLE, FITTINGS

C, SIDE = FITTINGS["console"], FITTINGS["side"]
AHEAD = CABIN["console"]["front"]      # the wider box ahead of it
UNIT = 5.0      # how far the plates' faces stand off the console's top


def plate(m, name, box, high=UNIT, finish="plate", radius=1.0, bevel=0.6):
	x, y, wide, tall = front.size(box)
	m.solid("fixed", name, CONSOLE, rectangle(wide, tall, radius) + [x, y], 0, high, finish, bevel)
	return CONSOLE.moved(0, 0, high)


def fastener(m, name, face, u, v, radius=5.0):
	# A quarter-turn fastener: a proud black drum with a bright slot
	f = face.moved(u, v)
	m.turned("fixed", f"fastener.{name}", f, 0, 0, [(radius + 0.8, -0.2), (radius + 0.8, 0.6), (radius, 1.0), (radius, 6.2), (radius - 0.8, 7.0), (radius - 2.0, 7.0), (radius - 2.2, 6.0)], "black", 22, smooth=False)
	a = np.radians(kit.hash_(name) % 180)
	d, n = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
	k = radius - 2.4
	m.flat("fixed", f"fastener.{name}.slot", f, np.array([d * k + n * 0.5, -d * k + n * 0.5, -d * k - n * 0.5, d * k - n * 0.5]), 6.15, "steel")


def ring(m, face, u, v, radius, wide=0.7):
	a = np.linspace(0, 2 * np.pi, 41)
	front.lines(m, [[(u + radius * np.cos(t), v + radius * np.sin(t)) for t in a]], face, wide)


def switches(m):
	f = plate(m, "plate.switches", C["switches"])
	for k, u in enumerate((-95.9 + 3, 60.0)):
		fastener(m, f"switches.{k}", f, u, 278 if k == 0 else 291)
	row = C["toggle_row"]
	names = {"battery": ("BATT", ("ON", "OFF", "EMER SHED")), "generator": ("GENE", ("ON", "OFF", "RST")), "anticollision": ("A/COL", ("ON", None, "OFF")), "horn": ("HORN", ("ON", None, "OFF")), "avionics": ("AVIONICS", ("ON", None, "OFF"))}
	for name, u in C["toggles"]:
		title, (up, middle, down) = names[name]
		three = middle is not None
		points, springs = ((-1, 0, 1), [0] if name == "generator" else None) if three else ((-1, 1), None)
		grey = name != "battery"
		m.toggle(name, f, u, row, points=points, rest=1 if three else 0, throw=19, tall=25 if grey else 34, radius=2.7 if grey else 4.4, nut=6.6, shape="bat" if grey else "tip", cap=None if grey else "red", springs=springs)
		if grey:
			ring(m, f, u, row, 9.6)
			m.text(title, f, u - 2.0, row + 14.2, 4.0)
			m.text(up, f, u + 13.4, row + 7.6, 3.0)
			if middle:
				m.text(middle, f, u + 14.2, row - 0.8, 3.0)
			m.text(down, f, u + 13.4, row - 9.8, 3.0)
		else:      # the battery's, in a frame of its own behind a red catch
			q = rounded([(u - 16, row - 13), (u + 7, row - 13), (u + 13, row - 5), (u + 13, row + 7), (u + 7, row + 12.4), (u - 16, row + 12.4)], 4)
			front.lines(m, [[*map(tuple, q), tuple(q[0])]], f, 0.7)
			m.text(title, f, u + 4.0, row + 14.6, 3.2)
			m.text(up, f, u + 17.0, row + 7.6, 3.0)
			m.text(middle, f, u + 18.2, row - 0.8, 3.0)
			m.text("EMER", f, u + 17.6, row - 9.2, 2.8)
			m.text("SHED", f, u + 17.6, row - 13.4, 2.8)
			front.catch(m, "battery", f.moved(u, row), -11, (0, 0), 2)


def buttons(m):
	f = plate(m, "plate.buttons", C["buttons"])
	for k, u in enumerate((-93, 60.5)):
		fastener(m, f"buttons.{k}", f, u, C["button_row"])
	rows = [("fuel_pump", "FUEL\nPUMP", "stays"), (None, None, None), ("pitot", "PITOT", "stays"), ("servo_test", "SERVO\nTST", None), ("lamp_test", "W/LT\nTST", None), ("fire_test", "FIRE\nTST", None)]
	for k, (name, words, kind) in enumerate(rows):
		push(m, name or "blank_1", f, C["button_first"] + k * C["button_pitch"], C["button_row"], words, stays=kind == "stays", works=bool(name), high=name in ("fuel_pump", "pitot"))


def push(m, name, face, u, v, words=None, size=None, stays=False, works=True, lit=None, high=False, tall=None, shows=None):
	# A square push button: a frame, a stepped cap, a flat face with its words
	wide = size or C["button_size"]
	tall = tall or wide
	f = face.moved(u, v)
	m.frame("fixed", f"well.{name}", f, rectangle(wide + 2.4, tall + 2.4, 1.6), rectangle(wide + 0.4, tall + 0.4, 1.0), -0.4, 2.2, "black", 0.2, 0.5)
	m.flat("fixed", f"well.{name}.floor", f, rectangle(wide + 0.5, tall + 0.5, 1.0), 0.2, "dark")
	node = name if works else "fixed"
	if works:
		m.control(name, f.middle, "slide", f.normal, [[0, 0], [1, -2.4]], **({"positions": 2, "rest": 0} if stays else {"momentary": True}), grip=(f.at(0, 0, 6), wide * 0.55))
	q = rectangle(wide, tall, 1.2)
	rows = [f.ring(q, 0.0), f.ring(q, 5.0), f.ring(kit.inset(q, 0.7), 5.8), f.ring(kit.inset(q, 1.5), 5.8), f.ring(kit.inset(q, 1.9), 5.4)]
	m.loft(node, f"button.{name}", np.array(rows), "key", closed=True, inside=f.at(0, 0, 2), smooth=False)
	m.cap(node, f"button.{name}.face", rows[-1], "key", f.middle)
	if words:
		lines = words.split("\n")
		top = tall * (0.24 if high or lit else 0.13 * (len(lines) - 1))
		for i, line in enumerate(lines):
			m.text(line, f, 0, top - i * 3.9, 2.9, node=node if works else None, out=5.55)
	if lit:
		m.text(lit[0], f, 0, -tall * 0.27, 3.6, node=node, out=5.55, lamp=name, colour=lit[1])
		m.lamps[name] = {"at": f.at(0, -tall * 0.27, 5.5), "normal": f.normal, "right": f.across, "up": f.up, "size": [wide * 0.6, 5.0], "colour": lit[1], "joint": node}


def radio(m):
	# The GNC 215, its places from its own guide's figure (190-02766-02, 1-4) by its width of 6.25 in: two soft keys beside the
	# window, the transfer and menu keys and the two tuning knobs to starboard. Its lit part is 3.2 in corner to corner (1-2)
	x0, y0, x1, y1 = C["radio"]
	f = plate(m, "bezel.radio", C["radio"], UNIT + 3, "bezel", 1.0)
	at = lambda u, v: ((x0 + x1) / 2 + u, (y0 + y1) / 2 + v)
	x, y, wide, tall = front.size((*at(-43, -13.8), *at(41.4, 12.6)))
	m.frame("fixed", "lip.radio", f.moved(x, y), rectangle(wide + 1.6, tall + 1.6, 1), rectangle(wide, tall, 0.6), -0.3, 0.6, "bezel", 0.1, 0.3)
	m.flat("fixed", "radio.glass", f.moved(x, y), rectangle(wide + 0.2, tall + 0.2, 0.6), 0.2, "screen")
	x, y = at(-0.8, 0.1)
	m.screens["radio"] = [f.at(x + a * 39.35, y + b * 10.17, 0.35) for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	m.text("GARMIN", f, *at(-0.2, 14.8), 1.9)
	key = lambda name, u, v, w, t, words=None: m.key(f"radio_{name}", f, *at(u, v), w, t, proud=1.6, finish="key", travel=0.8, rim=0.4, words=words, height=2.1)
	key("monitor", -70.6, 5.8, 9.4, 6.0, "MON")
	key("menu", 70.5, 9.8, 9.4, 6.0, "MENU")
	key("transfer", 54.9, 7.4, 7.4, 10.4)
	u, v = at(54.9, 7.4)
	m.flat("radio_transfer", "arrow.radio_transfer", f, np.array([(u - 0.3, v - 1.4), (u + 0.3, v - 1.4), (u + 0.3, v + 1.4), (u - 0.3, v + 1.4)]), 1.72, "white")
	for way in (1, -1):
		m.flat("radio_transfer", f"arrow.radio_transfer.{way}", f, np.array([(u - 1.2, v + way * 1.0), (u + 1.2, v + way * 1.0), (u, v + way * 2.9)])[::way], 1.72, "white")
	for name, v in (("top", 5.8), ("bottom", -6.1)):
		key(name, -55, v, 9.4, 6.0)
		u, w = at(-55, v)
		m.flat(f"radio_{name}", f"arrow.radio_{name}", f, np.array([(u - 1.1, w + 1.7), (u - 1.1, w - 1.7), (u + 1.8, w)]), 1.72, "white")
	x, y = at(-62.7, 13.4)
	m.frame("fixed", "slot.radio", f.moved(x, y), rectangle(12.6, 1.9, 0.6), rectangle(11.4, 0.9, 0.3), -0.1, 0.35, "bezel", 0.05, 0.15)
	m.flat("fixed", "slot.radio.floor", f.moved(x, y), rectangle(11.6, 1.1, 0.3), 0.1, "dark")
	m.turned("fixed", "radio.cell", f, *at(-62.8, -0.2), [(2.0, -0.1), (2.0, 0.25), (1.7, 0.35)], "lens", 16)
	m.turned("fixed", "radio.screw", f, *at(51.6, -11.1), [(2.0, -0.1), (2.0, 0.3), (1.4, 0.3), (1.3, 0.05)], "bezel", 16, top="dark", smooth=False)
	x, y = at(-77.0, -13.9)
	arc = [(x + 1.0 * np.sin(t), y + 1.0 * np.cos(t)) for t in np.linspace(0.6, 2 * np.pi - 0.6, 14)]
	front.lines(m, [arc, [(x, y + 0.2), (x, y + 1.4)]], f, 0.35)
	front.single(m, "radio_volume", f, *at(-71.3, -7.1), 4.8, 15, 5.9)
	front.dual(m, "radio", f, *at(67.6, -5.7), (7.9, 14), (4.9, 28), 8.8)


HANDSET = [[(-0.5, 1.3), (0.1, 1.5), (0.5, 0.9), (0.5, -0.4), (0.1, -1.0), (-0.6, -1.3)], [(-0.5, 1.3), (-0.3, 0.8), (0.1, 0.9)], [(-0.6, -1.3), (-0.6, -0.8), (-0.1, -0.7)]]
NOTES = [[(-0.7, -0.9), (-0.5, 1.0), (0.9, 1.3), (0.7, -0.6)], [(-1.1, -1.0), (-0.7, -0.9)], [(0.3, -0.7), (0.7, -0.6)]]


def audio(m):
	# The GMA 350H, its places from its own guide's figure (190-01134-14, 1) by the same width: two rows of keys, each lit by a
	# green mark over it, the column of lights that shows a volume, and the volume and cursor knob
	x0, y0, x1, y1 = C["audio"]
	f = plate(m, "bezel.audio", C["audio"], UNIT + 3, "bezel", 1.0)
	at = lambda u, v: ((x0 + x1) / 2 + u, (y0 + y1) / 2 + v)
	upper = [("marker", -70.1, None), ("com_1", -48.3, "COM1"), ("com_2", -35.2, "COM2"), ("com_3", -21.9, "COM3"), ("nav_1", -8.9, "NAV1"), ("auxiliary", 9.2, "AUX"), ("telephone", 22.3, None), ("music", 35.5, "MUSIC"), ("squelch", 48.5, "MAN\nSQ")]
	lower = [("microphone_1", -48.3, "MIC1"), ("microphone_2", -35.2, "MIC2"), ("microphone_3", -21.9, "MIC3"), ("nav_2", -8.9, "NAV2"), ("pilot", 9.2, "PILOT"), ("copilot", 22.3, "COPLT"), ("passengers", 35.5, "PASS"), ("speaker", 48.5, "SPKR")]
	drawn = lambda shape, u, v, size=1.0: [[tuple(np.array(at(u, v)) + size * np.array(p)) for p in line] for line in shape]

	def lamp(name, u, v, wide, tall, corners):
		m.flat("fixed", f"sign.{name}", f, np.array(corners), 0.12, "lens")
		m.lamps[name] = {"at": f.at(u, v, 0.15), "normal": f.normal, "right": f.across, "up": f.up, "size": [wide, tall], "colour": "#35e08a", "joint": None} | ({"outline": [(p - u, q - v) for p, q in corners]} if len(corners) == 3 else {})

	for v, row in ((6.4, upper), (-6.8, lower)):
		for name, u, words in row:
			joint = f"audio_{name}"
			m.key(joint, f, *at(u, v), 10.0, 6.6, proud=1.8, finish="key", travel=0.8, rim=0.3, words=words, height=1.7 if words and "\n" in words else 1.95)
			a, b = at(u, v + 5.5)
			lamp(joint, a, b, 4.4, 2.0, [(a - 2.2, b + 1.0), (a, b - 1.0), (a + 2.2, b + 1.0)])
	for words, v in (("MKR", 8.0), ("MUTE", 4.8)):
		m.text(words, f, *at(-70.1, v), 1.7, node="audio_marker", out=1.9)
	front.lines(m, drawn([[(-3.3, 0), (3.3, 0)]], -70.1, 6.4), f, 0.25, node="audio_marker", out=1.9)
	front.lines(m, drawn(HANDSET, 20.6, 6.4) + drawn(NOTES, 24.1, 6.4), f, 0.35, node="audio_telephone", out=1.9)
	for k in range(8):      # from the foot up
		a, b = at(57.7, -3.0 + k * 2.23)
		lamp(f"audio_level_{k + 1}", a, b, 2.4, 1.3, [(a - 1.2, b - 0.65), (a + 1.2, b - 0.65), (a + 1.2, b + 0.65), (a - 1.2, b + 0.65)])
	u, v = at(-35.3, -0.1)
	front.lines(m, [[(u - 19.9, v + 14.1), (u + 19.9, v + 14.1), (u + 19.9, v - 14.1), (u - 19.9, v - 14.1), (u - 19.9, v + 14.1)]], f, 0.3)
	m.text("SPLIT COM", f, *at(-35.1, -13.0), 1.5)
	front.lines(m, drawn([[(-13.2, 1.0), (-13.2, 0), (-5.6, 0)], [(13.2, 1.0), (13.2, 0), (5.6, 0)]], -35.1, -13.0), f, 0.25)
	m.text("PA", f, *at(45.6, -13.1), 1.5)
	front.lines(m, drawn([[(0, 0), (1.8, 0), (1.8, 1.4)]], 47.2, -13.1), f, 0.25)
	m.text("VOL", f, *at(57.7, -6.0), 1.4)
	m.text("CRSR", f, *at(57.7, -13.4), 1.4)
	ring(m, f, *at(57.7, -9.7), 0.9, 0.25)
	front.lines(m, drawn([[(2.0 * np.cos(t), 2.0 * np.sin(t)) for t in np.linspace(a, a + 2.4, 12)] for a in (-1.2, np.pi - 1.2)] + [[(0, 1.0), (0, 2.6)], [(0, -1.0), (0, -2.6)]], 57.7, -9.7), f, 0.25)
	m.turned("fixed", "audio.cell", f, *at(0, -0.2), [(1.9, -0.1), (1.9, 0.4), (1.5, 0.6)], "lens", 16)
	for k, (a, b, r) in enumerate(((-67.4, -9.8, 1.8), (0, -9.5, 1.3))):
		m.turned("fixed", f"audio.jack.{k}", f, *at(a, b), [(r + 0.8, -0.1), (r + 0.8, 0.4), (r, 0.4), (r - 0.1, 0.05)], "bezel", 16, top="dark", smooth=False)
	front.lines(m, drawn(HANDSET, -73.3, -7.7, 1.2) + drawn(NOTES, -73.3, -12.2, 1.2), f, 0.35)
	m.text("GARMIN", f, *at(70.9, 13.0), 1.7)
	m.text("GMA 350", f, *at(72.7, 10.7), 1.3)
	m.text("PUSH TO", f, *at(68.9, -10.3), 1.3)
	m.text("DISTRIBUTE", f, *at(68.9, -12.7), 1.3)
	front.dual(m, "audio", f, *at(69.2, 0.1), (7.2, 13), (5.3, 26), 7.9)


def cover(m):
	# Over the autopilot's place, a plain plate on six fasteners
	x0, y0, x1, y1 = C["cover"]
	f = plate(m, "cover", C["cover"], UNIT - 1, "console", 3.0, 0.8)
	for k, v in enumerate((y0 + 10, (y0 + y1) / 2 - 1, y1 - 17)):
		for j, u in enumerate((x0 + 9, x1 - 8)):
			fastener(m, f"cover.{k}.{j}", f, u, v, 4.4)


def strip(m):
	# The column of buttons down the starboard edge
	box = C["column"]
	f = plate(m, "plate.strip", box, UNIT)
	u = C["column_middle"]
	for k, v in enumerate(C["column_fasteners"]):
		fastener(m, f"strip.{k}", f, u, v)
	push(m, "accumulator_test", f, u, 288, "ACCU\nTST", 17.5, tall=19)
	clear(m, "accumulator_test", f, u, 288, 23, 29)
	push(m, "pulse_light", f, u, 257, "PULSE\nLT", 18.5, stays=True, lit=("ON", "#9be22a"))
	rows = [("blank_2", 212, None), ("strip_radio", 192, "COM1\nNAV1"), ("strip_mute", 172, "100 FT\nMUTE"), ("strip_hoist", 151.5, "HOIST"), ("strip_sling", 98, "SLING"), ("strip_mirror", 77.5, "MIRROR\nDE-ICE"), ("strip_standby", 57, "STBY\nINST"), ("blank_3", 36.5, None)]
	for name, v, words in rows:
		push(m, name, f, u, v, words, 17.0, stays=name in ("strip_sling", "strip_mirror", "strip_standby"), works=not name.startswith("blank"))


def clear(m, name, face, u, v, wide, tall):
	# A clear cover hinged at its upper edge over a button
	f = face.moved(u, v)
	node = f"{name}_guard"
	m.control(node, f.at(0, tall / 2, 5), "rotate", -f.across, [[0, 0], [1, float(np.radians(105))]], positions=2, rest=0, grip=(f.at(0, -tall * 0.36, 9.5), 7), holds={"drive": f"cockpit.{name}", "value": 0})
	q = rectangle(wide, tall, 1.0)
	inner = kit.inset(q, 1.1)
	m.frame(node, f"cover.{name}", f, q, inner, 1.5, 9.5, "clear", 1.5, 0.6)
	m.flat(node, f"cover.{name}.pane", f, inner, 9.2, "glass")
	for s in (-1, 1):
		m.box("fixed", f"hinge.{name}.{s}", f.at(s * (wide / 2 - 3), tall / 2 + 2, 4), (3, 1.6, 4), "clear", np.array([f.across, f.up, f.normal]), 0.4)
	m.tube(node, f"hinge.{name}.pin", [f.at(-wide / 2, tall / 2 + 2, 7), f.at(wide / 2, tall / 2 + 2, 7)], 1.0, "steel", 8)


def body(m):
	# The box under it all: sides, the aft foot, the rails along its top edges; and the wider box it stands against, which
	# runs on under the panel to the chin windows
	side = np.array(CABIN["console"]["side"], float)
	y0, y1 = CABIN["console"]["port"], CABIN["console"]["starboard"]
	for y, s in ((y0, -1), (y1, 1)):
		ring_ = np.array([(x, y, z) for x, z in side])
		m.cap("fixed", f"console.side.{s}", ring_, "console", (ring_.mean(0)[0], 0, ring_.mean(0)[2]), middle=(1000, y, 1150))
	m.loft("fixed", "console.round", np.array([[(x, y, z) for x, z in side] for y in (y0, y1)]), "console", closed=True, smooth=False)
	long = 226.0      # they stop under the buttons' plate
	for k, u in enumerate((y0 + 2.4, y1 - 2.4)):
		m.solid("fixed", f"console.rail.{k}", CONSOLE, rectangle(4.6, long, 1.0) + [u, long / 2 + 0.5], -0.2, UNIT + 1.5, "frame", 1.2)
	half = AHEAD["half"]
	outline = rounded(np.array(AHEAD["outline"], float), 8)
	rows = np.array([[(x, y, z) for x, z in q] for y, q in ((-half, kit.inset(outline, 3)), (-half + 3, outline), (half - 3, outline), (half, kit.inset(outline, 3)))])
	m.loft("fixed", "console.ahead", rows, "console", closed=True, smooth=False)
	for k, other in ((0, 1), (3, 2)):
		sheet(m, "fixed", f"console.ahead.{k}", rows[k], (0, rows[k][0][1], 0), "console")


def aside(y, s=1):
	# A side of the console as a face, by station and height: `at` gives a place's (across, up) on it
	f = kit.Face((0, y, 0), (-s, 0, 0), (0, 0, 1))
	return f, lambda x, z: (-s * x, z)


def breakers(m):
	# In the starboard side: blue tabs on a black panel ahead, a strip of push buttons where the two boxes meet, and the
	# rivets and screws round them
	f, at = aside(AHEAD["half"])
	wound = lambda q: q if front.kitwise(q) else q[::-1]
	outline = wound(rounded([at(*p) for p in SIDE["panel"]], 9, 4))
	m.solid("fixed", "breakers", f, outline, 0, 2.4, "gloss", 0.8)
	for k, p in enumerate(SIDE["bolts"]):
		front.cross(m, f"breakers.{k}", f.moved(0, 0, 2.4), *at(*p), 4.0, "steel", 1.2)
	for n, p in enumerate(SIDE["tabs"]):
		t = f.moved(*at(*p), 2.4)
		m.solid("fixed", f"breaker.{n}.seat", t, rectangle(7.6, 17, 0.8), 0, 1.0, "dark", 0.2)
		m.solid("fixed", f"breaker.{n}", t, rounded([(-3.2, -8), (3.2, -8), (3.2, 7), (0, 9), (-3.2, 7)], 0.6, 2), 0.8, 11, "blue", 1.0)
	m.turned("fixed", "breakers.stud", f, *at(*SIDE["stud"]), [(8, 0), (8, 4), (6.6, 5.4)], "steel", 24, smooth=False)
	for s in (1, -1):
		g, on = aside(s * AHEAD["half"], s)
		for k, p in enumerate(SIDE["rivets"]):
			front.cross(m, f"ahead.{s}.{k}", g, *on(*p), 4.6, "steel", 1.6)
		g, on = aside(CABIN["console"]["starboard" if s > 0 else "port"], s)
		for k, p in enumerate(SIDE["upper"]):
			front.cross(m, f"side.{s}.{k}", g, *on(*p), 5.2, "steel", 1.8)
	f, at = aside(CABIN["console"]["starboard"])
	outline = wound(np.array([at(*p) for p in SIDE["strip"]]))
	m.solid("fixed", "pushers", f, outline, 0, 1.2, "black", 0.3)
	g = f.moved(0, 0, 1.2)
	for i, x in enumerate(SIDE["columns"]):
		for j in range(9):
			u, v = at(x - 0.4 * j * 0.8, 1210 - 15.4 * j - 4 * i)
			m.turned("fixed", f"pusher.{i}.{j}", g, u, v, [(4.4, 0), (4.4, 1.2), (3.2, 1.8), (3.0, 5), (2.2, 5.6)], "black", 14, smooth=False)
			m.flat("fixed", f"pusher.{i}.{j}.ring", g, circle(2.0, 12) + [u, v], 5.7, "white")
			m.flat("fixed", f"pusher.{i}.{j}.word", g, rectangle(1.6, 7.0) + [u + 7.6, v], 0.12, "white")
	# a black pull on a bracket under the panel
	f, at = aside(CABIN["console"]["starboard"] + 14)
	x, z = SIDE["knob"]
	k = kit.Face((x - 20, CABIN["console"]["starboard"] + 24, z), (0, 1, 0), (0, 0, 1))
	m.box("fixed", "pull.bracket", (x - 34, CABIN["console"]["starboard"] + 22, z + 8), (1.2, 26, 30), "plate", bevel=0.4)
	m.turned("fixed", "pull.nut", k, 0, 0, [(9, -14), (9, -4), (7.6, -2)], "metal", 6, smooth=False)
	m.turned("fixed", "pull", k, 0, 0, [(5, -4), (5, 9), (13, 10), (15, 12.5), (15, 16), (12, 19), (9, 19.4)], "black", 28)


def build(m):
	m.lit = "console"
	body(m)
	switches(m)
	buttons(m)
	radio(m)
	audio(m)
	cover(m)
	strip(m)
	breakers(m)
