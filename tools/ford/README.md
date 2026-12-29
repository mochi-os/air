# Gerald R. Ford (CVN-78)

Our own model of the carrier, built from cited sources (`claude/plans/air-ford.md`). It replaces the Nimitz,
whose files it never opens: `test_build.py` fails on any line of code here that names them or
`apps/air/downloads`.

## Sources

Every source is listed in `references.json` with its licence and use: `trace` (a US government work or
CC0 imagery, may be traced and matched), `facts` (its numbers may be cited, never its figures) or `look`.
Every number the build uses is in `facts.json` with its source, where in it, and the words quoted from it;
placements no source states are in its `layout`, each saying what it was measured on.

```
python3 -I fetch.py [--record] [ID ...]   # downloads each reference into references/ (ignored by git), checked by hash
python3 -I sources.py                      # every facts.json quote is in its fetched source
```

- **`fetch.py`** - fetches every entry with a url into `references/` and checks its SHA-256; `--record` fills
  in the hash of a new entry. The Navy's hosts answer only full browser headers; a few serve certificates from
  the DoD's own authority, and those entries are marked `insecure`, the recorded hash vouching for the file. A
  web page (`volatile`) changes under its address: its cached copy is kept, and a fresh fetch that differs is
  reported. A photo's file must be a picture, fetched or kept: an image host that answers page headers with a
  page of its own (Reddit) is asked as for a picture where the entry says `"image": true`.
