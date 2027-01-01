# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Turns gathered parts (mesh.py) into Blender's objects under their joints,
# lays their faces on painted sheets, and writes the glTF. Shared by the
# airframe's build and the stores'. Parts are in Blender's axes (x forward, y
# port, z up), metres, the origin where the model's is. Runs inside Blender.
import copy, math, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent.parent))
import cache  # noqa: E402
from cockpit import chart  # noqa: E402
from cockpit import worn  # noqa: E402
import sheets  # noqa: E402
import slivers  # noqa: E402
import thin  # noqa: E402


DEEP = 0.07      # the least share of the sky any face is given: in the deepest corners a ray or two decides the bake, and the floor came out in black blots


class Dress:
	# How a model is dressed. sheets: {material: texels a side}; sheet(part,
	# island, finish) -> the material a face wears, one not in `sheets` a flat
	# colour; share(island, finish) -> its part of its sheet's density; colours,
	# surfaces: by finish, linear colour and (roughness, metalness); paint(places
	# in metres, finish, names, island, islands, texel in mm, sheet) -> colour and
	# (roughness, metalness) of each; reach: how far the occlusion's rays go, m.
	# poses: the ways it stands while its occlusion is baked, {name: (moves,
	# shown, baked)}: moves {node: (turn, shift)} from where it is built, in
	# Blender's axes, shown and baked choosing nodes; pose(island, finish) -> the
	# one a face takes its shade from. facing: paint also takes each texel's face's
	# normal, a stretch of the sheet at a time
	def __init__(self, name, sheets, sheet, share, colours, surfaces, paint, reach=0.5, shaded=2048, poses=None, pose=None, facing=False, corner=0.0):
		self.name, self.sheets, self.sheet, self.share, self.colours, self.surfaces, self.paint, self.reach, self.shaded = name, sheets, sheet, share, colours, surfaces, paint, reach, shaded
		every = lambda node: True
		self.poses, self.pose, self.facing = poses or {"rest": ({}, every, every)}, pose or (lambda island, finish: "rest"), facing
		self.corner = corner      # metres a second occlusion reaches, of the corners dirt gathers in; with it paint is told that, how far a texel lies from a corner that stands out, and gives its height too, both in millimetres, its texel each place's own


