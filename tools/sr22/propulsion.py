#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.

"""The SR22's and SR22T's engine, propeller and drag, fitted to the manuals' tables.

usage: python3 -I propulsion.py [--go FOLDER] [--cases]

No source gives an engine power chart, a propeller map or a drag polar, so all three are worked out here:

- the engine's brake power is fitted to the SR22's cruise table, which prints it by speed, manifold pressure,
  height and temperature;
- the propellers' blades (BLADES: the SR22's guessed, both the SR22T's measured off photos) are run through blade
  element and momentum theory at every inflow angle from standing to stopped, their sections losing lift and gaining
  drag as they near the speed of sound;
- the drag polar and one factor on the propeller's thrust are fitted to both aircraft's cruise speeds and climb
  rates in the standard atmosphere, then checked on the glide, which none of the fit has seen.

The SR22T's manual was flown with three blades; the four on ours are checked against the maker's comparison of the two.

Prints how far each table is missed; --go writes the propellers' charts for the flight core. Takes about 20 s.
"""

import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = json.load(open(os.path.join(HERE, "facts.json")))

FOOT, INCH, POUND, KNOT, HORSE, MERCURY = 0.3048, 0.0254, 0.45359237, 0.514444, 745.699872, 3386.389
GRAVITY = 9.80665
RADIUS = 39 * INCH  # 78 in across
AREA = 144.9 * FOOT ** 2  # the wing
RATED = {"SR22": (310 * HORSE, 2700), "SR22T": (315 * HORSE, 2500)}
STATION = 30 * INCH / RADIUS  # Hartzell gives blade angles at 30 in

# The blades: radius, chord over the radius, thickness over the chord, twist against that at 30 in, radians, and the
# sweep of the quarter chord, radians. The SR22's aluminium F7694 is guessed: a wide metal blade of about 100 activity
# factor, its twist the helix of its best cruise. The composite N7605, of which the SR22T's manual flies three, and the
# blade of the four on ours were each measured off a photo (facts.json, "propeller shape").


def metal():
    share = np.array([0.18, 0.30, 0.45, 0.60, 0.75, 0.90, 0.97, 1.00])
    helix = np.arctan(1.0 / (np.pi * share)) - np.arctan(1.0 / (np.pi * STATION))
    return {"blades": 3, "share": share, "chord": np.array([0.070, 0.110, 0.150, 0.160, 0.148, 0.118, 0.085, 0.040]),
            "thick": np.array([0.35, 0.21, 0.13, 0.10, 0.082, 0.068, 0.062, 0.060]), "twist": helix, "sweep": 0 * share}


def composite(blades):
    shape = FACTS["propeller shape"]["four"] if blades == 4 else FACTS["propeller shape"]
    out, lead, trail, twist, _, thick = np.array(shape["blade"]).T
    out, chord, quarter = out[2:], (lead - trail)[2:], (lead - (lead - trail) / 4)[2:]
    return {"blades": blades, "share": out / 39, "chord": chord / 39, "thick": thick[2:],
            "twist": np.radians(twist[2:] - np.interp(30, out, twist[2:])), "sweep": np.arctan(np.gradient(quarter, out))}


BLADES = {"F7694": metal(), "N7605": composite(3), "four": composite(4)}
TOP, FALL, WIDE = 1.45, 0.8, 1.8  # the most lift of a section up to Mach 0.4, what it loses by Mach, and how much lift past it the stall takes. Guessed
ZERO = -3.5  # degrees, the sections' angle of no lift. Guessed
KORN = 0.94  # how late their drag rises with speed: 0.87 for older sections, 0.95 for supercritical ones (Mason's Korn equation). Fitted to the cruise tables

PITCHES = np.arange(10.0, 36.1, 2.0)  # blade angle at 30 in, degrees
INFLOWS = np.array([-20, -12, -6, 0, 3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36, 40, 45, 52, 60, 70, 80, 90.0])  # at 0.75 of the radius
MACHS = np.array([0.4, 0.6, 0.66, 0.72, 0.78])  # of the flow there: the tip's is a quarter to a third more


