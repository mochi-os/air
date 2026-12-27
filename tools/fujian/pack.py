# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Packs a build of the Fujian for the game, by the Ford's tool (../ford/pack.py): the parts that never move drawn as one, a call a paint; the images in
# KTX2; the geometry meshopt-compressed; then decoded by the game's own decoder and compared with the build triangle by triangle. Her fixed flight deck
# takes a node of its own first, `deck`, which the engine keeps drawing at every range (engine.ts, CARRIER_KEEP) and the distant model leaves out.
#
# usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [--work DIR]
# (DIR as the Ford's: inside the project, outside tools/)
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ford_pack", HERE.parent / "ford" / "pack.py")
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)

KEEP = ("deck",)
# The sheets whose colour ETC1S would spoil: figures and lines, which its 4x4 blocks smear, and flat paint, which its coarser colours leave in bluish and
# yellowish patches with straight edges. Hers are all one or the other
LETTERED = ("deck", "hull", "sides", "island", "fittings", "gear")
# How closely UASTC images are kept, 1 to 10 (../texswap.py): None is the encoder's own
QUALITY = 3
SHIPPED = HERE.parent.parent / "web" / "src" / "assets" / "fujian.json"   # what the game reads: with -new to its name until she is released


def uastc(name):
	# Whether an image is encoded UASTC: a colour ETC1S would spoil, a relief, or a surface map, whose three channels it would move together
	return name in LETTERED or name.endswith(("_normal", "_surface"))


def measured(shipped):
	# The size on screen each distant stage stands in below, as claude/scripts/air/stagemeasure.py wrote it into the file the game reads; none before
	# the first measurement
	found = next((p for p in (shipped, shipped.with_name(f"{shipped.stem}-new.json")) if p.exists()), None)
	return json.loads(found.read_text()).get("stages") if found else None


def carried(ship, shipped):
	# A new build's file with the sizes measured on the last one, which stand until they are measured again
	stages, text = measured(shipped), ship.read_text()
	document = json.loads(text)
	if stages and "stages" not in document:
		text = text.rstrip().removesuffix("}").rstrip() + f',\n "stages": {json.dumps(stages)}\n}}\n'
		assert json.loads(text) == {**document, "stages": stages}
		ship.write_text(text)
	return stages


def decked(data):
	# The build with what the fixed hull wears of the deck's sheet on a node of its own
	gltf, binary = ford.read(data)
	assert not any(n.get("name") == "deck" for n in gltf["nodes"]), "it has a deck already"
	i = next(i for i, n in enumerate(gltf["nodes"]) if n.get("name") == "hull")
	mesh = gltf["meshes"][gltf["nodes"][i]["mesh"]]
	sheet = next(k for k, m in enumerate(gltf["materials"]) if m["name"] == "deck")
	mine = [p for p in mesh["primitives"] if p.get("material") == sheet]
	assert mine and len(mine) < len(mesh["primitives"]), "the hull wears no deck"
	mesh["primitives"] = [p for p in mesh["primitives"] if p.get("material") != sheet]
	gltf["meshes"].append({"name": "deck", "primitives": mine})
	gltf["nodes"].append({"name": "deck", "mesh": len(gltf["meshes"]) - 1, **{k: v for k, v in gltf["nodes"][i].items() if k in ("translation", "rotation", "scale", "matrix")}})
	gltf["scenes"][gltf.get("scene", 0)]["nodes"].append(len(gltf["nodes"]) - 1)
	return ford.write(gltf, binary)


def main():
	args = sys.argv[1:]
	work = Path(args[args.index("--work") + 1] if "--work" in args else ford.WORK / "fujian").resolve()
	source, ship, out = [Path(a).resolve() for a in args[:3]]
	work.mkdir(parents=True, exist_ok=True)
	joints = set(json.loads(ship.read_text())["joints"])
	build = decked(source.read_bytes())
	(work / "merged.glb").write_bytes(ford.merge(build, joints, KEEP))
	gltf, _ = ford.read((work / "merged.glb").read_bytes())
	fine = ",".join(str(i) for i, image in enumerate(gltf.get("images", [])) if uastc(image["name"]))
	subprocess.run([sys.executable, "-I", str(HERE.parent / "texswap.py"), str(work / "merged.glb"), str(work / "ktx.glb"), "etc1s", *([fine] if fine or QUALITY else []), *([str(QUALITY)] if QUALITY else [])], check=True)
	ford.sandboxed([str(ford.GLTFPACK), "-i", str(work / "ktx.glb"), "-o", str(work / "packed.glb"), "-cc", "-noq", "-kn", "-km", "-ke"])
	game = ford.names((work / "packed.glb").read_bytes())
	partial = out.with_suffix(".partial")
	partial.write_bytes(game)
	problems = ford.compare(build, ford.plain(partial), joints, KEEP)
	for p in problems:
		print("FAIL", p)
	print(f"pack: {len(build) / 1e6:.2f} -> {len(game) / 1e6:.2f} MB, draws {ford.draws(build)} -> {ford.draws(game)}, {len(problems)} findings")
	if problems:
		partial.unlink()
		return 1
	partial.replace(out)
	return 0


if __name__ == "__main__":
	if main():
		sys.exit(1)
	kept = carried(Path(sys.argv[2]), SHIPPED)   # (not in main(), which ../wales/pack.py runs for a ship of her own)
	print(f"the sizes measured on the last build kept, {kept}: measure them again with claude/scripts/air/stagemeasure.py" if kept else "no distant stage measured yet")
