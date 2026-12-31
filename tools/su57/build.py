# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Su-57 (claude/plans/air-su57.md, Contract), or one of its missiles,
# from nothing on each run. The shape is parts.py's or arms.py's, in numpy; this
# makes Blender's meshes of it, with the surfaces' own normals, and writes the
# model, its points file and, for the aircraft, the features the photo match reads.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft] [--cache FOLDER]
#        blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json --missile NAME [--draft] [--cache FOLDER]
# A draft wears flat colours; the cache keeps the baked occlusion between builds.
import atexit
import json
import shutil
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent)]
import airframe as shape  # noqa: E402
import arms  # noqa: E402
import cache  # noqa: E402
import mesh as faces  # noqa: E402
import nozzles  # noqa: E402
import paint as painted  # noqa: E402
import parts  # noqa: E402
import rig as rigged  # noqa: E402
import shading  # noqa: E402
import sheets  # noqa: E402
import thin  # noqa: E402
import unseen  # noqa: E402
from cockpit import crew  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1 :]

SKIN = ((0.325, 0.350, 0.358), 0.55, 0.0)   # a draft's skin; the other finishes are paint.py's
GLASS = shape.FACTS["paint"]["glass"]   # what each pane lets through and gives back, as the engine reads them (game/model.ts pane, glaze)


class Job:
	# What is built and how it is dressed: its sheets and their sizes; the drives standing at their ends while each sheet's
	# occlusion is baked, the metres its rays go and the texels across it; its colours in a draft; and paint.py's or arms.py's painter
	sheets, poses = sheets.SHEETS, {"paint": (), "under": (), "fittings": ("canopy", "gear.", "bay.", "launcher.", "parachute")}   # the fittings with all open: they are seen no other way
	reach, shaded, stem, skins, aboard = 2.5, 2048, "su57", 2, crew.ABOARD   # skins: how many of the sheets are painted skin; aboard: what stands under the glass, and the joint each rides on
	colours, parting = painted.FINISH, {"fittings": ("wing_outer_",)}   # parting: by sheet, what the names hold of the joints whose parts lie shut against others at rest

	def painter(self, all_):
		return painted.Paint(sheets.seams({name: laid.flat for name, laid in all_.items()}, painted.facing))


class Round(Job):
	# A missile: every finish on one sheet
	sheets, poses = {"missile": 2048}, {"missile": ()}
	reach, shaded, skins, aboard, parting = 0.4, 1024, 0, {}, {"missile": ("_panel_",)}   # not the wings that fold as well: the top under those is dark, and stays so

	def __init__(self, missile):
		self.missile, self.stem, self.colours = missile, missile.name, missile.spec["colours"]["value"]

	def painter(self, all_):
		return arms.Paint(self.missile)


def covers(finish):
	# How much of what lies behind a pane it hides
	return round(1 - sum(GLASS["value"][finish]) / 3, 3)


def sheet():
	# The head-up glass's colour as a matte sheet: what the glass throws back face on, over what the sheet covers
	face = ((GLASS["index"] - 1) / (GLASS["index"] + 1)) ** 2
	return tuple(round(face * c * shape.FACTS["paint"]["sheet"]["value"] / covers("combiner"), 4) for c in GLASS["reflection"]["combiner"])


def material(finish, job):
	made = bpy.data.materials.get(finish)
	if made:
		return made
	colour, rough, metal = (sheet(), 0.04, 0.0) if finish == "combiner" else (GLASS["value"][finish], 0.04, 0.0) if finish in GLASS["value"] else SKIN if finish == "skin" or finish in job.sheets else job.colours[finish]
	made = bpy.data.materials.new(finish)
	made.use_nodes = True
	shader = made.node_tree.nodes["Principled BSDF"]
	shader.inputs["Base Color"].default_value = (*colour, 1)
	shader.inputs["Roughness"].default_value = rough
	shader.inputs["Metallic"].default_value = metal
	if finish == "combiner":
		shader.inputs["Alpha"].default_value = covers(finish)
		made.surface_render_method = "BLENDED"
	elif finish in GLASS["value"]:
		shader.inputs["Alpha"].default_value = covers(finish)   # for viewers that draw glass as one opacity
		shader.inputs["Specular Tint"].default_value = (*GLASS["reflection"][finish], 1)
		shader.inputs["Transmission Weight"].default_value = 1.0   # the exporter writes the index only beside transmission
		shader.inputs["IOR"].default_value = GLASS["index"]
		made.surface_render_method = "BLENDED"
	made.use_backface_culling = True
	return made


