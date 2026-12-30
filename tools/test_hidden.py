# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests hidden.py on small scenes of boxes: a box inside another, one against
# another's face, boxes in different groups, a box placed through a parent
# whose matrices Blender has not yet evaluated, mirrored boxes on either
# side, and boxes merged into one surface. Runs inside Blender:
#
#   systemd-run --user --scope --slice=probe.slice -p MemoryMax=6G -p MemorySwapMax=0 \
#     blender -b --factory-startup --python-exit-code 1 -P test_hidden.py
import sys, unittest
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hidden  # noqa: E402

# Less than hidden.py's depth (0.0005): a face this far off another counts as against it
GAP = 0.0002


def box(name, low, high, parent=None, scale=None, location=None):
	# A closed box from corner `low` to `high`, wound outward, in its own
	# frame; `location` and `scale` place it, under `parent` if given
	(x0, y0, z0), (x1, y1, z1) = low, high
	vertices = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
	faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
	mesh = bpy.data.meshes.new(name)
	mesh.from_pydata(vertices, [], faces)
	mesh.update()
	obj = bpy.data.objects.new(name, mesh)
	bpy.context.scene.collection.objects.link(obj)
	if parent:
		obj.parent = parent
	if location:
		obj.location = location
	if scale:
		obj.scale = scale
	return obj


def hidden_of(found, name):
	# the number of an object's triangles found hidden
	return sum(len(t) for t in found.get(name, {}).values())


def faces(*objects, group=lambda o: None):
	return hidden.faces(list(objects), group)