def crossing(function, low, high):
    """Where a function changes sign between two points, by halving."""
    rising = function(high) > 0
    for _ in range(40):
        middle = (low + high) / 2
        if (function(middle) > 0) == rising:
            high = middle
        else:
            low = middle
    return (low + high) / 2


def fitted(miss, start, low=None, high=None):
    """The least squares of a vector of misses, by damped Gauss-Newton steps held inside bounds."""
    x = np.array(start, float)
    low = np.full(len(x), -np.inf) if low is None else np.array(low, float)
    high = np.full(len(x), np.inf) if high is None else np.array(high, float)
    damp, best = 1e-3, miss(x)
    for _ in range(200):
        slope = np.array([(miss(x + step) - best) / 1e-6 for step in np.eye(len(x)) * 1e-6]).T
        square = slope.T @ slope
        move = np.linalg.solve(square + damp * np.diag(np.diag(square) + 1e-12), -slope.T @ best)
        trial = np.clip(x + move, low, high)
        there = miss(trial)
        if there @ there < best @ best:
            done = np.abs(trial - x).max() < 1e-9
            x, best, damp = trial, there, damp / 5
            if done:
                break
        else:
            damp *= 5
            if damp > 1e9:
                break
    return x


def atmosphere(altitude, offset=0.0):
    """Pressure Pa, temperature K, density kg/m3 at a pressure altitude, m."""
    temperature = 288.15 - 0.0065 * altitude
    pressure = 101325 * (temperature / 288.15) ** 5.25588
    warm = temperature + offset
    return pressure, warm, pressure / (287.053 * warm)


def true_speed(knots, altitude, offset=0.0):
    """True airspeed, m/s, of a calibrated one: near enough at these speeds, compressibility left in."""
    pressure, warm, density = atmosphere(altitude, offset)
    impact = 101325 * ((1 + 0.2 * (knots * KNOT / 340.294) ** 2) ** 3.5 - 1)
    mach = np.sqrt(5 * ((impact / pressure + 1) ** (1 / 3.5) - 1))
    return mach * np.sqrt(1.4 * 287.053 * warm)


def section(angle, thick, mach=0.0):
    """A blade section's lift and drag at any angle, radians: a cambered section, then a flat plate past the stall.

    Where it stalls and how gradually is guessed. With speed its lift slope grows (Prandtl and Glauert), it stalls
    earlier, by about what thin sections lose in a tunnel, and its drag rises past the critical Mach number (Korn's
    equation and Lock's fourth power law, as the flight core's rotors have it)."""
    camber = np.radians(-ZERO)
    angle = (angle + np.pi) % (2 * np.pi) - np.pi
    attached = 5.9 * (angle + camber) / np.sqrt(1 - np.minimum(mach, 0.8) ** 2)
    top = TOP - FALL * np.clip(mach - 0.4, 0, 0.45)
    bottom = -0.9
    plate = 1.9 * np.sin(angle) * np.cos(angle)
    stall = np.clip((np.abs(attached - 0.2) - (top - 0.25)) / WIDE, 0, 1)
    stall = stall * stall * (3 - 2 * stall)
    held = np.clip(attached, bottom, top)
    lift = held * (1 - stall) + plate * stall
    drag = 0.0065 + 0.012 * np.maximum(thick - 0.06, 0) / 0.1 + 0.009 * (np.clip(attached, -1.5, 1.6) - 0.45) ** 2
    critical = KORN - np.minimum(thick, 0.2) - np.abs(held) / 10 - (0.1 / 80) ** (1 / 3)
    wave = np.minimum(20 * np.maximum(mach - critical, 0) ** 4, 0.12)
    return lift, (drag + wave) * (1 - stall) + (0.03 + 1.9 * np.sin(angle) ** 2 + wave) * stall


