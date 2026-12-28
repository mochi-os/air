# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Standard Missile 2's distant stage, made as the Ford's rounds' are (../../ford/missiles/far.py), by its own facts.
#
# usage: python3 -P far.py FOLDER sm2=MODEL.glb      (writes FOLDER/sm2-far.glb; the points file beside the model)
import importlib.util, json, sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ford_far", HERE.parents[1] / "ford/missiles/far.py")
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)
ford.shared.LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]

if __name__ == "__main__":
	wrong = [f for one in sys.argv[2:] for f in ford.shared.made(Path(sys.argv[1]), *one.split("="))]
	print(*wrong or ["every step passed"], sep="\n")
	sys.exit(bool(wrong))