class HiddenTest(unittest.TestCase):
	def setUp(self):
		bpy.ops.wm.read_factory_settings(use_empty=True)

	def test_a_box_inside_another_is_hidden_and_hides_nothing(self):
		outer = box("outer", (0, 0, 0), (1, 1, 1))
		inner = box("inner", (0.2, 0.2, 0.2), (0.4, 0.4, 0.4))
		found = faces(outer, inner)
		self.assertEqual(hidden_of(found, "inner"), 12)
		self.assertEqual(hidden_of(found, "outer"), 0)

	def test_a_box_part_inside_keeps_what_shows(self):
		# sunk halfway into the other through its top: only its bottom lies
		# wholly inside; its sides cross the surface and its top stands out
		outer = box("outer", (0, 0, 0), (1, 1, 1))
		post = box("post", (0.4, 0.4, 0.8), (0.6, 0.6, 1.2))
		found = faces(outer, post)
		self.assertEqual(hidden_of(found, "post"), 2)
		self.assertEqual(hidden_of(found, "outer"), 0)

	def test_a_face_against_another_facing_into_it_is_hidden(self):
		# a small box standing on the big one's top, a hair above it: its
		# bottom faces into the top; the top, larger, is not wholly covered
		base = box("base", (0, 0, 0), (1, 1, 1))
		block = box("block", (0.4, 0.4, 1 + GAP), (0.6, 0.6, 1.2))
		found = faces(base, block)
		self.assertEqual(hidden_of(found, "block"), 2)
		self.assertEqual(hidden_of(found, "base"), 0)

	def test_a_face_covered_by_two_parts_between_them_is_hidden(self):
		# a post lying along the joint of two boxes side by side: its bottom's
		# middle is over the one, its far corners over the other alone
		left = box("left", (0, 0, 0), (1, 1, 1))
		right = box("right", (1, 0, 0), (2, 1, 1))
		post = box("post", (0.3, 0.4, 1 + GAP), (1.2, 0.6, 1.2))
		self.assertEqual(hidden_of(faces(left, right, post), "post"), 2)
		self.assertEqual(hidden_of(faces(left, post), "post"), 0)

	def test_faces_level_side_by_side_are_seen(self):
		# two boxes side by side, a hair apart: the two faces between them face
		# each other and are hidden; their tops, level, face the same way and
		# are seen
		left = box("left", (0, 0, 0), (1, 1, 1))
		right = box("right", (1 + GAP, 0, 0), (2, 1, 1))
		found = faces(left, right)
		self.assertEqual(hidden_of(found, "left") + hidden_of(found, "right"), 4)   # only the two faces that face each other

	def test_parts_that_move_apart_hide_nothing_of_each_other(self):
		outer = box("outer", (0, 0, 0), (1, 1, 1))
		inner = box("inner", (0.2, 0.2, 0.2), (0.4, 0.4, 0.4))
		found = faces(outer, inner, group=lambda o: o.name)
		self.assertEqual(found, {"outer": {}, "inner": {}})

	def test_a_part_is_judged_where_its_parent_puts_it(self):
		# placed inside through a parent's offset that Blender has not yet
		# evaluated: at its own frame's origin it would lie outside
		outer = box("outer", (0, 0, 0), (1, 1, 1))
		holder = bpy.data.objects.new("holder", None)
		bpy.context.scene.collection.objects.link(holder)
		holder.location = (0.5, 0.5, 2.5)
		inner = box("inner", (-0.1, -0.1, -0.1), (0.1, 0.1, 0.1), parent=holder, location=(0, 0, -2))
		found = faces(outer, inner)
		self.assertEqual(hidden_of(found, "inner"), 12)

	def test_a_mirrored_part_faces_the_way_it_is_drawn(self):
		# a box mirrored across x, against the big one's +x face: its face
		# toward the big one is hidden, judged by the normal it is drawn with
		base = box("base", (0, 0, 0), (1, 1, 1))
		block = box("block", (-1.2, 0.4, 0.4), (-1 - GAP, 0.6, 0.6), scale=(-1, 1, 1))
		found = faces(base, block)
		self.assertEqual(hidden_of(found, "block"), 2)

	def test_a_mirrored_part_hides_what_faces_into_it(self):
		# the big box mirrored: a small box against its face is hidden there,
		# which needs the big box's faces wound outward once mirrored
		base = box("base", (-1, 0, 0), (0, 1, 1), scale=(-1, 1, 1))
		block = box("block", (1 + GAP, 0.4, 0.4), (1.2, 0.6, 0.6))
		found = faces(base, block)
		self.assertEqual(hidden_of(found, "block"), 2)

	def test_remove_leaves_nothing_hidden_and_keeps_what_shows(self):
		outer = box("outer", (0, 0, 0), (1, 1, 1))
		post = box("post", (0.4, 0.4, 0.8), (0.6, 0.6, 1.2))
		counts = hidden.remove([outer, post], lambda o: None)
		self.assertEqual(counts, {"post": 2})
		self.assertEqual(len(post.data.polygons), 10)   # its four sides and top, in triangles
		self.assertEqual(faces(outer, post), {"outer": {}, "post": {}})
		self.assertEqual(len(outer.data.polygons), 12)

	def test_a_polygon_partly_hidden_keeps_the_triangles_that_show(self):
		# a quad lying in a box but for one corner: of its two triangles, split
		# as the mesh splits it, the one wholly inside goes and the other stays
		outer = box("outer", (0, 0, 0), (1, 1, 1))
		mesh = bpy.data.meshes.new("plate")
		mesh.from_pydata([(0.2, 0.2, 0.5), (0.8, 0.2, 0.5), (0.8, 0.8, 0.5), (0.2, 3.0, 0.5)], [], [(0, 1, 2, 3)])
		mesh.update()
		plate = bpy.data.objects.new("plate", mesh)
		bpy.context.scene.collection.objects.link(plate)
		mesh.calc_loop_triangles()
		inside = [t for t in mesh.loop_triangles if all(mesh.vertices[i].co.y < 1 for i in t.vertices)]
		self.assertEqual(len(inside), 1)   # the quad split across 0-2: the triangle 0, 1, 2 inside
		counts = hidden.remove([outer, plate], lambda o: None)
		self.assertEqual(counts, {"plate": 1})
		self.assertEqual([len(p.vertices) for p in plate.data.polygons], [3])
		self.assertTrue(any(v.co.y > 2 for v in plate.data.vertices))


