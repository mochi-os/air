"""Reads Airbus's CAD three-view of the A330-200 into named lines (cad.json).

    python3 -I cad.py VTP88.dxf cad.json

The DWG is references.json's cadA330vtp88 (1:1, millimetres); LibreDWG's dwg2dxf turns it into the DXF. Each line is
picked by a point it passes through, so a changed drawing fails here rather than handing the build another line.

Frame, millimetres: s aft from the nose, y to port, z up from the middle of the constant fuselage section. The side
view gives [s, z], the front view [y, z] and the top view [s, y]. The drawing is mirrored about y = 0, so one side is
kept, y positive.
"""
import json
import math
import sys

NOSE_SIDE, NOSE_TOP, MIDDLE, AXIS = -100551.766, -75479.8, 683.0, -3111.0
VIEWS = {  # the sheet's window for each view, and how it lands in the frame
    "side": ((-101000, -40000, -9000, 9100), lambda p: (p[0] - NOSE_SIDE, p[1] - AXIS)),
    "front": ((-31000, 31500, -9000, 9100), lambda p: (p[0] - MIDDLE, p[1] - AXIS)),
    "top": ((-31000, 31500, -76000, -15000), lambda p: (p[1] - NOSE_TOP, p[0] - MIDDLE)),
}
REACH = 3.0  # mm a seed may stand off the line it names
SIMPLE = 0.5  # mm a dropped point may stand off what is kept
GAP = 35.0  # mm two pieces of one line may stand apart: the fuselage's side breaks by 32 at the tailplane's root

