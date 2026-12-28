# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Puts a finished build where the game loads it, the model and its points file together, keeping what
# claude/scripts/air/stagemeasure.py measured into the file already there (stages: the sizes each distant stage stands in
# below). They are the last model's, so measure again after changing a model or a distant stage. Builds run on machines
# without the game's assets, so the build itself cannot carry them.
#
# usage: python3 -I land.py NAME MODEL.glb [POINTS.json]     (NAME as rafale, rafale-cockpit or mica-radar; a distant model has no points)
import json
import os
import shutil
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "web/src/assets"


def land(name, model, points=None, assets=ASSETS):
	at, moves, kept = Path(assets), [], None
	if Path(model).read_bytes()[:4] != b"glTF":
		raise ValueError(f"land: {model} is no model")
	if points:
		text, there = Path(points).read_text(), at / f"{name}-new.json"
		document = json.loads(text)
		kept = json.loads(there.read_text()).get("stages") if there.exists() else None
		if kept and "stages" not in document:
			text = json.dumps(document | {"stages": kept}, indent="\t") + "\n"
		(at / f"{name}-new.json.landing").write_text(text)
		moves.append(there)
	shutil.copyfile(model, at / f"{name}-new.glb.landing")
	moves.append(at / f"{name}-new.glb")
	for to in moves:
		os.replace(f"{to}.landing", to)
	return kept


if __name__ == "__main__":
	stages = land(*sys.argv[1:4])
	print(f"{sys.argv[1]}: landed" + (f", the measured sizes kept, {stages}: measure them again" if stages else ""))
