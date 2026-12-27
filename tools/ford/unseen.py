# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Which of the ship's triangles show to the open air, however she stands: build.py's clean_up() leaves out those
that never do. ../shown.py looks (Blender traces it), in one way of standing after another, each time at what has not
shown yet; with a cache folder, a ship looked at before is not looked at again.

usage: python3 -I unseen.py IN.npz OUT.npy [CACHE]
IN: stands (S, T, 3, 3), her triangles' corners each way she stands, x forward, y up, z to starboard; asked (T,), the
triangles asked about; solid (T,), those a line of sight stops at. OUT: (T,), the asked ones that show."""
import math, sys, tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]
import sheets  # noqa: E402
import shown  # noqa: E402

FAR = 400.0   # metres a line must go to be in the open: she is hollow, and 333 m long
BATCH = 100000   # triangles looked at in one go: Cycles holds about 190 bytes a texel


def look(stands, asked, solid, folder=None, tell=print):
	out = np.zeros(len(asked), bool)
	for k, places in enumerate(stands):
		left = np.flatnonzero(asked & ~out)
		for some in np.array_split(left, math.ceil(len(left) / BATCH) or 1):
			now = np.zeros(len(asked), bool)
			now[some] = True
			out |= shown.looked(places, now, solid, folder, FAR)
		tell(f"unseen: {int((asked & ~out).sum())} of {int(asked.sum())} left, standing {k + 1} of {len(stands)}", flush=True)
	return shown.ringed(stands[0], out | ~asked) & asked


def main():
	source, target, *cache = sys.argv[1:]
	given = np.load(source)
	arrays = [given[k] for k in ("stands", "asked", "solid")]
	key = sheets.digest(*(Path(m.__file__).read_bytes() for m in (sys.modules[__name__], shown, sheets)), (HERE.parent / "occlude.py").read_bytes(), *(a.tobytes() for a in arrays))
	with tempfile.TemporaryDirectory(dir=Path(target).resolve().parent) as folder:
		np.save(target, sheets.kept(cache[0] if cache else None, "unseen", key, lambda: look(*arrays, folder)))


if __name__ == "__main__":
	main()
