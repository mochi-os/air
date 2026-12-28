# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Leaves out of a built model each relief (normal map) that lies too flat to see: the jet's joints are filled and painted over, so its
# relief leans past 2 degrees on one texel in some thousands, and unpacked a jet's four take 150 MB. The builds run it on what they write.
#
# usage: python3 flat.py MODEL.glb...
import io, json, os, struct, sys

import numpy as np
from PIL import Image

LEAN = 5        # steps of 127: about 2 degrees
SHARE = 0.0005        # of a sheet's texels, that lean as far or further in a relief that is kept


def leaning(raw):
	# The share of a normal map's texels that lean past LEAN
	Image.MAX_IMAGE_PIXELS = None
	image = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"))[..., :2].astype(np.int16)
	return float((np.abs(image - 128).max(2) >= LEAN).mean())


def without(path):
	# The names of the reliefs left out of the model at path, which is written again without them
	b = open(path, "rb").read()
	size = struct.unpack_from("<I", b, 12)[0]
	document, data = json.loads(b[20 : 20 + size]), b[28 + size :]
	views, images, textures = document["bufferViews"], document.get("images", []), document.get("textures", [])
	bytes_of = lambda view: data[view.get("byteOffset", 0) : view.get("byteOffset", 0) + view["byteLength"]]
	gone, names = set(), []
	for material in document["materials"]:
		if "normalTexture" in material:
			image = textures[material["normalTexture"]["index"]]["source"]
			if leaning(bytes_of(views[images[image]["bufferView"]])) < SHARE:
				del material["normalTexture"]
				gone.add(image)
				names.append(images[image].get("name", str(image)))
	if not gone:
		return names
	def renumbered(items, lost):
		kept = [i for i in range(len(items)) if i not in lost]
		return [items[i] for i in kept], {old: new for new, old in enumerate(kept)}
	lost_textures = {i for i, t in enumerate(textures) if t["source"] in gone}
	lost_views = {images[i]["bufferView"] for i in gone}
	document["images"], image_at = renumbered(images, gone)
	document["textures"], texture_at = renumbered(textures, lost_textures)
	document["bufferViews"], view_at = renumbered(views, lost_views)
	for texture in document["textures"]:
		texture["source"] = image_at[texture["source"]]
	for item in document["images"] + document["accessors"]:
		item["bufferView"] = view_at[item["bufferView"]]
	for material in document["materials"]:
		slots = [material.get("pbrMetallicRoughness", {}).get(k) for k in ("baseColorTexture", "metallicRoughnessTexture")] + [material.get(k) for k in ("normalTexture", "occlusionTexture", "emissiveTexture")]
		for slot in slots:
			if slot:
				slot["index"] = texture_at[slot["index"]]
	out = bytearray()
	for view in document["bufferViews"]:
		raw = bytes_of(view)
		out.extend(b"\0" * (-len(out) % 4))
		view["byteOffset"] = len(out)
		out.extend(raw)
	out.extend(b"\0" * (-len(out) % 4))
	document["buffers"][0]["byteLength"] = len(out)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	with open(path + ".part", "wb") as f:
		f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(out)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(out), 0x004E4942) + out)
	os.replace(path + ".part", path)
	return names


if __name__ == "__main__":
	for path in sys.argv[1:]:
		print(path, "without", ", ".join(without(path)) or "none")
