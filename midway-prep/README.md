# midway-prep

Offline tools that turn public surveys of Midway Atoll into the map the Air
client draws and the flight core flies over (`../web/public/maps/midway/`).

Chart: 1 unit = 1 m, x = east, z = south, an azimuthal equidistant projection
on WGS84 about 28.2334 N 177.3668 W (`map.json`'s `origin`).

## Sources

- **Land, trees and building heights**: NOAA's 2010 airborne lidar of the
  Northwestern Hawaiian Islands, set 3644 (public domain): the eight `.laz`
  files of Midway, into `lidar/`.
- **Depth**: NOAA NCEI's Midway elevation model at a third of an arc second
  (public domain), as `dem13.nc`.
- **Colour, today's shore and what still stands**: Copernicus Sentinel-2, the
  clear passes `scenes.py` lists through the Earth Search catalogue and
  `fetch.py` reads from the public `sentinel-cogs` bucket into `scenes/`.
- **Pavement and outlines**: OpenStreetMap (ODbL), in `osm.json`: the airfield, and the
  buildings as they once stood, which `town.py` brings up to today.
- **Close-up sand, grass and asphalt**: Poly Haven (CC0), into `detail/`.
- `shelter.png`: how far the reef shuts the waves out, from the NOAA NCCOS
  habitat map (public domain).

Only the tools, `osm.json` and `shelter.png` are kept here; the rest is
fetched again.

## Run

    python3 -m venv venv
    ./venv/bin/pip install numpy scipy scikit-image Pillow laspy[lazrs] pyproj rasterio
    ./box.sh --net python3 scenes.py       # and fetch.py: the network, for these two alone
    ./box.sh python3 grid.py               # then, in this order:
    # stack  align  town  land  paint  stand  shadow  sea  surf  pavement  detail  pack  mend  compress

`box.sh` runs a tool with this folder and the map to read and only this
folder to write. `town` and the last five write `out/`, which is copied over
`../web/public/maps/midway/` but for the `.jpg` files `compress.py` packs. After any change to it, build Air, export the
collision geometry (`claude/scripts/air/geometry.py`) and release World with
Air.

## Outputs

- `map.json`: origin, the lagoon pictures' reach, the corners the pavement and
  the trees are laid from.
- `land.json`: each island's heights on an 8 m grid, and its trees' tops for a
  jet to meet, packed (`flight/relief.go`, `land.ts`); its pictures.
- `coastline.json`: the islands' outlines, for the ships' courses and the map.
- `ground-*.ktx2`, `cover-*.png`, `ground-detail.jpg`: the land's colour, what
  covers it (red sand, green grass, blue paving), and the grain of each.
- `pavement.png`: the distance inside or outside the pavement's edge.
- `lagoon.ktx2`, `calm.png`, `surf.png`: what the bed gives back through the
  water, where the reef shuts the waves out, and the swell's arrival and surf.
- `trees.bin`: every tree's place, height and crown (`trees.ts`).
- `pmdy.json`: the airfield, its buildings as they stand today, and the piers.