def laid(parts, rig, dress, draft=False, folder=None, bends=(), images=None, normals={}):
	# parts: {node: Part}; rig: {node: (its place, metres, and its parent)},
	# nodes not in it at the origin; bends: {node: f(points) -> bent points}, a
	# shape key "flex" each. A draft wears flat colours by finish. images: a
	# folder the painted sheets are kept in for a look. A material the scene has
	# by its name already is worn as it is. normals: {node: each corner's, as
	# asked}, of parts whose lofts are joined already. Gives the objects
	made, objects, corners, texel = {}, {}, {}, {}
	if not draft:
		for name, size in dress.sheets.items():
			corners[name], scale = sheets.layout(parts, lambda n, i, f, name=name: dress.sheet(n, i, f) == name, dress.share, size)
			texel[name] = 1000 / scale

	def material(name, finish):
		if name not in made and name not in dress.sheets and bpy.data.materials.get(name):
			made[name] = bpy.data.materials[name]
		if name not in made:
			m = made[name] = bpy.data.materials.new(name)
			m.use_nodes = True
			shader = m.node_tree.nodes["Principled BSDF"]
			colour = dress.colours[finish]
			shader.inputs["Base Color"].default_value = (*colour[:3], 1)
			shader.inputs["Roughness"].default_value, shader.inputs["Metallic"].default_value = dress.surfaces.get(finish, (0.6, 0))
			if len(colour) > 3:   # see-through
				shader.inputs["Alpha"].default_value = colour[3]
				m.surface_render_method = "BLENDED"
			m.use_backface_culling = len(colour) <= 3
		return made[name]

	for name, part in parts.items():
		origin = np.array(rig[name][0], float) if name in rig else np.zeros(3)
		mesh = bpy.data.meshes.new(name)
		mesh.from_pydata((np.array(part.vertices) - origin).tolist(), [], part.faces)
		wears = [material(f if draft else dress.sheet(name, i, f), f) for i, f in zip(part.islands, part.finishes)]
		slots = sorted({m.name for m in wears})
		for n in slots:
			mesh.materials.append(made[n])
		uv = mesh.uv_layers.new(name="atlas")
		for k, (polygon, wear, smooth) in enumerate(zip(mesh.polygons, wears, part.smooth)):
			polygon.material_index = slots.index(wear.name)
			polygon.use_smooth = smooth
			if wear.name in corners:
				for loop, at in zip(polygon.loop_indices, corners[wear.name][name][k] / dress.sheets[wear.name]):
					uv.data[loop].uv = at
		copies = mesh.attributes.new("copy", "INT", "FACE")
		copies.data.foreach_set("value", [int(c > 0) for c in part.copies])
		# lofts that meet share their ring, so the light runs on across it
		if name not in normals:
			bm = bmesh.new()
			bm.from_mesh(mesh)
			before = sum(f.calc_area() for f in bm.faces)
			bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-5)
			bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
			lost = 1 - sum(f.calc_area() for f in bm.faces) / before
			if abs(lost) > 1e-4:   # two sheets back to back on the same corners would lose one
				raise RuntimeError(f"{name}: joining its lofts lost {lost:.4%} of its area")
			bm.to_mesh(mesh)
			bm.free()
		if mesh.validate(verbose=True):
			raise RuntimeError(f"{name}: the mesh had faces Blender finds invalid")
		if name in normals:
			mesh.shade_smooth()
			asked = np.asarray(normals[name], np.float32).reshape(-1, 3)
			mesh.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", asked.ravel())     # as they are: normals_split_custom_set() averages those a degree or two apart
			mesh.update()
			turned = np.degrees(np.arccos(np.clip((facings(mesh) * asked).sum(1), -1, 1)))
			if not turned.max() <= 0.2:     # so that one that is no number is refused too
				raise RuntimeError(f"{name}: {(~(turned <= 0.2)).sum()} corners shaded up to {turned.max():.0f} degrees off what was asked")
			thin.creased(mesh, asked)
		else:
			mesh.set_sharp_from_angle(angle=math.radians(thin.CREASE))
		thing = objects[name] = bpy.data.objects.new(name, mesh)
		bpy.context.scene.collection.objects.link(thing)
		print(f"{name}: {sum(len(p.vertices) - 2 for p in mesh.polygons)} triangles")
		if name in bends:
			thing.shape_key_add(name="Basis")
			key = thing.shape_key_add(name="flex")
			co = np.empty(len(mesh.vertices) * 3)
			mesh.vertices.foreach_get("co", co)
			key.data.foreach_set("co", (bends[name](co.reshape(-1, 3) + origin) - origin).ravel())
			key.value = 0.0
	for name in rig:   # the joints without faces of their own
		if name not in objects:
			objects[name] = bpy.data.objects.new(name, None)
			bpy.context.scene.collection.objects.link(objects[name])
	for name, thing in objects.items():
		at, parent = rig.get(name, ((0, 0, 0), None))
		at = np.array(at, float)
		if parent:
			thing.parent = objects[parent]
			at = at - np.array(rig[parent][0], float)
		thing.location = at
	bpy.context.view_layer.update()
	if not draft:
		painted(parts, {n: objects[n] for n in parts}, corners, texel, made, dress, folder, images)
	for thing in objects.values():
		if thing.data:
			thing.data.attributes.remove(thing.data.attributes["copy"])
	return objects


def export(parts, rig, path, dress, draft=False, folder=None, bends=(), images=None, bones=None, normals={}):
	# The parts laid (above) and written. bones: {material: a mesh's name}, to
	# write one skinned mesh a material with every joint a bone
	objects = laid(parts, rig, dress, draft, folder, bends, images, normals)
	if bones:
		objects = skinned(objects, rig, bones)
	bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", export_yup=True, use_selection=False, export_apply=False, export_animations=False, export_extras=False, export_morph=True, export_skins=bool(bones))
	return objects


def facings(mesh):
	# Each corner's normal
	out = np.empty(len(mesh.loops) * 3, np.float32)
	mesh.corner_normals.foreach_get("vector", out)
	return out.reshape(-1, 3)


TURNED = 0.5     # degrees a corner may shade off what was asked; build.py --whole keeps slivers that turn a few


