# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Arleigh Burke's distant model, drawn in place of the whole ship once she is small on screen, made as HMS Defender's is (../type45/far.py).
# Every ship of the class shares it: at that range no marks can be read.
#
# usage: python3 -I far.py OUT.glb OUT.json FAR.glb [--ratio R] [--work DIR]
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import points  # noqa: E402

spec = importlib.util.spec_from_file_location("type45_far", HERE.parent / "type45" / "far.py")
type45 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(type45)

type45.LENGTH = 155.3
type45.SHIPPED = type45.SHIPPED.with_name("burke.json")

if __name__ == "__main__":
	points.carried(Path(sys.argv[2]), type45.SHIPPED.parent)
	if "--work" not in sys.argv:
		sys.argv += ["--work", str(type45.pack.WORK / "burke")]
	sys.exit(type45.main())
