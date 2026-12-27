"""sim.py KIND SEED CELLS FRAMES OUT: simulate one burst of fire or smoke in Blender and keep what each frame shows from
its side: how much it hides, how it takes the light from any side, how hot it glows and how it moves."""
import bpy, sys, os, math, time, tempfile
import numpy as np
KIND, SEED, CELLS, FRAMES, OUT = sys.argv[sys.argv.index("--") + 1:]
SEED, CELLS, FRAMES = int(SEED), int(CELLS), int(FRAMES); rng = np.random.default_rng(SEED)
# each kind: the domain's height over its width, seconds of it, how it is let go
KINDS = {   # aim: how the jets are thrown (ball: every way; cone: up, within so many of the vertical); weight: under 0 it falls; steady: burns on from one place
    "fuel":   dict(tall=1.5, frames=100, aim="ball", jets=18, size=(0.10, 0.24), least=0.55, fuel=1.6, smoke=0.2, speed=1.75, last=13, start=-0.30, burn=0.42, soot=1.3, heat=1.5, weight=0.0, swirl=0.3),
    "crack":  dict(tall=1.0, frames=64, aim="ball", jets=80, size=(0.06, 0.11), least=0.7, fuel=1.6, smoke=2.0, speed=4.4, last=3, start=0.0, burn=2.2, soot=0.6, heat=0.25, weight=0.0, swirl=0.35),
    "billow": dict(tall=1.0, frames=128, aim="ball", jets=11, size=(0.20, 0.42), fuel=0.0, smoke=1.4, speed=1.1, last=8, start=-0.12, burn=0.5, soot=0.0, heat=0.12, weight=0.0, swirl=0.35),
    "flame":  dict(tall=2.0, frames=144, aim="cone", jets=7, size=(0.16, 0.30), fuel=1.0, smoke=0.0, speed=0.5, last=0, start=-0.44, burn=0.75, soot=0.35, heat=2.2, weight=0.0, swirl=0.5, steady=True, wide=0.55),
    "spout":  dict(tall=2.0, frames=120, aim="cone", jets=26, size=(0.06, 0.16), fuel=0.0, smoke=2.4, speed=6.5, last=8, start=-0.47, burn=0.5, soot=0.0, heat=0.0, weight=-1.1, swirl=0.15, wide=0.24, floor=True),
    "earth":  dict(tall=1.2, frames=96, aim="cone", jets=40, size=(0.04, 0.12), fuel=0.5, smoke=2.4, speed=5.6, last=5, start=-0.46, burn=2.0, soot=0.4, heat=0.35, weight=-0.35, swirl=0.25, wide=0.75, floor=True),
}
K = KINDS[KIND]
scene = bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
scene.render.fps = 24; scene.frame_start = 1; scene.frame_end = K["frames"]
SIDE = 4.0; TALL = SIDE * K["tall"]
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0)); box = bpy.context.object; box.scale = (SIDE, SIDE, TALL); bpy.ops.object.transform_apply(scale=True)
m = box.modifiers.new("Fluid", "FLUID"); m.fluid_type = "DOMAIN"; d = m.domain_settings
d.domain_type = "GAS"; d.resolution_max = int(CELLS * K["tall"]); d.use_adaptive_domain = False
d.use_noise = True; d.noise_scale = 2; d.noise_strength = 0.7; d.noise_pos_scale = 2.0
d.alpha = K["weight"]; d.beta = K["heat"]; d.vorticity = K["swirl"]
d.burning_rate = K["burn"]; d.flame_smoke = K["soot"]; d.flame_vorticity = 0.6; d.flame_ignition = 1.4; d.flame_max_temp = 2.6
d.use_dissolve_smoke = False; d.cfl_condition = 3.0; d.timesteps_max = 6; d.timesteps_min = 2
for side in ("front", "back", "left", "right", "top", "bottom"): setattr(d, f"use_collision_border_{side}", side == "bottom" and K.get("floor", False))
d.cache_type = "ALL"; d.cache_frame_start = 1; d.cache_frame_end = K["frames"]; d.cache_directory = tempfile.mkdtemp(prefix="fluid")
PHASE = rng.random() * 6.283; START = K["start"] * TALL; steady = K.get("steady", False)
# the jets: small balls of what burns or hides, flung out of the middle, each slowing as the air takes it
for j in range(K["jets"]):
    if K["aim"] == "ball":   # every way alike, a little unevenly
        up = 1 - 2 * (j + 0.5) / K["jets"]; turn = j * 2.39996 + PHASE; v = np.array([math.sqrt(1 - up * up) * math.cos(turn), math.sqrt(1 - up * up) * math.sin(turn), up]) + rng.normal(size=3) * 0.28; v /= np.linalg.norm(v)
    else: lean, turn = K["wide"] * math.sqrt(rng.random()), 2 * math.pi * rng.random(); v = np.array([math.sin(lean) * math.cos(turn), math.sin(lean) * math.sin(turn), math.cos(lean)])
    speed = K["speed"] * (K.get("least", 0.4) + (1.2 - K.get("least", 0.4)) * rng.random()); size = K["size"][0] + (K["size"][1] - K["size"][0]) * rng.random() ** 2
    foot = np.array([rng.normal() * K["wide"] * 0.45, rng.normal() * K["wide"] * 0.45, 0.0]) if steady else v * 0.08
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=size, location=(foot[0], foot[1], START + foot[2])); ball = bpy.context.object
    last = K["frames"] if steady else max(2, int(K["last"] * (0.6 + 0.6 * rng.random())))
    if not steady:
        for f in range(0, last + 2):
            t = f / 24; reach = speed * (1 - math.exp(-t * 5.0)) / 5.0
            ball.location = (v[0] * (0.08 + reach), v[1] * (0.08 + reach), START + v[2] * (0.08 + reach)); ball.keyframe_insert("location", frame=f + 1)
            s = 1.0 + 3.0 * t; ball.scale = (s, s, s); ball.keyframe_insert("scale", frame=f + 1)
    e = ball.modifiers.new("Fluid", "FLUID"); e.fluid_type = "FLOW"; w = e.flow_settings
    w.flow_type = "BOTH" if K["fuel"] and K["smoke"] else "FIRE" if K["fuel"] else "SMOKE"; w.flow_behavior = "INFLOW"; w.density = K["smoke"]; w.fuel_amount = K["fuel"] * (0.7 + 0.6 * rng.random()); w.temperature = 1.0
    w.use_initial_velocity = True; w.velocity_factor = 0.0 if steady else 1.0; w.velocity_coord = tuple(float(c * speed) for c in v); w.subframes = 0 if steady else 2
    if steady:
        for f in range(1, K["frames"] + 1, 9): w.fuel_amount = K["fuel"] * (0.45 + 1.1 * rng.random()); w.keyframe_insert("fuel_amount", frame=f)   # it gutters
    else: w.use_inflow = True; w.keyframe_insert("use_inflow", frame=1); w.use_inflow = False; w.keyframe_insert("use_inflow", frame=last)