- **`sources.py`** - checks each quote against its source's text: HTML without its scripts, a PDF in reading
  order and in its layout (a table's rows stay whole only in the second), whitespace, quote marks and dashes
  folded.
- `references/research/` holds the research behind decisions 24 and 26 (LSO grading, the TACAN ident, the
  arresting gear and catapults), with the restricted LSO NATOPS text that must never be committed.

## Build

```
python3 -I paint.py DECK.png [--surface SURFACE.png [--occlusion OCCLUSION.npy]]                 # the deck's texture and its surface map
python3 -I letters.py LETTERING.png                                                              # the lettering's texture
python3 -I weather.py MAPS.npz MATERIAL COLOUR.png HEIGHT.png SURFACE.png                        # one weathered atlas (the build runs it)
blender -b --factory-startup --python-use-system-env -P build.py -- OUT.glb OUT.json [FEATURES.json] [--draft [--lines] [--clean]] [--cache DIR]   # under the probe.slice memory cap
```

- **`paint.py`** - the flight deck's paint (decision 6) from `layout.markings`, drawn in deck metres: the image
  is the deck seen from above, bow to the right, port at the top. Then `layout.stains` and the deck's wear as
  photographed (`layout.wear`): the non-skid's mottling, the landing area's tyre marks generated landing by
  landing and fitted to the band measured in a rectified overhead, the blast deflectors' soot and the scorch
  forward of their hinges, fluid drips, the tie-down fittings' lattice, and tyre tracks taxiing onto the
  catapults and the elevators and turning off the landing area. `--surface` draws the surface map from the same
  layers (`layout.finish`): the bare non-skid, the paint over it, the steel plates and covers let into it and the
  tie-down fittings, the tyres' rubber and the spilled fluid each with a roughness and a metalness of its own, and
  in red the shade of what stands on the deck, which the build bakes on a sheet just over it.
- **`letters.py`** - the lettering (decision 17) from `layout.lettering`: each cell of a small atlas holds a
  piece of text, white with a dark outline, stretched to fill its cell, or shapes drawn in the cell's own
  metres: polygons with holes and a drop shadow (the island's 78s, traced from a rectified photo), discs and
  rings, text in one colour or runs of several (the stencils and placards), and grime toward the foot. With
  `cutout` the atlas is clear but for what is drawn, so a plate shows the weathered face behind it.
- **`plates.py`** - the lettering plates' frames and the lamps round a cell's shapes (`lamps`: offset out from
  each outline and into each hole, spaced evenly), shared by the build, which stands a lamp at each, and
  `weather.py`, which runs rust from their brackets.
- **`weather.py`** - one weathered atlas (decision 17) from the maps the build bakes for a group of meshes
  (`layout.weathering.groups`): the haze grey shifting plate to plate with touch-ups and mottling, the plates'
  seams and frames as grooves in a height map, streaks of rust or dirty water from the group's fittings and the
  runs the photos measure (`runs`), each face's streaks as heavy as its photos' (`regions`), rust over every face
  in a box where a run cannot follow (`stains`: a rope's chafe in a chock's throat), grime toward the
  deck or the waterline, walking surfaces darker. The occlusion goes into the surface map (red, with the paint's
  roughness in green and its metalness in blue), never into the paint as well: the engine shades the sky's
  light by it. Over that, wear by zone: each
  texel's level, 0 almost clean to 1 the most worn, from the group's `level` and its `zones` (boxes, soft-edged,
  and facings), scales the paint's blotching (stretched up the walls), grime patches, rust and dirty water
  weeping down the walls, the scum line above the boot top and scuffs through dark paint (`wear`). The zones'
  levels are measured in the public-domain broadsides, transoms and bows (`references/research/weather`): the
  hull's lower walls the most worn, then the transom, the undersides, the island's lowest storeys, the flare
  and the sponsons, the rest of the island, its top and the mast, and the radomes almost clean. A group takes
  over the grey, or the paint it names (`from`: the island's radomes, `domes`, in their own white; the boot top,
  `boot`, in its black, colour only: `flat`; the bow's chocks, the coaming, the sheaves and their arms each in
  theirs). The bake poses the joints in `layout.weathering.raised` at their keys' end (the blast deflectors
  raised, as they are seen), so their occlusion is the pose's, and puts them back to rest for export; the pose
  reaches the cache's key through the faces it moves, so only the atlases near them re-bake. After the bake each
  mesh keeps one UV layer (`single_layers()`): where it wears the deck's paint or the lettering beside an
  atlas, the atlas layer (made as a copy of the other) holds both and the other goes, since the engine puts
  each material's images back by name on the first UV set.
- **`gallery.py`**, **`edge.py`**, **`stern.py`**, **`mast.py`**, **`tower.py`**, **`arms.py`**, **`under.py`** - her assemblies as plain
  geometry in the ship's frame, tried and tested without Blender, which `build.py` draws: the catwalks, landings,
  gun platforms, nets, seats and elevators' chassis round the deck's edge (`layout.gallery`, `elevators[].chassis`); the
  antenna house aft of the island; the transom, its mooring platform and fender frames (`layout.transom`); the
  island's mast (`layout.island.mast`); the weapon mounts, each in what is bolted down, what trains and what
  elevates; and what the hull carries under water (`hull.underwater`): the brackets and bilge keels, each screw
  with the shaft it turns on, and each rudder, its top cut to clear the hull however far it turns.
- **`regions.py`** - what the simulation reads of her for damage (`claude/plans/air-defences.md`): the regions that
  fill her and what each holds, one for each gun and launcher and one for the masthead's antenna among them so that a
  hit puts it out alone, her fixed radar faces, and how high her hull keeps water out.
- **`unseen.py`** - which of her faces show to the open air (`../shown.py` looks), at rest and with her mounts
  trained round, the deflectors raised, the elevators run down and the whips lowered in turn (`STANDS`). The build
  (`clean_up()`) leaves out those that never do before the sheets are laid, so they cost no texels either, each face
  left keeping its corners' normals. The hull, the elevators' wells and the deck stay whole (`WHOLE`): the checks read
  them as closed bodies and the engine by name. Her lines of fire and damage regions are measured before anything is
  left out. A draft keeps every face unless `--clean`. A face goes only whole, so where blocks stand on one another
  `scored()` first cuts each one's top along the next one's foot and drops what each covers of the other.
- **`sew.py`** - the build's last step on the painted model: every plate's edge given the corners that lie part way
  along it (`../seams.py`), of what never moves together and of what rides each joint. Without it the two sides of
  such a seam are drawn a hair apart and what is behind shows through as a row of single dark points (931 edges, the
  longest 79 m along the foot of the deck's side plating). It first cuts every plate at stations 10 m apart along the ship's
  axes: a plate given many corners is drawn as a fan from its far one, and needles tens of metres long and thinner than
  20 mm open hairs of sky near the camera. A draft is not sewn; `check.py` (`shape.seams`) counts what is left.
- **`build.py`** - the model in the plan's Contract: true metres, x forward, y up, z starboard, the origin on
  the centreline at the deployed waterline midway along the flight deck.
  - The deck wears `paint.py`'s texture and the lettering's plates `letters.py`'s, which the build runs
    unless `--draft`. Each plate maps its cell to read from outside its face. Its aft edge rounds down
    (`deck.round`): the deck is cut along lines parallel to that edge and each vertex dropped on a parabola
    over the last `length` metres, its edge plate's top and foot with it. Where the plate's foot hangs below
    the deck's underside (the fascia, `round.fascia`) it is a plate `FASCIA` thick, its inner face looking
    inboard and its lower edge down.
  - Every paint is drawn on the front of its faces only (glTF `doubleSided` false), but the sheets seen from
    either side, the panes and the nets (`BOTH`): a face seen from behind is not drawn, so every surface a
    camera can see is a face wound toward it. `outward()` turns each closed group of a piece outward by its
    volume, measured from one of its own vertices in double precision (from the ship's origin in Blender's
    single precision, the volume of a small part 80 m out was lost in the rounding, and good parts turned
    over at random).
  - Nothing lies a little behind a face facing its way, for the game's depth buffer to draw through it from
    afar (`depth.py`: the game camera's near plane, field and lines, and the gap a place a given size across
    needs). Where two pieces of a node touch on the same corners (a sponson's body on its foot) the faces
    between them go and they are one solid, told by the sides the pieces lie on (`tidy()`, before its weld). A flat face
    whose corners fold it past 30 degrees is cut into triangles (`unfold()`): drawn whole it has one normal, and is lit
    as neither half faces. Every face, curved or flat, keeps the closed skin's light when openings are cut in it
    (`shading()` before a node's first cut, `settle()` after its last): an opening whose outline stands a few
    centimetres off its plate leaves slivers beside it, metres long, that tip far over; a plate on a face stands off it as far as
    its size needs (`plate()`, up to `STANDOFF`; a larger one needs the face behind it cut away); a framed window's
    frame is a ring round its glass, the glass standing off the face as a plate does; a stowed console sinks as
    deep as its lid needs, and a whip's hinge housing stands as far over the deck; a railing's rails are each
    one bar mitred along its whole path, its posts (`POST`) a little thinner than the top rail, sunk a
    centimetre and stopping under it, and its mid rail (`MIDDLE`) 5 mm inside the posts' faces each side; a deflector's ribs across its rows are `RIBBED` deeper than those along
    them; a well sill's curb and comb stop `RESTING` under the sill, where the lowered platform rests; a
    path of bars (`shape()`'s `path`: frames, seals, the
    halyards) is one piece round its corners, mitred (`swept()`, closed where it ends where it began); a cast
    rim (`lip()`) turns down into its throat at once, with no flat ring in the face; a gun tub's knee's tail
    rises into the sponson from its foot. Some parts that met in one plane the facts move apart (the island's
    doors as plates, the halyards' feet spread, the bay frame's cross members and one brace of each cross
    slimmer than the others, the vehicles' generators each wall between the ones it meets); the rest
    `part()` sets apart once everything is built and before the clean-up: of two pieces with faces in one
    plane it lets the lesser's in by what the overlap's size needs (`apart.py`, a whole face's corners
    together, so its solid stays closed), leaving the flight deck and what `STILL` names where they are.
  - Each moving part is a node on its hinge or slide line, resting unrotated:
    - the catapult shuttles, the blast deflectors and the two
      integrated catapult control stations (`consoles`): each a cab sliding up `rise` out of the surface it
      sits in, its lid the layout's outline with its top in the deck's paint, a darker tier under it, its
      faces leaning in from its foot to its head with `panes` windows in each, and a skirt that stays under
      the surface; the waist's stands in a well outboard of the deck's edge (`sponsons`);
    - each blast deflector a panel hinged at the forward edge of its opening, inside the deck's yellow
      band, the opening cut from the deck over a pit (`pits`): its face tiles in the deck's paint, its back's
      ribs, its striped free edge and lugs; its keys ease it into and out of its stops. Its struts, a crank
      from a bearing in the pit and a rod to the panel's back (each panel's own lengths, solved to fold flat
      under it lowered), are two joints that `follow` it: their keys' input is its angle, and the ship file
      lists them as its followers;
    - the arresting gear's deck sheaves (in their own white, a red triangle on each drum's side facing its
      wire), the small hatch covers' hinges and handles (`fittings.hatch`, the node `hatches`), and wire
      supports, and the barricade's
      stanchions, hinged at their heads; a part stowed in the deck sits 2 cm under its top (`STOWED`), which
      hides it, where level with it the two surfaces tore;
    - the port whips, which lower for flight operations;
    - the elevators.
  - The pendants, the lens's lights and the deck's lights are the engine's, drawn from the ship file.
  - The island below its mast is drawn by `tower.py` from `island.tower`: its plated blocks, the four glazed
    levels leaning out over their walkways, the decks, bulwarks and railings of the passages, the radar faces'
    frames, and what hangs on them (louvred housings, aerials, doors, dishes, lamps on shelves, stretchers, the
    loudspeaker's stand). `parts()` gives the body apart from the fittings, since the engine takes its crash box
    from the node `island`; each pane is see-through (`pane`, tinted, alpha 0.45: glTF's BLEND) in a bolted
    frame, before a dark room (`room`): from the photos' camera the glass reads at 0.15-0.28 of its frame's
    brightness, as the sunlit photo's do. The mast is `mast.py`'s, from `island.mast`. `island.prisms` and
    `island.poles` with `drawn` false are not built: they stand for the ship file's crash box, the damage
    regions and the photo match's marks. The radomes are turned to their measured profiles (`profile`: acorns,
    capsules, spheres on drums), and the rest are details (`island.details`: the floodlight banks, ladders,
    pipes, signal lamps, the fittings on the base's faces, the halyards) as parts: boxes, cylinders, prisms, railings, dishes, domes, lathes, paths (bars or pipes along
    a line), ladders, stairs, plates and rings. A railing's posts stand evenly along each straight run, or,
    `bent`, along the whole of a path bent round a rounded corner; one post stands at each corner, square to the turn's
    bisector, and where two railings of one node meet end to end the later one adds none (`stand()`). The radar covers are plates on its faces (`island.panels`). The radomes are smooth
    in a flat node (`SMOOTHED`), 48 round.
  - Unless `--draft`, each weathered group's faces are unwrapped into one atlas (a mesh's one `atlas` UV
    layer, which its groups share) and baked: each texel's position, normal and occlusion, from which
    `weather.py` draws the colour and height maps; the height is baked into a normal map, unless the group is
    `flat` (the boot top: colour alone, its relief too fine to see). While a group bakes,
    every other face's UVs are gathered to one point, so only its own faces reach its images.
  - The weapons are drawn by `arms.py` from their kinds' sizes (`weapons.kinds`: the Mk 29, Mk 49, Phalanx and
    Mk 38) at their mounts (`weapons.mounts`): each stands on its deck, its joint `<mount>_train` turning on its
    axis and `<mount>_elevation` on its trunnion; the ship file gives each its pivot, muzzles and clear arcs. A mount whose barrel or body would strike
    the ship carries stops of its own (`travel`), and a clear line is raised until the body passes over what stands beside it (`build.py` `raised()`); `../sweep.py` checks both.
  - Every closed piece of a node is turned outward on its own when the node is tidied; an open piece keeps
    the winding it was built with. The weathering bakes read each face's facing, so a piece wound inward
    bakes as if it faced into the solid, and is not drawn where it is seen.
  - The bow's mast is square, with its fittings as parts on it; each port whip's hinge housing stays at the
    deck's edge as the whip lowers.
  - The hull is a loft of sections from the transom to the bow: keel, hull side to each side's knuckle, the
    flare, and the gallery wall up to the deck's edge, or along a wall (`hull.walls`: the quarters', the port
    midbody's) up the wall standing under it. Along a quarter (`hull.quarters`, from its wall's forward end to
    the transom, or to where an elevator's well cuts it) the section runs from the knuckle out through the quarter's measured points, straight between
    its sections, to the wall's foot, or under a sponson to the sponson's bottom at its inboard edge; it ends
    square at both ends, unless it starts at the transom itself, whose own face then follows it, and its aft end's
    knuckle and knee are landmarks; a quarter's or a profile's section
    starting under its knuckle would fold the plating back down over the side, and the build refuses it. Where the side steps out of the
    flare (`hull.profiles`: on each side, stretches of measured sections, a ledge, a face, a recessed wall) the
    section runs from the knuckle through the profile's points, straight between its sections (a shorter one's
    last point repeated), and on from its last point to the gallery's foot at the deck's edge as the flare
    does; each stretch ends square, the flare between them. Where a square end's two sections cross (a
    profile's face out of the flare below and inside it above), the face between them is split at each
    crossing into lobes (`earcut()`), one facing out of the stretch and the next into it, each crossing a
    corner of the strips either side so the hull stays closed. The hull's top is an open edge at the deck's
    underside, which the deck closes; where that edge strays outside the deck's outline (the port quarter's
    walls, the starboard gallery's foot, the stem) `lid()` closes the strip between, facing up, an edge that
    crosses the outline split where it does first. Under the round-down, where the side comes up to the deck's
    edge, its top is drawn in by the fascia's thickness times the round-down's share, behind the fascia that
    hangs there. What hangs on the sides clear of the sponsons
    (`hull.details`, `shape()`s: the boat cradle, walkway, gate and hoist in the starboard bay aft of the
    island, the ledges, balconies and strips along the flare, the laps in its plating) is built with the
    sponsons. The open decks in the sides (`hull.decks`: each an `outline` on the face whose plan line is
    `face`, cut `depth` in) are pierced into the hull once it is made (`pierce()`): its faces lying in that
    plane round the opening taken out and filled again round it (each outline of that region with the openings
    and earlier rims inside it on its own: given every outline at once, the fill laid triangles across the
    gaps between them), and from the opening's edge walls, a floor
    and a back run in, so nothing else of the mesh changes (Blender's exact boolean rebuilt faces far from
    its cut, and not the same way from run to run). A section stands at every corner of
    the deck's edge and every knot of the knuckle and the gallery, so the flare is flat between them and creases only there, and either
    side of a square step in the deck's edge (the starboard quarter's notch), so the hull steps square under
    it; the blisters on the hull side under the elevators (`hull.blisters`) stand out from it, each a face
    flat in plan (`face`: its |z| at its corner and at its top) over a slope back into the side, slotted where the
    elevator's rails pass, its ends square or drawn in, a `notch` cut up into its slope over a mooring chock,
    `ribs` down it, a stretch `raised` higher than the rest. The flare's reinforcing straps (`hull.straps`)
    are laid on the plating as built (`strap()`): each at its x, between its `heights` or as far as the plating
    runs, open over any opening it crosses, so they follow when the plating is reshaped.
    A profile's end may lean (a station's `along`, each point's own distance along the ship). Under each
    deck-edge elevator the flare is cut away to its well (`elevators[].well`): the section runs out along the
    flare only as far as the well's wall, which stands on the flare there and rises to the deck's underside,
    along the hull side between the rails the platform runs on (`rails`) and at each end parallel to the
    platform's own, or where an end was measured (`ends`: its x at the wall and at the
    deck's edge); `wall` stands the wall clear of the platform's inboard edge; the platform slides down to the hangar deck (`hangar`), and the hangar door's aperture
    (`opening`) is a hole through the side's plating, `depth` its thickness, and behind it a rectangular room
    (`room`), so the space runs on behind the hole's rounded corners: larger than the hole, its floor 5 cm under
    the sill (the plating's grey, walked on and shaded by the weathering, or its own `floor` paint), `beams`
    under its ceiling. The plating is a skin, as the rest of the hull: no face behind it round the hole, only
    its cut edge `depth` thick. Its door (`door`) is
    shut as the room's back, which is built in pieces (`pierce()`'s room `pieces`): the room's rectangle cut
    square `gap` [aft, forward] short of its ends into two equal leaves a `seam` apart, in the plating's grey,
    and behind the seam and the gaps a dark pocket a metre deep. Nothing lies a few centimetres behind a leaf
    for the depth buffer to draw through it in stripes. A fitting stands on the seam (the node `doors`); it and
    the doorway's forward end are landmarks.
    `pierce()` lays a hole's `floor` paint on its lowest edges by height. Each well's rails (`rail`) are pairs of strips
    standing in slots cut into its wall (in the hull's own sections, shaded by the weathering's occlusion), leaning
    where the photos show them lean, their feet rusty; between the two slots a gap runs under the wall (`gap`), as
    deep as a room behind it, also in the sections. Under a doorway's sill (`sill`) stand the wall's panel, a lip, and
    a fender on knees or the threshold's comb of teeth (the node `wells`). It is symmetric below the knuckles; under the waterline a height that is a share of the
    way from the keel up reads each station that share of the way up from its own keel (where the keel rises
    aft, the flat bottom and the bilge carry on between stations), the keel a monotone cubic through the
    stations' keels, the rings below the waterline at shares of that depth closest at the bilge, one on the
    waterline. It wears `antifouling` below the band's top (an edge cut level into the finished hull), `boot` up to the
    boot top, and ahead of its last station runs each height straight to the bow's forward edge: the stem's
    front (`hull.front`, its half-width by height, rising into the face's bottom edge, a section at each
    knot of the stem it rises past and where it rises through the boot top), or above it the bow's flat face
    (`hull.face`, its mooring openings `chocks`: each a cast rim (`lip()`, a half-ellipse section from the
    opening out to its outer radius, rolling over into a barrel inside, shaded smooth, the node `chocks`)
    round a throat pierced `depth` into the bow; its vents `vents`, rounded holes `depth` deep with a grille of
    bars across their mouths, each bowed `bow` out at its middle (the node `vents`), a section above and below
    each so one flat strip of the face holds it, cut before the throats); the sections ahead take the front or the face as their flat bottom. In plan the front's
    corners turn into the sides round a quarter circle (`hull.fillet`, or the front's whole half-width where
    that is less), with sections behind the stem's upright foot to draw it. Above the waterline forward of
    `hull.flare.from` the bow is drawn from `hull.flare`: each station's half-breadth at each height (between
    stations and heights on monotone cubics, easing over `fade` metres into the waterplane's own breadth), the
    fold along the side (`fold`: from nothing at its first x to a crease, its edge sharp from `sharp` on), and
    the rounded corner between the side and the front (`corner`, by height: the front's flat half-width, and
    how far the corner runs aft and out). The heights of a section are spaced by its own length and turn, and
    the rings follow the stem up the front. Over a
    crease (`hull.crease`, a side's stretch of plain flare) the plating rises straight from the knuckle to
    a bend at `height`, standing at its own measured |z| (`out`), the overhang running out from there to the
    gallery's foot, a well's wall standing on whichever strip it meets.
    Below the knuckles and over `hull.flare`
    the hull is shaded smooth, sharp where it turns more than 30 degrees and along the fold; the rest of the flare flat.
    Sections at sevenths of the rolled corner's turn at its top keep it round to the front plate's foot. A face
    lying wholly on the centreline (where the stem stands upright with a knife edge) is left out.
  - The side's boxes and small openings (`openings()`, after the hull): each box (`hull.boxes`) an upright face
    built back into the hull from a shelf to its top, its aft end raked where it leans, and where the flare
    stands outboard of it the flare cut away level in to the face, its back open (`pierce()`'s `level`, `back`
    None), clear of a well's wall beside it (the node `boxes`); each opening (`hull.openings`) placed by its x
    and height on the outermost plating of its node there (the hull, the boxes or the sponsons): vents
    (holes to a dark back), windows (glass `depth` in, a frame round them), closed chocks (a lip round a
    throat), recesses cut level into the flare (a rim, a railing across the floor and a ledge over plates parted
    by gaps, `apron`; bitts;
    a mouth of more than four corners each rounded at its own radius), a `sill` under a window,
    plain placards, and placards drawn from a lettering cell (the node `side_lettering`), each standing off its face
    5 mm or as far as its size needs (depth.py), a cell's marks able to fill its plate; the frames, lips,
    railings and plain placards the node `frames`. The openings on faces that share a face are cut together.
    Before the openings, the bays (`hull.notches`, `notch()`): over a stretch of the side the plating from a
    floor height up through the crease and the overhang to the foot of the deck edge's face taken out, and a
    bay built behind it (a level floor, ends square across the ship, an upright back `depth` in from the
    plating at its floor, its paint `back`, a ceiling at the foot). One over a box (`box`) starts a quarter
    of a metre under where the flare passes in behind the box's face, the box built back to the bay's back,
    so the box's top is the bay's floor.
  - The anchors (`anchors`, the starboard one given, the port its mirror image) are housed, drawn in the
    anchor's own axes: along its stock, ahead, and out of its pipe. The hawse pipe's end is a grey hood
    (`hood()`): a barrel round the shank through the plating, given as columns round its rim, each a place and
    a height and its place at the barrel's `base`; the rim runs smooth between the columns but for its sharp
    `corners`, its lip rolled, its bore dark at the bottom. Out of it stands the anchor: a square shank and two
    flukes in the bore, the crown's block (its edges chamfered, a pin standing out of its forward face) on the
    stock (a round bar with round ends), in the anchors' tan; and beyond the block the crown's slotted plate
    (one loop of chamfered bar seen through from ahead, its far edge `flare` further out at its back), rust,
    the faces into the slot a darker umber. The hood,
    the tan parts and the rust are weathered groups of their own (`hawse`, `tackle`, `corrosion`), so they carry
    baked occlusion, wear and rust weeps like the hull. The crowns' pins and the stocks' ends are landmarks for the photo match.
  - The bulb (`hull.bulb`, its own node) is a smooth loft: head on its measured outline, carried on above its
    top by the stem's front to the waterline; from the side its forward edge is the stem's profile below the
    waterline through a monotone cubic; in plan its nose a quarter ellipse `nose` long where it is widest,
    shorter in proportion above and below; aft of `taper` it narrows smoothly to nothing in the forefoot.
    Every section has as many heights above the anti-fouling's top and as many below, so the paint's edge
    runs along them.
  - The sponsons are prisms whose tops and bottoms may slope (a height per corner), carrying what stands on and under them (`details`: a deckhouse, railings, slots, and prisms under the deck whose faces slope, given a plan of their own at the top). Each corner is a landmark
    for the photo match. The gun
    tubs (`tubs`) on the aft sponsons' faces are a floor, a railing round its outboard sides and a knee
    under its aft end, holed (`knee.holes`, `section()`'s round holes), its outer end upright for `knee.toe`
    before its edge slopes to its foot; their guns are weapons' mounts. The
    coaming carries its station placards (`coaming.placards`), plates proud of its inboard face.
  - The gallery (`gallery.py`): each run a floor with a channel sill, its rail or plated bulwark and its pierced
    knees; on it the rafts in their racks, landings, ladders, jettison ramps, drums, lockers, reels (`reels`) and hose stations;
    outside its sill the lamps' slotted posts (`lamps`), at its ends beside a lift a post with a hailer (`posts`), and
    over the starboard shoulder a row of leaning boxes (`chutes`); under it toothed hoods, hanging boxes, pipes and,
    beside each starboard lift, three railed perches; and what is one of a kind, as plain shapes (`shapes`). The safety nets (the `net` material: a small image of cord whose holes are cut out, both
    faces drawn) hinge at the deck's edge on frames, bent rods round the corners. Each elevator carries its row
    of hinged plates, its nets and its chassis (`chassis()`): its edge plate, four girders, the first and last with
    an arm at either end (a girder's `arm`, its own numbers over `chassis.arm`: a box bent down from its
    `shoulder` to its `step`, a foot plate run on past it, stiffeners down its face and the ropes' nuts under
    the foot), and the bars across them. Every railing and the nets' frames are in the `rail` material: bars
    thinner than a photo resolves, which the photo checks leave out.
  - The stern (`stern.py`, from `layout.transom`): the lower transom raked out to the walkway's edge
    (`rake`), the mooring platform aft of it with its chocks and bollards (`platform`), the two fender frames
    with their fenders and booms (`frames`) and the boat landing between them (`landing`), the gun deck to
    starboard with the Phalanx's plinth and the box behind it (`gun_deck`), the bay and its fittings (`bay`), the
    brackets under the overhang (`knees`) and the two jettison chutes let into the round-down (`chutes`).
    The gun deck's outer sides lie on one plane with the hull's quarter (`gun_deck.plane`), a corner given without
    a z laid on it. `build.py` carries the hull's section over the walkway aft to the upper transom's face, its
    sides as the quarter's own (on the `square` side the quarter's ledge ends at the hull's transom instead, closed
    facing aft), cuts the face round the bay's opening, folds it (`fold`), pierces its two `outlets`, and stands the drop-light pole (`drop`, in two sections where it has a
    `gap`). The rest are parts by themselves (`transom.details`): the mezzanine with its disc and ladders, the
    pipe and mooring chocks, the LSO's windscreen, bottles and hose reel, the port aft sponson's pipe,
    boxes and netted cage, both aft sponsons' railings, and the red circles round the starboard aft RAM and the
    Mk 29 (a ring's `sweep` keeps the arcs the deck's edges leave). A deck circle takes its sponson's slope
    through its `facing`. A part that gives a `mark` is a landmark for the photo match at its `centre`.
  - The lettering's plates: the island's numbers on its faces with their lamps, its stencils and placards,
    and the stem's draught marks on the hull's side just aft of the stem, tangent to it.
  - OUT.json is the ship file (`ford.json`): the deck layout the engine and the flight core read (the
    landing line, wires and their sheaves, the lens and the lights among it), the island's collision prisms,
    the hull's waterline, and every joint's axis, drive and keys.
  - FEATURES.json holds the named points and curves the photo match measures.
