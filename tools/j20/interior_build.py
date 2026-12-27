# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the cockpit the pilot sits in (interior.py): one skinned mesh a painted sheet, every control a bone, and the points
# file the game's cockpit.ts reads.
#
#   blender -b --factory-startup --python-exit-code 1 -P interior_build.py -- OUT.glb OUT.json [--quick] [--cache DIR] [--images DIR]
#
# --quick paints small sheets, for a look.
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
import lid  # noqa: E402
import lining  # noqa: E402
import mesh as solid  # noqa: E402
import paint  # noqa: E402
import seated  # noqa: E402
import sheets  # noqa: E402
import thin  # noqa: E402
import unseen  # noqa: E402

SHEETS = {"cockpit": 4096, "cockpit_shell": 4096, "cockpit_seat": 2048}
MESHES = {"cockpit": "panels", "cockpit_shell": "panels_shell", "cockpit_seat": "panels_seat", "display": "screens", "lights": "lenses", "glass": "combiner"}
PLAIN = {"screen": "display", "lens": "lights", "combiner": "glass"}      # each a flat colour the game lights itself
GLASS = (0.80, 0.93, 0.86, 0.12)
SHELL = {"tub": 0.45, "hood": 1.0, "display": 1.0, "combiner": 1.0, "wall": 0.8, "floor": 0.6, "fill": 0.3, "lid": 0.6}
WORKED = {"seat": 0.8, "stick": 1.0, "throttle": 1.0, "pedal": 0.5}
OPEN = (*lid.CLOSED, "tub.ledge", "tub.lug", "tub.catch")      # what shows only while the lid stands open: its shade is that pose's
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


def made(parts, sizes):
	# Every node a mesh of its own where it stands at rest, its faces laid on their sheets
	corners, texel, materials, objects = {}, {}, {}, {}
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
		mesh.set_sharp_from_angle(angle=math.radians(thin.CREASE))
		thing = objects[name] = bpy.data.objects.new(name, mesh)
		bpy.context.scene.collection.objects.link(thing)
	return objects, corners, texel, materials


def shown(parts, joints, options):
	# The parts without the faces nobody in the seat can see, and those by themselves: they still stand in the light's way
	key = cache.Key("seated")
	for name, part in parts.items():
		key.add(name, np.array(part.vertices, np.float32).tobytes(), [[int(i) for i in f] for f in part.faces], list(part.finishes))
	key.add({n: [np.asarray(j[k], float).tolist() for k in ("at", "axis")] + [j["parent"], j["motion"], [[float(v) for v in row] for row in j["keys"]]] for n, j in joints.items()}, Path(seated.__file__).read_bytes())
	with tempfile.TemporaryDirectory() as place:
		keep = cache.fetch(options.get("--cache"), "seated", key, [], lambda: seated.kept(parts, Path(place) / "keep.npz"))
	return ({n: q for n, q in ((n, unseen.left(p, None, keep[n])[0]) for n, p in parts.items()) if q.faces}, {n: unseen.left(p, None, ~keep[n])[0] for n, p in parts.items()})


def shades(name, parts):
	# What is left out of the model, in the scene while its occlusion is baked
	part = solid.joining(*parts)
	data = bpy.data.meshes.new(name)
	data.from_pydata([tuple(v) for v in part.vertices], [], part.faces)
	thing = bpy.data.objects.new(name, data)
	bpy.context.scene.collection.objects.link(thing)
	return thing


def opened(joints, by):
	# How the lid stands, open by so much
	at = Vector([float(v) for v in interior.metres(joints["canopy"]["at"])])
	return Matrix.Translation(at) @ Matrix.Rotation(-by * float(joints["canopy"]["keys"][-1][1]), 4, "Y") @ Matrix.Translation(-at)


def facing(part, k):
	v = np.array([part.vertices[i] for i in part.faces[k]])
	n = np.cross(v[1:-1] - v[0], v[2:] - v[0]).sum(0)
	return n / max(np.linalg.norm(n), 1e-12)


