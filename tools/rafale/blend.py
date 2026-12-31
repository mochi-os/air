# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Turns gathered parts (mesh.py) into Blender's objects under their joints,
# lays their faces on painted sheets, and writes the glTF. Shared by the
# airframe's build and the stores'. Parts are in Blender's axes (x forward, y
# port, z up), metres, the origin where the model's is. Runs inside Blender.
# From the Typhoon's; this one shades each sheet in the pose its faces are
# seen in and paints in bands, so an 8192 sheet fits in memory.
import json, math, struct, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]     # our own modules before the shared ones of the same name
import cache  # noqa: E402
import drawing  # noqa: E402
import sheets  # noqa: E402
import thin  # noqa: E402


class Dress:
	# How a model is dressed. sheets: {material: texels a side}; sheet(part,
	# island, finish) -> the material a face wears, one not in `sheets` a flat
	# colour; share(island, finish) -> its part of its sheet's density; colours,
	# surfaces: by finish, linear colour and (roughness, metalness); paint(places
	# in metres, finish, names, island, islands, texel in mm, sheet) -> colour and
	# (roughness, metalness) of each; reach: how far the occlusion's rays go, m;
	# poses: {sheet: {node: (turn, shift)}}, how the nodes stand while its
	# occlusion is worked out, at rest where it is not named; under None, for
	# the sheets not named
	def __init__(self, name, sheets, sheet, share, colours, surfaces, paint, reach=0.5, shaded=2048, poses=None):
		self.poses = poses or {}
		self.name, self.sheets, self.sheet, self.share, self.colours, self.surfaces, self.paint, self.reach, self.shaded = name, sheets, sheet, share, colours, surfaces, paint, reach, shaded


def export(parts, rig, path, dress, draft=False, folder=None, bends=(), images=None, normals={}):
	# parts: {node: Part}; rig: {node: (its place, metres, and its parent)},
	# nodes not in it at the origin; bends: {node: f(points) -> bent points}, a
	# shape key "flex" each. A draft wears flat colours by finish. images: a
	# folder the painted sheets are kept in for a look. normals: {node: each
	# corner's (T, 3, 3)} for those already cut into triangles and shaded (thin.py)
	made, objects, corners, texel = {}, {}, {}, {}
	if not draft:
		for name, size in dress.sheets.items():
			corners[name], scale = sheets.layout(parts, lambda n, i, f, name=name: dress.sheet(n, i, f) == name, dress.share, size)
			texel[name] = 1000 / scale

	def material(name, finish):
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
			panes = [i for i, n in enumerate(slots) if "glass" in n]
			if panes:   # on corners of their own, so the bake can move them away
				bmesh.ops.split(bm, geom=[f for f in bm.faces if f.material_index in panes])
			bm.to_mesh(mesh)
			bm.free()
		if mesh.validate(verbose=True):
			raise RuntimeError(f"{name}: the mesh had faces Blender finds invalid")
		if name in normals:
			mesh.shade_smooth()
			asked = np.asarray(normals[name], np.float32).reshape(-1, 3)
			mesh.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", asked.ravel())      # as they are: normals_split_custom_set() averages those a degree or two apart
			mesh.update()
			back = np.empty(len(mesh.loops) * 3, np.float32)
			mesh.corner_normals.foreach_get("vector", back)
			turned = np.degrees(np.arccos(np.clip((back.reshape(-1, 3) * asked).sum(1), -1, 1)))
			if not turned.max() <= 0.2:     # so worded, a corner whose shading is no number fails too
				raise RuntimeError(f"{name}: {(~(turned <= 0.2)).sum()} corners shaded up to {turned.max():.0f} degrees off what was asked")
			thin.creased(mesh, asked)
		else:
			mesh.set_sharp_from_angle(angle=math.radians(32))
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
		thing.location = rig.get(name, ((0, 0, 0), None))[0]
	bpy.context.view_layer.update()
	if not draft:
		painted(parts, {n: objects[n] for n in parts}, corners, texel, made, dress, folder, images)
	for name, thing in objects.items():
		at, parent = rig.get(name, ((0, 0, 0), None))
		thing.rotation_euler, thing.location = (0, 0, 0), at
		if parent:
			thing.parent = objects[parent]
			thing.location = np.array(at, float) - np.array(rig[parent][0], float)
	bpy.context.view_layer.update()
	for thing in objects.values():
		if thing.data:
			thing.data.attributes.remove(thing.data.attributes["copy"])
	# without a shading of its own for the bend (bowed): asked for one, the exporter works out the rest's afresh as well, smooth over every sharp edge
	bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", export_yup=True, use_selection=False, export_apply=False, export_animations=False, export_extras=False, export_morph=True, export_morph_normal=False)
	upheld(path, {name: thing for name, thing in objects.items() if thing.data})
	if bends:
		bowed(path, bends, {name: np.array(rig[name][0], float) if name in rig else np.zeros(3) for name in bends})
	return objects


