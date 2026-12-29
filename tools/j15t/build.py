# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the J-15T (claude/plans/air-j15t.md, Contract) from nothing on each
# run: airframe.py has the shapes, parts.py the nodes and joints; this lays
# them out in Blender, paints them on sheets (sheets.py, paint.py) and writes
# the model, its points file and its landmarks.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft] [--small] [--cache DIR] [--images DIR] [--parts FILE]
#   --draft: flat colours by finish, every face kept, for check.py's solids; --small: sheets a quarter of their size, for a look; --images: where the painted sheets are kept;
#   --parts: a file the assembly is kept in, read in place of assembling when it exists
import json, math, pickle, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from mathutils import Matrix  # noqa: E402
import cache  # noqa: E402
import look  # noqa: E402
import paint  # noqa: E402
import parts as built  # noqa: E402
import sheets  # noqa: E402
import thin  # noqa: E402
import unseen  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1 :]
CLEAR = {"glass": 0.25, "windscreen": 0.25, "combiner": 0.15}

# The painted sheets, texels a side: each a material of its own, all else a flat colour
SHEETS = {"paint": 8192, "team": 4096, "metal": 4096, "fitting": 4096, "cockpit": 2048, "stores": 2048}
PLAIN = ("glass", "windscreen", "combiner", "tail", "starboard", "port", "lights", "strobe", "lamp")
# How the jet stands while a sheet's occlusion is worked out, at rest where it is not named: insides open
OPEN = {"fitting": {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0, "speedbrake": 1.0}}
REACH, SHADED = 0.6, 2048      # how far the occlusion's rays go, metres, and its texels a side

PREVIEW = {"azimuth": 20, "elevation": -12}      # degrees: where the flight setup pages picture it from, every station's store in sight


def sheet(node, island, finish):
	# The material a face wears
	kind = node.split("_")[0]
	if finish in PLAIN:
		return finish
	if kind in ("pylon", "launcher", "rack", "ejector", "holdback"):
		return "stores"
	if kind == "pilot" or node.startswith("cockpit"):
		return "cockpit"
	if kind == "nozzle" or finish in ("metal", "petal", "flap", "lining"):
		return "metal"
	if finish in ("skin", "radome", "frame", "sash"):
		return "team" if kind in ("wing", "flap", "aileron", "rudder") else "paint"
	return "fitting"


def share(node, island, finish):
	# Its part of its sheet's density: least for what is dark or deep
	return {"duct": 0.35, "pipe": 0.5, "dark": 0.3, "bay": 0.6, "black": 0.7}.get(finish, 1.0)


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


def export(parts, rig, path, options):
	# The nodes laid out under their joints, painted, or in flat colours by finish
	made, objects, corners, texel, normals, draft = {}, {}, {}, {}, {}, "--draft" in options
	if not draft:      # as few faces as look the same (thin.py), and none that nobody can see (unseen.py)
		lean = thin.thinned(parts, options.get("--cache"))
		parts, normals = {name: p for name, (p, _) in lean.items()}, {name: n for name, (_, n) in lean.items() if n is not None}
		for name, keep in unseen.kept(parts, rig, options.get("--cache")).items():
			if name in normals:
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
			bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-11], context="FACES_ONLY")      # Blender's own dissolve_degenerate crashes on some of these
			lost = 1 - sum(f.calc_area() for f in bm.faces) / sum(p.area for p in mesh.polygons)
			if abs(lost) > 1e-4:   # two sheets back to back on the same corners would lose one
				raise RuntimeError(f"{name}: joining its lofts lost {lost:.4%} of its area")
			bm.to_mesh(mesh)
			bm.free()
		if mesh.validate(verbose=True):
			raise RuntimeError(f"{name}: the mesh had faces Blender finds invalid")
		if name in normals:
			sheets.given(mesh, normals[name])
			back = np.empty(len(mesh.loops) * 3, np.float32)
			mesh.corner_normals.foreach_get("vector", back)
			turned = np.degrees(np.arccos(np.clip((back.reshape(-1, 3) * normals[name].reshape(-1, 3)).sum(1), -1, 1)))
			if not turned.max() <= 0.2:
				raise RuntimeError(f"{name}: {(turned > 0.2).sum()} corners shaded up to {turned.max():.0f} degrees off what was asked")
		else:
			mesh.set_sharp_from_angle(angle=math.radians(thin.CREASE))
		thing = objects[name] = bpy.data.objects.new(name, mesh)
		bpy.context.scene.collection.objects.link(thing)
		if shut:
			thing.shape_key_add(name="Basis", from_mix=False)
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
	bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, use_selection=False, export_apply=False, export_animations=False, export_extras=False, export_morph=True)