def skinned(objects, rig, meshes):
	# The parts gathered into one skinned mesh a material, every joint a bone whose head is its hinge and whose rest is
	# unturned in the game's axes; what rides no joint hangs from the bone `fixed`
	from mathutils import Matrix, Vector
	data = bpy.data.armatures.new("cockpit")
	frame = bpy.data.objects.new("cockpit", data)
	bpy.context.scene.collection.objects.link(frame)
	bpy.context.view_layer.objects.active = frame
	bpy.ops.object.mode_set(mode="EDIT")
	made = {}
	for name in ["fixed", *(n for n in rig if n != "fixed")]:
		bone = made[name] = data.edit_bones.new(name)
		bone.head = Vector([float(v) for v in rig[name][0]]) if name in rig else Vector((0, 0, 0))
		bone.tail, bone.roll = bone.head + Vector((0, 0, 0.02)), 0
	for name, (_, parent) in rig.items():
		if name != "fixed":
			made[name].parent = made[parent or "fixed"]
	bpy.ops.object.mode_set(mode="OBJECT")
	want = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))
	for bone in data.bones:
		if max(abs(v) for row in (bone.matrix_local.to_3x3() - want) for v in row) > 1e-6:
			raise RuntimeError(f"{bone.name}: its bone stands turned at rest")
	whole = [o for o in objects.values() if o.data]
	for name, thing in list(objects.items()):
		if thing.data:
			thing.vertex_groups.new(name=name if name in rig else "fixed").add(range(len(thing.data.vertices)), 1.0, "REPLACE")
			at = thing.matrix_world.copy()
			thing.parent, thing.matrix_world = None, at
	for name, thing in objects.items():
		if not thing.data:
			bpy.data.objects.remove(thing)
	bpy.ops.object.select_all(action="DESELECT")
	# every corner numbered, its place and its shading kept: joining the parts and parting them again shades a smooth face without its
	# neighbour on another sheet, and on some runs whole parts anyhow, some of them no number at all (the Typhoon's cockpit)
	stood, asked, count = [], [], 0
	for thing in whole:
		turn = np.array(thing.matrix_world)
		stood.append(corners_at(thing.data) @ turn[:3, :3].T + turn[:3, 3])
		asked.append(facings(thing.data))
		thing.data.attributes.new("number", "INT", "CORNER").data.foreach_set("value", np.arange(count, count + len(asked[-1]), dtype=np.int32))
		count += len(asked[-1])
		thing.select_set(True)
	stood, asked, left = np.concatenate(stood), np.concatenate(asked), np.ones(count, int)
	bpy.context.view_layer.objects.active = whole[0]
	bpy.ops.object.join()
	one = bpy.context.view_layer.objects.active
	bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.mesh.separate(type="MATERIAL")
	bpy.ops.object.mode_set(mode="OBJECT")
	out = {"cockpit": frame}
	for thing in [o for o in bpy.context.scene.collection.objects if o.type == "MESH"]:
		worn = {thing.material_slots[p.material_index].material.name for p in thing.data.polygons}
		if len(worn) != 1:
			raise RuntimeError(f"{thing.name} wears {sorted(worn)}")
		word = meshes[worn.pop()]
		thing.name = thing.data.name = word
		shading(thing.data, word, stood, asked, left)
		bpy.context.view_layer.objects.active = thing
		bpy.ops.object.material_slot_remove_unused()
		thing.parent = frame
		thing.modifiers.new("cockpit", "ARMATURE").object = frame
		out[word] = thing
	if left.any():
		raise RuntimeError(f"{np.count_nonzero(left)} of {count} corners were lost or doubled in the joining")
	return out


def corners_at(mesh):
	# Each corner's place in the mesh
	at, on = np.empty(len(mesh.vertices) * 3, np.float32), np.empty(len(mesh.loops), np.int32)
	mesh.vertices.foreach_get("co", at)
	mesh.loops.foreach_get("vertex_index", on)
	return at.reshape(-1, 3)[on]


def shading(mesh, word, stood, asked, left):
	# Gives every corner of a joined mesh back the shading it had, by its number, and counts it off in `left`
	number = np.empty(len(mesh.loops), np.int32)
	mesh.attributes["number"].data.foreach_get("value", number)
	mesh.attributes.remove(mesh.attributes["number"])
	np.subtract.at(left, number, 1)
	moved = np.abs(corners_at(mesh) - stood[number]).max()
	if not moved <= 1e-5:
		raise RuntimeError(f"{word}: corners numbered up to {moved:.6f} m from where they stood")
	was = np.degrees(np.arccos(np.clip((facings(mesh) * asked[number]).sum(1), -1, 1)))
	if "custom_normal" in mesh.attributes:
		mesh.attributes.remove(mesh.attributes["custom_normal"])
	mesh.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", asked[number].ravel())
	mesh.update()
	turned = np.degrees(np.arccos(np.clip((facings(mesh) * asked[number]).sum(1), -1, 1)))
	print(f"{word}: {(~(was <= TURNED)).sum()} of {len(was)} corners shaded otherwise once joined, set back", flush=True)
	if not turned.max() <= TURNED:     # so that one that is no number is refused too
		raise RuntimeError(f"{word}: {(~(turned <= TURNED)).sum()} of {len(turned)} corners shaded up to {turned.max():.0f} degrees off")


