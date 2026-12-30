"""The F/A-18C's distant models, step two (after stages.py): in headless Blender, weld parts.glb's
triangle soup, collapse each part to its budget (the airframe and far stages shaped from the solids stages.py
writes, hull and outline, which are not written out) and write fa18c-far.glb with vertex colours:
  airframe, up, down, burner   the medium stage (the engine draws airframe, burner and the gear part
                               for the gear's position)
  pylon_2, rack_3, tank_5 ...  the store parts, each shown on the medium stage as the loadout shows it
  far                          the airframe and the gear-up part as one silhouette, for the far stage
or, given the rounds' parts (stages.py rounds), each round to its own budget, for rounds-far.glb.
The colours sit on face corners, so welding keeps every colour edge.

Usage (from this directory):
  blender -b --factory-startup --python-exit-code 1 -P decimate.py -- parts.glb fa18c-far.glb [NAME=TRIANGLES ...]
then check it with farcheck.py and pack it into ../../web/src/assets/ (README, Distant stages)."""
import bpy, bmesh, math, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree

BUDGET = {'airframe': 4200, 'up': 300, 'down': 700, 'burner': 80, 'far': 400, 'pylon_5': 90, 'aim9m': 120, 'aim9x': 120, 'aim120c': 150, 'pl10': 130, 'pl15': 150, 'yj83k': 180, 'mica-infrared': 130, 'mica-radar': 130, 'hammer': 170, 'scalp': 420, 'at730': 120, 'aster30': 300, 'ceptor': 130, 'rim162': 200, 'rim116': 160, 'sm2': 500, 'sm6': 800, 'hhq9': 300, 'r77m': 150, 'r74m2': 180, 'kh58_open': 180, 'agm88': 180, 'kh69_open': 220, 'agm65d': 320, 'agm65e': 320, 'agm65g': 320, 'agm65h': 320, 'agm65l': 320, 'lau117': 200, 'lau88': 300, 'cbu87': 300, 'cbu97': 300, 'cbu103': 300, 'cbu105': 300, 'alq184': 240, 'ter9a': 400, 'lau105': 200, 'tank600': 240, 'bsu49': 240, 'gbu10_plain': 400, 'gbu12_plain': 400, 'gbu31_plain': 400, 'gbu38_plain': 400, 'gbu54_plain': 400, 'suu25': 160}
# a store part's budget by its kind, where BUDGET does not name it: a few dozen triangles keep a
# launcher's or a pylon's outline at 80 px, the largest size the medium stage was built to be drawn at
KINDS = {'pylon_': 60, 'rack_': 50, 'launcher_': 40, 'rail_': 40, 'tank_': 100, 'ejector_': 24, 'pod': 215, 'conformal_': 160}


def budget(name):
    if name in BUDGET:
        return BUDGET[name]
    for prefix, n in KINDS.items():
        if name.startswith(prefix):
            return n
    raise ValueError(f'decimate: no budget for {name}')

WELD = 0.0005    # model units (metres): soup corners closer than this are one vertex. A coarser weld (1 cm) merges
                 # sheets that only lie near each other into edges no collapse will take, and leaves three times as many
# Parts shaped from a solid stages.py writes (the jet as a flood from outside leaves it, a closed surface) rather
# than from their own faces, with the solid's name and the grid (metres) it is remeshed on. The jet is hundreds of
# separate panels, and a collapse cannot merge pieces that share no vertex, so collapsed as they are they break
# into shards; remeshed as they are, the open skin (the ducts, the nozzles) thickens into two walls a grid apart,
# which the collapse pushes through each other, holes from outside. The remeshed solid is snapped onto the faces
# it stands for, so it is drawn where the skin is, not up to a voxel outside it. 8 cm is under half a pixel at the
# 80 px the medium stage was built to be drawn at; the far silhouette's 20 cm a fortieth of its 8.
SHELLS = {'airframe': ('hull', 0.08), 'far': ('outline', 0.2)}
SNAP = 0.1       # metres: how far a remeshed solid's vertex moves to meet the faces, more than a grid's diagonal
# A round may bring a solid of its own, the part named for it with SOLID and its grid after (../far.py): one of many
# open panels breaks into shards as the jet does
SOLID = ' solid '
# Parts collapsed symmetrically about the centreline (Blender's y, the glTF's z): unforced, the collapse
# took one wing and left the other at some grids. The stores are a side's own and are not.
SYMMETRIC = ('airframe', 'up', 'down', 'burner', 'far')
PLANAR = 1.0     # degrees: faces this near coplanar are merged before the collapse
SMOOTH = 40.0    # degrees: edges sharper than this stay hard
REACH = 0.05     # metres: how far off a part collapsed from its own faces the rays that paint it start: past the few
                 # centimetres its faces wander from the skin, and short of the part beside it
