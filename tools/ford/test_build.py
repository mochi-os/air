# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for build.py: the frame, the joints' signs, the deck's paint mapping
# and the ship file, on a small deck built in Blender; and the provenance rule.
#
# usage: systemd-run --user --collect --wait --pipe --quiet --slice=probe.slice -p MemoryMax=6G -p MemorySwapMax=0 python3 -I /home/alistair/mochi/apps/air/tools/ford/test_build.py
import io, itertools, json, math, re, subprocess, sys, tempfile, unittest
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
from model import Model, pose  # noqa: E402
sys.path.insert(0, str(HERE))
import depth  # noqa: E402
sys.path.insert(0, str(HERE.parent))
import shipcheck  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())

# A deck lopsided on purpose, so a flipped axis shows: it reaches 40 m to port
# and 30 m to starboard, with a notch for one starboard elevator
DECK = {"height": 19.0, "thickness": 0.6,
	"outline": [[-100, -40], [100, -40], [100, 30], [20, 30], [20, 20], [0, 20], [0, 30], [-100, 30]],
	"texture": {"x": [-110, 110], "z": [-45, 35], "pixels": [220, 80]},
	"marks": {"bow_port": [100, -40]},
	# folding down to its aft edge over two plates, 0.3 m over 1.5 and 0.6 over
	# the next 1.5, its underside (18.4) with the second, down to 17.9
	"round": {"points": {"crest_port": [-97, 19.0, -40], "crest_starboard": [-97, 19.0, 30], "knuckle_port": [-98.5, 18.7, -40], "knuckle_starboard": [-98.5, 18.7, 30],
			"lip_port": [-100, 18.1, -40], "lip_starboard": [-100, 18.1, 30]},
		"plates": [["crest_port", "crest_starboard", "knuckle_starboard", "knuckle_port"], ["knuckle_port", "knuckle_starboard", "lip_starboard", "lip_port"]],
		"fascia": {"from": 18.7, "to": 18.1, "foot": 17.9}}}
LAYOUT = {
	"deck": DECK,
	# its surface map: bare non-skid, paint, a steel cover, the tie-downs
	"finish": {"deck": 0.95, "paint": 0.85, "steel": [0.6, 0.2], "fitting": [0.5, 0.5], "covers": ["_cover"], "rubber": 0.8, "fluid": 0.5, "laden": 0.4, "occlusion": [440, 160]},
	# its well's rails half a metre aft of the platform and a metre forward,
	# its hangar deck 8.5 m under the flight deck, a door on its wall
	"elevators": [{"number": 1, "side": 1, "outline": [[0, 20], [20, 20], [20, 30], [0, 30]], "thickness": 0.9,
		"well": {"rails": [-0.5, 21], "hangar": 10.5, "rail": {"width": 1.0, "slot": 0.4, "strip": 0.2, "apart": 0.2, "foot": 8.0, "face": [20.3, 20.8], "rust": 0.5}, "gap": {"y": [10.9, 11.2], "depth": 0.8},
			"opening": {"x": [2, 18], "y": [12, 17], "radius": 1.0, "depth": 0.8,
			"room": {"depth": 6.0, "beyond": 1.0, "above": 0.5, "floor": "brown", "beams": {"count": 2, "width": 0.25, "depth": 0.5}},
			"door": {"gap": [0.3, 0.5], "seam": 0.05, "fitting": {"height": 1.5, "size": [0.3, 0.3, 0.12], "paint": "white"}},
			"sill": {"panel": {"x": [2, 18], "y": [11.3, 11.9], "out": 0.06}, "lip": {"x": [1, 19], "y": [11.9, 11.98], "out": 0.12},
				"fender": {"x": [5, 11], "y": [11.5, 11.98], "out": [0.15, 0.3], "slant": 0.4, "knees": [6.0, 10.0]},
				"comb": {"x": [12, 17.3], "pitch": 0.7, "tooth": 0.35, "depth": 0.4, "out": [0.25, 0.05]}}}}}],
	# a catapult on the bow, angled 5 degrees to port
	"catapults": [{"number": 1, "track": [[0, -10], [90, -10 - 90 * np.tan(np.radians(5))]], "battery": [10, -10.875], "stroke": 90.0,
		# its hinge skewed 0.5 m forward at the starboard end, square to neither track nor ship
		"deflector": {"hinge": [[5, -15.44], [5.5, -5.44]], "depth": 2.5, "linkage": {"pivot": [1.575, -0.4725], "crank": 0.778, "rod": 0.914}}}],
	# a bow station, an elongated hexagon in the deck rising 1 m, and a waist
	# one at a deck edge in a surface 2 cm under it, no tier, windows on three faces
	"consoles": [{"name": "bow", "outline": [[10.4, -2], [11.0, -3.2], [13.0, -3.2], [13.6, -2], [13.0, -0.8], [11.0, -0.8]], "rise": 1.0, "inset": [0.15, 0.45]},
		# 0.1 in from the deck's edge: on it, its outboard face lay in the edge plate's
		{"name": "waist", "outline": [[-30, -39.9], [-26, -39.9], [-27, -38.3], [-29, -38.3]], "top": 18.98, "rise": 0.6, "inset": [0.05, 0.2],
			"tier": 0, "lid": 0.08, "panes": [0, 1, 2, 1]}],
	# a landing line angled to port, one wire with its sheaves and a support,
	# a barricade stanchion lying aft from its head
	"landing": {"line": [[-90, 0], [10, -10]], "wires": [{"number": 1, "x": 30, "ends": [[-62, 19.08, -16], [-58, 19.08, 12]]}], "target": 1,
		# the port sheave's arm turned 20.6 degrees outboard, the starboard's straight forward
		"sheaves": [{"name": "wire_1_port", "centre": [-62, -16.5], "arm": {"angle": 20.6, "offset": 0.52, "length": 3.8, "top": 0.1,
				"profile": [[0.6, 0.08], [1.8, 0.06], [3.3, 0.005], [3.8, 0.004]]}},
			# its head where its own photo puts it, 0.12 m aft and 0.05 out
			{"name": "wire_1_starboard", "centre": [-58, 12.5], "arm": {"angle": 0, "offset": 0.5, "length": 5.1, "top": 0.09,
				"profile": [[0.6, 0.07], [2.3, 0.06], [4.4, 0.005], [5.1, 0.004]], "head": {"shift": [-0.12, 0.05]}}}],
		"supports": [{"wire": 1, "number": 1, "centre": [-61, -9]}],
		"barricade": {"stanchions": [{"side": "port", "hinge": [-50, -30], "tip": [-58, -31]}]}},
	# a run for a jet that needs no catapult, one start on it
	"takeoff": {"line": [[-40, 3], [60, 3]], "width": 8, "starts": [{"name": "start_250", "run": 76.2}]},
	# a whip that lowers aft and to port, and a fixed mast
	"antennas": [{"name": "port_aft", "base": [-70, -39], "length": 6, "lowered": [-0.8, -0.6], "mount": [0.6, 0.7, 0.6]},
		# one tapered, hinged under the deck in a housing of its own
		{"name": "port_forward", "base": [-76, -39], "height": 18.0, "length": 8, "lowered": [0, -1], "taper": [[0, 0], [0, 0.1], [8, 0.04], [8, 0]],
			"housing": [{"kind": "box", "centre": [-76.6, 18.0, -39.0], "size": [1.0, 0.3, 0.3]}]},
		# a square mast with a box on its outboard side
		{"name": "starboard_forward", "base": [80, 25], "length": 12, "width": 0.6,
			"details": [{"name": "box", "kind": "box", "centre": [80, 28, 25.5], "size": [0.4, 0.4, 0.4]}]}],
	"fittings": {"shuttle": {"length": 1.2, "width": 0.4, "height": 0.25, "top": 0.5},
		# a deflector scaled down to fit the fixture's thin deck: its linkage
		# the Ford's search's for a 2.92 m panel, 0.2 thick, every length times 0.829
		"deflector": {"thickness": 0.166, "face": 0.1, "angle": 50, "modules": 6, "rows": 7, "cells": 3, "groove": 0.03, "rib": 0.04,
			"clearance": 0.02, "lug": [0.1, 0.06, 0.04], "stripe": 0.21, "pit": 0.55,
			"linkage": {"attach": 0.686, "bend": 1, "spread": 0.026, "sizes": [0.06, 0.04], "keys": 25},
			# a 2 s raise, fastest at the start
			"motion": {"time": 2.0, "keys": [[0, 0], [0.25, 0.4], [0.5, 0.7], [0.75, 0.9], [1, 1]]}},
		"console": {"lid": 0.1, "tier": 0.12, "skirt": 0.3, "frame": 0.1},
		# a hatch cover 1.0 by 0.7 to port, hinged along its outboard edge
		"hatch": {"hinge": {"length": 0.2, "diameter": 0.06, "at": [0.2, 0.55]}, "handle": {"length": 0.15, "size": 0.03, "height": 0.05, "inset": 0.08, "at": 0.85},
			"covers": [{"centre": [-30.0, -20.0], "length": 1.0, "width": 0.7, "angle": 0.0}]},
		"sheave": {"diameter": 1.0, "height": 0.16, "colour": [242, 242, 236], "triangle": {"width": 0.11, "paint": "red"},
			"arm": {"colour": [148, 154, 161], "root": 0.45, "width": [[0.6, 0.24], [1.8, 0.24], [2.4, 0.2]],
				"head": {"inner": 0.52, "from": 25, "to": 62, "outline": [[0.65, 0.36], [0.66, 0.54], [0.58, 0.64], [0.3, 0.6]], "thickness": 0.02, "inset": 0.06},
				"pin": {"at": [0.58, 0.42], "diameter": 0.025, "height": 0.04, "nut": [0.04, 0.017]}}},
		"support": {"length": 1.45, "pad": 0.28, "width": 0.1, "height": 0.08},
		"stanchion": {"width": 1.0, "head": 1.8, "thickness": 0.15},
		"antenna": {"radius": 0.06}},
	"paint": {"deck": [60, 60, 60]},
	"markings": [],
	# the lens and the lights, which the engine draws from the ship file
	"lens": {"position": [-30, 19.6, -38], "facing": [-1, 0, 0], "cells": 12, "pitch": 0.165,
		"lights": {"datum": [[-30, 19.6, -40], [-30, 19.6, -36]], "cut": [[-30, 20.1, -38.5]], "waveoff": [[-30, 19.9, -39]]}},
	"lights": {"centreline": {"positions": [[-90, 19.0, -10], [-80, 19.0, -10]], "colour": "white", "kind": "recovery"}},
	# an island: a block whose sides lean in, a radome on its plinth, a mast
	# its ends' marks named, as a yardarm's tips are
	"island": {"prisms": [{"name": "block", "bottom": 19.0, "top": 31.0, "outline": [[-20, 20], [-5, 20], [-5, 28], [-20, 28]],
		"upper": [[-19, 21], [-6, 21], [-6, 27], [-19, 27]], "tips": {"port": "block_port_tip", "starboard": "block_starboard_tip"}}],
		"domes": [{"name": "radar", "centre": [-12, 33.0, 24], "radius": 1.5, "plinth": 2.0},
			# an acorn turned on the roof: a drum, a collar, a frustum widening to a cap
			{"name": "acorn", "centre": [-16, 22], "profile": [[31.0, 0.6], [32.0, 0.6], [32.0, 0.8], [33.0, 1.0], [33.6, 0.7], [33.9, 0.0]], "radome": 32.01,
				"mark": "dome_acorn"}],
		"poles": [{"name": "mast", "base": [-12, 24], "bottom": 31.0, "top": 45.0, "radius": 0.5}],
		# a hut aft of it with a glazed level on it (tower.py), its panes facing
		# port, aft and starboard, a deck round it and a railing on that
		"tower": {"middle": [-41, 24], "blocks": [{"name": "hut", "rings": [[22.0, [[-44, 21], [-38, 21], [-38, 27], [-44, 27]]], [19.0, [[-44, 21], [-38, 21], [-38, 27], [-44, 27]]]]}],
			"decks": [{"name": "walk", "outline": [[-45, 20], [-38, 20], [-38, 28], [-45, 28]], "top": 22.0, "fascia": 0.3}], "walls": [],
			"levels": [{"name": "cabin", "floor": 22.0, "sill": 23.0, "head": 24.0, "roof": 24.2, "lean": 0.25, "glass": [[-38, 21], [-44, 21], [-44, 27], [-38, 27]],
				"mullions": [[3.0], [3.0], [3.0]], "back": [], "chairs": []}],
			"railings": [{"path": [[-38, 20.05], [-44.95, 20.05]], "deck": 22.0}], "arrays": [], "housings": [], "aerials": [], "doors": [], "ribs": []},
		# a radar face on its port face
		"panels": [{"name": "radar", "plane": "z=20", "x": [-16, -12], "y": [24, 27]},
			# and a thicker cover on the forward face
			{"name": "cover", "plane": "x=-5", "z": [24.5, 26.5], "y": [24, 25], "thickness": 0.1}],
		# a railing round the roof's port edge, a dish facing aft, a brace and a box
		"details": [{"name": "rail", "kind": "railing", "path": [[-20, 31.0, 20], [-5, 31.0, 20]], "height": 1.0},
			{"name": "dish", "kind": "dish", "centre": [-20.5, 25, 24], "diameter": 1.0, "facing": [-1, 0, 0]},
			{"name": "brace", "kind": "cylinder", "base": [-12, 31, 24], "end": [-12, 29, 27], "radius": 0.2},
			{"name": "box", "kind": "box", "centre": [-12, 40, 24], "size": [2, 0.5, 3], "mark": "box_centre"},
			# a pipe with a bend, a ladder, a stair and a slab on the forward face
			{"name": "pipe", "kind": "path", "round": True, "size": 0.1, "path": [[-6, 20, 28.5], [-6, 25, 28.5], [-8, 25, 28.5]]},
			{"name": "ladder", "kind": "ladder", "bottom": [-19, 19.0, 28.5], "top": 22.0, "along": [1, 0], "width": 0.5},
			{"name": "stair", "kind": "stair", "bottom": [-20, 25.0, 29.5], "top": [-14, 29.0, 29.5], "width": 1.0},
			{"name": "rim", "kind": "plate", "corners": [[-4.5, 22, 22], [-4.5, 22, 24], [-4.5, 23, 24], [-4.5, 23, 22]], "outward": [1, 0, 0], "thickness": 0.2}]},
	# a number on each long face of the island, from one cell of a two-cell atlas
	"lettering": {"pixels": [64, 32], "font": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "background": [149, 153, 156],
		"colour": [236, 236, 230], "outline": [40, 42, 44], "cutout": True, "cells": {"number": {"text": "78", "box": [32, 0, 64, 32]},
			# a square with a square hole, lamps round both, on the forward face
			"square": {"box": [0, 0, 32, 32], "size": [2.0, 2.0], "shapes": [{"polygon": [[0.5, 0.5], [1.5, 0.5], [1.5, 1.5], [0.5, 1.5]],
				"holes": [[[0.8, 0.8], [1.2, 0.8], [1.2, 1.2], [0.8, 1.2]]], "fill": [236, 236, 230], "offset": [0.1, 0.1]}],
				"lamps": {"spacing": 0.5, "offset": 0.1, "diameter": 0.16, "depth": 0.15}}},
		"plates": [{"name": "island_port", "on": "island", "cell": "number", "plane": "z=20", "x": [-12, -8], "y": [21, 23]},
			{"name": "island_starboard", "on": "island", "cell": "number", "plane": "z=28", "x": [-12, -8], "y": [21, 23]},
			{"name": "lit", "on": "island", "cell": "square", "plane": "x=-4", "z": [21, 23], "y": [20, 22]}],
		# a draught mark either side of the stem, half a metre up
		"draught": {"height": 0.3, "width": 0.2, "aft": 1.0, "numerals": [{"cell": "number", "text": "8", "bottom": 0.5}]}},
	# a sponson under the port quarter with a Phalanx on it, a house on its
	# inboard forward corner, a skirt under it whose forward face slopes back
	# (its plan at the top 2 m further forward than at its foot) and a locker
	# rounded along its length, an opening in the starboard side, a catwalk
	# with its net and a rack of rafts
	"sponsons": [{"name": "quarter", "outline": [[-90, -12], [-90, -20], [-80, -20], [-80, -12]], "bottom": 8.0, "top": 12.0,
			"details": [{"name": "quarter_house", "kind": "box", "centre": [-82.5, 12.5, -13.5], "size": [2, 1, 2]},
				{"name": "quarter_skirt", "kind": "prism", "outline": [[-88, -19], [-84, -19], [-84, -17], [-88, -17]],
					"upper": [[-88, -19], [-82, -19], [-82, -17], [-88, -17]], "bottom": 7.0, "top": 8.0},
				{"name": "quarter_locker", "kind": "rounded", "centre": [-86.0, 12.5, -18.0], "size": [2.0, 1.0, 1.0], "along": "x", "radius": 0.2},
				{"name": "quarter_knob", "kind": "dome", "centre": [-88.5, 12.3, -13.0], "radius": 0.3, "segments": 8}]},
		# one whose top rises forward and whose bottom falls outboard
		{"name": "sloped", "outline": [[-70, -30], [-70, -37], [-60, -37], [-60, -30]], "bottom": [9.5, 9.0, 9.0, 9.5], "top": [14.0, 14.0, 15.0, 15.0]}],
	# a gun tub on the starboard edge: its floor at 16, its outline from the
	# inboard aft corner round to the inboard forward one, a knee down to 14,
	# its outer end upright for 0.3
	"tubs": [{"name": "tub", "outline": [[-70, 30], [-70, 33], [-66, 33], [-66, 30]], "floor": 16.0, "railing": 1.1,
		"knee": {"x": -69.9, "foot": 14.0, "toe": 0.3, "holes": [[1.0, 0.6, 0.5], [2.2, 0.25, 0.2]]}},
		# one to port with chains for rails, a knee at each end, its hole of
		# four corners, 1.6 by 0.8, each rounded at 0.3
		{"name": "chained", "outline": [[20, -40], [20, -44], [24, -44], [24, -40]], "floor": 16.0, "railing": 1.0, "chains": 3,
			"knee": {"x": 20.1, "foot": 13.0, "holes": [[[0.4, 0.3, 0.3], [2.0, 0.3, 0.3], [2.0, 1.1, 0.3], [0.4, 1.1, 0.3]]], "also": [23.9]}}],
	# a Phalanx trained to starboard, its barrels along its line of fire
	"weapons": {"kinds": {"phalanx": {"parts": [{"name": "base", "kind": "cylinder", "base": [0, 0, 0], "axis": [0, 1, 0], "length": 0.6, "radius": 0.8},
		{"name": "radome", "kind": "cylinder", "base": [0, 1.68, 0], "axis": [0, 1, 0], "length": 1.4, "radius": 0.5, "paint": "radome"},
		{"name": "radome_top", "kind": "dome", "centre": [0, 3.08, 0], "radius": 0.5, "paint": "radome"},
		{"name": "barrels", "kind": "cylinder", "base": [0.2, 1.25, 0], "axis": [1, 0, 0], "length": 2.0, "radius": 0.17}]},
		"gun": FACTS["layout"]["weapons"]["kinds"]["gun"]},
		# and one facing forward, on a pedestal a metre tall
		"mounts": [{"kind": "phalanx", "place": "quarter", "foot": [-85, 12.0, -16], "train": 90},
			{"kind": "phalanx", "place": "raised", "foot": [-75, 10.0, -16], "train": 0, "pedestal": 1.0},
			# and a gun that turns and elevates, on the sloped sponson clear of
			# the wall behind it, facing to port
			{"name": "gun_port", "weapon": "gun_25", "kind": "gun", "place": "sloped", "foot": [-65, 14.45, -36.6], "train": -90, "elevation": 10}],
		"travel": {"gun": {"train": [-160, 160], "elevation": [-20, 40]}}, "floor": 4.0},
	# a tractor parked fore and aft, and one turned to port: a white body with
	# a blue cab at its front
	"vehicles": {"kinds": {"tractor": {"size": [3.0, 1.6, 2.0], "parts": [{"name": "body", "kind": "box", "centre": [0, 0.5, 0], "size": [3.0, 1.0, 2.0], "paint": "white"},
		{"name": "cab", "kind": "box", "centre": [1.0, 1.3, 0], "size": [1.0, 0.6, 1.8], "paint": "blue"},
		# a lamp on its right, standing on both sides
		{"name": "lamp", "kind": "box", "centre": [1.41, 0.5, 0.7], "size": [0.2, 0.2, 0.2], "paint": "red", "mirror": True},
		# a step against its right side, on the body's edge, so the two weld
		# into a solid tidy() cannot turn
		{"name": "step", "kind": "box", "centre": [1.25, 0.5, 1.15], "size": [0.5, 1.0, 0.3], "paint": "grey"}]}},
		"parked": [{"kind": "tractor", "at": [40, 10], "heading": 0}, {"kind": "tractor", "at": [30, 10], "heading": 90}]},
	"openings": [{"name": "hangar", "plane": "z=16.2", "x": [0, 20], "y": [5, 10]}],
	# a port catwalk 1.5 m wide from x -50 to -30, a narrower one on from its
	# forward end to -10, a net off the edge forward of them and one round the
	# stern's port corner; three canisters in two tiers and three drums; and
	# the elevator's own nets and flaps, which ride it
	"gallery": {"floor": 17.5, "sill": 0.35, "railing": {"height": 1.0, "posts": 1.5}, "bulwark": {"top": 18.6, "plate": 0.05, "flange": 0.16, "ribs": 2.45, "rib": 0.12, "depth": 0.12},
		"knees": {"spacing": 2.0, "depth": 0.8}, "lamps": {"width": 0.42, "out": 0.22, "foot": 0.33, "top": 1.22, "hole": [0.24, 0.25], "pitch": 0.37, "head": [0.95, 0.45]},
		"runs": [{"name": "aft", "side": "port", "outer": [[-50, -41.5], [-30, -41.5]], "lamps": [[-45, -41.5], [-35, -41.5, 0]]}, {"name": "forward", "side": "port", "outer": [[-30, -41.0], [-10, -41.0]]}],
		"rafts": {"length": 1.5, "radius": 0.4, "ribs": 4, "tiers": [17.4, 18.4], "groups": [{"side": "starboard", "from": [-59, 31.0], "to": [-55, 31.0], "count": 3}]},
		"drums": {"radius": 0.24, "height": 0.85, "rows": [{"from": [-44, -40.6], "to": [-43, -40.6], "count": 3}]},
		"flaps": {"pitch": 0.5, "width": 0.42, "height": 0.86}, "net": {"pitch": 2.5, "width": 1.5, "hinge": 0.95, "rise": 0.75, "sag": 0.12},
		"nets": [{"side": "port", "x": [10, 30]}],
		"corners": [{"name": "stern", "hinge": 17.6, "arms": [0, 2], "inner": [[-96, -40], [-99.9, -40], [-100, -36]], "outer": [[-96, -41.8], [-101.5, -41.5], [-101.8, -36]]}],
		"elevators": [{"number": 1, "side": "starboard", "x": [0.2, 19.8], "nets": [[0.3, 9.0], [11.0, 19.7]], "ramp": 10.0}]},
	# a dome on a platform 1 m off the starboard edge, which is carried in to the edge
	"domes_edge": [{"centre": [-46, 32.5], "diameter": 2.0, "floor": 17.5, "platform": [[-48, 31], [-44, 31], [-44, 34], [-48, 34]]},
		# and one on the narrower port run, its platform reaching in over it
		{"centre": [-20, -42.5], "diameter": 1.6, "floor": 17.5, "platform": [[-21, -40.6], [-19, -40.6], [-19, -44.0], [-21, -44.0]]}],
	# an upper transom 2 m aft of the hull's at x -90, from its walkway at 7
	# up: an opening 8 m wide and 3 high through its plating into a bay 10 m
	# wide and 4 high running in to x -88, its face folding 1 m forward to
	# starboard from z 12 to 22 and half a metre to port from -26 to -36, a
	# window to port and the drop bar (what else stands about the stern is
	# stern.py's, tested in test_stern.py)
	"transom": {"face": -92, "floor": 7.0, "opening": {"outline": [[-4, 7.0], [-4, 10.0], [4, 10.0], [4, 7.0]], "lip": 0.1, "back": -88,
			"room": [[-5, 7.0], [-5, 11.0], [5, 11.0], [5, 7.0]]}, "fold": [[-91.5, -36], [-92, -26], [-92, 12], [-91, 22]],
		"windows": [{"plane": "x=-92", "z": [-8, -6], "y": [11, 12], "radius": 0.2, "frame": 0.1}],
		# the rest as parts: a life ring on the recess's back wall, a
		# quarter of a deck circle on a deck sloping 0.1 m a metre aft, and a
		# railing in the recess bent round a corner of radius 0.5 drawn in six
		# short runs, 5.79 m long in all
		"details": [{"name": "ring", "kind": "ring", "centre": [-88, 8.5, 2], "facing": [-1, 0, 0], "outer": 0.4, "inner": 0.25, "thickness": 0.1, "paint": "red",
				"mark": "transom_ring"},
			{"name": "arc", "kind": "ring", "centre": [-93, 7.3, -3], "facing": [0.1, 1, 0], "outer": 1.0, "inner": 0.8, "thickness": 0.02, "segments": 12,
				"sweep": [0, 90], "paint": "white"},
			{"name": "bend", "kind": "railing", "height": 1.0, "posts": 1.5, "bent": True, "path": [[-88.5, 8.0, -3.5]]
				+ [[round(-90.5 + 0.5 * math.cos(math.radians(-90 - 15 * k)), 4), 8.0, round(-3.0 + 0.5 * math.sin(math.radians(-90 - 15 * k)), 4)] for k in range(7)]
				+ [[-91.0, 8.0, 0.0]]},
			# the walkway's end, the bay's floor inside it, which closes the stern from
			# below (level with that floor, it was parted from it, part(), and the slit
			# showed the floor's back)
			{"name": "walkway", "kind": "prism", "outline": [[-90, -13.2], [-92.03, -13.2], [-92.03, 12], [-91.879, 13.51], [-90, 13.51]], "bottom": 6.6, "top": 7.05},
			# a panel of see-through net standing on the recess's floor, 2 m by 1.5 m, facing aft
			{"name": "cage_net", "kind": "net", "corners": [[-89.5, 7.0, 0.5], [-89.5, 7.0, 2.5], [-89.5, 8.5, 2.5], [-89.5, 8.5, 0.5]]}],
		"drop": {"x": -93, "z": 2, "width": 0.4, "depth": 0.3, "bottom": 2.6, "top": 18.4, "gap": [9.0, 12.0]}},
	# a hull 8 m deep: 30 m on the waterline amidships, narrowing to 18 at
	# x 60 and to its stem, which rises from x 70 below to the deck at 95; a
	# transom from 2 m down at x -90; knuckles 6 m up to port, 5 to starboard
	"hull": {"boot": 1.0,
		"details": [{"kind": "path", "path": [[-60, 9.0, 24.0], [-60, 13.0, 24.0]], "size": 0.2}],
		"transom": {"x": -90, "points": [[-2, 8], [5, 10]]},
		"stations": [{"x": -60, "points": [[-8, 12], [0, 15], [6, 16]]}, {"x": 40, "points": [[-8, 12], [0, 15], [6, 16]]},
			{"x": 60, "points": [[-8, 6], [0, 9], [6, 12]]}],
		"stem": [[70, -8], [75, 0], [95, 19.5]],   # drawn past the deck's underside
		# a flat face on the stem from y 10 up, 4 m wide there and 20 at y 18;
		# below it the stem's front, a knife edge at the waterline, 2 m wide at
		# y 5 and widening on into the face's bottom edge
		"face": {"bottom": [10, 2], "top": [18, 10],
			# a bullnose on its centreline, marked, and a chock to starboard
			"chocks": [{"y": 14, "z": 0, "outer": 0.8, "inner": 0.5, "thickness": 0.3, "depth": 1.2, "paint": "blue", "mark": "hull_face_bullnose"},
				{"y": 14.5, "z": 2, "outer": 0.6, "inner": [0.3, 0.12], "thickness": 0.25, "depth": 0.8}],
			# a vent below the chock, its grille a bar down its middle and two across
			"vents": [{"y": 13.0, "z": 2.0, "width": 0.6, "height": 0.6, "radius": 0.1, "depth": 0.3,
				"grille": {"inset": 0.05, "bars": 2, "size": 0.03}}]},
		"front": [[0, 0.0], [5, 1.0]],
		# red anti-fouling below 3 m down, the boot-topping's black above it to the boot top
		"antifouling": {"top": -3.0, "colour": [140, 60, 50]},
		"knuckle": {"port": [[-90, 6, -16], [60, 6, -12]], "starboard": [[-90, 5, 16], [60, 5, 12]]},
		"gallery": {"port": [[-100, 3]], "starboard": [[-100, 2]]},
		# a wall standing in from the port deck edge (z -40) aft of amidships
		"walls": {"port": [{"wall": [[-75, -36], [-55, -36]], "foot": 8.0}]},
		# a blister drawn in at each end to starboard, a rail's slot in its
		# face, which leans out, and a notch in its slope; and a square one to
		# port, standing higher aft, a rib down it
		"blisters": [{"side": "starboard", "x": [-40, -20], "corner": 3.0, "foot": 1.8, "top": 4.0, "sill": 3.4, "face": [16.5, 16.7], "end": [0.5, 0.25], "taper": [2.0, 4.0],
				"slots": [[-32, -31]], "notch": {"x": [-28, -26], "top": 2.5}},
			{"side": "port", "x": [-20, -10], "corner": 3.0, "foot": 1.8, "top": 4.0, "sill": 3.4, "face": [16.5, 16.5], "end": [1.0, 1.0], "taper": [0.0, 0.0],
				"raised": [-20, -16, 4.6], "ribs": {"width": 0.2, "out": 0.1, "x": [-18]}}]},
	# the weathering: the island and the hull each a small atlas, its relief
	# exaggerated so a texel 30 cm across still tilts at a seam
	"weathering": {"samples": 2, "occlusion": 3.0, "relief": 0.5, "grey": [0.30, 0.32, 0.33], "raised": ["catapult_1_deflector"],
		"groups": [{"material": "island", "meshes": ["island", "island_details"], "size": 128,
			"plates": {"height": 1.8, "width": 3.0, "origin": 19.0}, "frames": 0.6, "streaks": {"length": [0.5, 3.0]},
			"runs": [{"top": [-5.1, 29.0, 24.0], "length": 2.0}], "regions": [{"box": [[-21, 19, 27], [-4, 32, 29]], "streaks": 0.5}]},
			# the radomes their own group, from their paint
			{"material": "domes", "from": "radome", "meshes": ["island"], "size": 128, "grey": [0.7, 0.7, 0.68], "walk": False,
				"plates": {"height": 1.0, "width": 1000.0}, "frames": 1000.0, "streaks": {"length": [0.3, 1.0], "share": 1.0, "rust": 0.0}},
			{"material": "hull", "meshes": ["hull", "sponsons"], "size": 128, "plates": {"height": 2.4, "width": 9.0}, "frames": 0.75},
			# the boot top its own atlas, colour only
			{"material": "boot", "from": "boot", "meshes": ["hull"], "size": 64, "flat": True, "walk": False, "grey": [0.02, 0.02, 0.02],
				"plates": {"height": 2.4, "width": 9.0}, "frames": 0.75, "level": 1.0,
				"wear": {"scuffs": {"scale": 0.5, "share": 0.15, "lift": [0.1, 0.1, 0.1]}}},
			# the deflector and its pit, baked raised as it is seen
			{"material": "deflectors", "meshes": ["catapult_1_deflector", "pits"], "size": 256, "walk": False,
				"plates": {"height": 1000.0, "width": 1000.0}, "frames": 1000.0}]},
}


def section(points, x):
	# the x of the hull's section nearest x: of the x's within a metre that
	# carry a section (a quarter as many corners as the busiest; the
	# anti-fouling's cut leaves single vertices between sections), the nearest
	near = np.round(points[np.abs(points[:, 0] - x) < 1.0][:, 0], 4)
	values, counts = np.unique(near, return_counts=True)
	values = values[counts >= counts.max() / 4]
	return values[np.argmin(np.abs(values - x))]


def build(cls, layout):
	# Builds a layout into a test class's own folder: its model, ship file and
	# features
	cls.folder = tempfile.TemporaryDirectory()
	where = Path(cls.folder.name)
	(where / "facts.json").write_text(json.dumps({"layout": layout}))
	out = [where / "ford.glb", where / "ford.json", where / "features.json"]
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "-P", str(HERE / "build.py"), "--",
		*map(str, out), "--facts", str(where / "facts.json"), "--whole"], capture_output=True, text=True)
	if run.returncode or "Traceback" in run.stdout + run.stderr:
		raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
	cls.glb = out[0]
	cls.model = Model(out[0])
	cls.ship = json.loads(out[1].read_text())
	cls.features = json.loads(out[2].read_text())


def corners(model, name, materials=None):
	# a node's triangles and each one's corners' normals
	mesh = model.nodes[model.index[name]]["mesh"]
	pieces = [(t, n) for (t, m), n in zip(model.meshes[mesh], model.normals[mesh]) if materials is None or m in materials]
	return np.concatenate([t for t, n in pieces]), np.concatenate([n for t, n in pieces])


def crosses(tris, a, b):
	# whether the segment from a to b meets any of the triangles
	d = np.array(b) - np.array(a)
	for t in tris:
		e1, e2 = t[1] - t[0], t[2] - t[0]
		h = np.cross(d, e2)
		det = e1 @ h
		if abs(det) < 1e-12:
			continue
		f = 1 / det
		s_ = np.array(a) - t[0]
		u = f * (s_ @ h)
		q = np.cross(s_, e1)
		v = f * (d @ q)
		w = f * (e2 @ q)
		if u >= 0 and v >= 0 and u + v <= 1 and 0 <= w <= 1:
			return True
	return False


def covers_up(tris, x, z, y):
	# how many upward faces at height y cover the plan point (x, z): a point
	# on an edge counts half to each triangle it bounds, so one on the
	# diagonal between two counts once
	flat = tris[(np.abs(tris[:, :, 1] - y) < 1e-4).all(axis=1)]
	up = np.cross(flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0])[:, 1] > 1e-9
	count = 0
	for t in flat[up]:
		a, b, c = t[:, [0, 2]]
		d = lambda p, q, r: ((p[0] - r[0]) * (q[1] - r[1]) - (q[0] - r[0]) * (p[1] - r[1])) / math.dist(p, q)
		e = np.array([d(a, b, (x, z)), d(b, c, (x, z)), d(c, a, (x, z))])
		e *= np.sign(e[np.abs(e).argmax()])
		if (e < -1e-6).any():
			continue
		on = int((np.abs(e) <= 1e-6).sum())
		assert on < 2, f"({x}, {z}) is a corner of a face"
		count += 0.5 if on else 1
	return count


def face_area(tris):
	return float(np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1).sum() / 2)


def reach(tris, origin, direction):
	# How far a ray from origin runs before it meets one of the triangles
	# (N, 3, 3), either side of it; None if it meets none
	origin, direction = np.asarray(origin, float), np.asarray(direction, float)
	a, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	p = np.cross(direction, e2)
	det = np.einsum("ij,ij->i", e1, p)
	ok = np.abs(det) > 1e-12
	inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
	q = origin - a
	u = np.einsum("ij,ij->i", q, p) * inv
	c = np.cross(q, e1)
	v = (c @ direction) * inv
	t = np.einsum("ij,ij->i", e2, c) * inv
	t = t[ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-6)]
	return float(t.min()) if len(t) else None


def stacked(front, back, gap):
	# The share of the front triangles' area with a face of back behind it,
	# within gap and facing the same way (within 8 degrees): two surfaces a
	# depth buffer can't tell apart from far off, so it draws them through
	# each other in stripes. Sampled on a grid of 28 points a triangle
	grid = np.array([(a, b) for a in range(7) for b in range(7 - a)], float)
	grid = (grid + 1 / 3) / 7
	normals = np.cross(back[:, 1] - back[:, 0], back[:, 2] - back[:, 0])
	normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
	covered = total = 0.0
	for tri in front:
		normal = np.cross(tri[1] - tri[0], tri[2] - tri[0])
		area = np.linalg.norm(normal) / 2
		if area < 1e-9:
			continue
		normal /= np.linalg.norm(normal)
		same = back[normals @ normal > 0.99]
		for a, b in grid:
			point = tri[0] + a * (tri[1] - tri[0]) + b * (tri[2] - tri[0])
			distance = reach(same, point + normal * 1e-3, -normal) if len(same) else None
			covered += area * (distance is not None and distance < gap + 1e-3)
			total += area
	return covered / total


def hits(tris, origin, direction, length):
	# The triangles a segment from origin along direction (a unit vector)
	# meets within length, as a mask
	origin, direction = np.asarray(origin, float), np.asarray(direction, float)
	a, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	p = np.cross(direction, e2)
	det = np.einsum("ij,ij->i", e1, p)
	ok = np.abs(det) > 1e-12
	inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
	q = origin - a
	u = np.einsum("ij,ij->i", q, p) * inv
	c = np.cross(q, e1)
	v = (c @ direction) * inv
	t = np.einsum("ij,ij->i", e2, c) * inv
	return ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9) & (t < length)


def square_end(test, tris, x0, x1, side, ys, zs):
	# Across a square end between the sections at x0 and x1 (a centimetre
	# apart), a segment along the ship from aft of x0 to forward of x1 meets
	# the end's face once where the hull's inside changes there (by parity,
	# a ray out to the side from either end of the segment), facing out of
	# the hull, and nothing where it does not: no fold, no fin, no gap
	near = tris[(tris[:, :, 0].min(axis=1) < x1 + 0.02) & (tris[:, :, 0].max(axis=1) > x0 - 0.02)]
	normal = np.cross(near[:, 1] - near[:, 0], near[:, 2] - near[:, 0])
	inside = lambda x, y, z: int(hits(tris, [x, y, z], [0, 0, side], 1000).sum()) % 2 == 1
	for y in ys:
		for z in zs:
			before, after = inside(x0 - 0.02, y, z), inside(x1 + 0.02, y, z)
			met = hits(near, [x0 - 0.02, y, z], [1, 0, 0], x1 - x0 + 0.04)
			where = (x0, round(float(y), 3), round(float(z), 3))
			test.assertEqual(int(met.sum()), int(before != after), where)
			if before != after:
				test.assertEqual(np.sign(normal[met][0, 0]), 1 if before else -1, where)


def facing(tris, origin, direction):
	# The way the first of the triangles a ray meets faces, by its winding
	# (counter-clockwise seen from the front): its unit normal
	distance = reach(tris, origin, direction)
	point = np.asarray(origin, float) + np.asarray(direction, float) * distance
	normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
	# the triangle the point lies in: in its plane and inside its corners
	off = np.abs(np.einsum("ij,ij->i", point - tris[:, 0], normals))
	inside = [k for k in np.flatnonzero(off < 1e-4) if reach(tris[k:k + 1], point - np.asarray(direction) * 0.01, direction) is not None]
	return normals[inside[0]]


class BuildTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		build(cls, LAYOUT)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def posed(self, **values):
		return self.model.parts(pose(self.ship["joints"], {"joints": values}))

	def test_rest_is_identity(self):
		self.assertEqual(self.model.rotated(), [])

	def test_drawn_from_the_front(self):
		# every paint drawn on the front of its faces only but the sheets seen
		# from either side (the panes, the nets); and over the whole ship,
		# posed at rest and at its joints' ends, no face seen from behind (no
		# part inside out, no sheet's back, no crack: sides.py) and none drawn
		# through a face a little in front of it (stacks.py)
		data = self.glb.read_bytes()
		gltf = json.loads(data[20:20 + int.from_bytes(data[12:16], "little")])
		both = {m["name"] for m in gltf["materials"] if m.get("doubleSided")}
		self.assertEqual(both, {"pane", "net"} & {m["name"] for m in gltf["materials"]})
		ship = self.glb.parent / "ford.json"
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "-P", str(HERE / "sides.py"), "--", str(self.glb), str(ship)],
			capture_output=True, text=True)
		self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-2000:])
		run = subprocess.run([sys.executable, "-I", str(HERE / "stacks.py"), str(self.glb), str(ship)], capture_output=True, text=True)
		self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-2000:])

	def test_deck_in_the_ship_frame(self):
		deck = self.model.parts()["deck"].reshape(-1, 3)
		self.assertTrue(np.allclose(deck[deck[:, 0] > -97 + 1e-4][:, 1], 19.0, atol=1e-4))   # flat but for its round-down
		self.assertAlmostEqual(deck[:, 0].min(), -100, places=3)
		self.assertAlmostEqual(deck[:, 0].max(), 100, places=3)
		self.assertAlmostEqual(deck[:, 2].min(), -40, places=3)   # port is negative z
		self.assertAlmostEqual(deck[:, 2].max(), 30, places=3)
		skirt = self.model.parts()["deck_skirt"].reshape(-1, 3)
		self.assertAlmostEqual(skirt[skirt[:, 0] > -97 + 1e-4][:, 1].min(), 18.4, places=3)

	def test_deck_folds_down_to_its_aft_edge(self):
		# the top on its plates: level 3 m in, 0.3 m down at the knuckle, 0.9
		# at the edge, flat between, right across the deck
		deck = self.model.parts()["deck"]
		line = lambda x: float(np.interp(x, [-100, -98.5, -97], [18.1, 18.7, 19.0]))
		for x in (-99.75, -99.0, -98.25, -97.5, -96.5):
			for z in (-35.0, -5.0, 25.0):
				self.assertAlmostEqual(21.0 - reach(deck, [x, 21.0, z], [0, -1, 0]), line(x), places=4, msg=(x, z))
		self.assertAlmostEqual(deck[:, :, 1].min(), 18.1, places=4)
		# the edge plate: at the aft edge from 18.1 down to its foot at 17.9,
		# along the sides folding with the deck, not a slope to the next corner
		skirt = self.model.parts()["deck_skirt"].reshape(-1, 3)
		edge = skirt[np.abs(skirt[:, 0] + 100) < 1e-4]
		np.testing.assert_allclose([edge[:, 1].max(), edge[:, 1].min()], [18.1, 17.9], atol=1e-4)
		side = skirt[(np.abs(skirt[:, 2] + 40) < 1e-4) & (np.abs(skirt[:, 0] + 98.5) < 1e-3)]
		np.testing.assert_allclose([side[:, 1].max(), side[:, 1].min()], [18.7, 18.4], atol=1e-4)

	def test_deck_underside_folds_with_it(self):
		# the overhang's underside level to the knuckle and down half a metre
		# with the second plate, facing down, and meeting the edge plate's foot
		under = self.model.parts()["deck_underside"]
		for x, y in ((-99.25, 18.15), (-98.0, 18.4), (-96.0, 18.4)):
			for z in (-30.0, 0.0, 28.0):
				self.assertAlmostEqual(10.0 + reach(under, [x, 10.0, z], [0, 1, 0]), y, places=4, msg=(x, z))
				self.assertLess(facing(under, [x, 10.0, z], [0, 1, 0])[1], -0.9)
		self.assertAlmostEqual(under[:, :, 1].min(), 17.9, places=4)

	def test_round_down_refuses_a_bent_plate(self):
		# a plate whose corners do not lie on one plane fails the build
		layout = json.loads(json.dumps(LAYOUT))
		layout["deck"]["round"]["points"]["lip_port"][1] = 17.9
		for key in ("hull", "island", "gallery", "sponsons", "transom", "weathering", "lettering", "elevators", "weapons", "domes_edge", "tubs"):
			layout.pop(key, None)
		with self.assertRaisesRegex(RuntimeError, "from flat"):
			build(type("Bent", (), {}), layout)

	def test_wall_ends_square(self):
		# the port wall (x -75 to -55, z -36, its foot at 8) steps out of the
		# flare square at each end, from a section a centimetre past it, not
		# across a strip to the next section that twists from one to the other
		hull = self.model.parts()["hull"]
		for x0, x1 in ((-75.01, -75.0), (-55.0, -54.99)):
			square_end(self, hull, x0, x1, -1, np.arange(4.1371, 18.3, 0.2311), -np.arange(10.0713, 40.0, 0.2917))

	def test_deck_area_leaves_out_the_elevator(self):
		tris = self.model.parts()["deck"]
		a = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
		opening = 2.5 * np.hypot(0.5, 10)   # the deflector's
		self.assertAlmostEqual(0.5 * np.abs(a[:, 1]).sum(), 200 * 70 - 20 * 10 - opening, places=1)   # in plan
		# and every face of the top faces up
		self.assertTrue((a[:, 1] > 0).all())

	def test_deck_paint_mapping(self):
		# glTF v runs from port (0, the image's top row) to starboard (1): the
		# image is the deck seen from above with the bow to the right
		index = self.model.index["deck"]
		tris = self.model.meshes[self.model.nodes[index]["mesh"]][0][0].reshape(-1, 3)
		uv = self.model.uvs[self.model.nodes[index]["mesh"]][0].reshape(-1, 2)
		self.assertTrue(np.allclose(uv[:, 0], (tris[:, 0] + 110) / 220, atol=1e-4))
		self.assertTrue(np.allclose(uv[:, 1], (tris[:, 2] + 45) / 80, atol=1e-4))

	def test_shuttle_slides_forward_along_its_track(self):
		rest = self.model.parts()["catapult_1_shuttle"].reshape(-1, 3).mean(0)
		moved = self.posed(catapult_1_shuttle=10)["catapult_1_shuttle"].reshape(-1, 3).mean(0)
		step = moved - rest
		self.assertAlmostEqual(np.linalg.norm(step), 10, places=3)
		self.assertGreater(step[0], 9.9)
		self.assertLess(step[2], -0.8)   # the track angles to port

	def test_deflector_rises_aft_of_its_hinge(self):
		rest = self.model.parts()["catapult_1_deflector"].reshape(-1, 3)
		self.assertAlmostEqual(rest[:, 1].max(), 19.0, places=3)   # flush
		raised = self.posed(catapult_1_deflector=np.radians(50))["catapult_1_deflector"].reshape(-1, 3)
		self.assertGreater(raised[:, 1].max(), 19.0 + 2.5 * np.sin(np.radians(50)) - 0.05)
		# the raised top lies aft of the hinge
		self.assertLess(raised[raised[:, 1].argmax(), 0], 5)

	def opening(self):
		# the fixture's deflector opening: its first end, unit vectors along
		# its edge and aft, its width and depth
		a, b = np.array([5, -15.44]), np.array([5.5, -5.44])
		edge = (b - a) / np.linalg.norm(b - a)
		aft = np.array([-edge[1], edge[0]])
		if aft[0] > 0:
			aft = -aft
		return a, edge, aft, np.linalg.norm(b - a), 2.5

	def test_deflector_lies_square_to_its_hinge(self):
		# at rest the panel fills its opening, square to the hinge line, less
		# the clearance all round (its lugs standing into the aft one)
		rest = self.model.parts()["catapult_1_deflector"].reshape(-1, 3)[:, [0, 2]]
		a, edge, aft, width, depth = self.opening()
		reach, along = (rest - a) @ aft, (rest - a) @ edge
		self.assertAlmostEqual(reach.min(), 0.02, places=3)
		self.assertAlmostEqual(reach.max(), depth - 0.02, places=3)
		self.assertAlmostEqual(along.min(), 0.02, places=3)
		self.assertAlmostEqual(along.max(), width - 0.02, places=3)

	def test_deflector_opening_is_cut_from_the_deck(self):
		# no deck under the panel, the deck right up to the opening's sides,
		# and a pit under it, its floor `pit` down
		a, edge, aft, width, depth = self.opening()
		deck = self.model.parts()["deck"]
		middle = deck.mean(1)[:, [0, 2]]
		reach, along = (middle - a) @ aft, (middle - a) @ edge
		self.assertFalse(((reach > 1e-3) & (reach < depth - 1e-3) & (along > 1e-3) & (along < width - 1e-3)).any())
		corners = np.round(deck.reshape(-1, 3)[:, [0, 2]], 3)
		for c in (a, a + edge * width, a + edge * width + aft * depth, a + aft * depth):
			self.assertTrue((np.abs(corners - c) < 2e-3).all(1).any(), c)
		pit = self.model.parts()["pits"].reshape(-1, 3)
		self.assertAlmostEqual(pit[:, 1].min(), 19.0 - 0.55, places=3)
		self.assertAlmostEqual(pit[:, 1].max(), 19.0, places=3)
		# its walls (the plating's grey, weathered) and its floor (dark) facing
		# into it, the side its occlusion is baked from
		middle = np.array([*(a + edge * width / 2 + aft * depth / 2)[:1], 19.0 - 0.275, (a + edge * width / 2 + aft * depth / 2)[1]])
		walls = self.model.parts(materials=["deflectors"])["pits"]
		walls = walls[np.ptp(walls[:, :, 1], axis=1) > 0.5]   # the walls' full height, not the bearings
		floor = self.model.parts(materials=["dark"])["pits"]
		for faces in (walls, floor):
			normal = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
			self.assertTrue(len(faces) and (((middle - faces.mean(1)) * normal).sum(1) > 0).all())

	def test_deflector_face_is_tiled_in_the_decks_paint(self):
		# 6 modules by 7 rows of tiles, each tile's top two triangles in the
		# deck's paint, the grooves between them the plating's grey, weathered
		# (the occlusion their shade)
		tops = self.model.parts(materials=["deck"])["catapult_1_deflector"]
		self.assertEqual(len(tops), 6 * 7 * 2)
		self.assertTrue(np.allclose(tops[:, :, 1], 19.0, atol=1e-4))
		grooves = self.model.parts(materials=["deflectors"])["catapult_1_deflector"]
		self.assertTrue((np.abs(grooves.mean(1)[:, 1] - (19.0 - 0.03)) < 0.03).any())

	def test_deflector_rises_as_measured(self):
		# its keys seconds into its raise against its angle: the layout's
		# motion, its shares carried to its time and its angle
		keys = self.ship["joints"]["catapult_1_deflector"]["keys"]
		np.testing.assert_allclose(keys, [[0, 0], [0.5, 0.4 * np.radians(50)], [1.0, 0.7 * np.radians(50)], [1.5, 0.9 * np.radians(50)], [2.0, np.radians(50)]], atol=1e-4)

	def test_deflector_struts_follow_it(self):
		# at every point of its raise each strut's rod meets the panel's back
		# where its fitting is: the crank and the rod posed through their own
		# keys on the panel's angle, as the engine poses them
		joints = self.ship["joints"]
		self.assertEqual(joints["catapult_1_deflector_crank"]["follows"], "catapult_1_deflector")
		self.assertEqual(joints["catapult_1_deflector_rod"]["follows"], "catapult_1_deflector")
		a, edge, aft, width, depth = self.opening()
		hinge = a + aft * 0.02
		D, W = depth - 2 * 0.02 - 0.04, width - 2 * 0.02
		attach = 0.686 * D
		w = 0.5 * W / 6 - 0.026 * W + 0.02   # the first strut, along the edge from the opening's first end
		up = np.array([0.0, 1.0, 0.0])
		for seconds in (0.0, 0.6, 1.2, 2.0):
			angle = np.interp(seconds, *np.array(joints["catapult_1_deflector"]["keys"]).T)
			values = {name: np.interp(angle, *np.array(joints[name]["keys"]).T) for name in ("catapult_1_deflector_crank", "catapult_1_deflector_rod")}
			rod = self.posed(catapult_1_deflector=angle, **values)["catapult_1_deflector_rod"].reshape(-1, 3)
			u, v = attach * np.cos(angle) + 0.166 * np.sin(angle), attach * np.sin(angle) - 0.166 * np.cos(angle)
			plan = hinge + aft * u + edge * w
			target = np.array([plan[0], 19.0 + v, plan[1]])
			self.assertLess(np.linalg.norm(rod - target, axis=1).min(), 0.03, seconds)   # the rod's end, 0.04 across

	def test_elevator_goes_down_and_console_comes_up(self):
		# down to its hangar deck, 8.5 m under the flight deck
		self.assertEqual(self.ship["joints"]["elevator_1"]["keys"], [[0, 0], [1, 8.5]])
		elevator = self.posed(elevator_1=8.5)["elevator_1"].reshape(-1, 3)
		self.assertAlmostEqual(elevator[:, 1].max(), 10.5, places=3)
		# its underside and edges the plating's grey, its top the deck's
		grey = self.model.parts(materials=["grey"])["elevator_1"]
		self.assertTrue(np.allclose(grey.reshape(-1, 3)[:, 1].min(), 19.0 - 0.9, atol=1e-3))
		self.assertTrue((np.cross(grey[:, 1] - grey[:, 0], grey[:, 2] - grey[:, 0])[:, 1] < -1e-6).any())
		self.assertNotIn("elevator_1", self.model.parts(materials=["dark"]))
		# stowed under the deck, which hides it, as deep as its lid (2.4 m
		# across at its narrowest) needs for the depth buffer to keep the two
		# apart from afar: 9.5 cm, where 2 cm fought the deck
		stow = round(1.1 * depth.needed(2.4), 4)
		self.assertAlmostEqual(stow, 0.0951, places=4)
		console = self.model.parts()["catapult_console_bow"].reshape(-1, 3)
		self.assertAlmostEqual(console[:, 1].max(), 19.0 - stow, places=3)
		self.assertEqual(self.ship["joints"]["catapult_console_bow"]["keys"], [[0, 0], [1, round(1.0 + stow, 4)]])
		raised = self.posed(catapult_console_bow=1.0 + stow)["catapult_console_bow"].reshape(-1, 3)
		self.assertAlmostEqual(raised[:, 1].max(), 20.0, places=3)         # its rise over the deck
		self.assertAlmostEqual(raised[:, 1].min(), 19.0 - 0.3, places=3)   # its skirt still under it
		np.testing.assert_allclose([console[:, 0].min(), console[:, 0].max(), console[:, 2].min(), console[:, 2].max()], [10.4, 13.6, -3.2, -0.8], atol=1e-4)   # the lid
		# the lid's top in the deck's paint, the tier under it dark
		none = np.empty((0, 3, 3))
		lid = self.model.parts(materials=["deck"]).get("catapult_console_bow", none).reshape(-1, 3)
		self.assertGreater(len(lid), 0)
		self.assertTrue(np.allclose(lid[:, 1], 19.0 - stow, atol=1e-4))
		tier = self.model.parts(materials=["dark"]).get("catapult_console_bow", none).reshape(-1, 3)
		self.assertGreater(len(tier), 0)
		np.testing.assert_allclose([tier[:, 1].min(), tier[:, 1].max()], [19.0 - stow - 0.22, 19.0 - stow - 0.1], atol=1e-4)
		# the body's faces leaning in from its foot (on the deck when raised) to its head
		body = self.model.parts(materials=["grey"])["catapult_console_bow"].reshape(-1, 3)
		foot, head = body[np.isclose(body[:, 1], 19.0 - 1.0 - stow, atol=1e-4)], body[np.isclose(body[:, 1], 19.0 - stow - 0.22, atol=1e-4)]
		self.assertGreater(np.ptp(foot[:, 2]) - np.ptp(head[:, 2]), 0.5)   # 0.15 in at its foot, 0.45 at its head, each side
		self.assertAlmostEqual(np.ptp(foot[:, 2]), 2.4 - 0.3, places=3)
		# a window in each of its six faces, and in the waist's three
		self.assertEqual(len(self.model.parts(materials=["glass"])["catapult_console_bow"]), 6 * 12)
		glass = self.model.parts(materials=["glass"])["catapult_console_waist"]
		self.assertEqual(len(glass), 4 * 12)
		inboard = (glass[:, :, 2] > -38.8) & (glass[:, :, 0] < -27.05) & (glass[:, :, 0] > -28.95)   # its face, clear of the corners
		self.assertEqual(int(inboard.all(1).sum()), 2 * 12)   # two in its inboard face
		outboard = (glass[:, :, 2] < -39.7) & (glass[:, :, 0] > -29.5) & (glass[:, :, 0] < -26.5)
		self.assertFalse(outboard.all(1).any())                              # none in its outboard one
		# the waist's lid stowed under its own surface (1.6 m across: 4.2 cm),
		# rising as its joint says, with no tier
		stow = round(1.1 * depth.needed(1.6), 4)
		waist = self.model.parts()["catapult_console_waist"].reshape(-1, 3)
		self.assertAlmostEqual(waist[:, 1].max(), 18.98 - stow, places=3)
		self.assertEqual(self.ship["joints"]["catapult_console_waist"]["keys"], [[0, 0], [1, round(0.6 + stow, 4)]])
		self.assertNotIn("catapult_console_waist", self.model.parts(materials=["dark"]))

	def test_shuttle_narrows_to_its_top(self):
		shuttle = self.model.parts()["catapult_1_shuttle"].reshape(-1, 3)
		track = np.array([np.cos(np.radians(5)), -np.sin(np.radians(5))])
		across = np.array([-track[1], track[0]])
		for height, width in ((shuttle[:, 1].min(), 0.4), (shuttle[:, 1].max(), 0.2)):
			level = shuttle[np.abs(shuttle[:, 1] - height) < 1e-4][:, [0, 2]]
			self.assertAlmostEqual(np.ptp(level @ across), width, places=3)

	def test_sheaves_sink_and_supports_press_under_the_deck(self):
		# each sunk or pressed just under the deck, which hides it
		for name, proud in (("wire_1_sheave_port", 0.16), ("wire_1_sheave_starboard", 0.16), ("wire_1_support_1", 0.08)):
			rest = self.model.parts()[name].reshape(-1, 3)
			self.assertAlmostEqual(rest[:, 1].max(), 19.0 + proud, places=3, msg=name)
			travel = self.ship["joints"][name]["keys"][-1][1]   # its joint's whole travel
			sunk = self.posed(**{name: travel})[name].reshape(-1, 3)
			self.assertAlmostEqual(sunk[:, 1].max(), 19.0 - 0.02, places=3, msg=name)
		sheave = self.model.parts(materials=["sheave"])["wire_1_sheave_port"].reshape(-1, 3)   # the housing, not its arm
		np.testing.assert_allclose(sheave[:, [0, 2]].mean(0), [-62, -16.5], atol=0.05)
		self.assertAlmostEqual(np.ptp(sheave[:, 0]), 1.0, places=2)
		# in their own white, the support in the grey
		self.assertTrue(self.model.parts(materials=["sheave"])["wire_1_sheave_starboard"].size)
		self.assertFalse(self.model.parts(materials=["grey"]).get("wire_1_sheave_port", np.zeros(0)).size)
		self.assertTrue(self.model.parts(materials=["grey"])["wire_1_support_1"].size)
		# the support lies along the landing line
		support = self.model.parts()["wire_1_support_1"].reshape(-1, 3)[:, [0, 2]]
		line = np.array([100, -10]) / np.hypot(100, 10)
		self.assertAlmostEqual(np.ptp((support - [-61, -9]) @ line), 1.45, places=3)

	def test_sheave_arms(self):
		# each rigged sheave's arm in its own paint, riding on the sheave: a
		# wedge falling from under its head plate to its end on the deck
		arms = self.model.parts(materials=["arm"])
		for name, centre, side, arm in (("wire_1_sheave_port", (-62, -16.5), -1, LAYOUT["landing"]["sheaves"][0]["arm"]),
				("wire_1_sheave_starboard", (-58, 12.5), 1, LAYOUT["landing"]["sheaves"][1]["arm"])):
			points = arms[name].reshape(-1, 3)
			plan = points[:, [0, 2]] - centre
			turn = np.radians(arm["angle"])
			along = plan @ [np.cos(turn), side * np.sin(turn)]
			out = plan @ [-np.sin(turn), side * np.cos(turn)]
			height = points[:, 1] - 19.0
			# its end on its line turned outboard, the bar's middle its offset outboard of it
			self.assertAlmostEqual(along.max(), arm["length"], places=3, msg=name)
			self.assertAlmostEqual(float(out[np.argmax(along)]), arm["offset"], places=3, msg=name)
			# the whole fitting outboard of the housing's centre and clear of its rim
			self.assertGreater(out.min(), 0.0, name)
			self.assertGreaterEqual(np.hypot(plan[:, 0], plan[:, 1]).min(), 0.52 - 1e-3, name)
			# the bar's top at its profile's heights, 0.24 wide to 1.8 m along and 0.2 from 2.4
			bar = np.abs(out - arm["offset"]) < 0.125
			below = height <= arm["top"] - 0.02 + 1e-4   # the bar, not the plate or pin over its root
			for u, top in arm["profile"][:-1]:
				section = bar & below & (np.abs(along - u) < 1e-3)
				self.assertAlmostEqual(height[section].max(), top, places=3, msg=(name, u))
			for u, width in ((0.6, 0.24), (1.8, 0.24), (2.4, 0.2)):
				section = bar & (np.abs(along - u) < 1e-3) & (height < 0.085)
				self.assertAlmostEqual(np.ptp(out[section]), width, places=3, msg=(name, u))
			# no gap between the bar's root and the plate lying on it
			root = bar & below & (np.abs(along - 0.6) < 1e-3) & (height > 0)
			self.assertAlmostEqual(height[root].max(), arm["top"] - 0.02, places=3, msg=name)
			# the plate 2 cm thick at its outer corner, its underside on the bar's
			# root; the corner and the pin moved by the arm's own head shift
			du, dv = arm.get("head", {}).get("shift", [0, 0])
			corner = (np.abs(along - 0.58 - du) < 1e-3) & (np.abs(out - 0.64 - dv) < 1e-3)
			self.assertEqual(sorted(set(np.round(height[corner], 3))), [round(arm["top"] - 0.02, 3), round(arm["top"], 3)], name)
			# the pin's nut its height and the nut's above the plate, under the housing's top, at the pin's place
			self.assertAlmostEqual(height.max(), arm["top"] + 0.057, places=3, msg=name)
			nut = height > arm["top"] + 0.05
			np.testing.assert_allclose([along[nut].mean(), out[nut].mean()], [0.58 + du, 0.42 + dv], atol=0.002, err_msg=name)
			# the bar starts under the plate, its root end hidden: no deck between them
			self.assertLess(along[bar & below & (height > 0)].min(), 0.45 + 1e-3, name)
			self.assertLess(height.max(), 0.16, name)
		# the dark block under each plate clear of the housing's rim and under the plate
		for name, centre in (("wire_1_sheave_port", (-62, -16.5)), ("wire_1_sheave_starboard", (-58, 12.5))):
			block = self.model.parts(materials=["dark"])[name].reshape(-1, 3)
			self.assertGreater(np.hypot(*(block[:, [0, 2]] - centre).T).min(), 0.52, name)
		# sunk with its sheave while the wire is not rigged, under the deck
		travel = self.ship["joints"]["wire_1_sheave_port"]["keys"][-1][1]
		sunk = self.model.parts(pose(self.ship["joints"], {"joints": {"wire_1_sheave_port": travel}}), materials=["arm"])
		self.assertLess(sunk["wire_1_sheave_port"].reshape(-1, 3)[:, 1].max(), 19.0 - 0.02)

	def test_barricade_stanchion_rises_about_its_head(self):
		rest = self.model.parts()["barricade_port"].reshape(-1, 3)
		self.assertAlmostEqual(rest[:, 1].max(), 19.0 - 0.02, places=3)   # in its tray, just under the deck, which hides it
		raised = self.posed(barricade_port=np.pi / 2)["barricade_port"].reshape(-1, 3)
		length = np.hypot(8, 1)
		self.assertAlmostEqual(raised[:, 1].max(), 19.0 + length, places=2)
		# upright over its head, not its tip
		top = raised[raised[:, 1] > 19.0 + length - 0.2][:, [0, 2]].mean(0)
		self.assertLess(np.linalg.norm(top - [-50, -30]), 0.6)

	def test_whip_lowers_to_its_side_and_the_mast_stands(self):
		rest = self.model.parts()["antenna_port_aft"].reshape(-1, 3)
		self.assertAlmostEqual(rest[:, 1].max(), 25.0, places=3)   # upright at rest
		lowered = self.posed(antenna_port_aft=np.pi / 2)["antenna_port_aft"].reshape(-1, 3)
		self.assertLess(lowered[:, 1].max(), 19.1)
		far = lowered[np.argmax(np.linalg.norm(lowered[:, [0, 2]] - [-70, -39], axis=1))][[0, 2]]
		direction = (far - [-70, -39]) / np.linalg.norm(far - [-70, -39])
		np.testing.assert_allclose(direction, [-0.8, -0.6], atol=0.02)
		# the tapered one turns about its own hinge's height
		tapered = self.posed(antenna_port_forward=np.pi / 2)["antenna_port_forward"].reshape(-1, 3)
		np.testing.assert_allclose([tapered[:, 1].min(), tapered[:, 1].max(), tapered[:, 2].min(), np.ptp(tapered[tapered[:, 2] < -46.9, 1])], [17.9, 18.1, -47, 0.08], atol=2e-3)
		self.assertNotIn("antenna_starboard_forward", self.ship["joints"])
		mast = self.model.parts()["antenna_starboard_forward"].reshape(-1, 3)
		self.assertAlmostEqual(mast[:, 1].max(), 31.0, places=3)
		# square, 0.6 m, with its box on the outboard side
		np.testing.assert_allclose([mast[:, 0].min(), mast[:, 0].max(), mast[:, 2].min(), mast[:, 2].max()], [79.7, 80.3, 24.7, 25.7], atol=1e-4)
		# the whip's hinge housing stays at the deck's edge when it lowers,
		# standing 2 cm over the deck: level with it, its top fought the deck's
		housing = self.model.parts()["antenna_mounts"].reshape(-1, 3)
		other = housing[:, 0] < -74
		np.testing.assert_allclose(housing[other].mean(axis=0), [-76.6, 18, -39], atol=1e-4)
		housing = housing[~other]
		np.testing.assert_allclose([housing[:, 1].min(), housing[:, 1].max()], [18.3, 19.02], atol=1e-4)
		np.testing.assert_allclose(housing[:, [0, 2]].mean(axis=0), [-70, -39], atol=1e-4)

	def test_island_details(self):
		forward = lambda points: points[points[:, 0] > -36]   # the tower stands aft
		details = forward(self.model.parts()["island_details"].reshape(-1, 3))
		rail = details[np.abs(details[:, 2] - 20) < 0.03]
		self.assertAlmostEqual(rail[:, 1].max(), 32.025, places=3)   # the top rail over the path
		self.assertAlmostEqual(rail[:, 0].min(), -20.0225, places=4)   # the end post's face, 4.5 cm square (build.POST)
		# in the railings' material, which the photo checks leave out, and nothing else of the island in it
		# but the ladder and the stair's railings
		railed = forward(self.model.parts(materials=["rail"])["island_details"].reshape(-1, 3))
		self.assertAlmostEqual(railed[:, 1].max(), 32.025, places=3)
		self.assertTrue(((np.abs(railed[:, 2] - 20) < 0.03) | (np.abs(railed[:, 2] - 28.5) < 0.04) | (np.abs(railed[:, 2] - 29.0) < 0.06)
			| (np.abs(railed[:, 2] - 30.0) < 0.06)).all())
		dish = details[np.abs(details[:, 0] + 20.5) < 0.07]
		np.testing.assert_allclose([dish[:, 1].min(), dish[:, 1].max(), dish[:, 2].min(), dish[:, 2].max()], [24.5, 25.5, 23.5, 24.5], atol=0.02)
		self.assertAlmostEqual(np.ptp(dish[:, 0]), 0.12, places=3)   # a disc facing aft
		brace = details[(np.abs(details[:, 0] + 12) < 0.21) & (details[:, 1] < 31.3) & (details[:, 1] > 28.7)]
		self.assertGreater(brace[:, 2].max(), 26.8)   # out to its end
		box = details[details[:, 1] > 39]
		np.testing.assert_allclose([box[:, 0].min(), box[:, 0].max(), box[:, 1].max(), box[:, 2].min()], [-13, -11, 40.25, 22.5], atol=1e-4)

	def test_turned_radome(self):
		# the acorn's bands in the radomes' group above its seam at 32, its
		# drum the island's; each face turned out from the axis or up
		tris = self.model.parts(materials=["domes"])["island"]
		near = np.linalg.norm(tris[:, :, [0, 2]].mean(1) - [-16, 22], axis=1) < 1.2
		acorn = tris[near]
		self.assertAlmostEqual(acorn[:, :, 1].max(), 33.9, places=3)
		self.assertGreaterEqual(acorn[:, :, 1].min(), 32.0 - 1e-6)
		widest = np.linalg.norm(acorn.reshape(-1, 3)[:, [0, 2]] - [-16, 22], axis=1).max()
		self.assertAlmostEqual(widest, 1.0, places=3)
		normal = np.cross(acorn[:, 1] - acorn[:, 0], acorn[:, 2] - acorn[:, 0])
		middle = acorn.mean(1)
		radial = np.stack([middle[:, 0] + 16, np.zeros(len(middle)), middle[:, 2] - 22], 1)
		self.assertTrue((np.einsum("ij,ij->i", normal, radial) + normal[:, 1] * 0.5 > 0).all())
		drum = self.model.parts(materials=["island"])["island"].reshape(-1, 3)
		drum = drum[np.linalg.norm(drum[:, [0, 2]] - [-16, 22], axis=1) < 0.61]
		self.assertAlmostEqual(drum[:, 1].max(), 32.0, places=3)

	def test_paths_ladders_stairs_and_slabs(self):
		details = self.model.parts()["island_details"].reshape(-1, 3)
		# the pipe round, up the face and along it at 25
		pipe = details[(np.abs(details[:, 2] - 28.5) < 0.051) & (details[:, 0] > -8.1) & (details[:, 0] < -5.9) & (details[:, 1] < 25.1)]
		np.testing.assert_allclose([pipe[:, 1].min(), pipe[:, 0].min()], [20, -8], atol=0.06)
		upright = pipe[pipe[:, 1] < 24.8]
		self.assertLess(np.hypot(upright[:, 0] + 6, upright[:, 2] - 28.5).max(), 0.0501)   # round, no square bar's corners
		# the ladder: two stiles half a metre apart, a rung every 0.3 m
		ladder = self.model.parts(materials=["rail"])["island_details"]
		ladder = ladder[(np.abs(ladder[:, :, 2].mean(1) - 28.5) < 0.1) & (ladder[:, :, 1].max(1) <= 22.0 + 1e-6)]
		rungs = ladder[np.ptp(ladder[:, :, 0], axis=1) > 0.4]
		heights = np.sort(rungs[:, :, 1].mean(1))
		self.assertEqual(1 + (np.diff(heights) > 0.1).sum(), 10)
		self.assertAlmostEqual(np.ptp(ladder[:, :, 0]), 0.56, places=2)
		# the stair: a flat tread every 0.23 m of its rise between two
		# stringers, railed
		stair = details[(np.abs(details[:, 2] - 29.5) < 1.3) & (details[:, 0] <= -13.9) & (details[:, 1] > 24.0)]
		self.assertAlmostEqual(stair[:, 1].max(), 30.0, places=1)   # its railing a metre over the top
		self.assertLess(stair[:, 1].min(), 24.8)   # its stringers under its foot
		treads = self.model.parts()["island_details"]
		treads = treads[(np.ptp(treads[:, :, 1], axis=1) < 1e-4) & (np.ptp(treads[:, :, 2], axis=1) > 0.93) & (np.abs(treads[:, :, 2].mean(1) - 29.5) < 0.2) & (treads[:, :, 1].mean(1) > 25.1)]
		heights = np.unique(treads[:, :, 1].mean(1).round(3))
		self.assertEqual(len(heights), 2 * 17)   # each a top and an underside
		# the slab standing 0.2 m forward of its corners
		slab = details[(details[:, 0] > -4.6) & (details[:, 0] < -4.2)]
		self.assertAlmostEqual(slab[:, 0].max(), -4.3, places=3)

	def test_lamps_round_the_shapes(self):
		# a lamp at each point plates.lamps sets round the square and inside
		# its hole, standing out of the plate's face, in the lamps' paint
		sys.path.insert(0, str(HERE))
		import plates
		cell, plate = LAYOUT["lettering"]["cells"]["square"], LAYOUT["lettering"]["plates"][2]
		feet = plates.lamps(plate, cell, [-12.5, 24])
		self.assertEqual(len(feet), 13)   # ten round the square's 4.8 m, three round the hole's 0.8
		lit = self.model.parts(materials=["lights"])["island_details"].reshape(-1, 3)
		lit = lit[lit[:, 0] > -36]   # the tower's own stand aft
		self.assertAlmostEqual(lit[:, 0].min(), -3.97 - 0.035, places=3)   # sunk 35 mm in the plate
		self.assertAlmostEqual(lit[:, 0].max(), -3.82, places=3)
		for (x, y, z), _ in feet:
			near = lit[np.hypot(lit[:, 1] - y, lit[:, 2] - z) < 0.081]
			self.assertGreaterEqual(len(near), 12, (y, z))
		# none on the white: each lamp outside the square, or inside its hole
		inside = (np.abs(lit[:, 1] - 21) < 0.5 - 0.01) & (np.abs(lit[:, 2] - 22) < 0.5 - 0.01)
		hole = (np.abs(lit[:, 1] - 21) < 0.2) & (np.abs(lit[:, 2] - 22) < 0.2)
		self.assertFalse((inside & ~hole).any())

	def test_ship_file(self):
		cat = self.ship["catapults"][0]
		self.assertAlmostEqual(cat["heading"], 5, places=2)   # positive to port
		self.assertEqual(cat["stroke"], 90.0)
		self.assertEqual(self.ship["deck"]["outline"], DECK["outline"])
		self.assertEqual(sorted(self.ship["joints"]), ["antenna_port_aft", "antenna_port_forward", "barricade_port", "catapult_1_deflector", "catapult_1_deflector_crank", "catapult_1_deflector_rod", "catapult_1_shuttle",
			"catapult_console_bow", "catapult_console_waist", "elevator_1", "gun_port_elevation", "gun_port_train", "wire_1_sheave_port", "wire_1_sheave_starboard", "wire_1_support_1"])
		self.assertEqual(self.ship["consoles"], LAYOUT["consoles"])
		self.assertEqual(self.ship["antennas"], LAYOUT["antennas"])
		self.assertEqual(self.ship["joints"]["catapult_1_shuttle"]["keys"], [[0, 0], [1, 90.0]])
		# the deflector faces square to its hinge: the starboard end further
		# forward turns it to port
		deflector = cat["deflector"]
		self.assertAlmostEqual(deflector["heading"], np.degrees(np.arctan2(0.5, 10)), places=2)
		self.assertEqual([deflector["x"], deflector["z"]], [5.25, -10.44])
		self.assertAlmostEqual(deflector["width"], np.hypot(0.5, 10), places=3)
		self.assertEqual(self.ship["lens"], LAYOUT["lens"])
		self.assertEqual(self.ship["lights"], LAYOUT["lights"])
		self.assertEqual(self.ship["takeoff"], {"line": [[-40, 3], [60, 3]], "width": 8, "starts": [{"name": "start_250", "x": -16.2, "lip": 76.2}]})

	def test_deck_wears_its_paint(self):
		# the deck material's base colour is paint.py's image, the texture's size
		raw = self.glb.read_bytes()
		length = int.from_bytes(raw[12:16], "little")
		gltf = json.loads(raw[20 : 20 + length])
		deck = next(m for m in gltf["materials"] if m["name"] == "deck")
		texture = gltf["textures"][deck["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
		image = gltf["images"][texture["source"]]
		view = gltf["bufferViews"][image["bufferView"]]
		start = 20 + length + 8 + view.get("byteOffset", 0)
		png = raw[start : start + view["byteLength"]]
		self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
		self.assertEqual((int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")), (220, 80))
		# and the lettering's is letters.py's, at its atlas's size
		lettering = next(m for m in gltf["materials"] if m["name"] == "lettering")
		texture = gltf["textures"][lettering["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
		view = gltf["bufferViews"][gltf["images"][texture["source"]]["bufferView"]]
		start = 20 + length + 8 + view.get("byteOffset", 0)
		png = raw[start : start + view["byteLength"]]
		self.assertEqual((int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")), (64, 32))
		# the deck's colour and surface maps, the lettering's and the nets'; the island's, hull's, radomes' and deflectors' colour, normal and
		# surface maps; and the boot top's colour and surface
		self.assertEqual(len(gltf["images"]), 18)
		# the lettering cut out: clear but for its text, so a plate shows the face behind it
		self.assertEqual(lettering.get("alphaMode"), "MASK")
		self.assertEqual(png[25], 6)   # colour type RGBA

	def test_every_painted_surface_has_its_surface_map(self):
		# every textured material names its roughness and metalness's image and
		# its occlusion's, one image for both, but the sheets cut out by their
		# alpha
		raw = self.glb.read_bytes()
		gltf = json.loads(raw[20 : 20 + int.from_bytes(raw[12:16], "little")])
		textured = [m for m in gltf["materials"] if "baseColorTexture" in m["pbrMetallicRoughness"] and m.get("alphaMode") != "MASK"]
		self.assertIn("deck", {m["name"] for m in textured})
		self.assertGreaterEqual(len(textured), 6)
		for m in textured:
			rough = m["pbrMetallicRoughness"].get("metallicRoughnessTexture")
			self.assertIsNotNone(rough, m["name"])
			self.assertIn("occlusionTexture", m, m["name"])
			source = lambda t: gltf["textures"][t["index"]]["source"]
			self.assertEqual(source(rough), source(m["occlusionTexture"]), m["name"])
			self.assertEqual(m["pbrMetallicRoughness"].get("roughnessFactor", 1.0), 1.0, m["name"])
			self.assertEqual(m["pbrMetallicRoughness"].get("metallicFactor", 1.0), 1.0, m["name"])

	def test_deck_shaded_where_things_stand_on_it(self):
		# the deck's surface map, port at the top and the bow to the right: open
		# to the sky in the middle of the deck, shaded at the island's foot on
		# every side, its roughness the non-skid's where nothing is painted
		raw = self.glb.read_bytes()
		length = int.from_bytes(raw[12:16], "little")
		gltf = json.loads(raw[20 : 20 + length])
		deck = next(m for m in gltf["materials"] if m["name"] == "deck")
		view = gltf["bufferViews"][gltf["images"][gltf["textures"][deck["occlusionTexture"]["index"]]["source"]]["bufferView"]]
		start = 20 + length + 8 + view.get("byteOffset", 0)
		image = Image.open(io.BytesIO(raw[start : start + view["byteLength"]]))
		self.assertEqual(image.size, (220, 80))
		at = lambda x, z: image.getpixel((int((x + 110) / 220 * 220), int((z + 45) / 80 * 80)))
		self.assertGreaterEqual(at(-45, 0)[0], 250)
		self.assertAlmostEqual(at(-45, 5)[1] / 255, 0.95, delta=0.01)
		island = self.model.parts()["island"].reshape(-1, 3)
		foot = island[(island[:, 1] < 19.5) & (island[:, 0] > -36)]   # the block's, the tower standing aft of it
		x0, x1, z0 = foot[:, 0].min(), foot[:, 0].max(), foot[:, 2].min()
		self.assertLess(at((x0 + x1) / 2, z0 - 0.6)[0], 205)
		self.assertLess(at(x0 - 0.6, (z0 + foot[:, 2].max()) / 2)[0], 205)
		self.assertGreater(at((x0 + x1) / 2, z0 - 4.5)[0], at((x0 + x1) / 2, z0 - 0.6)[0] + 20)

	def gltf(self):
		raw = self.glb.read_bytes()
		return json.loads(raw[20 : 20 + int.from_bytes(raw[12:16], "little")])

	def test_glazed_level_seen_through(self):
		# the tower's body is the island's, its glass and fittings details, which
		# the engine's crash box leaves out
		island, details = self.model.parts()["island"], self.model.parts()["island_details"]
		self.assertTrue(crosses(island, [-41.5, 20.5, 19.0], [-41.5, 20.5, 29.0]))   # the hut
		self.assertTrue(crosses(island, [-41.5, 22.5, 19.0], [-41.5, 22.5, 29.0]))   # the band under the sill
		# a sight line across the level through its panes meets nothing but them
		self.assertFalse(crosses(island, [-42.5, 23.3, 19.0], [-42.5, 23.3, 29.0]))
		solid = self.model.parts(materials=[m["name"] for m in self.gltf()["materials"] if m["name"] != "pane"])["island_details"]
		self.assertFalse(crosses(solid, [-42.75, 23.3, 19.0], [-42.75, 23.3, 29.0]))
		self.assertTrue(crosses(details, [-42.75, 23.3, 19.0], [-42.75, 23.3, 24.0]))
		# the panes: see-through, leaning out 0.25 m for each metre up
		pane = next(m for m in self.gltf()["materials"] if m["name"] == "pane")
		self.assertEqual(pane.get("alphaMode"), "BLEND")
		glass = self.model.parts(materials=["pane"])["island_details"]
		port = glass[(glass[:, :, 2] < 21.1).all(1)].reshape(-1, 3)
		foot, head = port[port[:, 1] < 23.5], port[port[:, 1] > 23.5]
		self.assertAlmostEqual((foot[:, 2].mean() - head[:, 2].mean()) / (head[:, 1].mean() - foot[:, 1].mean()), 0.25, places=2)
		self.assertEqual(len(glass), 6 * 2)   # two panes to each side

	def test_radomes_smooth(self):
		# the island's sphere 48 round its equator, and drawn smooth: its
		# vertices shared between faces (flat shading gives each face its own)
		points = self.model.parts(materials=["domes"])["island"].reshape(-1, 3)   # the sphere's, not its plinth's top
		equator = points[(np.abs(points[:, 1] - 33.0) < 1e-3) & (np.abs(np.linalg.norm(points[:, [0, 2]] - [-12, 24], axis=1) - 1.5) < 0.01)]
		self.assertEqual(len(np.unique(np.round(equator, 3), axis=0)), 48)
		raw = self.glb.read_bytes()
		length = int.from_bytes(raw[12:16], "little")
		gltf = json.loads(raw[20 : 20 + length])
		names = [m["name"] for m in gltf["materials"]]
		mesh = gltf["meshes"][next(n["mesh"] for n in gltf["nodes"] if n["name"] == "island")]
		for primitive in mesh["primitives"]:
			vertices = gltf["accessors"][primitive["attributes"]["POSITION"]]["count"]
			triangles = gltf["accessors"][primitive["indices"]]["count"] // 3
			if names[primitive["material"]] == "domes":
				self.assertLess(vertices, triangles)       # smooth: shared
			elif names[primitive["material"]] == "island":
				self.assertGreater(vertices, triangles)    # the plating flat

	def test_weathered_atlases(self):
		# each weathered group's grey wears the group's material, unwrapped into
		# its atlas, which carries a colour and a normal map at the group's size
		raw = self.glb.read_bytes()
		length = int.from_bytes(raw[12:16], "little")
		gltf = json.loads(raw[20 : 20 + length])
		binary = raw[20 + length + 8:]
		from io import BytesIO
		from PIL import Image
		def picture(index):
			view = gltf["bufferViews"][gltf["images"][gltf["textures"][index]["source"]]["bufferView"]]
			start = view.get("byteOffset", 0)
			return np.asarray(Image.open(BytesIO(binary[start : start + view["byteLength"]])), float)
		materials = [m["name"] for m in gltf["materials"]]
		srgb = lambda c: np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)
		for group, meshes, size, paint, source, floor in (("island", ("island", "island_details"), 128, [0.30, 0.32, 0.33], "grey", 0.04),
				("hull", ("hull", "sponsons"), 128, [0.30, 0.32, 0.33], "grey", 0.04), ("domes", ("island",), 128, [0.7, 0.7, 0.68], "radome", 0.01)):
			m = gltf["materials"][materials.index(group)]
			colour = picture(m["pbrMetallicRoughness"]["baseColorTexture"]["index"])
			normal = picture(m["normalTexture"]["index"])
			self.assertEqual(colour.shape[:2], (size, size), group)
			self.assertGreater(colour[..., :3].std(), 2.0, group)   # weathered, not one flat grey
			self.assertGreater(np.abs(normal[..., :2] - 128).max(), 3.0, group)   # the seams' relief
			# only the group's own faces reach its atlas: the texels between its
			# islands stay the plain paint (a face outside it, given the whole
			# square by a new UV layer, covers most of them: 1-2% left here
			# against 8-18%)
			plain = np.floor(srgb(np.array(paint)) * 255 + 0.5)
			self.assertGreater(np.all(colour[..., :3] == plain, axis=-1).mean(), floor, group)
			# and its faces as baked: no two of its meshes' faces on one texel,
			# though a later group unwraps the same mesh
			if len(meshes) > 1:
				covered = sum(self.covered(name, group, 256) for name in meshes)
				self.assertLess((covered > 1).mean(), 0.002, group)
			for name in meshes:
				mesh = gltf["meshes"][next(n["mesh"] for n in gltf["nodes"] if n["name"] == name)]
				worn = [pr for pr in mesh["primitives"] if materials[pr["material"]] == group]
				self.assertTrue(worn and all("TEXCOORD_0" in pr["attributes"] for pr in worn), name)
				self.assertFalse([pr for pr in mesh["primitives"] if materials[pr["material"]] == source], name)
		# the boot top's atlas a colour map alone at its size, scuffed, its faces
		# still the boot's paint below the boot top
		m = gltf["materials"][materials.index("boot")]
		self.assertNotIn("normalTexture", m)
		colour = picture(m["pbrMetallicRoughness"]["baseColorTexture"]["index"])
		self.assertEqual(colour.shape[:2], (64, 64))
		self.assertGreater(colour[..., :3].std(), 2.0)
		boot = self.model.parts(materials=["boot"])["hull"].reshape(-1, 3)
		self.assertLessEqual(boot[:, 1].max(), 1.0 + 1e-3)
		# the island's radomes weathered in their own group, their plinths in
		# the island's; the Phalanx's radome left in the plain paint
		domes = self.model.parts(materials=["domes"])["island"].reshape(-1, 3)
		self.assertAlmostEqual(domes[:, 1].max(), 34.5, places=2)
		self.assertGreater(domes[:, 1].min(), 31.4)
		self.assertTrue(self.model.parts(materials=["radome"])["weapons"].size)

	def test_one_uv_set_a_mesh(self):
		# every textured material reads the first UV set and every mesh
		# exports one (the engine puts each material's images back by name
		# on that set): where a mesh wears the deck's paint and an atlas (the
		# deflector), the deck's faces keep the deck's mapping in it
		raw = self.glb.read_bytes()
		length = int.from_bytes(raw[12:16], "little")
		gltf = json.loads(raw[20 : 20 + length])
		for mesh in gltf["meshes"]:
			for primitive in mesh["primitives"]:
				sets = [k for k in primitive["attributes"] if k.startswith("TEXCOORD")]
				self.assertLessEqual(sets, ["TEXCOORD_0"], mesh["name"])
		for m in gltf["materials"]:
			for texture in (m.get("pbrMetallicRoughness", {}).get("baseColorTexture"), m.get("normalTexture")):
				if texture:
					self.assertEqual(texture.get("texCoord", 0), 0, m["name"])
		(x0, x1), (z0, z1) = LAYOUT["deck"]["texture"]["x"], LAYOUT["deck"]["texture"]["z"]
		mesh = self.model.nodes[self.model.index["catapult_1_deflector"]]["mesh"]
		k = [m for _, m in self.model.meshes[mesh]].index("deck")
		tris = self.model.parts(materials=["deck"])["catapult_1_deflector"]   # at rest, in the ship frame
		uvs = self.model.uvs[mesh][k]
		want = np.stack([(tris[..., 0] - x0) / (x1 - x0), (tris[..., 2] - z0) / (z1 - z0)], -1)   # glTF's v Blender's flipped
		np.testing.assert_allclose(uvs, want, atol=1e-4)

	def test_deflector_baked_raised(self):
		# the deflector's atlas baked with it raised, as it is seen behind a
		# jet (layout.weathering.raised), and the model exported at rest: its
		# pit's walls, lidded by the panel at rest and open to the sky raised,
		# baked open: past 0.62 of the plain paint's sRGB, halfway between the
		# 0.58 they read baked lowered (the panel's 0.3 m over its floor) and
		# the 0.66 raised, read clear of their outlines in a 256 px atlas. Each face reads its atlas through the UV set its material
		# names (on the panel the deck's is its first)
		raw = self.glb.read_bytes()
		length = int.from_bytes(raw[12:16], "little")
		gltf = json.loads(raw[20 : 20 + length])
		binary = raw[20 + length + 8:]
		from io import BytesIO
		from PIL import Image, ImageDraw

		def accessor(i):
			a = gltf["accessors"][i]
			view = gltf["bufferViews"][a["bufferView"]]
			width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
			kind = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]]
			return np.frombuffer(binary, kind, a["count"] * width, view.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, width)

		node = next(n for n in gltf["nodes"] if n["name"] == "pits")
		texels = []
		for primitive in gltf["meshes"][node["mesh"]]["primitives"]:
			m = gltf["materials"][primitive["material"]]
			if m["name"] != "deflectors":
				continue
			texture = m["pbrMetallicRoughness"]["baseColorTexture"]
			view = gltf["bufferViews"][gltf["images"][gltf["textures"][texture["index"]]["source"]]["bufferView"]]
			start = view.get("byteOffset", 0)
			colour = np.asarray(Image.open(BytesIO(binary[start : start + view["byteLength"]])), float)[..., :3].mean(-1)
			size = colour.shape[0]
			index = accessor(primitive["indices"]).ravel()
			position = accessor(primitive["attributes"]["POSITION"])[index].reshape(-1, 3, 3).astype(float)
			uv = accessor(primitive["attributes"][f"TEXCOORD_{texture.get('texCoord', 0)}"])[index].reshape(-1, 3, 2)
			mask = Image.new("L", (size, size), 0)
			pen = ImageDraw.Draw(mask)
			for corners, uvs in zip(position, uv):
				if np.ptp(corners[:, 1]) > 0.5:   # a wall's full height, not a bearing
					pen.polygon([(u * size, v * size) for u, v in uvs], fill=1)
			# only the texels clear of the walls' outlines: those on them take in
			# whatever the atlas packs beside the walls, and moved its reading
			# by a tenth when a rib elsewhere on the panel changed by 1 mm
			from PIL import ImageFilter
			texels += colour[np.asarray(mask.filter(ImageFilter.MinFilter(3))) > 0].tolist()
		self.assertGreater(len(texels), 100)
		srgb = lambda c: 1.055 * c ** (1 / 2.4) - 0.055
		plain = 255 * srgb(np.array([0.30, 0.32, 0.33])).mean()
		self.assertGreater(np.mean(texels), 0.62 * plain, (np.mean(texels) / plain))
		self.assertEqual(self.model.rotated(), [])

	def covered(self, name, material, size):
		# how many of a node's faces in `material` cover each texel of its atlas
		from PIL import Image, ImageDraw
		mesh = self.model.nodes[self.model.index[name]]["mesh"]
		image = Image.new("L", (size, size), 0)
		pen = ImageDraw.Draw(image)
		for k, (_, m) in enumerate(self.model.meshes[mesh]):
			if m == material:
				for t in self.model.uvs[mesh][k].reshape(-1, 3, 2):
					pen.polygon([(u * size, v * size) for u, v in t], fill=1)
		return np.asarray(image).astype(int)

	def test_numbers_read_from_outside(self):
		# each plate's cell (u 0.5-1 across the atlas, v 0 at its top row)
		# runs to the viewer's right: aft to forward on the starboard face,
		# forward to aft on the port face, and bottom to top up it
		index = self.model.index["island_faces"]
		mesh = self.model.nodes[index]["mesh"]
		materials = [m for _, m in self.model.meshes[mesh]]
		k = materials.index("lettering")
		tris = self.model.meshes[mesh][k][0].reshape(-1, 3)
		uv = self.model.uvs[mesh][k].reshape(-1, 2)
		for z, sign in ((28, 1), (20, -1)):
			front = np.abs(tris[:, 2] - (z + sign * 0.03)) < 1e-3
			self.assertGreater(front.sum(), 0, z)
			s = (tris[front, 0] + 12) / 4
			u = 0.5 + 0.5 * (s if sign > 0 else 1 - s)
			self.assertTrue(np.allclose(uv[front, 0], u, atol=1e-4), z)
			self.assertTrue(np.allclose(uv[front, 1], 1 - (tris[front, 1] - 21) / 2, atol=1e-4), z)

	def test_features(self):
		self.assertEqual(self.features["landmarks"]["deck_bow_port"], {"at": [100, 19.0, -40], "node": "deck"})

	def test_island_marks(self):
		# what the photos mark on the island, for the photo match to judge: a
		# radome at the centre of its top's outline (its top less its widest
		# radius, not its widest ring), a prism's ends at their middles half way
		# up, a detail at its centre
		marks = self.features["landmarks"]
		for name, at, node in (("dome_acorn", [-16, 32.9, 22], "island"), ("block_port_tip", [-12.5, 25.0, 20], "island"),
				("block_starboard_tip", [-12.5, 25.0, 28], "island"), ("box_centre", [-12, 40, 24], "island_details")):
			np.testing.assert_allclose(marks[name]["at"], at, atol=1e-4, err_msg=name)
			self.assertEqual(marks[name]["node"], node)

	def faces(self, name, materials=None):
		tris = self.model.parts(materials=materials)[name]
		normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
		return tris, normals / np.linalg.norm(normals, axis=1)[:, None]

	def test_island_block_leans_in(self):
		tris, normals = self.faces("island")
		block = (tris[:, :, 0] > -36).all(1)   # the tower stands aft of it
		tris, normals = tris[block], normals[block]
		points = tris.reshape(-1, 3)
		self.assertAlmostEqual(points[:, 1].max(), 45.0, places=3)   # the mast's top
		# the roof's own triangles (the mast and the dome's plinth stand on it)
		corners = np.array([[-19, 31, 21], [-6, 31, 21], [-6, 31, 27], [-19, 31, 27]])
		top = (np.linalg.norm(tris[:, :, None, :] - corners, axis=3).min(2) < 1e-4).all(1)
		bottom = (np.abs(tris[:, :, 1] - 19.0) < 1e-4).all(1)
		self.assertTrue(top.any() and bottom.any())
		self.assertTrue((normals[top, 1] > 0.99).all())    # the roof faces up
		self.assertTrue((normals[bottom, 1] < -0.99).all())
		roof = tris[top].reshape(-1, 3)
		self.assertAlmostEqual(roof[:, 0].min(), -19, places=3)   # the upper plan
		base = tris[bottom].reshape(-1, 3)
		self.assertAlmostEqual(base[:, 0].min(), -20, places=3)
		self.assertAlmostEqual(base[:, 2].max(), 28, places=3)   # starboard is +z

	def test_island_dome_and_ship_file(self):
		island = self.ship["island"]
		self.assertEqual(island["prisms"], [{"outline": [[-20, 20], [-5, 20], [-5, 28], [-20, 28]], "bottom": 19.0, "top": 31.0}])
		self.assertEqual(island["mast"], {"position": [-12, 24], "top": 45.0})
		points = self.model.parts()["island"].reshape(-1, 3)
		near = points[np.linalg.norm(points - [-12, 33, 24], axis=1) < 1.6]
		self.assertAlmostEqual(near[:, 1].max(), 34.5, places=3)   # the dome's top

	def test_sponson_and_its_phalanx(self):
		sponson = self.model.parts()["sponsons"].reshape(-1, 3)
		quarter = sponson[np.isclose(sponson[:, 0], -90) | np.isclose(sponson[:, 0], -80)]   # its corners
		self.assertAlmostEqual(quarter[:, 1].min(), 8.0, places=4)
		self.assertAlmostEqual(quarter[:, 1].max(), 12.0, places=4)
		weapons = self.model.parts()["weapons"].reshape(-1, 3)
		weapons = weapons[weapons[:, 0] < -70]   # but for the gun's
		self.assertAlmostEqual(weapons[:, 1].max(), 15.58, places=2)   # the radome's top
		np.testing.assert_allclose(weapons[weapons[:, 1].argmax()][[0, 2]], [-85, -16], atol=0.05)
		# trained to starboard: the barrels run out along +z from the axis, not along x
		barrels = weapons[(np.abs(weapons[:, 1] - 13.25) < 0.18) & (weapons[:, 0] < -80)]
		self.assertAlmostEqual(barrels[:, 2].max(), -16 + 2.2, places=3)
		self.assertLess(barrels[:, 0].max(), -85 + 0.81)
		radome = self.model.parts(materials=["radome"])["weapons"].reshape(-1, 3)
		self.assertAlmostEqual(radome[np.abs(radome[:, 0] + 85) < 1][:, 1].min(), 13.68, places=3)
		# the other: its barrels forward of its axis, its pedestal down to 9
		raised = weapons[(weapons[:, 0] > -77) & (weapons[:, 0] < -72) & (np.abs(weapons[:, 2] + 16) < 0.9)]
		muzzle = raised[raised[:, 0].argmax()]
		self.assertAlmostEqual(muzzle[0], -75 + 2.2, places=2)
		self.assertAlmostEqual(muzzle[1], 11.25, delta=0.18)
		self.assertAlmostEqual(raised[:, 1].min(), 9.0, places=3)

	def test_vehicles(self):
		# each parked tractor its kind's parts on the deck where it stands: the
		# one fore and aft with its cab forward, the one turned to port with its
		# cab to port; all in their own node, and in the ship file as the
		# server collides with them
		vehicles = self.model.parts()["vehicles"].reshape(-1, 3)
		self.assertAlmostEqual(vehicles[:, 1].min(), 19.0, places=4)
		self.assertAlmostEqual(vehicles[:, 1].max(), 20.6, places=4)
		cab = self.model.parts(materials=["blue"])["vehicles"].reshape(-1, 3)
		ahead = cab[np.abs(cab[:, 2] - 10) < 1.0]
		ahead = ahead[ahead[:, 0] > 35]
		np.testing.assert_allclose([ahead[:, 0].min(), ahead[:, 0].max()], [40.5, 41.5], atol=1e-4)
		turned = cab[np.abs(cab[:, 0] - 30) < 1.0]
		np.testing.assert_allclose([turned[:, 2].min(), turned[:, 2].max()], [8.5, 9.5], atol=1e-4)   # to port: toward -z
		self.assertEqual(len(self.model.parts(materials=["white"])["vehicles"]), 2 * 12)   # each body a box's twelve triangles
		# a part marked mirror stands on both sides, each copy wound outward:
		# the fore-and-aft tractor's lamps at z 9.3 and 10.7
		lamps = self.model.parts(materials=["red"])["vehicles"]
		self.assertEqual(len(lamps), 2 * 2 * 12)
		middle = lamps.mean(1)
		normal = np.cross(lamps[:, 1] - lamps[:, 0], lamps[:, 2] - lamps[:, 0])
		for z in (9.3, 10.7):
			mine = (np.abs(middle[:, 0] - 41.4) < 0.11) & (np.abs(middle[:, 2] - z) < 0.11)
			self.assertEqual(mine.sum(), 12, z)
			self.assertTrue((((middle[mine] - [41.4, 19.5, z]) * normal[mine]).sum(1) > 0).all(), z)
		# the body and the step welded to it along the body's edge each wound
		# outward
		for paint, centre in (("white", [40, 19.5, 10]), ("grey", [41.25, 19.5, 11.15])):
			tri = self.model.parts(materials=[paint])["vehicles"]
			middle = tri.mean(1)
			mine = np.linalg.norm(middle - centre, axis=1) < 1.9
			normal = np.cross(tri[mine, 1] - tri[mine, 0], tri[mine, 2] - tri[mine, 0])
			self.assertEqual(mine.sum(), 12, paint)
			self.assertTrue((((middle[mine] - centre) * normal).sum(1) > 0).all(), paint)
		self.assertEqual(self.ship["vehicles"], [
			{"kind": "tractor", "outline": [[38.5, 9.0], [41.5, 9.0], [41.5, 11.0], [38.5, 11.0]], "top": 20.6},
			{"kind": "tractor", "outline": [[29.0, 11.5], [29.0, 8.5], [31.0, 8.5], [31.0, 11.5]], "top": 20.6}])

	def test_sponson_details(self):
		# what stands on a sponson is built with it: the house's eight corners
		sponson = np.round(self.model.parts()["sponsons"].reshape(-1, 3), 4)
		for x in (-83.5, -81.5):
			for y in (12.0, 13.0):
				for z in (-14.5, -12.5):
					self.assertTrue((np.abs(sponson - [x, y, z]) < 1e-3).all(1).any(), (x, y, z))
		# and its faces wound outward, though the node it is merged into is not
		# closed as a whole (the railings' and catwalks' open parts)
		tri = self.model.parts()["sponsons"]
		middle = tri.mean(1)
		mine = (np.abs(middle[:, 0] + 82.5) < 1.001) & (np.abs(middle[:, 1] - 12.5) < 0.501) & (np.abs(middle[:, 2] + 13.5) < 1.001)
		normal = np.cross(tri[mine, 1] - tri[mine, 0], tri[mine, 2] - tri[mine, 0])
		self.assertEqual(mine.sum(), 12)
		self.assertTrue((((middle[mine] - [-82.5, 12.5, -13.5]) * normal).sum(1) > 0).all())

	def test_hull_details(self):
		# what hangs on the hull's sides is built with the sponsons: the bar's
		# square section at both its ends
		sides = np.round(self.model.parts()["sponsons"].reshape(-1, 3), 4)
		for y in (9.0, 13.0):
			for dx in (-0.1, 0.1):
				for dz in (-0.1, 0.1):
					self.assertTrue((np.abs(sides - [-60 + dx, y, 24.0 + dz]) < 1e-3).all(1).any(), (dx, y, dz))

	def test_sponson_detail_slopes(self):
		# a prism under a sponson with a plan of its own at the top: its top
		# corners on that plan, its foot on its outline, so its forward face
		# slopes back from (-82, 8) to (-84, 7)
		sponson = np.round(self.model.parts()["sponsons"].reshape(-1, 3), 4)
		has = lambda q: (np.abs(sponson - q) < 1e-3).all(1).any()
		for z in (-19, -17):
			self.assertTrue(has([-82, 8, z]), z)
			self.assertTrue(has([-84, 7, z]), z)
			self.assertFalse(has([-82, 7, z]), z)

	def test_rounded_box(self):
		# a box rounded along x: its ends at -87 and -85, its section's corners
		# drawn in 0.2 (the tangent points), the sharp corner gone
		sponson = np.round(self.model.parts()["sponsons"].reshape(-1, 3), 4)
		has = lambda q: (np.abs(sponson - q) < 1e-3).all(1).any()
		for x in (-87, -85):
			self.assertTrue(has([x, 13.0, -17.7]), x)
			self.assertTrue(has([x, 12.8, -17.5]), x)
			self.assertTrue(has([x, 12.0, -18.3]), x)
			self.assertFalse(has([x, 13.0, -17.5]), x)
		locker = sponson[(sponson[:, 0] > -87.01) & (sponson[:, 0] < -84.99) & (sponson[:, 2] < -17.4) & (sponson[:, 1] > 11.99)]
		self.assertAlmostEqual(locker[:, 1].max(), 13.0, places=4)
		self.assertAlmostEqual(locker[:, 2].min(), -18.5, places=4)
		# and every face of it wound outward, its ends as well as its sides
		tri = self.model.parts()["sponsons"]
		middle = tri.mean(1)
		mine = (middle[:, 0] > -87.01) & (middle[:, 0] < -84.99) & (middle[:, 2] < -17.49) & (middle[:, 2] > -18.51) & (middle[:, 1] > 11.99) & (middle[:, 1] < 13.01)
		normal = np.cross(tri[mine, 1] - tri[mine, 0], tri[mine, 2] - tri[mine, 0])
		self.assertGreater(mine.sum(), 20)
		self.assertTrue((((middle[mine] - [-86.0, 12.5, -18.0]) * normal).sum(1) > 0).all())

	def test_dome_segments(self):
		# a dome of 8 segments round and 4 from pole to pole: 8 triangles at
		# each pole and 16 quads between, 48 triangles
		tri = self.model.parts()["sponsons"]
		middle = tri.mean(1)
		knob = np.linalg.norm(middle - [-88.5, 12.3, -13.0], axis=1) < 0.31
		self.assertEqual(knob.sum(), 48)

	def test_gun_tub_knee_holes(self):
		# its knee (x -69.9, 0.06 thick) holed through at its holes' middles,
		# 1.0 out from the face (z 30) and 0.6 under the floor's underside
		# (15.8), and 2.2 out and 0.25 under, solid beside them
		sponson = self.model.parts()["sponsons"]
		through = lambda y, z: crosses(sponson, [-69.7, y, z], [-70.1, y, z])
		self.assertFalse(through(15.2, 31.0))
		self.assertFalse(through(15.2, 31.4))
		self.assertFalse(through(15.55, 32.2))
		self.assertTrue(through(15.2, 30.3))     # between the face and the hole
		self.assertTrue(through(15.6, 31.75))    # between the two holes
		self.assertTrue(through(14.65, 31.0))    # under the big hole (its foot 14.7, the knee's edge 14.5 there)

	def test_gun_tub_knee_toe(self):
		# the knee's outer end (z 33) upright from the floor's underside (15.8)
		# for its toe, 0.3, its edge sloping from there (15.5) to its foot
		sponson = self.model.parts()["sponsons"]
		through = lambda y, z: crosses(sponson, [-69.7, y, z], [-70.1, y, z])
		self.assertTrue(through(15.6, 32.95))    # beside the toe: sloping from the corner it would end at 15.77
		self.assertFalse(through(15.4, 32.95))
		self.assertTrue(through(14.55, 31.0))    # the edge 14.5 at 1 m out
		self.assertFalse(through(14.45, 31.0))

	def test_gun_tub_shaped_hole(self):
		# both knees of the chained tub (x 20.1 and 23.9) holed through at the
		# hole's middle, 1.2 out from the face (z -40) and 0.7 under the
		# floor's underside (15.8), and near its sides, but solid in its
		# square corner, which is rounded off, and beside it
		sponson = self.model.parts()["sponsons"]
		for x in (20.1, 23.9):
			through = lambda y, z: crosses(sponson, [x + 0.2, y, z], [x - 0.2, y, z])
			self.assertFalse(through(15.1, -41.2), x)
			self.assertFalse(through(15.45, -41.2), x)
			self.assertFalse(through(15.1, -40.45), x)
			self.assertTrue(through(15.47, -40.43), x)   # the corner's rounding
			self.assertTrue(through(15.6, -41.2), x)     # over the hole
			self.assertTrue(through(15.1, -40.2), x)     # between the face and the hole

	def test_gun_tub_chains(self):
		# the chained tub's outboard side: a post at each corner and one
		# between, 1 m high; three chains between each pair, each hanging
		# 0.16 in its middle; and no rail
		rail = self.model.parts(materials=["rail"])["sponsons"].reshape(-1, 3)
		side = rail[(np.abs(rail[:, 2] + 44) < 0.04) & (rail[:, 0] > 19.9) & (rail[:, 0] < 24.1)]
		self.assertAlmostEqual(side[:, 1].max(), 17.0, places=3)
		tops = side[side[:, 1] > 16.99]
		self.assertEqual(sorted({round(float(x)) for x in tops[:, 0]}), [20, 22, 24])
		heights = lambda x: side[np.abs(side[:, 0] - x) < 0.02][:, 1]
		middle = heights(21.0)
		for k in range(3):
			hung = 16.0 + (k + 1) / 3 - 0.04 - 0.16
			near = middle[np.abs(middle - hung) < 0.03]
			self.assertGreater(len(near), 0, k)
		self.assertEqual((np.abs(middle[:, None] - (16.0 + np.array([1, 2, 3]) / 3 - 0.2)).min(1) > 0.03).sum(), 0)

	def test_railing_mitred(self):
		# the tub's railing (round its outboard sides: (-70, 30) to (-70, 33)
		# to (-66, 33) to (-66, 30)): its top rail one bar mitred at both
		# corners, its outer corners at (-70.025, 33.025) and (-65.975,
		# 33.025), not a bar a run overlapping the next there; its posts from
		# 1 cm into the floor to the top rail's underside (17.075)
		rail = self.model.parts(materials=["rail"])["sponsons"].reshape(-1, 3)
		top = rail[np.isclose(rail[:, 1], 17.125, atol=1e-4) & (rail[:, 0] > -70.1) & (rail[:, 0] < -65.9) & (rail[:, 2] > 29.9)]
		for corner in ((-70.025, 33.025), (-65.975, 33.025), (-69.975, 32.975), (-66.025, 32.975)):
			self.assertTrue((np.linalg.norm(top[:, [0, 2]] - corner, axis=1) < 1e-3).any(), corner)
		for wrong in ((-70.025, 33.0), (-65.975, 33.0)):   # a run's square end at the corner
			self.assertFalse((np.linalg.norm(top[:, [0, 2]] - wrong, axis=1) < 1e-3).any(), wrong)
		posts = rail[(rail[:, 0] > -70.1) & (rail[:, 0] < -65.9) & (rail[:, 2] > 29.9)]
		self.assertAlmostEqual(posts[:, 1].min(), 15.99, places=4)
		self.assertTrue(np.isclose(posts[:, 1], 17.075, atol=1e-4).any())

	def test_gun_tub_is_a_railed_floor(self):
		# a floor 0.2 thick at 16, a railing 1.1 over it on its outboard sides
		# only, a knee from the floor's outer edge down to 14 at the face
		sponson = self.model.parts()["sponsons"].reshape(-1, 3)
		tub = sponson[(sponson[:, 0] > -70.1) & (sponson[:, 0] < -65.9) & (sponson[:, 2] > 29.4)]
		self.assertAlmostEqual(tub[:, 1].max(), 17.125, places=3)   # the top rail
		self.assertAlmostEqual(tub[:, 1].min(), 14.0, places=3)     # the knee's foot
		under = tub[np.isclose(tub[:, 1], 15.8, atol=1e-4) & np.isclose(tub[:, 2], 33, atol=1e-4)]
		self.assertAlmostEqual(under[:, 0].max(), -66, places=3)   # the floor's underside, out to its edge and on to its forward end
		along_face = (tub[:, 2] < 30.3) & (tub[:, 0] > -69.5) & (tub[:, 0] < -66.5)
		self.assertFalse((along_face & (tub[:, 1] > 16.01)).any())   # no railing along the face
		# the railing in the railings' material, the floor and knee not
		railed = self.model.parts(materials=["rail"])["sponsons"].reshape(-1, 3)
		railed = railed[(railed[:, 0] > -70.1) & (railed[:, 0] < -65.9) & (railed[:, 2] > 29.4)]
		self.assertAlmostEqual(railed[:, 1].max(), 17.125, places=3)
		self.assertGreaterEqual(railed[:, 1].min(), 16.0 - 0.01 - 1e-4)   # its posts a centimetre into the floor
		knee = tub[np.isclose(tub[:, 1], 14.0, atol=1e-4)]
		self.assertAlmostEqual(knee[:, 2].min(), 30.0, places=3)   # its foot on the face
		# running on 0.5 into the face, its tail rising 0.1 from its foot there:
		# level with it, the tail's underside lay in whatever the foot stood on
		tail = tub[np.isclose(tub[:, 2], 29.5, atol=1e-4)]
		self.assertAlmostEqual(tail[:, 1].min(), 14.1, places=3)

	def test_gun_trains_and_elevates(self):
		# the gun's turning part and the part it lays each a node on its own
		# axis: trained 90 degrees to port of its rest (which faces port) its
		# muzzle points aft, elevated it rises, and the ship file has its place,
		# its rest and how far it travels either way
		mount = next(m for m in self.ship["mounts"] if m["name"] == "gun_port")
		self.assertEqual((mount["train"], mount["elevation"], mount["weapon"], mount["heading"], mount["laid"]), ("gun_port_train", "gun_port_elevation", "gun_25", 90, 10))
		self.assertEqual(mount["travel"], {"train": [-160, 160], "elevation": [-30, 30]})
		self.assertEqual(mount["pivot"], [-65, 14.45, -36.6])
		tip = lambda parts: parts["gun_port_elevation"].reshape(-1, 3)
		rest = tip(self.model.parts())
		self.assertLess(rest[:, 2].min(), -36.6 - 1.5)   # its barrel out to port
		np.testing.assert_allclose(rest[rest[:, 2].argmin()], mount["muzzles"][0], atol=0.12)
		trained = tip(self.posed(gun_port_train=90))
		self.assertLess(trained[:, 0].min(), -65 - 1.5)   # aft
		raised = tip(self.posed(gun_port_elevation=20))
		self.assertGreater(raised[raised[:, 2].argmin()][1], rest[rest[:, 2].argmin()][1] + 0.4)
		self.assertEqual(mount["clear"], [])   # its clear arcs only on a full build, or with --lines

	def test_gallery_stands_on_the_deck_edge(self):
		# the catwalks' floors 1.5 and 1 m out from the port edge, their knees'
		# feet on the ship's side, the rails a metre over them; where the two
		# meet, each floor square to the ship, neither over the other; and the
		# dome's platform on the narrower one's outer edge
		gallery = self.model.parts()["gallery"]
		for x, z in ((-40, -40.7), (-40, -41.3), (-20, -40.7)):
			self.assertEqual(covers_up(gallery, x + 0.013, z + 0.007, 17.5), 1, (x, z))
		self.assertEqual(covers_up(gallery, -20.013, -41.207, 17.5), 0)
		points = gallery.reshape(-1, 3)
		run = points[(points[:, 0] > -50.1) & (points[:, 0] < -30.1) & (points[:, 2] < -39)]
		self.assertAlmostEqual(run[:, 1].max(), 17.5 + 1.22 + 0.23, delta=0.01)   # its lamps' tops
		self.assertTrue(np.isclose(run[:, 1], 18.525, atol=1e-3).any())     # its top rail's
		floors = np.concatenate([gallery, self.model.parts()["sponsons"]])
		self.assertEqual(covers_up(floors, -20.013, -41.207, 17.5), 1)     # the platform's own
		self.assertEqual(covers_up(floors, -20.013, -40.807, 17.5), 1)

	def test_gallery_rafts_and_drums(self):
		# three racks of two canisters off the starboard edge, three drums on the port catwalk
		rafts = self.model.parts(materials=["raft"])["gallery"].reshape(-1, 3)
		np.testing.assert_allclose([rafts[:, 0].min(), rafts[:, 0].max()], [-59.77, -54.23], atol=1e-3)   # their joints' rims 0.02 past each end
		np.testing.assert_allclose([rafts[:, 1].min(), rafts[:, 1].max()], [17.4 - 0.39, 18.4 + 0.39], atol=0.01)   # 0.4 round, a flat side down
		self.assertGreater(rafts[:, 2].min(), 30.5)
		drums = self.model.parts(materials=["blue"])["gallery"].reshape(-1, 3)
		np.testing.assert_allclose([drums[:, 0].min(), drums[:, 0].max(), drums[:, 1].max()], [-44.24, -42.76, 18.35], atol=1e-3)

	def test_nets_hang_off_the_edge(self):
		# the fixed nets: off the port edge from its hinge 0.95 under the deck
		# out 1.5 and up 0.75, sagging between their frames, and round the
		# stern's corner; a cut-out material on both faces, its image mapped
		points = self.model.parts(materials=["net"])["nets"].reshape(-1, 3)
		side = points[points[:, 0] > 0]
		np.testing.assert_allclose([side[:, 2].min(), side[:, 1].max()], [-41.5, 18.8], atol=1e-3)
		self.assertAlmostEqual(side[:, 1].min(), 18.08, delta=0.12)
		corner = points[points[:, 0] < -90]
		np.testing.assert_allclose([corner[:, 0].min(), corner[:, 2].min(), corner[:, 1].max()], [-101.8, -41.8, 17.6], atol=1e-3)
		data = self.glb.read_bytes()
		size = int.from_bytes(data[12:16], "little")
		gltf = json.loads(data[20:20 + size])
		net = next(m for m in gltf["materials"] if m["name"] == "net")
		self.assertEqual(net.get("alphaMode"), "MASK")
		self.assertTrue(net.get("doubleSided"))
		self.assertIn("baseColorTexture", net["pbrMetallicRoughness"])
		# the cord rust-brown, as the photo has it: red over green over blue
		image = gltf["images"][gltf["textures"][net["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"]]
		view = gltf["bufferViews"][image["bufferView"]]
		start = 20 + size + 8 + view.get("byteOffset", 0)
		pixels = np.asarray(Image.open(io.BytesIO(data[start:start + view["byteLength"]])).convert("RGBA")).reshape(-1, 4)
		cord = pixels[pixels[:, 3] > 127][:, :3].astype(int).mean(0)
		self.assertGreater(cord[0], 1.4 * cord[1])
		self.assertGreater(cord[1], 1.4 * cord[2])
		mesh = gltf["meshes"][next(n["mesh"] for n in gltf["nodes"] if n["name"] == "nets")]
		self.assertIn("TEXCOORD_0", mesh["primitives"][0]["attributes"])

	def test_elevator_edge_rides_it(self):
		# the elevator's flaps, net frames and nets go down with its platform
		names = ("elevator_1", "elevator_1_edge", "elevator_1_net")
		rest, down = self.model.parts(), self.posed(elevator_1=5)
		for name in names:
			np.testing.assert_allclose((down[name] - rest[name]).reshape(-1, 3).mean(0), [0, -5, 0], atol=1e-3, err_msg=name)
		self.assertAlmostEqual(rest["elevator_1_net"].reshape(-1, 3)[:, 2].max(), 31.5, places=3)

	def test_dome_platform_meets_the_edge(self):
		# the platform carried in from 31 to inside the edge at 30, the dome on
		# it, and knees from its outer edge down to the deck's edge
		sponson = self.model.parts()["sponsons"].reshape(-1, 3)
		dome = sponson[(sponson[:, 0] > -48 - 1e-6) & (sponson[:, 0] < -44 + 1e-6) & (sponson[:, 2] > 28)]
		self.assertAlmostEqual(dome[:, 2].min(), 28.5, places=3)   # the knees' inboard run, 1.5 m into the hull
		self.assertTrue((np.isclose(dome[:, 2], 29.8, atol=1e-4) & np.isclose(dome[:, 1], 17.5, atol=1e-4)).any())
		self.assertAlmostEqual(dome[:, 1].max(), 19.8, places=2)   # the dome's top, 2.3 radii over the floor
		self.assertTrue((np.isclose(dome[:, 2], 30, atol=1e-4) & np.isclose(dome[:, 1], 16.4, atol=1e-4)).any())

	def test_net_frames_are_railings(self):
		# the elevator's nets hang in frames of the railings' material, which
		# the photo checks leave out with the nets: a bar of it at every corner
		# of a net's edge
		net = np.unique(self.model.parts()["elevator_1_net"].reshape(-1, 3).round(3), axis=0)
		frame = self.model.parts(materials=["rail"])["elevator_1_edge"].reshape(-1, 3)
		for z in (net[:, 2].min(), net[:, 2].max()):
			for q in net[np.abs(net[:, 2] - z) < 1e-3][[0, -1]]:
				self.assertLess(np.linalg.norm(frame - q, axis=1).min(), 0.12, q)

	def test_blisters_stand_out_from_the_hull_side(self):
		# the hull's side midships, 15 out at the waterline to 16 at y 6: each
		# blister's face at its own |z| at its corner (y 3) and at its top (4),
		# straight between, and a slope from the corner back into the side
		# (15.3 out) at 1.8
		blisters = self.model.parts()["hull_blisters"]
		def out(x, y, side):
			far = reach(blisters, [x, y, side * 40], [0, 0, -side])
			return None if far is None else 40 - far
		for x, side, lean in ((-35, 1, 0.2), (-15, -1, 0.0), (-19.99, -1, 0.0), (-10.01, -1, 0.0)):   # square to its ends to port
			self.assertAlmostEqual(out(x, 3.5, side), 16.5 + lean * 0.5, places=3, msg=x)
			self.assertAlmostEqual(out(x, 2.4, side), (16.5 + 15.3) / 2, places=3, msg=x)
		# to starboard drawing in at each end, to half of what it stands out of
		# the side at its corner (1.0) aft and a quarter forward, the slope
		# closing up to the corner
		for x, end in ((-39.99, 0.5), (-20.01, 0.25)):
			self.assertAlmostEqual(out(x, 3.5, 1), 15.6 + end, delta=0.02, msg=x)
			self.assertIsNone(out(x, 2.6, 1), x)
		for x, end in ((-39, 0.5), (-22, 0.25)):
			self.assertAlmostEqual(out(x, 3.5, 1), 15.6 + end + (1 - end) * 0.75, places=3, msg=x)
			# the slope's foot along a parabola: it meets the side (15.35 out) at 2.1 here
			self.assertAlmostEqual(out(x, 2.1, 1), 15.35, places=3, msg=x)
		# the rail's slot, open down to its sill
		self.assertIsNone(out(-31.5, 3.5, 1))
		self.assertAlmostEqual(out(-31.5, 3.3, 1), 16.56, places=3)
		# the notch, its slope gone under 2.5, its ceiling level in to the side
		self.assertIsNone(out(-27, 2.4, 1))
		self.assertAlmostEqual(out(-27, 2.6, 1), 16.1, places=3)
		for z in (15.5, 15.9):
			self.assertAlmostEqual(reach(blisters, [-27, 1, z], [0, 1, 0]), 1.5, places=3, msg=z)
		# the stretch that stands higher, and the rib down the face and the
		# slope, 0.1 out of each
		self.assertAlmostEqual(out(-17, 4.3, -1), 16.5, places=3)
		self.assertIsNone(out(-15, 4.3, -1))
		self.assertAlmostEqual(out(-18, 3.5, -1), 16.6, places=3)
		self.assertAlmostEqual(out(-18, 2.4, -1), 15.9 + 0.1 * math.sqrt(2), places=3)
		self.assertAlmostEqual(out(-18.15, 3.5, -1), 16.5, places=3)
		# each piece whole, wound outward and running on into the side
		points = blisters.reshape(-1, 3)
		self.assertAlmostEqual(np.abs(points[:, 2]).min(), 15.3 - 0.3, delta=0.15)
		self.assertGreater(np.einsum("ij,ij->i", blisters[:, 0], np.cross(blisters[:, 1], blisters[:, 2])).sum(), 0)

	def test_hull_whole(self):
		tris = self.model.parts()["hull"]
		points = tris.reshape(-1, 3)
		# sections at the deck's corners (the elevator's notch), off the grid
		for x in (0, 20):
			self.assertTrue(np.isclose(points[:, 0], x, atol=1e-4).any(), x)
		# the hull whole and wound one way: each edge crossed once each way,
		# but the deck underside's, which the deck closes, and the transom's
		# section above its floor, which the upper transom closes
		edges = {}
		for t in np.round(tris, 4):
			for a, b in ((0, 1), (1, 2), (2, 0)):
				key = (tuple(t[a]), tuple(t[b]))
				edges[key] = edges.get(key, 0) + 1
		self.assertEqual(set(edges.values()), {1})
		open_ = [e for e in edges if (e[1], e[0]) not in edges]
		self.assertTrue(open_ and all((e[0][1] == 18.4 and e[1][1] == 18.4) or (e[0][0] == -90 and e[1][0] == -90 and min(e[0][1], e[1][1]) >= 5 - 1e-4)   # from the knuckles (5 and 6) up
			for e in open_))

	def test_transom_face_round_its_recess(self):
		# the hull's own transom stops at the walkway's floor; above it the
		# upper transom's face 2 m aft closes the hull round its recess, which
		# runs in to its back wall
		hull = self.model.parts()["hull"]
		end = hull[np.all(np.abs(hull[:, :, 0] + 90) < 1e-4, axis=1)]
		self.assertGreater(len(end), 0)
		self.assertAlmostEqual(end[:, :, 1].max(), 7.0, places=4)
		parts = self.model.parts()
		shell = parts["transom"]

		def covers(tris, x, z, y):
			# whether a triangle in the plane at x covers (z, y)
			for t in tris[np.all(np.abs(tris[:, :, 0] - x) < 1e-4, axis=1)]:
				a, b, c = (np.array([v[2], v[1]]) for v in t)
				d = lambda p, q, r: (p[0] - r[0]) * (q[1] - r[1]) - (q[0] - r[0]) * (p[1] - r[1])
				s = [d(np.array([z, y]), a, b), d(np.array([z, y]), b, c), d(np.array([z, y]), c, a)]
				if min(s) >= -1e-9 or max(s) <= 1e-9:
					return True
			return False
		self.assertTrue(covers(hull, -90, 0, 6.5))       # the hull's own, from the knuckles up to the floor
		self.assertTrue(covers(shell, -92, 0, 13))       # the face above the opening
		self.assertTrue(covers(shell, -91.9, 0, 10.5))   # its plating's back over the opening, inside the bay
		self.assertTrue(covers(shell, -88, 4.5, 10.5))   # the bay's back wall past the opening's edges
		self.assertTrue(covers(shell, -92, -10, 8))      # and beside it
		self.assertFalse(covers(shell, -92, 0, 8.5))     # the recess open
		recess = self.model.parts(materials=["grey"])["transom"]
		self.assertTrue(covers(recess, -88, 0, 8.5))     # its back wall, in the ship's grey for the weathering to shade
		points = shell.reshape(-1, 3)
		self.assertAlmostEqual(points[:, 0].min(), -92, places=4)
		self.assertAlmostEqual(points[:, 0].max(), -88, places=4)
		self.assertAlmostEqual(points[:, 1].max(), 18.4, places=4)   # up to the deck's underside, where its section ends
		self.assertAlmostEqual(points[:, 2].min(), -40, places=4)    # out to the deck's edges
		self.assertAlmostEqual(points[:, 2].max(), 30, places=4)
		# the section's sides carried aft from the hull's transom to the face,
		# which to starboard has folded a metre forward by z 22 and to port
		# half a metre by -36
		for z, x in ((-40, -91.5), (30, -91)):
			wall = shell[np.all(np.abs(shell[:, :, 2] - z) < 1e-4, axis=1)].reshape(-1, 3)
			self.assertEqual((round(wall[:, 0].min(), 4), round(wall[:, 0].max(), 4)), (x, -90), z)
		# over the section's sides, up to 15.4 at the deck's edge to port
		for z, x in ((-38, -91.5), (-31, -91.75), (-20, -92), (11, -92), (17, -91.5), (25, -91)):
			self.assertAlmostEqual(-100 + reach(shell, [-100, 16.0, z], [1, 0, 0]), x, places=4, msg=z)
			self.assertLess(facing(shell, [-100, 16.0, z], [1, 0, 0])[0], -0.9)

	def test_transom_fittings(self):
		bar = self.model.parts(materials=["yellow"])["transom_fittings"].reshape(-1, 3)
		np.testing.assert_allclose([bar[:, 0].min(), bar[:, 0].max(), bar[:, 2].min(), bar[:, 2].max(), bar[:, 1].min(), bar[:, 1].max()],
			[-93.15, -92.85, 1.8, 2.2, 2.6, 18.4], atol=1e-4)
		# in two sections, nothing in its gap
		heights = set(np.round(bar[:, 1], 4))
		self.assertTrue({9.0, 12.0} <= heights, heights)
		self.assertFalse(((bar[:, 1] > 9.0 + 1e-4) & (bar[:, 1] < 12.0 - 1e-4)).any())
		glass = self.model.parts(materials=["glass"])["transom_fittings"].reshape(-1, 3)
		self.assertAlmostEqual(glass[:, 0].min(), -92.03, places=4)
		# the window's corners rounded at 0.2 m, its frame 0.1 m round it and
		# flatter, the glass standing proud of it
		corner = np.array([-8.0, 11.0])
		self.assertGreater(np.linalg.norm(glass[:, [2, 1]] - corner, axis=1).min(), 0.05)
		self.assertAlmostEqual(glass[:, 2].min(), -8.0, places=4)
		frame = self.model.parts(materials=["panel"])["transom_fittings"].reshape(-1, 3)
		np.testing.assert_allclose([frame[:, 2].min(), frame[:, 2].max(), frame[:, 1].min(), frame[:, 1].max()], [-8.1, -5.9, 10.9, 12.1], atol=1e-4)
		self.assertAlmostEqual(frame[:, 0].min(), -92.015, places=4)
		# the life ring: a flat ring between its radii round its centre, 0.1 m
		# out from the back wall
		ring = self.model.parts(materials=["red"])["transom_fittings"].reshape(-1, 3)
		radius = np.linalg.norm(ring[:, 1:] - [8.5, 2], axis=1)
		self.assertAlmostEqual(radius.min(), 0.25, places=3)
		self.assertAlmostEqual(radius.max(), 0.4, places=3)
		np.testing.assert_allclose([ring[:, 0].min(), ring[:, 0].max()], [-88.1, -88.0], atol=1e-4)
		# and named for the photo match at its centre, as its `mark` asks
		self.assertEqual(self.features["landmarks"]["transom_ring"], {"at": [-88, 8.5, 2], "node": "transom_fittings"})

	def test_net_panel_see_through(self):
		# a transom detail of kind `net`: its own node in the nets' cut-out
		# material, where its corners put it, none of it in the fittings, its
		# cord mapped square on its plane (2 m across and 1.5 up, 4 and 3
		# repeats of the 0.5 m image)
		panel = self.model.parts(materials=["net"])["net_panels"].reshape(-1, 3)
		np.testing.assert_allclose([panel[:, 0].min(), panel[:, 0].max(), panel[:, 1].min(), panel[:, 1].max(), panel[:, 2].min(), panel[:, 2].max()],
			[-89.5, -89.5, 7.0, 8.5, 0.5, 2.5], atol=1e-4)
		fittings = self.model.parts()["transom_fittings"].reshape(-1, 3)
		self.assertFalse((np.isclose(fittings[:, 0], -89.5, atol=1e-3) & (fittings[:, 2] > 0.5) & (fittings[:, 2] < 2.5) & (fittings[:, 1] > 7.1)).any())
		data = self.glb.read_bytes()
		size = int.from_bytes(data[12:16], "little")
		gltf = json.loads(data[20:20 + size])
		blob = data[20 + size + 8:]
		mesh = gltf["meshes"][next(n["mesh"] for n in gltf["nodes"] if n["name"] == "net_panels")]
		self.assertEqual([gltf["materials"][p["material"]]["name"] for p in mesh["primitives"]], ["net"])
		accessor = gltf["accessors"][mesh["primitives"][0]["attributes"]["TEXCOORD_0"]]
		view = gltf["bufferViews"][accessor["bufferView"]]
		uv = np.frombuffer(blob, np.float32, accessor["count"] * 2, view.get("byteOffset", 0) + accessor.get("byteOffset", 0)).reshape(-1, 2)
		np.testing.assert_allclose(sorted([round(float(np.ptp(uv[:, 0])), 3), round(float(np.ptp(uv[:, 1])), 3)]), [3.0, 4.0], atol=1e-3)

	def test_bent_railing(self):
		# a railing bent round a rounded corner: its posts evenly along the
		# whole of it (5.79 m at 1.5: five, 1.45 m apart), not one at each end
		# of the corner's short runs; its rails round the corner
		rail = self.model.parts(materials=["rail"])["transom_fittings"].reshape(-1, 3)
		bend = rail[(rail[:, 0] > -91.1) & (rail[:, 0] < -88.4) & (rail[:, 2] < 0.1) & (rail[:, 1] > 7.9) & (rail[:, 1] < 9.1)]
		feet = bend[np.isclose(bend[:, 1], 8.0 - 0.01, atol=1e-4)][:, [0, 2]]   # a centimetre into what they stand on
		posts = []
		for p in feet[np.lexsort((feet[:, 1], feet[:, 0]))]:
			if not any(math.dist(p, q) < 0.1 for q in posts):
				posts.append(p)
		posts = [np.mean(feet[np.linalg.norm(feet - p, axis=1) < 0.1], axis=0) for p in posts]
		self.assertEqual(len(posts), 5)
		gaps = [min(math.dist(p, q) for q in posts if q is not p) for p in posts]
		self.assertGreater(min(gaps), 1.0)
		# the top rail passes through the corner's middle, 0.5 from its centre
		top = bend[np.isclose(bend[:, 1], 9.0, atol=0.03)]
		middle = np.array([-90.5 - 0.5 * math.cos(math.radians(45)), -3.0 - 0.5 * math.sin(math.radians(45))])
		self.assertLess(np.linalg.norm(top[:, [0, 2]] - middle, axis=1).min(), 0.04)

	def test_mid_rail_inside_its_posts(self):
		# the bent railing's mid rail (its rails at 9.0 and 8.5 over its floor
		# at 8.0) 3.5 cm square, a clear 5 mm inside its 4.5 cm posts' faces
		# each side: at 4 cm, 2.5 mm, a run slanting across the ship laid one
		# of its faces in a post's
		rail = self.model.parts(materials=["rail"])["transom_fittings"].reshape(-1, 3)
		bend = rail[(rail[:, 0] > -91.1) & (rail[:, 0] < -88.4) & (rail[:, 2] < 0.1) & (rail[:, 1] > 7.9) & (rail[:, 1] < 9.1)]
		middle = bend[(bend[:, 1] > 8.4) & (bend[:, 1] < 8.6)]
		self.assertGreater(len(middle), 0)
		self.assertAlmostEqual(float(np.ptp(middle[:, 1])), 0.035, places=4)

	def test_ring_sweep(self):
		# a deck circle the deck's edge cuts: only its swept arc, from forward
		# round to starboard, lying on the sloping deck its facing gives, and
		# closed at either end
		triangles = self.model.parts(materials=["white"])["transom_fittings"]
		points = triangles.reshape(-1, 3)
		centre, normal = np.array([-93, 7.3, -3]), np.array([0.1, 1, 0]) / np.linalg.norm([0.1, 1, 0])
		offset = points - centre
		height = offset @ normal
		self.assertGreater(height.min(), -1e-4)
		self.assertLess(height.max(), 0.02 + 1e-4)
		across = offset - np.outer(height, normal)
		radius = np.linalg.norm(across, axis=1)
		self.assertAlmostEqual(radius.min(), 0.8, places=3)
		self.assertAlmostEqual(radius.max(), 1.0, places=3)
		angle = np.degrees(np.arctan2(across[:, 2], across[:, 0])).reshape(-1, 3)
		self.assertAlmostEqual(angle.min(), 0.0, places=2)
		self.assertAlmostEqual(angle.max(), 90.0, places=2)
		# twelve segments of four faces and an end face at either end
		self.assertEqual(len(triangles), (12 * 4 + 2) * 2)
		self.assertEqual(int((np.ptp(angle, axis=1) < 1e-3).sum()), 4)

	def test_sloped_sponson(self):
		# each corner at its own heights, and named for the photo match
		marks = self.features["landmarks"]
		self.assertEqual(marks["sponson_sloped_top_3"], {"at": [-60, 15.0, -37], "node": "sponsons"})
		self.assertEqual(marks["sponson_sloped_bottom_2"], {"at": [-70, 9.0, -37], "node": "sponsons"})
		self.assertEqual(marks["sponson_quarter_top_1"], {"at": [-90, 12.0, -12], "node": "sponsons"})
		sponson = self.model.parts()["sponsons"].reshape(-1, 3)
		sloped = sponson[(sponson[:, 0] >= -70 - 1e-6) & (sponson[:, 0] <= -60 + 1e-6) & (sponson[:, 2] <= -30 + 1e-6)]
		for x, z, y in ((-70, -37, 9.0), (-70, -30, 9.5), (-60, -37, 15.0), (-70, -37, 14.0)):
			self.assertTrue((np.linalg.norm(sloped - [x, y, z], axis=1) < 1e-4).any(), (x, y, z))
		self.assertAlmostEqual(sloped[:, 1].max(), 15.0, places=4)
		self.assertAlmostEqual(sloped[:, 1].min(), 9.0, places=4)

	def test_quarter_wall_stands_in_from_the_deck_edge(self):
		# along the quarter the port side rises from the wall's foot straight
		# up to the deck's underside, 4 m inside the deck's edge; outside it,
		# the gallery wall at the edge
		points = self.model.parts()["hull"].reshape(-1, 3)
		def ring(x):
			nearest = points[np.argmin(np.abs(points[:, 0] - x))][0]
			return points[np.abs(points[:, 0] - nearest) < 1e-4]
		inside = ring(-65)
		port = inside[inside[:, 2] < 0]
		self.assertAlmostEqual(port[:, 2].min(), -36, places=4)
		for y in (8.0, 18.4):
			self.assertTrue((np.linalg.norm(port[:, 1:] - [y, -36], axis=1) < 1e-3).any(), y)
		outside = ring(-40)
		self.assertAlmostEqual(outside[outside[:, 2] < 0][:, 2].min(), -40, places=4)

	def test_faces_stand_proud_and_face_out(self):
		# the opening on the hull's starboard side and the radar face on the
		# island's port side: each a thin plate a few
		# centimetres out from its face, in its material
		for name, axis, value, outward, paint in (("openings", 2, 16.2, 1, "dark"), ("island_faces", 2, 20, -1, "panel")):
			parts = self.model.parts(materials=[paint])
			self.assertIn(name, parts, paint)
			plate = parts[name].reshape(-1, 3)
			plate = plate[np.abs(plate[:, axis] - value) < 0.1]
			self.assertGreater(len(plate), 0, paint)
			self.assertAlmostEqual(plate[:, axis].min() if outward > 0 else plate[:, axis].max(), value, places=4)
			# 3 cm, or as far as its size needs (depth.py) up to 8 cm
			other = [a for a in range(3) if a != axis]
			thick = max(0.03, min(1.1 * depth.needed(min(np.ptp(plate[:, other[0]]), np.ptp(plate[:, other[1]]))), 0.08))
			self.assertAlmostEqual(plate[:, axis].max() if outward > 0 else plate[:, axis].min(), value + outward * thick, places=4)
		# a face of its own thickness
		cover = self.model.parts(materials=["panel"])["island_faces"].reshape(-1, 3)
		cover = cover[np.abs(cover[:, 0] + 5) < 0.2]
		self.assertAlmostEqual(np.ptp(cover[:, 0]), 0.1, places=4)

	def test_hull_depth_and_waterline(self):
		hull = self.ship["hull"]
		self.assertEqual(hull["draught"], 8)
		self.assertAlmostEqual(hull["waterline"]["stem"], 75, places=3)
		self.assertAlmostEqual(dict(map(tuple, hull["waterline"]["half"])).get(-60.0, 15), 15, places=3)
		amidships = [h for x, h in hull["waterline"]["half"] if -50 < x < 30]
		self.assertTrue(amidships and all(abs(h - 15) < 1e-6 for h in amidships))
		points = self.model.parts()["hull"].reshape(-1, 3)
		self.assertAlmostEqual(points[:, 1].min(), -8, places=3)
		self.assertLessEqual(points[:, 1].max(), 18.4 + 1e-4)   # nothing through the deck
		# nothing below the waterline ahead of the stem, nor aft of the transom
		self.assertLessEqual(points[points[:, 1] < -1e-6, 0].max(), 75 + 1e-3)
		self.assertGreaterEqual(points[:, 0].min(), -90 - 1e-3)
		transom = points[np.abs(points[:, 0] + 90) < 1e-3]
		self.assertAlmostEqual(transom[:, 1].min(), -2, places=3)

	def test_hull_symmetric_below_its_knuckles(self):
		points = self.model.parts()["hull"].reshape(-1, 3)
		below = points[points[:, 1] < 5 - 1e-6]
		port = np.unique(np.round(below[below[:, 2] < -1e-6] * [1, 1, -1], 4), axis=0)
		starboard = np.unique(np.round(below[below[:, 2] > 1e-6], 4), axis=0)
		self.assertTrue(np.array_equal(port, starboard))

	def test_well_cut_under_the_elevator(self):
		# under the platform the starboard side runs out along the flare from
		# the knuckle (5, 15 + 5/6) only as far as the well's wall at the
		# platform's inboard edge (z 20), standing on the flare there (the
		# flare rising to the gallery's foot, 16.4 at z 30) and up to the
		# deck's underside; nothing of the hull outboard of it. Between the
		# rails' slots a gap runs under the wall instead: the side up to its
		# lower edge (10.9), in behind it (0.2 inboard of the side), and out to
		# the wall's foot (11.2). In a rail's slot the wall stands 0.4 in
		hull = self.model.parts()["hull"]
		points = hull.reshape(-1, 3)
		kz = 15 + 5 / 6
		meet = lambda z: 5 + (16.4 - 5) * (z - kz) / (30 - kz)
		for x, line in ((10, ((5, kz), (10.9, kz), (10.9, kz - 0.2), (11.2, kz - 0.2), (11.2, 20), (18.4, 20))),
				(-0.995, ((5, kz), (meet(19.6), 19.6), (18.4, 19.6))), (0.005, ((5, kz), (11.2, 20)))):
			ring = points[np.abs(points[:, 0] - (section(points, x) if x == 10 else x)) < 1e-4]
			starboard = ring[ring[:, 2] > 0]
			for y, z in line:
				self.assertTrue((np.linalg.norm(starboard[:, 1:] - [y, z], axis=1) < 1e-3).any(), (x, y, z))
			self.assertAlmostEqual(starboard[:, 2].max(), max(z for _, z in line), places=4, msg=x)
		for x, y, z in ((10, 11.05, kz - 0.2), (10, 11.25, 20), (10, 10.8, kz), (-0.5, 12, 19.6), (21, 12, 19.6), (0.05, 12, 20)):
			self.assertAlmostEqual(reach(hull, [x, y, 25], [0, 0, -1]), 25 - z, places=3, msg=(x, y))

	def test_well_ends_square_at_its_rails(self):
		# the platform's ends square across the ship, so the well's are, half a
		# rail (0.5) past its rails: nothing of the hull outboard of the wall
		# between them, the flare out to the deck's edge a centimetre past either
		hull = self.model.parts()["hull"]
		inside = hull[(hull[:, :, 0] > -1.0 + 1e-3).all(axis=1) & (hull[:, :, 0] < 21.5 - 1e-3).all(axis=1)]
		self.assertGreater(len(inside), 0)
		self.assertLess(inside[:, :, 2].max(), 20 + 1e-4)
		points = hull.reshape(-1, 3)
		for x in (-1.01, 21.51):
			ring = points[np.abs(points[:, 0] - x) < 1e-4]
			self.assertGreater(len(ring), 0, x)   # a section there
			self.assertAlmostEqual(ring[:, 2].max(), 30, places=4, msg=x)

	def test_well_doorway_into_its_hangar(self):
		# the hangar door cut through the well's wall (z 20) 0.8 deep, its
		# corners rounded, and the hangar behind it a room 6 deep to its shut
		# door, a metre past the door's ends and half a metre over its head,
		# its floor 5 cm under the door's sill
		hull = self.model.parts()["hull"]
		self.assertAlmostEqual(reach(hull, [10, 14.5, 25], [0, 0, -1]), 25 - (20 - 0.8 - 6), places=3)
		self.assertAlmostEqual(reach(hull, [10, 14.5, 16], [0, -1, 0]), 2.55, places=3)   # the floor
		self.assertAlmostEqual(reach(hull, [10, 14.5, 19.5], [0, -1, 0]), 2.5, places=3)   # the sill
		self.assertAlmostEqual(reach(hull, [10, 14.5, 16], [-1, 0, 0]), 9, places=3)   # the hangar's aft end, past the door's
		# the wall stands in the door's rounded corner, and beside it
		self.assertAlmostEqual(reach(hull, [2.1, 12.1, 25], [0, 0, -1]), 5, places=3)
		self.assertAlmostEqual(reach(hull, [1.5, 14.5, 25], [0, 0, -1]), 5, places=3)
		self.assertFalse("openings" in self.model.parts() and (np.abs(self.model.parts()["openings"].reshape(-1, 3)[:, 2] - 20) < 0.1).any())

	def test_well_door_shut(self):
		# the door shut as the room's back (z 20 - 0.8 - 6), the hull's own
		# plating: the room's rectangle (x 1 to 19, y 11.95 to 17.5) cut square
		# 0.3 short of its aft end and 0.5 of its forward, in two equal leaves
		# 5 cm apart (the seam at x 9.9); through the seam and past the leaves'
		# ends the hangar's dark, a pocket a metre deep behind each; a white
		# fitting on the seam 1.5 over the sill (the node doors)
		hull = self.model.parts()["hull"]
		plating = self.model.parts(materials=["hull"])["hull"]
		dark = self.model.parts(materials=["dark"])["hull"]
		for x in (2.4, 6, 9.87, 9.93, 17.4):
			self.assertAlmostEqual(reach(hull, [x, 14.5, 25], [0, 0, -1]), 11.8, places=3, msg=x)
			self.assertAlmostEqual(reach(plating, [x, 14.5, 25], [0, 0, -1]), 11.8, places=3, msg=x)
		for found in (hull, dark):
			self.assertAlmostEqual(reach(found, [9.9, 14.5, 25], [0, 0, -1]), 12.8, places=3)
		# past the doorway's ends, from inside the room: the gaps, and the
		# leaves to their ends
		for x in (1.2, 18.7):
			for found in (hull, dark):
				self.assertAlmostEqual(reach(found, [x, 14.5, 15], [0, 0, -1]), 2.8, places=3, msg=x)
		for x in (1.4, 18.4):
			self.assertAlmostEqual(reach(plating, [x, 14.5, 15], [0, 0, -1]), 1.8, places=3, msg=x)
		# each pocket closed and dark, its faces turned in: seen past a leaf's
		# edge at a slant, the seam's walls at the leaves' edges; its floor and
		# ceiling the room's; a gap's ends the room's end and the leaf's
		for origin, direction, distance in (([9.9, 14.5, 13.19], [-1, 0, 0], 0.025), ([9.9, 14.5, 13.19], [1, 0, 0], 0.025),
				([9.9, 14.5, 12.5], [0, -1, 0], 2.55), ([9.9, 14.5, 12.5], [0, 1, 0], 3.0), ([9.9, 14.5, 13.19], [0, 0, -1], 0.99),
				([1.15, 14.5, 12.5], [-1, 0, 0], 0.15), ([1.15, 14.5, 12.5], [1, 0, 0], 0.15), ([18.7, 12.0, 12.5], [0, -1, 0], 0.05)):
			self.assertAlmostEqual(reach(dark, origin, direction), distance, places=3, msg=(origin, direction))
			self.assertLess(facing(dark, origin, direction) @ direction, -0.99, (origin, direction))
		slant = np.array([-1, 0, -1]) / np.sqrt(2)
		self.assertAlmostEqual(reach(dark, [9.9, 14.5, 13.21], slant), 0.025 * np.sqrt(2), places=3)
		# the leaves face the room, and nothing stands a little behind them
		# facing as they do, for a depth buffer to draw through them in
		# stripes from far off
		on = (np.abs(hull[:, :, 2] - 13.2) < 1e-4).all(axis=1)
		leaves = plating[(np.abs(plating[:, :, 2] - 13.2) < 1e-4).all(axis=1)]
		for x in (6, 14):
			self.assertLess(facing(leaves, [x, 14.5, 15], [0, 0, -1]) @ [0, 0, -1], -0.99, x)
		self.assertEqual(stacked(leaves, hull[~on], 2.0), 0.0)
		# the leaves fill the room's height to its corners, and stop at its edge
		for y in (11.97, 17.48):
			self.assertAlmostEqual(reach(leaves, [6, y, 15], [0, 0, -1]), 1.8, places=3, msg=y)
		for x, y in ((1.35, 12.0), (18.45, 17.45)):
			self.assertAlmostEqual(reach(leaves, [x, y, 15], [0, 0, -1]), 1.8, places=3, msg=(x, y))
		for x, y in ((6, 11.9), (6, 17.55)):
			self.assertIsNone(reach(leaves, [x, y, 15], [0, 0, -1]), (x, y))
		white = self.model.parts(materials=["white"])["doors"]
		self.assertAlmostEqual(reach(white, [9.9, 13.5, 25], [0, 0, -1]), 11.68, places=3)
		self.assertIsNone(reach(white, [9.9, 13.7, 25], [0, 0, -1]))
		marks = self.features["landmarks"]
		self.assertEqual(marks["door_1_fitting"], {"at": [9.9, 13.5, 13.32], "node": "doors"})
		self.assertEqual(marks["doorway_1_forward"], {"at": [18.0, 14.5, 20.0], "node": "hull"})

	def test_well_room(self):
		# behind the doorway's plating (0.8 here) a rectangular room, its walls
		# the hull's grey and its floor a paint of its own (the hangar deck), so
		# the space runs on behind the doorway's rounded corners; two beams
		# 0.25 wide and 0.5 deep under its ceiling (17.5) a third and two thirds
		# of the way through it (z 17.2 and 15.2), its whole length (x 1 to 19)
		hull, recess = self.model.parts(materials=["hull"])["hull"], self.model.parts(materials=["brown"])["hull"]
		self.assertAlmostEqual(reach(recess, [10, 14.5, 16], [0, -1, 0]), 2.55, places=3)   # the floor
		self.assertIsNone(reach(recess, [10, 14.5, 16], [0, 1, 0]))   # not the ceiling
		self.assertAlmostEqual(reach(hull, [10, 14.5, 16], [0, 1, 0]), 3, places=3)
		self.assertAlmostEqual(reach(hull, [10, 14.5, 16], [-1, 0, 0]), 9, places=3)
		# behind the doorway's rounded corner (radius 1, at x 2, y 12), the
		# room's square one: up from inside the corner's round to the plating's
		# back, and on behind it to the room's corner
		self.assertAlmostEqual(reach(hull, [1.2, 12.1, 18.5], [0, 1, 0]), 17.5 - 12.1, places=3)
		self.assertAlmostEqual(reach(hull, [2.05, 12.05, 19.1], [0, 0, 1]), 0.1, places=3)   # the plating's back over it
		self.assertAlmostEqual(reach(self.model.parts()["hull"], [2.05, 12.05, 19.1], [0, 0, -1]), 19.1 - 13.2, places=3)   # its door
		wells = self.model.parts(materials=["grey"])["wells"]
		for z in (17.2, 15.2):
			for x in (1.05, 10, 18.95):
				self.assertAlmostEqual(reach(wells, [x, 14, z], [0, 1, 0]), 3.0, places=3, msg=(x, z))
			self.assertIsNone(reach(wells, [0.95, 14, z], [0, 1, 0]), z)
		for z in (17.38, 17.02, 16.2):
			self.assertIsNone(reach(wells, [10, 14, z], [0, 1, 0]), z)

	def test_well_rails(self):
		# each rail two strips 0.2 wide and 0.2 apart in its slot in the wall
		# (0.4 deep, its back at 19.6), standing out to 20.3 at their foot (8)
		# and 20.8 at their top, just under the deck's underside (18.4), their
		# lowest half metre rusty; the slot's back open between and beside them
		wells, hull = self.model.parts()["wells"], self.model.parts()["hull"]
		grey, rust = (self.model.parts(materials=[m])["wells"] for m in ("grey", "rust"))
		out = lambda y: 20.3 + 0.5 * (y - 8) / (18.395 - 8)
		for rail in (-0.5, 21):
			for dx in (-0.29, -0.11, 0.11, 0.29):
				self.assertAlmostEqual(reach(grey, [rail + dx, 15, 25], [0, 0, -1]), 25 - out(15), places=3, msg=(rail, dx))
				self.assertAlmostEqual(reach(rust, [rail + dx, 8.4, 25], [0, 0, -1]), 25 - out(8.4), places=3, msg=(rail, dx))
				self.assertIsNone(reach(rust, [rail + dx, 8.6, 25], [0, 0, -1]), (rail, dx))
			for dx in (-0.4, 0.0, 0.4):
				self.assertIsNone(reach(wells, [rail + dx, 15, 25], [0, 0, -1]), (rail, dx))
				self.assertAlmostEqual(reach(hull, [rail + dx, 15, 25], [0, 0, -1]), 5.4, places=3, msg=(rail, dx))
			self.assertAlmostEqual(reach(wells, [rail - 0.2, 25, 20.2], [0, -1, 0]), 25 - 18.395, places=3)
			self.assertAlmostEqual(reach(wells, [rail - 0.2, 5, 20.2], [0, 1, 0]), 2.98, places=3)

	def test_well_sill(self):
		# under the doorway's sill (12): the wall's panel from 11.3 to 11.9
		# standing 6 cm out, x 2 to 18, and a lip over it standing 12, a metre
		# past it either end; a fender from x 5 to 11, its face leaning out
		# from 15 cm at 11.5 to 30 at its head, its forward end slanted back
		# 0.4, on two knees; and a comb's teeth 0.35 wide every 0.7 from x 12.2
		# to 17.1, 0.4 down from the sill, on the panel's face, standing 0.25
		# out from it at their top and 0.05 at their foot
		wells = self.model.parts()["wells"]
		for x, y, out in ((11.6, 11.4, 0.06), (1.2, 11.94, 0.12), (18.8, 11.94, 0.12), (8, 11.74, 0.225), (10.8, 11.52, 0.06), (10.5, 11.52, 0.15 + 0.15 * 0.02 / 0.48), (6, 11.45, 0.21), (10, 11.45, 0.21)):
			self.assertAlmostEqual(reach(wells, [x, y, 25], [0, 0, -1]), 5 - out, places=3, msg=(x, y))
		for x, y in ((1.9, 11.6), (11.6, 11.2), (0.9, 11.94)):
			self.assertIsNone(reach(wells, [x, y, 25], [0, 0, -1]), (x, y))
		for x in (12.2, 12.9, 17.1):
			self.assertAlmostEqual(reach(wells, [x, 11.79, 25], [0, 0, -1]), 5 - 0.06 - 0.15, places=3, msg=x)
		for x, y in ((12.55, 11.8), (11.8, 11.8), (17.5, 11.8), (12.9, 11.55)):
			self.assertAlmostEqual(reach(wells, [x, y, 25], [0, 0, -1]), 4.94, places=3, msg=(x, y))
		# their tops 2 cm under the sill, where the platform, lowered, comes to
		# rest at the sill's height over them (a few millimetres lower where they
		# are parted from a neighbour's face in the same plane, part())
		for x, z in ((8, 20.2), (12.2, 20.2), (1.2, 20.05)):
			self.assertAlmostEqual(reach(wells, [x, 12.5, z], [0, -1, 0]), 12.5 - 11.98, delta=0.01, msg=x)

	def test_well_rails_marked(self):
		# each rail's foot at the hangar deck, a landmark on the hull
		marks = self.features["landmarks"]
		self.assertEqual(marks["well_1_aft"], {"at": [-0.5, 10.5, 20.0], "node": "hull"})
		self.assertEqual(marks["well_1_forward"], {"at": [21.0, 10.5, 20.0], "node": "hull"})

	def test_bow_face_chocks(self):
		# each a cast rim on the face (the stem leaning 20 m forward in 19.5
		# up, its normal forward and down) from its inner radius out to its
		# outer, standing its thickness out at its crown, in its paint, and its
		# throat cut its depth into the bow, dark at the back: the bullnose
		# round, the chock's a slot across the face; the bullnose marked at
		# its centre on the face
		normal = np.array([19.5, -20, 0]) / np.hypot(19.5, 20)
		along = np.cross(normal, np.cross(normal, [0, 1, 0]))   # in the face, square to the level line
		along /= np.linalg.norm(along)
		hull, chocks = self.model.parts()["hull"], self.model.parts()["chocks"]
		dark = self.model.parts(materials=["dark"])["hull"].reshape(-1, 3)
		for y, z, outer, inner, thickness, depth, paint in ((14, 0, 0.8, (0.5, 0.5), 0.3, 1.2, "blue"), (14.5, 2, 0.6, (0.3, 0.12), 0.25, 0.8, "white")):
			centre = np.array([75 + y * 20 / 19.5, y, z])
			rim = self.model.parts(materials=[paint])["chocks"].reshape(-1, 3)
			rim = rim[np.linalg.norm(rim - centre, axis=1) < outer + 0.05] - centre
			self.assertGreater(len(rim), 0, paint)
			rise = rim @ normal
			self.assertAlmostEqual(rise.max(), thickness, places=2)
			self.assertAlmostEqual(np.linalg.norm(rim - np.outer(rise, normal), axis=1).max(), outer, places=3)
			if inner[0] == inner[1]:
				# inside its inner radius none of it in the face: it turns down a
				# centimetre into the throat at once (a flat ring there lay in
				# the face, which the plating overlaps wherever the throat was cut
				# inside the circle)
				within = np.linalg.norm(rim - np.outer(rise, normal), axis=1) < inner[0] - 1e-3
				self.assertTrue(within.any())
				self.assertLess(rise[within].max(), -0.0099)
			# its crown halfway out, across the face
			level = np.abs(rim @ along) < 0.02
			crown = rim[level][np.argmax(rise[level])]
			self.assertAlmostEqual(abs((crown @ np.cross(normal, along))), (outer + inner[0]) / 2, delta=0.06)
			# through the middle, past the rim, to the throat's dark back
			self.assertAlmostEqual(reach(hull, centre + normal * 2, -normal), 2 + depth, places=3)
			# its walls the plating's grey, weathered (the occlusion their shade)
			plating = self.model.parts(materials=["hull"])["hull"]
			self.assertAlmostEqual(reach(plating, centre - normal * depth / 2, np.cross(normal, along)), inner[0], delta=0.01)
			self.assertIsNone(reach(chocks, centre + normal * 2, -normal))
			back = dark[np.abs((dark - centre) @ normal + depth) < 1e-3] - centre
			np.testing.assert_allclose([np.abs(back @ np.cross(normal, along)).max(), np.abs(back @ along).max()], inner, atol=1e-3)
			# beside it the face, at the rim's outer edge (the fixture's face lies
			# 3 cm off its stem's curve at the chock's height)
			self.assertAlmostEqual(reach(hull, centre + normal * 2 + np.cross(normal, along) * (outer + 0.05), -normal), 2, delta=0.05)
		mark = self.features["landmarks"]["hull_face_bullnose"]
		self.assertEqual(mark["node"], "chocks")
		np.testing.assert_allclose(mark["at"], [75 + 14 * 20 / 19.5, 14, 0], atol=1e-3)

	def test_hatch_hinges_and_handle(self):
		# two hinges along the cover's outboard (port) edge at a fifth and
		# half its length, lying on the deck, and its handle near the far end
		# of its inboard edge, 0.05 up
		deck = LAYOUT["deck"]["height"]
		hatch = self.model.parts()["hatches"].reshape(-1, 3)
		near = lambda x, y, z, r: (np.linalg.norm(hatch - [x, y, z], axis=1) < r).any()
		for share in (0.2, 0.55):
			self.assertTrue(near(-30.5 + share, deck + 0.03, -20.0 - 0.32, 0.12), share)
		self.assertTrue(near(-30.5 + 0.85, deck + 0.05, -20.0 + 0.27, 0.1))
		self.assertFalse(near(-30.5 + 0.85, deck + 0.05, -20.0 - 0.27, 0.1))   # not on the outboard edge
		self.assertAlmostEqual(hatch[:, 1].min(), deck - 0.005, places=3)   # its feet sunk 5 mm
		self.assertLess(hatch[:, 1].max(), deck + 0.07)

	def test_sheave_triangle(self):
		# a red triangle on each drum's side facing its wire, inboard: on the
		# side's middle 2 mm out at mid-height, and only there (0.1 m along
		# the ship, the drum's own white)
		deck = LAYOUT["deck"]["height"]
		for name, (x, z), side in (("wire_1_sheave_port", (-62, -16.5), -1), ("wire_1_sheave_starboard", (-58, 12.5), 1)):
			red, drum = self.model.parts(materials=["red"])[name], self.model.parts()[name]
			start = np.array([x, deck + 0.1, z - side * 2.0])
			self.assertAlmostEqual(reach(red, start, [0, 0, side]), 2.0 - 0.502, delta=0.005, msg=name)
			self.assertIsNone(reach(red, start + [0.1, 0, 0], [0, 0, side]), name)
			self.assertIsNotNone(reach(drum, start + [0.1, 0, 0], [0, 0, side]), name)

	def test_bow_face_vent(self):
		# a hole 0.6 by 0.6 in the face, cut 0.3 into the bow to its dark back,
		# its walls the plating's grey, its corners rounded at 0.1 (beyond the
		# round, the face), and a grille 0.05 behind the face: a bar down its
		# middle and two across at a third and two thirds of its height
		normal = np.array([19.5, -20, 0]) / np.hypot(19.5, 20)
		along = np.cross(normal, np.cross(normal, [0, 1, 0]))
		along /= np.linalg.norm(along)
		across = np.cross(normal, along)
		centre = np.array([75 + 13.0 * 20 / 19.5, 13.0, 2.0])
		hull, vents = self.model.parts()["hull"], self.model.parts()["vents"]
		dark = self.model.parts(materials=["dark"])["hull"]
		plating = self.model.parts(materials=["hull"])["hull"]
		# between the bars, through to the back
		for a, b in ((0.15, 0.0), (-0.15, 0.2), (0.2, -0.2)):
			start = centre + normal * 2 + across * a + along * b
			self.assertAlmostEqual(reach(dark, start, -normal), 2.3, places=3, msg=(a, b))
			self.assertIsNone(reach(vents, start, -normal), (a, b))
		# on the middle bar and on each bar across (each bar's square section
		# turned by bar()'s own frame, so its front within a centimetre)
		for a, b in ((0.0, 0.2), (0.15, 0.1), (0.15, -0.1)):
			self.assertAlmostEqual(reach(vents, centre + normal * 2 + across * a + along * b, -normal), 2 + 0.05 - 0.015, delta=0.012, msg=(a, b))
		# its walls grey, 0.3 either side of its middle
		self.assertAlmostEqual(reach(plating, centre - normal * 0.15, across), 0.3, places=3)
		# a corner beyond the round: the face
		self.assertAlmostEqual(reach(hull, centre + normal * 2 + across * 0.29 + along * 0.29, -normal), 2, delta=0.05)

	def test_hull_sides_out_to_the_deck_edge(self):
		# aft of the elevator's well
		points = self.model.parts()["hull"].reshape(-1, 3)
		ring = points[np.abs(points[:, 0] - points[np.argmin(np.abs(points[:, 0] + 30))][0]) < 1e-4]
		def at(y, z):
			return (np.linalg.norm(ring[:, 1:] - [y, z], axis=1) < 1e-3).any()
		self.assertTrue(at(18.4, 30) and at(16.4, 30))      # starboard: the gallery wall 2 m deep at the deck's edge
		self.assertTrue(at(18.4, -40) and at(15.4, -40))    # port: 3 m
		self.assertTrue(at(6, -16) and at(5, 15 + 5 / 6))   # each side's knuckle on the hull
		self.assertFalse(at(6, 16))

	def test_draught_marks_beside_the_stem(self):
		# a plate each side, a metre aft of the stem at its height, standing
		# outside the hull and reading from outside: forward to the right on
		# starboard, aft to the right on port
		index = self.model.index["hull_lettering"]
		mesh = self.model.nodes[index]["mesh"]
		tris = self.model.meshes[mesh][0][0].reshape(-1, 3)
		uv = self.model.uvs[mesh][0].reshape(-1, 2)
		stem = 75 + 0.65 * 20 / 19.5
		self.assertTrue((np.abs(tris[:, 0] - (stem - 1.0)) < 0.15).all())
		self.assertAlmostEqual(tris[:, 1].min(), 0.5, places=3)
		self.assertAlmostEqual(tris[:, 1].max(), 0.8, places=3)
		# the hull's half-breadth at the plate, between the rings either side of it
		hull = self.model.parts()["hull"].reshape(-1, 3)
		rings = np.unique(np.round(hull[:, 0], 4))
		x = stem - 1.0
		breadth = []
		for ring in (rings[rings <= x].max(), rings[rings > x].min()):
			side = hull[(np.abs(hull[:, 0] - ring) < 1e-3) & (hull[:, 2] > 1e-6) & (hull[:, 1] < 5)]
			side = side[np.argsort(side[:, 1])]
			breadth.append((ring, np.interp(0.65, side[:, 1], side[:, 2])))
		(x0, b0), (x1, b1) = breadth
		here = b0 + (x - x0) / (x1 - x0) * (b1 - b0)
		for sign in (1, -1):
			side = tris[np.sign(tris[:, 2]) == sign]
			self.assertAlmostEqual(np.abs(side[:, 2]).mean(), here, delta=0.1)   # on the side, tangent at its middle
			u = uv[np.sign(tris[:, 2]) == sign][:, 0]
			order = np.argsort(side[:, 0])
			self.assertGreater(sign * (u[order][-1] - u[order][0]), 0)

	def test_bow_face_is_the_sections_flat_bottom(self):
		# ahead of the face's bottom edge each section's lowest points lie
		# across the face at its centreline height, out to its crease; below
		# it across the stem's front, out to its half-width there, a section at
		# each of the front's knots; below the front the stem keeps no breadth
		points = self.model.parts()["hull"].reshape(-1, 3)
		for x in (86, 87):   # below the band's foot (y 15.4), where the loft stops a stem or face; clear of the face the chocks' throats are cut in
			nearest = points[np.argmin(np.abs(points[:, 0] - x))][0]
			ring = points[np.abs(points[:, 0] - nearest) < 1e-4]
			height = (nearest - 75) * 19.5 / 20
			bottom = ring[np.abs(ring[:, 1] - height) < 1e-3]
			self.assertGreater(len(bottom), 1, x)
			self.assertAlmostEqual(np.abs(bottom[:, 2]).max(), 2 + (height - 10), places=3)
			self.assertGreaterEqual(ring[:, 1].min(), height - 1e-3)
		for height, width in ((5, 1.0), (7.5, 1.5)):
			x = 75 + height * 20 / 19.5
			ring = points[np.abs(points[:, 0] - x) < 1e-3] if height == 5 else None
			if ring is None:
				# between the knots: the section nearest, its bottom at the stem there
				nearest = points[np.argmin(np.abs(points[:, 0] - x))][0]
				ring, height = points[np.abs(points[:, 0] - nearest) < 1e-4], (nearest - 75) * 19.5 / 20
				width = 1.0 + (height - 5) / 5
			bottom = ring[np.abs(ring[:, 1] - height) < 1e-3]
			self.assertGreater(len(bottom), 1, height)
			self.assertAlmostEqual(np.abs(bottom[:, 2]).max(), width, places=3)
			self.assertGreaterEqual(ring[:, 1].min(), height - 1e-3)
		stem = points[(points[:, 1] > -7.5) & (points[:, 1] < -0.5) & (points[:, 0] >= 75 + points[:, 1] * 5 / 8 - 1e-3)]
		self.assertGreater(len(stem), 0)
		self.assertTrue((np.abs(stem[:, 2]) < 1e-3).all())   # on the forefoot below the front: no breadth

	def test_hull_faces_out_and_wears_boot_below(self):
		tris, normals = self.faces("hull")
		keel = (np.abs(tris[:, :, 1] + 8) < 1e-4).all(1)
		self.assertTrue(keel.any() and (normals[keel, 1] < -0.99).all())
		side = (tris[:, :, 2] > 13).all(1) & (tris[:, :, 1] > -5).all(1) & (tris[:, :, 1] < 0).all(1) & (np.abs(tris[:, :, 0]) < 20).all(1)
		self.assertTrue(side.any() and (normals[side, 2] > 0.9).all())
		# the anti-fouling up to its top, the boot-topping from there to the boot
		# top
		red = self.model.parts(materials=["antifouling"])["hull"].reshape(-1, 3)
		self.assertAlmostEqual(red[:, 1].max(), -3.0, places=3)
		self.assertAlmostEqual(red[:, 1].min(), -8, places=3)
		boot = self.model.parts(materials=["boot"])["hull"].reshape(-1, 3)
		self.assertLessEqual(boot[:, 1].max(), 1.0 + 1e-4)
		# nothing black below the band's edge anywhere, where the keel rises
		# through it toward the transom (from about x -87) and the stem rises
		# through it (from x 70) as well: the edge cut along it, level
		self.assertGreaterEqual(boot[:, 1].min(), -3.0 - 1e-4)
		edge = red[np.abs(red[:, 1] + 3.0) < 1e-4]
		self.assertLess(edge[:, 0].min(), -85)   # the edge carried aft to where the keel rises through it
		# the transom, from 2 m down (above the band's edge), black up to the boot top
		transom = self.faces("hull", materials=["boot"])[0]
		self.assertTrue((np.abs(transom[:, :, 0] + 90) < 1e-3).all(1).any())
		# grey above it, but for the bow's end cap: where the rising stem
		# crosses the boot top a section carries the band's edge round it
		grey = self.faces("hull", materials=["hull"])[0]
		self.assertGreaterEqual(grey[(np.abs(grey[:, :, 0] + 90) < 1e-3).all(1)][:, :, 1].min(), 1.0 - 1e-4)   # the transom above the boot top
		sides = grey[~((np.abs(grey[:, :, 0] + 90) < 1e-3).all(1) | (grey[:, :, 0] > 100 - 1e-3).all(1))].reshape(-1, 3)
		self.assertGreaterEqual(sides[:, 1].min(), 1.0 - 1e-4)


class SquareStepTest(unittest.TestCase):
	# the fixture with its port deck edge stepping out square at x -80, z -36
	# aft of it and -40 forward
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		outline = layout["deck"]["outline"]
		assert outline[0] == [-100, -40]
		layout["deck"]["outline"] = [[-100, -36], [-80, -36], [-80, -40]] + outline[1:]
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_hull_steps_square_under_the_edge(self):
		# the hull widens to the edge forward of the step in a face across
		# the ship at the step, not sloping back to the section before it:
		# no face reaching past the narrow edge lies aft of the step
		hull = self.model.parts()["hull"]
		wide = hull[(hull[:, :, 2] < -36.5).any(axis=1) & (hull[:, :, 0] < -60).all(axis=1)]
		self.assertGreater(len(wide), 0)
		self.assertGreater(wide[:, :, 0].min(), -80.0101)
		narrow = hull[(hull[:, :, 0] < -80.02).all(axis=1)]
		self.assertGreater(narrow[:, :, 2].min(), -36.0001)


class QuarterTest(unittest.TestCase):
	# the fixture with a port quarter from its wall's forward end at x -55 aft
	# to -89, a metre short of the transom: the wall run aft to the quarter
	# sponson's forward end at -80, and the deck notched over the sponson to
	# its inboard edge (z -12) aft of -80. Its sections: knuckle, (7, -20),
	# (8, -30) at -55, out to the wall's foot (8, -36); (7, -13), (7.5, -16) at
	# -89, the knee outboard of the sponson's inboard edge and below its
	# bottom (8)
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		outline = layout["deck"]["outline"]
		assert outline[0] == [-100, -40]
		layout["deck"]["outline"] = [[-100, -12], [-80, -12], [-80, -40]] + outline[1:]
		hull = layout["hull"]
		hull["walls"]["port"] = [{"wall": [[-80, -36], [-55, -36]], "foot": 8.0}]
		hull["quarters"] = {"port": [{"x": -55, "points": [[7, -20], [8, -30]]}, {"x": -89, "points": [[7, -13], [7.5, -16]]}]}
		# and the bow's flare (FlareTest's), so every section carries its points,
		# under the wall and along the quarter on the last point before the foot
		FlareTest.laid(layout)
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def ring(self, x):
		# the port side of the hull's section nearest x, and its x
		points = self.model.parts()["hull"].reshape(-1, 3)
		x = section(points, x)
		ring = np.unique(np.round(points[np.abs(points[:, 0] - x) < 1e-4], 4), axis=0)
		return x, ring[ring[:, 2] < 1e-6]

	def has(self, ring, y, z):
		return bool((np.linalg.norm(ring[:, 1:] - [y, z], axis=1) < 1e-3).any())

	def test_section_under_the_wall(self):
		# near -65, some 10/34 of the way aft: the knuckle (6, about -15: the
		# transom's 10 at -90 widening to 16 at -60), then the quarter's points
		# straight between its sections, the wall's foot and up the wall
		x, ring = self.ring(-65)
		t = (-55 - x) / 34
		for y, z in ((6, -(10 + 6 * (x + 90) / 30)), (7, -20 + 7 * t), (8 - 0.5 * t, -30 + 14 * t), (8, -36), (18.4, -36)):
			self.assertTrue(self.has(ring, y, z), (y, z))
		# and nothing else between the knuckle and the foot: no slope straight
		# from one to the other
		self.assertEqual(len(ring[(ring[:, 1] > 6 + 1e-3) & (ring[:, 1] < 8 - 1e-3)]), 2)

	def test_section_under_the_sponson(self):
		# near -85 the knee (about 7.56, -17.65) lies outboard of the
		# sponson's inboard edge; the section runs back in to the sponson's
		# bottom there and up to the notch's edge
		x, ring = self.ring(-85)
		self.assertLess(x, -80)
		t = (-55 - x) / 34
		half = 10 + 6 * (x + 90) / 30   # the transom's 10 at -90 widening to 16 at -60
		for y, z in ((6, -half), (7, -20 + 7 * t), (8 - 0.5 * t, -30 + 14 * t), (8, -12), (18.4, -12)):
			self.assertTrue(self.has(ring, y, z), (y, z))
		self.assertAlmostEqual(ring[:, 2].min(), -30 + 14 * t, places=3)

	def test_square_ends_fill_once(self):
		# the quarter's ends and the wall's at the sponson's forward end: the
		# hull from under the sponson out to the wall in one square step
		hull = self.model.parts()["hull"]
		for x0, x1 in ((-80.01, -80.0), (-89.01, -89.0), (-55.0, -54.99)):
			square_end(self, hull, x0, x1, -1, np.arange(4.1371, 17.2, 0.2311), -np.arange(10.0713, 40.0, 0.2917))

	def test_ends_square(self):
		hull = self.model.parts()["hull"]
		# forward: the flare out to the deck's edge (z -40) reaches no further
		# aft than a centimetre past the wall's end
		wide = hull[(hull[:, :, 2] < -36.5).any(axis=1)]
		self.assertGreater(len(wide), 0)
		self.assertGreater(wide[:, :, 0].min(), -55.0101)
		# aft: behind the quarter's end nothing stands out past the notch's
		# edge, and the step across the ship at its end reaches the knee
		behind = hull[(hull[:, :, 0] < -89.005).all(axis=1)]
		self.assertGreater(behind[:, :, 2].min(), -12.0001)
		step = hull[(hull[:, :, 0] >= -89.0101).all(axis=1) & (hull[:, :, 0] <= -89 + 1e-4).all(axis=1)]
		self.assertAlmostEqual(step[:, :, 2].min(), -16, places=3)

	def test_landmarks(self):
		marks = self.features["landmarks"]
		half = 10 + 6 / 30
		self.assertEqual(marks["hull_quarter_port_knee"], {"at": [-89, 7.5, -16], "node": "hull"})
		self.assertEqual(marks["hull_quarter_port_knuckle"]["node"], "hull")
		np.testing.assert_allclose(marks["hull_quarter_port_knuckle"]["at"], [-89, 6.0, -half], atol=1e-3)

	def test_hull_stays_closed(self):
		# every edge crossed once each way, but the deck underside's, which the
		# deck closes, and the transom's section above its floor, which the
		# upper transom closes
		edges = {}
		for t in np.round(self.model.parts()["hull"], 4):
			for a, b in ((0, 1), (1, 2), (2, 0)):
				key = (tuple(t[a]), tuple(t[b]))
				edges[key] = edges.get(key, 0) + 1
		self.assertEqual(set(edges.values()), {1})
		open_ = [e for e in edges if (e[1], e[0]) not in edges]
		self.assertTrue(open_ and all((e[0][1] == 18.4 and e[1][1] == 18.4) or (e[0][0] == -90 and e[1][0] == -90 and min(e[0][1], e[1][1]) >= 5 - 1e-4)
			for e in open_))


class QuarterKnuckleTest(unittest.TestCase):
	# a quarter whose section starts under its knuckle (the fixture's port
	# knuckle at 6, the section's first point at 5.5) folds the plating back
	# down over the side: the build refuses it
	def test_section_under_its_knuckle(self):
		layout = json.loads(json.dumps(LAYOUT))
		layout["hull"]["quarters"] = {"port": [{"x": -55, "points": [[5.5, -20], [8, -30]]}, {"x": -89, "points": [[7, -13], [7.5, -16]]}]}
		holder = type("holder", (), {})
		with self.assertRaises(RuntimeError) as refused:
			build(holder, layout)
		holder.folder.cleanup()
		self.assertIn("under the knuckle at 6.00", str(refused.exception))


class ProfileTest(unittest.TestCase):
	# the fixture with two measured profiles to starboard, apart: from x -35
	# to -25 the side stepping out of the flare to a ledge at 7 (z 20) and up
	# a face to 11, the hull sloping on from there to the gallery's foot at
	# the deck's edge (16.4, 30) as the flare does; from 30 to 40 a shorter
	# section (a ledge's edge), its last point repeated
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		layout["hull"]["profiles"] = {"starboard": [
			[{"x": -35, "points": [[6.8, 20], [7, 20], [11, 20]]}, {"x": -25, "points": [[6.8, 20], [7, 20], [11, 20]]}],
			[{"x": 30, "points": [[7, 22]]}, {"x": 40, "points": [[7, 22]]}]]}
		# an open deck cut 2 m into the first's face, its aft end raked; and
		# its mirror image to port, whose recess winds the other way
		layout["hull"]["profiles"]["port"] = [layout["hull"]["profiles"]["starboard"][0]]
		# and to port a box's face whose forward end leans aft toward its foot
		layout["hull"]["profiles"]["port"].append([{"x": 30, "points": [[7, 22], [8.5, 22.38]]}, {"x": 40, "points": [[7, 22], [8.5, 22.38]], "along": [-1.5, 0]}])
		# and to port two of the first's section 3 cm apart
		for a, b in ((5, 8), (8.03, 11)):
			layout["hull"]["profiles"]["port"].append([{"x": x, "points": [[6.8, 20], [7, 20], [11, 20]]} for x in (a, b)])
		layout["hull"]["decks"] = [{"name": "test", "side": side, "face": [[-35, 20], [-25, 20]],
			"outline": [[-33, 7.05], [-27, 7.05], [-28, 10.5], [-32, 10.5]], "depth": 2.0} for side in ("starboard", "port")]
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def ring(self, x):
		points = self.model.parts()["hull"].reshape(-1, 3)
		x = section(points, x)
		ring = np.unique(np.round(points[np.abs(points[:, 0] - x) < 1e-4], 4), axis=0)
		return x, ring[ring[:, 2] > 1e-6]

	def has(self, ring, y, z):
		return bool((np.linalg.norm(ring[:, 1:] - [y, z], axis=1) < 1e-3).any())

	def test_no_fin_between_two_profiles(self):
		# the plain flare stands 3.33 m outboard of the profiles' face at 9: none
		# of it in the 3 cm between the two to port
		tris = self.model.parts()["hull"]
		between = [reach(tris, (x, 9, -40), (0, 0, 1)) for x in (7.98, 8.015, 8.05)]
		for run in between:
			self.assertAlmostEqual(run, 20, delta=0.01)
		self.assertLess(reach(tris, (11.5, 9, -40), (0, 0, 1)), 18)

	def test_section_along_a_profile(self):
		# the knuckle, the profile's points, and up the gallery to the deck's
		# underside; nothing between the knuckle and the ledge but the step
		# (aft of the deck cut into it)
		x, ring = self.ring(-34)
		for y, z in ((5, 15 + 5 / 6), (6.8, 20), (7, 20), (11, 20), (16.4, 30), (18.4, 30)):
			self.assertTrue(self.has(ring, y, z), (y, z))
		mid = ring[(ring[:, 1] > 7 + 1e-3) & (ring[:, 1] < 11 - 1e-3)]
		self.assertEqual(len(mid), 0)

	def test_short_section_repeats_its_last_point(self):
		x, ring = self.ring(35)
		for y, z in ((7, 22), (16.4, 30), (18.4, 30)):
			self.assertTrue(self.has(ring, y, z), (y, z))

	def test_an_end_that_leans(self):
		# its foot's corner 1.5 m aft of its head's, a third as far back along
		# it half a metre, its after end upright; nothing of the face ahead of
		# the slanting edge
		points = self.model.parts()["hull"].reshape(-1, 3)
		near = lambda q: np.linalg.norm(points - q, axis=1).min()
		for q in ((38.5, 7, -22), (40, 8.5, -22.38), (30, 7, -22), (30, 8.5, -22.38)):
			self.assertLess(near(q), 1e-3, q)
		self.assertGreater(near((40, 7, -22)), 0.5)
		out = lambda x, y: 60 - reach(self.model.parts()["hull"], [x, y, -60], [0, 0, 1])
		self.assertAlmostEqual(out(38.4, 7.05), 22.0 + 0.05 * 0.38 / 1.5, places=3)
		self.assertLess(out(39.2, 7.3), 21.9)

	def test_profiles_end_square(self):
		# a centimetre past each end the flare again: nothing of the profile's
		# face (z 20 between y 7 and 11) aft of -35.01 or forward of -24.99
		hull = self.model.parts()["hull"]
		face = hull[(np.abs(hull[:, :, 2] - 20) < 1e-3).all(axis=1) & (hull[:, :, 1] > 6.99).all(axis=1) & (hull[:, :, 1] < 11.01).all(axis=1)]
		self.assertGreater(len(face), 0)
		self.assertGreater(face[:, :, 0].min(), -35.0101)
		self.assertLess(face[:, :, 0].max(), -24.9899)
		for x in (-35.01, -24.99):
			_, ring = self.ring(x)
			self.assertFalse(self.has(ring, 11, 20), x)

	def test_ends_crossing_the_flare(self):
		# the first profile's face (z 20) stands out of the flare below 8.35
		# and inside it above: at each end, on each side, the face across the
		# ship fills the region between the two sections once, folding
		# nowhere, its lobe out of the flare facing away from the profile and
		# its lobe inside it facing into it
		hull = self.model.parts()["hull"]
		# each side's knuckle and gallery foot (port's knuckle at (6, 16) and
		# foot at (15.4, 40))
		for side, (k, foot) in ((1, ((5, 15 + 5 / 6), (16.4, 30))), (-1, ((6, 16), (15.4, 40)))):
			flare = lambda y: np.interp(y, [k[0], foot[0]], [k[1], foot[1]])
			profile = lambda y: np.interp(y, [k[0], 6.8, 11, foot[0]], [k[1], 20, 20, foot[1]])
			for end, away in ((-35, -1), (-25, 1)):
				near = hull[(hull[:, :, 0].min(axis=1) < end + 0.02) & (hull[:, :, 0].max(axis=1) > end - 0.03)]
				e1, e2 = near[:, 1] - near[:, 0], near[:, 2] - near[:, 0]
				normal = np.cross(e1, e2)
				for y in np.arange(k[0] + 0.3, foot[0] - 0.2, 0.3):
					for z in np.arange(k[1] + 0.05, foot[1] - 0.1, 0.3):
						f, g = flare(y), profile(y)
						if min(abs(z - f), abs(z - g)) < 0.05:
							continue
						origin, direction = np.array([end - 0.03, y, side * z]), np.array([1.0, 0, 0])
						p = np.cross(direction, e2)
						d = np.einsum("ij,ij->i", e1, p)
						ok = np.abs(d) > 1e-12
						d = np.where(ok, d, 1)
						q = origin - near[:, 0]
						u = np.einsum("ij,ij->i", q, p) / d
						c = np.cross(q, e1)
						v = (c @ direction) / d
						t = np.einsum("ij,ij->i", e2, c) / d
						hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < 0.05)
						between = min(f, g) < z < max(f, g)
						where = (side, end, round(y, 2), round(z, 2))
						self.assertEqual(int(hit.sum()), int(between), where)
						if between:
							self.assertEqual(np.sign(normal[hit][0, 0]), away if z > f else -away, where)

	def test_deck_cut_into_the_face(self):
		# in to its back wall 2 m behind the face; down to its
		# floor and up to its ceiling; its aft end raked, the face standing
		# aft of it at the ceiling and the deck reaching under it at the floor
		hull = self.model.parts()["hull"]
		self.assertAlmostEqual(reach(hull, [-30, 9, 25], [0, 0, -1]), 7, places=3)
		# its back the plating's grey, weathered (the occlusion its shade)
		self.assertAlmostEqual(reach(self.model.parts(materials=["hull"])["hull"], [-30, 9, 25], [0, 0, -1]), 7, places=3)
		self.assertAlmostEqual(reach(hull, [-30, 10, 19], [0, -1, 0]), 10 - 7.05, places=3)
		self.assertAlmostEqual(reach(hull, [-30, 9, 19], [0, 1, 0]), 10.5 - 9, places=3)
		self.assertAlmostEqual(reach(hull, [-32.5, 10, 25], [0, 0, -1]), 5, places=3)
		self.assertAlmostEqual(reach(hull, [-31.8, 10, 25], [0, 0, -1]), 7, places=3)
		self.assertAlmostEqual(reach(hull, [-32.5, 7.5, 25], [0, 0, -1]), 7, places=3)
		self.assertAlmostEqual(reach(hull, [-30, 9, -25], [0, 0, 1]), 7, places=3)   # to port

	def test_flare_between_them(self):
		# between the first and the elevator's well the straight flare from the
		# knuckle to the gallery's foot
		x, ring = self.ring(-10)
		self.assertFalse(self.has(ring, 7, 20))
		self.assertTrue(self.has(ring, 16.4, 30))

	def test_hull_stays_closed(self):
		edges = {}
		for t in np.round(self.model.parts()["hull"], 4):
			for a, b in ((0, 1), (1, 2), (2, 0)):
				key = (tuple(t[a]), tuple(t[b]))
				edges[key] = edges.get(key, 0) + 1
		self.assertEqual(set(edges.values()), {1})


class MeasuredEndTest(unittest.TestCase):
	# WellTest's fixture with its forward end measured (well.ends): standing
	# nearly square, from x 22.4 at the platform's inboard edge (z 20) to 22.6
	# at the deck's edge (z 30), 0.9 m clear of the rail (21, half a metre
	# wide each side), where the platform's end would put it at 21.5 to 23.5
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		outline = layout["deck"]["outline"]
		notch = [[20, 30], [20, 20], [0, 20], [0, 30]]
		k = outline.index(notch[0])
		outline[k:k + 4] = [[22, 30], [20, 20], [0, 20], [-2, 30]]
		e = layout["elevators"][0]
		e["outline"] = [[0, 20], [20, 20], [22, 30], [-2, 30]]
		e["well"]["rails"] = [0.5, 21]
		e["well"]["ends"] = {"forward": [22.4, 22.6]}
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_end_stands_where_measured(self):
		# along the ship inside the well, under the deck, past the rail: the
		# forward wall on the measured line, at 22.42 by the side wall and
		# 22.58 near the deck's edge (on the platform's line, 21.7 and 23.3)
		hull = self.model.parts()["hull"]
		for z, x in ((21.0, 22.42), (29.0, 22.58)):
			self.assertAlmostEqual(reach(hull, [21.6, 17.5, z], [1, 0, 0]), x - 21.6, places=3)
		# the aft end, not measured, still the platform's line
		self.assertAlmostEqual(reach(hull, [5.0, 17.5, 29.0], [-1, 0, 0]), 5.0 - (-1.8), places=3)

	def test_hull_stays_closed(self):
		edges = {}
		for t in np.round(self.model.parts()["hull"], 4):
			for a, b in ((0, 1), (1, 2), (2, 0)):
				key = (tuple(t[a]), tuple(t[b]))
				edges[key] = edges.get(key, 0) + 1
		self.assertEqual(set(edges.values()), {1})


class HoldTest(unittest.TestCase):
	# the fixture with a starboard crease from x -85 to -62 (the hull
	# narrowing aft of -60 toward the transom), its bend at 14 standing at one
	# |z|, 24, aft of -65 and running out from there to 24.5: the plating
	# straight from each section's knuckle up to it
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		layout["hull"]["crease"] = {"starboard": {"height": 14, "out": [[-85, 24.0], [-65, 24.0], [-62, 24.5]]}}
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_bend_held_aft(self):
		points = np.round(self.model.parts()["hull"].reshape(-1, 3), 4)
		xs = sorted({x for x in points[:, 0] if -84.5 < x < -65.5})
		bends, knuckles = [], []
		for x in xs:
			ring = points[(np.abs(points[:, 0] - x) < 1e-4) & (points[:, 2] > 1e-3)]
			bend = ring[np.abs(ring[:, 1] - 14) < 1e-3]
			if len(bend):
				bends.append(bend[:, 2].max())
				knuckles.append(ring[ring[:, 1] < 13.9][:, 2].max())
		self.assertGreater(len(bends), 3)
		self.assertGreater(max(knuckles) - min(knuckles), 0.5)        # the hull narrows aft there
		np.testing.assert_allclose(bends, 24.0, atol=1e-3)              # and the bend holds its line
		x = section(points, -64)
		ring = points[(np.abs(points[:, 0] - x) < 1e-4) & (points[:, 2] > 1e-3)]
		self.assertAlmostEqual(ring[np.abs(ring[:, 1] - 14) < 1e-3][:, 2].max(), 24 + 0.5 * (x + 65) / 3, places=3)


class PinchTest(unittest.TestCase):
	# Two openings in flat faces that meet at a corner alone, the plate's other
	# two quarters folded away: the region's edge passes that corner twice

	SCRIPT = """
import sys, importlib.util
import bpy
spec = importlib.util.spec_from_file_location("build", sys.argv[sys.argv.index("--") + 1])
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
bpy.ops.wm.read_factory_settings(use_empty=True)
points = [(x, y, 0) for y in (0, 1, 2) for x in (0, 1, 2)]
points[2], points[6] = (2, 0, 1.5), (0, 2, 1.5)
mesh = bpy.data.meshes.new("plate")
mesh.from_pydata(points, [], [(0, 1, 4, 3), (1, 2, 4), (2, 5, 4), (4, 5, 8, 7), (3, 4, 6), (4, 7, 6)])
plate = bpy.data.objects.new("plate", mesh)
bpy.context.collection.objects.link(plate)
mesh.materials.append(build.material("grey"))
ring = lambda name, x, y: {"name": name, "outline": [(x + i * 0.2, 0, -y - j * 0.2) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))],
	"normal": [0, 1, 0], "depth": 0.1, "paint": "grey", "back": "dark", "margin": 0.5}
build.pierce(plate, [{"name": "both", "normal": [0, 1, 0], "rings": [ring("a", 0.5, 0.5), ring("b", 1.5, 1.5)]}])
flat = [f for f in mesh.polygons if f.normal.z > 0.99 and abs(f.center.z) < 1e-6]
print("FLAT", sum(f.area for f in flat), sum(f.area for f in flat if f.center.x < 1))
"""

	def test_region_meeting_at_a_corner(self):
		with tempfile.TemporaryDirectory() as folder:
			script = Path(folder) / "pinch.py"
			script.write_text(self.SCRIPT)
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script), "--", str(HERE / "build.py")],
				capture_output=True, text=True)
		found = re.search(r"^FLAT (\S+) (\S+)$", run.stdout, re.M)
		self.assertIsNotNone(found, run.stdout[-2000:] + run.stderr[-2000:])
		# each quarter a square metre less its own hole
		self.assertAlmostEqual(float(found[1]), 2 * 0.84, places=4)
		self.assertAlmostEqual(float(found[2]), 0.84, places=4)


class CreaseTest(unittest.TestCase):
	# WellTest's fixture with a crease in the starboard flare from x -24 to 30,
	# over the well: the plating rising from the knuckle (5, 15 5/6) at 1.0 to
	# 14 (z 24 5/6), the overhang on from there to the gallery's foot (16.4,
	# 30); and on that flare the side's openings and a box (hull.openings,
	# hull.boxes), each placed by its x and height
	KZ = 15 + 5 / 6

	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		outline = layout["deck"]["outline"]
		notch = [[20, 30], [20, 20], [0, 20], [0, 30]]
		k = outline.index(notch[0])
		outline[k:k + 4] = [[22, 30], [20, 20], [0, 20], [-2, 30]]
		e = layout["elevators"][0]
		e["outline"] = [[0, 20], [20, 20], [22, 30], [-2, 30]]
		e["well"]["rails"] = [0.5, 21]
		hull = layout["hull"]
		hull["crease"] = {"starboard": {"height": 14, "out": [[-24, 24 + 5 / 6], [30, 24 + 5 / 6]]}}
		hull["pod"] = {"foot": [[-0.6, 0.3], [-0.6, -0.4], [0.3, -0.4], [0.7, 0], [0.3, 0.3]], "face": [[-0.5, 0.2], [-0.5, -0.3], [0.2, -0.3], [0.3, 0], [0.2, 0.2]],
			"proud": 0.4, "slots": [[[-0.4, -0.2], [-0.25, -0.2], [-0.25, 0.15], [-0.4, 0.15]]], "depth": 0.3}
		hull["openings"] = [
			{"name": "vent", "kind": "vent", "at": [-15, 10], "size": [1.0, 0.5], "radius": 0.1, "depth": 0.4},
			{"name": "window", "kind": "window", "at": [-10, 10], "size": [0.8, 0.6], "radius": 0.1, "depth": 0.1, "frame": [0.07, 0.04], "sill": [0.12, 0.07]},
			{"name": "chock", "kind": "chock", "at": [-5, 9], "size": [0.6, 0.24], "round": True, "lip": [1.1, 0.8, 0.2], "depth": 1.0},
			{"name": "deck", "kind": "recess", "at": [-20, 8], "outline": [[-22, 7], [-18, 7], [-18, 9], [-22, 9]], "depth": 2.0,
				"rim": [0.15, 0.1], "railing": 1.0, "inset": 0.4, "ledge": [0.3, 0.08], "apron": {"drop": 0.6, "inset": 0.2, "gaps": [-20.5]}},
			{"name": "bitts", "kind": "pod", "at": [34, 3]},
			{"name": "bitts_port", "kind": "pod", "at": [34, 3], "side": "port"},
			{"name": "plate", "kind": "placard", "at": [-2.5, 11], "size": [0.6, 0.4], "paint": "red"},
			{"name": "box_window", "kind": "window", "node": "boxes", "at": [-12.7, 11], "size": [0.4, 0.6], "radius": 0.1, "depth": 0.1,
				"frame": [0.05, 0.03]},
			# a lettered plate on the box's face, drawn from the fixture's cell
			{"name": "box_sign", "kind": "placard", "node": "boxes", "at": [-13.5, 11.5], "size": [0.6, 0.4], "cell": "square"},
			# and one a metre and a half square on the other box, its marks
			# as large as its plate can hold
			{"name": "boxed_sign", "kind": "placard", "node": "boxes", "at": [26.25, 12.9], "size": [1.5, 1.5], "cell": "square", "mark": "boxed_sign"}]
		# a strap up the flare through the vent, told to go on past its top
		hull["straps"] = [{"side": "starboard", "x": -15, "heights": [6.0, 20.0], "width": 0.6, "proud": 0.03}]
		# the bow face's vent's bars bowed 4 cm out at their middles
		hull["face"]["vents"][0]["grille"]["bow"] = 0.04
		# a box whose face (20.5) crosses the flare at 9 2/3: proud below it,
		# the flare cut away level to it above
		hull["boxes"] = [{"name": "box", "x": [-14, -12], "face": 20.5, "ledge": [8.5, 8.8, 0.2], "top": 12},
			# another, under a bay (hull.notches) running up from it, high
			# on the flare as the island's: its face (24) crossing the flare
			# at 13 1/6
			{"name": "boxed", "x": [25, 27.5], "face": 24.0, "bottom": 12.0, "top": 13.8}]
		# a bay up through the crease and the overhang from 11, its back 2 m
		# in from the flare there (21 5/6): at 19 5/6; and the one over the
		# box, from 0.25 under the box's crossing, 12 11/12, more than 3 m
		# over the middle of the flare's faces (knuckle to bend), its back at
		# 21.75, inboard of their middles
		hull["notches"] = [{"name": "bay", "x": [-8.8, -6.2], "from": 11.0, "depth": 2.0},
			{"name": "void", "x": [25, 27.5], "box": "boxed", "depth": 2.0}]
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def flare(self, y):
		return self.KZ + (y - 5) if y <= 14 else 24 + 5 / 6 + (30 - 24 - 5 / 6) * (y - 14) / (16.4 - 14)

	def test_lettered_placard(self):
		# its plate in the lettering's paint, 5 mm proud of the box's face, its
		# corners on its cell's corners (u to the right, forward on this side)
		model = self.model
		mesh = model.nodes[model.index["side_lettering"]]["mesh"]
		tris = model.parts(materials=["lettering"])["side_lettering"]
		self.assertAlmostEqual(40 - reach(tris, [-13.5, 11.5, 40], [0, 0, -1]), 20.5 + 0.015, delta=0.002)
		uvs = model.uvs[mesh]
		self.assertTrue(any(len(u) for u in uvs))

	def test_large_placard_stands_off(self):
		# a lettered plate 1.5 m square stands its front off the box's face
		# (24) as far as its size needs (depth.py: 3.4 cm, and a tenth more),
		# not the small plates' 1.5 cm: its marks can fill all of it
		tris = self.model.parts(materials=["lettering"])["side_lettering"]
		self.assertAlmostEqual(40 - reach(tris, [26.25, 12.9, 40], [0, 0, -1]), 24.0 + 1.1 * depth.needed(1.5), delta=0.001)

	def test_placard_mark(self):
		# a placard that gives a `mark` is a landmark at its front's middle,
		# on the node it is drawn in
		mark = self.features["landmarks"]["boxed_sign"]
		self.assertEqual(mark["node"], "side_lettering")
		np.testing.assert_allclose(mark["at"], [26.25, 12.9, 24.0 + 1.1 * depth.needed(1.5)], atol=1e-3)

	def test_bowed_grille(self):
		# each bar across the bow face's vent 4 cm further out at its middle
		# than at the hole's sides
		normal = np.array([19.5, -20, 0]) / np.hypot(19.5, 20)
		along = np.cross(normal, np.cross(normal, [0, 1, 0]))
		along /= np.linalg.norm(along)
		across = np.cross(normal, along)
		centre = np.array([75 + 13.0 * 20 / 19.5, 13.0, 2.0])
		vents = self.model.parts()["vents"]
		middle = reach(vents, centre + normal * 2 + across * 0.15 + along * 0.1, -normal)
		side = reach(vents, centre + normal * 2 + across * 0.28 + along * 0.1, -normal)
		self.assertAlmostEqual(middle, 2 + 0.05 - 0.04 * 0.75 - 0.015, delta=0.01)
		self.assertGreater(side - middle, 0.02)

	def test_crease(self):
		# a section in the crease's stretch: the knuckle, the crease, the
		# gallery's foot; outside it the straight flare, no crease
		points = self.model.parts()["hull"].reshape(-1, 3)
		for x, creased in ((-20, True), (-30, False), (35, False)):
			x = section(points, x)
			ring = points[(np.abs(points[:, 0] - x) < 1e-4) & (points[:, 2] > 0)]
			has = lambda y, z: bool((np.linalg.norm(ring[:, 1:] - [y, z], axis=1) < 1e-3).any())
			self.assertEqual(has(14, 24 + 5 / 6), creased, x)
			self.assertTrue(has(16.4, 30), x)
			# outboard at 10 the straight flare's (5 to 16.4, 15 5/6 to 30)
			at10 = reach(self.model.parts()["hull"], [x, 10, 40], [0, 0, -1])
			straight = self.KZ + (30 - self.KZ) * 5 / 11.4
			if not creased:
				self.assertAlmostEqual(40 - at10, straight, delta=0.01, msg=x)

	def test_pod(self):
		# a pod 0.4 proud of the side (15.5 out at y 3) on each side of the
		# ship, pointed forward, its slot cut 0.3 into its face to a dark back,
		# its foot sunk into the side all round
		tris = np.concatenate([self.model.parts()[name] for name in ("hull", "frames")])
		dark = self.model.parts(materials=["dark"])["frames"]
		for side in (1, -1):
			for x, y, z in ((34.0, 3, 15.9), (33.675, 3, 15.6), (34.8, 3, 15.5), (33.3, 3, 15.5), (34.5, 3, 15.675), (34.5, 2.65, 15.5 - 0.35 / 6)):
				self.assertAlmostEqual(40 - reach(tris, [x, y, side * 40], [0, 0, -side]), z, delta=0.005, msg=(side, x, y))
			self.assertAlmostEqual(40 - reach(dark, [33.675, 3, side * 40], [0, 0, -side]), 15.6, delta=0.001)

	def test_well_stands_on_the_crease(self):
		# across the well's aft end its wall's foot on the creased flare
		points = self.model.parts()["hull"].reshape(-1, 3)
		checked = 0
		for x in np.unique(np.round(points[:, 0], 4)):
			if not -2.0 < x < 0.0:
				continue
			z = 30 + (20 - 30) * (x + 2.0) / 2
			ring = points[(np.abs(points[:, 0] - x) < 1e-4) & (points[:, 2] > 0)]
			if len(ring) < 10:
				continue   # a corner some cut left, not a section
			y = 5 + (z - self.KZ) if z <= 24 + 5 / 6 else 14 + (16.4 - 14) * (z - 24 - 5 / 6) / (30 - 24 - 5 / 6)
			self.assertTrue((np.linalg.norm(ring[:, 1:] - [y, z], axis=1) < 1e-3).any(), (x, y, z))
			checked += 1
		self.assertGreater(checked, 0)

	def test_vent(self):
		# a hole through the flare at its place, in to its dark back
		hull, dark = self.model.parts()["hull"], self.model.parts(materials=["dark"])["hull"]
		self.assertGreater(40 - reach(hull, [-15, 10, 40], [0, 0, -1]), 0)
		self.assertLess(reach(hull, [-15, 10, 40], [0, 0, -1]), 40 - self.flare(10) + 0.5)
		self.assertGreater(reach(hull, [-15, 10, 40], [0, 0, -1]), 40 - self.flare(10) + 0.2)
		n = np.array([0, -1, 1]) / np.sqrt(2)   # out of the flare (rising 1 in 1)
		self.assertAlmostEqual(reach(dark, np.array([-15, 10, self.flare(10)]) + n * 2, -n), 2.4, delta=0.01)
		# beside it, the flare
		self.assertAlmostEqual(reach(hull, [-15, 10.6, 40], [0, 0, -1]), 40 - self.flare(10.6), delta=0.01)

	def test_strap(self):
		# laid on the flare all the way up, 0.03 proud and as wide as it is
		# told, stopping where the flare does; open over the vent it crosses
		frames = self.model.parts()["frames"]
		n = np.array([0, -1, 1]) / np.sqrt(2)   # out of the flare (rising 1 in 1)
		on = lambda x, y: reach(frames, np.array([x, y, self.flare(y)]) + n * 2, -n)
		for x in (-15.25, -14.75):
			for y in (7.0, 8.5, 11.5, 12.5):
				self.assertAlmostEqual(on(x, y), 2 - 0.03, delta=0.005, msg=(x, y))
			for y in (9.9, 10.1):
				self.assertTrue(on(x, y) is None or on(x, y) > 2, (x, y))
		for x in (-15.35, -14.65):
			self.assertIsNone(on(x, 8.5), x)
		self.assertLess(frames[(np.abs(frames[:, :, 0] + 15) < 0.31).all(1)][:, :, 1].max(), 16.5)

	def test_window(self):
		# its glass 0.1 behind the face; its frame 0.04 proud round it
		glass = self.model.parts(materials=["glass"])["hull"]
		frames = self.model.parts()["frames"]
		n = np.array([0, -1, 1]) / np.sqrt(2)   # out of the flare (rising 1 in 1)
		face = np.array([-10, 10, self.flare(10)])
		self.assertAlmostEqual(reach(glass, face + n * 2, -n), 2.1, delta=0.01)
		rim = face + np.array([0.43, 0, 0])
		self.assertAlmostEqual(reach(frames, rim + n * 2, -n), 2 - 0.04, delta=0.01)
		self.assertIsNone(reach(frames, rim + np.array([0.15, 0, 0]) + n * 2, -n))

	def test_window_sill(self):
		# a ledge under its frame, 12 cm out of the plating, as long as the frame
		frames = self.model.parts()["frames"]
		n = np.array([0, -1, 1]) / math.sqrt(2)   # out of the flare there
		up = np.array([0, 1, 1]) / math.sqrt(2)
		foot = np.array([-10, 10, self.flare(10)]) - up * (0.3 + 0.035 + 0.01)
		for x, met in ((-10.45, True), (-9.55, True), (-10.6, False), (-9.4, False)):
			got = reach(frames, foot + [x + 10, 0, 0] + n, -n)
			(self.assertAlmostEqual(got, 1 - 0.12, delta=0.002, msg=x) if met else self.assertTrue(got is None or got > 0.95, x))

	def test_chock(self):
		# its cast lip in the chocks' paint round the throat
		lip = self.model.parts(materials=["chock"])["frames"]
		n = np.array([0, -1, 1]) / np.sqrt(2)
		face = np.array([-5, 9, self.flare(9)])
		self.assertIsNotNone(reach(lip, face + np.array([0.42, 0, 0]) + n * 2, -n))
		self.assertIsNone(reach(lip, face + n * 2, -n))   # its throat open

	def test_recess(self):
		# cut level into the flare: its floor flat at 7, its back 2 m in
		# along the ship's z, a railing across its floor 0.4 in from the face
		# and a ledge out from it, under it two plates parted at -20.5, their
		# feet 0.2 in from the sill at 0.6 below it, clear of the flare there
		hull, frames = self.model.parts()["hull"], self.model.parts()["frames"]
		self.assertAlmostEqual(reach(hull, [-20, 8.0, 40], [0, 0, -1]), 40 - (self.flare(8.0) - 2), delta=0.01)
		self.assertAlmostEqual(reach(hull, [-20, 8.0, self.flare(7) - 1], [0, -1, 0]), 1.0, delta=0.01)
		rail = np.array([-20, 8.0, self.flare(7) - 0.4])
		self.assertIsNotNone(reach(frames, rail + [0, 0, 0.5], [0, 0, -1]))
		self.assertAlmostEqual(reach(frames, [-20, 6.5, self.flare(7) + 0.2], [0, 1, 0]), 7 - 0.08 - 6.5, delta=0.01)
		for x in (-21.5, -19):
			self.assertAlmostEqual(40 - reach(frames, [x, 6.41, 40], [0, 0, -1]), self.flare(7) - 0.2, delta=0.02, msg=x)
		self.assertIsNone(reach(frames, [-20.5, 6.6, 40], [0, 0, -1]))

	def test_placard(self):
		# 5 mm proud of the plating and 1 cm thick, along the flare's normal
		# (45 degrees to the ray)
		red = self.model.parts(materials=["red"])["frames"]
		self.assertAlmostEqual(40 - reach(red, [-2.5, 11, 40], [0, 0, -1]), self.flare(11) + 0.015 * np.sqrt(2), delta=0.002)
		self.assertIsNone(reach(red, [-2.5 + 0.35, 11, 40], [0, 0, -1]))   # 0.6 long

	def test_box(self):
		# its face upright at 20.5 from its shelf to 12, proud of the flare
		# below 9 2/3 and standing in a level cut above it (the flare gone
		# there), its shelf 0.2 proud under it
		boxes, hull = self.model.parts()["boxes"], self.model.parts()["hull"]
		for y in (9.2, 11.5):
			self.assertAlmostEqual(40 - reach(boxes, [-13, y, 40], [0, 0, -1]), 20.5, delta=0.01, msg=y)
		hit = reach(hull, [-13, 11.5, 40], [0, 0, -1])
		self.assertTrue(hit is None or 40 - hit < 20.49, hit)   # the cut open behind
		self.assertAlmostEqual(40 - reach(boxes, [-13, 8.6, 40], [0, 0, -1]), 20.7, delta=0.01)
		# the cut's ceiling at 12 over the face
		self.assertAlmostEqual(reach(hull, [-13, 11.5, 21.0], [0, 1, 0]), 0.5, delta=0.01)
		# a window in its face, its glass 0.1 in
		glass = self.model.parts(materials=["glass"])["boxes"]
		self.assertAlmostEqual(40 - reach(glass, [-12.7, 11, 40], [0, 0, -1]), 20.4, delta=0.01)

	def test_notch(self):
		# the plating gone from 11 up through the crease (14) and the overhang
		# to the deck edge's foot (16.4): a floor at 11, a ceiling at 16.4,
		# ends square at -8.8 and -6.2 and a dark back at 19 5/6
		hull, dark = self.model.parts()["hull"], self.model.parts(materials=["dark"])["hull"]
		back = self.flare(11) - 2
		for y in (12, 15):
			self.assertAlmostEqual(40 - reach(hull, [-7.5, y, 40], [0, 0, -1]), back, delta=0.01, msg=y)
			self.assertAlmostEqual(40 - reach(dark, [-7.5, y, 40], [0, 0, -1]), back, delta=0.01, msg=y)
		self.assertAlmostEqual(reach(hull, [-7.5, 13, 20.5], [0, -1, 0]), 2.0, delta=0.01)
		self.assertAlmostEqual(reach(hull, [-7.5, 12, 22], [0, 1, 0]), 4.4, delta=0.01)
		for d in (-1, 1):
			self.assertAlmostEqual(reach(hull, [-7.5, 12, 21], [d, 0, 0]), 1.3, delta=0.01, msg=d)
		# each facing into the bay: the back outboard, the floor up, the
		# ceiling down, each end towards the other
		for direction in ([0, 0, -1], [0, -1, 0], [0, 1, 0], [-1, 0, 0], [1, 0, 0]):
			normal = facing(hull, [-7.5, 13, 21], direction)
			self.assertGreater(normal @ -np.array(direction, float), 0.99, direction)
		# under its floor and beside it the plating as it was
		for x, y in ((-7.5, 10.5), (-9.2, 12), (-5.8, 15)):
			self.assertAlmostEqual(40 - reach(hull, [x, y, 40], [0, 0, -1]), self.flare(y), delta=0.01, msg=(x, y))
		# closed: every edge round it shared by two triangles
		count = {}
		for t in np.round(hull, 4):
			for a, b in ((0, 1), (1, 2), (2, 0)):
				edge = tuple(sorted((tuple(t[a]), tuple(t[b]))))
				count[edge] = count.get(edge, 0) + 1
		inside = lambda p: -8.8 - 1e-3 <= p[0] <= -6.2 + 1e-3 and 11 - 1e-3 <= p[1] <= 16.4 + 1e-3 and p[2] > 15
		open_ = [e for e, k in count.items() if k == 1 and all(inside(p) for p in e)]
		self.assertGreater(len(count), 10)
		self.assertEqual(open_, [])

	def test_box_under_a_bay(self):
		# its face upright at 24, nothing of the hull outboard of it above
		# the crossing (13 1/6); its top the bay's floor, the box built back
		# to the bay's back (21.75); over it the bay up to the deck edge's foot
		boxes, hull, dark = self.model.parts()["boxes"], self.model.parts()["hull"], self.model.parts(materials=["dark"])["hull"]
		self.assertAlmostEqual(40 - reach(boxes, [26, 12.5, 40], [0, 0, -1]), 24.0, delta=0.01)
		hit = reach(hull, [26, 13.25, 40], [0, 0, -1])
		self.assertTrue(hit is None or 40 - hit < 23.99, hit)
		self.assertAlmostEqual(reach(boxes, [26, 15, 21.9], [0, -1, 0]), 1.2, delta=0.01)
		for y in (13.9, 15):
			self.assertAlmostEqual(40 - reach(dark, [26, y, 40], [0, 0, -1]), 21.75, delta=0.01, msg=y)
		self.assertAlmostEqual(reach(hull, [26, 15, 26], [0, 1, 0]), 1.4, delta=0.01)


class PlatingTest(unittest.TestCase):
	# the fixture with a profile of straight plating from each side's knuckle
	# (a point given as null) to the gallery's foot (a height given as "foot"),
	# as the Ford's overhang: to starboard from x -10 to 45, past the
	# elevator's well; to port from -80 to -50, past the wall that stands from
	# -75 to -55 on a foot 8 up. And a recess to starboard with an upright back
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		plating = lambda start, stop, out: [{"x": x, "points": [None, ["foot", out]]} for x in (start, stop)]
		layout["hull"]["profiles"] = {"starboard": [plating(-10, 45, 30)], "port": [plating(-80, -50, 40)]}
		del layout["elevators"][0]["well"]["gap"]   # the plating comes up to the well's wall, no gap under it
		layout["hull"]["openings"] = [{"name": "bay", "kind": "recess", "at": [36, 9], "outline": [[34, 8], [38, 8], [38, 10], [34, 10]], "depth": 4.0, "wall": 17.0},
			{"name": "stepped", "kind": "recess", "at": [28, 9], "outline": [[25, 8, 0], [31, 8, 0], [31, 12, 0.5], [27, 12, 0.3], [26.8, 10, 0.3], [25, 10, 0.3]], "depth": 4.0, "wall": 17.0, "rim": [0.08, 0.04]}]
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def out(self, x, y, side):
		return 60 - reach(self.model.parts()["hull"], [x, y, side * 60], [0, 0, -side])

	def ring(self, x, side):
		# the section nearest x: its x, its points on a side, and the |z| of its knuckle (5 up to starboard, 6 to port)
		points = self.model.parts()["hull"].reshape(-1, 3)
		x = section(points, x)
		ring = points[(np.abs(points[:, 0] - x) < 1e-4) & (points[:, 2] * side > 0)]
		return x, ring, np.abs(ring[np.abs(ring[:, 1] - (5 if side > 0 else 6)) < 1e-3][:, 2]).max()

	def test_runs_straight_from_the_knuckle_to_the_foot(self):
		# from the knuckle, 5 up, to (16.4, 30) at every height between, clear
		# of the two openings
		for x in (-8, 32.5, 43):
			x, _, knuckle = self.ring(x, 1)
			for y in (5.5, 9, 13, 16):
				self.assertAlmostEqual(self.out(x, y, 1), knuckle + (30 - knuckle) * (y - 5) / 11.4, delta=0.005, msg=(x, y))

	def test_stops_at_the_wells_wall(self):
		# by the elevator as far as the well's wall (z 20), 8.35 up, the wall
		# standing on it to the deck's underside
		crossing = 5 + (20 - 15 - 5 / 6) / (30 - 15 - 5 / 6) * 11.4
		self.assertAlmostEqual(self.out(10, crossing - 0.5, 1), 20 - 0.5 * (30 - 15 - 5 / 6) / 11.4, delta=0.005)
		ring = self.ring(10, 1)[1]
		for y in (crossing, 18.4):
			self.assertTrue((np.linalg.norm(ring[:, 1:] - [y, 20], axis=1) < 1e-3).any(), y)
		self.assertLess(ring[:, 2].max(), 20.001)

	def test_stops_at_a_walls_foot(self):
		# to port up to the wall's foot, level from there out to the wall
		# (z -36) and up it
		x, ring, knuckle = self.ring(-65, -1)
		slope = (40 - knuckle) / 9.4
		self.assertAlmostEqual(self.out(x, 7.5, -1), knuckle + 1.5 * slope, delta=0.005)
		self.assertAlmostEqual(self.out(x, 9, -1), 36, places=3)
		x, _, past = self.ring(-52, -1)   # past its end the plating again
		self.assertAlmostEqual(self.out(x, 9, -1), past + 3 * (40 - past) / 9.4, delta=0.005)
		for z in (-knuckle - 2 * slope, -36):
			self.assertTrue((np.linalg.norm(ring[:, 1:] - [8, z], axis=1) < 1e-3).any(), z)

	def test_a_mouth_with_a_step(self):
		# open under its step and beside it, the plating standing in the
		# corner over the step, and in its rounded corner
		for x, y in ((25.5, 9), (28, 11), (28, 8.5), (30.5, 11.5)):
			self.assertAlmostEqual(self.out(x, y, 1), 17.0, places=3, msg=(x, y))
		for x, y in ((25.5, 11), (30.93, 11.93)):
			self.assertGreater(self.out(x, y, 1), 20, (x, y))
		# every wall facing into it, the ceiling under the step too (turned
		# toward the outline's middle, which lies over it, it faced up)
		tris = self.model.parts()["hull"]
		lie = lambda axis, value, low, high: tris[(np.abs(tris[:, :, axis] - value) < 1e-3).all(1) & (tris >= np.array(low) - 1e-3).all((1, 2)) & (tris <= np.array(high) + 1e-3).all((1, 2))]
		for axis, value, low, high, way in ((1, 10, (25, 9, 17), (26.8, 11, 25), -1), (1, 8, (25, 7, 17), (31, 9, 25), 1),
				(1, 12, (27, 11, 17), (31, 13, 25), -1), (0, 31, (30, 8, 17), (32, 12, 25), -1), (0, 25, (24, 8, 17), (26, 10, 25), 1)):
			walls = lie(axis, value, low, high)
			self.assertGreater(len(walls), 0, (axis, value))
			self.assertTrue((np.cross(walls[:, 1] - walls[:, 0], walls[:, 2] - walls[:, 0])[:, axis] * way > 0).all(), (axis, value))

	def test_recess_with_an_upright_back(self):
		# its back at 17 at every height, its floor level
		for y in (8.2, 9, 9.8):
			self.assertAlmostEqual(self.out(36, y, 1), 17.0, places=3, msg=y)
		tris = self.model.parts()["hull"]
		for z in (17.5, 19):
			self.assertAlmostEqual(reach(tris, [36, 9, z], [0, -1, 0]), 1.0, places=3, msg=z)


class WellTest(unittest.TestCase):
	# the fixture with its elevator's ends slanting out 2 m to the deck's edge,
	# as the Ford's do, the deck notched round it: the well's plan from its aft
	# end (-2.0, 30) along the wall (0.0, 20) to (21.5, 20), to its forward end
	# (23.5, 30), half a rail (0.5) past its rails (0.5 and 21)
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		outline = layout["deck"]["outline"]
		notch = [[20, 30], [20, 20], [0, 20], [0, 30]]
		k = outline.index(notch[0])
		assert outline[k:k + 4] == notch
		outline[k:k + 4] = [[22, 30], [20, 20], [0, 20], [-2, 30]]
		e = layout["elevators"][0]
		e["outline"] = [[0, 20], [20, 20], [22, 30], [-2, 30]]
		e["well"]["rails"] = [0.5, 21]
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_ends_slant_with_the_platform(self):
		# at each section across an end the wall stands where the end's line
		# crosses it, on the flare there, and nothing stands outboard of it
		points = self.model.parts()["hull"].reshape(-1, 3)
		rings = np.unique(np.round(points[:, 0], 4))
		kz = 15 + 5 / 6
		checked = {"aft": 0, "forward": 0}
		for x in rings:
			if -2.0 < x < 0.0:
				z, end = 30 + (20 - 30) * (x + 2.0) / 2, "aft"
			elif 21.5 < x < 23.5:
				z, end = 20 + (30 - 20) * (x - 21.5) / 2, "forward"
			else:
				continue
			ring = points[(np.abs(points[:, 0] - x) < 1e-4) & (points[:, 2] > 0)]
			if len(ring) < 10:
				continue   # a corner some cut left, not a section
			meet = 5 + (16.4 - 5) * (z - kz) / (30 - kz)
			for y in (meet, 18.4):
				self.assertTrue((np.linalg.norm(ring[:, 1:] - [y, z], axis=1) < 1e-3).any(), (x, y, z))
			self.assertAlmostEqual(ring[:, 2].max(), z, places=3)   # x read to 4 places
			checked[end] += 1
		self.assertTrue(all(checked.values()), checked)   # a section across each end

	def test_flare_whole_past_the_ends(self):
		# from each end's outboard corner on, the flare out to the deck's edge
		points = self.model.parts()["hull"].reshape(-1, 3)
		for x in (-2.0, 23.5):
			ring = points[(np.abs(points[:, 0] - x) < 1e-4) & (points[:, 2] > 0)]
			self.assertGreater(len(ring), 0, x)
			self.assertAlmostEqual(ring[:, 2].max(), 30, places=4, msg=x)

	def test_hull_stays_closed(self):
		# every edge crossed once each way, but the deck underside's, which the
		# deck closes, and the transom's section above its floor
		edges = {}
		for t in np.round(self.model.parts()["hull"], 4):
			for a, b in ((0, 1), (1, 2), (2, 0)):
				key = (tuple(t[a]), tuple(t[b]))
				edges[key] = edges.get(key, 0) + 1
		self.assertEqual(set(edges.values()), {1})
		open_ = [e for e in edges if (e[1], e[0]) not in edges]
		self.assertTrue(open_ and all((e[0][1] == 18.4 and e[1][1] == 18.4) or (e[0][0] == -90 and e[1][0] == -90) for e in open_))


class TransomTest(unittest.TestCase):
	# the fixture with a quarter either side from the transom itself: to
	# starboard a sloping side carried on aft with the upper transom, to port
	# (transom.square) one that ends square, closed facing aft; and its
	# round-down 30 m long, so the hull's side comes up to the deck's edge
	# under it
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		layout.pop("weathering")
		layout["sponsons"] = []   # none standing over the ledge, which comes back in at its own height
		outline = layout["deck"]["outline"]
		assert outline[0] == [-100, -40]
		layout["deck"]["outline"] = [[-100, -12], [-76, -12], [-76, -40]] + outline[1:]   # the port deck edge over the ledge's inboard end
		layout["transom"]["square"] = "port"
		layout["hull"]["quarters"] = {"starboard": [{"x": -90, "points": [[5, 11], [10, 15]]}, {"x": -70, "points": [[5, 14.5], [10, 18]]}],
			"port": [{"x": -90, "points": [[6.5, -12], [10, -20]]}, {"x": -77, "points": [[6.5, -15], [10, -23]]}]}
		points = layout["deck"]["round"]["points"]
		for side in ("port", "starboard"):
			points[f"crest_{side}"][0], points[f"knuckle_{side}"][0] = -70, -85
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_cap_follows_the_quarters(self):
		# the hull's own transom (x -90) covered once below the floor (7) out to
		# each side's own section, and above it only over the port ledge, whose
		# inboard side runs from the lower transom's breadth (10) at the floor
		# to the deck's edge (12) at the ledge's height (10)
		hull = self.model.parts()["hull"]
		cap = hull[np.all(np.abs(hull[:, :, 0] + 90) < 1e-4, axis=1)]
		self.assertTrue((np.cross(cap[:, 1] - cap[:, 0], cap[:, 2] - cap[:, 0])[:, 0] < 0).all())   # facing aft

		def over(z, y):
			count = 0
			for t in cap:
				a, b, c = t[:, [2, 1]]
				d = lambda p, q, r: (p[0] - r[0]) * (q[1] - r[1]) - (q[0] - r[0]) * (p[1] - r[1])
				e = [d((z, y), a, b), d((z, y), b, c), d((z, y), c, a)]
				count += min(e) > 1e-9 or max(e) < -1e-9
			return count
		starboard = lambda y: 11 + 4 * (y - 5) / 5
		port = lambda y: 12 + 8 * (y - 6.5) / 3.5
		line = lambda y: 10 + 2 * (y - 7) / 3
		for y in (5.3, 5.9, 6.6, 6.93):
			for z in np.arange(-22.03, 22, 0.5):
				inside = z < starboard(y) if z > 0 else -z < (port(y) if y > 6.5 else 10)
				self.assertEqual(over(z, y), int(inside), (z, y))
		for y in (7.05, 8.1, 9.7):
			for z in np.arange(-22.03, 22, 0.5):
				self.assertEqual(over(z, y), int(z < 0 and line(y) < -z < port(y)), (z, y))

	def test_side_carried_on_aft(self):
		# aft of the hull's transom the upper transom's side to starboard runs
		# on in the quarter's own slope, to port straight up to the ledge's end
		shell = self.model.parts()["transom"]
		for y in (7.5, 9.5):
			self.assertAlmostEqual(25 - reach(shell, [-90.5, y, 25], [0, 0, -1]), 11 + 4 * (y - 5) / 5, places=3, msg=y)
			self.assertAlmostEqual(45 - reach(shell, [-90.5, y, -45], [0, 0, 1]), 10 + 2 * (y - 7) / 3, places=3, msg=y)

	def test_hull_top_drawn_in_under_the_round_down(self):
		# where the deck's edge plate hangs below the underside (18.4) with the
		# round-down and the side comes up to the deck's edge (30 to
		# starboard), the side's top drawn in by 3 cm times how far the plate's
		# foot has come down (all at the aft edge, x -100, none from the
		# knuckle, 15 m in): level with the edge, it lay in the plate's face
		hull = self.model.parts()["hull"].reshape(-1, 3)
		top = hull[np.isclose(hull[:, 1], 18.4, atol=1e-4) & (hull[:, 2] > 29)]
		self.assertGreater(len(top), 0)
		share = lambda x: max(0.0, 1 - (x + 100) / 15)
		for x, _, z in top:
			if x < -70:
				self.assertAlmostEqual(z, 30 - 0.03 * share(x), places=4, msg=x)


def curve(x, xs, ys):
	# The monotone cubic through three or more knots (Fritsch-Carlson), its end
	# slopes its end runs', worked out here apart from the build's own
	h, d = np.diff(xs), np.diff(ys) / np.diff(xs)
	m = np.concatenate([[d[0]], (h[:-1] + h[1:]) * 3 / ((2 * h[1:] + h[:-1]) / d[:-1] + (h[1:] + 2 * h[:-1]) / d[1:]), [d[-1]]])
	k = int(np.clip(np.searchsorted(xs, x) - 1, 0, len(h) - 1))
	t = (x - xs[k]) / h[k]
	return np.dot([(1 + 2 * t) * (1 - t) ** 2, h[k] * t * (1 - t) ** 2, t * t * (3 - 2 * t), h[k] * t * t * (t - 1)], [ys[k], m[k], ys[k + 1], m[k + 1]])


class SternTest(unittest.TestCase):
	# the fixture's run aft drawn as the Ford's: each section a keel strip 1 m
	# wide under a flat bottom turning up at its bilge, the transom's keel (x
	# -90) 2 m down and the station 30 m ahead (x -60) 8 m down; unweathered,
	# its shape alone measured
	TRANSOM = [[-2, 1], [-1.8, 8], [5, 10]]
	STATION = [[-8, 1], [-7.2, 12], [0, 15], [6, 16]]

	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		layout.pop("weathering")
		hull = layout["hull"]
		assert hull["transom"]["x"] == -90 and hull["stations"][0]["x"] == -60
		hull["transom"]["points"] = cls.TRANSOM
		hull["stations"][0]["points"] = cls.STATION
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def keel(self, x):
		return 0.0 - reach(self.model.parts()["hull"], [x, 0.0, 0.0], [0, -1, 0])

	def test_heights_read_each_station_at_its_share_of_its_depth(self):
		# a height a share of the way from the keel up to the waterline as
		# wide as the stations either side that share of the way up from
		# their own keels, blended along the run: the flat bottom and its turn
		# carried between them, not one station's keel strip against the
		# other's bilge at the same height (the rings stand at the bilge's
		# share, a tenth of the way up; under water each station is a monotone
		# cubic through its points)
		hull = self.model.parts()["hull"]
		profile = lambda points, y: curve(y, *zip(*points))
		for x in (-85.5, -79.5, -73.5, -67.5):
			t = (x + 90) / 30
			keel = self.keel(x)
			for share in (0.1, 0.3, 0.6):
				want = (1 - t) * profile(self.TRANSOM, -2 * (1 - share)) + t * profile(self.STATION, -8 * (1 - share))
				got = reach(hull, [x, keel * (1 - share), 0.0], [0, 0, 1])
				self.assertAlmostEqual(got, want, delta=0.2, msg=(x, share))

	def test_keel_bends_smoothly_through_a_station(self):
		# the keel line rising from the station to the transom without a kink
		# at the station, where a straight run from it turns 11 degrees
		xs = np.arange(-88.0, -40.0, 1.5)
		heights = np.array([self.keel(x) for x in xs])
		slopes = np.degrees(np.arctan(np.diff(heights) / 1.5))
		self.assertLess(np.abs(np.diff(slopes)).max(), 4.0)
		self.assertTrue((np.diff(heights) <= 1e-6).all())   # down all the way forward


class BowTest(unittest.TestCase):
	# the fixture with its stem's front rounded at a half-metre fillet, the
	# front 0.3 m in half-width at the waterline (from a knife edge 2 m down,
	# to 1 at y 5), and a bulb: head on 2 m in half-breadth from y -6 to -4, 1
	# at -8 and -2, 0.2 at -1; ahead of x 78 closing by quarter ellipses on its
	# nose at (84, -4), swelling out of the hull from x 60 to 66, the stem
	# running out onto its crown from half a metre over it to x 76
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		hull = layout["hull"]
		hull["stem"] = [[60, -8], [70, -7.5], [74, -6], [76, -4], [75.5, -2], [75, 0], [95, 19.5]]
		hull["front"] = [[-2, 0.0], [0, 0.3], [5, 1.0]]
		hull["fillet"] = 0.5
		hull["bulb"] = {"outline": [[-8, 1.0], [-6, 2.0], [-4, 2.0], [-2, 1.0], [-1, 0.2]], "nose": {"x": 84, "y": -4, "from": 78, "top": -1, "powers": {"top": 2, "foot": 2, "width": 2}},
			"taper": [60, 66], "blend": 0.5, "toe": {"rise": 0.5, "length": 1.0}}
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def corners(self, name, materials=None):
		return corners(self.model, name, materials)

	def ring(self, name, x):
		# a part's vertices in its section at x
		points = self.model.parts()[name].reshape(-1, 3)
		return points[np.abs(points[:, 0] - x) < 1e-4]

	def test_stem_front_rounds_into_the_sides(self):
		# the section near x 78.9 meets the stem at its foot's height (the
		# stem leaning from (75, 0) to (95, 19.5)), where the front's half-width
		# is y / 5: flat across to that less the fillet, then round a quarter
		# circle of 0.5 into the side while the stem lies within 0.5 ahead
		points = self.model.parts()["hull"].reshape(-1, 3)
		x = points[np.argmin(np.abs(points[:, 0] - 78.9))][0]
		ring = self.ring("hull", x)
		ring = ring[(ring[:, 2] >= 0) & (ring[:, 1] < 5 - 1e-6)]
		foot = (x - 75) * 19.5 / 20
		self.assertAlmostEqual(ring[:, 1].min(), foot, places=3)
		checked = 0
		for y, z in ring[(ring[:, 2] > 1e-6) & (ring[:, 1] > foot + 1e-3)][:, 1:]:
			ahead = 75 + y * 20 / 19.5
			width = 0.3 + 0.14 * y
			radius = min(0.5, width)
			if x > ahead - radius - 1e-9:
				u = (x - (ahead - radius)) / radius
				self.assertAlmostEqual(z, width - radius + radius * math.sqrt(max(0.0, 1 - u * u)), places=3, msg=y)
				checked += 1
		self.assertGreaterEqual(checked, 3)
		self.assertAlmostEqual(ring[np.abs(ring[:, 1] - foot) < 1e-4][:, 2].max(), 0.3 + 0.14 * foot - 0.5, places=3)

	def test_stem_round_where_it_stands_upright(self):
		# from the waterline down the stem stands upright at x 75, its front
		# 0.3 in half-width at the waterline (a ring's height) and so wholly
		# round: sections behind it at sevenths of the fillet's quarter turn
		# draw the round there
		hull = self.model.parts()["hull"].reshape(-1, 3)
		for k in (1, 2):
			x = 75 - 0.5 * (1 - math.cos(math.pi / 14 * k))
			ring = np.unique(np.round(hull[(np.abs(hull[:, 0] - x) < 1e-3) & (np.abs(hull[:, 1]) < 1e-3) & (hull[:, 2] > 0)], 5), axis=0)
			self.assertEqual(len(ring), 1, k)
			u = (x - (75 - 0.3)) / 0.3
			self.assertAlmostEqual(ring[0, 2], 0.3 * math.sqrt(1 - u * u), places=3, msg=k)

	def test_bulb_and_hull_are_one_closed_skin(self):
		# under the waterline ahead of x 58 no edge stands alone, all of it one
		# piece from the hull's sides to the bulb's tip
		alone, pieces, turn, at = shipcheck.seams(self.model.parts()["hull"], 58, -0.05)
		self.assertGreater(len(turn), 500)
		self.assertEqual((len(alone), pieces), (0, 1))

	def test_stem_runs_out_onto_the_bulb(self):
		# the profile over the bulb's crown (-1): upright at x 75 down to half a
		# metre over it, then falling away along its toe to the crown at x 76
		points = self.model.parts()["hull"].reshape(-1, 3)
		points = points[(np.abs(points[:, 2]) < 1e-4) & (points[:, 1] < 0) & (points[:, 1] > -1.5)]
		for x, height in ((75, -0.5), (75.25, -1 + 0.5 * 0.75 ** 5), (75.5, -1 + 0.5 * 0.5 ** 5), (76, -1)):
			here = points[np.abs(points[:, 0] - x) < 1e-3]
			self.assertTrue(len(here), x)
			self.assertAlmostEqual(np.abs(here[:, 1] - height).min(), 0, places=3, msg=x)

	def test_bulb_section_is_its_outline(self):
		# at x 77, ahead of the stem's foot and behind the nose, the section is
		# the outline head on: 2 m from y -6 to -4, from its foot at -8 to its top
		points = self.model.parts()["hull"].reshape(-1, 3)
		x = points[np.argmin(np.abs(points[:, 0] - 77))][0]
		self.assertTrue(76 < x < 78, x)
		ring = self.ring("hull", x)
		ring = ring[ring[:, 1] < 0]
		self.assertAlmostEqual(np.abs(ring[:, 2]).max(), 2.0, places=3)
		flat = ring[(ring[:, 1] > -5.9) & (ring[:, 1] < -4.1)]
		self.assertGreater(len(flat), 4)
		self.assertTrue(np.allclose(np.abs(flat[:, 2]), 2.0, atol=1e-3))
		for height, breadth in ((ring[:, 1].min(), 1.0), (ring[:, 1].max(), 0.2)):
			self.assertAlmostEqual(np.abs(ring[np.abs(ring[:, 1] - height) < 1e-4][:, 2]).max(), breadth, places=3)
		self.assertAlmostEqual(ring[:, 1].min(), -8, places=4)
		self.assertAlmostEqual(ring[:, 1].max(), -1, places=4)

	def test_bulb_closes_on_its_nose(self):
		points = self.model.parts()["hull"].reshape(-1, 3)
		points = points[points[:, 1] < -0.5]
		np.testing.assert_allclose(points[np.argmax(points[:, 0])], [84, -4, 0], atol=1e-3)
		# half way from where the nose starts, each quarter ellipse is at 0.866
		# of itself: the widest height between -6 and the nose's -4, the top
		# and the foot that share of the way out from it
		x = points[np.argmin(np.abs(points[:, 0] - 81))][0]
		ring = self.ring("hull", x)
		ring = ring[ring[:, 1] < 0]
		share = math.sqrt(1 - ((x - 78) / 6) ** 2)
		middle = -4 - 2 * share
		self.assertAlmostEqual(ring[:, 1].max(), middle + (-1 - middle) * share, places=3)
		self.assertAlmostEqual(ring[:, 1].min(), middle - (middle + 8) * share, places=3)
		self.assertLess(abs(np.abs(ring[:, 2]).max() - 2 * share), 0.03)

	def test_bulb_nose_turns_evenly(self):
		# the profile seen from the side turns no more than 12 degrees from one
		# section to the next, all the way round the nose
		points = np.unique(np.round(self.model.parts()["hull"].reshape(-1, 3), 4), axis=0)
		points = points[points[:, 1] < -0.5]
		# (the paint's edge crosses the skin between sections, a pair of points at a height)
		stations = [x for x in np.unique(points[:, 0]) if x >= 78 and (x == points[:, 0].max() or (points[:, 0] == x).sum() > 20)]
		self.assertGreater(len(stations), 12)
		for pick in (np.max, np.min):
			line = np.array([(x, pick(points[points[:, 0] == x][:, 1])) for x in stations])
			way = np.degrees(np.arctan2(*np.diff(line, axis=0).T[::-1]))
			self.assertLess(np.abs(np.diff(way)).max(), 12)

	def test_bulb_swells_out_of_the_forefoot(self):
		# behind its taper the hull's own section, which at y -4 has no more
		# than its stations give; within it wider, and never wider than both
		# together, with the hollow between them filled
		def breadth(x, height):
			far = reach(self.model.parts()["hull"], [x, height, 30], [0, 0, -1])
			return 0.0 if far is None else 30 - far
		wide = [breadth(x, -5) for x in (59.5, 62, 64, 66, 70, 74)]
		self.assertGreater(wide[-1], 1.9)
		self.assertLess(max(abs(b - a) for a, b in zip(wide, wide[1:])), 2.5)
		self.assertGreaterEqual(min(wide), 1.9)

	def test_bulb_smooth_and_painted(self):
		tris, normals = self.corners("hull")
		nose = (tris[:, :, 0] > 78.1).all(1) & (tris[:, :, 1] < -0.5).all(1)
		self.assertGreater(nose.sum(), 100)
		# smooth: most triangles' corners turn with the surface
		turning = np.abs(normals - normals[:, :1]).max(axis=(1, 2)) > 1e-3
		self.assertGreater(turning[nose].mean(), 0.5)
		# outward: on the starboard flank at its widest, the normals point to starboard
		flank = (np.abs(tris[:, :, 0] - 76.8) < 1.3).all(1) & (np.abs(tris[:, :, 1] + 5) < 0.8).all(1) & (tris[:, :, 2] > 1.9).all(1)
		self.assertTrue(flank.any() and (normals[flank][:, :, 2] > 0.9).all())
		# anti-fouling below its top (-3), boot above, the edge along a height
		red, black = (self.corners("hull", [m])[0] for m in ("antifouling", "boot"))
		red, black = (t[(t[:, :, 0] > 75.5).all(1) & (t[:, :, 0] < 83).all(1) & (t[:, :, 1] < 0).all(1)] for t in (red, black))
		self.assertTrue(len(red) and len(black))
		self.assertLessEqual(red[:, :, 1].max(), -3 + 1e-4)
		self.assertGreaterEqual(black[:, :, 1].min(), -3 - 1e-4)

	def test_hull_smooth_below_its_knuckles(self):
		tris, normals = self.corners("hull")
		# below the knuckles, clear of the keel's edge: one normal at each point
		below = (tris[:, :, 1] > -7.9).all(1) & (tris[:, :, 1] < 4.9).all(1) & (np.abs(tris[:, :, 0]) < 50).all(1)
		self.assertGreater(below.sum(), 0)
		seen = {}
		for p, n in zip(np.round(tris[below].reshape(-1, 3), 4), normals[below].reshape(-1, 3)):
			seen.setdefault(tuple(p), []).append(n)
		self.assertTrue(all(np.abs(np.array(v) - v[0]).max() < 1e-3 for v in seen.values()))
		self.assertTrue((np.abs(normals[below] - normals[below][:, :1]).max(axis=(1, 2)) > 1e-3).any())
		# sharp where the plating turns more than 30 degrees: the flat keel's
		# corners face straight down
		keel = (np.abs(tris[:, :, 1] + 8) < 1e-4).all(1) & (np.abs(tris[:, :, 0]) < 50).all(1)
		self.assertTrue(keel.any() and (normals[keel][:, :, 1] < -0.999).all())
		# the port flare above its knuckle flat: each triangle's corners alike
		flare = (tris[:, :, 1] > 6.1).all(1) & (tris[:, :, 2] < -16.5).all(1) & (tris[:, :, 0] > -50).all(1) & (tris[:, :, 0] < 0).all(1)
		self.assertGreater(flare.sum(), 0)
		self.assertTrue((np.abs(normals[flare] - normals[flare][:, :1]).max(axis=(1, 2)) < 1e-4).all())
		# and the knuckle a crease: at its points the hull below and the flare
		# above turn different ways
		upper = (tris[:, :, 1] >= 6 - 1e-4).all(1) & (tris[:, :, 2] < -1).all(1) & (np.abs(tris[:, :, 0]) < 50).all(1)
		lower = (tris[:, :, 1] <= 6 + 1e-4).all(1) & (tris[:, :, 2] < -1).all(1) & (np.abs(tris[:, :, 0]) < 50).all(1)
		knuckle = lambda mask: {tuple(p): n for p, n in zip(np.round(tris[mask].reshape(-1, 3), 4), normals[mask].reshape(-1, 3)) if abs(p[1] - 6) < 1e-4}
		above, beneath = knuckle(upper), knuckle(lower)
		shared = set(above) & set(beneath)
		self.assertGreater(len(shared), 0)
		self.assertTrue(all(np.dot(above[p], beneath[p]) < math.cos(math.radians(10)) for p in shared))
		# the hull below keeps its own normal there, none of the flare's: the
		# midbody's side from (0, -15) up to the knuckle (6, -16)
		side = np.array([0, -1, -6]) / math.sqrt(37)
		middle = [p for p in shared if -50 < p[0] < 30]
		self.assertGreater(len(middle), 0)
		self.assertTrue(all(np.dot(beneath[p], side) > 0.9999 for p in middle))

	def test_hull_stays_closed(self):
		# the rounding's sections leave no gap, and no fin stands on the
		# centreline ahead of the stem where it stands upright (x 75, a knife
		# edge below the waterline), up to the first section where it leans
		# with its front round to a point (x 76.03, at the boot top, the
		# front's 0.44 within the fillet): every edge crossed once each way,
		# but the deck underside's and the transom's above its floor
		edges = {}
		hull = np.round(self.model.parts()["hull"], 4)
		self.assertFalse(((np.abs(hull[:, :, 2]) < 1e-4).all(1) & (hull[:, :, 0] > 75 + 1e-4).any(1)).any())
		for t in hull:
			for a, b in ((0, 1), (1, 2), (2, 0)):
				key = (tuple(t[a]), tuple(t[b]))
				edges[key] = edges.get(key, 0) + 1
		self.assertEqual(set(edges.values()), {1})
		open_ = [e for e in edges if (e[1], e[0]) not in edges]
		self.assertTrue(all((e[0][1] == 18.4 and e[1][1] == 18.4) or (e[0][0] == -90 and e[1][0] == -90 and min(e[0][1], e[1][1]) >= 5 - 1e-4)
			for e in open_))


class FlareTest(unittest.TestCase):
	# the fixture with a measured flare (hull.flare) forward of x 40: sections
	# at 50, 60 and 70 folding at y 10, half-way at x 50 and wholly from 55,
	# crisp from 58; the stem from (75, 0) curving out to the fold at (81, 10)
	# and straight on up the face, whose corner is rolled, the flat before it
	# from 0.2 wide at the fold to 8.5 at y 18. The deck's edge at z 30 to
	# starboard, 40 to port, the gallery's foot 16.4 and 15.4
	FLARE = {"from": 40, "heights": [0, 4, 8, 10, 12, 16.4],
		"stations": [{"x": 50, "breadths": [12, 13.5, 15.6, 17, 19, 25]}, {"x": 60, "breadths": [9, 10, 12, 13.5, 17, 24]}, {"x": 70, "breadths": [4, 5, 7, 8.5, 12.5, 20]}],
		"corner": [[0, 0.3, 0, 0.3], [5, 0.6, 0.3, 1.2], [10, 1.5, 0.2, 2.6], [18, 1.0, 8.5, 9.8]],
		"fold": {"height": 10, "x": [45, 55], "sharp": 58}, "fade": 2.0}

	@classmethod
	def laid(cls, layout):
		# the flare laid into a layout's hull
		hull = layout["hull"]
		next(s for s in hull["stations"] if s["x"] == 40)["points"].append([16.4, 27])
		hull["stem"] = [[70, -8], [75, 0], [76.5, 4], [78.8, 8], [81, 10], [95, 19.5]]
		hull["front"] = [[-2, 0.0], [0, 0.3]]
		hull["knuckle"] = {"port": [[-90, 6, -16], [40, 6, -16], [50, 10, -17]], "starboard": [[-90, 5, 16], [40, 5, 16], [50, 10, 17]]}
		hull["flare"] = cls.FLARE

	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		cls.laid(layout)
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def cut(self, axis, at, tris=None):
		# the segments in which the hull crosses a plane across an axis
		tris = self.model.parts()["hull"] if tris is None else tris
		found = []
		for t in tris[(tris[:, :, axis].min(1) < at) & (tris[:, :, axis].max(1) > at)]:
			ends = [t[a] + (t[b] - t[a]) * (at - t[a][axis]) / (t[b][axis] - t[a][axis]) for a, b in ((0, 1), (1, 2), (2, 0)) if (t[a][axis] - at) * (t[b][axis] - at) < 0]
			if len(ends) == 2:
				found.append(ends)
		return np.array(found)

	def reach(self, x, y, side=1):
		# the hull's outermost half-breadth at a point of its side
		found = [p[2] + (q[2] - p[2]) * (y - p[1]) / (q[1] - p[1]) for p, q in self.cut(0, x) if (p[1] - y) * (q[1] - y) <= 0 and p[1] != q[1]]
		return max(side * z for z in found)

	def test_runs_through_its_stations(self):
		# each side alike, from where it has eased out of the waterline
		for s in self.FLARE["stations"]:
			for y, z in zip(self.FLARE["heights"], s["breadths"]):
				if 2 <= y < 15:
					for side in (1, -1):
						self.assertAlmostEqual(self.reach(s["x"] + 1e-3, y + 1e-3, side), z, delta=0.06, msg=(s["x"], y, side))

	def test_folds_forward_only(self):
		# the lean just over the fold less the lean just under it: a turn past
		# 20 degrees at x 65, next to none at 43
		def turn(x):
			lean = lambda y: math.degrees(math.atan2(self.reach(x, y + 0.4) - self.reach(x, y), 0.4))
			return lean(10.05) - lean(9.55)
		self.assertGreater(turn(65.01), 20)
		self.assertLess(abs(turn(43.01)), 5)

	def test_panels_cut_along_the_flare(self):
		# no two faces of the side over the fold turn far from one another,
		# close round the stem too, as far as the face's first opening
		tris = self.model.parts()["hull"]
		middle = tris.mean(1)
		tris = tris[(middle[:, 0] > 60) & (tris[..., 0].max(1) < 83.9) & (middle[:, 1] > 10.05) & (middle[:, 1] < 14.5) & (tris[..., 1].min(1) > 10 - 1e-3)]
		normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
		lengths, edges = np.linalg.norm(normals, axis=1), {}
		for t, corners_ in enumerate(tris.round(3).tolist()):
			if lengths[t] > 1e-4:
				for k in range(3):
					edges.setdefault(tuple(sorted((tuple(corners_[k]), tuple(corners_[(k + 1) % 3])))), []).append(t)
		turns = [math.degrees(math.acos(min(1, normals[a] @ normals[b] / lengths[a] / lengths[b]))) for a, b in (e for e in edges.values() if len(e) == 2)]
		self.assertGreater(len(turns), 200)
		self.assertLess(max(turns), 30)

	def test_fold_drawn_crisp(self):
		# forward of its crisp start two normals meet at the fold; aft of it,
		# and everywhere between fold and gallery, one
		tris, normals = corners(self.model, "hull")
		seen = {}
		for p, n in zip(tris.reshape(-1, 3), normals.reshape(-1, 3)):
			if 41 < p[0] < 74 and p[2] > 0 and 6 < p[1] < 15:
				seen.setdefault(tuple(np.round(p, 3)), []).append(n)
		apart = lambda found: max(np.degrees(np.arccos(np.clip(found[0] @ n, -1, 1))) for n in found)
		fold = {p: apart(n) for p, n in seen.items() if abs(p[1] - 10) < 1e-3}
		self.assertTrue(all(a > 10 for p, a in fold.items() if p[0] > 60))
		self.assertGreater(len([p for p in fold if p[0] > 60]), 3)
		self.assertLess(max(a for p, a in fold.items() if p[0] < 57), 1)
		self.assertLess(max(a for p, a in {p: apart(n) for p, n in seen.items() if p[1] > 10.01}.items()), 1)

	def test_corner_rolls_into_the_face(self):
		# level at y 14: the face flat to 4.35 out (half-way from 0.2 to 8.5),
		# the corner ending 1.25 behind it 6.2 out, and turning the whole way
		# between them, never by more than 25 degrees at once (from outside the
		# bullnose's mouth, 0.5 round the stem at that height)
		y = 14 + 1e-3
		front = 81 + 4 * 14 / 9.5
		segments = [s for s in self.cut(1, y) if s[:, 2].min() > -1e-6 and s[:, 0].max() > 70]
		points = np.array(segments).reshape(-1, 3)
		flat = points[np.abs(points[:, 0] - front) < 0.02]
		self.assertAlmostEqual(flat[:, 2].max(), 4.35, delta=0.35)
		self.assertAlmostEqual(self.reach(front - 1.25, y), 6.2, delta=0.06)
		headings = sorted((min(s[0][2], s[1][2]), math.degrees(math.atan2(abs(s[1][0] - s[0][0]), abs(s[1][2] - s[0][2])))) for s in segments if np.linalg.norm(s[1] - s[0]) > 0.02 and s[:, 2].min() > 0.503)
		turns = np.diff([a for z, a in headings])
		self.assertGreater(headings[-1][1] - headings[0][1], 50)
		self.assertLess(np.abs(turns).max(), 25)

	def test_straight_aft_of_it(self):
		# aft of x 40 nothing stands between the knuckle and the gallery's
		# foot: the side runs straight
		points = self.model.parts()["hull"].reshape(-1, 3)
		x = section(points, 30)
		ring = points[(np.abs(points[:, 0] - x) < 1e-4) & (points[:, 2] > 0)]
		self.assertEqual(len(ring[(ring[:, 1] > 5 + 1e-3) & (ring[:, 1] < 16.4 - 1e-3)]), 0)

	def test_hull_stays_closed(self):
		edges = {}
		for t in np.round(self.model.parts()["hull"], 4):
			for a, b in ((0, 1), (1, 2), (2, 0)):
				key = (tuple(t[a]), tuple(t[b]))
				edges[key] = edges.get(key, 0) + 1
		self.assertEqual(set(edges.values()), {1})
		open_ = [e for e in edges if (e[1], e[0]) not in edges]
		self.assertTrue(all((e[0][1] == 18.4 and e[1][1] == 18.4) or (e[0][0] == -90 and e[1][0] == -90 and min(e[0][1], e[1][1]) >= 5 - 1e-4)
			for e in open_))


class AnchorTest(unittest.TestCase):
	# the fixture with its anchors: the starboard one's crown at (72, 4, 10),
	# its stock 0.2 across from (71, 2, 8) to (73, 6, 12), out of its pipe
	# along (-0.6, 0, 0.3) and so forward square to both; the crown's block
	# 0.6 along the stock, 0.5 forward and 0.4 out of the pipe, chamfered
	# 0.02, a pin 0.1 across standing 0.08 out of its front; the slotted plate
	# beyond it out to 0.7 at its front and 0.2 more at its back; the hood a
	# barrel of eight columns, its rim highest (furthest out) at two corners
	SPEC = {"crown": [72, 4, 10], "out": [-0.6, 0, 0.3], "stock": {"ends": [[71, 2, 8], [73, 6, 12]], "diameter": 0.2},
		"block": [[-0.3, 0.3], [-0.2, 0.3], [-0.2, 0.2]], "plate": {"out": 0.7, "bar": 0.1, "ahead": [-0.1, 0.3], "flare": 0.2},
		"pin": {"diameter": 0.1, "length": 0.08}, "chamfer": 0.02, "shank": 0.3,
		"flukes": {"outline": [[0.2, -0.3], [0.6, -0.4], [0.4, -1.2], [0.2, -1.2]], "ahead": [-0.2, 0.0]},
		"hood": {"columns": [[0, 1, -0.2, 0, 1.2], [0.8, 0.8, -0.4, 1, 1], [1, 0, -0.5, 1.3, 0], [0.8, -0.8, -0.4, 1, -1],
			[0, -1, -0.1, 0, -1.2], [-0.8, -0.8, -0.6, -1, -1], [-1, 0, -0.9, -1.3, 0], [-0.8, 0.8, -0.7, -1, 1]],
			"corners": [0, 4], "steps": 4, "lip": 0.1, "base": -1.6, "bottom": -1.4, "end": -2.0},
		"colour": {"anchor": [190, 168, 131], "rust": [165, 115, 55], "umber": [115, 75, 30]}}

	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		layout["anchors"] = cls.SPEC
		build(cls, layout)
		cls.along = np.array([2, 4, 4.0]) / 6
		out = np.array([-0.6, 0, 0.3])
		out -= cls.along * (out @ cls.along)
		cls.out = out / np.linalg.norm(out)
		ahead = np.cross(cls.out, cls.along)
		cls.ahead = ahead * np.sign(ahead[0])

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def faces(self, paint):
		# the starboard anchor's triangles in a paint, in its crown's own axes
		tris, normals = corners(self.model, "anchors", [paint])
		mine = tris[:, :, 2].min(1) > 0
		local = lambda p: np.stack([p @ self.along, p @ self.ahead, p @ self.out], -1)
		return local(tris[mine] - [72, 4, 10]), local(normals[mine])

	def test_landmarks(self):
		# the pin's foot, on the middle of the block's front, and the stock's
		# ends
		marks = self.features["landmarks"]
		pin = np.array([72, 4, 10]) + self.ahead * 0.3
		for name, side in (("starboard", 1), ("port", -1)):
			for mark, p in (("crown", pin), ("stock_top", [73, 6, 12]), ("stock_bottom", [71, 2, 8])):
				self.assertEqual(marks[f"anchor_{mark}_{name}"]["node"], "anchors")
				np.testing.assert_allclose(marks[f"anchor_{mark}_{name}"]["at"], [p[0], p[1], side * p[2]], atol=1e-4)

	def test_port_mirrors_starboard(self):
		for paint in ("grey", "dark", "anchor", "rust", "umber"):
			every = corners(self.model, "anchors", [paint])[0].reshape(-1, 3)
			port, starboard = (np.unique(np.round(every[every[:, 2] * side > 0] * [1, 1, side], 4), axis=0) for side in (-1, 1))
			self.assertGreater(len(starboard), 0)
			np.testing.assert_allclose(port, starboard, atol=2e-4)

	def test_stock_round_ended(self):
		# 0.2 across all along, its ends hemispheres
		tris, _ = self.faces("anchor")
		points = tris.reshape(-1, 3)
		far = points[np.abs(points[:, 0]) > 1.6]
		beyond = np.maximum(np.abs(far[:, 0]) - 3, 0)
		reach = np.sqrt(far[:, 1] ** 2 + far[:, 2] ** 2 + beyond ** 2)
		self.assertAlmostEqual(reach.max(), 0.1, delta=1e-3)
		np.testing.assert_allclose([far[:, 0].min(), far[:, 0].max()], [-3.1, 3.1], atol=1e-3)

	def test_crown(self):
		points = np.round(self.faces("anchor")[0].reshape(-1, 3), 3)
		found = lambda p: (np.abs(points - p) < 1.5e-3).all(1).any()
		# the block: each corner cut back 0.02 on its three faces, the corner
		# itself gone
		for i, j, k in itertools.product((-1, 1), repeat=3):
			for p in ((0.3, 0.23, 0.18), (0.28, 0.25, 0.18), (0.28, 0.23, 0.2)):
				self.assertTrue(found([i * p[0], 0.05 + j * p[1], k * p[2]]), (i, j, k, p))
			self.assertFalse(found([i * 0.3, 0.05 + j * 0.25, k * 0.2]))
		rim = points[np.abs(points[:, 1] - 0.38) < 1.5e-3]
		self.assertGreaterEqual(len(rim), 12)
		np.testing.assert_allclose(np.linalg.norm(rim[:, [0, 2]], axis=1), 0.05, atol=1.5e-3)
		# the plate: as wide as the block, 0.5 out at its front and 0.7 at its
		# back, and seen through from ahead
		plate = np.concatenate([self.faces("rust")[0], self.faces("umber")[0]])
		p = plate.reshape(-1, 3)
		np.testing.assert_allclose([p[:, 0].min(), p[:, 0].max(), p[:, 1].min(), p[:, 1].max(), p[:, 2].min()], [-0.3, 0.3, -0.1, 0.3, 0.2], atol=1.5e-3)
		self.assertAlmostEqual(p[p[:, 1] > 0.299][:, 2].max(), 0.68, delta=2e-3)
		self.assertAlmostEqual(p[p[:, 1] < -0.099][:, 2].max(), 0.87, delta=0.01)
		t = plate[:, :, [0, 2]] - [0, 0.45]
		cross = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
		signs = np.stack([cross(t[:, (k + 1) % 3] - t[:, k], -t[:, k]) for k in range(3)], 1)
		self.assertFalse(((signs > 1e-9).all(1) | (signs < -1e-9).all(1)).any())

	def test_hood(self):
		spec = self.SPEC["hood"]
		tris, normals = self.faces("grey")
		points = tris.reshape(-1, 3)
		found = lambda p: (np.abs(points - p) < 2e-3).all(1).any()
		for u, v, w, bu, bv in spec["columns"]:
			# each given column: its outside under the lip and at the base, and
			# the lip's crest half its thickness in from it
			self.assertTrue(found([u, v, w - 0.05]), (u, v))
			self.assertTrue(found([bu, bv, -1.6]), (u, v))
			crest = points[np.abs(np.linalg.norm(points[:, :2] - [u, v], axis=1) - 0.05) < 4e-3]
			self.assertAlmostEqual(crest[:, 2].max(), w, delta=2e-3, msg=(u, v))
		# closed: every edge of the hood and its dark bottom shared by two faces
		whole = np.round(np.concatenate([tris, self.faces("dark")[0]]), 3)
		edges = {}
		for t in whole:
			for k in range(3):
				key = tuple(sorted((tuple(t[k]), tuple(t[(k + 1) % 3]))))
				edges[key] = edges.get(key, 0) + 1
		self.assertEqual({n for n in edges.values()}, {2})
		# and facing outward: its volume that of a wall round a bore
		volume = np.einsum("ij,ij->i", whole[:, 0], np.cross(whole[:, 1], whole[:, 2])).sum() / 6
		hand = np.sign(np.cross(self.along, self.ahead) @ self.out)
		self.assertGreater(volume * hand, 0.5)
		# the bore's bottom dark, on its own plane
		dark = self.faces("dark")[0].reshape(-1, 3)
		np.testing.assert_allclose(dark[:, 2], -1.4, atol=2e-3)
		# smooth round the barrel: a face's corners take different normals
		side = tris[:, :, 2].min(1) < -1.59
		self.assertTrue((np.abs(normals[side] - normals[side][:, :1]).max(axis=(1, 2)) > 1e-2).any())


class RepeatTest(unittest.TestCase):
	# The same inputs build the same model, byte for byte: its triangles in the
	# same order, the same normals, the atlases packed and baked the same
	def test_same_bytes(self):
		with tempfile.TemporaryDirectory() as folder:
			where = Path(folder)
			(where / "facts.json").write_text(json.dumps({"layout": LAYOUT}))
			models = []
			for name in ("first", "second"):
				run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "-P", str(HERE / "build.py"), "--",
					str(where / f"{name}.glb"), str(where / f"{name}.json"), "--facts", str(where / "facts.json")], capture_output=True, text=True)
				if run.returncode or "Traceback" in run.stdout + run.stderr:
					raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
				self.assertEqual(len(re.findall(r"^weathered \w+: baked", run.stdout, re.M)), 5)
				models.append((where / f"{name}.glb").read_bytes())
			self.assertEqual(models[0], models[1])


# build.py's unique() on boxes made in Blender: faces on the same vertices,
# settled by its rules; prints each case's faces as [centre x, normal x, paint]
UNIQUE = r'''
import json, sys, bmesh, bpy
from mathutils import Matrix
build = {"__name__": "unique", "__file__": sys.argv[sys.argv.index("--") + 1]}
exec(compile(open(build["__file__"]).read(), build["__file__"], "exec"), build)
def made(*xs, end=None):
	# 1 m boxes centred on each x, wound outward, sharing the vertices where
	# they meet, and a copy of the first one's face at x 0.5 (end "same" or
	# "reversed"): as a Blender mesh keeps them (bmesh will not make a face on
	# vertices another uses), then in a bmesh
	vertices, index, faces = [], {}, []
	for x in xs:
		bm = bmesh.new()
		bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((x, 0, 0)))
		for f in bm.faces:
			face = []
			for v in f.verts:
				k = tuple(round(c, 6) for c in v.co)
				index.setdefault(k, len(index))
				face.append(index[k])
			faces.append(face)
		bm.free()
	vertices = sorted(index, key=index.get)
	if end:
		face = next(f for f in faces if all(abs(vertices[i][0] - 0.5) < 1e-6 for i in f))
		# the same way after it; reversed, before it, so keeping the first face
		# would keep the inward one
		if end == "same":
			faces.append(face)
		else:
			faces.insert(0, face[::-1])
	mesh = bpy.data.meshes.new("made")
	mesh.from_pydata(vertices, [], faces)
	bm = bmesh.new()
	bm.from_mesh(mesh)
	return bm
def faces(bm):
	return sorted([round(f.calc_center_median().x, 3), round(f.normal.x, 3), f.material_index] for f in bm.faces)
out = {}
# two boxes meeting at x 0.5: the face each has there, one against the other
bm = made(0, 1)
build["unique"](bm, ["grey"])
out["membrane"] = faces(bm)
# one box with its end counted twice, the copy wound inward
bm = made(0, end="reversed")
build["unique"](bm, ["grey"])
out["outside"] = faces(bm)
# one box with a copy of its end wound the same way in the room's paint, and again with no paint preferred
for name, prefer in (("room", ("room",)), ("first", ())):
	bm = made(0, end="same")
	bm.faces.ensure_lookup_table()
	bm.faces[-1].material_index = 1
	build["unique"](bm, ["grey", "room"], prefer)
	out[name] = faces(bm)
print("UNIQUE " + json.dumps(out))
'''


class UniqueTest(unittest.TestCase):
	# Faces on the same vertices, which the glTF exporter's mesh.validate()
	# would delete all but one of, whichever came first, settled by rule
	@classmethod
	def setUpClass(cls):
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-expr", UNIQUE, "--", str(HERE / "build.py")],
			capture_output=True, text=True)
		found = re.search(r"^UNIQUE (.*)$", run.stdout, re.M)
		if not found:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads(found.group(1))

	def box(self, x, paint=0):
		# a 1 m box's faces round x, wound outward
		return sorted([[x, 0.0, paint], [x, 0.0, paint], [x, 0.0, paint], [x, 0.0, paint], [x - 0.5, -1.0, paint], [x + 0.5, 1.0, paint]])

	def test_membrane_between_two_solids_goes(self):
		# both faces where the boxes meet go: one closed solid from x -0.5 to 1.5
		self.assertEqual(self.out["membrane"], sorted([f for f in self.box(0) + self.box(1) if abs(f[0] - 0.5) > 1e-6]))

	def test_outside_surface_keeps_its_outward_face(self):
		self.assertEqual(self.out["outside"], self.box(0))

	def test_copies_keep_one_of_the_preferred_paint(self):
		self.assertEqual(self.out["room"], sorted([f for f in self.box(0) if f[0] != 0.5] + [[0.5, 1.0, 1]]))
		# with no paint preferred, the first
		self.assertEqual(self.out["first"], self.box(0))


# build.py's vehicle geometry on its own: ropes round sheaves, a bent bar,
# a tyre, turned solids and extrusions; prints what each test reads
GEOMETRY = r"""
import json, math, sys
from mathutils import Vector
build = {"__name__": "geometry", "__file__": sys.argv[sys.argv.index("--") + 1]}
exec(compile(open(build["__file__"]).read(), build["__file__"], "exec"), build)
ship = lambda v: [v.x, v.z, -v.y]
out = {}
# a rope up from (0, 0, 0) over a sheave at (5, 3, 0), turning clockwise about +z, down to (10, 0, 0)
out["over"] = build["reeved"]([{"at": [0, 0, 0]}, {"sheave": [5, 3, 0], "axis": [0, 0, 1], "radius": 0.5, "turn": -1}, {"at": [10, 0, 0]}])
# an S: under a sheave at (3, 2, 0) turning anticlockwise, over one at (7, 4, 0) turning clockwise
out["s"] = build["reeved"]([{"at": [0, 5, 0]}, {"sheave": [3, 2, 0], "axis": [0, 0, 1], "radius": 0.4, "turn": 1},
	{"sheave": [7, 4, 0], "axis": [0, 0, 1], "radius": 0.6, "turn": -1}, {"at": [10, 0, 0]}])
# a bar 0.05 round bent square at (1, 0, 0)
v, f, p, s = build["sweep"]([[0, 0, 0], [1, 0, 0], [1, 1, 0]], 0.05, 8)
out["sweep"] = {"vertices": [ship(q) for q in v], "faces": len(f), "smooth": s}
# a tyre 1.85 across and 0.75 wide on an axle along +z at (0, 0.925, 0), lugged, on a rim 0.72 across
v, f, p, s = build["tyre"]({"centre": [0, 0.925, 0], "axis": [0, 0, 1], "diameter": 1.85, "width": 0.75, "rim": 0.72, "dish": 0.12, "hub": 0.32,
	"bolts": 10, "paint_rim": "yellow", "lugs": {"count": 18, "depth": 0.06, "width": 0.16, "lean": 0.35, "reach": 0.08}})
out["tyre"] = {"vertices": [ship(q) for q in v], "faces": [list(x) for x in f], "paints": p}
# a turned solid capped at both ends, and a closed ring
for name, closed in (("capped", False), ("ring", True)):
	v, f, p, s = build["spun"]([1, 2, 3], [1, 0, 0], [[0, 0.5], [1, 0.5], [1.2, 0.3]], 8, "grey", closed)
	out[name] = {"vertices": [ship(q) for q in v], "faces": [len(x) for x in f], "smooth": s}
# an extrusion: a triangle in the zy plane drawn from x 2 to 3
v, f, p = build["shape"]({"kind": "extrusion", "plane": "zy", "profile": [[0, 0], [1, 0], [0, 2]], "along": [2, 3], "paint": "white"})
out["extrusion"] = [ship(q) for q in v]
# a vehicle's marks: plates 0.14 by 0.1 and 8 mm thick, 80-170 m from the
# origin, facing along x or z; through outward() as built and inside out
kept = turned = 0
for k in range(60):
	x, y, z = -80 - 1.5 * k, 19 + 0.3 * (k % 5), 20 + 1.1 * (k % 7)
	if k % 2:
		corners, facing = [[x, y, z], [x, y, z + 0.14], [x, y + 0.1, z + 0.14], [x, y + 0.1, z]], [1, 0, 0]
	else:
		corners, facing = [[x, y, z], [x + 0.14, y, z], [x + 0.14, y + 0.1, z], [x, y + 0.1, z]], [0, 0, -1]
	v, f, paints = build["plate"](corners, facing, 0.008, "yellow")
	kept += build["outward"]((v, f, paints))[1] == [tuple(q) for q in f]
	turned += build["outward"]((v, [tuple(reversed(q)) for q in f], paints))[1] == [tuple(q) for q in f]
out["outward"] = {"kept": kept, "turned": turned}
# an L of six corners, 3 m2 and 0.1 m thick, given round either way and from each corner: its volume
out["cornered"] = []
for ring in ([[0, 5, 0], [2, 5, 0], [2, 5, 1], [1, 5, 1], [1, 5, 2], [0, 5, 2]],):
	for turn in range(6):
		for way in (1, -1):
			v, f, _ = build["plate"]((ring[turn:] + ring[:turn])[::way], [0, 1, 0], 0.1, "white")
			out["cornered"].append(sum(v[q[0]].dot(v[q[k]].cross(v[q[k + 1]])) / 6 for q in f for k in range(1, len(q) - 1)))
# a plate 2 m square and one 0.2 m square asked for 3 cm: the large one stood
# off as far as its size needs, the small one as asked
thick = []
for side in (2.0, 0.2):
	v, f, p = build["plate"]([[0, 0, 0], [side, 0, 0], [side, side, 0], [0, side, 0]], [0, 0, 1], 0.03, "grey")
	thick.append(max(ship(q)[2] for q in v) - min(ship(q)[2] for q in v))
out["plates"] = thick
# two blocks one on the other, on the same corners where they meet, a third
# alone and a sheet of two faces on the same corners: tidied, the faces
# between the two blocks go, the rest stays
import bpy
square = [[0, 0], [2, 0], [2, 2], [0, 2]]
upper = build["prism"](square, 1, 2)
pieces = [build["prism"](square, 0, 1), (upper[0], [tuple(reversed(x)) for x in upper[1]], upper[2]), build["prism"]([[5, 0], [6, 0], [6, 1], [5, 1]], 0, 1)]   # the upper block wound inside out
sheet = [build["at"](8, 0, 0), build["at"](9, 0, 0), build["at"](9, 1, 0), build["at"](8, 1, 0)]
pieces.append((sheet, [(0, 1, 2, 3), (3, 2, 1, 0)], ["grey", "grey"]))
v, f, p = build["merge"](pieces)
mesh = bpy.data.meshes.new("stacked")
mesh.from_pydata([tuple(q) for q in v], [], [tuple(x) for x in f])
build["tidy"](mesh, False)
between = [poly for poly in mesh.polygons if all(abs(mesh.vertices[i].co.z - 1) < 1e-6 for i in poly.vertices) and all(mesh.vertices[i].co.x < 3 for i in poly.vertices)]
out["tidied"] = {"faces": len(mesh.polygons), "between": len(between)}
# an L, a C and a polygon whose last point coincides with its first (two
# rings' knuckles a centimetre apart, seen along the ship) cut into triangles
shapes = {"l": [[0, 0], [2, 0], [2, 1], [1, 1], [1, 3], [0, 3]], "c": [[0, 0], [3, 0], [3, 1], [1, 1], [1, 2], [3, 2], [3, 3], [0, 3]],
	"twice": [[0, 0], [2, 0], [2, 2], [1, 1], [0, 2], [0, 0]], "back": [[0, 0], [0, 3], [1, 1], [3, 0]]}
out["earcut"] = {name: {"points": q, "triangles": build["earcut"](q)} for name, q in shapes.items()}
# two sections of a side a centimetre apart, seen along the ship: together up
# a slope with a corner in line on it and out along a ledge, then up two walls
# 0.3 apart; the same meeting again at the top; and apart from end to end
lines = {"walls": ([[0, 0], [1, 1], [3, 3], [6, 3], [6, 9]], [[0, 0], [1, 1], [3, 3], [5.7, 3], [5.7, 9]]),
	"closed": ([[0, 0], [1, 1], [3, 3], [6, 3], [6, 9], [2, 9]], [[0, 0], [2, 2], [3, 3], [5.7, 3], [5.7, 9], [2, 9]]),
	"apart": ([[1, 0], [1, 5], [2, 9]], [[0, 0], [0, 4], [0, 9]])}
out["ribboned"] = {name: {"lines": pair, "triangles": build["ribboned"](*pair)} for name, pair in lines.items()}
# a bar 0.1 across along an L turning at (1, 0, 0), and round a closed
# square 2 m a side: their rings and faces
v, f, p = build["swept"]([[0, 0, 0], [1, 0, 0], [1, 0, 1]], 0.1, "grey")
out["swept_l"] = {"vertices": [ship(q) for q in v], "faces": [list(x) for x in f]}
v, f, p = build["swept"]([[0, 0, 0], [2, 0, 0], [2, 0, 2], [0, 0, 2]], 0.1, "grey", closed=True)
out["swept_loop"] = {"vertices": [ship(q) for q in v], "faces": [list(x) for x in f]}
# a railing along a run slanting across the ship (10 m along, 1 across): its
# three rails, then its posts
pieces = build["railing"]([[0, 0], [10, 1]], 0, {"railing": 1.0, "posts": 1.5, "toe": 0.1})
out["railing_posts"] = [[ship(q) for q in piece[0]] for piece in pieces[3:]]
# two layout railings sharing one node's posts: an L, posts 1.5 apart along
# each run, and a run on from the L's end; each one's post feet (a
# centimetre under its path)
shared = []
for name, path in (("corner", [[0, 0, 0], [3, 0, 0], [3, 0, 3]]), ("on", [[3, 0, 3], [6, 0, 3]])):
	v, f, p = build["shape"]({"kind": "railing", "path": path, "height": 1.0}, posts=shared)
	out["railing_" + name] = [ship(q) for q in v if abs(q.z + 0.01) < 1e-6]
# a layout part's path of bars round the same L, and a seal round a square
# given as a path ending where it began
v, f, p = build["shape"]({"kind": "path", "path": [[0, 0, 0], [1, 0, 0], [1, 0, 1]], "size": 0.1})
out["path"] = {"vertices": len(v), "faces": len(f)}
v, f, p = build["shape"]({"kind": "path", "path": [[0, 0, 0], [2, 0, 0], [2, 0, 2], [0, 0, 2], [0, 0, 0]], "size": 0.03})
out["seal"] = {"vertices": len(v), "faces": len(f)}
# a line along the port edge starting 8 mm before a corner where it turns
# outboard 14 degrees, moved 1.25 outboard; and a slanting line moved out
# with its ends square to the ship's length
out["folded"] = build["offset"]([[0, 0], [0.008, 0], [10, -2.5]], -1, 1.25)[0]
out["square"] = build["offset"]([[0, 0], [10, -2.5]], -1, 1.25, square=True)[0]
# two plates in one plane (y 0) 2 cm apart, an opening 0.5 m square cut in
# the first beside the gap: each filled on its own
import bpy
at = build["at"]
pts = [at(0, 0, 0), at(2, 0, 0), at(2, 0, 2), at(0, 0, 2), at(2.02, 0, 0), at(4, 0, 0), at(4, 0, 2), at(2.02, 0, 2)]
mesh = bpy.data.meshes.new("plates")
mesh.from_pydata([tuple(q) for q in pts], [], [(0, 3, 2, 1), (4, 7, 6, 5)])
obj = bpy.data.objects.new("plates", mesh)
bpy.context.scene.collection.objects.link(obj)
build["pierce"](obj, [{"name": "beside", "outline": [[1.25, 0, 0.75], [1.75, 0, 0.75], [1.75, 0, 1.25], [1.25, 0, 1.25]], "normal": [0, 1, 0], "depth": 0.2}])
plane = []
for poly in obj.data.polygons:
	vs = [obj.data.vertices[i].co for i in poly.vertices]
	if all(abs(q.z) < 1e-6 for q in vs):
		plane.append([ship(q) for q in vs])
out["pierced"] = plane
# a plate 1 m by 2 on the plane x 1, with a hole 0.5 m square through it
v, f = build["shape"]({"kind": "pierced", "face": [[1, 2, 3], [0, 1, 0], [0, 0, 1]], "points": [[0, 0], [1, 0], [1, 2], [0, 2]],
	"holes": [[[0.25, 0.5], [0.75, 0.5], [0.75, 1.0], [0.25, 1.0]]], "thickness": 0.1, "paint": "grey"})[:2]
out["pierced_plate"] = {"points": [ship(q) for q in v], "faces": [list(q) for q in f]}
# a hull's top edge at the deck's underside running from 0.5 m inside the
# deck's edge (z -10) to 1 m outside it: closed only where it lies outside
build["LAYOUT"].clear()
build["LAYOUT"].update({"deck": {"height": 1.0, "thickness": 1.0, "outline": [[-10, -10], [10, -10], [10, 10], [-10, 10]]}})
wall = [at(0, 0, -9.5), at(3, 0, -11), at(3, -2, -11), at(0, -2, -9.5)]
mesh = bpy.data.meshes.new("wall")
mesh.from_pydata([tuple(q) for q in wall], [], [(0, 1, 2, 3)])
obj = bpy.data.objects.new("hull", mesh)
bpy.context.scene.collection.objects.link(obj)
build["NODES"]["hull"], build["HINGES"]["hull"] = obj, Vector()
build["lid"]()
out["lid"] = [[ship(obj.data.vertices[i].co) for i in poly.vertices] for poly in obj.data.polygons if all(abs(obj.data.vertices[i].co.z) < 1e-6 for i in poly.vertices)]
# a side curved to a 20 m radius about the ship's length, in faces 4 degrees tall,
# with an opening 0.4 m square in the middle one; and one flat face folded 60 degrees
# across its diagonal beside one bent 10
ring = [(20 * math.sin(math.radians(a)), 20 * math.cos(math.radians(a))) for a in range(-14, 15, 4)]
mesh = bpy.data.meshes.new("side")
mesh.from_pydata([tuple(at(x, y, z)) for y, z in ring for x in (0, 1.5, 3)], [], [(3 * i + k, 3 * i + k + 1, 3 * i + k + 4, 3 * i + k + 3) for i in range(7) for k in (0, 1)])
mesh.shade_smooth()
obj = bpy.data.objects.new("side", mesh)
bpy.context.scene.collection.objects.link(obj)
build["NODES"]["side"], build["HINGES"]["side"] = obj, Vector()
build["SHADED"].clear()
face = 20 * math.cos(math.radians(2))
build["pierce"](obj, [{"name": "drain", "outline": [[0.5, -0.2, face], [0.9, -0.2, face], [0.9, 0.2, face], [0.5, 0.2, face]], "normal": [0, 0, 1], "depth": 0.3, "margin": 0.1}])
turn = lambda: max(math.degrees(Vector((0, c.y, c.z)).angle(n))
	for p in obj.data.polygons if p.use_smooth for k, c, n in ((k, obj.data.vertices[obj.data.loops[k].vertex_index].co, obj.data.corner_normals[k].vector) for k in p.loop_indices) if abs(c.z) < 4)   # clear of its free edges, which turn no further
out["shaded"] = {"cut": turn(), "smooth": sum(p.use_smooth for p in obj.data.polygons)}
build["settle"]()
out["shaded"]["settled"] = turn()
out["shaded"]["walls"] = max(math.degrees(p.normal.angle(obj.data.corner_normals[k].vector)) for p in obj.data.polygons if not p.use_smooth for k in p.loop_indices)
# a flat plate 12 m long, an opening cut in it whose outline stands 5 cm proud beside its
# long edge, and the ledge under it, square to it
mesh = bpy.data.meshes.new("plate")
mesh.from_pydata([tuple(at(*q)) for q in ((0, 0, 0), (12, 0, 0), (12, 4, 0), (0, 4, 0), (0, 0, -2), (12, 0, -2))], [], [(0, 1, 2, 3), (1, 0, 4, 5)])
obj = bpy.data.objects.new("plate", mesh)
bpy.context.scene.collection.objects.link(obj)
build["NODES"]["plate"], build["HINGES"]["plate"] = obj, Vector()
build["SHADED"].clear()
build["pierce"](obj, [{"name": "vent", "outline": [[5, 0.1, 0.05], [5.4, 0.1, 0.05], [5.4, 0.5, 0.05], [5, 0.5, 0.05]], "normal": [0, 0, 1], "depth": 0.3}])
lean = lambda: max(max(math.degrees(Vector((0, -1, 0)).angle(obj.data.corner_normals[k].vector)) for k in p.loop_indices)
	for p in obj.data.polygons if all(-0.06 < obj.data.vertices[v].co.y < 0.01 for v in p.vertices))
out["plate"] = {"cut": lean()}
build["settle"]()
out["plate"].update(settled=lean(), walls=max(math.degrees(p.normal.angle(obj.data.corner_normals[k].vector)) for p in obj.data.polygons if abs(p.normal.y) < 0.2 for k in p.loop_indices),
	ledge=[round(c, 3) for p in obj.data.polygons if min(obj.data.vertices[v].co.y for v in p.vertices) > -0.01 and max(obj.data.vertices[v].co.y for v in p.vertices) > 1.9 for c in obj.data.corner_normals[p.loop_start].vector])
out["unfolded"] = []
for bend in (60, 10):
	h = 2 ** 0.5 * math.tan(math.radians(bend))
	mesh = bpy.data.meshes.new("bent")
	mesh.from_pydata([(0, 0, 0), (2, 0, 0), (2, 2, h), (0, 2, 0)], [], [(0, 1, 2, 3)])
	build["tidy"](mesh, False)
	out["unfolded"].append(len(mesh.polygons))
# a plate with four slots, whose corners Blender's own filler lays triangles wrongly between
from mathutils.geometry import tessellate_polygon
plate = [[(-5.887958, 1.181328), (-4.764456, -0.81377), (10.573569, -0.866343), (10.375737, 1.2339)],
	[(-3.889535, 0.428912), (-4.409541, 0.488915), (-4.469537, -0.40109), (-3.949531, -0.461093)],
	[(-2.698749, 0.424832), (-3.218755, 0.484835), (-3.278751, -0.405169), (-2.758745, -0.465173)],
	[(-1.507972, 0.420747), (-2.027979, 0.48075), (-2.087975, -0.409254), (-1.567969, -0.469257)],
	[(4.46936, 0.403355), (3.949354, 0.463359), (3.889358, -0.426646), (4.409364, -0.486649)]]
out["tiled"] = {"lines": plate, "own": [list(t) for t in tessellate_polygon([[(*q, 0.0) for q in line] for line in plate])], "ours": [list(t) for t in build["tiled"](plate)]}
# a block on another, reaching out past it
# (and the forward sponson's pit and deck, each with a notch of its own, which no cut leaves in the same pieces)
out["scored"] = {}
for name, first, second in (("past", [[0, 0], [4, 0], [4, 4], [0, 4]], [[1, 1], [5, 1], [5, 3], [1, 3]]),
		("notched", [[0, 0], [0, 15], [5, 14.6], [5, 13.4], [7, 13.4], [7, 14.5], [9.5, 14.4], [14, 11], [14, 0]], [[0, 0], [0, 15], [5, 14.6], [5, 13.4], [7, 13.4], [7, 10.7], [10, 10.7], [10, 13.4], [11, 13.2], [14, 11], [14, 0]])):
	blocks = [{"outline": first, "bottom": 0, "top": 1}, {"outline": second, "bottom": 1.0, "top": 2.0}]
	vertices, faces, _ = build["merge"]([build["prism"](b["outline"], b["bottom"], b["top"]) for b in blocks])
	mesh = bpy.data.meshes.new("blocks")
	mesh.from_pydata(vertices, [], faces)
	stack = bpy.data.objects.new("blocks", mesh)
	build["scored"](stack, blocks)
	shared = {}
	for f in mesh.polygons:
		for e in f.edge_keys:
			shared[e] = shared.get(e, 0) + 1
	level = [f for f in mesh.polygons if abs(f.normal.z) > 0.5 and all(abs(mesh.vertices[k].co.z - 1) < 1e-6 for k in f.vertices)]
	out["scored"][name] = {"valid": not mesh.copy().validate(), "left": [sum(f.area for f in level if f.normal.z * up > 0) for up in (1, -1)], "open": sum(n % 2 for n in shared.values())}
print("GEOMETRY " + json.dumps(out))
"""


class NamesTest(unittest.TestCase):
	# Two top-level functions of one name in build.py: Python keeps the
	# later and every caller of the first gets it, raising only on the path
	# that reaches one (a second turned() broke the anchors in a full build
	# while every vehicle test passed)
	def test_build_defines_each_name_once(self):
		import ast
		tree = ast.parse((HERE / "build.py").read_text())
		names = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
		self.assertEqual(sorted({n for n in names if names.count(n) > 1}), [])


class CraneTest(unittest.TestCase):
	# The crash crane's wheels where the photos put them, read from the
	# facts: references/research/vehicles/model's bundle sets each hub on its
	# rim's disc, the outer faces 2.21 m either side of the middle (+-0.1); a
	# 3.2 m track left them 0.14 m a side inside
	def setUp(self):
		crane = json.loads((HERE / "facts.json").read_text())["layout"]["vehicles"]["kinds"]["crane"]
		names = [p["name"] for p in crane["parts"]]
		self.assertEqual(sorted({n for n in names if names.count(n) > 1}), [])   # the gantry's posts once took the boom's posts' names
		self.size, self.parts = crane["size"], {p["name"]: p for p in crane["parts"]}
		self.wheels = [p for p in crane["parts"] if p["kind"] == "tyre"]
		self.assertEqual(len(self.wheels), 3)   # each mirrored, six in all
		self.outer = [abs(w["centre"][2]) + w["width"] / 2 for w in self.wheels]

	def test_tyres_where_the_photos_put_them(self):
		for outer in self.outer:
			self.assertAlmostEqual(outer, 2.21, delta=0.1)

	def test_rear_beam_between_the_tyres(self):
		# dvids8484982 and 5712079 see its ends inside the rear tyres
		wheel, inner = self.parts["wheel_rear"], self.outer[0] - 1.03 * self.wheels[0]["width"]
		for name in ("bumper", "bumper_end", "chassis_rear"):
			beam = self.parts[name]
			self.assertLess(abs(beam["centre"][0] - wheel["centre"][0]), wheel["diameter"] / 2, name)
			self.assertLess(abs(beam["centre"][2]) + beam["size"][2] / 2, inner, name)

	def test_footprint_as_wide_as_the_tyres(self):
		# the server's collision across the tyres' bulging sidewalls (tyre():
		# 1.03 of the half width), no wider
		span = 2 * max(abs(w["centre"][2]) + 1.03 * w["width"] / 2 for w in self.wheels)
		self.assertGreaterEqual(self.size[2], span - 1e-3)
		self.assertLess(self.size[2], span + 0.05)

	# The boom's frame: each tube ends inside what it joins (a casting, a
	# block, the next tube, a sheave), so no cut end stands open in the air.
	# The knee's casting once stood where the boom was before it was raised
	# 12.6 degrees, 0.8 m off the legs' tops, and the posts and struts poked
	# through the apex's plates
	TUBES = ["leg_left", "leg_right", "strut_left", "strut_right", "post_left", "post_right", "lower_left", "lower_right", "lower", "upper", "barrel"]

	def test_frame_tubes_end_inside_what_they_join(self):
		self.assertEqual(sorted(set(self.TUBES) - set(self.parts)), [])
		misses = []
		for name in self.TUBES:
			tube = self.parts[name]
			for a, b in ((tube["base"], tube["end"]), (tube["end"], tube["base"])):
				a, b = np.asarray(a, float), np.asarray(b, float)
				d = (b - a) / np.linalg.norm(b - a)
				e1 = np.cross(d, [0, 1, 0] if abs(d[1]) < 0.9 else [1, 0, 0])
				e1 /= np.linalg.norm(e1)
				e2 = np.cross(d, e1)
				rim = [a + 0.02 * d] + [a + 0.02 * d + 0.95 * tube["radius"] * (math.cos(t) * e1 + math.sin(t) * e2) for t in np.linspace(0, 2 * math.pi, 12, endpoint=False)]
				out = [q for q in rim if not any(holds(p, q) for p in self.parts.values() if p is not tube)]
				if out:
					misses.append(f"{name} at {np.round(a, 2).tolist()}: {len(out)} of {len(rim)}")
		self.assertEqual(misses, [])

	def test_hook_block_hangs_together(self):
		# the frame touches both guards and runs through the axle's line, the
		# swivel hangs from the frame and the hook from the swivel
		frame, swivel, hook = self.parts["block_frame"], self.parts["swivel"], self.parts["hook"]
		lo = np.asarray(frame["centre"]) - np.asarray(frame["size"]) / 2
		hi = np.asarray(frame["centre"]) + np.asarray(frame["size"]) / 2
		for name in ("block_front_guard", "block_rear_guard"):
			guard = self.parts[name]
			x = guard["centre"][0]
			face = x - 0.09 if x > frame["centre"][0] else x + 0.09
			self.assertAlmostEqual(face, hi[0] if x > frame["centre"][0] else lo[0], delta=0.015, msg=name)
			self.assertTrue(lo[1] < guard["centre"][1] < hi[1], name)
		self.assertTrue(lo[1] - 0.01 <= swivel["base"][1] <= lo[1] + 0.03)
		self.assertAlmostEqual(hook["path"][0][1], swivel["end"][1], delta=0.01)


def holds(part, q, slack=0.01):
	# Whether a vehicle part (facts.json layout.vehicles.kinds.*.parts) holds
	# a point, for the kinds the crane's frame joins into; a part marked
	# `mirror` stands on both sides
	q = np.asarray(q, float)
	if part.get("mirror") and not holds({k: v for k, v in part.items() if k != "mirror"}, q * [1, 1, -1], slack) is False:
		return True
	kind = part["kind"]
	if kind in ("box", "rounded"):
		return bool((np.abs(q - np.asarray(part["centre"])) <= np.asarray(part["size"]) / 2 + slack).all())
	if kind == "extrusion":
		i, j = "xyz".index(part["plane"][0]), "xyz".index(part["plane"][1])
		k = 3 - i - j
		if not min(part["along"]) - slack <= q[k] <= max(part["along"]) + slack:
			return False
		u, v, ring, inside = q[i], q[j], part["profile"], False
		for (u0, v0), (u1, v1) in zip(ring, ring[1:] + ring[:1]):
			if (v0 > v) != (v1 > v) and u < u0 + (v - v0) * (u1 - u0) / (v1 - v0):
				inside = not inside
			t = np.clip(((u - u0) * (u1 - u0) + (v - v0) * (v1 - v0)) / max((u1 - u0) ** 2 + (v1 - v0) ** 2, 1e-12), 0, 1)
			if math.hypot(u - u0 - t * (u1 - u0), v - v0 - t * (v1 - v0)) <= slack:
				return True
		return inside
	if kind in ("cylinder", "path", "sweep"):
		runs = [(part["base"], part["end"])] if kind == "cylinder" else list(zip(part["path"], part["path"][1:]))
		radii = part["radius"] if kind != "path" else part["size"] / 2
		# a sweep's radius may change along its path: each run takes its ends' larger
		radii = [max(a, b) for a, b in zip(radii, radii[1:])] if isinstance(radii, list) else [radii] * len(runs)
		for (b, e), radius in zip(runs, radii):
			b, e = np.asarray(b, float), np.asarray(e, float)
			length = np.linalg.norm(e - b)
			d = (e - b) / length
			s = (q - b) @ d
			if -slack <= s <= length + slack and np.linalg.norm(q - b - s * d) <= radius + slack:
				return True
		return False
	if kind == "turned":
		c, a = np.asarray(part["centre"], float), np.asarray(part["axis"], float)
		a /= np.linalg.norm(a)
		s = (q - c) @ a
		r = np.linalg.norm(q - c - s * a)
		reach = [max(r0, r1) if abs(s1 - s0) < 1e-9 else r0 + (r1 - r0) * (s - s0) / (s1 - s0)
			for (s0, r0), (s1, r1) in zip(part["profile"], part["profile"][1:]) if min(s0, s1) - slack <= s <= max(s0, s1) + slack]
		return bool(reach) and r <= max(reach) + slack
	return False


class GeometryTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-expr", GEOMETRY, "--", str(HERE / "build.py")],
			capture_output=True, text=True)
		found = re.search(r"^GEOMETRY (.*)$", run.stdout, re.M)
		if not found:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads(found.group(1))

	def tangent(self, line, k, centre, radius):
		# the straight run from line[k] to line[k + 1] meets the circle round
		# `centre` square to its radius at whichever end lies on it
		a, b = np.array(line[k]), np.array(line[k + 1])
		run = (b - a) / np.linalg.norm(b - a)
		for q in (a, b):
			if abs(np.linalg.norm(q - centre) - radius) < 1e-4:
				self.assertAlmostEqual(float(run @ (q - centre)), 0.0, places=4)
				return
		self.fail(f"run {k} touches no sheave")

	def test_plates_stand_off_by_their_size(self):
		# a plate 2 m across 7.0 cm thick, as 1.1 times what its size needs
		# (depth.py); one 0.2 m across as asked
		large, small = self.out["plates"]
		self.assertAlmostEqual(large, 1.1 * depth.needed(2.0), places=4)
		self.assertAlmostEqual(small, 0.03, places=4)

	def test_blocks_on_the_same_corners_merge(self):
		# the faces between two blocks stacked on the same corners go (the
		# upper wound inside out: told by the sides the blocks lie on, not by
		# their winding), leaving one closed solid of ten faces; the lone
		# block's six and the sheet's two stay
		self.assertEqual(self.out["tidied"], {"faces": 10 + 6 + 2, "between": 0})

	def test_railing_posts_square_to_their_run(self):
		# along a run slanting across the ship every post's sides lie square
		# to the run, as the rails' do: square to the ship, a slanting run's
		# mid rail crossed into a post's face
		run = np.array([10.0, 1.0]) / np.hypot(10, 1)
		posts = self.out["railing_posts"]
		self.assertEqual(len(posts), 8)
		for post in posts:
			v = np.array(post)
			foot = v[np.argsort(v[:, 1])[:4]][:, [0, 2]]
			for a in foot:
				for b in foot:
					edge = b - a
					if 0.04 < np.linalg.norm(edge) < 0.05:   # a side, not a diagonal
						edge /= np.linalg.norm(edge)
						self.assertLess(min(abs(edge @ run), abs(edge[0] * run[1] - edge[1] * run[0])), 1e-3)   # square to the ship it reads sin 5.7 deg, 0.0995

	def test_railings_share_their_posts(self):
		# one post at the L's corner, square to the turn's bisector (each run
		# put one there, square to itself, the two in each other's faces), and
		# none where the next railing begins on the L's last post
		def posts(feet):
			feet = np.array(feet)[:, [0, 2]]
			groups = []
			for q in feet:
				for g in groups:
					if np.linalg.norm(g[0] - q) < 0.1:   # a post 0.045 across, the next 1.5 on
						g.append(q)
						break
				else:
					groups.append([q])
			return {tuple(np.round(np.mean(g, axis=0), 3)): np.array(g) for g in groups}
		corner, on = posts(self.out["railing_corner"]), posts(self.out["railing_on"])
		self.assertEqual(sorted(corner), [(0.0, 0.0), (1.5, 0.0), (3.0, 0.0), (3.0, 1.5), (3.0, 3.0)])
		self.assertTrue(all(len(g) == 4 for g in corner.values()))
		self.assertEqual(sorted(on), [(4.5, 3.0), (6.0, 3.0)])
		turned = corner[(3.0, 0.0)] - [3.0, 0.0]
		np.testing.assert_allclose(sorted(np.abs(turned).max(axis=1)), [0.0318] * 4, atol=1e-4)   # its corners on the axes, half its diagonal out

	def test_a_swept_bar_mitres_its_corners(self):
		# one piece round its corner, cut on the plane halfway between its runs
		# (an L from x 0 to 1, then up z to 1): three rings, four sides a run
		# and two ends; and round a closed square its four corners each so
		# cut, and no ends
		l = self.out["swept_l"]
		v = np.array(l["vertices"])
		self.assertEqual((len(v), len(l["faces"])), (12, 10))
		np.testing.assert_allclose(v[4:8, 0] - 1 + v[4:8, 2], 0, atol=1e-6)   # on x + z = 1 through the corner
		np.testing.assert_allclose(sorted(np.round(v[4:8, 0], 6)), [0.95, 0.95, 1.05, 1.05], atol=1e-6)
		loop = self.out["swept_loop"]
		v = np.array(loop["vertices"])
		self.assertEqual((len(v), len(loop["faces"])), (16, 16))
		self.assertEqual(sorted(set(np.round(v[:, 0], 6))), [-0.05, 0.05, 1.95, 2.05])
		self.assertEqual(sorted(set(np.round(v[:, 2], 6))), [-0.05, 0.05, 1.95, 2.05])
		self.assertEqual(sorted(set(np.round(v[:, 1], 6))), [-0.05, 0.05])   # its faces square to its plane all round
		# a layout part's path the same one piece (a bar a run overlapped the
		# next at each corner with their faces in one plane), and a seal whose
		# path ends where it began closed round, with no ends
		self.assertEqual(self.out["path"], {"vertices": 12, "faces": 10})
		self.assertEqual(self.out["seal"], {"vertices": 16, "faces": 16})

	def test_offset_drops_a_corner_nearer_its_end_than_its_mitre(self):
		# a line starting 8 mm before a corner moved 1.25 out: the corner's
		# mitre shifts its end 0.16 back past its start, so the corner goes and
		# the line runs straight on (it ran backward, folding what is built
		# along it)
		folded = self.out["folded"]
		self.assertEqual(len(folded), 2)
		self.assertLess(folded[0][0], folded[1][0])
		# ends square to the ship's length: each at its own x, on the line
		# moved 1.25 out
		(ax, az), (bx, bz) = self.out["square"]
		self.assertEqual((round(ax, 6), round(bx, 6)), (0.0, 10.0))
		d = np.array([10, -2.5]) / np.hypot(10, 2.5)
		for x, z in ((ax, az), (bx, bz)):
			self.assertAlmostEqual(abs(x * d[1] - z * d[0]), 1.25, places=6)

	def test_a_curved_side_keeps_its_light_round_an_opening(self):
		# cut, the plating round the opening takes its flat normal at the opening's corners,
		# half a face's turn off the curve; settled, every corner has the curve's own again,
		# and the opening's walls stay flat
		found = self.out["shaded"]
		self.assertGreater(found["smooth"], 14)
		self.assertGreater(found["cut"], 0.5)
		self.assertLess(found["settled"], 0.05)
		self.assertLess(found["walls"], 0.05)

	def test_a_flat_plate_keeps_its_light_round_an_opening(self):
		# the opening's outline 5 cm off the plate leaves slivers along the plate's edge
		# tipped far over; settled, they take the plate's own light, its walls and the
		# ledge beside it theirs
		found = self.out["plate"]
		self.assertGreater(found["cut"], 20)
		self.assertLess(found["settled"], 0.05)
		self.assertLess(found["walls"], 0.05)
		self.assertAlmostEqual(abs(found["ledge"][2]), 1.0, places=3)

	def test_a_folded_face_is_cut_in_two(self):
		self.assertEqual(self.out["unfolded"], [2, 1])

	def test_an_opening_fills_each_outline_on_its_own(self):
		# two plates in one plane 2 cm apart and an opening 0.5 m square in
		# the first: the plane between them filled once, the gap and the
		# opening left open (given both plates at once, the fill laid
		# triangles across the gap and over the opening)
		faces = [np.array(f)[:, [0, 2]] for f in self.out["pierced"]]
		area = lambda q: 0.5 * abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, np.roll(q, -1, axis=0))))
		self.assertAlmostEqual(sum(area(q) for q in faces), 4 + 1.98 * 2 - 0.25, places=4)

		def over(x, z):
			count = 0
			for q in faces:
				for k in range(1, len(q) - 1):
					a, b, c = q[0], q[k], q[k + 1]
					d = lambda p, r, s: (p[0] - s[0]) * (r[1] - s[1]) - (r[0] - s[0]) * (p[1] - s[1])
					e = [d((x, z), a, b), d((x, z), b, c), d((x, z), c, a)]
					count += min(e) > 1e-9 or max(e) < -1e-9
			return count
		self.assertEqual([over(1.5, 1.0), over(2.01, 1.0), over(0.5, 0.5), over(3, 1)], [0, 0, 1, 1])

	def test_a_pierced_plate_stands_in_the_plane_it_is_given(self):
		points, faces = np.array(self.out["pierced_plate"]["points"]), self.out["pierced_plate"]["faces"]
		self.assertTrue(np.allclose(points[:, 1:].min(0), [2, 3]) and np.allclose(points[:, 1:].max(0), [3, 5]))
		self.assertAlmostEqual(np.ptp(points[:, 0]), 0.1, places=6)
		self.assertLess(abs(points[:, 0] - 1).max(), 0.1001)
		volume = sum(np.dot(points[f[0]], np.cross(points[f[k]], points[f[k + 1]])) / 6 for f in faces for k in range(1, len(f) - 1))
		self.assertAlmostEqual(volume, (2 - 0.25) * 0.1, places=6)

	def test_a_lid_closes_only_outside_the_deck(self):
		# a hull's top edge from inside the deck's edge (z -10) to outside it:
		# split where it crosses, the stretch outside closed to the edge, a
		# triangle of 1 m2 (the lid round the whole edge crossed itself, and
		# lay inside the deck too)
		lid = [np.array(f)[:, [0, 2]] for f in self.out["lid"]]
		area = lambda q: 0.5 * abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, np.roll(q, -1, axis=0))))
		self.assertAlmostEqual(sum(area(q) for q in lid), 1.0, places=4)
		self.assertTrue(all(q[:, 1].mean() < -10 for q in lid))

	def test_small_parts_far_out_wound_outward(self):
		# outward() keeps a small plate far from the origin as plate() winds it
		# and turns one built inside out, every time (its volume, 1e-4 m3,
		# measured from the ship's origin in single precision, was lost in the
		# rounding)
		self.assertEqual(self.out["outward"], {"kept": 60, "turned": 60})

	def test_a_plate_of_many_corners(self):
		# a plate with more than four corners closed round them all, faces out,
		# whichever corner it starts from and way it is given
		self.assertEqual(np.round(self.out["cornered"], 4).tolist(), [0.3] * 12)

	def test_tiled(self):
		# a plate filled round its holes once, no triangle over a hole and none
		# left out, where Blender's own filler does both
		plate = self.out["tiled"]
		lines = [np.array(line) for line in plate["lines"]]
		corners = np.concatenate(lines)
		area = lambda q: abs(np.sum(q[:, 0] * np.roll(q[:, 1], -1) - q[:, 1] * np.roll(q[:, 0], -1))) / 2
		whole = area(lines[0]) - sum(map(area, lines[1:]))
		covered = lambda triangles: sum(area(corners[t]) for t in triangles)
		self.assertGreater(abs(covered(plate["own"]) - whole), 1.0)
		self.assertAlmostEqual(covered(plate["ours"]), whole, places=5)

	def test_scored(self):
		# a block standing on another and past its side: what each covers of
		# the other, 6 m2, gone, the rest kept, one closed and valid mesh; and
		# two with a notch each, where only the upper's notch and corner show
		# the lower's top
		for name, top, foot in (("past", 10.0, 2.0), ("notched", 11.575, 0.0)):
			with self.subTest(name):
				got = self.out["scored"][name]
				self.assertEqual(got["open"], 0)
				self.assertTrue(got["valid"])
				self.assertAlmostEqual(got["left"][0], top, places=4)
				self.assertAlmostEqual(got["left"][1], foot, places=4)

	def test_ribboned(self):
		# the region filled once: triangles wound one way, their areas its own,
		# and each stretch of either line an edge of one of them
		for name, area in (("walls", 1.8), ("closed", 1.8), ("apart", 11.0)):
			with self.subTest(name):
				lines, triangles = self.out["ribboned"][name]["lines"], self.out["ribboned"][name]["triangles"]
				turns = []
				for t in triangles:
					a, b, c = (lines[k][q] for k, q in t)
					turns.append(((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2)
				self.assertGreater(min(turns), -1e-9)
				self.assertAlmostEqual(sum(turns), area, places=6)
				edges = [{tuple(t[k]), tuple(t[(k + 1) % 3])} for t in triangles for k in range(3)]
				for k, line in enumerate(lines):
					for q in range(len(line) - 1):
						self.assertEqual(edges.count({(k, q), (k, q + 1)}), 1, (k, q))

	def test_earcut(self):
		# each polygon filled once: the triangles' areas sum to its own, each
		# wound as it runs, and every edge of it an edge of one triangle, the
		# rest paired off
		for name, shape in self.out["earcut"].items():
			q = np.array(shape["points"], float)
			area = lambda pts: 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, np.roll(pts, -1, axis=0)))
			whole = area(q)
			parts = [area(q[list(t)]) for t in shape["triangles"]]
			self.assertAlmostEqual(sum(parts), whole, places=9, msg=name)
			self.assertTrue(all(a * whole >= -1e-12 for a in parts), name)
			edges = {}
			for t in shape["triangles"]:
				for a, b in zip(t, t[1:] + t[:1]):
					edges[(a, b)] = edges.get((a, b), 0) + 1
			outline = {(k, (k + 1) % len(q)) for k in range(len(q))}
			self.assertTrue(all(edges.get(e) == 1 for e in outline), name)
			inner = {e: c for e, c in edges.items() if e not in outline}
			self.assertTrue(all(c == 1 and inner.get((e[1], e[0])) == 1 for e, c in inner.items()), name)

	def test_rope_runs_over_its_sheave_on_its_tangents(self):
		line = np.array(self.out["over"])
		centre = np.array([5, 3, 0])
		np.testing.assert_allclose(line[0], [0, 0, 0], atol=1e-6)
		np.testing.assert_allclose(line[-1], [10, 0, 0], atol=1e-6)
		# the wrap lies in the groove and runs over the top: from the side it
		# rises on to past it, within a chord's sag of it
		wrap = line[1:-1]
		np.testing.assert_allclose(np.linalg.norm(wrap - centre, axis=1), 0.5, atol=1e-5)
		self.assertGreater(wrap[:, 1].max(), 3.5 - 0.5 * (1 - math.cos(math.radians(7.5))) - 1e-6)
		self.assertTrue((wrap[:, 0] < 5).any() and (wrap[:, 0] > 5).any())
		self.assertGreater(wrap[:, 1].min(), 3.0)
		self.tangent(line, 0, centre, 0.5)
		self.tangent(line, len(line) - 2, centre, 0.5)

	def test_rope_between_two_sheaves_meets_both_on_their_tangents(self):
		line = np.array(self.out["s"])
		a, b = np.array([3, 2, 0]), np.array([7, 4, 0])
		on_a = np.abs(np.linalg.norm(line - a, axis=1) - 0.4) < 1e-5
		on_b = np.abs(np.linalg.norm(line - b, axis=1) - 0.6) < 1e-5
		# under the first, over the second: each wrap passes its bottom or top,
		# within a chord's sag of it
		self.assertLess(line[on_a, 1].min(), 1.6 + 0.4 * (1 - math.cos(math.radians(7.5))) + 1e-6)
		self.assertTrue((line[on_a, 0] < 3).any() and (line[on_a, 0] > 3).any())
		self.assertGreater(line[on_b, 1].max(), 4.6 - 0.6 * (1 - math.cos(math.radians(7.5))) - 1e-6)
		self.assertTrue((line[on_b, 0] < 7).any() and (line[on_b, 0] > 7).any())
		# the run between them leaves the first and meets the second square to
		# both their radii
		last_a, first_b = np.where(on_a)[0].max(), np.where(on_b)[0].min()
		self.assertEqual(first_b, last_a + 1)
		run = line[first_b] - line[last_a]
		self.assertAlmostEqual(float(run @ (line[last_a] - a)), 0.0, places=4)
		self.assertAlmostEqual(float(run @ (line[first_b] - b)), 0.0, places=4)
		self.tangent(line, 0, a, 0.4)
		self.tangent(line, len(line) - 2, b, 0.6)

	def test_sweep_keeps_its_thickness_round_a_bend(self):
		sweep = self.out["sweep"]
		v = np.array(sweep["vertices"])
		self.assertEqual(len(v), 3 * 8)
		self.assertEqual(sweep["faces"], 2 * 8 + 2)
		self.assertEqual(sweep["smooth"], [True] * 16 + [False, False])
		# the end rings square to their runs, 0.05 round; the corner's ring on
		# the bisector, mitred to 0.05 / cos 45 so the bar does not pinch there
		np.testing.assert_allclose(np.hypot(v[:8, 1], v[:8, 2]), 0.05, atol=1e-6)
		np.testing.assert_allclose(v[:8, 0], 0, atol=1e-6)
		corner = v[8:16] - [1, 0, 0]
		np.testing.assert_allclose(corner @ [1, 1, 0], 0, atol=1e-6)
		self.assertAlmostEqual(np.linalg.norm(corner, axis=1).max(), 0.05 / math.cos(math.pi / 4), places=5)

	def test_tyre(self):
		tyre = self.out["tyre"]
		v = np.array(tyre["vertices"])
		radius = np.hypot(v[:, 0], v[:, 1] - 0.925)
		paints = np.array(tyre["paints"])
		faces = tyre["faces"]
		rubber = {i for f, p in zip(faces, paints) if p == "dark" for i in f}
		wheel = {i for f, p in zip(faces, paints) if p == "yellow" for i in f}
		# the lugs reach the tyre's diameter at their inner ends (two corners
		# each, 18 lugs a side), the carcass's crown under them its diameter less
		# their depth (two rings of 32), its sidewalls bulging 3% past its width
		r = radius[list(rubber)]
		self.assertAlmostEqual(r.max(), 0.925, places=4)
		self.assertEqual(int((r > 0.9).sum()), 18 * 2 * 2)
		self.assertEqual(int((np.abs(r - 0.865) < 1e-4).sum()), 2 * 32)
		self.assertAlmostEqual(np.abs(v[list(rubber), 2]).max(), 0.375 * 1.03, places=4)
		# the rim's lip at its diameter, a little proud; within the tyre's width
		self.assertAlmostEqual(radius[list(wheel)].max(), 0.36 + 0.02, places=4)
		self.assertLess(v[list(wheel), 2].max(), 0.375)
		self.assertEqual(sorted(set(tyre["paints"])), ["dark", "yellow"])

	def test_turned_caps_open_ends_and_closes_rings(self):
		for name, caps in (("capped", 2), ("ring", 0)):
			turned = self.out[name]
			v = np.array(turned["vertices"])
			# about the line through (1, 2, 3) along x
			np.testing.assert_allclose(sorted(set(np.round(np.hypot(v[:, 1] - 2, v[:, 2] - 3), 6))), [0.3, 0.5], atol=1e-6)
			self.assertEqual(turned["faces"].count(8), caps)
			self.assertEqual(turned["smooth"].count(False), caps)

	def test_extrusion_in_its_plane(self):
		v = np.array(self.out["extrusion"])
		np.testing.assert_allclose(sorted(map(tuple, np.round(v, 6))), sorted([(x, y, z) for x in (2, 3) for z, y in ((0, 0), (1, 0), (0, 2))]), atol=1e-6)


class LensTest(unittest.TestCase):
	# The landing lens's housing (layout.lens.housing) in the model: its parts
	# in the lens's frame (t inboard, h above the datum, d behind the face), a
	# lamp at each of its lights and the cell column's cells; the ship file
	# says the lens is housed, so the engine draws only its lights
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		layout["lens"]["housing"] = {
			"parts": [{"name": "board", "kind": "box", "t": [-1.0, 1.5], "h": [-0.5, 0.5], "d": [0.3, 0.4], "paint": "grey", "face": "dark"},
				{"name": "railing", "kind": "chain", "posts": [[1.5, -0.5], [-1.0, -0.5]], "h": -0.6, "height": 0.7, "courses": [0.35], "sag": 0.1,
					"paint": "rail"}],
			"cells": {"radius": 0.06, "depth": 0.05, "paint": "cell"},
			"lamps": {"waveoff": {"radius": 0.11, "depth": 0.3, "paint": "grey", "lens": "red"}, "cut": {"radius": 0.1, "depth": 0.3, "paint": "grey", "lens": "blue"}}}
		cls.layout = layout
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_ship_file_says_housed(self):
		lens = {k: v for k, v in self.layout["lens"].items() if k != "housing"}
		self.assertEqual(self.ship["lens"], {**lens, "housed": True})

	def test_board_behind_the_face(self):
		# the lens faces aft (x -), at z -38 to port: inboard is +z, behind the face +x; the board from t -1 to 1.5
		tris = self.model.parts()["sponsons"]
		self.assertTrue(crosses(tris, [-40, 19.8, -37.0], [-29.0, 19.8, -37.0]))     # t 1.0, h 0.2
		self.assertTrue(crosses(tris, [-40, 19.8, -38.9], [-29.0, 19.8, -38.9]))     # t -0.9
		self.assertFalse(crosses(tris, [-40, 19.8, -39.2], [-29.0, 19.8, -39.2]))    # t -1.2, outboard of it
		self.assertFalse(crosses(tris, [-40, 19.8, -37.0], [-29.75, 19.8, -37.0]))   # nothing before d 0.25
		self.assertTrue(crosses(tris, [-40, 19.8, -37.0], [-29.65, 19.8, -37.0]))    # the board's face at d 0.3

	def test_board_black_in_front_only(self):
		# the board's face toward the lens's front alone takes its face paint, all of it (z -39 to -36.5, y 19.1 to 20.1); its sides and back the grey
		dark = self.model.parts(materials=["dark"])["sponsons"]
		board = dark[(np.abs(dark[:, :, 0] + 29.7) < 1e-4).all(1)].reshape(-1, 3)
		np.testing.assert_allclose([board[:, 2].min(), board[:, 2].max(), board[:, 1].min(), board[:, 1].max()], [-39, -36.5, 19.1, 20.1], atol=1e-4)
		behind = dark.reshape(-1, 3)
		self.assertFalse(((behind[:, 0] > -29.69) & (behind[:, 0] < -29.5) & (behind[:, 2] > -39.01) & (behind[:, 2] < -36.49)).any())
		tris = self.model.parts()["sponsons"]
		self.assertTrue(crosses(tris, [-29.65, 19.6, -37.5], [-29.0, 19.6, -37.5]))  # its back, at d 0.4, is there in grey

	def test_chain_posts_and_sag(self):
		# posts at t 1.5 and -1 (z -36.5 and -39) on the aft edge (d -0.5, x -30.5), 0.7 m from the floor at 19.0; a chain from top to top
		# and one 0.35 below, each sagging 0.1 of the 2.5 m span (0.25) at mid-span (z -37.75), and nothing straight across at the tops
		rail = self.model.parts(materials=["rail"])["sponsons"].reshape(-1, 3)
		for z in (-36.5, -39.0):
			post = rail[(np.abs(rail[:, 2] - z) < 0.026) & (np.abs(rail[:, 0] + 30.5) < 0.026)]
			self.assertAlmostEqual(post[:, 1].min(), 19.0, places=3)
			self.assertTrue(19.7 - 1e-4 < post[:, 1].max() < 19.7 + 0.016)   # the chains 0.03 thick from its top
		middle = rail[np.abs(rail[:, 2] + 37.75) < 0.02]
		top, low = middle[middle[:, 1] > 19.3], middle[middle[:, 1] < 19.3]
		self.assertTrue(len(top) and len(low))
		self.assertLess(np.abs(top[:, 1] - 19.45).max(), 0.016)    # the chain 0.03 thick round its line
		self.assertLess(np.abs(low[:, 1] - 19.10).max(), 0.016)
		self.assertTrue((np.abs(middle[:, 0] + 30.5) < 0.016).all())

	def test_a_lamp_at_each_light_and_the_cells(self):
		# each light's lamp a ring of its radius round it; each cell a ring of the cells' radius, in the cells' paint
		def ring(centre, radius, materials=None):
			points = self.model.parts(materials=materials).get("sponsons", np.zeros((0, 3, 3))).reshape(-1, 3)
			c = np.array(centre)
			near = points[np.abs(points[:, 0] - c[0]) < 1e-3]
			return bool(len(near)) and np.isclose(np.hypot(near[:, 1] - c[1], near[:, 2] - c[2]), radius, atol=2e-3).sum() >= 8
		for name, radius in (("waveoff", 0.11), ("cut", 0.1)):
			for q in self.layout["lens"]["lights"][name]:
				self.assertTrue(ring(q, radius), (name, q))
		lens = self.layout["lens"]
		for k in range(lens["cells"]):
			h = (k - (lens["cells"] - 1) / 2) * lens["pitch"]
			self.assertTrue(ring([lens["position"][0], lens["position"][1] + h, lens["position"][2]], 0.06, ["cell"]), k)


class CoamingTest(unittest.TestCase):
	# A coaming on the deck at its port edge (layout.coaming): a wall from the
	# edge (z -40) 0.3 inboard and 0.4 up from the deck (19.0), x -20 to 10;
	# at its foot dark scuppers 0.6 wide and 0.15 tall every metre from one at
	# -15, none at the pillar at -13, the coaming's own paint between them
	@classmethod
	def setUpClass(cls):
		layout = json.loads(json.dumps(LAYOUT))
		layout["coaming"] = [{"side": "port", "x": [-20, 10], "height": 0.4, "width": 0.3,
			"scuppers": {"width": 0.6, "height": 0.15, "pitch": 1.0, "at": -15, "pillars": [-13]},
			# a pink placard from x -10 to -9.5 over its upper part
			"colours": {"pink": [202, 140, 157]}, "placards": [{"x": [-10, -9.5], "height": [0.2, 0.35], "paint": "pink"}]}]
		build(cls, layout)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_wall(self):
		tris = self.model.parts()["sponsons"]
		self.assertTrue(crosses(tris, [0, 19.5, -39.85], [0, 19.35, -39.85]))      # its top at 19.4
		self.assertFalse(crosses(tris, [0, 19.5, -39.6], [0, 19.05, -39.6]))      # inboard of it, the deck bare
		self.assertTrue(crosses(tris, [0, 19.3, -39.5], [0, 19.3, -39.75]))       # its inboard face at -39.7
		self.assertFalse(crosses(tris, [-21, 19.3, -39.5], [-21, 19.3, -39.95]))  # aft of its run, nothing
		self.assertFalse(crosses(tris, [11, 19.3, -39.5], [11, 19.3, -39.95]))    # forward of it, nothing

	def test_placard(self):
		# a pink plate 5 mm proud of the inboard face (z -39.7) over its run
		# and its heights, and only there
		pink = self.model.parts(materials=["pink"])["sponsons"]
		self.assertTrue(crosses(pink, [-9.75, 19.3, -39.5], [-9.75, 19.3, -39.75]))
		for x, y in ((-10.2, 19.3), (-9.3, 19.3), (-9.75, 19.1), (-9.75, 19.38)):
			self.assertFalse(crosses(pink, [x, y, -39.5], [x, y, -39.75]), (x, y))
		self.assertAlmostEqual(pink.reshape(-1, 3)[:, 2].max(), -39.7 + 0.005, places=3)

	def test_scuppers(self):
		# the inboard face at its foot (y 19.07): dark across a scupper, the coaming's paint across a pillar and between two scuppers
		def face(x, materials):
			tris = self.model.parts(materials=materials).get("sponsons", np.zeros((0, 3, 3)))
			return crosses(tris, [x, 19.07, -39.5], [x, 19.07, -39.75])
		for x in (-19, -15, -14.75, 9):
			self.assertTrue(face(x, ["dark"]), x)
			self.assertFalse(face(x, ["coaming"]), x)
		for x in (-13, -14.5, -19.5):
			self.assertTrue(face(x, ["coaming"]), x)
			self.assertFalse(face(x, ["dark"]), x)
		self.assertTrue(face(-15, ["coaming"]) is False and crosses(self.model.parts(materials=["coaming"])["sponsons"],
			[-15, 19.3, -39.5], [-15, 19.3, -39.75]))                                # above the scupper, the wall


class CacheTest(unittest.TestCase):
	# The weathered atlases kept between builds (build.py --cache): a build
	# whose groups' inputs are unchanged takes them from the cache and makes the
	# same model, byte for byte; a change re-bakes the groups it reaches, and
	# only those
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.cache = Path(cls.folder.name) / "cache"

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def build(self, layout, name):
		where = Path(self.folder.name) / name
		where.mkdir()
		(where / "facts.json").write_text(json.dumps({"layout": layout}))
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "-P", str(HERE / "build.py"), "--",
			str(where / "ford.glb"), str(where / "ford.json"), "--facts", str(where / "facts.json"), "--cache", str(self.cache), "--whole"],   # (the clean-up samples what shows: a face that barely does comes and goes with an edit far off)
			capture_output=True, text=True)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		said = dict(re.findall(r"^weathered (\w+): (baked|from the cache)", run.stdout, re.M))
		return (where / "ford.glb").read_bytes(), {group: way == "baked" for group, way in said.items()}

	def test_cached_atlases(self):
		# the island's box doubled, its faces twice over, as a model's can be
		base = json.loads(json.dumps(LAYOUT))
		base["island"]["details"].append(dict(base["island"]["details"][3]))
		first, baked = self.build(base, "first")
		self.assertEqual(baked, {"island": True, "domes": True, "hull": True, "boot": True, "deflectors": True})
		# again: every group from the cache, the same model
		again, baked = self.build(base, "again")
		self.assertEqual(baked, {"island": False, "domes": False, "hull": False, "boot": False, "deflectors": False})
		self.assertEqual(again, first)
		# the port sheave's arm turned, 20 m from any weathered face: still all cached
		turned = json.loads(json.dumps(base))
		turned["landing"]["sheaves"][0]["arm"]["angle"] = 20
		model, baked = self.build(turned, "turned")
		self.assertEqual(baked, {"island": False, "domes": False, "hull": False, "boot": False, "deflectors": False})
		self.assertNotEqual(model, first)
		# the port whip moved from the port deck edge to the island's forward
		# face: the faces it left and the faces it came to re-bake, the radomes
		# on the roof and the boot top at the waterline do not
		moved = json.loads(json.dumps(base))
		moved["antennas"][0]["base"] = [-4.5, 24]
		_, baked = self.build(moved, "moved")
		self.assertEqual(baked, {"island": True, "domes": False, "hull": True, "boot": False, "deflectors": False})
		# the hull's own spec changed: the hull alone
		framed = json.loads(json.dumps(base))
		framed["weathering"]["groups"][2]["frames"] = 0.8
		_, baked = self.build(framed, "framed")
		self.assertEqual(baked, {"island": False, "domes": False, "hull": True, "boot": False, "deflectors": False})
		# the deflector baked lowered rather than raised: its atlas alone, the
		# pose being part of what it is baked from
		lowered = json.loads(json.dumps(base))
		lowered["weathering"]["raised"] = []
		_, baked = self.build(lowered, "lowered")
		self.assertEqual(baked, {"island": False, "domes": False, "hull": False, "boot": False, "deflectors": True})


class ProvenanceTest(unittest.TestCase):
	# The Ford's scripts never open the old carrier, its ship file or the
	# vendor downloads (decision 1): no line of their code names them
	FORBIDDEN = re.compile(r"downloads|nimitz|build_carrier|bake_decktex|plan_check|jbd_border", re.I)

	def test_our_scripts_never_name_the_old_files(self):
		for path in sorted(HERE.glob("*.py")):
			if path.name == "test_build.py":
				continue
			for number, line in enumerate(path.read_text().splitlines(), 1):
				code = line.split("#", 1)[0]
				self.assertIsNone(self.FORBIDDEN.search(code), f"{path.name}:{number}: {line.strip()}")

	def test_the_rule_bites(self):
		self.assertIsNotNone(self.FORBIDDEN.search('OLD = HERE.parents[2] / "web/src/assets/nimitz.glb"'))
		self.assertIsNotNone(self.FORBIDDEN.search('OLD = HERE.parents[1] / "downloads" / "x.glb"'))
		self.assertIsNone(self.FORBIDDEN.search("blender -b -P build.py -- OUT.glb OUT.json"))


if __name__ == "__main__":
	unittest.main()