def disc(blade, axial, turning, pitch, sound=1e9, side=0.0):
    """Forces of the propeller, blade element against annulus momentum, for unit density.

    axial and the speed of sound m/s, turning rad/s, pitch degrees at 30 in; all broadcast. side is an in-plane wind
    against the blades, taken by them and not by the momentum. Returns thrust N, torque N m."""
    axial, turning, pitch, sound = np.broadcast_arrays(*(np.asarray(v, float) for v in (axial, turning, pitch, sound)))
    edges = np.linspace(blade["share"][0], 1.0, 25)
    share = (edges[1:] + edges[:-1]) / 2
    radius, width = share * RADIUS, np.diff(edges) * RADIUS
    chord = np.interp(share, blade["share"], blade["chord"]) * RADIUS
    thick = np.interp(share, blade["share"], blade["thick"])
    twist = np.interp(share, blade["share"], blade["twist"])
    sweep = np.cos(np.interp(share, blade["share"], blade["sweep"]))
    v = axial[..., None]
    spin = turning[..., None] * radius + side
    set_ = np.radians(pitch)[..., None] + twist
    solid = blade["blades"] * chord
    induced, swirl = np.zeros_like(spin + v), np.zeros_like(spin + v)
    for turn in range(400):
        through, round_ = v + induced, spin - swirl
        flow = np.arctan2(through, round_)
        speed2 = through ** 2 + round_ ** 2
        lift, drag = section(set_ - flow, thick, np.sqrt(speed2) / sound[..., None] * sweep)
        sine, cosine = np.sin(flow), np.cos(flow)
        push = 0.5 * speed2 * solid * (lift * cosine - drag * sine)  # per metre of radius
        drive = 0.5 * speed2 * solid * (lift * sine + drag * cosine)
        slant = np.maximum(np.abs(sine), 0.02)
        loss = 2 / np.pi * np.arccos(np.clip(np.exp(-blade["blades"] / 2 * (1 - share) / (share * slant)), 0, 1))
        loss = np.maximum(loss, 0.05)
        load = push / (4 * np.pi * radius * loss)
        root = v * v / 4 + load
        wanted = np.where(root > 0, -v / 2 + np.sqrt(np.maximum(root, 0)), -v / 2)
        wanted = np.clip(wanted, -np.abs(v) * 0.5 if np.ndim(v) else None, None)
        flux = 4 * np.pi * radius * loss * np.maximum(np.abs(v + wanted), 0.5)
        around = np.clip(drive / flux, -0.3 * np.abs(spin) - 1, 0.3 * np.abs(spin) + 1)
        gain = 0.25 if turn < 200 else 0.08
        change = gain * np.maximum(np.abs(wanted - induced).max(), np.abs(around - swirl).max())
        induced += gain * (wanted - induced)
        swirl += gain * (around - swirl)
        if change < 1e-5:
            break
    return (push * width).sum(-1), (drive * width * radius).sum(-1)


def charts(blade):
    """Coefficients over inflow angle and blade angle, on the dynamic pressure of the flow at 0.75 of the radius and
    the disc's area (and radius, for torque): so that a stopped propeller and a standing aircraft both have one.
    Thrust and torque are by that flow's Mach number first."""
    flow, pitch = np.meshgrid(np.radians(INFLOWS), PITCHES, indexing="ij")
    speed = 250.0
    axial, turning = speed * np.sin(flow), speed * np.cos(flow) / (0.75 * RADIUS)
    unit = 0.5 * speed ** 2 * np.pi * RADIUS ** 2
    made = [disc(blade, axial, turning, pitch, speed / mach) for mach in MACHS]
    # A side wind of a small angle met by each blade as it goes round: the once-a-turn part of thrust, held at its
    # radius, is the yawing moment of an inflow from below, and that of torque the force across the shaft.
    small = 0.05 * speed * np.ones_like(axial)  # of the whole flow, so that it holds standing still
    sound = speed / 0.6
    plus, minus = disc(blade, axial, turning, pitch, sound, small[..., None]), disc(blade, axial, turning, pitch, sound, -small[..., None])
    arm = 0.72 * RADIUS
    yaw = (plus[0] - minus[0]) / 2 * arm / 2 / 0.05
    normal = (plus[1] - minus[1]) / 2 / arm / 2 / 0.05
    # Where a blade stalls as it goes round, the difference between two of its places is no slope: held to the range
    # the blades that fly give.
    most = 0.02 * blade["blades"]
    return {"thrust": np.array([m[0] for m in made]) / unit, "torque": np.array([m[1] for m in made]) / (unit * RADIUS),
            "yaw": np.clip(yaw / (unit * RADIUS), 0, most), "normal": np.clip(normal / unit, 0, most)}