def finishes(node):
	return [finish for _, _, finish in node.part.patches]


def welded(nodes, rig, aboard, folder, job):
	# Each part's welded triangles, in as few as hold its shape and without those nobody can see, which what stands under the
	# glass loses too
	out, wears = {}, {name: finishes(node) for name, node in nodes.items()}
	for name, node in nodes.items():
		if node.part.patches:
			place, corners, normal, _, of = faces.weld(node.part)
			out[name] = place, corners, normal, of
	if folder is None:      # a draft
		return out
	out = thin.thinned(out, wears, rig.rides, folder)
	if aboard:
		faced = {name: crew.triangles(part) for name, part in aboard.items()}
		under = {name: (job.aboard[name], places, [aboard[name].finishes[k] for k in of]) for name, (places, of) in faced.items()}
		for name, keep in unseen.kept(out, wears, rig, under, folder).items():
			if name in aboard:
				crew.left(aboard[name], np.bincount(faced[name][1], keep, len(aboard[name].faces)) > 0)
				continue
			place, corners, normal, of = out[name]
			out[name] = (*thin.apart(place, corners[keep]), normal[keep], of[keep])
	return out


class Laid:
	# One node's triangles once welded, and where each lies on the sheets
	def __init__(self, node, welded, single=False):
		self.place, self.corners, self.normal, self.of = welded
		self.names, self.finishes = [name for name, _, _ in node.part.patches], finishes(node)
		self.flat = sheets.Laid(self.place, self.corners, self.finishes, self.of, single)
		self.uv = np.zeros((len(self.corners), 3, 2), np.float32)

	def worn(self, draft, job):
		# The material each triangle wears
		own = np.array(self.finishes)[self.of]
		return own if draft else np.where(self.flat.sheet >= 0, np.array(list(job.sheets))[self.flat.sheet], own)


TURNED = np.array([-1.0, -1.0, 1.0])   # the working frame's axes to Blender's


def faced(name, made, laid):
	# Fails where a mesh's corners do not face as its surfaces were given
	have = np.empty(laid.corners.size * 3, np.float32)
	made.corner_normals.foreach_get("vector", have)
	shading.held(name, "its skin", have.reshape(-1, 3, 3) * TURNED, faces.unit(laid.normal))


def model(name, laid, origin, draft, job):
	# A node's faces as one of Blender's meshes about its own origin, wearing each surface's own normals
	made, corners = bpy.data.meshes.new(name), laid.corners
	made.vertices.add(len(laid.place))
	made.vertices.foreach_set("co", (shape.metres(laid.place) - shape.metres(origin)).astype(np.float32).ravel())
	made.loops.add(corners.size)
	made.loops.foreach_set("vertex_index", corners.astype(np.int32).ravel())
	made.polygons.add(len(corners))
	made.polygons.foreach_set("loop_start", np.arange(0, corners.size, 3, dtype=np.int32))
	slots, which = np.unique(laid.worn(draft, job), return_inverse=True)
	for finish in slots.tolist():
		made.materials.append(material(finish, job))
	made.polygons.foreach_set("material_index", which.astype(np.int32))
	made.polygons.foreach_set("use_smooth", np.ones(len(corners), bool))
	made.uv_layers.new(name="atlas").data.foreach_set("uv", laid.uv.ravel())
	made.update(calc_edges=True)
	if made.validate(verbose=True, clean_customdata=False):
		raise RuntimeError(f"{name}: the mesh had faces Blender finds invalid")
	# as they are, a direction to a corner: set the usual way they are kept as turns from Blender's own, which are nothing where splinters fan out
	made.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", (faces.unit(laid.normal).reshape(-1, 3) * TURNED).astype(np.float32).ravel())
	edge = np.empty(corners.size, np.int32)
	made.loops.foreach_get("edge_index", edge)
	made.edges.foreach_set("use_edge_sharp", shading.creased(corners, laid.normal, edge, len(made.edges)))   # Cycles holds one direction to a corner, and parts the faces that differ there only along edges marked so
	made.update()
	faced(name, made, laid)
	return made


