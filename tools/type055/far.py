# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Type 055's distant model, drawn in place of the whole ship once she is small
# on screen, by the Ford's tool (../ford/far.py): every part at rest carried into
# one mesh, each corner coloured by its paint, simplified and compressed, and its
# extent held to the build's within a pixel at the nearest it is drawn.
#
# usage: python3 -I far.py OUT.glb OUT.json FAR.glb [--ratio R] [--work DIR]
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ford"))   # its far.py's own imports
spec = importlib.util.spec_from_file_location("ford_far", HERE.parent / "ford" / "far.py")
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)
pack = ford.pack
sys.path[:0] = [str(HERE), str(HERE.parent)]
import points  # noqa: E402

np = ford.np
verify = ford.verify

# Left out: the lid the engine copies, which lies out of sight inside the hull
ford.KEEP = re.compile(r"^cell_lid_")
RATIO = 0.1   # the share of the triangles kept: more, or a bound on how far simplifying moves a surface, measured no better in the game
ford.SKY = 0.25   # less of the sky's shade in the colours than the Ford's: at 0.4 her sides in the sun came out 2% dark
LENGTH = 180.0
DEEP, FACE, SKIN = 6.0, 0.25, 0.06   # how far behind a lid or a door the far model shows what lies there, how far out from its face its own faces stand, and how far in, metres: the missiles' tops begin close under a lid
# Until stagemeasure.py has measured where she swaps, the Ford's size on screen
ASSETS = HERE.parent.parent / "web" / "src" / "assets"


class Paint(ford.Paint):
	# The Ford's, its running sums kept every few texels only: a face takes the mean over a patch of them, and the five
	# large sheets' whole sums come to nearly 3 GB
	KEPT = 1024   # sums kept across a sheet

	def __init__(self, *given):
		super().__init__(*given)
		step = max(1, self.width // self.KEPT) if self.table is not None else 1
		if step > 1 and not (self.width % step or self.height % step):
			self.table = self.table[::step, ::step] / step ** 2
			self.width, self.height, self.reach = self.width // step, self.height // step, max(1, self.reach // step)


ford.Paint = Paint


def pixel():
	# Metres a pixel spans at the nearest the game draws the distant model
	stages = points.stages(ASSETS)
	return LENGTH / ((stages["far"] if stages else ford.LIMIT) * ford.MARGIN)


def shut(parts, boxes):
	# What lies under a shut lid, or behind a shut door, takes the colour of what shuts it. Simplified, a thing so small and
	# thin is gone, and the pale tops under the lids and the dark space behind the doors would show through instead. A box is
	# (low, high, axis, face): its corners, the axis it is shut across, and where on it the lid or the door lies, nearer the box's outer
	# side. Only what faces out of it is the lid's colour.
	# Returns how many corners each box recoloured
	at, colours = parts["positions"], np.array(parts["colours"])
	parts["colours"] = colours
	corners = at[parts["triangles"]]
	middle = corners.mean(1)
	across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
	paint = colours[parts["triangles"]].mean(1)
	done = []
	for low, high, axis, face in boxes:
		way = 1 if high[axis] - face < face - low[axis] else -1
		proud = (middle[:, axis] - face) * way
		within = ((middle > low) & (middle < high)).all(1) & (proud > -SKIN) & (proud < FACE) & (across[:, axis] * way > 0)
		weight = np.abs(across[within, axis])
		if not weight.sum():
			raise ValueError(f"nothing shuts the box at {low}, {high}")
		inside = ((at > low) & (at < high)).all(1)
		colours[inside] = (paint[within] * weight[:, None]).sum(0) / weight.sum()
		done.append(int(inside.sum()))
	return done


def openings(source, ship):
	# The boxes of her launch cells, and of her torpedo tubes behind their doors
	gltf, binary = pack.read(Path(source).read_bytes())
	worlds, boxes = ford.posed(source, ship), []

	def bounds(name, world=True):
		i = next(i for i, n in enumerate(gltf["nodes"]) if n.get("name") == name)
		at = np.concatenate([pack.accessor(gltf, binary, p["attributes"]["POSITION"]) for p in gltf["meshes"][gltf["nodes"][i]["mesh"]]["primitives"]]).astype(float)
		return ford.extent(at @ worlds[i][:3, :3].T + worlds[i][:3, 3] if world else at)

	for cell in ship["cells"]:
		lid = ship["lids"][cell["pattern"]]
		low, high = bounds(lid["node"], world=False)
		x, y, z = cell["position"]
		long_, wide = (high[0] - low[0]) / 2, (high[2] - low[2]) / 2
		boxes.append(((x - long_, y - DEEP, z - wide), (x + long_, y + 0.15, z + wide), 1, y))
	for name in ("torpedo_port", "torpedo_starboard"):
		low, high = bounds(name)
		side = 1 if low[2] > 0 else -1
		face = (low[2] + high[2]) / 2
		out, in_ = face + side * 0.5, face - side * DEEP
		boxes.append(((low[0], low[1], min(out, in_)), (high[0], high[1], max(out, in_)), 2, face))
	return boxes


def main():
	args = sys.argv[1:]
	ratio = float(args[args.index("--ratio") + 1]) if "--ratio" in args else RATIO
	work = Path(args[args.index("--work") + 1] if "--work" in args else pack.WORK / "type055").resolve()
	source, ship, out = [Path(a).resolve() for a in args[:3]]
	work.mkdir(parents=True, exist_ok=True)
	parts = ford.gather(source, json.loads(ship.read_text()), whole=True)
	recoloured = shut(parts, openings(source, json.loads(ship.read_text())))
	(work / "far-raw.glb").write_bytes(ford.model(parts))
	pack.sandboxed([str(pack.GLTFPACK), "-i", str(work / "far-raw.glb"), "-o", str(work / "far.glb"), "-cc", "-si", str(ratio)])
	made = pack.plain(work / "far.glb")
	problems = ford.check(parts, made, pixel())
	for p in problems:
		print("FAIL", p)
	gltf, _ = pack.read(made)
	triangles = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
	print(f"far: {len(parts['triangles'])} triangles -> {triangles}, {(work / 'far.glb').stat().st_size / 1e6:.2f} MB, a pixel {pixel():.1f} m, {len(problems)} findings, {len(recoloured)} openings shut over {sum(recoloured)} corners")
	if problems:
		return 1
	out.write_bytes((work / "far.glb").read_bytes())
	return 0


if __name__ == "__main__":
	sys.exit(main())
