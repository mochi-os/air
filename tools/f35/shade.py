# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's ambient occlusion, baked a band of rows at a time (occlude.py, which Blender runs): ../sheets.py's bakes a sheet whole,
# more memory than the skin's allows.
import subprocess
import tempfile
from pathlib import Path

import numpy as np

import sheets

BAND = 2**22        # texels baked at a time


def occlusion(soup, sizes, moving, reach, samples, folder=None, knobs=None, opened=None):
	# As sheets.occlusion: the key of, and a call that makes, the share of the sky each texel sees, 0..255 by sheet. knobs: {node: (its
	# place, its axis, from, to)} for those that turn far, in the engine's axes and radians: shaded over their whole travel. opened: what
	# shows only where the moving parts stand open, by triangle: in which pose (1, 2, ..., 0 for what does not), each pose's triangles that are
	# there, their places and normals, and how far off another shades them then, metres
	names = list(sizes)
	number = {n: i for i, n in enumerate(names)}
	arrays = {"places": soup.places.astype(np.float32), "normals": soup.normals.astype(np.float32), "uv": soup.uv.astype(np.float32), "sheet": np.array([number.get(w, -1) for w in soup.wears]),
		"moving": np.asarray(moving, bool), "sizes": np.array([sizes[n] for n in names]), "reach": np.float64(reach), "samples": np.int64(samples), "band": np.int64(BAND)}
	if knobs:
		order = {n: i for i, n in enumerate(sorted(knobs))}
		arrays["turn"] = np.array([order.get(n, -1) for n in soup.node])
		arrays["hinges"] = np.array([[*place, *axis, low, high] for place, axis, low, high in (knobs[n] for n in order)], float)
	if opened:
		bared, poses, near = opened
		arrays |= {"bared": np.asarray(bared, np.int64), "near": np.float64(near)}
		for g, (there, places, normals) in enumerate(poses, 1):
			arrays |= {f"there{g}": np.asarray(there, bool), f"standing{g}": places.astype(np.float32), f"facing{g}": normals.astype(np.float32)}
	script = Path(__file__).resolve().parent / "occlude.py"

	def bake():
		with tempfile.TemporaryDirectory(dir=folder) as place:
			source, target = Path(place) / "in.npz", Path(place) / "out.npz"
			np.savez(source, **arrays)
			subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script), "--", str(source), str(target)], check=True, stdout=subprocess.DEVNULL)
			made = np.load(target)
			return {n: made[f"s{i}"] for i, n in enumerate(names)}
	return sheets.digest(script.read_bytes(), *(np.asarray(arrays[k]).tobytes() for k in sorted(arrays))), bake
