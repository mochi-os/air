# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the J-20 (claude/plans/air-j20.md, Contract) from nothing on each
# run: airframe.py has the shapes, parts.py the nodes and joints; this lays
# them out in Blender, paints them on sheets (sheets.py, paint.py) and writes
# the model, its points file and its landmarks.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft] [--small] [--cache DIR] [--images DIR]
#   --draft: flat colours by finish; --small: sheets a quarter of their size, for a look; --images: where the painted sheets are kept
import json, math, struct, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np
from io_scene_gltf2.blender.exp.primitive_extract import PrimitiveCreator

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from mathutils import Matrix  # noqa: E402
import cache  # noqa: E402
import flex  # noqa: E402
import lid  # noqa: E402
import look  # noqa: E402
import mesh  # noqa: E402
import paint  # noqa: E402
import parts as built  # noqa: E402
import points  # noqa: E402
import sheets  # noqa: E402
import slivers  # noqa: E402
import thin  # noqa: E402
import unseen  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1 :]
CLEAR = {"glass": 0.32, "combiner": 0.3}

# The painted sheets, texels a side: each a material of its own, all else a flat colour
SHEETS = {"paint": 8192, "team": 8192, "metal": 4096, "fitting": 4096, "store": 4096, "cockpit": 4096}
STORES = ("pylon", "tank", "rack", "rail")      # nodes a loadout shows: a sheet of their own, and no shade on the rest
PLAIN = ("glass", "combiner", "glass_amber", "glass_red", "lamp_green", "lamp_red", "lamp_white", "strip", "lens")
# How the jet stands while a sheet's occlusion is worked out, at rest where it is not named: insides open. The cockpit's is at rest too, but for what the canopy shuts down on
OPEN = {"fitting": {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0, "bay.main": 1.0, "bay.left.door": 1.0, "bay.right.door": 1.0, "bay.left.rail": 1.0, "bay.right.rail": 1.0, "probe": 1.0, "parachute": 1.0}, "cockpit": {"canopy": 1.0}}
PAINTED = ("skin", "edge", "radome", "frame", "aerial", "window")      # what wears the charts of paint.py
RELIEF, DEEP = ("paint", "team", "store"), 0.0015      # the sheets whose joints and fasteners catch the light, and how deep the darkest lies, metres
REACH, SHADED = 0.6, 2048      # how far the occlusion's rays go, metres, and its texels a side


def sheet(node, island, finish):
	# The material a face wears
	if finish in PLAIN:
		return finish
	if node.split("_")[0] in STORES:
		return "store"
	if node in ("cockpit", "cockpit_canopy", "pilot"):
		return "cockpit"
	if node.startswith("nozzle") or finish in ("petal", "petal_inner", "burner", "seal"):
		return "metal"
	if finish in PAINTED:
		return "team" if node.startswith(("fin_", "aileron_", "flap_", "canard_")) or island.startswith(("wing_", "canoe_")) else "paint"
	return "fitting"


def share(node, island, finish):
	# Its part of its sheet's density: least for what is dark or deep
	return {"duct": 0.35, "dark": 0.35, "burner": 0.5, "black": 0.5, "well": 0.6}.get(finish, 1.0)


def material(made, name, finish=None):
	if name not in made:
		colour, rough, metal = paint.FINISH[finish or name]
		m = made[name] = bpy.data.materials.new(name)
		m.use_nodes = True
		shader = m.node_tree.nodes["Principled BSDF"]
		shader.inputs["Base Color"].default_value = (*colour.tolist(), 1)
		shader.inputs["Roughness"].default_value = rough
		shader.inputs["Metallic"].default_value = metal
		if name in CLEAR:
			shader.inputs["Alpha"].default_value = CLEAR[name]
			m.surface_render_method = "BLENDED"
		m.use_backface_culling = True
	return made[name]


