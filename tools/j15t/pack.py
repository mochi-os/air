# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Packs a build for the game with the F/A-18C's encoders and comparison (../fa18c/pack.py): the pictures in KTX2, which stay
# compressed on the graphics card, and the jet's geometry meshopt-compressed, unquantised. No part is moved or merged. The jet
# is then decoded as the game decodes it and held to the build, triangle by triangle, at rest and flexed; any difference is
# printed and fails the run. The cockpit and the missiles have their pictures alone packed. Keep the builds: the checks and the
# distant stages read them.
#
# usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [--compare]   (the jet; --compare holds a GAME.glb made before to its build)
#        python3 -I pack.py OUT.glb GAME.glb                        (its cockpit, or a missile)
import importlib.util, json, re, sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import texswap

QUALITY = 3     # how closely the pictures are kept, 1 to 10


def paint(gltf, node, m):
	# How a part's paint is drawn: as the build has it, where the F/A-18C's draws all it sees through on both sides
	material = gltf["materials"][m]
	both = bool(material.get("doubleSided"))
	return hornet.look(gltf, material), both, json.dumps(material.get("extras", {}).get("lining")) if both else None


def placed(ford, build, game):
	# The parts that stand elsewhere, or hang from another, than in the build: the comparison holds each part's faces in its own
	# frame, and the places of the joints alone
	def stands(gltf):
		parent, _ = ford.tree(gltf)
		return {n["name"]: (gltf["nodes"][parent[i]].get("name") if i in parent else None, ford.local(n)) for i, n in enumerate(gltf["nodes"]) if "name" in n}
	was, now = stands(build), stands(game)
	return [f"{name}: missing" for name in was if name not in now] + [f"{name}: moved, or hangs from another part" for name, (above, at) in was.items()
		if name in now and (now[name][0] != above or not hornet.np.allclose(now[name][1], at, atol=1e-6))]


def jet(build, points, out, only):
	global hornet
	spec = importlib.util.spec_from_file_location("hornet_pack", TOOLS / "fa18c" / "pack.py")
	hornet = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(hornet)
	ford, source, joints = hornet.ford, build.read_bytes(), set(json.loads(points.read_text())["joints"])
	gltf = ford.read(source)[0]
	fixed = [n["name"] for n in gltf["nodes"] if "mesh" in n and n["name"] not in joints]     # each a node of its own still, where the F/A-18C's join what carries them
	hornet.KEEP, hornet.NAMED, hornet.paint = tuple(fixed), re.compile(".*"), lambda gltf, backs, node, m: paint(gltf, node, m)     # a paint is itself, by its name
	hornet.IMAGES = {image["name"]: "uastc" for image in gltf["images"]}     # every sheet carries lettering, fine lines or a number a channel
	if not only:
		hornet.packed(source, out, QUALITY)
	problems = hornet.compare(source, ford.plain(out), joints, {}) + placed(ford, gltf, ford.read(out.read_bytes())[0])
	print(*[f"FAIL {p}" for p in problems], sep="\n", end="\n" if problems else "")
	game = out.read_bytes()
	print(f"{len(source) / 1e6:.2f} -> {len(game) / 1e6:.2f} MB, draws {ford.draws(source)} -> {ford.draws(game)}, {len(problems)} findings")
	return bool(problems)


def pictures(build, out):
	texswap.MIN = 0     # the small ones too: the card holds a JPEG unpacked whatever its size in the file
	js, _ = texswap.load_glb(build)
	texswap.swap(str(build), str(out), "uastc", set(range(len(js["images"]))), QUALITY)
	return False


if __name__ == "__main__":
	files = [Path(a).resolve() for a in sys.argv[1:] if not a.startswith("--")]
	if [f.suffix for f in files] not in ([".glb", ".json", ".glb"], [".glb", ".glb"]):
		sys.exit("usage: pack.py OUT.glb [OUT.json] GAME.glb [--compare]")
	sys.exit(jet(*files, "--compare" in sys.argv) if len(files) == 3 else pictures(*files))