SMALL = 0.01     # a loose piece whose extent is under this share of the whole file's largest extent is dropped: at
                 # the largest size a stage was built to be drawn at (80 px for a 17 m jet, 0.21 m a pixel) it is under a pixel, and
                 # every piece costs the collapse triangles it cannot merge away
PASSES = 6       # collapses tried while a part is over its budget and each still takes off a hundredth

argv = sys.argv[sys.argv.index('--') + 1:]
src, dst = argv[0], argv[1]
BUDGET.update((name, int(triangles)) for name, triangles in (a.split('=') for a in argv[2:]))   # parts of another tool's, which gives their budgets as NAME=TRIANGLES (../far.py)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)

def triangles(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)

def specks(o, size):
    # drop the loose pieces whose bounding box's largest side is under size, but never the part's largest
    bm = bmesh.new(); bm.from_mesh(o.data)
    seen, pieces = set(), []
    for start in bm.verts:
        if start.index in seen: continue
        piece, stack = [], [start]
        seen.add(start.index)
        while stack:
            v = stack.pop(); piece.append(v)
            for e in v.link_edges:
                w = e.other_vert(v)
                if w.index not in seen: seen.add(w.index); stack.append(w)
        lo = [min(v.co[i] for v in piece) for i in range(3)]
        hi = [max(v.co[i] for v in piece) for i in range(3)]
        pieces.append((max(hi[i] - lo[i] for i in range(3)), piece))
    largest = max(pieces, key=lambda p: p[0])[0] if pieces else 0
    drop = [v for extent, piece in pieces if extent < size and extent < largest for v in piece]
    if drop: bmesh.ops.delete(bm, geom=drop, context='VERTS')
    bm.to_mesh(o.data); bm.free()
    return len(drop)

# Where a corner's colour is read over its triangle: the middles of an even grid's cells nearer it than the other
# two, as shares of the corner, the next and the last
SHARES = [[(3 * n + 1) / 27 for n in (i, j, 8 - i - j)] for i in range(9) for j in range(9 - i) if i >= max(j, 8 - i - j)]

def paint(o, source, reach):
    # Each corner of o takes the mean colour of the faces of source that rays from outside meet over its third of the
    # triangle: from reach out along the face's normal, back along it. A remesh's own colours come from whatever face lies
    # nearest, the wells and the cockpit under the skin as readily as the skin, and smear dark over the spine; a collapse
    # of the faces themselves keeps the corners on their edges, whose dark joint lines then spread over the whole of a door; and
    # a corner read at its own point alone spreads a lamp's lens or a stencil it lands on over a wing's worth of skin.
    tree = BVHTree.FromObject(source, bpy.context.evaluated_depsgraph_get())
    mesh = source.data
    colours = mesh.color_attributes[0]
    corners = [tuple(colours.data[i].color) for i in range(len(mesh.loops))]
    faces = [[(mesh.vertices[mesh.loops[i].vertex_index].co.copy(), corners[i]) for i in p.loop_indices] for p in mesh.polygons]
    out = o.data.color_attributes.new('Stage', 'FLOAT_COLOR', 'CORNER')
    missed = 0
    for p in o.data.polygons:
        normal, loops = p.normal, list(p.loop_indices)
        places = [o.data.vertices[o.data.loops[i].vertex_index].co for i in loops]
        for n, i in enumerate(loops):
            others = [places[(n + 1) % len(loops)], places[n - 1]]
            met = []
            for own, near, far in SHARES:
                at = places[n] * own + others[0] * near + others[1] * far
                hit, _, index, _ = tree.ray_cast(at + normal * reach, -normal, 2 * reach)
                if hit is not None: met.append((hit, index))
            if not met:
                hit, _, index, _ = tree.find_nearest(places[n])
                met.append((hit, index))
                missed += 1
            sums = [0.0] * 4
            for hit, index in met:
                ring = faces[index]
                # the colour across the hit face, weighted by nearness to each of its corners
                weights = [1.0 / max((hit - v).length, 1e-6) for v, _ in ring]
                total = sum(weights)
                for k in range(4): sums[k] += sum(w * c[k] for w, (_, c) in zip(weights, ring)) / total
            out.data[i].color = [v / len(met) for v in sums]
    for a in [a for a in o.data.color_attributes if a.name != 'Stage']:
        o.data.color_attributes.remove(a)
    out.name = 'Color'
    o.data.color_attributes.active_color = out
    return missed

def weld(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=WELD)
    bm.to_mesh(o.data); bm.free()

