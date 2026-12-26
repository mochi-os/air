# Texture-only KTX2 surgery for a GLB (#200): encode embedded images >= MIN
# bytes to KTX2 via a minimal glTF wrapper through gltfpack and graft them back
# in place. BufferView order and indices are preserved (offsets recomputed);
# geometry, animations and materials are untouched - gltfpack never sees the
# real model.
#
# usage: texswap.py SRC DST [MODE] [UASTC] [QUALITY]. MODE (etc1s or uastc) encodes
# every image; UASTC lists image indices encoded UASTC whatever MODE says ("" for
# none). QUALITY, 1 to 10, is how closely UASTC images are kept: gltfpack's own 8
# if it is not given, and 3 is about 30% smaller with nothing to see. ETC1S's 4x4
# blocks smear lettering a few texels tall, so an atlas carrying text keeps
# UASTC. How each model is encoded is in its own README.md.
#
# Each image is encoded as what the model's materials use it as, which the
# wrapper tells gltfpack by the slot it puts the image in: a normal map linear
# and as normals, a metallic-roughness or occlusion map linear, anything else
# (base colour, emissive, unused) as a colour, sRGB. The KTX2 file carries that
# transfer function, which a reader such as three's KTX2Loader trusts. An image
# serving as two of those cannot be encoded for both, and is refused.
import base64, json, os, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

# Derived, never typed: these scripts are committed, so an absolute home path
# makes the asset pipeline runnable on exactly one machine. flipbook.py already
# resolved its own binary this way.
ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "apps" / "air"

GLTFPACK = str(Path(__file__).resolve().parent / "gltfpack-native")   # native build from github.com/zeux/meshoptimizer/releases (the npm gltfpack is wasm and lacks BasisU); NOT committed - fetch and chmod +x when regenerating
MIN = 50000

# The wrapper's material for each class: the slot gltfpack classes an image by
SLOTS = {
    "color": {"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}},
    "normal": {"normalTexture": {"index": 0}},
    "attrib": {"pbrMetallicRoughness": {"metallicRoughnessTexture": {"index": 0}}},
}


def load_glb(p):
    with open(p, "rb") as f:
        magic, ver, _ = struct.unpack("<III", f.read(12))
        assert magic == 0x46546C67
        clen, ctype = struct.unpack("<II", f.read(8))
        js = json.loads(f.read(clen))
        blen, btype = struct.unpack("<II", f.read(8))
        bin_ = f.read(blen)
    return js, bin_


def save_glb(p, js, bin_):
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * (-len(jb) % 4)
    bin_ += b"\0" * (-len(bin_) % 4)
    with open(p, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(jb) + 8 + len(bin_)))
        f.write(struct.pack("<II", len(jb), 0x4E4F534A)); f.write(jb)
        f.write(struct.pack("<II", len(bin_), 0x004E4942)); f.write(bin_)


def classes(js):
    # image index -> "color", "normal" or "attrib", by the material slots that use it
    uses = {}
    def mark(ref, kind):
        if not ref:
            return
        texture = js["textures"][ref["index"]]
        source = texture.get("source", texture.get("extensions", {}).get("KHR_texture_basisu", {}).get("source"))
        if source is not None:
            uses.setdefault(source, set()).add(kind)
    for m in js.get("materials", []):
        pbr = m.get("pbrMetallicRoughness", {})
        mark(pbr.get("baseColorTexture"), "color")
        mark(m.get("emissiveTexture"), "color")
        mark(m.get("normalTexture"), "normal")
        mark(pbr.get("metallicRoughnessTexture"), "attrib")
        mark(m.get("occlusionTexture"), "attrib")
    found = {}
    for source, kinds in uses.items():
        if len(kinds) > 1:
            name = js["images"][source].get("name", source)
            raise SystemExit(f"image {name} serves as {' and '.join(sorted(kinds))}: one encoding cannot be both")
        (found[source],) = kinds
    return found


def boxed(command):
    """`command` through the sandbox each build tool runs in, where that is
    installed. A build machine has none: remote.py runs the whole job in one of
    its own."""
    sandbox = os.path.expanduser("~/bin/bwrap-build")
    return ([sandbox] if os.path.exists(sandbox) else []) + command


