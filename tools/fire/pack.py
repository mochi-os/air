"""pack.py SHEETS.json OUT_FOLDER BILLOW.json [shape|light]: put the baked bursts' pictures into two KTX2 arrays, a layer a frame, for
the game's billow.ts, and say which layers are whose. SHEETS.json is a list of { name, maps, frames, tall, foot,
seconds }, with how much of the simulation is kept (part) and how many frames of one that goes round are run into its first (round).

The first holds how each looks lit from the right, the left and above, and how much it hides; the second lit from under,
before and behind, and how hot it glows. gltfpack encodes the frames, as texswap.py has it do for the models, and their
containers are joined here: it writes no arrays itself."""
import base64, json, os, shutil, struct, subprocess, sys, tempfile
from compression import zstd
from pathlib import Path
import numpy as np
from PIL import Image
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent)); import texswap  # noqa: E402
GLTFPACK = str(HERE.parent / "gltfpack-native"); SIDE = 256
BOOK = Path(sys.argv[1]).resolve().parent if len(sys.argv) > 1 else HERE   # the maps are named from beside their list

def soft(a, reach):   # each the mean of those within reach of it
    for axis in (0, 1):
        n = a.shape[axis]; total = np.concatenate([np.zeros_like(np.take(a, [0], axis)), np.cumsum(a, axis)], axis); low, high = np.maximum(np.arange(n) - reach, 0), np.minimum(np.arange(n) + reach + 1, n)
        a = (np.take(total, high, axis) - np.take(total, low, axis)) / (2 * reach + 1)
    return a

def filled(light, alpha):   # what lies past its edge takes its nearest light, or the shrinking and the encoder would mix darkness into the rim
    out, have = light * alpha, alpha.copy()
    for reach in (2, 6, 18, 60):
        far, near = soft(light * alpha, reach), soft(alpha, reach); empty = have < 0.02
        out[empty], have[empty] = far[empty], near[empty]
    return np.where(have > 1e-4, out / np.maximum(have, 1e-4), 0.5)

def frames(sheet):
    z = np.load(BOOK / sheet["maps"]); n = round(len(z["alpha"]) * sheet.get("part", 1)); picked = np.round(np.linspace(0, n - 1, sheet["frames"])).astype(int)
    lap = sheet.get("round", 0)   # one that goes round runs its last frames into what came before its first
    if lap: picked = np.arange(n - lap - sheet["frames"], n - lap) if n - lap - sheet["frames"] >= 0 else picked
    for order, k in enumerate(picked):
        m = {c: z[c][k].astype(np.float32) for c in z.files}; over = order - (len(picked) - lap)
        if lap and over >= 0: w = (over + 1) / (lap + 1); m = {c: m[c] * (1 - w) + z[c][picked[0] - lap + over].astype(np.float32) * w for c in m}
        a = np.clip(m["alpha"], 0, 1)
        edge = np.minimum.reduce([np.minimum(np.arange(SIDE), np.arange(SIDE)[::-1])[None, :] + 0 * a, np.minimum(np.arange(SIDE), np.arange(SIDE)[::-1])[:, None] + 0 * a]); inside = np.clip(edge / 10, 0, 1)
        a = a * inside; hot = 1 - np.exp(-np.clip(m["glow"], 0, None) * inside / 1.6)   # billow.ts takes it back
        lights = {c: filled(np.clip(m[c], 0, 1), a) for c in ("right", "left", "top", "bottom", "front", "back")}
        yield np.stack([lights["right"], lights["left"], lights["top"], a], -1), np.stack([lights["bottom"], lights["front"], lights["back"], hot], -1)