def creased(mesh, way):
	# The edges whose two sides are shaded otherwise. Cycles parts a mesh's corners at its sharp edges alone, and gives all that
	# meet at the rest the shading of one of them: the occlusion beside an edge left unmarked is baked for a face leant over it
	loops, corner, edge = len(mesh.loops), *(np.empty(len(mesh.loops), np.int32) for _ in range(2))
	mesh.loops.foreach_get("vertex_index", corner)
	mesh.loops.foreach_get("edge_index", edge)
	after = np.arange(loops).reshape(-1, 3)[:, [1, 2, 0]].ravel()      # triangles all
	ends = np.concatenate([np.arange(loops), after])
	both = np.tile(edge, 2)
	_, first, group = np.unique(both.astype(np.int64) * len(mesh.vertices) + corner[ends], return_index=True, return_inverse=True)
	sharp = np.zeros(len(mesh.edges), bool)
	sharp[both[(way[ends] * way[ends[first[group.ravel()]]]).sum(1) < np.cos(np.radians(1))]] = True
	return sharp


def export(parts, rig, path, options):
	# The nodes laid out under their joints, painted, or in flat colours by finish
	made, objects, corners, texel, draft, bends = {}, {}, {}, {}, "--draft" in options, flex.bent(rig)
	normals = {}
	if not draft:
		made_ = thin.thinned(parts, bends, look.uncut())
		parts, normals = {name: p for name, (p, _) in made_.items()}, {name: n for name, (_, n) in made_.items() if n is not None}
		for name, keep in unseen.kept(parts, rig).items():
			if not getattr(parts[name], "shut", {}):
				parts[name], normals[name] = unseen.left(parts[name], normals[name], keep)
	sizes = {} if draft else {name: size // (4 if "--small" in options else 1) for name, size in SHEETS.items()}
	for name, size in sizes.items():
		corners[name], scale = sheets.layout(parts, lambda n, i, f, name=name: sheet(n, i, f) == name, share, size)
		texel[name] = 1 / scale
	for name, part in parts.items():
		origin = built.metres(rig[name].origin if name in rig else [built.ORIGIN, 0, 0])
		mesh = bpy.data.meshes.new(name)
		mesh.from_pydata((np.array(part.vertices) - origin).tolist(), [], part.faces)
		wears = list(part.finishes) if draft else [sheet(name, i, f) for i, f in zip(part.islands, part.finishes)]
		slots = sorted(set(wears))
		for n in slots:
			mesh.materials.append(material(made, n, "skin" if n in sizes else None))
		uv = mesh.uv_layers.new(name="atlas")
		for k, (polygon, wear, smooth) in enumerate(zip(mesh.polygons, wears, part.smooth)):
			polygon.material_index = slots.index(wear)
			polygon.use_smooth = smooth
			for loop, at in zip(polygon.loop_indices, corners[wear][name][k] / sizes[wear] if wear in sizes else part.flat[k]):
				uv.data[loop].uv = at
		shut = getattr(part, "shut", {})
		if not shut and name not in normals:   # points joined at rest could part in a shape key
			bm = bmesh.new()
			bm.from_mesh(mesh)
			bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-5)
			bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-5)
			lost = 1 - sum(f.calc_area() for f in bm.faces) / sum(p.area for p in mesh.polygons)
			if abs(lost) > 1e-4:   # two sheets back to back on the same corners would lose one
				raise RuntimeError(f"{name}: joining its lofts lost {lost:.4%} of its area")
			bm.to_mesh(mesh)
			bm.free()
		if mesh.validate(verbose=True):
			raise RuntimeError(f"{name}: the mesh had faces Blender finds invalid")
		if name in normals:
			mesh.shade_smooth()
			mesh.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", normals[name].astype(np.float32).ravel())      # as they are: normals_split_custom_set() averages those a degree or two apart
			mesh.attributes.new("sharp_edge", "BOOLEAN", "EDGE").data.foreach_set("value", creased(mesh, normals[name].reshape(-1, 3)))
			mesh.update()
			back = np.empty(len(mesh.loops) * 3, np.float32)
			mesh.corner_normals.foreach_get("vector", back)
			turned = np.degrees(np.arccos(np.clip((back.reshape(-1, 3) * normals[name].reshape(-1, 3)).sum(1), -1, 1)))
			off = ~(turned <= 0.2)      # and one with no shading at all
			if off.any():
				raise RuntimeError(f"{name}: {off.sum()} corners shaded up to {turned.max():.0f} degrees off what was asked")
		else:
			mesh.set_sharp_from_angle(angle=math.radians(thin.CREASE))
		thing = objects[name] = bpy.data.objects.new(name, mesh)
		bpy.context.scene.collection.objects.link(thing)
		if shut or name in bends:
			thing.shape_key_add(name="Basis", from_mix=False)
		if name in bends:
			at = np.empty(len(mesh.vertices) * 3, np.float32)
			mesh.vertices.foreach_get("co", at)
			shape = thing.shape_key_add(name="flex", from_mix=False)
			shape.data.foreach_set("co", (bends[name](at.reshape(-1, 3) + origin) - origin).astype(np.float32).ravel())
			shape.value = 0
		for key, places in shut.items():
			shape = thing.shape_key_add(name=key, from_mix=False)
			shape.data.foreach_set("co", (np.array(places) - origin).ravel())
			shape.value = 0
		print(f"{name}: {sum(len(p.vertices) - 2 for p in mesh.polygons)} triangles")
	for name in rig:   # the joints without faces of their own
		if name not in objects:
			objects[name] = bpy.data.objects.new(name, None)
			bpy.context.scene.collection.objects.link(objects[name])
	if not draft:
		painted(parts, rig, objects, corners, texel, sizes, made, options)
	for name, thing in objects.items():
		joint = rig.get(name)
		at = built.metres(joint.origin if joint else [built.ORIGIN, 0, 0])
		if joint and joint.parent:
			thing.parent = objects[joint.parent]
			at = at - built.metres(rig[joint.parent].origin)
		thing.location = at
	bpy.context.view_layer.update()
	# A bend's shading is flex.py's, after: asked for it, the exporter works out the mesh's own afresh too, smooth over every sharp edge
	PrimitiveCreator.use_morph_normals = property(lambda made: made.use_normals and "flex" not in getattr(made.blender_mesh.shape_keys, "key_blocks", ()), lambda made, value: None)
	bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, use_selection=False, export_apply=False, export_animations=False, export_extras=False, export_morph=True)
	flex.shaded(path, rig)
	upheld(path, normals, {name: np.array([sheet(name, i, f) for i, f in zip(parts[name].islands, parts[name].finishes)]) for name in normals})