def opened(path):
	# A file's document, its data, and what reads an accessor as rows so many wide
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20 : 20 + size]), raw[28 + size :]

	def read(i, wide):
		a = document["accessors"][i]
		kind = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
		return np.frombuffer(data, kind, a["count"] * wide, document["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)
	return document, data, read


def bowed(path, bends, origins):
	# Writes each shape key's shading: how far every corner's normal turns as its skin bends, taken from the bend itself, 0.1 mm either way along the skin
	document, data, read = opened(path)
	data, axes = bytearray(data), np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)     # the file's x, y, z from Blender's
	unit = lambda v: v / np.linalg.norm(v, axis=1)[:, None]
	for node in document["nodes"]:
		for p in document["meshes"][node["mesh"]]["primitives"] if node["name"] in bends and "mesh" in node else []:
			at, normal = (read(p["attributes"][k], 3).astype(float) @ axes for k in ("POSITION", "NORMAL"))
			at, normal, bend = at + origins[node["name"]], unit(normal), bends[node["name"]]
			one = unit(np.cross(normal, np.eye(3)[np.abs(normal).argmin(1)]))
			ways = [bend(at + 1e-4 * v) - bend(at - 1e-4 * v) for v in (one, np.cross(normal, one))]
			turn = ((unit(np.cross(*ways)) - normal) @ axes.T).astype("<f4").tobytes()
			data += b"\0" * (-len(data) % 4)
			document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(turn)})
			document["accessors"].append({"bufferView": len(document["bufferViews"]) - 1, "componentType": 5126, "count": len(at), "type": "VEC3"})
			p["targets"][0]["NORMAL"] = len(document["accessors"]) - 1
			data += turn
	document["buffers"][0]["byteLength"] = len(data)
	text = json.dumps(document, separators=(",", ":")).encode()
	text += b" " * (-len(text) % 4)
	data += b"\0" * (-len(data) % 4)
	Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data)


def upheld(path, objects):
	# Every corner in the file shaded as its mesh has it here
	document, _, read = opened(path)
	left, most = set(objects), 0.0
	for node in document["nodes"]:
		if node["name"] not in left or "mesh" not in node:
			continue
		left.remove(node["name"])
		mesh = objects[node["name"]].data
		mesh.calc_loop_triangles()
		corner, slot, given = np.empty(len(mesh.loop_triangles) * 3, np.int32), np.empty(len(mesh.loop_triangles), np.int32), np.empty(len(mesh.loops) * 3, np.float32)
		mesh.loop_triangles.foreach_get("loops", corner)
		mesh.loop_triangles.foreach_get("material_index", slot)
		mesh.corner_normals.foreach_get("vector", given)
		given = given.reshape(-1, 3)[corner].reshape(-1, 3, 3)
		names = [m.name for m in mesh.materials]
		for p in document["meshes"][node["mesh"]]["primitives"]:
			finish = document["materials"][p["material"]]["name"]
			wrote, asked = read(p["attributes"]["NORMAL"], 3)[read(p["indices"], 1)[:, 0]].reshape(-1, 3, 3), given[slot == names.index(finish)]
			if wrote.shape != asked.shape:
				raise RuntimeError(f"{node['name']}: {len(wrote)} triangles of {finish} in the file, of {len(asked)}")
			off = np.degrees(np.arccos(np.clip(wrote[..., 0] * asked[..., 0] - wrote[..., 2] * asked[..., 1] + wrote[..., 1] * asked[..., 2], -1, 1)))
			most = max(most, off.max())
			if not off.max() <= 0.5:     # so worded, a corner whose shading is no number fails too
				raise RuntimeError(f"{node['name']}: {(~(off <= 0.5)).sum()} corners of {finish} shaded up to {off.max():.0f} degrees off in the file")
	if left:
		raise RuntimeError(f"not in the file: {', '.join(sorted(left))}")
	print(f"shading: as given in the file, to {most:.2f} degrees", flush=True)


