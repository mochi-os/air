"""compress.py: the map's largest pictures as KTX2, which the graphics card holds packed, from out/ into out/

usage: compress.py, in this folder, where apps/air/tools has its gltfpack (remote.py --send both, or heavy.py 3)"""
import os, shutil, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import texswap

PICTURES = {"ground-sand": "etc1s", "ground-eastern": "etc1s", "lagoon": "etc1s"}


def compress(name):
    with tempfile.TemporaryDirectory(prefix="ktx") as work:
        shutil.copy(texswap.GLTFPACK, f"{work}/gltfpack")
        Image.open(f"out/{name}.jpg").save(f"{work}/flat.png", compress_level=1)
        ktx = texswap.encode_ktx2(open(f"{work}/flat.png", "rb").read(), "image/png", "0", PICTURES[name], "color", work)
    Path(f"out/{name}.ktx2").write_bytes(ktx)
    print(name, os.path.getsize(f"out/{name}.jpg"), "->", len(ktx), flush=True)


with ThreadPoolExecutor(3) as pool:
    list(pool.map(compress, PICTURES))