def painted(parts, objects, corners, texel, materials, sizes, options, dark, joints):
	# The sheets' colour, surface (occlusion, roughness, metalness) and relief, onto their materials; the glass shades nothing
	things = [o for n, o in objects.items() if n != "pane"]
	shaded = 512 if "--quick" in options else 2048
	if "pane" in objects:
		objects["pane"].hide_render = True
	baked = []
	for by in (0.0, 1.0):      # with the lid shut, and open
		key = cache.Key("occlusion")
		key.meshes([*things, *dark])
		key.add([REACH, shaded, by, np.asarray(joints["canopy"]["at"], float).tolist(), joints["canopy"]["keys"]], *(np.vstack([q for rows in corners[n].values() for q in rows.values()]).astype(np.float32).tobytes() for n in sizes))
		key.code(sheets.occlusion)
		for thing in (objects["canopy_gone"], dark[1]):
			thing.matrix_world = opened(joints, by)
		bpy.context.view_layer.update()
		baked.append(cache.fetch(options.get("--cache"), f"occlusion_{by:.0f}", key, things, lambda: sheets.occlusion(things, sizes, shaded, REACH)))
	for thing in (objects["canopy_gone"], dark[1]):
		thing.matrix_world = Matrix.Identity(4)
	bpy.context.view_layer.update()
	if "pane" in objects:
		objects["pane"].hide_render = False
	place, names = Path(options.get("--images") or tempfile.mkdtemp()), sorted(lining.COLOURS)
	for name, size in sizes.items():
		where, face, owners = sheets.raster(parts, corners[name], size)
		covered, where, face = face >= 0, where.reshape(-1, 3), face.reshape(-1)
		at, (to, of) = np.flatnonzero(covered), sheets.spread(covered)
		finish = np.array([names.index(parts[n].finishes[k]) for n, k in owners])
		normal = np.array([facing(parts[n], k) for n, k in owners], np.float32)
		isle, coarse = sheets.islands(parts, face, owners, shaded)
		shade = [sheets.quieted(b[name], coarse) for b in baked]
		stood = np.array([parts[n].islands[k].startswith(OPEN) for n, k in owners])
		image, sheen = np.empty((size * size, 3), np.uint8), np.empty((size * size, 3), np.uint8)
		sheen[:], lines = (255, 140, 0), np.zeros(size * size, np.uint8)
		total = np.zeros(3)
		for a in range(0, len(at), 1 << 19):
			k = at[a : a + (1 << 19)]
			f = face[k]
			colour, surface, low = lining.paint(where[k].astype(float) * 1000, normal[f].astype(float), finish[f], names, texel[name])
			total += colour.sum(0, dtype=float)
			image[k] = paint.encoded(colour) * 255 + 0.5
			light = [sheets.finer(s, coarse, k // size, k % size, isle[f], size) for s in shade]
			sheen[k, 0] = np.clip(np.where(stood[f], light[1], light[0]), 0, 1) * 255 + 0.5
			sheen[k, 1:] = surface * 255 + 0.5
			lines[k] = low * 255 + 0.5
		image[~covered.reshape(-1)] = (paint.encoded(total / max(len(at), 1)) * 255 + 0.5).astype(np.uint8)
		image[to], sheen[to] = image[of], sheen[of]
		used, half = covered.mean(), sheen.reshape(size // 2, 2, size // 2, 2, 3).mean((1, 3)).round().astype(np.uint8)
		del where, face, at, to, of, sheen
		relief = sheets.picture(sheets.grooved(lines.reshape(size, size), covered, lining.DEEP / texel[name]), place / f"j20_{name}_relief.jpg", 94)
		sheets.wear(materials[name], sheets.picture(image.reshape(size, size, 3), place / f"j20_{name}.jpg", 91), sheets.picture(half, place / f"j20_{name}_surface.jpg", 88), relief)
		print(f"{name}: painted, {used:.0%} of its texels, {texel[name]:.2f} mm each", flush=True)


def skinned(objects, rig):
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
	parts, left = shown(parts, m.joints, options)
	parts["pane"] = glass
	unknown = {f for p in parts.values() for f in p.finishes} - set(lining.COLOURS) - {"combiner"}
	if unknown:
		raise ValueError(f"finishes without a colour: {sorted(unknown)}")
	rig = {n: (interior.metres(j["at"]), j["parent"]) for n, j in m.joints.items()}
	sizes = {k: v // 4 if "--quick" in options else v for k, v in SHEETS.items()}
	objects, corners, texel, materials = made(parts, sizes)
	dark = shades("unseen", [q for n, q in left.items() if n != "canopy_gone"]), shades("unseen_lid", [left["canopy_gone"]])
	painted(parts, objects, corners, texel, materials, sizes, options, dark, m.joints)
	for thing in dark:
		bpy.data.objects.remove(thing)
	skinned(objects, rig)
	bpy.ops.export_scene.gltf(filepath=arguments[0], export_format="GLB", export_yup=True, use_selection=False, export_apply=False, export_animations=False, export_extras=False, export_morph=False, export_skins=True)
	Path(arguments[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
