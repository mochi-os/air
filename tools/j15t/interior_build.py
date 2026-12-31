# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the cockpit the pilot sits in (interior.py): one skinned mesh a painted sheet, every control a bone, and the points
# file the game's cockpit.ts reads. The J-20's, with this cockpit's own parts.
#
#   blender -b --factory-startup --python-exit-code 1 -P interior_build.py -- OUT.glb OUT.json [--quick] [--cache DIR] [--images DIR]
#
# --quick paints small sheets, for a look, on every face: a whole build's are fewer (thin.py), without those the pilot can never
# see (unseen_seat.py).
import json, math, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent)]      # our own modules before the shared ones of the same name
from mathutils import Matrix, Vector  # noqa: E402
import cache  # noqa: E402
import interior  # noqa: E402
import lining  # noqa: E402
import paint  # noqa: E402
import sheets  # noqa: E402
import slivers  # noqa: E402
import thin  # noqa: E402
import unseen  # noqa: E402
import unseen_seat  # noqa: E402

SHEETS = {"cockpit": 4096, "cockpit_shell": 4096, "cockpit_seat": 2048}
MESHES = {"cockpit": "panels", "cockpit_shell": "panels_shell", "cockpit_seat": "panels_seat", "display": "screens", "lights": "lenses", "glass": "combiner"}
PLAIN = {"screen": "display", "lens": "lights", "combiner": "glass"}      # each a flat colour the game lights itself
GLASS = (0.66, 0.92, 0.74, 0.13)      # greener than clear, as j15-cctv7-panel looks through it
SHELL = {"tub": 0.45, "coaming": 0.9, "display": 1.0, "combiner": 1.0, "unit": 0.9, "wall": 0.8, "floor": 0.6, "fill": 0.3}
WORKED = {"seat": 0.8, "stick": 1.0, "throttle": 1.0, "pedal": 0.5}
OFF = 0.0001     # metres a surface may move in fewer faces: a fifth of a pixel at the closest zoom
ASKED = "asked"      # each corner's normal, kept beside the one Blender shades by
REACH = 1.6      # how far the occlusion's rays go, metres: across the whole cockpit


def sheet(node, island, finish):
	# The material a face wears
	word = island.split(".")[0]
	if finish in PLAIN and not (finish == "lens" and word == "display"):      # the head-up display's own lens is painted
		return PLAIN[finish]
	if island.startswith("display.display"):
		return "cockpit"
	return "cockpit_seat" if word in WORKED else "cockpit_shell" if word in SHELL else "cockpit"


def share(node, island, finish):
	word = island.split(".")[0]
	least = 0.4 if finish == "dark" else 1.0
	return least if island.startswith("display.display") else least * (SHELL | WORKED).get(word, 1.0)


def plain(name):
	m = bpy.data.materials.new(name)
	m.use_nodes = True
	shader = m.node_tree.nodes["Principled BSDF"]
	finish = next((f for f, one in PLAIN.items() if one == name), "black")
	colour = GLASS if name == "glass" else (*lining.COLOURS[finish].tolist(), 1)
	shader.inputs["Base Color"].default_value = (*colour[:3], 1)
	shader.inputs["Roughness"].default_value, shader.inputs["Metallic"].default_value = (0.05, 0) if name == "glass" else lining.SURFACES[finish]
	if name == "glass":
		shader.inputs["Alpha"].default_value = colour[3]
		m.surface_render_method = "BLENDED"
	m.use_backface_culling = True
	return m


def lean(parts, m, options):
	# The parts in fewer faces and without those the pilot never sees, and the shading each corner had
	fewer = thin.thinned(parts, options.get("--cache"), within=OFF)
	keep = unseen_seat.kept({name: part for name, (part, _) in fewer.items()}, m)
	left = {name: unseen.left(part, normals, keep[name]) for name, (part, normals) in fewer.items()}
	gone = [name for name, (part, _) in left.items() if not part.faces]
	if gone:
		raise RuntimeError(f"nothing of {gone} is ever seen")
	return {name: part for name, (part, _) in left.items()}, {name: normals for name, (_, normals) in left.items()}


