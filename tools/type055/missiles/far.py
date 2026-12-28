# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The HHQ-9's distant stage, made as the Ford's missiles' are (../../ford/missiles/far.py), whose thinned body is cut round at its
# paint's edges, its white patches' among them, and at its mouth's rim, by this round's own facts.
#
# usage: python3 -P far.py FOLDER hhq9=MODEL.glb     (writes FOLDER/hhq9-far.glb; the points file beside the model)
import importlib.util, json, sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ford_far", HERE.parents[1] / "ford/missiles/far.py")
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)
ford.shared.LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]
rimmed = ford.shared.rounds


def rounds(name, points):
	# Four white patches a half of the way round between them make a pale band from afar, and past the rim there is no body: cut there too
	layout = ford.shared.LAYOUT[name]
	marks = [x for q in layout["markings"]["value"]["quarters"] if q["wide"] > 150 for x in q["station"]]
	ends = [max(s for s, _ in f["ring"]) for f in layout["fittings"]["value"] if f["name"] == "rim"]
	return [(nose, profile, sorted({*edges, *(x / 1000 for x in marks + ends)})) for nose, profile, edges in rimmed(name, points)]


ford.shared.rounds = rounds

if __name__ == "__main__":
	wrong = [f for one in sys.argv[2:] for f in ford.shared.made(Path(sys.argv[1]), *one.split("="))]
	print(*wrong or ["every step passed"], sep="\n")
	sys.exit(bool(wrong))