def look(chart, flow, pitch, mach=0.0):
    """A chart read at an inflow angle, a blade angle, degrees, and a Mach number, straight between its points."""
    if np.ndim(chart) == 3:
        k = int(np.clip(np.searchsorted(MACHS, mach) - 1, 0, len(MACHS) - 2))
        c = np.clip((mach - MACHS[k]) / (MACHS[k + 1] - MACHS[k]), 0, 1)
        chart = chart[k] * (1 - c) + chart[k + 1] * c
    i = int(np.clip(np.searchsorted(INFLOWS, flow) - 1, 0, len(INFLOWS) - 2))
    j = int(np.clip(np.searchsorted(PITCHES, pitch) - 1, 0, len(PITCHES) - 2))
    a = np.clip((flow - INFLOWS[i]) / (INFLOWS[i + 1] - INFLOWS[i]), 0, 1)
    b = np.clip((pitch - PITCHES[j]) / (PITCHES[j + 1] - PITCHES[j]), 0, 1)
    return (chart[i, j] * (1 - a) + chart[i + 1, j] * a) * (1 - b) + (chart[i, j + 1] * (1 - a) + chart[i + 1, j + 1] * a) * b


def pushed(chart, speed, turning, pitch, density, sound):
    """Thrust N and torque N m."""
    flow = np.degrees(np.arctan2(speed, turning * 0.75 * RADIUS))
    square = speed ** 2 + (turning * 0.75 * RADIUS) ** 2
    unit, mach = 0.5 * density * square * np.pi * RADIUS ** 2, np.sqrt(square) / sound
    return look(chart["thrust"], flow, pitch, mach) * unit, look(chart["torque"], flow, pitch, mach) * unit * RADIUS


def governed(chart, speed, turning, torque, density, sound, low, high):
    """The blade angle that takes a torque at a speed of turning, and the thrust there."""
    miss = lambda pitch: pushed(chart, speed, turning, pitch, density, sound)[1] - torque
    if miss(low) > 0:
        return low, pushed(chart, speed, turning, low, density, sound)[0]
    if miss(high) < 0:
        return high, pushed(chart, speed, turning, high, density, sound)[0]
    pitch = crossing(miss, low, high)
    return pitch, pushed(chart, speed, turning, pitch, density, sound)[0]


def table(name, aircraft):
    return next(t for t in FACTS["performance tables"] if t["name"] == name and t["aircraft"] == aircraft)["rows"]


def engine():
    """Brake power of the IO-550-N as a share of rated, from speed (share of 2,700), manifold pressure (share of sea
    level's), outside pressure (share) and temperature: fitted to the cruise table's three columns."""
    rows = []
    for row in table("cruise", "SR22"):
        for offset, column in ((-30, 3), (0, 6), (30, 9)):
            pressure, warm, _ = atmosphere(row[0] * FOOT, offset)
            rows.append((row[1] / 2700, row[2] / 29.92, pressure / 101325, warm / 288.15, row[column] / 100))
    n, m, p, t, want = np.array(rows).T
    form = lambda x: power(x, n, m, p, t)
    fit = fitted(lambda x: form(x) - want, [1.2, 0.05, 0.1, 0.5])
    miss = (form(fit) - want) * 100
    print("engine: P = n ((%.4f m - %.4f p) / t^%.3f - %.4f)" % (fit[0], fit[1], fit[3], fit[2]))
    print("engine power, share of 310 hp: median miss %.1f, worst %.1f points over %d values" % (np.median(np.abs(miss)), np.abs(miss).max(), len(miss)))
    return fit