def encode_ktx2(data, mime, tag, mode, kind, work, quality=None):
    ext = "png" if "png" in mime else "jpg"
    img = f"{work}/tex_{tag}.{ext}"
    open(img, "wb").write(data)
    # Minimal textured quad so gltfpack keeps and encodes the image.
    pos = struct.pack("<12f", 0,0,0, 1,0,0, 1,1,0, 0,1,0)
    uv  = struct.pack("<8f", 0,0, 1,0, 1,1, 0,1)
    idx = struct.pack("<6H", 0,1,2, 0,2,3)
    binq = pos + uv + idx
    gltf = {
      "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
      "nodes": [{"mesh": 0}],
      "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}]}],
      "materials": [json.loads(json.dumps(SLOTS[kind]))],
      "textures": [{"source": 0}], "images": [{"uri": os.path.basename(img)}],
      "buffers": [{"uri": "data:application/octet-stream;base64," + base64.b64encode(binq).decode(), "byteLength": len(binq)}],
      "bufferViews": [
        {"buffer": 0, "byteOffset": 0, "byteLength": 48},
        {"buffer": 0, "byteOffset": 48, "byteLength": 32},
        {"buffer": 0, "byteOffset": 80, "byteLength": 12}],
      "accessors": [
        {"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3", "min": [0,0,0], "max": [1,1,0]},
        {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC2"},
        {"bufferView": 2, "componentType": 5123, "count": 6, "type": "SCALAR"}],
    }
    wrapper = f"{work}/wrap_{tag}.gltf"
    json.dump(gltf, open(wrapper, "w"))
    out = f"{work}/wrap_{tag}.glb"
    mode = ["-tc", "-tu", *(["-tq", str(quality)] if quality else []), "-tj", "8"] if mode == "uastc" else ["-tc", "-tq", "10", "-tj", "8"]
    # the sandbox's workspace is `work` alone, the encoder copied into it
    # (swap()): inside the repository it would be the pnpm workspace, which
    # the sandbox holds read-only
    env = dict(os.environ, BWRAP_PROJECT=work)
    r = subprocess.run(boxed([f"{work}/gltfpack", "-i", wrapper, "-o", out] + mode),
                      capture_output=True, text=True, env=env, cwd=work)
    if r.returncode != 0:
        raise RuntimeError(f"gltfpack failed for {tag}: {r.stderr[-300:]}")
    wjs, wbin = load_glb(out)
    (wimg,) = wjs["images"]
    assert wimg["mimeType"] == "image/ktx2", wimg
    bv = wjs["bufferViews"][wimg["bufferView"]]
    ktx = wbin[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]]
    for f_ in (img, wrapper, out): os.remove(f_)
    return ktx


def transfer(ktx):
    # A KTX2 file's transfer function, from its data format descriptor: "linear" or "srgb"
    assert ktx[:12] == b"\xabKTX 20\xbb\r\n\x1a\n", "not KTX2"
    (dfd,) = struct.unpack_from("<I", ktx, 48)
    return {1: "linear", 2: "srgb"}[ktx[dfd + 14]]


def swap(src, dst, mode="etc1s", uastc=(), quality=None):
    with tempfile.TemporaryDirectory(prefix="texswap") as work:
        shutil.copy(GLTFPACK, f"{work}/gltfpack")
        swapped(src, dst, mode, uastc, work, quality)


def swapped(src, dst, mode, uastc, work, quality=None):
    js, bin_ = load_glb(src)
    kinds = classes(js)
    views = js["bufferViews"]
    swaps = {}   # bufferView index -> ktx2 bytes
    for i, im in enumerate(js.get("images", [])):
        bv = views[im["bufferView"]]
        if bv["byteLength"] < MIN: continue
        data = bin_[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]]
        encoding, kind = "uastc" if i in uastc else mode, kinds.get(i, "color")
        ktx = encode_ktx2(data, im["mimeType"], str(i), encoding, kind, work, quality)
        swaps[im["bufferView"]] = ktx
        im["mimeType"] = "image/ktx2"
        print(f"image {i}: {len(data)} -> {len(ktx)} bytes ({encoding}, {kind}, {transfer(ktx)})")

    # Rebuild the BIN preserving bufferView order/indices; recompute offsets.
    newbin = bytearray()
    for j, bv in enumerate(views):
        data = swaps.get(j) or bin_[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]]
        newbin += b"\0" * (-len(newbin) % 4)
        bv["byteOffset"] = len(newbin)
        bv["byteLength"] = len(data)
        newbin += data
    js["buffers"][0]["byteLength"] = len(newbin)

    # Route swapped textures through KHR_texture_basisu (no fallback image kept).
    swapped_images = {i for i, im in enumerate(js.get("images", [])) if im.get("mimeType") == "image/ktx2"}
    for t in js.get("textures", []):
        if t.get("source") in swapped_images:
            t.setdefault("extensions", {})["KHR_texture_basisu"] = {"source": t.pop("source")}
    for key in ("extensionsUsed", "extensionsRequired"):
        js.setdefault(key, [])
        if "KHR_texture_basisu" not in js[key]: js[key].append("KHR_texture_basisu")

    save_glb(dst, js, bytes(newbin))
    print(f"done: {os.path.getsize(src)} -> {os.path.getsize(dst)} bytes, {len(swaps)} textures encoded")


if __name__ == "__main__":
    swap(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "etc1s",
         {int(i) for i in sys.argv[4].split(",") if i} if len(sys.argv) > 4 else set(),
         int(sys.argv[5]) if len(sys.argv) > 5 else None)