def shaded(mesh, given=None):
	# Every corner's place and its normal, held to those it was given
	back, at, on = np.empty(len(mesh.loops) * 3, np.float32), np.empty(len(mesh.vertices) * 3, np.float32), np.empty(len(mesh.loops), np.int32)
	mesh.corner_normals.foreach_get("vector", back)
	mesh.vertices.foreach_get("co", at)
	mesh.loops.foreach_get("vertex_index", on)
	if given is not None:
		turned = np.degrees(np.arccos(np.clip((back.reshape(-1, 3) * given.reshape(-1, 3)).sum(1), -1, 1)))
		if not turned.max() <= 0.2:
			raise RuntimeError(f"{mesh.name}: {(turned > 0.2).sum()} corners shaded up to {turned.max():.0f} degrees off what was asked")
	return np.concatenate([at.reshape(-1, 3)[on], back.reshape(-1, 3)], 1)


def restored(mesh):
	# Every corner's shading as it was asked for, from the copy kept under another name: parting a joined mesh has brought whole
	# runs of its parts out shaded otherwise, on one machine and not on another
	asked = np.empty(len(mesh.loops) * 3, np.float32)
	mesh.attributes[ASKED].data.foreach_get("vector", asked)
	mesh.attributes.remove(mesh.attributes[ASKED])
	held = mesh.attributes.get("custom_normal")
	if held is not None:
		mesh.attributes.remove(held)
	mesh.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", asked)
	mesh.update()
	shaded(mesh, asked)


def added(rows):
	# Each place's normals added together: the places in one order, and their sums
	places, of = np.unique(rows[:, :3], axis=0, return_inverse=True)
	total = np.zeros((len(places), 3))
	np.add.at(total, of.ravel(), rows[:, 3:])
	return places, total


def made(parts, sizes, normals):
	# Every node a mesh of its own where it stands at rest, its faces laid on their sheets
	corners, texel, materials, objects, shading = {}, {}, {}, {}, {}
	for name, size in sizes.items():
		corners[name], scale = sheets.layout(parts, lambda n, i, f, name=name: sheet(n, i, f) == name, share, size)
		texel[name] = 1000 / scale
	for name, part in parts.items():
		mesh = bpy.data.meshes.new(name)
		mesh.from_pydata([tuple(v) for v in part.vertices], [], part.faces)
		wears = [sheet(name, i, f) for i, f in zip(part.islands, part.finishes)]
		slots = sorted(set(wears))
		for n in slots:
			if n not in materials:
				materials[n] = plain(n)
			mesh.materials.append(materials[n])
		uv = mesh.uv_layers.new(name="atlas")
		for k, (polygon, wear, smooth) in enumerate(zip(mesh.polygons, wears, part.smooth)):
			polygon.material_index, polygon.use_smooth = slots.index(wear), smooth
			if wear in corners:
				for loop, at in zip(polygon.loop_indices, corners[wear][name][k] / sizes[wear]):
					uv.data[loop].uv = at
		if name not in normals:
			bm = bmesh.new()
			bm.from_mesh(mesh)
			before = sum(f.calc_area() for f in bm.faces)
			bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-5)
			bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
			lost = 1 - sum(f.calc_area() for f in bm.faces) / before
			if abs(lost) > 1e-4:      # two sheets back to back on the same corners would lose one
				raise RuntimeError(f"{name}: joining its lofts lost {lost:.4%} of its area")
			bm.to_mesh(mesh)
			bm.free()
		if mesh.validate(verbose=True):
			raise RuntimeError(f"{name}: the mesh had faces Blender finds invalid")
		if name not in normals:
			mesh.set_sharp_from_angle(angle=math.radians(thin.CREASE))
		if normals:      # all of them carry their shading so, or joined into one mesh the rest would have none
			given = np.empty(len(mesh.loops) * 3, np.float32)
			mesh.corner_normals.foreach_get("vector", given)
			given = normals[name].astype(np.float32).ravel() if name in normals else given
			sheets.given(mesh, given)
			shading[name] = shaded(mesh, given)
			mesh.attributes.new(ASKED, "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", given)
		thing = objects[name] = bpy.data.objects.new(name, mesh)
		bpy.context.scene.collection.objects.link(thing)
	return objects, corners, texel, materials, shading


