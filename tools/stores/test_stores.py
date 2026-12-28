# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The stores' shapes and facts, without Blender: every guess in the ledger, every source in the manifest, no key twice, the
# solids closed and facing out, and the fins clear of all they swing past.
#
# usage: python3 -I test_stores.py
import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import check  # noqa: E402
import cluster  # noqa: E402
import dispenser  # noqa: E402
import finishes  # noqa: E402
import forms  # noqa: E402
import jammer  # noqa: E402
import launcher  # noqa: E402
import probe  # noqa: E402
import rack  # noqa: E402
import tank  # noqa: E402
import triple  # noqa: E402
import look  # noqa: E402
import swing  # noqa: E402
from test_verify import guess_counts  # noqa: E402

RACK = r"(bearing\.\w+|bracket\.\w+\.\w+\.\w+|brace\.\w+\.0\.plate|unit\.\w+\.(lever|case|web|hook\.\d\.claw)|lug\.\d\.foot)(\.|$)(?!bolt)"      # a rack's, by name
LAUNCHER = r"(adapter|launcher\.\w+\.nose|launcher\.\w+\.rail|launcher\.\w+\.(?:block|catch\.\S*?\d))(?:\.(?:fore|aft|tip|near|far|lip|-?\d+))*$"      # the twin launcher's
JAMMER = r"(fin\.\w+|shoe|blade\.\d|clip\.\d|aft\.foot|door\.\d\.bolt\.\d\.-?1\.foot)\.(?:edge\.|near|far|a$|b$|\d+\.\d+$)"      # a jammer pod's
TANK = r"((?:fin|boss)\.\w+?_\w+?(?:\.\d)?)\.(?:edge|near|far)"      # a drop tank's
TRIPLE = r"(rail\.\w+\.(?:bar\.\w+|cap|tail|tail\.housing|clamp\.\d)|frame\.(?:forward|after)|box\.(?:fore|aft))\.(?:edge|near|far|tip|fore|aft|end|front|back|\d+\.\d+$)"      # a triple launcher's
PROBE = r"(front|saddle|lid|ledge\.\w+|wall\.\w+|leg\.\w+|clamp\.\w+)\.(?:(?:fore|aft)\.)?(?:edge|near|far)"      # a refuelling probe's
SOLID = ("spider", "ear", "base", "root", "leaf", "web", "bracket", "cheek", "tab", "pad")      # pieces closed on their own


class Facts(unittest.TestCase):
	def test_every_guess_is_in_the_ledger(self):
		self.assertEqual(guess_counts(forms.FACTS), {k: n for k, (n, _) in check.GUESSES.items()})

	def test_no_finish_is_mostly_metallic(self):
		# the engine gives a store nothing to mirror: one mostly metallic draws black
		for name, (_, metal) in finishes.SURFACES.items():
			self.assertLessEqual(metal, 0.5, name)

	def test_no_key_repeats(self):
		def once(pairs):
			keys = [k for k, _ in pairs]
			self.assertEqual(len(keys), len(set(keys)), [k for k in keys if keys.count(k) > 1])
			return dict(pairs)
		for name in ("facts.json", "references.json"):
			json.loads((HERE / name).read_text(), object_pairs_hook=once)

	def test_every_source_named_is_in_the_manifest(self):
		held = {r["id"] for r in json.loads((HERE / "references.json").read_text())["references"]}

		def named(node):
			if isinstance(node, dict):
				return ({node["source"]} if isinstance(node.get("source"), str) else set()).union(*(named(v) for v in node.values()))
			return set()
		self.assertEqual(named(forms.FACTS) - held - {"photo match", "layout"}, set())