def painted(parts, rig, objects, corners, texel, sizes, made, options):
	# The sheets' colour and surface maps (occlusion, roughness, metalness), onto their materials
	things = [objects[name] for name in parts]
	panes = []      # glass shades nothing: its corners stand far off while the occlusion is baked
	for thing in things:
		mesh = thing.data
		slots = [i for i, slot in enumerate(thing.material_slots) if slot.material.name in CLEAR]
		corner = np.unique([v for polygon in mesh.polygons if polygon.material_index in slots for v in polygon.vertices]).astype(int)
		if len(corner):
			at = np.empty(len(mesh.vertices) * 3, np.float32)
			mesh.vertices.foreach_get("co", at)
			panes.append((mesh, at.copy()))
			at.reshape(-1, 3)[corner] += 1000
			mesh.vertices.foreach_set("co", at)
			mesh.update()
	axes = np.array([[-1.0, 0, 0], [0, 0, -1], [0, 1, 0]])      # built.metres() without its shift
	folder, shades = options.get("--cache"), {}
	for pose in (None, *OPEN):
		wanted = {n: size for n, size in sizes.items() if (n == pose if pose else n not in OPEN)}
		stand = look.places(rig, OPEN.get(pose, {}))
		for name in parts:
			turn, shift = stand(name if name in rig else None)
			origin = rig[name].origin if name in rig else np.array([built.ORIGIN, 0, 0])
			world = np.eye(4)
			world[:3, :3], world[:3, 3] = axes @ turn @ axes.T, built.metres(turn @ origin + shift)
			objects[name].matrix_world = Matrix(world.tolist())
		bpy.context.view_layer.update()
		group = "occlusion" + (f".{pose}" if pose else "")
		key = cache.Key(group)
		key.meshes(things)
		key.add([REACH, SHADED], *(np.vstack([q for rows in corners[n].values() for q in rows.values()]).astype(np.float32).tobytes() for n in wanted))
		key.add(*sheets.shading(things))
		key.code(sheets.occlusion)
		shades |= cache.fetch(folder, group, key, things, lambda: sheets.occlusion(things, wanted, SHADED, REACH))
		for thing in things:      # Blender 5.0.1 goes on reading the given normals from memory it has freed once a cached bake's UVs are laid back
			thing.data.update()
		print(f"shaded: {', '.join(wanted)}", flush=True)
	for thing in things:
		thing.matrix_world = Matrix.Identity(4)
	for mesh, at in panes:
		mesh.vertices.foreach_set("co", at)
		mesh.update()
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
		image, sheen = np.empty((size * size, 3), np.uint8), np.empty((size * size, 3), np.uint8)
		sheen[:] = (255, 140, 0)
		where, face, total = where.reshape(-1, 3), face.reshape(-1), np.zeros(3)
		for a in range(0, len(at), 1 << 21):
			k = at[a : a + (1 << 21)]
			f, p = face[k], built.back(where[k].astype(float))
			n = np.stack([-normal[f, 0], normal[f, 2], -normal[f, 1]], 1)
			colour, surface = np.empty((len(k), 3), np.float32), np.empty((len(k), 2), np.float32)
			for one in np.unique(finish[f]):
				for body in np.unique(node[f][finish[f] == one]):
					mine = np.flatnonzero((finish[f] == one) & (node[f] == body))
					if finishes[one] in ("skin", "radome", "frame", "sash"):
						colour[mine], surface[mine] = coat.skin(p[mine], n[mine], nodes[body], finishes[one], texel[name])
					elif (finishes[one], nodes[body]) in (("metal", "body"), ("ramp", "body"), ("white", "hook")):
						colour[mine], surface[mine] = coat.marked(p[mine], n[mine], nodes[body], finishes[one], texel[name])
					else:
						colour[mine], surface[mine] = coat.fitting(p[mine], finishes[one])
			total += colour.sum(0)
			image[k] = paint.encoded(colour) * 255 + 0.5
			sheen[k, 0] = np.clip(sheets.finer(shades[name], k // size, k % size, size), 0, 1) * 255 + 0.5
			sheen[k, 1:] = np.clip(surface, 0, 1) * 255 + 0.5
		image[~covered.reshape(-1)] = (paint.encoded(total / max(len(at), 1)) * 255 + 0.5).astype(np.uint8)
		image[to], sheen[to] = image[of], sheen[of]
		del where, face
		half = sheen.reshape(size // 2, 2, size // 2, 2, 3).mean((1, 3)).astype(np.uint8)
		sheets.wear(made[name], sheets.picture(image.reshape(size, size, 3), place / f"j15t_{name}.jpg", 92), sheets.picture(half, place / f"j15t_{name}_surface.jpg", 88))
		print(f"{name}: painted, {covered.mean():.0%} of its texels, {1000 * texel[name]:.2f} mm each", flush=True)


def facing(part, k):
	# A face's outward normal, Blender's axes
	v = np.array([part.vertices[i] for i in part.faces[k]])
	n = np.cross(v[1:-1] - v[0], v[2:] - v[0]).sum(0)
	return n / max(np.linalg.norm(n), 1e-12)


def assembled(kept):
	# The parts and their joints; kept: a file that holds them from build to build, for several from one assembly
	if kept and Path(kept).exists():
		return pickle.loads(Path(kept).read_bytes())
	made = built.assemble(), built.joints()
	if kept:
		Path(kept).write_bytes(pickle.dumps(made))
	return made


SHOWN = {"motion": "show", "axis": [0.0, 1.0, 0.0], "drive": "stores", "keys": [[0, 0], [1, 1]]}      # a pylon, launcher, rack or ejector, drawn while the load has it


def main():
	options = {}
	for name in ("--draft", "--small"):
		if name in ARGS:
			ARGS.remove(name)
			options[name] = True
	for name in ("--cache", "--images", "--parts"):
		if name in ARGS:
			options[name] = ARGS.pop(ARGS.index(name) + 1)
			ARGS.remove(name)
			if name != "--parts":
				Path(options[name]).mkdir(parents=True, exist_ok=True)
	bpy.ops.wm.read_factory_settings(use_empty=True)
	parts, rig = assembled(options.get("--parts"))
	export(parts, rig, ARGS[0], options)
	if len(ARGS) > 1:
		points = built.points(parts, rig)
		document = {
			"frame": {"origin": {"station": built.ORIGIN, "side": 0, "height": 0}},
			"joints": {name: joint.entry for name, joint in sorted(rig.items()) if joint.entry} | {name: SHOWN for name in points["stores"]},
			"points": points,
			"preview": PREVIEW,
			"motion": {key: built.FACTS["layout"]["motion"][key] for key in ("gear", "fold")},      # each mechanism's share of the gear's time, from the handle's move (web/src/game/gear.ts), and how far the flaps and ailerons go down, and by when, as the wings fold (j15t.ts)
		}
		Path(ARGS[1]).write_text(json.dumps(document, indent="\t") + "\n")
	if len(ARGS) > 2:
		Path(ARGS[2]).write_text(json.dumps({"landmarks": built.landmarks()}, indent="\t") + "\n")


if __name__ == "__main__":
	main()
