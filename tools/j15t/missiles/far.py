# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Each missile's distant stage, by the F/A-18C's scripts: its faces coloured from its paint (stages.py), collapsed in Blender
# (decimate.py) and held to the missile (farcheck.py). One file a missile, holding one part named as the missile.
#
# usage: python3 -P far.py FOLDER NAME=MODEL.glb [...]     (writes FOLDER/NAME-far.glb)
import importlib.util, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "fa18c"


def tool(name):
	spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def made(folder, name, model):
	with tempfile.TemporaryDirectory() as work:
		own, parts, far = Path(work) / f"{name}.glb", Path(work) / "parts.glb", folder / f"{name}-far.glb"
		own.write_bytes(Path(model).read_bytes())
		tool("stages").rounds(parts, [own])
		subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", HERE / "decimate.py", "--", parts, far], check=True, stdout=subprocess.DEVNULL)
		return tool("farcheck").rounds(far, [own])


if __name__ == "__main__":
	wrong = [f for one in sys.argv[2:] for f in made(Path(sys.argv[1]), *one.split("="))]
	print(*wrong or ["all three steps passed"], sep="\n")
	sys.exit(bool(wrong))