def standing(objects, moves):
	# Stands the model as `moves` has it, {node: (turn, shift)} from where it was built; gives what puts it back
	from mathutils import Matrix
	if not moves:
		return lambda: None
	was = {n: (o.parent, o.location.copy()) for n, o in objects.items()}
	at = {n: np.array(o.matrix_world)[:3, 3] for n, o in objects.items()}
	for n, o in objects.items():
		turn, shift = moves.get(n, (np.eye(3), np.zeros(3)))
		o.parent = None
		whole = np.eye(4)
		whole[:3, :3], whole[:3, 3] = turn, turn @ at[n] + shift
		o.matrix_world = Matrix(whole.tolist())
	bpy.context.view_layer.update()

	def back():
		for n, (parent, location) in was.items():
			objects[n].parent, objects[n].matrix_basis = parent, Matrix.Translation(location)
			objects[n].matrix_parent_inverse = Matrix.Identity(4)
		bpy.context.view_layer.update()
	return back


def shaded(things, copies, dress, reach):
	# The occlusion of every sheet the things wear, baked a sheet at a time to hold one's texels in memory
	out = {}
	for name in dress.sheets:
		if any(slot.material.name == name for o in things for slot in o.material_slots):
			out |= sheets.occlusion(things, copies, {name: dress.sheets[name]}, dress.shaded, reach)
	return out