# name: (view, [seed, ...]); several seeds name the pieces of one line, joined end to end in this order
SEEDS = {
    # fuselage
    "nose": ("side", [(21.4, -154.8), (694, 449.4), (1810.3, 1222.7)]),
    "crown": ("side", [(9327.6, 2818.4)]),
    "keel_nose": ("side", [(1646.9, -1514)]),
    "keel": ("side", [(7907.7, -2768.8)]),
    "keel_aft": ("side", [(42267.9, -2390.3)]),
    "tail": ("side", [(57026, 1597.6)]),
    "side": ("top", [(8940, 2811), (49652.2, 1740.7), (51058.2, 1446.3), (57329, 346.4)]),
    "section": ("front", [(0, 2819.1)]),
    "radome": ("front", [(401.4, 671.8)]),
    "tail_joint": ("side", [(56982.1, 1924.6)]),
    # belly fairing
    "fairing_front": ("side", [(17221.3, -1562.9)]),
    "fairing_aft": ("side", [(35764.9, -2241.7)]),
    "fairing_bottom": ("side", [(26688.9, -3260.5)]),
    "fairing_section": ("front", [(2670.7, -3089.9)]),
    "fairing_section_front": ("front", [(1864.9, -2403.2)]),
    "fairing_shoulder": ("front", [(2938.9, -246.9)]),
    "fairing_side": ("top", [(20988.9, 2913.4), (28760.2, 3330)]),
    # wing
    "wing_leading": ("top", [(20328.4, 3981.3)]),
    "wing_trailing": ("top", [(30624.8, 7146.9), (34350.9, 18687.3)]),
    "wing_front": ("front", [(10161.9, 163.9)]),
    "wing_side_upper": ("side", [(19615.1, -644.8)]),
    "wing_side_lower": ("side", [(35475.3, 1283.4)]),
    "wing_side_trailing": ("side", [(36761.5, 1021.6)]),
    "winglet_side": ("side", [(36998.2, 1384.6)]),
    "winglet_side_trailing": ("side", [(39008.4, 2737.7)]),
    "winglet_side_tip": ("side", [(38265.6, 2779.9)]),
    "winglet_root": ("top", [(37240.6, 28799.3)]),
    "winglet_tip": ("top", [(38264.8, 30123.4)]),
    "slat": ("top", [(24973.2, 9849.5)]),
    "spoiler_front": ("top", [(29084.7, 7854.8)]),
    "flap_inner": ("top", [(29558.1, 6037.8)]),
    "flap_outer": ("top", [(33867.3, 19183.8)]),
    "flap_kink": ("top", [(30519.1, 9362.7)]),
    "flap_end": ("top", [(33914.7, 19438.5)]),
    "aileron": ("top", [(35051.8, 23000.1)]),
    "aileron_inner": ("top", [(34236.8, 19971.9)]),
    "aileron_outer": ("top", [(37627.4, 27830.6)]),
    # engine and pylon
    "nacelle_top": ("top", [(17991, 9298.6)]),
    "nacelle_side": ("side", [(18056, -2588.6)]),
    "nacelle_front": ("front", [(9263.2, -989.4)]),
    "nacelle_lip": ("front", [(9291.9, -4026.5)]),
    "nacelle_throat": ("front", [(8440.4, -1832.3)]),
    "nacelle_joint": ("side", [(18543.3, -2951.1)]),
    "nacelle_exit": ("side", [(22351.3, -2893.6)]),
    "core_bottom": ("side", [(22545.3, -3544.9)]),
    "plug_top": ("side", [(24943.6, -2386.2)]),
    "plug_bottom": ("side", [(24906, -2844.7)]),
    "pylon_top": ("side", [(24110.8, -539.8)]),
    "pylon_bottom": ("side", [(27870.6, -1127.2)]),
    "pylon_plan": ("top", [(21231.9, 9344.5)]),
    "core_plan_outer": ("top", [(22820.6, 10176.6)]),
    "core_plan_inner": ("top", [(22646.5, 8456.6)]),
    # flap track fairings, outermost first
    "track_side_4": ("side", [(30826.8, -54.3)]),
    "track_side_3": ("side", [(30876.9, -643.2)]),
    "track_side_2": ("side", [(30977.7, -916)]),
    "track_side_1": ("side", [(30144.7, -1438.9)]),
    # fin
    "fin": ("side", [(48867.2, 4652.3)]),
    "fin_trailing": ("side", [(57247.5, 7169)]),
    "rudder": ("side", [(53389.4, 3371)]),
    "fin_front": ("front", [(176.6, 11488.2)]),
    "fin_section": ("top", [(47123.6, 128.7)]),
    "fillet_side": ("side", [(46885.2, 2922.9), (49505.9, 3270.2)]),
    "fillet_plan": ("top", [(45500, 54.9)]),
    # tailplane
    "tailplane_leading": ("top", [(55955.3, 9049.4)]),
    "tailplane_trailing": ("top", [(58116.7, 9419.4)]),
    "elevator": ("top", [(56253.4, 6409.2)]),
    "elevator_end": ("top", [(57610.5, 8630.6)]),
    "tailplane_front_upper": ("front", [(9049.7, 2546.3)]),
    "tailplane_front_lower": ("front", [(9207.2, 2375.9)]),
    "tailplane_side": ("side", [(50802, 1610.6)]),
}
# parts whose every line is wanted: name: (view, box s0, s1, z0 or y0, z1 or y1), outlines closed or near it
BOXES = {
    "flight_deck_side": ("side", (1200, 3400, 600, 1400)),
    "flight_deck_front": ("front", (0, 1800, 600, 1400)),
    "flight_deck_plan": ("top", (1000, 3400, 0, 1800)),
    "door_1": ("side", (4900, 6800, -250, 2000)),
    "door_2": ("side", (13800, 15250, -250, 2000)),
    "door_3": ("side", (31850, 33300, 700, 2000)),
    "door_4": ("side", (44800, 46350, -100, 2250)),
    "cargo_front": ("side", (8100, 11000, -2450, -50)),
    "cargo_aft": ("side", (37500, 40600, -2450, 0)),
    "nose_gear": ("side", (3700, 7300, -5000, -2000)),
    "main_gear": ("side", (26000, 31000, -5200, -1800)),
    "main_gear_front": ("front", (3900, 6500, -5200, -1600)),
    "nose_gear_front": ("front", (0, 900, -5200, -1900)),
}


def pairs(path):
    lines = open(path, errors="replace").read().splitlines()
    return [(int(lines[i]), lines[i + 1].strip()) for i in range(0, len(lines) - 1, 2)]


def entities(path):
    """The ENTITIES section's items as (type, [(code, value), ...]). The drawing uses no block references."""
    out, section, current = [], None, None
    for code, value in pairs(path):
        if code == 0:
            current = None
            if value == "SECTION":
                section = "?"
            elif value == "ENDSEC":
                section = None
            elif section == "ENTITIES":
                assert value != "INSERT", "a block reference: the reader does not expand them"
                current = []
                out.append((value, current))
        elif section == "?" and code == 2:
            section = value
        elif current is not None:
            current.append((code, value))
    return out