def upheld(path, normals, wears):
	# Every corner's shading in the file, against what it was given
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20 : 20 + size]), raw[28 + size :]

	def read(i, wide):
		a = document["accessors"][i]
		kind = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
		return np.frombuffer(data, kind, a["count"] * wide, document["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)

	left = set(normals)
	for node in document["nodes"]:
		name = node["name"]
		if name not in normals:
			continue
		left.remove(name)
		for p in document["meshes"][node["mesh"]]["primitives"]:
			finish = document["materials"][p["material"]]["name"]
			given = normals[name][wears[name] == finish]
			wrote = read(p["attributes"]["NORMAL"], 3)[read(p["indices"], 1)[:, 0]].reshape(-1, 3, 3)
			if wrote.shape != given.shape:
				raise RuntimeError(f"{name}: {len(wrote)} triangles of {finish} in the file, of {len(given)}")
			off = ~((wrote[..., 0] * given[..., 0] - wrote[..., 2] * given[..., 1] + wrote[..., 1] * given[..., 2]) > np.cos(np.radians(0.5)))
			if off.any():
				raise RuntimeError(f"{name}: {off.sum()} corners of {finish} shaded otherwise in the file than they were given")
	if left:
		raise RuntimeError(f"not in the file: {', '.join(sorted(left))}")


def painted(parts, rig, objects, corners, texel, sizes, made, options):
	# The sheets' colour, surface (occlusion, roughness, metalness) and relief, onto their materials
	things = [objects[name] for name in parts]
	axes = np.array([[-1.0, 0, 0], [0, 0, -1], [0, 1, 0]])      # built.metres() without its shift
	folder, shades = options.get("--cache"), {}
	for pose in (None, *OPEN, "store"):
		wanted = {n: size for n, size in sizes.items() if (n == pose if pose else n not in ("fitting", "store"))}
		stand = look.places(rig, OPEN.get(pose, {}))
		for name in parts:
			turn, shift = stand(name if name in rig else None)
			origin = rig[name].origin if name in rig else np.array([built.ORIGIN, 0, 0])
			world = np.eye(4)
			world[:3, :3], world[:3, 3] = axes @ turn @ axes.T, built.metres(turn @ origin + shift)
			if name.split("_")[0] in (("rack", "rail") if pose == "store" else STORES):      # a tank and a rack hang in one place, never together
				world[1, 3] += 100
			objects[name].matrix_world = Matrix(world.tolist())
		bpy.context.view_layer.update()
		group = "occlusion" + (f".{pose}" if pose else "")
		key = cache.Key(group)
		key.meshes(things)
		for thing in things:      # and the shading each corner was given, which the key does not read
			given = thing.data.attributes.get("custom_normal")
			if given:
				way = np.empty(len(thing.data.loops) * 3, np.float32)
				given.data.foreach_get("vector", way)
				key.add(thing.name, way.tobytes())
		key.add([REACH, SHADED], *(np.vstack([q for rows in corners[n].values() for q in rows.values()]).astype(np.float32).tobytes() for n in wanted))
		key.code(sheets.occlusion)
		sky = slivers.Sky(things, REACH)
		for name, shade in cache.fetch(folder, group, key, things, lambda: sheets.occlusion(things, wanted, SHADED, REACH)).items():
			shades.setdefault(name, []).append((shade, sky))
		for thing in things:      # once UVs come back from the cache a mesh reads the shading it was given from memory Blender has freed, until it is told that it has changed
			thing.data.update()
		print(f"shaded: {', '.join(wanted)}", flush=True)
	for thing in things:
		thing.matrix_world = Matrix.Identity(4)
	bpy.context.view_layer.update()
	place, coat = Path(options.get("--images") or tempfile.mkdtemp()), paint.Paint()
	for name, size in sizes.items():
		where, face, owners = sheets.raster(parts, corners[name], size)
		covered = face >= 0
		at, (to, of) = np.flatnonzero(covered), sheets.spread(covered)
		nodes = sorted({n for n, _ in owners})
		node = np.array([nodes.index(n) for n, _ in owners])
		finishes = sorted({parts[n].finishes[k] for n, k in owners})
		finish = np.array([finishes.index(parts[n].finishes[k]) for n, k in owners])
		normal = np.array([facing(parts[n], k) for n, k in owners], np.float32)
		shade = []      # at rest, and after it in its own pose
		for baked, sky in shades.pop(name):
			isle, coarse = sheets.islands(parts, face, owners, baked)
			shade.append(slivers.Shade(sheets.quieted(baked, coarse), coarse, isle, owners, parts, corners[name], size, sky))
		stood = np.array([parts[n].islands[k].startswith(lid.COVERED) for n, k in owners])
		image, sheen = np.empty((size * size, 3), np.uint8), np.empty((size * size, 3), np.uint8)
		lines = np.zeros(size * size if name in RELIEF else 0, np.uint8)
		where, face, total = where.reshape(-1, 3), face.reshape(-1), np.zeros(3)
		for a in range(0, len(at), 1 << 21):
			k = at[a : a + (1 << 21)]
			f, p = face[k], built.back(where[k].astype(float))
			n = np.stack([-normal[f, 0], normal[f, 2], -normal[f, 1]], 1)
			colour, surface, deep = np.empty((len(k), 3), np.float32), np.empty((len(k), 2), np.float32), np.empty(len(k), np.float32)
			for one in np.unique(finish[f]):
				for body in np.unique(node[f][finish[f] == one]):
					mine = np.flatnonzero((finish[f] == one) & (node[f] == body))
					if finishes[one] in PAINTED:
						colour[mine], surface[mine], deep[mine] = coat.skin(p[mine], n[mine], nodes[body], finishes[one], texel[name])
					else:
						colour[mine], surface[mine], deep[mine] = coat.fitting(p[mine], finishes[one], texel[name])
			total += colour.sum(0)
			image[k] = paint.encoded(colour) * 255 + 0.5
			light = [s.at(k // size, k % size, isle[f], f, where[k]) for s in shade]
			sheen[k, 0] = np.clip(np.where(stood[f], light[-1], light[0]), 0, 1) * 255 + 0.5
			sheen[k, 1:] = np.clip(surface, 0, 1) * 255 + 0.5
			if len(lines):
				lines[k] = np.clip(deep, 0, 1) * 255 + 0.5
		bare = ~covered.reshape(-1)      # wears the paint's own average, sheen and all: seen small, a part takes its sheet's whole average, and would lose its metal and grow brighter as it went away
		image[bare], sheen[bare] = (paint.encoded(total / max(len(at), 1)) * 255 + 0.5).astype(np.uint8), (sheen[at].mean(0) + 0.5).astype(np.uint8)
		image[to], sheen[to] = image[of], sheen[of]
		del where, face
		half = sheen.reshape(size // 2, 2, size // 2, 2, 3).mean((1, 3)).astype(np.uint8)
		relief = sheets.picture(sheets.grooved(lines.reshape(size, size), covered, DEEP / texel[name]), place / f"j20_{name}_relief.jpg", 94) if len(lines) else None
		sheets.wear(made[name], sheets.picture(image.reshape(size, size, 3), place / f"j20_{name}.jpg", 92), sheets.picture(half, place / f"j20_{name}_surface.jpg", 88), relief)
		print(f"{name}: painted, {covered.mean():.0%} of its texels, {1000 * texel[name]:.2f} mm each", flush=True)


def facing(part, k):
	# A face's outward normal, Blender's axes
	v = np.array([part.vertices[i] for i in part.faces[k]])
	n = np.cross(v[1:-1] - v[0], v[2:] - v[0]).sum(0)
	return n / max(np.linalg.norm(n), 1e-12)


def measured(name):
	# The sizes each distant stage stands in below, which claude/scripts/air/stagemeasure.py measures in the game into the
	# installed data file: carried over until it measures again.
	path = HERE.parent.parent / "web/src/assets" / name
	stages = json.loads(path.read_text()).get("stages") if path.exists() else None
	return {"stages": stages} if stages else {}


def main():
	options = {}
	for name in ("--draft", "--small"):
		if name in ARGS:
			ARGS.remove(name)
			options[name] = True
	for name in ("--cache", "--images"):
		if name in ARGS:
			options[name] = ARGS.pop(ARGS.index(name) + 1)
			ARGS.remove(name)
			Path(options[name]).mkdir(parents=True, exist_ok=True)
	for old in ARGS:
		Path(old).unlink(missing_ok=True)
	bpy.ops.wm.read_factory_settings(use_empty=True)
	parts, rig = look.built()
	whole, parts = parts, {name: part if getattr(part, "shut", {}) else mesh.bared(part) for name, part in parts.items()}
	export(parts, rig, ARGS[0], options)
	if len(ARGS) > 1:
		document = {
			"frame": {"origin": {"station": built.ORIGIN, "side": 0, "height": 0}},
			"joints": {name: joint.entry for name, joint in sorted(rig.items()) if joint.entry},
			"motion": built.FACTS["layout"]["motion"]["value"],
			"points": points.points(whole, rig),
			"preview": {"azimuth": 20, "elevation": -12},      # degrees: where the flight setup pages picture it from, looking into its open bays
			**measured("j20.json"),
		}
		Path(ARGS[1]).write_text(json.dumps(document, indent="\t") + "\n")
	if len(ARGS) > 2:
		Path(ARGS[2]).write_text(json.dumps({"landmarks": points.landmarks()}, indent="\t") + "\n")


if __name__ == "__main__":
	main()