def export(nodes, rig, path, draft, folder, job):
	aboard = crew.seen() if job.aboard else {}
	all_ = {name: Laid(nodes[name], own, len(job.sheets) == 1) for name, own in welded(nodes, rig, aboard, None if draft else folder or tempfile.gettempdir(), job).items()}
	corners, scales = [], []
	if not draft:
		flats = {name: laid.flat for name, laid in all_.items()}
		for number, size in enumerate(job.sheets.values()):
			spots, scale = sheets.layout(flats, number, size)
			corners.append(spots)
			scales.append(scale)
			for name, (which, at) in spots.items():
				all_[name].uv[which] = at / size
	things = {}
	for name, laid in all_.items():
		thing = things[name] = bpy.data.objects.new(name, model(name, laid, rig.origin[name], draft, job))
		print(f"{name}: {len(laid.corners)} triangles")
		if name in rig.rides:   # the wing's bend, for each unit of load
			thing.shape_key_add(name="Basis")
			key = thing.shape_key_add(name="flex")
			key.data.foreach_set("co", (shape.metres(rig.bent(name, laid.place)) - shape.metres(rig.origin[name])).astype(np.float32).ravel())
			key.value = 0.0
	for name in rig.origin:   # the joints without faces of their own
		if name not in things:
			things[name] = bpy.data.objects.new(name, None)
	for name, thing in things.items():
		bpy.context.scene.collection.objects.link(thing)
		parent = rig.parent[name]
		if parent:
			thing.parent = things[parent]
		thing.location = shape.metres(rig.origin[name]) - (shape.metres(rig.origin[parent]) if parent else 0)
	bpy.context.view_layer.update()
	if not draft:
		dress(all_, things, rig, corners, scales, folder, job)
	if job.aboard:   # laid last, with the airframe out of sight, so that neither shades the other through the glass
		for thing in things.values():
			thing.hide_render = True
		material("combiner", job)
		for name, thing in crew.laid(aboard, draft, folder).items():
			thing.parent = things[job.aboard[name]]
			thing.location = -thing.parent.matrix_world.translation
			things[name] = thing
		for thing in things.values():
			thing.hide_render = False
	bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, use_selection=False, export_apply=False, export_animations=False, export_extras=False, export_morph=True, export_morph_normal=False)
	if rig.rides:
		shading.turned(path, rig)
	shading.upheld(path, {name: (laid.normal, laid.worn(draft, job)) for name, laid in all_.items()})
	print(sum(len(t.data.polygons) for t in things.values() if t.data), "triangles in all")


# --- paint ------------------------------------------------------------------------
def pose(things, rig, opened):
	# The joints whose drives begin with one of `opened` run to their ends, the rest stay at rest
	for name, entry in rig.entries.items():
		thing = things[name]
		rest = Vector((shape.metres(rig.origin[name]) - (shape.metres(rig.origin[rig.parent[name]]) if rig.parent[name] else 0)).tolist())
		if entry["motion"] not in ("rotate", "slide"):   # back where it stands, if it was taken apart
			gone = entry["motion"] == "show" and entry["keys"][-1][1] < 0.5 and entry["drive"].startswith(opened or ("-",))
			thing.matrix_basis = Matrix.Translation(rest + Vector((0, 0, 5.0 * gone)))   # out of the light of what it leaves
			continue
		value = entry["keys"][-1][1] if entry["drive"].startswith(opened or ("-",)) else 0.0
		x, y, z = entry["axis"]
		axis = Vector((x, -z, y))   # the engine's axes to Blender's
		thing.matrix_basis = Matrix.Translation(rest + axis * value) if entry["motion"] == "slide" else Matrix.Translation(rest) @ Matrix.Rotation(value, 4, axis)
	bpy.context.view_layer.update()


def part(things, rig, names):
	# The parts whose joints' names hold one of `names` taken clear of what they lie shut against; whether there were any. Not turned: a panel hinged at the
	# middle of its thickness goes half into its root
	found = [name for name in rig.entries if any(k in name for k in names)]
	for name in found:
		things[name].matrix_basis = Matrix.Translation((5.0, 0.0, 0.0)) @ things[name].matrix_basis
	bpy.context.view_layer.update()
	return bool(found)