def facing(part, k):
	v = np.array([part.vertices[i] for i in part.faces[k]])
	n = np.cross(v[1:-1] - v[0], v[2:] - v[0]).sum(0)
	return n / max(np.linalg.norm(n), 1e-12)


def painted(parts, objects, corners, texel, materials, sizes, options):
	# The sheets' colour, surface (occlusion, roughness, metalness) and relief, onto their materials; the glass shades nothing
	things = [o for n, o in objects.items() if n != "pane"]
	shaded = 512 if "--quick" in options else 2048
	key = cache.Key("occlusion")
	key.meshes(things)
	key.add([REACH, shaded], *(np.vstack([q for rows in corners[n].values() for q in rows.values()]).astype(np.float32).tobytes() for n in sizes))
	key.add(*sheets.shading(things))
	key.code(sheets.occlusion)
	if "pane" in objects:
		objects["pane"].hide_render = True
	shades = cache.fetch(options.get("--cache"), "occlusion", key, things, lambda: sheets.occlusion(things, sizes, shaded, REACH))
	sky = slivers.Sky(things, REACH)
	for thing in things:      # Blender 5.0.1 goes on reading the given normals from memory it has freed once a cached bake's UVs are laid back
		thing.data.update()
	if "pane" in objects:
		objects["pane"].hide_render = False
	place, names = Path(options.get("--images") or tempfile.mkdtemp()), sorted(lining.COLOURS)
	for name, size in sizes.items():
		where, face, owners = sheets.raster(parts, corners[name], size)
		covered, where, face = face >= 0, where.reshape(-1, 3), face.reshape(-1)
		at, (to, of) = np.flatnonzero(covered), sheets.spread(covered)
		finish = np.array([names.index(parts[n].finishes[k]) for n, k in owners])
		normal = np.array([facing(parts[n], k) for n, k in owners], np.float32)
		isle, coarse = sheets.islands(parts, lambda q: face[q], owners, size, shades[name])
		shade = slivers.Shade(shades[name], coarse, isle, owners, parts, corners[name], size, sky)
		image, sheen = np.empty((size * size, 3), np.uint8), np.empty((size * size, 3), np.uint8)
		sheen[:], lines = (255, 140, 0), np.zeros(size * size, np.uint8)
		total = np.zeros(3)
		for a in range(0, len(at), 1 << 19):
			k = at[a : a + (1 << 19)]
			f = face[k]
			colour, surface, low = lining.paint(where[k].astype(float) * 1000, normal[f].astype(float), finish[f], names, texel[name])
			total += colour.sum(0, dtype=float)
			image[k] = paint.encoded(colour) * 255 + 0.5
			sheen[k, 0] = np.clip(shade.at(k // size, k % size, isle[f], f, where[k]), 0, 1) * 255 + 0.5
			sheen[k, 1:] = surface * 255 + 0.5
			lines[k] = low * 255 + 0.5
		image[~covered.reshape(-1)] = (paint.encoded(total / max(len(at), 1)) * 255 + 0.5).astype(np.uint8)
		image[to], sheen[to] = image[of], sheen[of]
		used, half = covered.mean(), sheen.reshape(size // 2, 2, size // 2, 2, 3).mean((1, 3)).round().astype(np.uint8)
		del where, face, at, to, of, sheen
		relief = sheets.picture(sheets.grooved(lines.reshape(size, size), covered, lining.DEEP / texel[name]), place / f"j15t_{name}_relief.jpg", 94)
		sheets.wear(materials[name], sheets.picture(image.reshape(size, size, 3), place / f"j15t_{name}.jpg", 91), sheets.picture(half, place / f"j15t_{name}_surface.jpg", 88), relief)
		print(f"{name}: painted, {used:.0%} of its texels, {texel[name]:.2f} mm each", flush=True)


def skinned(objects, rig, shading):
	# The nodes gathered into one skinned mesh a material, every joint a bone whose head is its hinge and whose rest is
	# unturned in the game's axes; what rides no joint hangs from the bone `fixed`. rig: {joint: (its place, its parent)}
	data = bpy.data.armatures.new("cockpit")
	frame = bpy.data.objects.new("cockpit", data)
	bpy.context.scene.collection.objects.link(frame)
	bpy.context.view_layer.objects.active = frame
	bpy.ops.object.mode_set(mode="EDIT")
	bones = {}
	for name in ("fixed", *rig):
		bone = bones[name] = data.edit_bones.new(name)
		bone.head = Vector([float(v) for v in rig[name][0]]) if name in rig else Vector((0, 0, 0))
		bone.tail, bone.roll = bone.head + Vector((0, 0, 0.02)), 0
	for name, (_, parent) in rig.items():
		bones[name].parent = bones[parent or "fixed"]
	bpy.ops.object.mode_set(mode="OBJECT")
	want = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))
	for bone in data.bones:
		if max(abs(v) for row in (bone.matrix_local.to_3x3() - want) for v in row) > 1e-6:
			raise RuntimeError(f"{bone.name}: its bone stands turned at rest")
	bpy.ops.object.select_all(action="DESELECT")
	for name, thing in objects.items():
		thing.vertex_groups.new(name=name if name in rig else "fixed").add(range(len(thing.data.vertices)), 1.0, "REPLACE")
		thing.select_set(True)
	bpy.context.view_layer.objects.active = objects["fixed"]
	bpy.ops.object.join()
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.mesh.separate(type="MATERIAL")
	bpy.ops.object.mode_set(mode="OBJECT")
	for thing in [o for o in bpy.context.scene.collection.objects if o.type == "MESH"]:
		worn = {thing.material_slots[p.material_index].material.name for p in thing.data.polygons}
		if len(worn) != 1:
			raise RuntimeError(f"{thing.name} wears {sorted(worn)}")
		thing.name = thing.data.name = MESHES[worn.pop()]
		bpy.context.view_layer.objects.active = thing
		bpy.ops.object.material_slot_remove_unused()
		thing.parent = frame
		thing.modifiers.new("cockpit", "ARMATURE").object = frame
		print(f"{thing.name}: {sum(len(p.vertices) - 2 for p in thing.data.polygons)} triangles")
	if shading:
		for thing in [o for o in bpy.context.scene.collection.objects if o.type == "MESH"]:
			restored(thing.data)
		was, now = np.concatenate(list(shading.values())), np.concatenate([shaded(o.data) for o in bpy.context.scene.collection.objects if o.type == "MESH"])
		(places, before), (others, after) = (added(rows) for rows in (was, now))
		if len(was) != len(now) or not np.array_equal(places, others) or not np.abs(before - after).max() <= 0.01:      # said so that no number fails too
			raise RuntimeError(f"the shading of {len(was)} corners came out as another on {len(now)}")


def main():
	arguments, options = sys.argv[sys.argv.index("--") + 1 :], {}
	for name in ("--cache", "--images"):
		if name in arguments:
			options[name] = arguments.pop(arguments.index(name) + 1)
			arguments.remove(name)
			Path(options[name]).mkdir(parents=True, exist_ok=True)
	if "--quick" in arguments:
		arguments.remove("--quick")
		options["--quick"] = True
	bpy.ops.wm.read_factory_settings(use_empty=True)
	pit, glass = interior.given()
	m = interior.assemble()
	parts = {n: p for n, p in sorted(interior.whole(m, pit).items()) if p.faces}
	document = interior.document(m, parts)
	normals = {}
	if "--quick" not in options:
		parts, normals = lean(parts, m, options)
	parts["pane"] = glass
	unknown = {f for p in parts.values() for f in p.finishes} - set(lining.COLOURS) - {"combiner"}
	if unknown:
		raise ValueError(f"finishes without a colour: {sorted(unknown)}")
	rig = {n: (interior.metres(j["at"]), j["parent"]) for n, j in m.joints.items()}
	sizes = {k: v // 4 if "--quick" in options else v for k, v in SHEETS.items()}
	objects, corners, texel, materials, shading = made(parts, sizes, normals)
	painted(parts, objects, corners, texel, materials, sizes, options)
	skinned(objects, rig, shading)
	bpy.ops.export_scene.gltf(filepath=arguments[0], export_format="GLB", export_yup=True, use_selection=False, export_apply=False, export_animations=False, export_extras=False, export_morph=False, export_skins=True)
	Path(arguments[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
