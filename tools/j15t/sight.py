# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Looks out of the cockpit every way from the head's travel, and fails any line of sight that meets the inside of the
# exterior's skin, or nothing at all below the sill, without crossing the canopy's glass: the game draws no face from
# behind, so there the ground would show through. Without Blender.
#
# usage: python3 -P sight.py [OUT.jpg] [--heads 0,3]      (some of HEADS, to run them side by side)
import math, os, pickle, sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
sys.dont_write_bytecode = True
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import interior  # noqa: E402
import look  # noqa: E402
import sit  # noqa: E402
import unseen_seat  # noqa: E402

HEADS = [(0, 0, 0), (0, 0, 45), (0, 0, -45), (-110, 0, 10), (-60, -120, 0), (-60, 120, 0), (30, -90, 30), (30, 90, 30)]      # aft, out and up from the eye, mm: the head's travel
HEADS = [(*head, 0) for head in HEADS] + [(*head, at) for at in (-1, 1) for head in ((0, 0, 45 * at), (-110, 0, 10), (-60, 120, 0), (30, -90, 30))]      # and where the seat stands, at the ends of its travel too
SIZE = 700
OUTSIDE = ("glass", "windscreen", "combiner")
KEPT = Path(HERE) / "references" / "skin.pickle"


def soup(at):
	# Every triangle with the seat so, aft, up, out: corners, and whose: inside the cockpit or the exterior's (its node and finish)
	pit, _ = sit.shared()
	m = interior.assemble()
	corner, owner = [], []
	for name, part in interior.whole(m, pit).items():
		v = np.array(part.vertices) @ np.array([[-1.0, 0, 0], [0, 0, -1], [0, 1, 0]]) + [interior.ORIGIN / 1000, 0, 0]
		if unseen_seat.rides(m, name):
			v = v + (unseen_seat.seated(m, at) / 1000)[[0, 2, 1]]
		corner.append(v[np.array([(f[0], f[i], f[i + 1]) for f in part.faces for i in range(1, len(f) - 1)])])
		owner += [("", f"{name} {i} {c}") for f, c, i in zip(part.faces, part.finishes, part.islands) for _ in range(len(f) - 2)]
	outer, theirs = skin()
	return np.concatenate([*corner, outer]), owner + theirs


def skin():
	# The exterior's own near the cockpit, kept until it is made again
	if KEPT.exists() and os.path.getmtime(look.KEPT) < KEPT.stat().st_mtime and "--fresh" not in sys.argv:
		return pickle.loads(KEPT.read_bytes())
	import parts
	nodes, rig = look.built()
	of = look.places(rig, {})
	corner, owner = [], []
	for name, part in nodes.items():
		if not part.faces or name.startswith(("cockpit", "pilot")):
			continue
		turn, shift = of(name if name in rig else None)
		v = parts.back(np.array(part.vertices)) @ turn.T + shift
		rows = [(f[0], f[i], f[i + 1], k) for k, f in enumerate(part.faces) if part.finishes[k] not in OUTSIDE for i in range(1, len(f) - 1)]
		if not rows:
			continue
		rows = np.array(rows)
		p = v[rows[:, :3]]
		near = (p[:, :, 0].min(1) < 8) & (np.abs(p[:, :, 2]).min(1) < 1.2)
		corner.append(p[near])
		owner += [(name, part.finishes[k]) for k in rows[near, 3]]
	made = np.concatenate(corner), owner
	KEPT.write_bytes(pickle.dumps(made))
	return made


def main():
	sheet, failed, stood = [], {}, {}
	heads = HEADS
	if "--heads" in sys.argv:
		k = sys.argv.index("--heads")
		heads = [HEADS[int(i)] for i in sys.argv[k + 1].split(",")]
		del sys.argv[k : k + 2]
	m = interior.assemble()
	for *head, at in heads:
		if at not in stood:
			stood = {at: soup(at)}
		(whole, owners), eye = stood[at], (interior.EYE + head + unseen_seat.seated(m, at))[[0, 2, 1]] / 1000
		outside = np.array([bool(o[0]) for o in owners])
		row = []
		for right_, down in ((0, 0), (90, 0), (180, 0), (270, 0), (0, 90)):      # a cube's faces but its top
			a, b = math.radians(right_), math.radians(down)
			way = np.array([-math.cos(a) * math.cos(b), -math.sin(b), math.sin(a) * math.cos(b)])
			right = np.array([math.sin(a), 0, math.cos(a)])
			up = np.array([-math.cos(a) * math.sin(b), math.cos(b), math.sin(a) * math.sin(b)])

			def project(p):
				d = p - eye
				deep = d @ way
				safe = np.where(np.abs(deep) < 1e-6, 1e-6, deep)
				return np.stack([SIZE / 2 + SIZE / 2 * (d @ right) / safe, SIZE / 2 - SIZE / 2 * (d @ up) / safe], 1), deep
			corner, whose = look.nearer(whole, eye, way, 0.01)
			exterior = outside[whose]
			look.draw(corner, np.zeros((len(corner), 3)), project, eye, (SIZE, SIZE), clear=0.01)
			seen = look.draw.map
			t = corner[np.maximum(seen, 0)]
			n = -np.cross(t[..., 1, :] - t[..., 0, :], t[..., 2, :] - t[..., 0, :])
			behind = ((eye - t.mean(2)) * n).sum(-1) <= 0
			bad = (seen >= 0) & behind
			core = np.zeros_like(bad)      # a gap three pixels wide each way, 3.5 mm at arm's length: fewer are where faces meet
			core[1:-1, 1:-1] = bad[1:-1, 1:-1] & (sum(bad[1 + i : SIZE - 1 + i, 1 + j : SIZE - 1 + j].astype(int) for i in (-1, 0, 1) for j in (-1, 0, 1)) == 9)
			for i in seen[core]:
				failed.setdefault(" ".join(owners[whose[i]]), []).append((corner[i].mean(0), (*head, at)))
			picture = np.full((SIZE, SIZE, 3), (196, 208, 222), np.uint8)
			picture[(seen >= 0) & exterior[np.maximum(seen, 0)]] = (120, 150, 120)
			picture[(seen >= 0) & ~exterior[np.maximum(seen, 0)]] = (70, 70, 74)
			picture[bad] = (230, 40, 200)
			row.append(picture)
		sheet.append(np.hstack(row))
	for name, them in sorted(failed.items(), key=lambda f: -len(f[1]))[:30]:
		where = np.array([p for p, _ in them])[:, [0, 2, 1]] * 1000
		print(f"{name}: {len(them)} pixels, {where.min(0).round().tolist()} to {where.max(0).round().tolist()}, from {sorted({h for _, h in them})[:3]}")
	print(f"{sum(map(len, failed.values()))} of {len(heads) * 5 * SIZE * SIZE} lines of sight reach the back of a face")
	if len(sys.argv) > 1:
		whole = Image.fromarray(np.vstack(sheet))
		whole.resize((whole.width // 2, whole.height // 2), Image.LANCZOS).save(sys.argv[1], quality=88)
	return bool(failed)


if __name__ == "__main__":
	sys.exit(main())