class Shapes(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.models = {kind: cluster.build(kind) for kind in ("cbu87", "cbu105")} | {"alq184": jammer.build("alq184"), "lau105": launcher.build("lau105"), "ter9a": rack.build("ter9a"), "suu25": dispenser.build("suu25"), "luu2": dispenser.build("luu2"), "tank600": tank.build("tank600"), "lau88": triple.build("lau88"), "probe": probe.build("probe")}

	def test_every_finish_has_its_colour(self):
		for kind, m in self.models.items():
			self.assertEqual({f for p in m.parts.values() for f in p.finishes} - set(finishes.FINISHES), set(), kind)

	def test_the_plates_are_closed_and_face_out(self):
		for kind, m in self.models.items():
			if kind in dispenser.KINDS:      # judged by its own test
				continue
			volumes = {}
			for part in m.parts.values():
				v = np.asarray(part.vertices)
				for face, island in zip(part.faces, part.islands):
					words = island.split(".")
					if kind not in cluster.KINDS:
						by = PROBE if kind in probe.KINDS else TRIPLE if kind in triple.KINDS else TANK if kind in tank.KINDS else JAMMER if kind in jammer.KINDS else RACK if kind in rack.KINDS else LAUNCHER
						if not re.match(by, island) or "bolt" in words:
							continue
						key = re.match(by, island)[1]
					else:
						if words[0] not in SOLID or words[1] in ("bolt", "end") or {"pin", "bolt"} & set(words):
							continue
						key = re.split(r"\.(edge|near|far|fore|aft)\b", island)[0]
					for k in range(1, len(face) - 1):
						a, b, c = v[face[0]], v[face[k]], v[face[k + 1]]
						volumes.setdefault(key, []).append((a, b, c))
			self.assertGreater(len(volumes), 10 if kind in launcher.KINDS + jammer.KINDS + probe.KINDS + tank.KINDS else 20, kind)
			for key, t in volumes.items():
				t = np.array(t)
				t = t - t.mean((0, 1))
				self.assertGreater(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6, 0.001, f"{kind} {key}")
				area = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]).sum(0) / 2      # nothing left open
				self.assertLess(np.linalg.norm(area), 0.02, f"{kind} {key}")

	def test_no_two_faces_lie_on_the_same_corners(self):
		# joining what meets would drop one of them, and the build refuses to
		for kind, m in self.models.items():
			for node, part in m.parts.items():
				places = np.asarray(part.vertices, float)
				p = np.round(places * forms.INCH / 2e-5).astype(int)
				seen, twice, whole = set(), {}, 0.0
				for face, island in zip(part.faces, part.islands):
					corners = frozenset(map(tuple, p[list(face)]))
					v = places[list(face)] - places[face[0]]
					area = np.linalg.norm(np.cross(v[1:-1], v[2:]).sum(0)) / 2
					whole += area
					if len(corners) > 2 and corners in seen:
						twice[island] = twice.get(island, 0) + area
					seen.add(corners)
				self.assertLess(sum(twice.values()) / whole, 5e-5, f"{kind} {node} {twice}")

	def test_a_refuelling_probe_fits_the_jets_receptacle(self):
		jet = json.loads((HERE.parent / "a10/facts.json").read_text())["fittings"]["receptacle"]
		plug, (station, _, lean, _) = probe.P["plug"], jet["wall"]
		self.assertLess(plug["wide"][0], jet["socket"])
		self.assertEqual(plug["lean"], lean)
		self.assertLess(abs(plug["socket"][0] - station), 1.0)
		for x, wide in jet["outline"]:      # its side plates' feet stand on the skin, outside the opening
			if x >= probe.P["plate"]["low"][0]:
				self.assertGreater(probe.half(x, probe.skin(x)), wide, x)

	def test_the_room_under_a_pylon_is_the_jets(self):
		pylon = json.loads((HERE.parent / "a10/facts.json").read_text())["pylons"]["rack"]
		self.assertEqual(forms.ROOM, pylon["gap"])

	def test_a_drop_tank_hangs_clear_of_the_pylon(self):
		# only its lugs and its fuel joint reach the pylon's foot, and nothing but its lugs passes it
		part = self.models["tank600"].parts["body"]
		v = np.asarray(part.vertices, float)
		for face, island in zip(part.faces, part.islands):
			word, high = island.split(".")[0], v[list(face), 2].max()
			if word != "lug":
				self.assertLess(high, tank.MOUNT + forms.ROOM - (0.02 if word == "coupling" else 1.0), island)

	def test_a_drop_tank_goes_to_its_own_frame_and_back(self):
		v = np.random.default_rng(1).uniform(-50, 300, (40, 3))
		self.assertLess(np.abs(tank.hung(tank.hung(v), back=True) - v).max(), 1e-9)
		self.assertGreater(tank.hung([0.0, 0, 0])[2], tank.hung([tank.LENGTH, 0, 0])[2])      # its nose the higher end

	def test_a_jammer_pod_is_whole_round_its_tube(self):
		# cut across anywhere, a line from outside meets its skin before its axis: under the box, the canoes and the tube between them
		v = np.asarray(self.models["alq184"].parts["body"].vertices, float)
		faces = np.array([[face[0], face[k], face[k + 1]] for face in self.models["alq184"].parts["body"].faces for k in range(1, len(face) - 1)])
		t = v[faces]
		normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		for station in np.linspace(1.5, jammer.LENGTH - 1.5, 60):
			for turn in np.radians(np.arange(3, 360, 7)):
				eye, way = np.array([station + 0.013, 40 * np.sin(turn), 40 * np.cos(turn)]), -np.array([0, np.sin(turn), np.cos(turn)])
				a, b, c = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
				h = np.cross(way, c)
				d = np.einsum("ij,ij->i", b, h)
				with np.errstate(divide="ignore", invalid="ignore"):
					u = np.einsum("ij,ij->i", eye - a, h) / d
					q = np.cross(eye - a, b)
					w, far = q @ way / d, np.einsum("ij,ij->i", c, q) / d
				met = (np.abs(d) > 1e-12) & (u >= -1e-9) & (w >= -1e-9) & (u + w <= 1 + 1e-9) & (far > 0)
				self.assertTrue(met.any(), f"open at {station:.1f} in, {np.degrees(turn):.0f} degrees")
				first = np.argmin(np.where(met, far, np.inf))
				self.assertLess(normal[first] @ way, 0, f"its inside seen at {station:.1f} in, {np.degrees(turn):.0f} degrees")
				self.assertLess(far[first], 40 - 0.5, f"through to its axis at {station:.1f} in, {np.degrees(turn):.0f} degrees")

	def test_a_flare_has_room_in_its_tube(self):
		# each of the eight in the dispenser lies inside its own tube's bore, clear of the fingers that hold it but under their tips
		m = self.models["suu25"]
		body = np.asarray(m.parts["body"].vertices, float)
		bodies = {k: np.asarray(p.vertices, float) for k, p in m.parts.items() if k.startswith("flare_")}
		self.assertEqual(len(bodies), 8)
		for node, v in bodies.items():
			side = np.array(dispenser.TUBES[node.split("_", 2)[2]]) * dispenser.D["tubes"]["out"]
			self.assertLess(np.hypot(*(v[:, 1:] - side).T).max(), dispenser.D["tubes"]["bore"], node)
			near = body[(np.abs(body[:, 0] - v[:, 0].max()) < 1.0) & (np.hypot(*(body[:, 1:] - side).T) < dispenser.D["flare"]["rim"][0])]
			if "aft" in node:
				self.assertGreater(len(near), 0, f"nothing holds {node}")
				self.assertGreater(near[:, 0].min(), v[:, 0].max(), f"{node} runs into what holds it")

	def test_a_flares_canopy_hangs_square_behind_it(self):
		p = np.asarray(self.models["luu2"].parts["parachute"].vertices, float)
		self.assertAlmostEqual(np.abs(p[:, 1]).max(), np.abs(p[:, 2]).max(), delta=0.2)
		self.assertGreater(p[:, 0].min(), 20)

	def test_a_racks_pads_close_clear(self):
		for node, drive, first, last in swing.drives("ter9a", self.models["ter9a"]):
			self.assertEqual(dict(swing.contacts(self.models["ter9a"], node, drive, 5, first=first, last=last)), {}, node)

	def test_a_racks_pads_lie_on_every_store_it_takes(self):
		m, pad = self.models["ter9a"], rack.A["pad"]
		first, last = rack.value(rack.FACTS["rack"]["ter9a"]["stores"])
		for side in rack.SIDES:
			own = rack.Unit(side)
			for across in np.linspace(first, last, 5):      # half inches between its keys too
				placed = look.posed(m, {f"braces.{side}": across * forms.INCH})
				axis = own.at(0, rack.A["crown"] + across / 2)
				for word in ("inner", "outer"):
					p = placed[f"pads_{side}_{word}"]
					off = np.hypot((p - axis) @ own.down, (p - axis) @ own.across).min() - across / 2
					self.assertAlmostEqual(off, 0, delta=0.05, msg=f"{side} {word} pads on {across} in")

	def test_a_sidewinder_hangs_clear_of_its_launcher(self):
		# a round's bare body, 5 in across, from its place on either rail
		m = self.models["lau105"]
		p = launcher.points("lau105", lambda v: np.asarray(v, float), lambda v: np.asarray(v, float) / np.linalg.norm(v))
		v = np.asarray(m.parts["body"].vertices)
		for side, seat in p["seats"].items():
			off = v - (seat["top"] - 2.5 * seat["up"])
			along = off @ -seat["forward"]
			near = np.linalg.norm(off - np.outer(off @ seat["forward"], seat["forward"]), axis=1)[(along > -63) & (along < 45)]
			self.assertGreater(near.min(), 2.5, side)
			self.assertLess(near.min(), 3.0, side)

	def test_three_mavericks_hang_clear(self):
		# each round's bare body, 12 in across, clear of the launcher but for the plug that stands in its base; and each one's fins,
		# 45 degrees between its top and its sides and 14.2 in from its axis to their tips, clear of the next round's
		p = triple.points("lau88", lambda v: np.asarray(v, float), lambda v: np.asarray(v, float) / np.linalg.norm(v))
		m = self.models["lau88"].parts["body"]
		v = np.asarray(m.vertices, float)
		plug = {i for f, island in zip(m.faces, m.islands) if re.search(r"\.tail\.(shell|plug|collar|housing)", island) for i in f}
		rest = np.array([i for i in range(len(v)) if i not in plug])
		tips = {}
		for side, seat in p["seats"].items():
			axis = seat["top"] - triple.MOUNT[1] * seat["up"]
			off = v[rest] - axis
			along = off @ -seat["forward"] + triple.MOUNT[0]
			near = np.linalg.norm(off - np.outer(off @ seat["forward"], seat["forward"]), axis=1)[(along > 0) & (along < 97.7)]
			self.assertGreater(near.min(), 6.02, side)
			self.assertLess(near.min(), 6.3, side)
			across = np.cross(seat["up"], seat["forward"])
			tips[side] = [(axis + r * way)[1:] for way in ((seat["up"] * a + across * b) / 2 ** 0.5 for a in (1, -1) for b in (1, -1)) for r in np.linspace(5, 14.2, 40)]
		for side in ("left", "right"):
			gap = np.linalg.norm(np.array(tips[side])[:, None] - np.array(tips["centre"])[None], axis=2).min()
			self.assertGreater(gap, 1.5, side)

	def test_the_fins_swing_clear(self):
		for kind, m in self.models.items():
			if kind not in cluster.KINDS:
				continue
			self.assertEqual(dict(swing.contacts(m, "fin_upper_left", "open", 10)), {}, kind)

	def test_a_fin_too_long_is_caught(self):
		m, was = None, cluster.GUIDED["fin"]
		try:
			cluster.GUIDED["fin"] = was | {"sweep": 13.9}
			m = cluster.build("cbu105")
		finally:
			cluster.GUIDED["fin"] = was
		self.assertTrue(swing.contacts(m, "fin_upper_left", "open", 10))


if __name__ == "__main__":
	unittest.main()