def power(x, n, m, p, t):
    return n * ((x[0] * m - x[1] * p) / t ** x[3] - x[2])


def full(altitude):
    """The SR22's manifold pressure at full throttle, inHg, from the cruise table's 2,700 rpm rows."""
    rows = [(r[0], r[2] / (atmosphere(r[0] * FOOT)[0] / MERCURY)) for r in table("cruise", "SR22") if r[1] == 2700]
    share = np.interp(altitude, *np.array(rows).T)
    return share * atmosphere(altitude * FOOT)[0] / MERCURY


def noise(warm):
    """The speed of sound, m/s."""
    return np.sqrt(1.4 * 287.053 * warm)


def main():
    x = engine()
    maps = {name: charts(blade) for name, blade in BLADES.items()}
    flown = {"SR22": "F7694", "SR22T": "N7605"}
    stops = {"F7694": 14.1, "N7605": 12.2, "four": FACTS["propeller shape"]["four"]["stop"]}
    turning = lambda rpm: rpm * 2 * np.pi / 60
    for name, chart in maps.items():
        print("propeller %s: best efficiency at blade angles, slow and at Mach 0.72" % name,
              {int(b): " ".join("%.2f" % max(look(chart["thrust"], f, b, m) * np.tan(np.radians(f)) * 0.75 / max(look(chart["torque"], f, b, m), 1e-9)
                                for f in np.arange(6, 40, 1.0) if look(chart["thrust"], f, b, m) > 0) for m in (0.4, 0.72)) for b in (14, 18, 22, 26, 30, 34)})

    cases = []  # aircraft, kind, weight lb, true speed m/s, air (density, speed of sound), turning, brake power W, wanted, altitude ft
    def case(aircraft, kind, weight, speed, altitude, rpm, brake, wanted):
        _, warm, density = atmosphere(altitude * FOOT)
        cases.append((aircraft, kind, weight, speed, (density, noise(warm)), turning(rpm), brake, wanted, altitude))
    for row in table("cruise", "SR22"):
        case("SR22", "cruise", 3400, row[7] * KNOT, row[0], row[1], row[6] / 100 * RATED["SR22"][0], row[7])
    for row in table("cruise", "SR22T"):
        case("SR22T", "cruise", 3400, row[5] * KNOT, row[0], 2500, row[1] / 100 * RATED["SR22T"][0], row[5])
    for row in table("enroute climb rate, ft/min", "SR22"):
        pressure, warm, density = atmosphere(row[1] * FOOT)
        brake = power(x, 1.0, full(row[1]) / 29.92, pressure / 101325, warm / 288.15) * RATED["SR22"][0]
        case("SR22", "climb", row[0], true_speed(row[2], row[1] * FOOT), row[1], 2700, brake, row[-1])
    for row in table("enroute climb rate, ft/min", "SR22T"):
        if row[1] <= 18000:
            case("SR22T", "climb", row[0], true_speed(row[2], row[1] * FOOT), row[1], 2500, RATED["SR22T"][0], row[-1])

    pull = lambda name, c: governed(maps[name], c[3], c[5], c[6] / c[5], *c[4], stops[name], 35.0)
    thrusts = [pull(flown[c[0]], c) for c in cases]

    def missed(v, whole=False):
        out = []
        for i, c in enumerate(cases):
            weight = c[2] * POUND * GRAVITY
            q = 0.5 * c[4][0] * c[3] ** 2 * AREA
            factor = v[3] if c[0] == "SR22" else v[4]
            drag = (v[0] if c[0] == "SR22" else v[5]) + v[1] * (weight / q - v[2]) ** 2
            spare = thrusts[i][1] * factor - drag * q
            if c[1] == "cruise":
                slope = 2 * drag * q / c[3] + thrusts[i][1] / c[3]  # N by m/s: how the balance moves with speed
                out.append(spare / slope / KNOT)  # knots
            else:
                out.append((spare * c[3] / weight / FOOT * 60 - c[7]) / (1 if whole else 25))  # ft/min
        return np.array(out)

    fit = fitted(missed, [0.025, 0.045, 0.15, 1.0, 1.0, 0.025], [0.015, 0.03, -0.2, 0.6, 0.6, 0.015], [0.04, 0.2, 0.6, 1.2, 1.2, 0.04])
    print("drag polar: CD = %.4f + %.4f (CL - %.3f)^2; thrust factor SR22 %.3f, SR22T %.3f, its own CD0 %.4f" % tuple(fit))
    whole = missed(fit, True)
    print("all the misses, squared and summed: %.1f" % (missed(fit) @ missed(fit)))
    for aircraft in RATED:
        for kind, unit in (("cruise", "KTAS"), ("climb", "ft/min")):
            some = np.array([m for m, c in zip(whole, cases) if c[0] == aircraft and c[1] == kind])
            print("%s %s: median miss %.1f, worst %.1f %s of %d" % (aircraft, kind, np.median(np.abs(some)), some[np.abs(some).argmax()], unit, len(some)))
    if "--cases" in sys.argv:
        for m, c, pulled in zip(whole, cases, thrusts):
            print(c[0], c[1], c[2], "%5.0f ft %.0f m/s pitch %.1f thrust %.0f want %s miss %.1f" % (c[8], c[3], *pulled, c[7], m))

    # The maker flew its four blades against the three on the SR22T at 85% power, 3,600 lb.
    better = next(p for p in FACTS["propeller"] if p["name"].startswith("four-blade"))["value"]
    speeds = {r[0]: r[5] for r in table("cruise", "SR22T") if r[1] == 85}
    gains = []
    for altitude, wanted in better.items():
        altitude = int(altitude)
        _, warm, density = atmosphere(altitude * FOOT)
        speed = np.interp(altitude, sorted(speeds), [speeds[a] for a in sorted(speeds)]) * KNOT
        c = ("SR22T", "", 3600, speed, (density, noise(warm)), turning(2500), 0.85 * RATED["SR22T"][0])
        three, four = pull("N7605", c), pull("four", c)
        gains.append((altitude, (four[1] - three[1]) * fit[4] / (3 * three[1] * fit[4] / speed) / KNOT, wanted))
    print("four blades over three, cruise, KTAS (the maker's):", ", ".join("%d ft %+.1f (%+.1f)" % g for g in gains))
    climbs = []
    for i, c in enumerate(cases):
        if c[0] == "SR22T" and c[1] == "climb" and c[2] == 3600:
            climbs.append((pull("four", c)[1] - thrusts[i][1]) * fit[4] * c[3] / (c[2] * POUND * GRAVITY) / FOOT * 60 / c[7] * 100)
    print("four blades over three, climb (the maker's 5%%): %.1f%% low, %.1f%% at 18,000 ft" % (climbs[0], climbs[-1]))

    # The take-off roll at sea level, 3,600 lb, flaps half: the drag of flaps and wheels, the lift rolling level and the
    # wheels' friction are guessed.
    for aircraft, name, factor, lift, wanted in (("SR22", "F7694", fit[3], 75, 1082), ("SR22T", "N7605", fit[4], 79, 1517), ("SR22T", "four", fit[4], 79, 0)):
        speeds, mass = np.linspace(0.5, lift * KNOT, 14), 3600 * POUND
        rate = turning(RATED[aircraft][1])
        pulls = np.array([governed(maps[name], s, rate, RATED[aircraft][0] / rate, 1.225, 340.3, stops[name], 35.0) for s in speeds])
        q = 0.5 * 1.225 * speeds ** 2 * AREA
        net = pulls[:, 1] * factor - 0.045 * q - 0.03 * (mass * GRAVITY - 0.6 * q)
        far = np.trapezoid(mass * speeds / net, speeds) / FOOT
        print("%s %s take-off: standing thrust %.0f N at %.1f degrees; roll %.0f ft, the manual's %d" % (aircraft, name, pulls[0, 1] * factor, pulls[0, 0], far, wanted))

    # The glide at 92 KIAS, 3,600 lb, the propeller turned by the air at its low stop against a dead engine. What it
    # takes to turn that engine no source says: found as the torque that gives the manuals' ratios.
    pressure, warm, density = atmosphere(1500.0)
    speed, sound = true_speed(91, 1500.0), noise(warm)
    q = 0.5 * density * speed ** 2 * AREA
    weight = 3600 * POUND * GRAVITY
    def glide(aircraft, name, torque):
        """The ratio, and the propeller's speed, rad/s: nothing where the air cannot turn it."""
        low, bare, chart = stops[name], fit[0] if aircraft == "SR22" else fit[5], maps[name]
        clean = bare + fit[1] * (weight / q - fit[2]) ** 2
        steps = np.linspace(300, 20, 113)
        over = [pushed(chart, speed, s, low, density, sound)[1] + torque for s in steps]
        for a, b, u, w in zip(steps, steps[1:], over, over[1:]):
            if u > 0 >= w:
                rest = crossing(lambda s: pushed(chart, speed, s, low, density, sound)[1] + torque, b, a)
                return weight / (clean * q - pushed(chart, speed, rest, low, density, sound)[0]), rest
        return weight / (clean * q), 0.0
    for aircraft, name, wanted in (("SR22", "F7694", 8.8), ("SR22T", "N7605", 8.6), ("SR22T", "four", 0)):
        print(aircraft, name, "glide, the manual's %.1f:" % wanted, ", ".join("%d N m %.1f at %.0f rpm" % ((torque,) + tuple(v * k for v, k in zip(glide(aircraft, name, torque), (1, 30 / np.pi)))) for torque in range(0, 241, 30)))
    if "--go" in sys.argv:
        written(maps, sys.argv[sys.argv.index("--go") + 1])