bpy.context.view_layer.objects.active = box; box.select_set(True)
t0 = time.time(); bpy.ops.fluid.bake_all(); print("baked in", round(time.time() - t0), "s", flush=True)
def grid(values, n):
    a = np.empty(n, np.float32); values.foreach_get(a); return a
PACE = 1.0 if steady else 1.6; picked = np.unique(np.round(1 + (K["frames"] - 1) * np.linspace(0, 1, FRAMES) ** PACE).astype(int))   # a burst is quickest at first; kept = {}
for f in range(1, K["frames"] + 1):
    scene.frame_set(int(f))
    if f not in picked: continue
    order = int(np.searchsorted(picked, f))
    s = box.evaluated_get(bpy.context.evaluated_depsgraph_get()).modifiers["Fluid"].domain_settings
    low = tuple(s.domain_resolution); n = len(s.density_grid); k = round((n / max(1, low[0] * low[1] * low[2])) ** (1 / 3)) if n else 0
    if f == picked[0] or f == picked[-1]: print("frame", f, "cells", low, "times", k, "flame", len(s.flame_grid), "heat", len(s.temperature_grid), "speed", len(s.velocity_grid), flush=True)
    if not n: continue
    shape = (low[2] * k, low[1] * k, low[0] * k)   # up, away, across
    density = grid(s.density_grid, n).reshape(shape); flame = grid(s.flame_grid, len(s.flame_grid)); flame = flame.reshape(shape) if flame.size == n else np.zeros(shape, np.float32)
    v = grid(s.velocity_grid, len(s.velocity_grid)); v = v.reshape(low[2], low[1], low[0], 3) if v.size == low[0] * low[1] * low[2] * 3 else None
    np.savez_compressed(os.path.join(OUT, f"{KIND}-{SEED}-{order:03d}.npz"), density=(np.clip(density, 0, 8) * 31.875).astype(np.uint8), flame=(np.clip(flame, 0, 2) * 127.5).astype(np.uint8), speed=None if v is None else v.astype(np.float16), range=[density.max(), flame.max(), 0 if v is None else np.abs(v).max()])
print("done in", round(time.time() - t0), "s", flush=True)
