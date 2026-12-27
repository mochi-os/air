# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Puts a finished build where the game loads it: its model, its points and its distant stages, or a missile's. The sizes its
# distant stages were measured to stand in at (claude/scripts/air/stagemeasure.py writes them into the points file) are
# carried over from the file replaced; measure again after, since they were the build's before. A model goes in packed
# (README.md, Building): as built, its pictures take four times the room on the graphics card.
#
# usage: python3 -P ship.py NAME BUILD.glb [BUILD.json] [FAR.glb]      (NAME: j15t, j15t-cockpit, pl10, pl15 or yj83k)
import json, os, sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "web" / "src" / "assets"
NAMES = ("j15t", "j15t-cockpit", "pl10", "pl15", "yj83k")


def put(path, data):
	# In one step, so that a build of the client running meanwhile reads the old file or the new one
	new = path.with_name(path.name + ".part")
	new.write_bytes(data)
	os.replace(new, path)
	print(f"{path.name}: {len(data)} bytes")


def points(old, new):
	# The new points, with the old one's measured stages
	document, was = json.loads(new.read_text()), json.loads(old.read_text()) if old.exists() else {}
	if was.get("stages"):
		document["stages"] = was["stages"]
	return (json.dumps(document, indent="\t") + "\n").encode()


def loose(path):
	# The pictures of a model still in a form the graphics card holds unpacked
	data = path.read_bytes()
	return [image.get("name") for image in json.loads(data[20 : 20 + int.from_bytes(data[12:16], "little")]).get("images", []) if image["mimeType"] != "image/ktx2"]


def main():
	name, files = sys.argv[1], [Path(a) for a in sys.argv[2:]]
	if name not in NAMES or not files:
		sys.exit("usage: ship.py NAME BUILD.glb [BUILD.json] [FAR.glb]")
	models = [f for f in files if f.suffix == ".glb"]
	for f in models:
		if f.read_bytes()[:4] != b"glTF":
			sys.exit(f"{f}: not a model")
	if models and (bare := loose(models[0])):
		sys.exit(f"{models[0]}: not packed: {', '.join(map(str, bare))}")
	for f in files:
		if f.suffix == ".json":
			put(ASSETS / f"{name}-new.json", points(ASSETS / f"{name}-new.json", f))
	for f, end in zip(models, ("-new.glb", "-far-new.glb")):
		put(ASSETS / f"{name}{end}", f.read_bytes())


if __name__ == "__main__":
	main()