def arc(p, q, bulge):
    """The points after p along a polyline's arc to q; bulge is the tangent of a quarter of its angle."""
    chord = math.dist(p, q)
    if abs(bulge) < 1e-9 or chord < 1e-9:
        return [q]
    angle = 4 * math.atan(bulge)
    radius = chord / (2 * math.sin(angle / 2))
    lift = radius * math.cos(angle / 2)
    across = ((q[0] - p[0]) / chord, (q[1] - p[1]) / chord)
    centre = ((p[0] + q[0]) / 2 - across[1] * lift, (p[1] + q[1]) / 2 + across[0] * lift)
    start = math.atan2(p[1] - centre[1], p[0] - centre[0])
    count = max(2, int(abs(angle) / 0.05))
    return [(centre[0] + abs(radius) * math.cos(start + angle * i / count),
             centre[1] + abs(radius) * math.sin(start + angle * i / count)) for i in range(1, count + 1)]


def points(kind, codes):
    """An entity as a line of sheet points, or None for what draws nothing."""
    one = lambda code, default=0.0: next((float(v) for c, v in codes if c == code), default)
    if kind == "LINE":
        return [(one(10), one(20)), (one(11), one(21))]
    if kind == "ARC":
        a, b = one(50), one(51)
        b += 360 if b <= a else 0
        count = max(8, int((b - a) / 3))
        flip = -1 if one(230, 1) < 0 else 1
        return [(flip * (one(10) + one(40) * math.cos(math.radians(a + (b - a) * i / count))),
                 one(20) + one(40) * math.sin(math.radians(a + (b - a) * i / count))) for i in range(count + 1)]
    if kind == "ELLIPSE":
        x, y, u, v, ratio, a, b = one(10), one(20), one(11), one(21), one(40), one(41), one(42, 2 * math.pi)
        b += 2 * math.pi if b <= a else 0
        ratio *= -1 if one(230, 1) < 0 else 1
        at = [a + (b - a) * i / 48 for i in range(49)]
        return [(x + u * math.cos(t) - v * ratio * math.sin(t), y + v * math.cos(t) + u * ratio * math.sin(t)) for t in at]
    if kind == "LWPOLYLINE":
        corners = []
        for code, value in codes:
            if code == 10:
                corners.append([float(value), 0.0, 0.0])
            elif code == 20:
                corners[-1][1] = float(value)
            elif code == 42:
                corners[-1][2] = float(value)
        if int(one(70)) & 1:
            corners.append([*corners[0][:2], 0.0])
        out = [tuple(corners[0][:2])]
        for p, q in zip(corners, corners[1:]):
            out += arc(tuple(p[:2]), tuple(q[:2]), p[2])
        return out
    assert kind in ("VIEWPORT",), f"an entity the reader does not know: {kind}"
    return None


def views(path):
    flat = [q for q in (points(*e) for e in entities(path)) if q]
    out = {}
    for name, ((a, b, c, d), move) in VIEWS.items():
        out[name] = [[move(p) for p in q] for q in flat if all(a <= x <= b and c <= y <= d for x, y in q)]
    return out


def length(line):
    return sum(math.dist(a, b) for a, b in zip(line, line[1:]))


def chains(lines, gap=0.6, turn=35):
    """Joins pieces that meet end to end, taking the straightest way on where several meet."""
    lines = [q for q in lines if length(q) > 0.5]
    ends = {}
    cell = lambda p: (round(p[0] / gap), round(p[1] / gap))
    for i, q in enumerate(lines):
        ends.setdefault(cell(q[0]), []).append((i, False))
        ends.setdefault(cell(q[-1]), []).append((i, True))
    used, out = set(), []

    def heading(line):
        """The way the line leaves its last point."""
        back = next((p for p in reversed(line[:-1]) if math.dist(p, line[-1]) > 1), line[0])
        return math.atan2(line[-1][1] - back[1], line[-1][0] - back[0])

    def grow(line):
        while True:
            at, best = line[-1], None
            x, y = cell(at)
            for i, last in [e for u in (-1, 0, 1) for v in (-1, 0, 1) for e in ends.get((x + u, y + v), [])]:
                onward = lines[i][::-1] if last else lines[i]
                if i in used or math.dist(onward[0], at) > gap:
                    continue
                bend = math.degrees(heading(onward[::-1]) + math.pi - heading(line))
                bend = abs((bend + 180) % 360 - 180)
                if bend < turn and (best is None or bend < best[0]):
                    best = (bend, i, onward)
            if best is None:
                return line
            used.add(best[1])
            line = line + best[2][1:]

    for i in sorted(range(len(lines)), key=lambda i: -length(lines[i])):
        if i not in used:
            used.add(i)
            out.append(grow(grow(list(lines[i]))[::-1])[::-1])
    return out


