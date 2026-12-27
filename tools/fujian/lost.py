# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Whether the clean-up (thin.py) took anything that shows: the shape as it was before it and the built model, seen from all round in several
# poses by lines a few centimetres apart (../type45/lost.py, which Blender runs), along other directions than thin.py looks. Nets and glass are left out of both, as they are looked through.
#
# usage: python3 -B lost.py MODEL.glb [POSE ...]     # the poses' numbers in thin.POSES: all of them, if none is given
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE, HERE.parent, HERE.parent / "verify")]
import arms  # noqa: E402
import atlas  # noqa: E402
import model as verify  # noqa: E402
import points  # noqa: E402
import shape  # noqa: E402
import thin  # noqa: E402

CLEAR = ("glass", "net")


def main():
	layout = shape.load()
	soup, joints, failed = atlas.gather(layout), points.joints(layout, arms.mounts(layout)), 0
	opaque = ~np.isin(np.array(soup.wears), CLEAR)
	whole = SimpleNamespace(places=soup.places[opaque], node=np.array(soup.node)[opaque].tolist(), nodes=soup.nodes)
	source = np.array(soup.source)[opaque]
	model = verify.Model(sys.argv[1])
	names = {material for mesh in model.meshes for _, material in mesh}
	assert set(CLEAR) <= names, f"no {CLEAR} among {names}"
	parts = model.parts(materials=names - set(CLEAR))
	built = SimpleNamespace(places=np.concatenate(list(parts.values())), node=[n for n, t in parts.items() for _ in t], nodes=soup.nodes)
	print(f"{len(whole.node)} triangles before, {len(built.node)} after", flush=True)
	for pose in [thin.POSES[int(n)] for n in sys.argv[2:]] or thin.POSES:
		both = [thin.standing(s, pose, joints) for s in (whole, built)]
		lumps = thin.looking.gathered(thin.looking.compared(*both, folder=os.environ.get("TMPDIR")))
		failed += len(lumps)
		print(f"{'FAIL' if lumps else 'ok  '} turned {pose[0]} degrees: {len(lumps)} places lost", flush=True)
		middles = both[0].mean(1)
		for count, middle in lumps[:40]:
			print(f"  {count} lines round {middle}: {source[np.linalg.norm(middles - middle, axis=1).argmin()]}", flush=True)
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