def painted(parts, objects, corners, texel, made, dress, folder, images):
	# The sheets' colour and surface maps (occlusion, roughness, metalness), onto their materials
	things, copies = list(objects.values()), {}
	for name, thing in objects.items():
		mesh = thing.data
		flags, starts = np.empty(len(mesh.polygons), np.int32), np.empty(len(mesh.polygons), np.int32)
		mesh.attributes["copy"].data.foreach_get("value", flags)
		mesh.polygons.foreach_get("loop_start", starts)
		copies[name] = np.repeat(flags, np.diff(np.append(starts, len(mesh.loops)))).astype(np.float32)
	shades, rests = {}, {name: thing.matrix_world.copy() for name, thing in objects.items()}
	panes = []     # glass shades nothing: its corners stand far off while the occlusion is baked
	for thing in things:
		slots = [i for i, slot in enumerate(thing.material_slots) if "glass" in slot.material.name]
		mesh = thing.data
		corner = np.unique([v for polygon in mesh.polygons if polygon.material_index in slots for v in polygon.vertices]).astype(int)
		if len(corner):
			for points in [mesh.vertices, *([mesh.shape_keys.key_blocks[0].data] if mesh.shape_keys else [])]:
				at = np.empty(len(mesh.vertices) * 3, np.float32)
				points.foreach_get("co", at)
				panes.append((mesh, points, at.copy()))
				at.reshape(-1, 3)[corner] += 1000
				points.foreach_set("co", at)
			mesh.update()
	for pose in [None, *(p for p in dress.poses if p)]:
		wanted = {n: size for n, size in dress.sheets.items() if (n == pose if pose else n not in dress.poses)}
		if not wanted:
			continue
		for name, thing in objects.items():
			turn, shift = dress.poses.get(pose, {}).get(name, (np.eye(3), np.zeros(3)))     # None: how they stand for the rest
			stand = np.eye(4)
			stand[:3, :3], stand[:3, 3] = turn, shift
			thing.matrix_world = Matrix(stand.tolist()) @ rests[name]
		bpy.context.view_layer.update()
		key = cache.Key("occlusion" + (f".{pose}" if pose else ""))
		key.meshes(things)
		key.add([dress.reach, dress.shaded], *(np.vstack([q for rows in corners[n].values() for q in rows.values()]).astype(np.float32).tobytes() for n in wanted))
		key.code(sheets.occlusion)
		shades |= cache.fetch(folder, "occlusion" + (f".{pose}" if pose else ""), key, things, lambda: sheets.occlusion(things, copies, wanted, dress.shaded, dress.reach))
		print(f"shaded: {', '.join(wanted)}", flush=True)
	for name, thing in objects.items():
		thing.matrix_world = rests[name]
	for mesh, points, at in panes:
		points.foreach_set("co", at)
		mesh.update()
	bpy.context.view_layer.update()
	names, place = sorted(dress.colours), Path(images or tempfile.mkdtemp())
	for name, size in dress.sheets.items():
		where, finish, island, islands = sheets.raster(parts, corners[name], names, size)
		covered = finish >= 0
		at = np.flatnonzero(covered)
		to, of = sheets.spread(covered)
		image, sheen = np.empty((size * size, 3), np.uint8), np.empty((size * size, 3), np.uint8)
		sheen[:] = (255, 140, 0)
		where, finish, island = (q.reshape(size * size, *q.shape[2:]) for q in (where, finish, island))
		total = np.zeros(3)
		for a in range(0, len(at), 1 << 21):
			k = at[a : a + (1 << 21)]
			shade = np.clip(sheets.finer(shades[name], k // size, k % size, size), 0, 1)
			colour, surface = dress.paint(where[k].astype(float), finish[k], names, island[k], islands, texel[name], name)
			total += colour.sum(0)
			image[k] = drawing.encoded(colour) * 255 + 0.5
			sheen[k, 0] = shade * 255 + 0.5
			sheen[k, 1:] = np.clip(surface, 0, 1) * 255 + 0.5
		bare = ~covered.reshape(-1)
		image[bare] = (drawing.encoded(total / max(len(at), 1)) * 255 + 0.5).astype(np.uint8)
		image[to], sheen[to] = image[of], sheen[of]
		del where, finish, island, bare
		half = sheen.reshape(size // 2, 2, size // 2, 2, 3).mean((1, 3)).astype(np.uint8)
		wear(made[name], sheets.picture(image.reshape(size, size, 3), place / f"{dress.name}_{name}.jpg", 91), sheets.picture(half, place / f"{dress.name}_{name}_surface.jpg", 88))
		print(f"{name}: painted, {covered.mean():.0%} of its texels, {texel[name]:.2f} mm each", flush=True)


def wear(material, colour, surface):
	# A material's colour, and its occlusion, roughness and metalness from one image as glTF packs them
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