def written(maps, folder):
    """The charts as Go: those that fly, and the manual's three blades for the SR22T's tests."""
    row = lambda values: "{" + ", ".join("%.4f" % v if abs(v) >= 5e-5 else "0" for v in values) + "}"
    flat = lambda values, deep: "".join("%s%s,\n" % ("\t" * deep, row(v)) for v in values)
    head = """// Mochi world: %s
// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Written by apps/air/tools/sr22/propulsion.py; change that and run it again.

package sr22

import (
	"world/games/air/flight"
)
"""
    def one(name, chart, note):
        text = "\n%s\nvar %s = flight.Propeller{\n\tRadius:  %.4f,\n" % (note, name, RADIUS)
        for field, values in (("Machs", MACHS), ("Inflows", np.radians(INFLOWS)), ("Pitches", np.radians(PITCHES))):
            text += "\t%-8s []float64%s,\n" % (field + ":", row(values))
        for field in ("thrust", "torque"):
            text += "\t%s: [][][]float64{\n%s\t},\n" % (field.capitalize(), "".join("\t\t{\n%s\t\t},\n" % flat(layer, 3) for layer in chart[field]))
        for field in ("yaw", "normal"):
            text += "\t%s: [][]float64{\n%s\t},\n" % (field.capitalize(), flat(chart[field], 2))
        return text + "}\n"
    open(os.path.join(folder, "propeller.go"), "w").write(head % "The SR22's propellers"
        + one("aluminium", maps["F7694"], """// aluminium is the SR22's three-bladed Hartzell with F7694 blades, 78 in across,
// by blade element theory. No source gives the blades' chord or twist: guessed.""")
        + one("composite", maps["four"], """// composite is the SR22T's four-bladed Hartzell, 78 in across, by the same
// theory from blades measured off a photo."""))
    open(os.path.join(folder, "stock_test.go"), "w").write(head % "The SR22T's stock propeller, for its tests"
        + one("stock", maps["N7605"], """// stock is the three-bladed composite Hartzell with N7605 blades the SR22T's
// manual was flown with, its blades measured off a photo."""))


if __name__ == "__main__":
    main()