def dress(all_, things, rig, corners, scales, folder, job):
	# The sheets' colours and surfaces, onto their materials. The surface image holds occlusion, roughness and metalness, as glTF packs them
	solid = [things[name] for name in all_]
	key = cache.Key("occlusion")
	key.meshes(solid)
	key.add([job.reach, job.shaded, {k: list(v) for k, v in job.poses.items()}, rig.entries, {k: v or "" for k, v in rig.parent.items()}], *(all_[name].uv.tobytes() for name in all_))
	key.code(sheets.occlusion, pose)
	key.add([job.parting])
	key.code(sheets.unshut, part)

	def bake():
		out = {}
		for name, opened in job.poses.items():
			pose(things, rig, opened)
			out[name] = sheets.occlusion(solid, name, job.shaded, job.reach)
			if part(things, rig, job.parting.get(name, ())):
				out[name] = sheets.unshut(out[name], sheets.occlusion(solid, name, job.shaded, job.reach))
			print(f"{name}: occlusion baked, {out[name][out[name] >= 0].mean():.2f} open", flush=True)
		pose(things, rig, ())
		return out

	shades = cache.fetch(folder, "occlusion", key, solid, bake)
	for name, thing in zip(all_, solid):   # Blender 5.0.1 goes on reading the normals from memory it has freed once a cached bake's UVs are laid back
		thing.data.update()
		faced(name, thing.data, all_[name])   # before the paint, which takes the better part of an hour; the file is read once written
	worker = job.painter(all_)
	place = Path(tempfile.mkdtemp())
	atexit.register(shutil.rmtree, place, True)   # after the export: each picture is packed into the scene
	for number, (name, size) in enumerate(job.sheets.items()):
		worker.texel = 1 / scales[number]
		colour, surface = sheets.coloured(all_, corners[number], size, scales[number], shades[name], worker, number < job.skins)
		sheets.wear(material(name, job), sheets.picture(colour, place / f"{job.stem}_{name}.jpg", 91), sheets.picture(surface, place / f"{job.stem}_{name}_surface.jpg", 88))
	if "burner" in bpy.data.materials and job.aboard:   # last: until now these faces lay on no sheet
		sheets.glow(material("burner", job), sheets.picture(sheets.ember(), place / f"{job.stem}_burner.jpg", 98))
		for name, laid in all_.items():
			kindle(things[name].data, laid)


def kindle(made, laid):
	# The burner's faces laid on its ramp by how hot each corner runs
	uv = laid.uv.copy()
	for number in np.unique(laid.of):
		if laid.finishes[number] == "burner":
			which = np.flatnonzero(laid.of == number)
			at = laid.place[laid.corners[which]]
			hot = nozzles.heat(laid.names[number], at.reshape(-1, 3)).reshape(-1, 3)
			uv[which] = np.stack([np.clip(hot, 0.002, 0.998), np.full(hot.shape, 0.5)], -1)
	made.uv_layers["atlas"].data.foreach_set("uv", uv.ravel())


def features():
	# Named corners as the build shapes them at rest, each with the node it rides on, for the photo match
	out = {}
	for name, corner in shape.CORNER.items():
		for side, m in (("right", 1), ("left", -1)):
			out[f"{name}_{side}"] = {"station": round(float(corner[0]), 4), "offset": round(float(corner[1]) * m, 4)}
	return {"corners": out}


def main():
	args, folder, missile = [a for a in ARGS if a != "--draft"], None, None
	if "--cache" in args:
		i = args.index("--cache")
		folder = Path(args[i + 1])
		del args[i : i + 2]
	if "--missile" in args:
		i = args.index("--missile")
		missile = args[i + 1]
		del args[i : i + 2]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	if folder:
		folder.mkdir(parents=True, exist_ok=True)
		cache.temporary(folder)
	if missile:
		nodes, made = arms.build(missile)
		rig = rigged.Rig(nodes)
		export(nodes, rig, args[0], "--draft" in ARGS, folder, Round(made))
		Path(args[1]).write_text(json.dumps(made.document(rig), indent="\t") + "\n")
		return
	nodes = parts.build()
	rig = rigged.Rig(nodes)
	Path(args[1]).write_text(json.dumps(rigged.document(nodes, rig), indent="\t") + "\n")   # first: a fault here shows before the long bake
	Path(args[2]).write_text(json.dumps(features(), indent="\t") + "\n")
	export(nodes, rig, args[0], "--draft" in ARGS, folder, Job())


main()
