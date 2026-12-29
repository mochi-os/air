# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The smallest copies of a packed model's pictures, taken off. A KTX2 picture holds itself halved again and again, down to one texel,
# for the graphics card to draw it by at a distance. Where an atlas lays islands of different paints side by side, its smallest copies
# are the paints and what lies between them run together: a red fuselage draws grey from afar. Cut, the card draws the smallest one left.
#
# usage: python3 -I levels.py IN.glb OUT.glb NAME=COUNT...    NAME is an image's, COUNT how many copies stay, the full size among them
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import texswap  # noqa: E402

HEAD, ENTRY = 80, 24   # bytes ahead of a KTX2 file's list of copies, and in each entry of it


def copies(ktx):
	"""Each copy a KTX2 picture holds, the full size first: its bytes as stored, and its length once unpacked."""
	assert ktx[:12] == b"\xabKTX 20\xbb\r\n\x1a\n", "not KTX2"
	found = []
	for i in range(struct.unpack_from("<I", ktx, 40)[0]):
		offset, length, whole = struct.unpack_from("<3Q", ktx, HEAD + ENTRY * i)
		found.append((ktx[offset:offset + length], whole))
	return found


def cut(ktx, count):
	"""A KTX2 picture with its largest `count` copies alone, each byte for byte as it was."""
	held = copies(ktx)
	(scheme,) = struct.unpack_from("<I", ktx, 44)
	if scheme != 2:
		raise SystemExit("only a picture packed with Zstandard can be cut: another kind keeps more than its copies by their number")
	if not 1 <= count <= len(held):
		raise SystemExit(f"{count} copies asked of a picture holding {len(held)}")
	descriptor, described, values, valued = struct.unpack_from("<4I", ktx, 48)   # its data format and its key and value pairs: where, how long
	head = bytearray(ktx[:HEAD])
	start = HEAD + ENTRY * count
	struct.pack_into("<I", head, 40, count)
	struct.pack_into("<4I2Q", head, 48, start, described, start + described if valued else 0, valued, 0, 0)
	body = ktx[descriptor:descriptor + described] + ktx[values:values + valued]
	entries, data, at = [], [], start + len(body)
	for stored, whole in reversed(held[:count]):   # the smallest first, as the format lays them
		entries.insert(0, struct.pack("<3Q", at, len(stored), whole))
		data.append(stored)
		at += len(stored)
	return bytes(head) + b"".join(entries) + body + b"".join(data)


def main(source, target, *asked):
	js, binary = texswap.load_glb(source)
	wanted = {name: int(count) for name, count in (one.split("=") for one in asked)}
	named = {image.get("name"): image["bufferView"] for image in js["images"]}
	if missing := sorted(set(wanted) - set(named)):
		raise SystemExit(f"no image named {', '.join(missing)}: it has {', '.join(sorted(map(str, named)))}")
	changed = {named[name]: count for name, count in wanted.items()}
	laid = bytearray()
	for i, view in enumerate(js["bufferViews"]):
		compressed = view.get("extensions", {}).get("EXT_meshopt_compression")   # which names where its bytes lie, its view's own offset being where they unpack to
		place = compressed or view
		if place["buffer"] != 0:
			continue
		at = place.get("byteOffset", 0)
		data = binary[at:at + place["byteLength"]]
		if i in changed:
			was = len(data)
			data = cut(data, changed[i])
			print(f"{next(n for n, v in named.items() if v == i)}: {len(copies(data))} copies, {was} -> {len(data)} bytes")
		laid += b"\0" * (-len(laid) % 8)
		place["byteOffset"], place["byteLength"] = len(laid), len(data)
		laid += data
	js["buffers"][0]["byteLength"] = len(laid)
	texswap.save_glb(target, js, bytes(laid))


if __name__ == "__main__":
	main(*sys.argv[1:])