def painted(parts, objects, corners, texel, made, dress, folder, images):
	# The sheets' colour and surface maps (occlusion, roughness, metalness), onto their materials
	things, copies = list(objects.values()), {}
	for name, thing in objects.items():
		mesh = thing.data
		flags, starts = np.empty(len(mesh.polygons), np.int32), np.empty(len(mesh.polygons), np.int32)
		mesh.attributes["copy"].data.foreach_get("value", flags)
		mesh.polygons.foreach_get("loop_start", starts)
		copies[name] = np.repeat(flags, np.diff(np.append(starts, len(mesh.loops)))).astype(np.float32)
	shades, skies, dirt = {}, {}, None
	for pose, (moves, shown, baked) in dress.poses.items():
		put = standing(objects, moves)
		seen, taken = [o for n, o in objects.items() if shown(n)], [o for n, o in objects.items() if baked(n)]
		for n, o in objects.items():
			o.hide_render = not shown(n)
		def baking(group, reach):
			key = cache.Key("occlusion")
			key.meshes(seen)
			key.add([reach, dress.shaded, [o.name for o in taken]], *(np.vstack([q for rows in corners[n].values() for q in rows.values()]).astype(np.float32).tobytes() for n in dress.sheets))
			key.code(sheets.occlusion, shaded)
			return cache.fetch(folder, group, key, taken, lambda: shaded(taken, copies, dress, reach))
		shades[pose] = baking("occlusion" if pose == "rest" else f"occlusion-{pose}", dress.reach)
		skies[pose] = slivers.Sky(seen, dress.reach)
		if dress.corner and pose == "rest":
			dirt = baking("corners", dress.corner)
			skies["corners"] = copy.copy(skies[pose])
			skies["corners"].reach = dress.corner
		for o in objects.values():
			o.hide_render = False
		put()
	names, place = sorted(dress.colours), Path(images or tempfile.mkdtemp())

	def sheet(name, size):      # one sheet at a time, its texels gone before the next one's
		owner = sheets.owners(parts, corners[name], names, size, dress.shaded)
		where, finish, island, islands, facing = sheets.raster(parts, corners[name], names, size)
		covered = finish >= 0
		rows, columns = np.nonzero(covered)
		at, stands = rows * size + columns, list(dress.poses)
		wears, laid = finish[covered], island[covered]
		pairs, which = np.unique(laid.astype(np.int64) * len(names) + wears, return_inverse=True)
		which = np.array([stands.index(dress.pose(islands[k // len(names)], names[k % len(names)])) for k in pairs])[which]
		shade = np.ones(len(at), np.float32)
		for k, pose in enumerate(stands):
			own = which == k
			if own.any():
				shade[own] = np.clip(sheets.finer(shades[pose][name], owner, rows[own], columns[own], laid[own], size, islands, sheets.seen(skies[pose], parts, corners[name])), 0, 1)
		shade = np.hypot(shade, DEEP).clip(0, 1).astype(np.float32)
		if dirt:
			nook = np.clip(sheets.finer(dirt[name], owner, rows, columns, laid, size, islands, sheets.seen(skies["corners"], parts, corners[name])), 0, 1).astype(np.float32)
			fine = worn.scales(parts, corners[name], islands)[laid]
			reach, height = worn.distance(parts, corners[name], island)[covered] * fine, np.zeros(size * size, np.float32)
		del rows, columns, which
		to, of = sheets.spread(covered)
		image, sheen, total = np.zeros((size * size, 3), np.uint8), np.empty((size * size, 3), np.uint8), np.zeros(3)
		sheen[:] = (255, 140, 0)
		sheen[at, 0] = shade * 255 + 0.5
		stretch = 1 << 20 if dress.facing else len(at)
		spots = where.reshape(-1, 3)
		for a in range(0, len(at), stretch):
			own = slice(a, a + stretch)
			more = (facing.reshape(-1, 3)[at[own]],) if dress.facing else ()
			if dirt:
				colour, surface, rise = dress.paint(spots[at[own]].astype(float), wears[own], names, laid[own], islands, fine[own], name, *more, reach[own], nook[own])
				height[at[own]] = rise / fine[own]
			else:
				colour, surface = dress.paint(spots[at[own]].astype(float), wears[own], names, laid[own], islands, texel[name], name, *more)
			total += colour.sum(0, dtype=float)
			for b in range(0, len(colour), 1 << 21):
				image[at[own][b : b + (1 << 21)]] = chart.encoded(colour[b : b + (1 << 21)]) * 255 + 0.5
			sheen[at[own], 1:] = np.clip(surface, 0, 1) * 255 + 0.5
		empty = np.ones(size * size, bool)
		empty[at] = False
		image[empty] = (chart.encoded(total / len(at)) * 255 + 0.5).astype(np.uint8)
		image[to], sheen[to] = image[of], sheen[of]
		half = sheen.reshape(size // 2, 2, size // 2, 2, 3).mean((1, 3)).astype(np.uint8)
		wear(made[name], sheets.picture(image.reshape(size, size, 3), place / f"{dress.name}_{name}.jpg", 91), sheets.picture(half, place / f"{dress.name}_{name}_surface.jpg", 88), sheets.picture(worn.relief(height.reshape(size, size), covered), place / f"{dress.name}_{name}_relief.jpg", 94) if dirt else None)
		print(f"{name}: painted, {covered.mean():.0%} of its texels, {texel[name]:.2f} mm each", flush=True)

	for name, size in dress.sheets.items():
		sheet(name, size)


def wear(material, colour, surface, relief=None):
	# A material's colour, its occlusion, roughness and metalness from one image as glTF packs them, and its relief as a normal map
	nodes, links = material.node_tree.nodes, material.node_tree.links
	shader = nodes["Principled BSDF"]
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = colour
	links.new(texture.outputs["Color"], shader.inputs["Base Color"])
	surface.colorspace_settings.name = "Non-Color"
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = surface
	split = nodes.new("ShaderNodeSeparateColor")
	links.new(texture.outputs["Color"], split.inputs["Color"])
	links.new(split.outputs["Green"], shader.inputs["Roughness"])
	links.new(split.outputs["Blue"], shader.inputs["Metallic"])
	# the exporter takes occlusion from a group of this name
	group = bpy.data.node_groups.get("glTF Material Output")
	if group is None:
		group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
		group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	settings = nodes.new("ShaderNodeGroup")
	settings.node_tree = group
	links.new(split.outputs["Red"], settings.inputs["Occlusion"])
	if relief is not None:
		relief.colorspace_settings.name = "Non-Color"
		texture, turned = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeNormalMap")
		texture.image = relief
		links.new(texture.outputs["Color"], turned.inputs["Color"])
		links.new(turned.outputs["Normal"], shader.inputs["Normal"])