def collapse(o, budget, shell=None, small=0.0, symmetric=False, snap=SNAP):
    # o reduced to its budget and painted from the faces it had; shaped from a solid (shell: the solid's object and
    # its grid), a new object in o's place, which is deleted
    weld(o)
    source = None
    if shell:
        solid, size = shell
        source, name = o, o.name
        source.name = name + ' faces'
        o = solid.copy(); o.data = solid.data.copy(); bpy.context.collection.objects.link(o)
        o.name = o.data.name = name
        weld(o)
        for a in list(o.data.color_attributes): o.data.color_attributes.remove(a)
        o.data.remesh_voxel_size = size
        bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.voxel_remesh()
        bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.quads_convert_to_tris(); bpy.ops.object.mode_set(mode='OBJECT')
        # the remeshed solid snapped onto the faces it stands for, each vertex along its own normal: to the nearest
        # point, a thin slab's edge (a trailing edge) gathers onto one line in faces of no area, which keep no
        # normal for paint() to cast along
        m = o.modifiers.new('snap', 'SHRINKWRAP'); m.wrap_method = 'PROJECT'; m.target = source
        m.use_negative_direction = m.use_positive_direction = True; m.project_limit = snap
        bpy.ops.object.modifier_apply(modifier=m.name)
    have = triangles(o)
    if have > budget and not shell:
        source = o.copy(); source.data = o.data.copy(); bpy.context.collection.objects.link(source)
    dropped = specks(o, small) if small and have > budget else 0
    if have > budget and not shell:
        bpy.context.view_layer.objects.active = o
        m = o.modifiers.new('planar', 'DECIMATE'); m.decimate_type = 'DISSOLVE'; m.angle_limit = math.radians(PLANAR)
        bpy.ops.object.modifier_apply(modifier=m.name)
        bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.quads_convert_to_tris(); bpy.ops.object.mode_set(mode='OBJECT')
    for _ in range(PASSES):
        before = triangles(o)
        if before <= budget: break
        bpy.context.view_layer.objects.active = o
        m = o.modifiers.new('collapse', 'DECIMATE'); m.decimate_type = 'COLLAPSE'; m.ratio = budget / before
        m.use_symmetry = symmetric; m.symmetry_axis = 'Y'
        bpy.ops.object.modifier_apply(modifier=m.name)
        if triangles(o) > 0.99 * before: break
    missed = 0
    if source:
        missed = paint(o, source, 2 * size if shell else REACH)   # from a solid, far enough to start outside the skin the collapse wanders from, near enough to miss a neighbouring surface
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(SMOOTH))
    print(f'decimate: {o.name}: {have} -> {triangles(o)} triangles (budget {budget}), {dropped} vertices in specks dropped'
          + (f', {missed} corners painted from the nearest face where no ray met one' if source else ''))
    if triangles(o) > max(1.05 * budget, budget + 24):        # loose pieces stop some collapses a few short: farcheck.py holds the total
        raise SystemExit(f'decimate: {o.name} stays over its budget at {triangles(o)} triangles')
    if source:
        bpy.data.objects.remove(source)
    return o

objects = {o.name: o for o in bpy.data.objects if o.type == 'MESH'}
solids = {name: objects.pop(name) for name, _ in SHELLS.values() if name in objects}
own = {name.partition(SOLID)[0]: (objects.pop(name), float(name.partition(SOLID)[2])) for name in list(objects) if SOLID in name}
if 'airframe' in objects:
    # the far silhouette: the airframe and the closed gear doors, joined before either is reduced
    bpy.ops.object.select_all(action='DESELECT')
    copies = []
    for name in ('airframe', 'up'):
        c = objects[name].copy(); c.data = objects[name].data.copy(); bpy.context.collection.objects.link(c); copies.append(c)
    for c in copies: c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    far = bpy.context.view_layer.objects.active; far.name = 'far'; far.data.name = 'far'
    objects['far'] = far
corners = [o.matrix_world @ v.co for o in objects.values() for v in o.data.vertices]
for name in SHELLS:
    if name in objects and SHELLS[name][0] not in solids:
        raise SystemExit(f'decimate: {SHELLS[name][0]} missing, which {name} is shaped from (stages.py writes it)')
extent = max(max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3))
for name, o in objects.items():
    shell = (solids[SHELLS[name][0]], SHELLS[name][1]) if name in SHELLS else own.get(name)
    collapse(o, budget(name), shell, SMALL * extent, name in SYMMETRIC, 1.25 * shell[1] if name in own else SNAP)
for o in [*solids.values(), *(o for o, _ in own.values())]:
    bpy.data.objects.remove(o)
for o in bpy.data.objects:
    for slot in list(o.material_slots): o.active_material_index = 0
bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', export_materials='NONE', export_vertex_color='ACTIVE',
                          export_texcoords=False, export_animations=False, export_apply=True, export_yup=True)