def off(p, a, b):
    """How far p stands off the segment a-b."""
    d = (b[0] - a[0], b[1] - a[1])
    size = d[0] ** 2 + d[1] ** 2
    t = 0 if size == 0 else min(1, max(0, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / size))
    return math.dist(p, (a[0] + t * d[0], a[1] + t * d[1]))


def simple(line, slack=SIMPLE):
    """Drops points that stand within slack of the line without them (Douglas-Peucker)."""
    keep, stack = {0, len(line) - 1}, [(0, len(line) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        far, at = max((off(line[i], line[a], line[b]), i) for i in range(a + 1, b))
        # a closed line's ends coincide: measure from the point then, and always split
        if far > slack:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return [line[i] for i in sorted(keep)]


def through(joined, seed):
    """The one chain that passes the seed."""
    best = min(joined, key=lambda q: min(off(seed, a, b) for a, b in zip(q, q[1:])))
    miss = min(off(seed, a, b) for a, b in zip(best, best[1:]))
    assert miss < REACH, f"no line at {seed}: the nearest is {miss:.1f} mm off"
    return best


def join(pieces):
    """Lays the pieces end to end, the first turned to face the second."""
    if len(pieces) == 1:
        return pieces[0], 0.0
    first, second = pieces[0], pieces[1]
    reach = lambda p, q: min(math.dist(p, q[0]), math.dist(p, q[-1]))
    line = first if reach(first[-1], second) <= reach(first[0], second) else first[::-1]
    widest = 0.0
    for piece in pieces[1:]:
        piece = piece if math.dist(line[-1], piece[0]) <= math.dist(line[-1], piece[-1]) else piece[::-1]
        widest = max(widest, math.dist(line[-1], piece[0]))
        line = line + piece
    return line, widest


def main(source, target):
    joined = {name: chains(lines) for name, lines in views(source).items()}
    out = {"source": "cadA330vtp88", "units": "mm", "frame": __doc__.split("Frame, millimetres: ")[1].split("\n\n")[0].replace("\n", " ").strip().rstrip('"'),
           "lines": {}, "parts": {}}
    whole = lambda line: [[round(a, 1), round(b, 1)] for a, b in simple(line)]
    taken = {}
    for name, (view, seeds) in SEEDS.items():
        pieces = [through(joined[view], seed) for seed in seeds]
        for piece in pieces:
            assert id(piece) not in taken, f"{name} and {taken[id(piece)]} name one line"
            taken[id(piece)] = name
        line, widest = join(pieces)
        assert widest < GAP, f"{name}: its pieces stand {widest:.1f} mm apart"
        if line[0][0] > line[-1][0] + 1:
            line = line[::-1]
        out["lines"][name] = {"view": view, "points": whole(line)}
    for name, (view, (a, b, c, d)) in BOXES.items():
        found = [q for q in joined[view] if all(a <= x <= b and c <= y <= d for x, y in q) and length(q) > 25]
        assert found, f"{name}: nothing in its box"
        out["parts"][name] = {"view": view, "lines": [whole(q) for q in sorted(found, key=lambda q: (-length(q), q[0]))]}
    with open(target, "w") as file:
        json.dump(out, file, separators=(",", ":"))
        file.write("\n")
    print(len(out["lines"]), "lines", sum(len(v["points"]) for v in out["lines"].values()), "points;",
          len(out["parts"]), "parts", sum(len(q) for v in out["parts"].values() for q in v["lines"]), "points")


if __name__ == "__main__":
    main(*sys.argv[1:])
