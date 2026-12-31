# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Puts a built model and its points file where the game and the viewer read them, each in one step so that a build running
# beside never reads half of one, and keeps the sizes measured for the distant stages, which a build machine does not have.
#
# usage: python3 -I install.py MODEL.glb POINTS.json [NAME]     NAME: f22 unless it is the cockpit (f22-cockpit)
import json
import os
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "web/src/assets"


def put(data, path):
	beside = path.with_name(path.name + ".part")
	beside.write_bytes(data)
	os.replace(beside, path)


def main():
	model, document, *name = sys.argv[1:]
	name = name[0] if name else "f22"
	points, before = json.loads(Path(document).read_text()), ASSETS / f"{name}.json"
	stages = json.loads(before.read_text()).get("stages") if before.exists() else None
	if stages:
		points["stages"] = stages
	put((json.dumps(points, indent="\t") + "\n").encode(), before)     # first: a model never stands beside points older than it
	put(Path(model).read_bytes(), ASSETS / f"{name}.glb")
	print(f"{name}: {(ASSETS / f'{name}.glb').stat().st_size} bytes" + (f", stages {stages}" if stages else ""))


if __name__ == "__main__":
	main()