- **Into the game:** `web/src/assets/ford.glb` is the build packed by `python3 -I pack.py OUT.glb OUT.json
  ford.glb`, and `ford.json` its ship file. The packing:
  - merges the parts that never move into one node (`ship`), a primitive a paint, which draws the ship in 251
    calls rather than 299. A part stays whole if it is a joint or hangs from one, or if the engine or the far stage
    finds it by name (`KEEP`: the vehicles and the island's walkways, which the engine's deck grid tells apart,
    and the deck, its skirt and underside);
  - encodes the images in KTX2 through `../texswap.py`: UASTC for every colour and surface map and the hull's,
    island's and domes' normal maps, ETC1S for the other normal maps, which are all but flat. ETC1S steps a colour
    coarsely: it turned the deck's blue-grey green and left patches a metre across on her, 3 to 5 of 255 off in blue
    over two thirds of the deck's 8x8 blocks and half the island's. Each is encoded as what its material uses it as: the
    colours sRGB, the normal maps as normals and flagged linear, so a reader taking the file's flag (three's
    KTX2Loader) reads them as the engine does;
  - compresses the geometry with meshopt (gltfpack `-cc -noq`: positions stay full floats, since 16 bits over
    the ship's length steps 5 mm; gltfpack drops the UVs of paints with no image, which nothing reads);
  - names each mesh after its part again (gltfpack drops mesh names, and the glTF loader names a part's meshes
    after them, which the engine's deck grid reads);
  - decodes the result with the game's own decoder (`unpack.mjs`, three's MeshoptDecoder under node) and checks it
    against the build: every triangle under the same part, in the same place, wound the same way, with the same
    normals and UVs (gltfpack's dropped degenerate triangles aside), every joint where it was and hanging from the
    same part, the kept parts whole, every mesh named, every material as it was. It exits non-zero on a finding.

  Its working files go in `apps/air/local/pack/` (ignored), inside the project, which the sandboxed encoders can reach,
  and outside `tools/`, which the sandbox keeps read-only. The
  tools that read the game's model (`raycheck.py`, `skyprobe.py`) decode it through `pack.plain()`.
- **The distant model:** `web/src/assets/ford-far.glb`, from the same build by `python3 -I far.py OUT.glb OUT.json
  ford-far.glb`, once the game's own model is packed, whose paints' order it reads. Below her far size (`ford.json`'s
  `stages.far`, 25.7 px as `claude/scripts/air/stagemeasure.py --write carrier=ford` measured it: about 12 km in the HUD
  view's 60 degrees, back to the full model at about 10.6 km) the engine draws it in place of
  every part of the full model but the deck, its skirt and underside (`CARRIER_KEEP`), in one call against some 150.
  Those are a part of their own in it (`deck`), drawn until the full model has loaded. It is the build posed as the
  game draws it (the whips lowered), each corner coloured by the mean paint of the faces it is on, read all over them
  (`spread()`), in linear light, less the part of the sky's light its occlusion hides (`SKY`). A cut-out paint keeps
  its mostly solid triangles (the island's plating round its windows) and loses its mostly open ones (the nets).
  - **Its triangles lie in the order the game draws the full model's paints** (`drawn()`, `ordered()`), and the engine
    draws it after the deck (`SHIP_FAR_ORDER`). The camera's planes are 3 m and 130 km, so at 30 km the depth buffer
    cannot tell two parts 18 m apart and the last drawn shows: in another order the island, the hull and the deck
    change places as the stages swap. gltfpack reorders what it writes, so each paint is simplified by itself, to a
    quarter (`RATIO`) or until a surface would move by a thousandth of its extent (`STRAY`), and `compress.mjs` packs
    them as they then lie.
  - 285,735 triangles, 2.6 MB. Of the models tried, the change at the swap was least with this one, all round and at
    every size from 9 to 28 px: 6.3 of 255 levels at worst in two runs, where simplifying as far as gltfpack's own limit and
    drawing it before the deck gave 10.8, and the same triangles in gltfpack's order 9.4.
  - Its check: one call a part, vertex colours, no images, each part's extent within a pixel at the nearest range it
    is drawn (`PIXEL`). Measure where it stands in again after changing either model, and build the game after.
  - Render comparisons of the two with the normal maps linear, as the engine reads them: read as sRGB they bend every
    normal, which put the KTX2 model 12-15 levels from the PNG build at 75-170 m.

## Check

```
python3 -I check.py OUT.glb OUT.json   # every fact measured back on the build, or exempt with its reason
python3 -I ../verify/photos.py photos.json OUT.glb OUT.json FEATURES.json --check --cameras CAMERAS.json   # the photo match
python3 -I ../verify/skyline.py photos.json OUT.glb OUT.json CAMERAS.json DIR                            # the sky check
blender -b --factory-startup --python-use-system-env -P sides.py -- OUT.glb OUT.json [FACES.json]       # nothing seen from behind
python3 -I stacks.py OUT.glb OUT.json                                                                     # nothing drawn through the face in front
python3 -I floating.py OUT.glb                                                                            # nothing standing on nothing
python3 -I defences.py OUT.glb OUT.json [CHECK...]                                                        # her mounts, regions and buoyancy
```

- **`sides.py`** - from each face drawn on its front only, rays into the space in front of it and behind it
  (Blender's ray tree; the see-through paints let rays through); one that gets away behind fails the face:
  a part wound inside out, a sheet seen from its back, a crack in a closed hull. A face in its plane facing the
  other way covers its back (a floor and the underside beneath it): each point within 2 mm of the other's
  plane, however far from the origin and however little out of level. Posed at rest and with every joint at its
  keys' end. FACES.json lists each failing face, its node, paint, pose, middle, normal, area and rays.
- **`stacks.py`** - where a face lies a little behind another and overlaps it along its normal, facing the same
  way or drawn on both sides, the depth buffer draws the one behind through the one in front in stripes from
  far enough off. Each such overlap fails where the front can be seen and its gap is under four steps of the
  game camera's depth buffer (near plane 3 m, 45 degrees over 1080 lines, 24 bits) at the distance where the
  overlap still spans three pixels: a plate half a metre across needs 4 mm, a door 8 m across 0.96 m. Its size
  is the side of the largest square inside the overlap, so a grid of ribs counts as its strips. Faces are paired
  among neighbouring cells of their normals (to a fortieth) along each cell's own axis, so two a degree out of
  parallel far from the origin still meet. The model viewer's logarithmic depth buffer is fine enough everywhere
  but at no gap at all.

- **`check.py`** - measures the build and its ship file against every `facts.json` entry, each within a stated
  tolerance, and fails outside it. Entries it does not measure are in `EXEMPT` with the reason; `shape.*`
  holds what no fact states (the hull under the deck, symmetric below its knuckles; the island on the deck; the
  deck's top on its round-down's plates; no node left in a plain paint that a weathered group takes elsewhere). The bow's plating stands at each
  `hull.flare` station's half-breadths, each side; each hawse hood's rim passes through the points the photos
  measure of it (its corners and its notch, within 0.2 m); and no plating hides the port hood's corner and
  crown from the eye of dvids9688116, which sees them past the stem (a fuller bow once hid them). The landing centreline reaches the
  deck's aft edge, its yellow drawn
  over the ramp's white, as DVIDS 7694418 shows it across the round-down; and the bow control station's band lies right
  outside its lid's rim on every side. The drop-light pole's yellow runs from its foot to its top with no face
  reaching into its gap, lines of sight aft from it past the walkway's height meet nothing, and the
  recess's raised deck stands out past it at the gap's foot. Every transom deck's edge with a drop beyond it
  (no deck within 1 m below, no wall) has a railing over it, but for the walkway's cut where the pole's ladder
  comes down. Every island
  railing and chain keeps clear of every radome's profile across its height. Every railing and deck circle on a
  sponson keeps to its top, within 0.01 m of its plane and inside its edges.
- **`floating.py`** - names every connected piece of her that touches nothing carrying it, its place, size and gap. Run it
  on a draft without `--clean`: a cleaned ship has lost the undersides nobody can see, and her bridge chairs read as
  loose.
- **`defences.py`** - what the simulation reads of her, against the built model: her mounts' hinges, muzzles and
  lines of fire, her radar faces, the regions, the height her hull is watertight to, what she displaces, the
  bow one closed, smooth skin, and her screws and rudders turning the way their drives say.
- **`GUESSES`** in `check.py` - the ledger of what was guessed: each text in `facts.json` that says a value is, how
  many times it says so, what and why. `test_check.py` fails on a guess the ledger does not hold.
- **`photos.json`** - the photo match's catalogue for the shared tools in `../verify` (their README): the
  photos' marks, the deck plan's anchors, the sea at the waterline, and the ship's regions (port and starboard,
  by part family). A photo's camera holds only where its marks reach: one marked forward of the island runs on
  unheld over the stern (facts.json `layout.notes.cameras`), so a placement there through a broadside view needs
  marks there too, or the correction `references/research/cameras` fits. Run both under the probe.slice memory cap.

## Tests

```
python3 -I test_sources.py
python3 -I test_paint.py
python3 -I test_check.py
python3 -I test_weather.py
python3 -I test_plates.py
python3 -I test_stacks.py
python3 -I test_sides.py
python3 -I test_raycheck.py
python3 -I test_pack.py
python3 -I test_far.py
python3 -I test_gallery.py; python3 -I test_edge.py; python3 -I test_stern.py; python3 -I test_mast.py; python3 -I test_tower.py; python3 -I test_arms.py; python3 -I test_under.py
python3 -I test_floating.py; python3 -I test_unseen.py; python3 -I test_sew.py
python3 -I test_defences.py
python3 -I ../test_texswap.py
python3 -I test_build.py   # runs Blender: under the probe.slice memory cap
```

`test_stacks.py` and `test_sides.py` hold the two checks to small models: the gap a size needs, a door a
little in front of a wall facing as it does, a back drawn, coincident faces, neighbours in a plane, a strip's
overlap and not the face it lies on, a grid of ribs, a stack under a lid and under glass, a plate a degree out of
a deck's plane 160 m out; a box wound out and inside out, a sheet, a crack, a sheet of two faces (one 2 mm out
of level 150 m out), a room glazed over seen through the glass. `test_raycheck.py` holds the ray check to small
models (a box met front first, a floor met from behind, a sheet drawn both ways, faces back to back within
2 cm, a start inside a box, and one inside a box whose ray meets a box within it front first) and its reader to
a small glTF file (the deck's frame, a mirrored node under a moved parent), and to the game's packed model.
`test_pack.py` holds the packing to small models: the fixed parts merged a primitive a paint, a moved, a turned
and a mirrored part carried into the world frame facing as they did, the joints, a part hanging from one and the
kept parts whole, the images copied; each mesh named after its part, a shared one described for each; and the
check finding each change (a triangle lost, turned inside out or moved a millimetre, a normal turned, a UV moved
where the paint draws an image, a kept part merged, a joint moved or hung from another part, a mesh unnamed, a
paint changed) but not a dropped degenerate triangle, a UV where no image is drawn, or a number written to fewer
figures. With node and gltfpack installed it packs one and decodes it. `test_far.py` holds the distant model to
small models: the deck, a part hanging from it and its skirt a part of their own; the paints in the order the scene is
walked, and one made, packed and decoded with its triangles in that order; a whip lowered as the engine
sets it, its normal turned with it; a paint's colour its factor times its image in linear light; a cut-out's solid
half kept and its open half gone; a face coloured by the whole of it; a mirrored part facing out; its check finding images, a second call and a short
extent but passing a miss under a pixel; and its constants (`KEEP`, the ship's length) the engine's, and its switch
the one the engine reads from her ship file.
`../test_texswap.py` holds the KTX2 encoding to small models: each image classed by the material slot that uses
it, one serving two classes refused, a file's transfer function read, and with gltfpack installed a colour
encoded sRGB and a normal map linear.

`test_paint.py` also holds the tyre marks to the measured band (core and shoulders along the landing line), its
taper and rounded aft edge, the streaks' contrast, the tracks' smoothness and their place on the texture, the soot
on its panel and the scorch forward of its hinge, the drips' places, the mottling's spread, the tie-downs on their
lattice, and the taxi tracks onto a catapult (faded where they join it) and an elevator, and off the landing
area (faded in where they leave it). The surface map gives each finish its roughness and metalness, takes the
rubber and the drips, and carries the shade it is handed.

`test_weather.py` weathers a plain wall's maps: the seams darker and grooved, the plates' tones, touch-ups,
streaks only below a sill, measured runs where they are put, a heavier run rusting deeper and uncapped,
regions scaling a face's streaks, a group's own
paint, walking surfaces, the occlusion, the grime toward the deck, and the sources at the lamps and the
radomes' seams, and a deck of its own non-skid (the stern's lower decks) with its plates' seams lighter; the
transom's rust where the photo puts it; the starboard well's sill rust where its photo puts it, weighted
past 1; the wear by zone (each zone over the
last, its edges soft, its facings), the worn wall blotchier as the level rises and its blotches long up the
wall, grime patches darker and browner, weeps down walls only, rusting and as many as the wear says, the scum
line just above the boot top, scuffs long fore and aft, none of them on an unworn wall; the facts' wear
against the photos' own measure (the lower hull at the low end of the 2022-2025 broadsides, every other zone
cleaner, the island's top and the mast the cleanest); and the hash's lots a seed apart unrelated. `test_plates.py` checks the plates' frames, the rings offset round a shape and into its holes,
the lamps carried onto a plate, and `letters.py`'s drawn shapes: a hole with the shadow cast into it, discs,
rings, runs of colours and grime.

## Sky through the hull

```
python3 -I raycheck.py [MODEL.glb]    # exact rays through the hull volume; non-zero on one that sees through
python3 -I skyprobe.py [MODEL.glb]    # finds candidate corridors for raycheck (over-reports open air)
```

Both default to the game's `ford.glb` and read rays in the deck's terms: metres forward, to starboard and
above the flight deck. Run raycheck after any change to the hull loft, its walls, flare or face, the sponsons or
the deck; a new sighting in the game becomes a ray here first. The closed parts are single-sided, so a ray
starts where a camera can stand, outside the ship, and its end only aims it: a start inside a part sees out
through the backs of its walls whatever the model, so each start must see the first wall along each axis, both
ways, from the front. A part built over a ray's start fails it until the start is moved out.

`test_build.py` builds a small lopsided ship, so a flipped axis shows, and checks:
- the frame, and each joint's sign;
- the control stations: stowed under their surfaces, raised by their rise with the skirt still under, the lid's
  top in the deck's paint over a dark tier, the faces leaning in, and a window counted into each face asked for;
- the deck's paint mapping against `paint.py`'s, and the texture on the deck;
- the lettering's texture, and that each plate reads from outside its face;
- the island's sloped levels;
- the hull's depth, waterline, stem, transom and symmetry, and that every face points outward;
- the bow's face and the stem's front below it as the flat bottom of the sections ahead of them, a section at
  each of the front's knots, and a quarter's wall inside the deck's edge;
- a quarter's section under its wall and under its sponson, its square ends, its landmarks, and the hull
  still closed; a quarter starting under its knuckle refused;
- a profile's section through its points and on to the gallery's foot, a short section's last point
  repeated, its square ends, the flare between two, and the hull still closed; the hull's side details
  built with the sponsons; an open deck pierced into a profile's face to its back, floor and ceiling, its
  raked end, on either side;
- a well's measured end standing where it was measured, clear of its rail, the other end the platform's;
- a well's hangar door pierced through its wall into the hangar behind it, its floor
  under the sill, the wall standing in the door's rounded corners; its door shut as the room's
  back, filling its rectangle short of its ends by its gaps, a dark pocket seen past them and through
  the seam (closed, its faces turned in), nothing behind a leaf or the plating facing either way (`stacked()`),
  the fitting on the seam, and their landmarks; the room rectangular behind the hole's rounded corners,
  its floor dark and not its ceiling, its beams its whole length a third and two thirds through it; its rails' flanges, web, slots, foot and top, the well half a
  rail past them; the sill's curb, posts and comb;
- the bow face's chocks: each rim's crown halfway out and its height, its throat its depth deep, dark at
  the back, and the face beside it; its vent: a hole its depth deep to its dark back, grey walls, rounded
  corners, the grille's bars across it;
- a crease: the section through its point in its stretch, none outside it, and a well's wall's foot on its
  lower strip; held, its bend's line aft of the hold where the knuckle narrows; on that flare a vent to its back, a window's glass and frame, a chock's lip round an open
  throat, a recess's level floor, back, railing and ledge, a plain placard, a lettered placard on a box (a large one
  standing off as far as its size needs), and a
  box's face proud below the flare and standing in its open cut above it, with its shelf and a window; the
  bow face vent's bars bowed; a bay through the crease and the overhang to the deck edge's foot (its floor,
  ceiling, ends and dark back each facing into it, the plating under and beside it as it was, every edge
  round it shared), and a box high on the flare under a bay (nothing of the hull outboard of its face above
  the crossing, its top the bay's floor built back to the bay's back);
- a red triangle on each sheave's inboard side, only there; a hatch's hinges on its outboard edge and its
  handle on its inboard edge; a coaming placard proud of the inboard face over its run;
- the bow's flare: its breadths at each station and between two, the fold from nothing to a sharp crease, the
  corner's round and flat, the stem's line, its easing into the waterplane, smooth but for the fold, and the
  hull closed with it under a wall and along a quarter;
- the anchors: their landmarks; the stock round-ended; the crown's block chamfered at every corner with its
  pin out of the forward face, its plate open to a view from ahead and further out at its back; the hood
  through each column at its rim and base, closed, facing outward, smooth round, its bottom dark; and the port
  anchor and hood the starboard ones' mirror images;
- the stem's front rounding into the sides where it leans and where it stands upright, the boot top's edge
  round it along a section, the hull smooth below its knuckles (one normal at each point, the keel's edge and
  the knuckles sharp, the flare flat), no fin on the centreline ahead of the upright stem, and the hull closed;
- the bulb: its section the outline head on and the stem's front above it, its nose on the profile and a
  quarter ellipse in plan, its profile without kinks at the knots, its taper, smooth and outward, and its
  paint's edge along a height;
- a sloped sponson's corners, and the draught marks beside the stem reading from outside;
- the deck's round-down: its surface on the curve at every vertex and between them, the edge plate's top and
  foot with it;
- a glazed level: a sight line across it through both sides' panes meets nothing else, the panes in BLEND
  leaning out; its walls the engine's crash box's, its glass and fittings not; a radome smooth and 48
  round with the island's plating flat;
- the island's details as parts (a railing, a dish facing aft, a brace to its end, a box, a bent pipe, a
  ladder's rungs, a stair, a slab), a turned radome in its group above its seam, faces turned out, and the
  lamps round a lettering cell's shapes standing out of the plate; a weapon's mount
  trained and elevated with its pedestal, the square mast with its fitting and a whip's hinge housing;
- a blister rounded at its ends and a square one, standing out from the hull side and running on into it; a
  profile's end that leans, a recess's stepped mouth and a window's sill;
- a gun tub's floor, its railing on the outboard sides only, and its knee down to the face, holed through
  at its holes and solid beside them, its outer end upright for its toe, a hole of any outline with its corners rounded, a knee at each end, and
  chains hung from posts in place of rails; railings in their own material;
- the flare's sections at the deck's corners, and the hull whole and wound one way;
- a catwalk's floor, railing and knees off the deck's edge, a platform off it, a dome's platform carried in
  to the edge, the raft canisters in their tiers, and the nets: cut out, both faces, rust-brown, their outer
  edge hanging between the frames, a net on both sides of a platform and none outboard of it, the stern's hung
  aft from its own floor, their frames in the railings' material;
- the transom's face round its bay, folded, its sides carried aft from the hull's own transom; a window rounded
  at its corners in a flatter frame, and a ring part between its radii; the drop bar in two sections round its
  gap; a railing bent round a corner, its posts evenly along the whole of it, its mid rail inside its posts'
  faces; one post at a railing's corner and none doubled where two railings meet;
- the weathered atlases: each group's colour and normal maps at its size, its faces in its material with UVs,
  the radomes their own group, and only the group's faces in its atlas; the boot top's colour alone; the
  deflector baked raised (its pit's walls open, read through the UV set the material names) and exported at
  rest; the pit's walls and floor facing into it; the cache re-baking only the deflector's atlas when it is
  baked lowered;
- one UV set a mesh, every textured material reading it, the deflector's deck tiles keeping the deck's
  mapping in it;
- the run aft (`SternTest`, the fixture's transom and the station ahead drawn as the Ford's, keel strip under a
  flat bottom): each height under the waterline reads the stations at its share of their depth, and the keel
  bends smoothly through a station; the boot nowhere below the anti-fouling's top;
- the ship file.