class CellsTest(unittest.TestCase):
	# Pieces merged into one surface: the walls left between them

	def setUp(self):
		bpy.ops.wm.read_factory_settings(use_empty=True)

	def test_the_wall_between_two_boxes_goes(self):
		pair = merged("pair", SKIN + [WALL])
		self.assertEqual(walls(pair), {(4, 5, 6, 7)})
		self.assertEqual(hidden_of(faces(pair), "pair"), 2)

	def test_both_caps_of_a_wall_go_however_each_is_cut(self):
		# each box's own cap, back to back, cut along the one diagonal and the other
		pair = merged("pair", SKIN + [(4, 5, 6), (4, 6, 7), (7, 6, 5), (7, 5, 4)])
		self.assertEqual(walls(pair), {(4, 5, 6), (4, 6, 7), (5, 6, 7), (4, 5, 7)})

	def test_caps_with_a_hole_both_lost_go_too(self):
		# a face the caps held in common already gone from both: they fold onto each other round it
		vertices = CORNERS + [(1, 0.3, 0.3), (1, 0.7, 0.3), (1, 0.7, 0.7), (1, 0.3, 0.7)]
		rim = [(4, 5, 15, 12), (5, 6, 14, 15), (6, 7, 13, 14), (7, 4, 12, 13)]
		other = [(5, 4, 12), (5, 12, 15), (6, 5, 15), (6, 15, 14), (7, 6, 14), (7, 14, 13), (4, 7, 13), (4, 13, 12)]
		pair = merged("pair", SKIN + rim + other, vertices)
		self.assertEqual(walls(pair), {tuple(sorted(f)) for f in rim + other})

	def test_a_wall_goes_where_each_box_runs_on_past_it_its_own_way(self):
		# past the square each box carries a gable of its own height, in the
		# wall's plane: the square goes from both, and the lower gable's end,
		# against the higher; the higher's shows over it
		vertices = CORNERS + [(0, 1.3, 0.5), (1, 1.3, 0.5), (1, 1.6, 0.5), (2, 1.6, 0.5)]
		lower = [(0, 1, 2, 12, 3), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 13, 12), (12, 13, 7, 3), (3, 7, 4, 0), (7, 6, 5, 4), (6, 7, 13)]
		higher = [(11, 15, 10, 9, 8), (4, 8, 9, 5), (5, 9, 10, 6), (6, 10, 15, 14), (14, 15, 11, 7), (7, 11, 8, 4), (4, 5, 6, 7), (7, 6, 14)]
		for order in (lower + higher, higher + lower):
			with self.subTest(order[0]):
				self.assertEqual(walls(merged("pair", order, vertices)), {(4, 5, 6, 7), (6, 7, 13)})

	def test_a_wall_goes_whichever_way_the_faces_are_wound(self):
		for turned in range(len(SKIN)):
			with self.subTest(turned):
				skin = [f[::-1] if i == turned else f for i, f in enumerate(SKIN)]
				self.assertEqual(walls(merged("pair", skin + [WALL])), {(4, 5, 6, 7)})

	def test_a_wall_seen_through_an_open_end_stays(self):
		self.assertEqual(walls(merged("open", SKIN[1:] + [WALL])), set())

	def test_of_two_caps_seen_through_an_open_end_the_one_that_shows_stays(self):
		# the open box's own cap, its back to the opening, on the closed box's, which faces it
		seen, back = [(4, 5, 6), (4, 6, 7)], [(7, 6, 5), (7, 5, 4)]
		gone = walls(merged("pair", SKIN[1:] + seen + back))
		self.assertIn(gone, (set(), {tuple(sorted(f)) for f in seen}, {tuple(sorted(f)) for f in back}))   # one of the two at most, whole

	def test_solids_not_cut_where_they_meet_keep_what_shows(self):
		# a post standing on a box, one edge of its foot on the box's: its foot
		# goes; then sunk half into the box, its sides crossing the box's top
		first = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
		post = [(0, 0.6, 1), (0, 0.6, 3), (0, 1, 3), (1, 0.6, 1), (1, 0.6, 3), (1, 1, 3)]
		both = merged("both", first + [tuple((8, 9, 10, 2, 11, 12, 13, 6)[k] for k in f) for f in first], CORNERS[:8] + post)
		self.assertEqual(walls(both), {(2, 6, 8, 11)})
		sunk = [(0, 0.6, 0.5), (0, 0.6, 3), (0, 1, 3), (1, 0.6, 0.5), (1, 0.6, 3), (1, 1, 3), (0, 1, 0.5), (1, 1, 0.5)]
		both = merged("sunk", first + [(8, 9, 10, 2, 14), (15, 6, 13, 12, 11), (8, 11, 12, 9), (9, 12, 13, 10), (10, 13, 6, 2), (2, 6, 15, 14), (14, 15, 11, 8)], CORNERS[:8] + sunk)
		kept = {tuple(sorted(f)) for f in first} | {(8, 9, 11, 12), (9, 10, 12, 13), (2, 6, 10, 13), (2, 8, 9, 10, 14), (6, 11, 12, 13, 15)}
		self.assertEqual(walls(both) & kept, set())
		# then a wedge from that edge down within the box and out through its
		# bottom, as if it nested: its foot shows, and the lower third of its sides
		through = [(0.1, 0.5, -0.5), (0.1, 0.7, -0.5), (0.9, 0.5, -0.5), (0.9, 0.7, -0.5)]
		both = merged("through", first + [(2, 9, 8), (6, 10, 11), (2, 8, 10, 6), (2, 6, 11, 9), (8, 9, 11, 10)], CORNERS[:8] + through)
		self.assertEqual(walls(both), set())

	def test_a_cap_drawn_twice_keeps_one(self):
		# a closed box's end, and again on the same rim cut the other way and
		# facing in: the one that shows stays, whichever closes the box
		one, other = [(4, 7, 6), (4, 6, 5)], [(7, 5, 6), (7, 4, 5)]
		for order in (one + other, other + one):
			with self.subTest(order[0]):
				self.assertIn(walls(merged("twice", SKIN[:5] + order, CORNERS[:8])), (set(), {tuple(sorted(f)) for f in other}))

	def test_boxes_touching_along_an_edge_keep_every_face(self):
		# the second box beyond the first's edge from corner 2 to corner 6
		vertices = CORNERS[:8] + [(0, 1, 2), (0, 2, 2), (0, 2, 1), (1, 1, 2), (1, 2, 2), (1, 2, 1)]
		first = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
		both = merged("both", first + [tuple((2, 8, 9, 10, 6, 11, 12, 13)[k] for k in f) for f in first], vertices)
		bm, _ = hidden.welded(both)
		found = [hidden.cells(piece) for piece in hidden.pieces(bm)]
		self.assertEqual([(len(spaces), len(inner)) for spaces, inner in found], [(2, 0)])   # one piece, two solids, no wall
		bm.free()
		self.assertEqual(hidden_of(faces(both), "both"), 0)

	def test_a_flap_on_a_closed_box_stays_and_the_box_still_hides(self):
		vertices = CORNERS[:8] + [(1, 0, 2), (1, 1, 2)]
		flapped = merged("flapped", [SKIN[0], WALL] + SKIN[1:5] + [(5, 8, 9, 6)], vertices)
		inner = box("inner", (0.2, 0.2, 0.2), (0.4, 0.4, 0.4))
		found = faces(flapped, inner)
		self.assertEqual(hidden_of(found, "flapped"), 0)
		self.assertEqual(hidden_of(found, "inner"), 12)

	def test_merged_boxes_hide_what_lies_in_either(self):
		pair = merged("pair", SKIN + [WALL])
		left, right, across = box("left", (0.2, 0.2, 0.2), (0.4, 0.4, 0.4)), box("right", (1.2, 0.2, 0.2), (1.4, 0.4, 0.4)), box("across", (1.8, 0.2, 0.2), (2.4, 0.4, 0.4))
		found = faces(pair, left, right, across)
		self.assertEqual([hidden_of(found, n) for n in ("left", "right", "across")], [12, 12, 2])


# Two boxes a unit across, side by side along x, one surface: the corners of
# their three squares, the sides and ends, and the square between them
CORNERS = [(x, y, z) for x in (0, 1, 2) for y, z in ((0, 0), (0, 1), (1, 1), (1, 0))]
SKIN = [(0, 1, 2, 3)] + [(4 * x + a, 4 * x + 4 + a, 4 * x + 4 + b, 4 * x + b) for x in (0, 1) for a, b in ((0, 1), (1, 2), (2, 3), (3, 0))] + [(11, 10, 9, 8)]
WALL = (4, 5, 6, 7)


def merged(name, polygons, vertices=None):
	mesh = bpy.data.meshes.new(name)
	mesh.from_pydata(vertices or CORNERS, [], polygons)
	mesh.update()
	obj = bpy.data.objects.new(name, mesh)
	bpy.context.scene.collection.objects.link(obj)
	return obj


def walls(obj):
	# the corners of the object's own faces found hidden, alone in the scene's group
	return {tuple(sorted(obj.data.polygons[i].vertices)) for i in faces(obj)[obj.name]}


if __name__ == "__main__":
	result = unittest.main(argv=[sys.argv[0]], exit=False).result
	if not result.wasSuccessful():
		raise SystemExit(1)
