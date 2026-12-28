# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Ford's missiles' distant stages, made as HMS Defender's are (../../type45/missiles/far.py), whose thinned body is cut round
# at its paint's edges, by these rounds' own facts.
#
# usage: python3 -P far.py FOLDER NAME=MODEL.glb [...]     (writes FOLDER/NAME-far.glb; the points file beside each model)
import importlib.util, json, sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("banded_far", HERE.parents[1] / "type45/missiles/far.py")
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
shared.LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]

banded_rounds = shared.rounds


def rounds(name, points):
	# A nozzle's rim is a ring of its own, which the paint's bands know nothing of: the far body is cut at its forward face too
	faces = [f["ring"][0][0] / 1000 for f in shared.LAYOUT[name]["fittings"]["value"] if f.get("name") == "rim"]
	return [(nose, profile, sorted([*edges, *faces])) for nose, profile, edges in banded_rounds(name, points)]


shared.rounds = rounds

if __name__ == "__main__":
	wrong = [f for one in sys.argv[2:] for f in shared.made(Path(sys.argv[1]), *one.split("="))]
	print(*wrong or ["every step passed"], sep="\n")
	sys.exit(bool(wrong))