def encode(pictures, folder):
    """each picture as a KTX2 container of its own, mips and all"""
    names = []
    for k, p in enumerate(pictures): names.append(f"f{k}.png"); Image.fromarray((np.clip(p, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(f"{folder}/{names[-1]}")
    pos = struct.pack("<12f", 0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0); uv = struct.pack("<8f", 0, 0, 1, 0, 1, 1, 0, 1); idx = struct.pack("<6H", 0, 1, 2, 0, 2, 3); held = pos + uv + idx; n = len(names)
    gltf = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(n))}], "nodes": [{"mesh": k, "translation": [2 * k, 0, 0]} for k in range(n)],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": k}]} for k in range(n)],
        "materials": [{"name": f"m{k}", "pbrMetallicRoughness": {"baseColorTexture": {"index": k}}, "alphaMode": "BLEND"} for k in range(n)],
        "textures": [{"source": k} for k in range(n)], "images": [{"uri": name} for name in names],
        "buffers": [{"uri": "data:application/octet-stream;base64," + base64.b64encode(held).decode(), "byteLength": len(held)}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 48}, {"buffer": 0, "byteOffset": 48, "byteLength": 32}, {"buffer": 0, "byteOffset": 80, "byteLength": 12}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 0]}, {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC2"}, {"bufferView": 2, "componentType": 5123, "count": 6, "type": "SCALAR"}]}
    Path(folder, "in.gltf").write_text(json.dumps(gltf)); shutil.copy(GLTFPACK, folder)   # the sandbox sees this folder alone
    r = subprocess.run(texswap.boxed([f"{folder}/gltfpack-native", "-i", f"{folder}/in.gltf", "-o", f"{folder}/out.glb", "-kn", "-km", "-tc", "-tu", "-tj", "4"]), capture_output=True, text=True, cwd=folder, env=dict(os.environ, BWRAP_PROJECT=str(folder)))
    if r.returncode: raise RuntimeError(r.stderr[-600:])
    data = Path(folder, "out.glb").read_bytes(); size = struct.unpack("<I", data[12:16])[0]; js = json.loads(data[20:20 + size]); body = data[20 + size + 8:]
    by = {m["name"]: js["textures"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]] for m in js["materials"]}
    for k in range(n):
        t = by[f"m{k}"]; image = js["images"][t.get("source", t.get("extensions", {}).get("KHR_texture_basisu", {}).get("source"))]; v = js["bufferViews"][image["bufferView"]]; yield body[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]

def join(boxes):
    """many pictures of one size as one array, a layer each"""
    first = boxes[0]; head = list(struct.unpack("<9I", first[12:48])); dfd_at, dfd_size, kvd_at, kvd_size = struct.unpack("<4I", first[48:64]); levels = head[7]
    def level(box, k):
        at, size, _ = struct.unpack("<3Q", box[80 + 24 * k:104 + 24 * k]); part = box[at:at + size]
        return zstd.decompress(part) if struct.unpack("<I", box[44:48])[0] == 2 else part
    for b in boxes: assert struct.unpack("<9I", b[12:48])[2:4] == (SIDE, SIDE) and struct.unpack("<9I", b[12:48])[7] == levels
    whole = [b"".join(level(b, k) for b in boxes) for k in range(levels)]; packed = [zstd.compress(w, 19) for w in whole]
    head[5], head[8] = len(boxes), 2; at = 80 + 24 * levels; dfd = first[dfd_at:dfd_at + dfd_size]; kvd = first[kvd_at:kvd_at + kvd_size]
    out = bytearray(first[:12] + struct.pack("<9I", *head) + struct.pack("<4I2Q", at, len(dfd), at + len(dfd) if kvd else 0, len(kvd), 0, 0) + bytes(24 * levels) + dfd + kvd)
    for k in reversed(range(levels)):   # the smallest first
        struct.pack_into("<3Q", out, 80 + 24 * k, len(out), len(packed[k]), len(whole[k])); out += packed[k]
    return bytes(out)

if __name__ == "__main__":
    sheets, folder, book = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]).resolve(), Path(sys.argv[3]); shape, light, told, first = [], [], {}, 0
    for s in sheets:
        pairs = list(frames(s)); told[s["name"]] = {"first": first, "frames": len(pairs), "tall": s["tall"], "foot": s["foot"], "seconds": s["seconds"]}; first += len(pairs)
        shape += [p[0] for p in pairs]; light += [p[1] for p in pairs]
    book.write_text(json.dumps(told, indent=2) + "\n")
    for name, pictures in (("shape", shape), ("light", light)):
        if name not in (sys.argv[4:] or ("shape", "light")): continue   # one alone, for two to be packed side by side
        with tempfile.TemporaryDirectory(dir=folder) as work: boxes = list(encode(pictures, work))
        data = join(boxes); (folder / f"billow-{name}.ktx2").write_bytes(data); print(name, len(boxes), "layers", round(len(data) / 1e6, 2), "MB")
