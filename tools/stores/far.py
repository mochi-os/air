# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A store's distant model, by the F/A-18C's scripts: this cuts its faces, coloured by its own paint, and the closed solid that a
# flood from outside leaves of it, which ../fa18c/decimate.py shapes the model from and ../fa18c/farcheck.py holds to the store.
# Collapsed as it is, a store breaks into shards: it is hundreds of open panels. NAME.glb is a build before its pictures are
# packed, and NAME is what the game calls it.
#
#   python3 -I far.py NAME.glb PARTS.glb
#   blender -b --factory-startup --python-exit-code 1 -P ../fa18c/decimate.py -- PARTS.glb FAR.glb
#   python3 -I ../fa18c/farcheck.py … --rounds FAR.glb NAME.glb
import importlib.util
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("stages", HERE.parent / "fa18c" / "stages.py")
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)

GRID = 0.012     # metres: a sheet fin is a cell or two thick, and a body two dozen across
SHARE = 1 / 40     # of its width, where that is more: a tank's


def main(source, target):
	name, model = Path(source).stem, stages.mod.Model(source)
	shown = stages.posed(model, {}, {}, stages.atlases(source))
	tris, colours = stages.joined([(t, c) for _, t, c, _, _ in shown])
	grid = round(max(GRID, float(np.sort(np.ptp(tris.reshape(-1, 3), 0))[1]) * SHARE), 4)
	mine = stages.exterior(tris, grid)
	solid = stages.hull(tris, grid)
	stages.write(target, {name: (tris[mine], colours[mine]), f"{name} solid {grid}": (solid, np.full((len(solid), 3, 3), 0.5, np.float32))})
	print(f"far: {name}: {mine.sum()} of {len(mine)} triangles face the outside; a solid of {len(solid)} on a grid of {grid} m, {stages.volume(solid):.3f} cubic metres")


if __name__ == "__main__":
	main(*sys.argv[1:3])
