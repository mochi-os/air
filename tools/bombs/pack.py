# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs a build of a bomb, a rocket or its pod (../rockets), a twin rack (../racks) or a targeting pod (../pods) for the game, the last step on a build:

- Each part is drawn in one call: a weapon's finishes (paint, brass, metal) all read the one atlas, its colour, its surface and
  its relief, and differ in nothing but their names, by which the build and its checks tell them apart. Glass alone keeps its
  name, by which the game knows it.
- A part is drawn on its front only, unless the back of some face of it can be seen (seen.py finds them).
- The pictures in KTX2, which stay compressed on the graphics card, and the geometry meshopt-compressed, unquantised.

The packed file is then decoded as the game decodes it and held to the build, by the F/A-18C's comparison (../fa18c/pack.py): every
triangle, in its place in its part, with its normals and its place on the atlas; every part where it was; and each
picture (../a10/pack.py). Any difference is printed and fails the run. Keep the build: the checks and the distant models read it.

usage: python3 -B pack.py BUILD.glb BUILD.json GAME.glb [QUALITY] [--seen SEEN.json]
QUALITY, 1 to 10, is how closely the pictures are kept (5: at 3 the bombs' rough coating is lost a little); SEEN.json is seen.py's answer for this build, if already asked."""
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path.insert(0, str(TOOLS))


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


hornet = load("hornet_pack", TOOLS / "fa18c" / "pack.py")
warthog = load("warthog_pack", TOOLS / "a10" / "pack.py")
ford = hornet.ford
FRONT, BOTH = "paint", "sheet"     # what the paints are called once joined: drawn on the front, and on both sides
GLASS = {"glass", "infrared"}     # the finishes the game draws as glass (GLASS in web/src/game/model.ts), which wear no picture
QUALITY = 5


def asked(build, points):
	"""seen.py's answer for a build."""
	with tempfile.TemporaryDirectory() as folder:
		out = Path(folder) / "seen.json"
		subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE / "seen.py"), "--", str(build), str(points), str(out)], check=True, stdout=subprocess.DEVNULL)
		return json.loads(out.read_text())


def paint(gltf, both, node, m):
	# How a part's paint is drawn, for the F/A-18C's packer: on both sides only where the part's back can be seen
	return hornet.look(gltf, gltf["materials"][m]), node in both, "null" if node in both else None


def joined(data, both):
	"""A model with each part's finishes drawn as one."""
	gltf, binary = ford.read(hornet.merge(data, set(), both))
	for m in gltf["materials"]:
		if m["name"] not in GLASS:
			m["name"] = BOTH if m.get("doubleSided") else FRONT
	return ford.write(gltf, binary)


def placed(build, game):
	"""The parts that stand elsewhere, or hang from another, than in the build."""
	def stands(gltf):
		parent, _ = ford.tree(gltf)
		return {n["name"]: (gltf["nodes"][parent[i]].get("name") if i in parent else None, ford.local(n)) for i, n in enumerate(gltf["nodes"]) if "name" in n}
	was, now = stands(build), stands(game)
	return [f"{name}: missing" for name in was if name not in now] + [f"{name}: moved, or hangs from another part" for name, (above, at) in was.items()
		if name in now and (now[name][0] != above or not np.allclose(now[name][1], at, atol=1e-6))]


def glazed(build, game):
	"""The parts that wear another glass than in the build, or none."""
	def worn(gltf):
		return {n["name"]: {gltf["materials"][p["material"]]["name"] for p in gltf["meshes"][n["mesh"]]["primitives"]} & GLASS for n in gltf["nodes"] if "mesh" in n}
	was, now = worn(build), worn(game)
	return [f"{name}: its glass {', '.join(sorted(glass)) or 'none'} became {', '.join(sorted(now[name])) or 'none'}" for name, glass in was.items() if name in now and now[name] != glass]


def pack(build, points, out, quality=QUALITY, seen=None):
	"""Packs a build; answers what is wrong with the packed file."""
	source = build.read_bytes()
	gltf, _ = ford.read(source)
	both = set(asked(build, points) if seen is None else seen)
	joints = json.loads(points.read_text())["joints"]
	hornet.KEEP, hornet.NAMED, hornet.paint = tuple(n["name"] for n in gltf["nodes"] if "mesh" in n), re.compile("(?!)"), paint     # every part by itself, and no finish apart
	hornet.IMAGES = {image["name"]: "uastc" for image in gltf["images"]}     # every sheet carries lettering, fine lines or a number a channel
	hornet.packed(joined(source, both), out, quality)
	problems = hornet.compare(source, ford.plain(out), set(joints), both) + placed(gltf, ford.read(out.read_bytes())[0]) + pictures(build, out)
	problems += glazed(gltf, ford.read(out.read_bytes())[0])
	game, parts = out.read_bytes(), sum("mesh" in n for n in gltf["nodes"])
	if ford.draws(game) != parts:
		problems.append(f"{ford.draws(game)} draws for its {parts} parts")
	print(f"{build.stem}: {len(source) / 1e6:.2f} -> {len(game) / 1e6:.2f} MB, draws {ford.draws(source)} -> {ford.draws(game)}, "
		f"both sides drawn of {', '.join(sorted(both)) or 'nothing'}, {len(problems)} findings")
	return problems


def pictures(build, game):
	"""What is wrong with the packed pictures, each held to the build's: the packed model's by its own paints, each of which stands for every finish of the build's."""
	with tempfile.TemporaryDirectory() as folder:
		gltf, binary = ford.read(build.read_bytes())
		names = {m["name"] for m in ford.read(game.read_bytes())[0]["materials"]} - GLASS
		painted = next(m for m in gltf["materials"] if m["name"] not in GLASS)
		gltf["materials"] = [{**painted, "name": name} for name in sorted(names)]
		plain = Path(folder) / "build.glb"
		plain.write_bytes(ford.write(gltf, binary))
		return warthog.pictures(plain, game)


def install(points, out):
	"""Puts the build's points file beside the packed model, keeping the sizes its distant stages stand in below, which claude/scripts/air/stagemeasure.py measured into the last one: measure them again after changing a model or a distant one. A pod that takes more than one kind of rocket (`loads`) gets a file for each of the others too, KIND-LOAD-new.json, with that load's tubes: the game hangs it as a kind of its own on the same model."""
	document = json.loads(points.read_text())
	files, plain = {out.with_suffix(".json"): document}, {key: value for key, value in document["points"].items() if key != "loads"}
	for load, own in document["points"].get("loads", {}).items():
		files[out.with_name(f"{out.stem.removesuffix('-new')}-{load}{'-new' if out.stem.endswith('-new') else ''}.json")] = {**document, "points": {**plain, **own}}
	for beside, document in files.items():
		stages = json.loads(beside.read_text()).get("stages") if beside.exists() else None
		beside.write_text(json.dumps({**document, **({"stages": stages} if stages else {})}, indent="\t") + "\n")


def main():
	words = sys.argv[1:]
	seen = None
	if "--seen" in words:
		at = words.index("--seen")
		seen = json.loads(Path(words[at + 1]).read_text())
		del words[at:at + 2]
	build, points, out = (Path(a).resolve() for a in words[:3])
	problems = pack(build, points, out, int(words[3]) if len(words) > 3 else QUALITY, seen)
	for p in problems:
		print("FAIL", p)
	if not problems:
		install(points, out)
	sys.exit(1 if problems else 0)


if __name__ == "__main__":
	main()
