# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# python3 sight.py EXTERIOR.glb [FOLDER]: is the cockpit closed? It stands in the exterior, whose own plain cabin the game
# hides from the seat. From the eye, over the head's travel, the first face each sight line meets has to look back at the
# eye: one met from behind is not drawn there, and what lies past it shows. Such a line is a leak, unless what is drawn
# there lies within THIN of it, drawn magenta, counted
# and placed. Glass is looked through, but a line that leaves without crossing any is a slit, drawn green. numpy and
# Pillow only.
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
import glb  # noqa: E402
from cockpit import build  # noqa: E402
from cockpit import look  # noqa: E402
from cockpit.place import reach  # noqa: E402

SIZE = (440, 330)
HEADS = ((0, 0, 0), (0, 0, 60), (0, 0, -60), (-150, 0, 0), (0, 130, 20), (0, -130, 20), (-120, 110, -30), (-120, -110, -30))      # the head's travel, guessed
VIEWS = [(yaw, pitch) for pitch in (-68, -20, 28) for yaw in range(-180, 180, 60)]
CLEAR = ("glass", "tinted")
THIN = 3.0      # a face met from behind this close over one that is drawn, millimetres, shows nothing


def exterior(path):
	# The exterior's triangles in the cockpit's axes and millimetres, its plain cabin left out, and whose each is
	m = glb.Model(path)
	where, names = [], []
	for i, material, places, _, _ in m.pieces:
		node = m.document["nodes"][i]["name"]
		if node in ("cabin", "cockpit"):
			continue
		p = (places + m.place[i]) * 1000
		where.append(np.stack([build.ORIGIN[0] - p[:, 0], p[:, 2], build.ORIGIN[2] + p[:, 1]], 1).reshape(-1, 3, 3))
		names += [f"{node}/{material}"] * len(where[-1])
	return np.concatenate(where), np.array(names)


def ways(yaw, pitch, pixels):
	# The way the lines of some of a view's pixels run, a millimetre long
	y, p = np.radians([yaw, pitch])
	ahead = np.array([-np.cos(p) * np.cos(y), np.cos(p) * np.sin(y), np.sin(p)])
	right = np.array([np.sin(y), np.cos(y), 0.0])
	up = np.cross(right, ahead)
	up *= np.sign(up[2])
	f = SIZE[0] / 2 / np.tan(np.radians(78.0) / 2)
	out = ahead + ((pixels % SIZE[0] - SIZE[0] / 2) / f)[:, None] * right - ((pixels // SIZE[0] - SIZE[1] / 2) / f)[:, None] * up
	return out / np.linalg.norm(out, axis=1)[:, None]


def leaving(eye, yaw, pitch, pixels):
	# Where they pass the skin, a few of them standing for the rest
	out = [np.zeros((0, 3))]
	for w in ways(yaw, pitch, pixels)[:: max(1, len(pixels) // 60)]:
		out.append([eye + w * reach(lambda d: eye + w * d, 0.0, 4000.0)])
	return np.concatenate(out)


def main():
	m = build.model()
	inner, paint, names = look.triangles(m, named=True)
	outer, others = exterior(sys.argv[1])
	near = np.isin(others, np.unique(others[np.linalg.norm(outer.mean(1) - look.EYE, axis=1) < 4000]))      # whole parts: half a blade shows its inside
	outer, others = outer[near], others[near]
	clear = np.array([n.endswith(CLEAR) for n in others])
	panes, outer, others = outer[clear], outer[~clear], others[~clear]
	where = np.concatenate([inner, outer])
	names = np.concatenate([names, others])
	folder = Path(sys.argv[2]) if len(sys.argv) > 2 else None
	normal = np.cross(where[:, 1] - where[:, 0], where[:, 2] - where[:, 0])
	total, slits, found, places, through = 0, 0, {}, [], []
	for h, head in enumerate(HEADS):
		eye, row = np.array(look.EYE) + head, 0
		for yaw, pitch in VIEWS:
			see = look.pinhole(eye, yaw, pitch, 78.0, SIZE)
			owner = look.owners(where, see, SIZE)
			hit = owner >= 0
			slit = ~hit & (look.owners(panes, see, SIZE) < 0)
			slits += slit.sum()
			through.append(leaving(eye, yaw, pitch, np.nonzero(slit)[0]))
			t = where[owner[hit]]
			back = (((eye - t[:, 0]) * np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])).sum(1) < 0) & (names[owner[hit]] != "legend")      # print hides nothing
			drawn = np.nonzero(((eye - where[:, 0]) * normal).sum(1) > 0)[0]
			behind = look.owners(where[drawn], see, SIZE)[hit]
			w = ways(yaw, pitch, np.nonzero(hit)[0])
			far = lambda k: ((where[k, 0] - eye) * normal[k]).sum(1) / (w * normal[k]).sum(1)
			with np.errstate(divide="ignore", invalid="ignore"):
				# how far apart they lie, square to the face: along a shallow line even a thin plate is long
				square = np.abs((w * normal[owner[hit]]).sum(1)) / np.maximum(np.linalg.norm(normal[owner[hit]], axis=1), 1e-9)
				apart = np.abs(far(drawn[behind]) - far(owner[hit])) * square
				back &= (behind < 0) | ~(apart < THIN)
				at = eye + w[back] * far(owner[hit])[back][:, None]
			bad = owner[hit][back]
			row += len(bad)
			for n in np.unique(names[bad]):
				c, p = found.get(n, (0, np.zeros((0, 3))))
				mine = names[bad] == n
				found[n] = c + int(mine.sum()), np.concatenate([p, at[mine]])
			places.append(at)
			if folder and h == 0:
				from PIL import Image
				picture = np.full((len(hit), 3), (150, 180, 215), np.uint8)
				shade = np.concatenate([paint, np.full((len(outer), 3), 150.0)])[owner[hit]]
				picture[hit] = np.where(back[:, None], (255, 0, 255), shade).astype(np.uint8)
				picture[slit] = (0, 230, 0)
				Image.fromarray(picture.reshape(SIZE[1], SIZE[0], 3)).save(folder / f"sight-{pitch}-{yaw}.png")
		print(f"head {head}: {row} leaking lines of {len(VIEWS) * SIZE[0] * SIZE[1]}", flush=True)
		total += row
	for n, (c, p) in sorted(found.items(), key=lambda q: -q[1][0])[:40]:
		print(f"   {n}: {c} from {p.min(0).round().tolist()} to {p.max(0).round().tolist()}")
	print(f"{slits} lines leave by a slit")
	for word, p in (("met from behind", np.concatenate(places)), ("slits", np.concatenate(through))):      # where, in boxes of 200 by 100 by 100 mm
		box, count = np.unique((np.round(p / [200, 100, 100]) * [200, 100, 100]).astype(int), axis=0, return_counts=True)
		for i in np.argsort(-count)[:20]:
			print("  ", word, box[i].tolist(), count[i])
	print("closed" if not total + slits else f"NOT CLOSED: {total} met from behind, {slits} by slits")
	sys.exit(bool(total + slits))


if __name__ == "__main__":
	main()
