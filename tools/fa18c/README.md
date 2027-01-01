# F/A-18C

## Our own model: sources

The F/A-18C is being rebuilt as our own model (`claude/plans/air-fa18c.md`); the sections after this one
describe tools for the model it replaces. Every source the build draws on is listed in `references.json`, with
its licence and what the build may do with it: `trace` (a US government work, may be traced and matched),
`facts` (its numbers may be cited, its figures are never traced into the repository: NATOPS, and the contractor,
grant and AIAA reports) or `look`. Every dimension the build uses is in `facts.json` with its source and where
in it.

```
python3 -I fetch.py    # downloads each reference into references/ (ignored by git), checked by hash
python3 -I views.py    # true-scale top, side and front silhouettes from the HATP three-view
```

- **`fetch.py`** - fetches every `references.json` entry with a url into `references/` and checks its
  SHA-256; a file already there with the right hash is kept.
- **`views.py`** - renders the HATP overview's figure 2 (NASA, public domain) at 600 DPI and fills each view's
  outline into a silhouette mask, written to `references/<view>.png` with `references/views.json` (metres per
  pixel, nose apex, centreline). The side and front views are scaled by their dimension bars, 56.00 ft and
  37.417 ft. The figure draws the top view about 1.5% smaller, so it is scaled by its own 56 ft length; its
  span with missiles then reads 12.33 m, NATOPS's 40 ft 5 in to 0.1%. The figure is a sketch: the masks
  check outlines to a few centimetres.

  It also traces TP-3111 figure 5's six sections (FS 107 to 357, the last three with the LEX) into
  `references/sections.json`, at the one scale that fits TM-101724's heights and widths at FS 107, 142 and
  184 to 0.8 in. Where sources disagree, measured and dimensioned data win over the sketches. The HATP
  silhouettes run 2-6 in larger than these sections, partly the drawn line's width, and its top view draws the
  LEX 9-15 in wider than TP-3111 and TM-101724 agree on.

  Last, `references/profiles.json`: the HATP side view's top and keel lines and the top view's half-width at
  each inch of station, registered on the nose apex (FS 60.5, WL 100) and moved in by half the drawn line.

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft] [--cache DIR]   # through remote.py --memory 13, or heavy.py: 12 GB painted
python3 -I check.py OUT.glb OUT.json [--only GROUP[,GROUP...]]   # --only: just those groups (overall, layout, layout.motion, ...), as for a negative control
python3 -I outline.py OUT.glb [OVERLAY.png] [--threshold INCHES]
```

The model is checked by the procedure in `../verify/README.md`; these are its F/A-18C parts.

- **`build.py`** - builds the model in Blender from `facts.json` and the traced references, into the
  plan's contract (Contract in `air-fa18c.md`): true metres in the engine's axes, origin FS 456, WL 105, each
  moving part a node on its hinge resting unrotated, and its joints in OUT.json. The lifting surfaces take
  NACA 65A sections from TR-84's tables; near the wing's root its upper skin stands above that section by
  the lift three joint lines triangulated from the photos give it (`layout.wing` root, `root_lift()`,
  `rooted()`, each line keyed on the span station whose lifted skin stands at the photo point's buttline,
  about 0.25 in inboard of it, the up tilting outboard with the anhedral, and each drawn through by the
  chord station nearest it, `Surface.lines`): 4.5-7 in at BL 42-48, 1-1.5 in over BL 60-100, none from
  BL 132, and the LEX lands on it
  along its triangulated aft edge (`layout.lex` aft). The leading-edge flaps' backs, the trailing-edge
  flaps' fronts and the ailerons' fronts lie on the hinge lines the photos from above show (`layout.hinge`
  and its `leading`), where cr201687's areas (`wing.areas`, not built) would put the leading-edge flaps'
  backs 3.5-5 in behind theirs. The trailing-edge flap ends and the aileron begins either side of a slot
  0.6 in wide about BL 154.5, open behind the hinge line (the inner panel's back cut on the line across it),
  as the photos from above and below read it and show sky through it (`layout.surfaces`); both hinge on one
  line swept 6 deg, so over their travel their ends' faces turn across the span by at most a few hundredths
  of an inch near the hinge, which the check holds. The forebody lofts the cited sections over the HATP keel
  line, its nosecone on TM-101724's drooped axis; over FS 150-404 its bottom is flattened up onto the keel the
  photos' lower outline reads (`layout.belly`, `keeled()`), 0.3-2.1 in above that line, within 4-5 in of
  the keel only, its lower sides held; the LEX is a wedge whose span comes from TM-101724 and cr186938,
  its root's height from the traced sections and its edge's waterline from three side photos (`layout.lex`
  edge: the sections stood it up to 1.24 in higher, with a rise behind the apex the photos lack), its
  nearly flat underside traced (`lex.underside`) and
  carried down behind FS 357 onto the wing root's lower surface, so the root lies inside it (`layout.lex`
  underside), faired behind the LEX-wing junction onto the wing root. Every
  trace is read through its pixel steps, never step by step: the HATP profiles through each step's midpoint
  and then a 4 in Gaussian (`smoothed()`), the traced sections' outlines by a 1 in Gaussian along them
  (`destaired()`). Every run between cited values (section shapes, ratios, widths, the rear body's and the
  nacelles' knots) is a monotone cubic that arrives level at its last knot (`onward()`), never a straight run,
  which creases the skin at each knot. The top line follows the canopy's located points to the joint
  behind the canopy (FS 334). The canopy's aft fairing widens from the canopy's own section at FS 290 to
  the joint's wherever the joint is the wider, and closes round the glass's pointed top above (`flared()`).
  The glass ends on a cut along its lower edge as two side photos show it (`layout.canopy glass_edge`,
  `glass_edge()`), rising from a rail along the sill to a rounded tip at the canopy's aft end, with the
  canopy's metal panel below it; the faces are cut along that line, not ended on the loft's rings.
  Past the photos' last top reading (FS 318) the canopy's top runs on down its glass to a metal hood, which
  the side photos show from the glass's end (FS 322.4) over the canopy's aft end (FS 325) to the spine's crown
  at FS 329.5 (`layout.canopy` tail, `hooded()`): the section's upper part is lowered to that line, most at its
  top and fading to nothing 2.5 in or more below it (`tailed()`), so no edge runs along or across the skin
  there. From the joint to the rear fuselage (FS 412)
  each share of the section's height runs on one cubic from the joint's section to the rear fuselage's,
  leaving the joint level and arriving with the rear fuselage's slope, its top on the spine's crown and
  its lower body through the cited FS 357 section too (`lofted()`). No measured line is passed through
  point by point there: the side seam's points, which scatter by a few tenths of an inch, rippled the side
  when the skin was drawn through them. Behind the LEX the rear fuselage is a narrow spine on a
  broad deck (`layout.spine`): the crown is the profile photo's skyline cast onto the centreline (the HATP
  side view runs up to 3 in above it), the spine's width above its centre runs through the triangulated
  lower ends of its panel joints, and the deck stands near the LEX root's height from JOIN aft, joining the
  nacelles smoothly with its edge inside their sides, and drawing in and down into them by FS 640. The loft has a ring every 3 in over the nose and every 4 in
  from the canopy's aft end to the nozzles. Behind the junction the LEX's top comes down from the blade as it
  stands there, its edge riding the wing as drawn (`LEX_PROUD`), and lands along the aft edge the photos show (`layout.lex` aft):
  a diagonal over the wing root from FS 443 at BL 56.5 to the walkway's corner (FS 449, BL 42), then on over
  the fuselage's shoulder to a square end at FS 452, where it lies `LANDED` (0.04 in) off the skin's own line; the
  fuselage's facets between its rings stand up to 0.07 in over that line, so in places the top lies up to 0.03 in
  under the built skin, and its bottom a quarter inch under the top, inside the skin. Outboard of
  that corner a column lands on the wing; inboard it comes down onto the skin where it lands, at the slope the
  shoulder runs at behind the LEX, and the deck stands at its full height by FS 450.5, so the shoulder goes on
  from the LEX's end. Inboard of the wing root's crest, where the root's skin falls to its end under the LEX, a
  column settles onto the crest's height (`bridged()`) until the aft edge comes in to the crest, so the top
  bridges the hidden fall instead of dipping into it. Inside the edge the top turns from the edge line onto the wing's nose over `EASE`
  (`eased()`), as the edge itself climbs the nose at once. Each inlet is a raked D-shaped mouth on the outline the photos measure
  (`layout.inlet`), its flat side inboard: the splitter plate's own face, a ramp turning outboard as it runs aft from
  its leading edge into the duct with no gap or step between them (`splitter()`, `aft` and `turn`), the lip running round from the
  plate's top to its lower edge and thinning out over `runout` as it comes down to it. Its duct runs from the mouth's D through
  the nacelle to the engine face at X/D 6.5 (TM-103703), the F404's 28 in circle on the engine's axis
  (`engine.face`): its sections hold the floor dvids5135414 shows from ahead of the mouth (`layout.inlet` duct,
  `view`), and each main bay's roof stands under it (`bay_roof()`). Behind the crest that photo
  sees the floor rises as high as its sight line lets it, for the stowed wheel. The stowed main gear still stands up
  to 8.4 in through both (`over`): its leg's path is measured to 81% of the way up and carried on from there, and neither
  the game nor the model viewer draws it or its wells while the doors are shut (`joints.ts` `bays()`). Past the face the duct runs on as the fan's casing, a wall
  closing it behind the fan (`fans()`, `layout.inlet` fan): the bullet, 18 inlet guide vanes and the first stage's
  blades, one still node a side, painted its own metal and held light enough for the vanes and blades to read (`faced()`, `colour`, `light`);
  the walls keep the airframe's greys, shaded by the occlusion alone, whose reach (Cycles' 10 m
  with no world) takes in the whole duct. Behind the lip its outer skin rides the
  nacelle as it grows (`target()`), carrying the mouth's D as it stands off the nacelle at the lip, that
  difference fading out by `JOIN` (FS 440), where it hands over to the rear fuselage on one ring, round the
  duct, where the nacelles join the fuselage whole; each nacelle's bottom follows `layout.nacelle`:
  the HATP keel line to FS 500, the photos' lower outline over FS 606-630, and the profile photo's outline
  on to the nozzles. Over the main gear doors the section reaches down to the doors' line (`layout.nacelle` door,
  FS 460-580, up to 3.8 in below the nacelle's own line), which the HATP figure's wind-tunnel model lacks, so
  each nacelle rounds whole under its doors and runs back onto its own line without a corner behind FS 580. Under each
  nacelle at FS 563.5-573.5 a raised box with a triangular scoop in its face stands on it (`boxes()`,
  `layout.nacelle` scoop): the side views read its bottom as the skin's, and the skin once stepped up 2 in
  across the doors' whole width behind it. Between the nacelles the belly is one soft groove (`grooved()`,
  `layout.groove`): from the photos' centreline (`belly()`, its knots faired within what the photos leave them,
  `slack`) to each nacelle's lowest point on a smoothstep, level at both ends. This departs from the photos by
  the user's ruling (2026-12-02, #298), as the old model does: they show the bays' bottoms nearly flat out to
  their outboard edges, a band rising from there to a crease on the side; built so, with the belly a flat band
  and the doors a blister under the nacelles' own sections, the underside folded at every edge and read as
  wrinkled beside the convex skin elsewhere. The photos' centreline and the inner doors' inboard edges still
  hold within 0.8 in. On each nacelle's side over the
  cheek station stands its fairing, one faired body, airframe (`fairing_cheek_*`, `layout.nacelle` cheek). Between the flaps and the
  stabilators each nacelle's outer side is flatter than its section (`layout.nacelle` side, from the body
  strips and the lower corner seen from below): `nacelle_side()` solves the outboard half's width and
  exponent through both, `union_ring()` draws the deck's edge in to `DECK_SIDE`, where the union passes within
  0.1 in of the strips' line, and the plain and reshaped outlines are blended point by point, easing in from FS 480 and out by
  FS 680. Behind the main gear bay the lower outboard quarter takes its own exponent (`side` lower, faded in over
  FS 586-616, behind the doors), so the lower corner is as round as the views from below read it; beside the main legs' stowed shock struts (FS 444-482) the lower outboard quarter is a little squarer than the section's own (`layout.nacelle` bay, `bay_power()`), room for them under the inner doors. Aft, the upper outboard quarter of each nacelle takes a fuller exponent of its own (`layout.nacelle` shoulder,
  `quarter()`), faded in from FS 620 and out into the end circle, the crown, the side and the lower half as they were. Behind the speedbrake the top's centreline falls into the V between the nacelles' tops and the
  body narrows to the strip between the nozzles (`layout.spine` tail, `narrowing()`), the steps round the
  section spaced along its legs between the nacelle's top, side and bottom (`spaced()`). The body's top there
  is the V's floor (`core_power()`), its walls straight from the floor's edges to the nacelles' tops,
  giving way to their round sides at the nozzles (`walled()`), and below a notch no ray from the centre
  sees is closed over its mouth (`valley()`); each nacelle ends on its outer flaps' start circle, `LIP`
  outside it, its lip over them (`layout.nacelle` end). The crest checks the side outline's top there;
  ahead of the speedbrake it stays as fitted, the photos there unsettled.
  From `JOIN` aft the points that bridge the tunnel between the nacelles run evenly along the outline
  without the side's reshaping, placed at the same angles on the outline with it (`along()`). Behind the forebody the sections' lower
  steps run evenly along the outline, not round its centre, and the fuselage is split into triangles before
  any panel is cut from it, so panel and skin share them. The canopy's sill, top line and
  leaning bow and aft edge are where the photos put them (`layout.canopy`), the glass's section a
  superellipse fitted to the photos' outlines, its faces split eight ways across the loft's columns on a
  curve through the loft's own points (`finer()`), since a foot from the seat the bow's frame showed the
  columns as a polygon, the metal either side of the bow, the windscreen's strap and the canopy's frame, as wide
  as `band` gives and the pane's lower forward corner rounded; sweeps of each section's turn beyond its own curve hold the windscreen's last 6 in
  and the canopy's first foot (`layout.canopy`). Its shell stands a seal's step proud of the loft over a strip
  of skin left under its rim, so it slides aft up the sill and swings about its aft top clear of the skin
  (`layout.motion canopy`, `proud()`), the strip left out from the side frames' forward end to as far aft as
  their aft end slides, their outer walls closing the slit from inside (`layout.panel canopy sides`). Behind the
  radome stands the gun's muzzle fairing (`muzzle()`, `layout.gun`: a plate of bare metal over the skin cut
  away under it, its port and two vents open to pockets, and `gun_cover`, a piece in the skin's own paint that
  takes its aft edge's rise down again beside the probe's forward door, which rises with it), and on each shoulder of the spine a teardrop fairing with sealant round
  its foot (`teardrop()`, `layout.antennas` shoulder). Parts with a colour of their own (`layout.paint` parts)
  trade the greys for it under the same weathering (`tinted()`). The nose carries the probes, fairings, light strips and blade
  the photos place (`layout.aoa`, `pitot`, `blisters`, `formation`, its strips laid in three panels, `blade`, thinned in from
  its edges on a foot that eases out of the skin (`nose_blade()`); each angle-of-attack probe's plate
  and its seam each an open band, `band()`, the plate's opening under the probe's flange, the seam's inner ring
  0.002 in outside the plate's, past `tidy()`'s weld, so each paints on its own island), the fins their tip pods
  (`layout.pods`: each lofted through rows of its traced outline, one whose two faces differ given each face's own
  (`faced_pod()`), the large one's nose two flats on the plate it stands on; on each face what the photos show
  there, its cable cover and plate, inboard the conduit into the upper pod and the stubs standing on the two, outboard the strobe's rim and the vent
  under it (`fin_covers()`), their trailing edge ahead of the cited chords' end by `layout.fin` trim, as the photos show it)
  and a fixed root piece under each (`fin_root_*`: the root's section carried down the fin's
  plane to half an inch inside the built skin, cast point by point every 2 in of chord, since the root is a
  straight chord over a deck that falls away aft) with the riveted fairing along its outboard side
  (`fin_fairing_*`, `layout.fin` fairing: from the fin's face at the photos' upper edge straight down to the
  nacelle at its foot, and behind the band a plate on to the rudder's lower leading corner, drawn in onto the
  fin, its foot on the fin root's traced line, aft), the rudders' outline the photos' (`layout.rudder`); under each outer panel hangs the fairing at the fold hinge that carries the position
  light (`underwing()`, `layout.wing_fairing`: pointed in plan, a blunt nose, square at the aileron's hinge and
  a shallower tail piece on the aileron, both folding and flexing with the panel), and a simple cockpit with
  its pilot sits under the canopy: the detailed cockpit's own pieces (`cockpit.py` `simple()`), each where its
  controls rest, those under `layout.cockpit` smallest dropped, merged into `cockpit_panels` (the material
  `cockpit`, out of the paint's atlas: the detailed cockpit's swatches in a draft, and in the painted build an
  atlas of its own, `Simple.paint()`, `layout.cockpit` paint, painted as the detailed cockpit's panels are over its
  own bakes, its occlusion cast by itself and the pilot) and `cockpit_combiner`, held `layout.cockpit` clear
  inside the skin (a piece wider than its trimmed taken in at that line point by point, a smaller one moved in
  whole); the canopy's bow frame, mirrors and chart light riding the canopy as `cockpit_canopy`, held the same
  way `within` the canopy's outermost skin, shut (held at it, its faces came out through the skin's between their
  corners as black slivers); and the pilot (`pilot.py` `figure()`, `layout.pilot`): ANSUR II's
  median male in the seat, his helmet where the exterior's photos see it (`layout.cockpit` helmet: the shell's
  back and top on theirs), hands on the stick and throttles, feet on the pedals. What is soft or cast on him (the
  suit with its folds, the vest, the collar, the head, the mask, the sight's housing with its display unit out over
  the brow, the gloves, the boots) is a signed distance field joined from simple bodies and meshed where it is
  zero (`meshed()`); what is flat, round or straight (the harness, the risers, the hoses, the pouches, the visor)
  is laid ring by ring on those fields, so nothing worn passes through what is under it. He has a material of his
  own (`pilot`): the same swatches in a draft, and in the painted build an atlas of his own (`paint_pilot()`,
  `layout.pilot` paint): unique UVs (`unwrapped()`: an island that lies on itself cut again at a finer angle, or one
  part's paint shows on another), the finish each face wears, shaded by his ambient occlusion among the simple
  cockpit's parts alone and by his cavity, the same over a short reach (the folds, where gear lies on him), his
  `cloth` finishes uneven and softly folded
  (`cockpit.py` `cloth()`), and his clothes' seams, zips and rows of webbing (`pilot.py` `stitching()`,
  `layout.pilot` gear seams), each line laid on the clothes' own surface and drawn by each cloth texel's distance
  from it (`stitched()`); with a surface map of each finish's roughness and metalness (`layout.panel` paint
  surface), so the visor shines and the cloth does not. `layout.cockpit` holds what the exterior's photos see of
  them, which the check holds the two photo sets to. Each nozzle is twelve flaps, each its own joint
  (`layout.petals`): a curved outer flap with its stepped tab, and inside it the divergent and
  convergent flaps of the gas path, closing together. Beyond the throat the tailpipe runs forward as part of the
  fuselage's closed shell (`liners()`, `layout.burner`), and in it stands what the photos show up a Hornet's
  tailpipe (`turbines()`, one still node a side): the flameholder's two rings with the gutter and braces that join
  them, the mixer's plates, the spray bars, and past them the exhaust cone, the turbine frame's struts and the last
  stage's 83 blades. These and the pipe draw a sheet of their own (`burner.py`, `layout.burner` finish), laid by
  place, not by the atlas's unwrap (`sheeted()`): its colour, and how brightly each part glows, which the engine
  turns up in reheat. The
  paint (`finish.flaps()`, `finish.fairing()`, `layout.paint.nozzle`) gives the flaps brushed bare metal
  outside, each its own tone, its seams dark and shaded on one side; ahead of them the ring of 36 bare panels,
  sooted in streaks below; inside, the divergent flaps pale with sooty seams and four slots each; and light
  brackets on the exit's dark ring. The steps jog anticlockwise seen from behind on both engines. The probe (`probe()`, `layout.probe arm`,
  `layout.motion probe`) is a thin red tube bent at its brace, its canted nozzle dark-nosed with a white collar;
  it carries its door on seven bands and swings out about its root by the turn that takes both to where three
  photos put them, held there by a brace of two links (`probe_brace()`, `layout.probe brace`), the lower one
  carrying the probe light in a white dish, that folds under it as it stows; the panel over the
  opening ahead of it, from the radome's joint back and wider than the probe door, is a door of its own, opening
  while the nozzle passes and shut again before the probe is out (`layout.motion probe`, `forward_door()`), both
  doors' edges cast from two photos onto the skin (`layout.probe`, `clocked()`); the speedbrake turns to where three photos put it open, on
  a two-stage actuator from its well (`layout.speedbrake`, `speedbrake()`). The hook (`tailhook()`, `layout.hook`)
  hangs from the keel's aft end, its pivot fitting, which turns on the keel with the hook's sideways swing; its
  shank, the forging round the pin and the point are white, as the gear is, the point one casting: the shank
  flaring into its body round the aft-facing bore, the shoe under it leaning toward the pivot, and the through
  bolt's hex head and nut on the body's sides; the hold-down damper runs from a trunnion in the keel to a clevis
  on the forging. Flush panels (the speedbrake, the gear doors) are
  cut from the fuselage's own built skin (`cut()`, between stations and buttlines or inside a convex plan
  outline; a door of several convex pieces leaves no wall where two meet, and a piece may take only skin
  facing its way more steeply), its
  outer face on every facet, flush, its slivers collapsed first and the rim's corners they moved put back on the
  outline and the skin (`seat()`: the hole is cut on the outline exactly), each edge split half its depth under the skin
  (above, the outer face's finish; below, the inside's, `shape.flush`). Stood 0.15 in proud, each door's edge
  was a step the viewer's lamp lit as a light outline. The probe's doors, a loft over the skin's rings over a
  hole kept up to 0.09 in inside their edges, still stand 0.15 in off: the door's aft edge, swinging out with the
  probe, clears the skin behind it no closer. The
  paint draws the seam round each closed door as a panel line (`rims()`: each cut panel's outline, the probe
  door's curve and the forward door's rim), and round each hinged surface where it lies against the panel it was
  cut from (`hinges()`, `HINGED`: the leading- and trailing-edge flaps, the ailerons, the rudders and the wing's
  fold; the stabilators stand off the body and have none). A surface lies flush on its panel, so the bake has no gap
  to darken and the paint alone draws its edge: before, the flaps' and ailerons' edges read 0.99-1.00 of the skin
  beside them against the body's lines' 0.76. A seam is the surface's edges between a face lying on the panel or on a
  surface after it in `HINGED` (the cut's wall or an end, its middle within a hundredth of an inch of it) and a face
  in the open (`finish.bordering()`), so a seam two surfaces share is drawn once; check.py works it out again from
  the exported triangles (`hinged()`), both laid out alike (`finish.settled()`) so the panels' tones run and join
  it the same way, and reads the paint along it (`layout.panels` "seam's share"). Once the airframe is built, the skin under each door is cut away and a
  well stands behind the opening (`wells()`, `layout.wells`): each gear bay, the speedbrake's and the probe's,
  walls and a roof standing on the skin, their feet half of `UNDER` inside it (a main bay's roof under its inlet duct, sloping with it), sized to hold
  the parts that stow there, its faces turned in
  (`node(inside=True)`: `tidy()` turns every face out, and an open box's out is away from its bay). `tidy()`
  turns each closed island (`sealed()`) by the volume it encloses (`enclosure()`), after Blender's own turn: that
  turn guesses, and built the right LEX inside out while its mirror image came out right. The check's row
  `shape.faces` "closed islands turned inward" fails any closed part facing inward (`inverted()`: islands are faces
  joined across shared edges, as the build's are, so the cabin scoop's side triangles, touching its door only at
  corners, stand apart from it; an island is judged only where moving the origin round its box moves its volume by
  under 5%, which leaves open shells such as the inlets' skin and duct and the wells unjudged). A cut's
  plane takes a corner within 1e-5 m of it as on it. Before the hidden faces go, every part is mended
  (`mended()`, `mend()`): edges under 0.01 in and faces of no area dissolved; each face with a straight corner
  (a cut's point on an edge of a face it did not reach), which split later across the edge lays a triangle of
  no area and bends the shading round it, split into triangles inside its outline, as a well's concave cap
  needs; and dissolved again, for a triangle of no area the split lays where a face's corners run on one line,
  until no face with a straight corner is left (dissolving such a triangle rejoins it to its neighbour, which
  the cull's own split would lay flat again). The cull then judges the triangles exported. The
  cut is made last, after everything that drapes on or casts at the closed skin. Parts that stow inside it
  (the gear) are placed by ray casts on the built parts (`built()`). The gear stands where the photos put it (`layout.gear` legs and
  doors): each main leg a post down to a fork, a trailing arm turning on the pin between the fork's two lugs and running
  aft and 24 deg outboard to the axle's housing and the wheel (its turn about the pin the leg's compression), a shock absorber, a side brace folding at a knee and the planing mechanism's
  connecting link and bell crank (the side brace's knee gear down where the photos last see the brace, at the
  bay's edge, as dvids4642471 shows it with its boss and downlock spring; its structure pin placed for room);
  the leg swings aft and inboard about one trunnion axis while the arm draws up and the wheel turns about the arm's end, each by its
  own schedule over the swing (`settled()`), fitted to four take-off photos and, past the last of them, to the room (`layout.motion.stowed`, `main_members()`). The main leg
  too rests as it hangs in flight: the arm drooped below its standing angle by the shock's 12 in stroke, which
  the oleo drive takes back up to the stance the photos show (the points file's `static`). The shock turns
  about the boss the side close-up (dvids8678626, its camera solved from its EXIF focal length) shows where it
  meets the skin; its white upper cylinder runs on past that pin into the bay as far as the piston's stroke
  needs. Its eye swings round the arm's pivot out of the plane the shock turns in (the pin stands to one side
  of the arm), so each drive turns it and then leans it onto the eye (the `shock_aim`/`shock_lean` and
  `shock_turn`/`shock` pairs). Its castings are traced from the close-ups (`layout.gear` legs main castings:
  the post's head and clamp bands, the lower casting ending in a fork whose two arms lean out round the arm's
  barrel to a bushed lug each (`fork_arms()`), the clevis holding the shock's top (its outboard cheek a lug
  round the pin, the connecting link passing outboard of the casting), the trailing arm, a tube with a blunt
  front end over its neck, lofted through its own sections with its clamp, the knob under its end and its brake line in a coiled guard
  (`trailing_arm()`), the axle's housing on its end (`axle_housing()`), the round eye off the fork's inner arm, the shock's white cap with its
  red label over the black body and the can's ribbed collar, the can narrowing to its neck; the crank on a
  bracket out of the casting with the idler hung from it (`crank_mount()`); the planing linkage's lower rod with
  its bellows, riding the arm (`planing_rod()`), and its upper rod from the idler to a clamp on the lower, which
  turns, leans and draws out of itself to follow the arm (`planing()`: the photos show it standing only); the
  connecting link a white sleeve, a polished rod between two lock collars and a white rod end; the side brace's foot a universal joint,
  as dvids8678626 shows it: its fork's pin square to the brace and to a bolt down through the fork's middle,
  on which a spool turns in a clevis off the post, its castellated nut and end below, the fork rolling on the
  brace and the spool on its bolt to keep the pin square through the stroke, `layout.motion` braces side
  foot), and the fittings read off them face on
  (castings fittings: the shock's top pin hollow, the bell crank's round bolt heads, the
  castings' edges rounded, `hollow()`, `stud()`, `filleted()`; their heights off the faces they sit on are
  `STANDOFF`, which the photos, seeing them face on, cannot give), and each wheel's face from the side photos (`layout.gear` tyres:
  the tread's grooves, the rim's flange and the rings of its wall down to the web, with its lightening holes,
  nuts and studs, the slip mark in red on the wall, the hub's plate and the cap's steps (`drum()`), the nose wheels' dished inner faces; the main wheels' brakes on their inner faces, `tyre()`). Each leg's `full` in
  the points file is the oleo drive with the leg fully in, the most the engine pushes it: the main shock 4.3 in
  and the nose leg 4.0 in shorter than standing (their `reserve`), which lifts the wheels 7.9 in (0.20 m) and
  4.0 in (0.10 m) and keeps the tyres out of the deck on a 3.5 m/s trap. The main shock's chrome piston is a
  part of its own (`shock_piston`): it slides up inside the white cylinder, whose top stands in the bay, until
  it meets that cylinder's end, and the can then runs up over it. The nose leg is a
  vertical post hung from its trunnion on a yoke, with its castings traced from the side photos (`layout.gear`
  legs nose castings: one casting from the post aft to the drag brace's pin, its side sunk under a flange,
  its top edge just clear of the drag brace's rod end stowed; under it a dark seal, two blocks round the post with the
  steering's ring gear between them, and the arm from the launch bar's pivot aft to the torque link; the
  steering body upright to port with the valve block on its head (`gear_nose_block`); the torque link's disks,
  levers and rods, the pivot plates and the shaft across them; the boxes, connectors and lines round it), the piston, the axle's
  fork, the holdback bar and its spring, the drag brace (the retraction actuator: its cylinder turning about
  its pin in the airframe, the rod sliding out of it to a clevis on the web's pin, and the door hung under it, a tray
  that closes its slot in the skin, `actuator()`, whose front, turned up (`ramp()`), stands with the gear up in the
  opening the real jet leaves behind the long door: nothing closes it, so the packed file always draws the nose well;
  the cabin's ram air scoop and the open vent either side of that door are `cabin()` and `vent()`), the launch bar (`launch_bar()`: a beam recessed
  either side between its flanges, with its black band, the bored cross-head the shuttle takes and the tongue
  ahead of it) raised, the landing lamp and the approach lights' box on the post's front, each lens its own node the
  engine lights (the approach lights with the angle of attack, as the cockpit indexer). The leg rests as it
  hangs in flight, the oleo out by its extension; the oleo drive pushes it in, and the stance the photos show
  is the extension's worth of it (the points file's gear `static`). The holdback folds up along the piston as
  the oleo comes out (it rides `oleo.nose`, trailing at the standing stroke), so it lies folded in flight and
  through every retraction, and the launch bar folds down along the post's front as the leg retracts, each as far
  as its neighbours let it (`tucked()`). Each door, hinged on the
  skin, opens by the angle that brings its free edge's ends nearest the photos', and closes as long along the
  skin as the photos show it open (the forward nose doors to the centreline, where the leg passes). The gear's
  joints each ride one mechanism's drive (`sequenced()`): `gear.doors`, `gear.nose` or `gear.main`, each
  stroking as an actuator does (`stroked()`, `layout.motion stroke`): gathering speed over a short share of
  its time, steady, then easing to a stop. The points file's `motion.gear` gives each mechanism's share of
  the stroke's time each way (`timeline()`): up, the nose leg leads, the mains follow and the doors close last
  (`layout.motion sequence` and `doors`); down, the doors open first and both legs fall together
  (`layout.motion extension`). The engine runs them by direction (`web/src/game/gear.ts`); the checks pose
  the whole gear by one value through the retraction's timeline (`verify/model.py` `sequence()`). The third
  output, the features file, names points and curves on the model with the node each rides on, for the photo
  match. `--draft` leaves out the paint bake (seconds instead of minutes). `--cache DIR` keeps the atlases'
  UVs and bakes between builds (`../cache.py`): the jet's under a key of every part's faces, the simple cockpit's
  and the pilot's faces, the stencils' frames, the atlas's layout, the nozzles' flaps, the glass (its see-through
  share, colour and index: the occlusion's rays reach the cockpit through the canopy), the bakes' margin and the
  code that unwraps and bakes; the stores' under their
  own faces, the airframe's within 13 in of them and that reach, their atlas's size and their code. Both keys
  are taken before either bakes. A build whose key an entry holds takes the UVs and bakes from it and makes
  the model a cold build makes, byte for byte: a painted build of 11 min takes 51 s when nothing the bakes
  come from changed (the paint's colours, panels and stencils' lettering, the points), and a change to the
  stores alone bakes only theirs (40 s). An entry is about 50 MB; the three latest made or used of each
  atlas are kept. `--facts FILE` builds from another facts file, and `--keys FILE` writes the two keys from a
  draft and stops. `test_build.py` holds each key to what it comes from on drafts (`KeyTest`, about 10 min;
  the simple cockpit's and the pilot's take only the finishes their own faces wear, `swatched()`, so a fitting the
  simple cockpit leaves out bakes neither again)
  and the cache to the cold build (`CacheTest`, about 15 min), and the wing's flex morph at rest unweighted; the
  painting of the stores, the pilot and the simple cockpit, and the simple cockpit's fit inside the skin, it runs
  on a few boxes (`PaintedTest`, `HeldTest`).
- **`check.py`** - the facts check: measures the built model back against every `facts.json` entry, posed
  where the entry needs it, and fails outside each tolerance; entries it does not measure are listed in
  `EXEMPT` with the reason, and `test_check.py` fails on an entry that is neither. Shape checks (`shape.*`)
  cover what no number does: the LEX running into the wing with no step; every stowed part, and the
  cockpit, inside the airframe at rest (`STOWED`: a ray each way along each axis meets it; `HULL` holds the
  parts on the skin too, since the hidden faces under them are gone); the skin every check measures closed,
  each opening by its door's outer face moved back to the skin it was cut from (`plugs()`), and each closed
  door's outline meeting the skin round its opening (`FLUSH`, `rim()`); each well open under its doors,
  no two of its doors closing on each other (`stacked()`), its faces turned toward its opening, holding its stowed parts (with the skin round it and the parts standing on that skin, which close the holes the cull leaves under them), inside the airframe and
  holding no other part (`layout.wells`); the gear in its finishes and each tyre's hub its share of the radius
  (`paint.gear`, `layout.gear`), each leg pushed in from standing to its stop with no part passing through another
  and its wheel rising as far as a 3.5 m/s trap asks (`pressed()`, `TRAP`), and with the atlas the legs lit as they
  stand gear down; each left part the mirror
  image of its right twin, at rest and gear down; parts lying against each other (`SEAMS`: the inlets, the
  LEX, the wing root, the fuselage) never crossing back and forth where they show; nothing
  poking through the LEX's top, no groove or ridge across it behind the junction, its aft edge flush on what it
  has landed on and on the fuselage's shoulder flush at its middle, the wing's root end covered by
  it or by the fuselage's shoulder; nothing a mechanism moves passing through
  anything it neither carries nor rides (`SWEPT`: the gear at 41 steps of its stroke, the probe, the canopy,
  the fold, the speedbrake and the hook at 21, the hook's sideways swing held down from stop to stop, the
  only way the wire swings it, and the fold again with the flaps at full droop, the ailerons at neutral, where the
  real jet fairs and locks them before the wings fold (NATOPS 2.11) (`HELD`, `STROKES`); parts riding another mechanism's joints together are left to the
  static checks, and a door keeps its seat wherever it stands as it rests), each moving part pulled in by a
  seam first (`clearance()`, `shrunk()`, `through()`: designed contacts, `JOINED`, are judged by where they
  meet at the sweep's first pose, gear down, a door's crossings near its hinge are its hinge's, a closed door's seat is the wells'
  check's, two crossings are signed off: the main shock's upper cylinder past its pin, hidden in the bay,
  and the piston in it with the connecting link (`OVERLAPS`), and the side brace's foot's clevis from its lower lug down passing
  through the open inner door and the bay's edge mid-stroke, the spool on that bolt just into the door with it (`FOOTED`, by depth down the bolt, `afoot()`)), and a main leg's
  parts count against their own bay and duct only under the bay's roof (`overhead()`), since they stand up through it out of sight; each
  linkage's shared pin, carried by both its members' nodes at 81 steps, within 0.05 in (the side brace's foot,
  the connecting link's end, the nose drag brace's eye, the speedbrake actuator's eye on its lug, `pinned()`:
  the keys are thinned to each joint's own motion,
  `thinned()`, so linked members keyed alike cannot drift apart between keys); each inlet's duct holding nothing
  else of the jet but the stowed legs the game does not draw (`undrawn()`), rays from its axis meeting its own walls
  or its fan first and from the front (`strays()`), how far those legs stand over its floor measured apart
  (`overlap()`), dvids8025511's sight lines into it ending on its walls, never on a face across it short of the
  engine face (`head_on()`), and as much of the engine's face showing over its floor from dvids5135414's eye as in
  that photo (`glimpsed()`); the fuselage's store mounts on the skin; each fin, its rudder's lower end and its root piece standing on the skin all along the root, each
  face's foot (its lowest corners along the fin's span, either side of its mid-plane) on or in the skin
  (`shape.seated`); no crease in the skin away from its real edges (`shape.bend`: fixed lines on the skin seen from
  above, below and outboard, and over the LEX from above, each bend over 4 in either side
  counted where most of it lies within 2 in, so smooth curvature is not; the canopy is left out only on the
  lines that meet it; each view's tolerance lies between the fixed build and one with its rings spread out;
  on the fairing a step counts as a bend, not as an edge), and the canopy's aft end turning no sharper than
  a fillet where its fairing meets the spine, an inch either side;
  the belly between the nose and the inlets bending no more than its curve; the fuselage's section,
  where each inlet hands over, standing nowhere outside the inlet's last ring where it juts out past the
  section 4.5 in ahead (`shape.joint`); the nacelles' skin round the main gear's openings and the cheek station
  shading smooth as exported, its corners' normals as the GLB carries them: no triangle of no area, no corner's
  normal over 30 deg off its triangle's, no edge shaded smooth turning over 45 deg (`shape.smooth`); no wave on the same lines, a dip between humps or a hump
  between dips within 80 in standing over 0.15 in (`shape.wave`), which no crease check sees; the
  spine's crown, flank, side seam and deck where the photos put them (and the canopy's top behind its aft end within 0.3 in of the photos' height: `layout.canopy`)
  (`layout.spine`); and each
  panel line (`layout.panels`, cast onto the skin from the photos) within an inch of the skin as built,
  which the paint otherwise finds only when it is baked. On a painted build it reads the paint too, off
  the atlas the GLB carries: no texel lying under two painted faces (`paint.overlap`), each stencil on skin
  of its own island, dense enough for its lettering, and drawn whole (`layout.stencils`), and the panel
  lines darker than the skin beside them along their whole length, and so each closed door's outline against
  the door and skin beside it (each read on the face nearest it by distance, `face()`: by its nearest
  centre, a flap's end face 3 in off read a line on its top sideways), as is the LEX's root slot against the LEX
  beside it, and the left duct's walls in view no darker than the occlusion's floor, light near the lip and
  darkening with depth (`shades()`), and the fan's bullet and vanes at least half as light again as those walls. The lines marked in the photos are read apart from those cast by hand, and each
  fastener row's heads against the paint half way between them, over the panels' tones laid there, held to the
  shade the build draws at those reads: each read's texels darkened by the row's heads as the build darkens
  them and read between texels, each texel sized as the build sizes it by its longer step (`phased()`,
  `texel_of()`: a 0.28 in head on a 0.35 in texel darkens it only by its share, and a row whose pitch is near
  a whole number of texels lays all its heads at one phase across them; `layout.fasteners`). Heads and
  midpoints are read only where nothing else is drawn within 0.6 in of them (a crossing line, a line's free end,
  a ring, another row's head, a marking or stencil, or an edge of a part standing proud of the skin, whose
  contact shadow the bake draws beside it, `stepped()`), each row judged to what its own reads' scatter can tell;
  rows whose dot at random phases (`drawn()`) would come to under three of the atlas's levels (the LEX slot's
  dark paint) or that are too crowded to read are left to the median over all rows.
  Each marking is read over its box and 2 in of paint round it against its ink blurred by a texel, their
  correlation; inside its box clear of its border the same, where the drawing varies at what a texel holds
  (the walkway's outline outweighed its stripes); and its ink against the paint round it, read clear of its
  edges (`layout.markings`: a marking 3 in off its place, reversed, or its stripes falling the wrong way, fails). The
  photos' detail is held to its sheet on each side: the paint's log brightness against its own mean within 1.5 in,
  where the sheet's marks lie and as much plain skin, its correlation with the sheet, how strong it is laid, and
  no correlation with the sheet laid 2 in up (`detailed_paint()`); lines and fasteners lying there are not judged
  as drawn. The weathering is read off the atlas
  (`layout.weathering`): the panels' tones as the slope of the paint's difference between mirrored places
  over the forward fuselage's sides on the tones laid there (`laid()`: the facts' lines keyed by their place
  among them and each closed door's seam by its name, as the build keys them), the photos' marks taken out,
  and the grime and exhaust staining as the slope of the paint's step
  between mirrored points under and over the aft fuselage on the facts' own weathering there. The gear
  doors' red and dark edges are read for their depth (`shape.flush`) and colour (`paint.gear`). A draft
  carries no atlas: its paint goes unchecked, and the check says so.
- **`outline.py`** - the outline check: the model's top, side and front silhouettes at the HATP masks' scale,
  registered on the apex and centreline, with the share of their union both cover, and every place the
  outlines part by more than a threshold, worst first, in stations, waterlines and buttlines.
- **`photos.json`** - the photo match's catalogue (`../verify/photos.py`): the frame, the anchors the sources
  cite, and per photo its marks, traced edges and pose. The pose the points are measured in, and each photo of
  the jet standing, give the oleos as `"static"`: the stance the points file gives, where the sources cite the
  axles, rather than the gear's rest, which hangs as in flight. **`marking.md`** names every point and edge and
  how to mark them.
- **`checklist.json`** - every visible shape, region by region, with the photos that show it and whether the
  model matches.
- **`tips.py`** - the wing's and the stabilators' tip heights from the solved photos (`photos.py --cameras`):
  one offset per surface shared by every photo, the whole surface raised or (`--rotate`) turned about its
  root, each photo's deflections fitted beside it or (`--neutral`) held at rest, and each photo left out in
  turn. Ground photos droop the flaps and ailerons 40-45 deg; in-flight photos show the wing bent up at 1 g.
  The model rests at the ground shape (`layout.wing`).
- **`render.py`** - renders the model posed from its points file as the engine poses it (`gear=1 canopy=1`
  ...), in Workbench: the rig contract's check that every joint turns, slides or shows as its keys say.

```
python3 -I ../verify/photos.py photos.json OUT.glb OUT.json FEATURES.json --check --overlays DIR --cameras CAMERAS.json --jobs 4
python3 -I ../verify/skyline.py photos.json OUT.glb OUT.json CAMERAS.json SKY --jobs 4
blender -b --factory-startup --python-exit-code 1 -P ../verify/view.py -- OUT.glb OUT.json CAMERAS.json RENDERS
python3 -I ../verify/photos.py photos.json OUT.glb OUT.json FEATURES.json --sheets RENDERS SHEETS
python3 -I ../verify/page.py photos.json CAMERAS.json SKY SHEETS GATE.txt PAGE --kicker "F/A-18C · Air" --name "Hornet shape review"
blender -b --factory-startup --python-exit-code 1 -P render.py -- OUT.glb OUT.json DIR gear=1 canopy=1
python3 -I tips.py photos.json CAMERAS.json OUT.glb OUT.json FEATURES.json --photos ID,... [--drop ID:MARK,...] [--neutral] [--rotate]
python3 -I test_check.py
```

The facts check, the outline check, `test_check.py` and the photo gate run side by side, the sky check after
the gate whose cameras it reads: 335 s for them all on this machine, against 500 s one after another.

Before it paints, the build removes the faces no view can see (`../hidden.py`): each mesh cut into the triangles
it is drawn as, then every triangle lying inside or against another part that moves with it, judged part by part
on what each rides (a surface, a door, a store the loadout shows, a mesh with shape keys each its own). They are
the skin under the windscreen's and canopy sill's fittings and under the fins' root fairings, the fairings' caps
inside the fins, the pilot inside the seat and the like, drawn and painted for nothing. The walls inside a part's
own solid go too, where pieces were merged across them (the wings' and fins' pieces, the gear's castings):
`cells()` parts a piece whose edges carry more than two faces into the closed spaces it bounds, and a face with
one on either side is such a wall. `check.py`'s `shape.hidden` holds the build to no such triangle, and the
wings' and fins' edges to two faces each. Cut into the triangles it is drawn as, a part can carry some on the
same corners as others, back to back: where two pieces merged across a ring each close it with their own polygon
(the inner wings' roots, the fins) and in folds a cut or a boolean leaves. The glTF exporter keeps the first of
each such pair and drops the other, whichever way it faces, so `doubled()` settles them before the cull judges (a
wall between merged pieces goes whole, as does a fold; a doubled cap keeps its outer face): the cull needs a
closed skin to tell what lies inside it, and a wall gone from one side or a fold left open spoils that (the
fuselage's skin in the wings' roots; the left LEX's lens and fence and the left tip rail's strips kept buried
faces their right-hand twins had lost). `validated()` then fails the build if the exporter would still change a
mesh.

The build also unwraps every part into one atlas and bakes its ambient occlusion in Cycles at half the atlas's
size (`BAKED`, the occlusion changing slowly), a band of 1,024 rows at a time (`cockpit.py` `banded()`, so the bake holds a quarter of it),
each island's margin extended `MARGIN` texels from its edge (Blender's default margin copies the faces across
the seam, which may lie in another band; a band with its margin is more than one Cycles tile, whose buffers Cycles
writes to Blender's temporary folder, so both builds move that folder off /tmp, held in memory here, to a folder
beside OUT.glb removed when Blender exits: `cache.temporary()`, which first removes any such folder a build killed
before its exit left, judged by the process its `owner.json` names being gone), the shading the paint is laid over, its texel-to-texel noise smoothed within each island
(`soften()`). An island too narrow to hold a texel centre of its own is lent the texels beside it, each the occlusion
cast across the strip there (`lend()`, `finish.lent()`), which the smoothing keeps among their own kind and never takes
for a buried sample; so is a face that narrows to a point, over the length the bake's margin does not reach
(`finish.tapering()`), which drew the atlas's fill as a line down a white strut, and a face beside the glass the bake
sampled under the glass beside it (`shadowed()`), which drew it as a dark sliver. The skin round the thin fittings
standing off it (the LEX fences, the blade antennas, the probes: `THIN`) has their share of the occlusion taken back off, wholly within 6 in and easing to none at 18 in
(`unshade()`): the bake darkened the LEX top to 0.84 at a fence's foot, where the photos show the paint even right
up to it. Faces of more than four corners are triangulated first (a
long bent cap laid flat in one piece overlapped itself); faces the islands lay over others get islands of their
own (`unfolded()`), and once packed the atlas is searched again at its own size, what it finds laid into a strip
along its right side the packing leaves free (`STRIP`), never packed again. Each texel's surface normal picks the
upper grey or, facing down, the lower (`layout.paint`, FED-STD-595's 36320 and 36375), and ahead of the
radome's tip cap joint the cap's greige (`layout.paint.cap`, its joint one of `layout.panels` rings). It is written as two
sheets beside OUT.glb: `paint.jpg`, the colour (`ATLAS`, 8192 a side, painted `BAND` rows at a time), and
`paint_surface.jpg` at `BAKED`, the occlusion in its red, the roughness in its green and the metalness in its blue
(`layout.paint.surface`), which the engine reads from one image (`game/model.ts` `surfaced()`). A texel of the colour
is about 0.11 in on the skin: the skin under each stencil gets its own island `STENCIL_DENSITY` times as dense
(`stencil_islands()`), the tailpipes' walls, which draw the burner's sheet, islands `PIPE_DENSITY` as dense
(`coarsened()`), and the panel
lines, 0.4 in wide, shade each texel by the share of it they cover. A door's seam runs along an island's edge
on both sides, where the edge texel's centre lies anywhere up to a texel in: by area the deep ones went bare and
the seam broke into dots, so every texel within a texel of a seam takes at least a line's share of it
(`covering()`); a texel of the bake's margin takes the size of the texel whose place it repeats
(`texel_size()`), so the seam shades it too; and each door's islands are scaled until their texels are no
longer across than along (`sharpened()`: smart_project foreshortened a forward nose door's to 1.0 in across its
centreline edge, too coarse to draw the seam there). The
slot along each LEX's root (`layout.lex` slot), an opening, is painted the same way as a dark band 3 in wide
until the paint is traced. The landing gear takes finishes of its own, materials sharing the atlas
(`layout.paint.gear`, `ATLASED`): white for the legs, braces, the nose hubs, the bays and the doors' inner faces
(`cut(inside=)`), rubber for the tyres, chrome for the polished pistons and the planing link's rod, and the main
hubs' grey (`tyre()` closes each wheel with a hub `layout.gear.tyres` sizes); a bake of each texel's material
picks its colour, shaded, with no panel lines or stencils. The lamps' lenses stay out of the atlas, each in a
plain finish named for its light (`port`, `starboard`, `strobe`, `tail`) and coloured as its glass reads unlit in
the photos, white-balanced against the paint beside it (`layout.lights.lenses`; #262); each is laid flush on its
face by `flush()` with the outline the photos show (`taper()`, `pill()`, `disc()`), and the engine lights each in
its own light's colour. The glass stays out of the atlas too (`GLASS`, `REFLECTION`): the canopy's `glass` and the
windscreen's `windscreen`, each its face-on transmission as its base colour (its measured colour at the share a pane
of the plastic's refractive index passes face on, `INDEX`, written as the IOR beside glTF's transmission), alpha its mean share stopped, and the
windscreen's reflection colour as its specular colour (`layout.glass`). The engine draws each pane in two passes
(`game/model.ts`): `pane()` lets through less as the line of sight meets the pane at a shallower angle, by Fresnel's
equations for that index, and `glaze()` adds the reflection. What is seen only open (the gear, its doors and bays,
the speedbrake, the probe and their wells, `exposed()`) takes its occlusion from a second bake with the gear down,
the speedbrake up and the probe out (`OPENED`, `posed()`): baked stowed behind closed doors it sat at the
occlusion's floor, sRGB 32, 37, 42 whatever its colour. That bake reaches 24 in (`OPEN_REACH`), so the legs are
shaded by their own castings and what stands near them, not by the whole airframe over them, which with no
ground under the jet left them grey where the photos show them white. The rest is shaded at rest, so nothing
hanging open shadows the belly it stows against; so are a door's outer face and its edges, which closed stand in
a gap of no width against the hole's rim and show only through the crack the two rims leave at a glancing view
(shaded open, unshaded, they lit there as a dashed light line round each door). Only its inside, turned against
the skin, takes the open pose's.

Over the grey and its shading the paint lays (`paint()`, each a factor on the colour):
- **the panel lines** (`panels()`): those cast by hand (`layout.panels` lines and mirrored), those marked by hand
  in the solved photos and cast onto the skin with their mirror images (`cast`, `../verify/lines.py`,
  `../verify/README.md` 5c) and the seam round every closed door; all but the seams fade out where the photos' own
  detail lies, as the fasteners do. A line shows whole again wherever a marking kept the photo from being read, so
  one the photos show fainter than a joint takes a `strength` (`check.dashes()` fails one that stands out there, as a
  dash or for as long as the marking runs), and one off its photo shows there as a stray mark;
- **the fasteners** (`fasteners()`): each row's heads at its pitch along it (`layout.fasteners`), a disc of the
  measured diameter and shade, each laid on the painted skin seen from outside (`outermost()`: along the
  canopy's sill the nearest surface was the fuselage 0.6 in under the canopy's frame, and the heads drawn there
  never showed); the rows on the always-fitted wingtip rails go into the stores' atlas (`paint_stores()`);
- **the stencils** (`stencils()`, `layout.stencils`) and **the markings** (`markings()`, `layout.markings`): the
  reference jet's own, BuNo 164718, MA 04 of VMFA-112: the national insignia, MARINES, VMFA-112, 04, F/A-18C and the
  BuNo, the fins' MA, their blue band and white stars, the intake chevrons, the walkway on its left LEX, and BEWARE OF
  BLAST and the arresting hook T on its left side alone, each laid flat on the skin at its place and cast from its
  face, in the ink the photos measure. The insignia and the plain words are drawn from MIL-STD-2161C's figures at the
  sizes the photos measure (`finish.py`). What was painted by hand or worn is traced off each side's photo, letter by
  letter (`kind` traced: outlines in FS and WL, a hole by an outline inside another, and words cut out of them,
  `finish.traced()`): the fins' MA, the nose's 04, VMFA-112 and the chevrons with their warnings. The stencils tint
  the paint under them, so its wear shows through. The names painted on it are people's and are left out;
- **the photos' own detail** (`grained()`, `layout.paint.grain`, `grain.png`): every panel line, fastener, chip and scuff
  dvids9820808 (right) and dvids9820782 (left) show within `skin`'s outlines, where a pixel of them is a tenth of an
  inch. `grain.py JET.glb JET.json CAMERAS.json PHOTOS OUT.png INNER.png` casts each eighth of an inch of the built skin into
  the photo through its solved camera and keeps what stands out of the light within `wide` inches: a mark above the
  photo's noise whole, the rest blurred and faint. What the build draws itself (the markings, the stencils, the doors' seams) and
  what `without` names (fittings, names painted on the jet) hold nothing. It comes in over
  `edge` inches from the edge of the skin read (`finish.depths()`), so no piece of skin ends on a line. A side no photo read takes the other's; the
  top, the belly and the wings hold the traced lines alone. INNER.png (`inner.png`, `inner`) is the same for the fins'
  inner faces, read off the right one from port and laid on both, over a map of how far out that face stands, so nothing
  else facing inboard there takes it, and under them the left one's own (`left`), laid on it where a photo reads it;
- **the wear** (`worn()`, `layout.paint.wear`, `wear.png`): the reference jet's own streaks, stains and touched-up
  patches. `wear.py LAID GRAIN.png OUT.png` reads them off its photos laid on the skin (`../verify/rectify.py`, charts named
  right and left): each quarter inch, off the photo that sees it best, against the paint within a foot of it that leans as it does, inside the outlines
  `skin` alone, so that no shadow, edge or light strip passes for wear, and without what the build draws itself or what
  `without` names (fittings, names painted on the jet). It prints how alike each two photos read. A side no photo saw
  takes the other's; the top, the belly and the wings, which no photo reads, take the faint streaks
  and slow drift such skin shows (`finish.streaked()`, its `fill`). Where grain.png knows the
  skin it keeps only what is broader than that sheet's marks. After moving a marking, a stencil or a panel line, run
  grain.py again and then wear.py;
- **the weathering** (`weathering()`, `layout.weathering`): the dirt lodged along each panel line and seam
  (`finish.grimed()`, `seams`) and the panels' tones, the paint stepping across each
  line and door seam by as much as two panels' tones differ and easing away within `reach` (`finish.tones()`;
  lines that seldom close a panel let one panel hold nine tenths of the skin). Each
  line's step is drawn by its key, the line's place among those `layout.panels` gives and each door's seam its
  door's name (`given_lines()`, `finish.named()`), through a mixing hash: a multiplicative one drew a line and
  its mirror image, a fixed count of keys apart, nearly the same step. Each joined line's segments are turned
  to run one way along it, a door's outline anticlockwise seen from outside (`finish.oriented()`): its
  edges came each its own way round, and the door's tone flipped from one edge to the next. A line whose turn
  its first segment decides (a free end, or doors' outlines meeting three at a corner) is walked from its
  segments laid out by their ends, so the build and check.py turn it alike whatever order its edges came in.
  Then a
  fine mottle, grime in streaks under the aft fuselage and the exhaust's staining towards the nozzles, each a
  fraction of what the reference photos show.

The inner forward main gear doors are as deep as the photos see their edges, and those edges dark, as 164718's
are (`layout.gear` doors inner forward edge, `cut(edge=)`); its outer doors' lower edges are red.

### Wing flex

The wing bends up with the lift (facts `layout.flex`; plan, Wing flex). `build.py` (`Bend`) bends it as a
cantilever from the LEX-wing junction to tm212871's level-flight rise, 2.1 in at the tip at 1 g. Each hinged
surface and the fold rides a bend joint, `flex_<part>`, that turns and slides it with the wing at its hinge line's
middle (the fold's at its leading end, on the fold line's axis, under the fold's hinge on the upper skin's
peak). Each wing mesh carries the rest as the shape key
`flex`. The drive `load` is the lift's load factor, 0 parked and 1 in level flight. A photo in flight poses
`"load": 1`, and `render.py ... load=7.5` shows the limit. `check.py` holds:
- the tip's rise, and the shape against tm210726's ground test;
- the root still;
- each joint's turn and rise against the mesh;
- the seams at 1 and 7.5 g.

The game flies this model (claude/plans/air-fa18c.md, step 4). After a painted build that passes its checks,
pack it (Packed for the game, below) and copy the packed model and its points file in together,
`cp GAME.glb ../../web/src/assets/fa18c.glb` and `cp OUT.json ../../web/src/assets/fa18c.json`, then `/build air`: the
engine reads its joints and points from the JSON, so the two must come from one build. The engine hangs the model at its own origin, the true frame's, and
the flight model's gear contacts, hook, gun, cockpit, belly skids and crash probes are the points file's
(`world/games/air/aircraft/fa18c/points_test.go` fails when a new points file moves one): a build that moves any
of them is copied into `fa18c.go` in the same change.

The model carries its own stores (claude/plans/air-fa18c.md #9; `stores()` in `build.py`): the SUU-63 and SUU-62
pylons (the wing ones' plan, a blunt wedge ahead of an upright seam and a tail tapering to a blunt edge, is
`pylon_half()`, `layout.stores.pylon.plan`), the LAU-115C/As with a LAU-7 and a LAU-127 on each side, the LAU-116s (a hook on each hanger of its round,
`hooks()`, the forward one where the photos put it, ahead of the round's forward hanger; the block each shows on the
nacelle's side ahead of the cheek box, with the fairing over it and the ramp ahead of it, is the airframe's, as the clean
jets' photos show it: the ramp, block, fairing and box are one loft from the ramp's front to the box's aft edge
(`cheeks()`), each section (`cheek_ring()`) from the nacelle's skin out along the bottom, round its corner, up the
outboard face on its leaning plane (`cheek_face()`, measured at the slot), over the box's top corner and the ledge the
fairing stands set in from, and on one cubic over into the skin, meeting it turned into it along the fairing's line,
eased flat onto the box's top where the fairing falls to it; over the block the face rises from the box's top's height
straight on to the line; ahead of the front edge the ramp's sections are the front edge's, scaled to the ramp's line
and drawn in to the skin, a crease along the front edge; behind the box's top drop its aft face sweeps from the skin
back out to the aft edge, concave, the face rounding into it; the rest of the launcher lies inside the nacelle and is
not built; the slot sinks into the face square to it (`recessed()`), and the louvre behind it is an opening cut the
same way with its ten vanes across it (`louvred()`)), the
330-gallon tanks, the wing pylons' BRU-32s (`ejector()`, `layout.stores.ejector`: what shows below the pylon, its body's
lower part, hooks, sway brace arms and ejector feet, the rack's middle under the wing tank's middle, the arms' tops on
the pylon's bottom; its four pads, `brace_8a` to `brace_8d`, each slide down their screws on the drive `braces.8` to
meet a store of the diameter it names, keyed at each inch by `pressed()`; the centreline's SUU-62 holds the same rack
deeper in, so that only the lowered arms, the feet and the pads show, `layout.stores.centreline` `rack`, under a bomb or a
pod, its tank hanging on two fixed pads of its own) and the wingtip
LAU-7s, each a node named for its station (`pylon_2`, `rail_8a`, `launcher_8b`, `tank_7`, `ejector_3`). Each but the
wingtip rails and the pads is a `show` joint on the drive `stores`, hidden at rest; a photo's pose shows the ones it
carries (`"joints": {"tank_7": 1}`), and the engine those its loadout carries (`web/src/game/hang.ts`). The points file's `stores` lists
them, each hardpoint's `rounds` where its missiles hang and `centres` where its pylon, rack, rails and tank balance (the server's flight model weighs them there), and `sheds` what a wing torn off in a fight takes with it
(the panel outboard of the fold, and all that hangs on it: `web/src/game/torn.test.ts`). Their places are the photos' (`facts.json`
`layout.stores`), their sizes the sources' (`stores`). The missiles are built apart (`../missiles`). The wingtip
rails carry the launcher adapter's two housings, one above the rail and one below, each with a formation strip
flush on its outboard face where the photos put it (`layout.strips` `tip` and `undertip`, `formation_tip_left`,
`formation_undertip_right`), parallel to the rail at the gaps the photos show to its edges (`gap`, checked); the
housings' sizes are by eye.

The stores carry an atlas of their own (`layout.stores.paint`, `paint_stores()` in `build.py`, painted by
`finish.py`, a JPEG): unwrapped apart from the airframe's, its ambient occlusion baked in layers, each part with
only the parts it is always shown with (the pylons alone, a rack or a tank under its pylon, a rail or a LAU-127
beside its rack), so no part carries the shadow of one the loadout can leave off; then the airframe's lower grey
under that shading, the missiles' calibrated wear, and the 330-gallon tanks' filler cap as the
photos show them. Each pylon wears what a photo shows on a real one's side (164718's own for the wings', dvids9820808; its kind's `sheet`: `pylon.png`,
`centreline.png`, the paint's share of the clean paint's light, `finish.sheeted()`): its joints, screws, sway brace
bolts, stains and worn primer. A 330-gallon tank wears the photos of 164718's two (`tank.png`, `finish.unrolled()`: its
skin unrolled, inches aft of its nose across, degrees round from its belly down), the right one's marks on its right and the
left one's on its left; each wing tank's nose is its own off its own photo (`tank.nose`: `tank_3.png`, `tank_7.png`, where its black, its cap's
bare stuff and the grey lie). A wingtip rail's outboard face wears
dvids9820808 laid flat on it (`rail.png`, `finish.faced()`), with the blocks along it built (`layout.stores.rails` tip
fittings). The occlusion is baked at half the atlas's size. `check.py` reads it back through the station 7 tank's UVs (`paint.stores`). Every store part touches what it
hangs from and every round its rail (`shape.attached`: a pylon on the wing, a rack or a tank on its pylon, a side rail
on its rack, each round hung from its seat as the engine hangs it, by the shipped missiles), within 0.1 in. Nothing a
store shows stands outside the cheek box's outboard face (rays in from outboard along it, `layout.nacelle`), and each
LAU-116's block, read with no stores shown, meets the photos' marks within their spread (the crest's buttline too), the
fairing's and the ramp's lines the photos', the fairing set in over the box and its face and bottom running on into the
box's at their joint (`layout.stores`); and the box's face on its leaning plane, its slot's outline and depth square to
it, and its aft face leaving the skin where the photos put it, halfway along its run its share of the way out
(`layout.nacelle`).

## Packed for the game

`web/src/assets/fa18c.glb` is a build packed so that it draws in fewer calls and takes less to download and to hold on
the graphics card. Nothing it shows changes, and no triangle goes. The checks, the renders and the distant stages read
the build itself, OUT.glb: keep it.

```
blender -b --factory-startup --python-exit-code 1 -P faces.py -- OUT.glb OUT.json FACES.json    # through heavy.py
python3 -I pack.py OUT.glb OUT.json FACES.json GAME.glb
cp GAME.glb ../../web/src/assets/fa18c.glb; cp OUT.json ../../web/src/assets/fa18c.json
```

- **`faces.py`** - finds the faces whose backs can be seen, by rays from behind each (`../ford/sides.py`'s), at rest and
  with every mechanism driven (`POSES`), with and without what first person hides, each store part alone, and by lines
  from the pilot's eye and the canopy's mirrors (`EYES`), which lie inside the jet; and the faces lying too little
  behind others facing the same way for the depth buffer to part, from outside (`../ford/depth.py`'s camera) or from the
  seat (`SEATED`), which tear and are for `build.py` to mend. `--no-stacks` leaves the second, longer search out.
- **`pack.py`** - draws the parts that never move together, a call a paint, as one node, `airframe` (the gear's wells as
  another, `wells`, which the engine leaves out with the stowed gear while the doors are shut: `web/src/game/joints.ts`
  `bays`); draws a part fixed to a moving one with it; takes the paints alike but for their names as one, but for those
  the engine finds by name (`NAMED`); and draws a paint on its front alone but on the parts whose backs `faces.py` saw. A
  part that flexes, is seen through or is found by name (`KEEP`) stays whole, as does every joint. The images go to KTX2
  through `../texswap.py`, UASTC where they carry lettering or data (`IMAGES`), and the geometry is meshopt-compressed by
  gltfpack, unquantised. It then decodes the packed file as the game does (`../ford/unpack.mjs`) and compares it with
  the build, triangle by triangle under the joint that carries each, at rest and flexed; any difference is printed and
  fails the run.
- `test_pack.py` and `test_faces.py` hold both to small models written there.

A new name the engine looks up on the model goes in `KEEP` or `NAMED`, and a new drive in `POSES`
(`test_faces.py` fails on a drive no pose sets).

## Distant stages

Builds `web/src/assets/fa18c-far.glb` and `web/src/assets/rounds-far.glb`, what the engine draws another jet and a
flying round with once they are small on screen (engine.ts, distance stages): a merged **medium** stage, a **far**
silhouette, then a dot; a round has its distant stage and then only its trail. Each stage stands in below the size
(reference pixels long, 1/1080 of the view's height) its model's data file names (`fa18c.json`'s `stages.medium` and
`stages.far`, each missile's `stages.far`), as `claude/scripts/air/stagemeasure.py` measured it
in the game (2027-01-01: the medium stage from 7.4 px, 2.1 km away in the HUD view, the far one from 3.4 px, 4.7 km; 2026-12-29: the AIM-9M's from 7.0,
the AIM-9X's from 6.6 and the AIM-120C's from 5.6). A stage cut from an older paint stands in unseen only at half
that size or less, so build the stages again after a repaint as after a change of shape. The medium stage is drawn
over a narrow band if any, and on the drones, which have no full model on. Both wear the paint's own gloss (engine.ts, the row's `shine`: the means of
its surface map), and each corner tells the share of the sky it sees, in its colour's fourth value, by which the engine
dims the sky's light on it (`ship_occlude`). Measure again after building either a model or a
stage, and build the game after.
Both are cut from our own models in their own frames, so the engine hangs them where it hangs the models. Cut them on
the laptop: Blender's collapse comes out a little different on another machine, and on test42 the gear-down part's share
of the sky came to 0.796 against its skin's 0.714, just over what `farcheck.py` allows, where the laptop's 0.774 passes.

```
python3 -I stages.py OUT.glb OUT.json PARTS.glb POSE.json                      # the jet's coloured parts, posed
python3 -I stages.py rounds ROUNDS.glb BUILT/aim{9m,9x,120c}.glb          # the missiles' own builds, before their pictures were packed (../missiles/README.md)
blender -b --factory-startup --python-exit-code 1 -P decimate.py -- PARTS.glb FAR.glb      # through heavy.py
blender -b --factory-startup --python-exit-code 1 -P decimate.py -- ROUNDS.glb ROUNDSFAR.glb
python3 -I farcheck.py -v FAR.glb POSE.json --rounds ROUNDSFAR.glb BUILT/aim{9m,9x,120c}.glb
cp FAR.glb far-unpacked.glb; cp ROUNDSFAR.glb rounds-unpacked.glb             # gltfpack runs sandboxed, seeing only this repository
~/bin/bwrap-build ../gltfpack-native -i far-unpacked.glb -o ../../web/src/assets/packing.glb -cc -kn
mv ../../web/src/assets/packing.glb ../../web/src/assets/fa18c-far.glb       # never written in place: other copies of the repository may link to the file
~/bin/bwrap-build ../gltfpack-native -i rounds-unpacked.glb -o ../../web/src/assets/packing.glb -cc -kn
mv ../../web/src/assets/packing.glb ../../web/src/assets/rounds-far.glb
rm far-unpacked.glb rounds-unpacked.glb
```

- **`stages.py`** - poses our model gear up and gear down through its points file, every store part shown but not
  what stands inside the engines (`WORKS`), nor, gear up, what the shut doors hide (`STOWED`), and
  colours every corner from its material's own image, a metal's dimmed to its glint (`GLINT`), and the share of the
  sky its surface map says it sees after the colour; the canopy is a dark tint of its own (`CANOPY`), set so that it
  is as bright as the full model's seen from above. The other aircraft's `far.py` that run this file pass neither the
  surface maps nor a tint, and get three values and `TINT`. It splits the airframe, what moves with the gear, the
  nozzles' glow, and each store part (named as its "show" joint: `pylon_2`, `tank_5` ...), and drops the faces
  a voxel flood from outside never reaches; a store part is flooded with the airframe round it alone, since
  another part beside it is not always hung. It also writes the solids the flood leaves, as closed surfaces on
  its 8 cm grid: `hull` (the airframe alone, its wells open for the gear's parts) and `outline` (the airframe
  with the gear up). `rounds` writes each missile whole at rest, one part per file.
- **`decimate.py`** - collapses each part to its budget. The airframe and the far silhouette are shaped from
  `hull` and `outline`, remeshed (8 and 20 cm grids), each vertex projected along its normal onto the skin,
  collapsed, and painted from the skin's own colours by rays from outside. Collapsed as they are, the
  airframe's hundreds of separate panels break into shards; remeshed as they are, the open skin thickens into
  two walls a grid apart, which the collapse pushes through each other, holes from outside (both seen
  2026-12-09). Snapped to the nearest point instead of along the normal, a thin slab's edge gathers onto one
  line in faces of no area. Every other part is collapsed as it is and then painted from the faces it had, each read all
  over (`stages.py` `spread()`), or the dark joint lines at its edges, where its corners stand, spread over all of it. The jet's own parts collapse symmetrically about the centreline. Loose pieces
  under a hundredth of the file's size are dropped, never a part's largest. A part left over its budget fails
  the run.
- **`farcheck.py`** - every stage and every store part present and within budget, nearly every vertex on the
  posed jet (a store part on its own part), the airframe and far stages spanning the bare jet with equal areas
  either side of the centreline, every part's mean colour, and the share of the sky it sees where it tells one, that of the skin it was cut from
  (`pose.json`'s `colours`) and the far stage's paint the airframe's; and each round on its model and in its colours: a stage that fails on its colour alone
  is older than the paint.
  `-v` writes `views.png` (side, top and front of each stage beside the full jet): look at it, and at the
  stages in the model viewer (`fa18c-far.glb`, with the Stores button; `rounds-far.glb`), before calling a
  build done, and beside the full model at the sizes the engine switches them, where a stage must not change the
  jet's look as it switches in. `test_stages.py` holds its checks, `stages.py`'s
  part ownership and its hull.
- **gltfpack** - compresses and quantises the stages (`-cc`) and keeps their node names (`-kn`), which the
  engine finds them by. `farcheck.py` reads the unpacked file.

The engine shows the store parts the loadout shows and lays each hung round's distant stage where the full
model lays it (`stages_loadout`), so a distant jet carries its pylons, racks, tanks and rounds; the nozzles'
glow is the burner part's; the formation strips' night glow is not carried into the stages.

## The detailed cockpit

Builds `fa18c-cockpit.glb` and its points file (`air-fa18c.md`, decision 6, the Contract's Joints and step 6), in
the exterior's frame and origin. Every control is a bone of one armature, its head on the control's hinge and its
rest unrotated, so the engine poses it from its joint's schedule as it poses the exterior's nodes; the cockpit is
drawn as one skinned mesh a material (`panels`, `lenses`), each vertex following one bone wholly. The points file
adds a `cockpit` table: each control's grip (centre and radius in its joint's frame, or in the frame of the joint
`on` names: an outer knob's grip lies on its ring beside the knob or button standing in its middle, on the eye's side
or, for a knob down in a well, the far one, and rides the knob's mount so the knob's turn does not carry it behind that
part) and ring size (`small`, `medium`, `large`, the grips' radii grouped where the rings sit closest round their
grips, cut only in gaps of 5% or more between neighbouring radii; with one such gap `medium` and `large`, with none
`large` alone, `Cockpit.sizes()`, `SizesTest`); `around`,
every joint of the parts a hand reaches round (`layout.around`: the stick, the throttles, the seat), which never hide a
control from the pointer; and the legends the engine draws as vector text (wording, place, height, lighting group, the
joint they ride). A part wholly within a dial's flange stands on the flange's face, the instrument's case.
`test_cockpit.py` `SightTest` holds that the eye sees every control's grip from somewhere in the seat's travel, but
those it names with why, and, from where a flight starts, at least a third of every light the game lights, lamps and lit
words both, but two words the stick's grip stands before. Each joint says how a hand works it:
`positions` (its detents), `smooth` (a knob over 0 to 1) or `momentary`. A `show` joint (a stowed part, a flag such as the
FIRE lights' barber poles) is hidden by collapsing its bone to its head (`joints.ts` `pose`): the skinned mesh draws a
bone's vertices whatever the bone's own visibility says.

```
blender -b --factory-startup --python-exit-code 1 -P cockpit.py -- OUT.glb OUT.json [--draft] [--cache DIR] [--keys FILE] [--layout FILE] [--prototype [--copies N] [--parts]]   # through heavy.py: 4 GB painted
python3 -m unittest test_cockpit                                                                             # runs Blender
```

It builds the cockpit from `layout.panel` (#305):
- `modules`: each panel a flat face on its four triangulated corners, as a plate (cut to an `outline` where a
  corner is chamfered), a bezel round a window (`bezel`: its top corners chamfered or its whole `outline`; hung in a
  `bracket`, a plate standing proud round it with a dark floor in the seam between), or separate panels with their fasteners, a plate sunk with `wells`
  (a round one opening it down to a floor `depth` in, a deeper one walled below it, a part standing on the floor;
  an oblong one, its `size` with its ends rounded, to a floor no deeper than the plate; either with `screws` heads
  on its floor); its controls (keys,
  buttons, knobs, toggles, rockers, dials, lenses, blocks) placed on it, unnamed ones fixed; its legends printed on
  the face or on a control's cap, and its `rules` (the painted lines between groups, a switch's leaders, a dial's
  ticks) drawn with them in the stroke of capitals of a height. A toggle may sit in a `bezel`, its first position up (or, thrown across, left), its
  collar round a seal dark or coloured (`bushing`), over a hexagon `nut` where given, its `bat` one of `BATS` (a plain
  baton, a lock's ball or cone, a cap, a tab, a paddle); a `fence` is two plates standing either side of a switch; a
  button's `cup` a striped tube it stands at the bottom of; a `rocker` is an oblong cap rocking about its middle on a shaft under the face, a
  diamond painted along its top, its first position pressing in the end it runs toward; a block or
  a `guard` (a switch's cover, hinged on a barrel along its top or bottom edge, lifting toward the pilot) may carry
  black warning `stripes`. A `lever` stands from its pivot with a wheel, ball or T grip and swings toward the face's
  down, its `blade` a flat lettered bar in place of its shaft; a `pull` handle (a T, a flat bar or a D-ring) slides straight out; a `vent` is an eyeball outlet; a `lamp` is a warning
  light's lens (a `dome` a round one in a collar, its record `round`), recorded with its colour (`cockpit.lamps`) for the engine to light, and a key carrying a `lamp` is a
  push light whose own top is the lens. Compound controls ride one another: a knob's `slide` pulls or pushes it
  (momentary or held), its `centre` is a button in its cap, its `inner` a second knob on its shaft, its `crank` a
  handle shown only when fitted and its `paddle` a grip turning with it; a guard's `bars` make it an open frame and `cover` a hollow cap; a
  pull's `twist` turns it about its stem; a lever's `twist`, `pull` and `button` ride it in turn and `momentary`
  springs it back; a `louver`'s slats turn together; a `slider` runs along its slot; a block's `show` hides or shows
  it (a stowed handle); a strip's `swing` makes it a lever lying on the face. Every joint takes the name the rig
  contract gives it (`claude/plans/air-cockpit-inventory.md`, Joints);
- `registration`: the cockpit photos' solve against the jet's frame, a turn nose up by `pitch` about `pivot`
  (`Frame`). The modules, faces, HUD, stick, compass, throttles and the glareshield's lips are given in the solve
  and turned by it; what the exterior places and what is laid between both (the surfaces, the seat, the pedals,
  `layout.details`, the aft consoles, and each module marked `frame` `jet`) is in the jet's frame already. The
  solve was held to the jet only by the HUD frame's tops and the arch, both by the HUD, which left a turn about
  them free; the horizon from the seat, the headbox's top, the rail top's outer edge and the lower cameras fitted
  to the exterior's sill set it;
- `units`: a module's parts shared by several (the two DDIs);
- `faces`: the flat panel round the modules, open where a module stands in it;
- `surfaces`: the shell (sills, walls, the knee well, the floor), each ruled between two lines and closed by a back
  sheet 0.1 in (2.5 mm) behind, cut along the front's own diagonals so that a twist never brings it through; and behind the
  seat the bulkhead across the tub's aft end, the deck over the fuselage under the canopy and the partition
  closing it at the canopy's aft end, its top leaning aft to the fixed skin's edge clear of the canopy's slide. A surface given as `rows` is ruled between each row and the next: the left
  wall bends out below WL 133.7 and again at WL 130, along the lining, down to the console's edge, and that facet
  carries the plates outboard of the comm panel, which would stand outside the skin on the console's own top;
- `equipment`: plain blocks standing on that deck;
- `actuator`: the canopy's actuator behind the seat (`actuator()`), a rod on its bracket and a tube sliding out along
  it to its eye in the canopy's lugs, on joints of its own (`actuator_swing`, `actuator_slide`) keyed from the
  canopy's motion, so the eye stays in the lugs from shut to open;
- `compass`: the standby compass, a flange and bowl turned and tilted as its facts say, the bowl's back rounded
  over (`dome`), a plate over its top running on over the bowl (or `length` forward of the face), its card a
  flown drum (`compass_card`) turning about the jet's vertical to the heading the engine reads off it
  (`gauges.compass`);
- `seat`: the ejection seat's thigh pads round their notch, bucket, side plates, back pad and headbox (its
  headrest a cushion, its front edges rounded all round, and a canopy breaker rising at each top front corner) standing
  on the main beams and catapult over the mechanisms' block (`structure()`, fixed, behind the back pad and clear of
  its frame through the bucket's travel), and its handles on joints: the ejection handle's loop, its bands winding up it, pulled up, the emergency oxygen ring and its reset, SAFE/ARMED
  and its locking lever, the manual override and its thumb button, the harness handle lifted then moved, the bucket
  switch and the snubber tabs; all but the headbox ride the bucket's flown slide (`seat_bucket`), the back pad its
  handle's three detents;
- `pedals`: the rudder pedals sliding fore and aft with the flown rudder (`cockpit.rudder`) on the reach
  adjustment's slide, each plate tipping forward for its toe brake;
- `canopy`: the mirrors (each its own size, its glass's corners rounded to `corners` and its outline written to the
  points file for the engine's live glass, a side one turned in its own plane to lie along the arch, on `links` to the
  bow frame, each with its own mount, and a `blocks` block from its back to its mount), the chart light (swivelling and tilting), the LOCK and SHOOT lights' box and the two
  hand-holds (`handhold()`: a loop of bar standing aft along the glass between two eyelet lugs, each on a boss that
  runs forward into the frame's wall, bolted on the right side), all in the bow's own `finish`, on joints copying the canopy's own slide and swing
  (layout.motion canopy, `cockpit.canopy`), carried out of sight when it is jettisoned (`cockpit.canopy_gone`); and
  its bow frame (`frame`, `bow()`), along the arch's bow inside the exterior's painted band, whose skin stands
  `skin` in outside the bow and runs to the band's aft `edge`: a forward wall `gap` in aft of the arch's face with
  a light seal on its face, each `depth` in deep from the skin, the seal's outer edge `sunk` under it, so that the
  joint outside is the dark line the photos show; at each foot a deeper web with `holes` lightening
  holes; a lip along the edge; a cable bundle on P-clamps from one foot over the crown, with leads to the fittings
  it feeds; the feet standing on the sill at WL `foot`. check.py (`mounted()`) holds every fitting's foot to the exterior band's
  metal, none nearer the glass. The band between wall and lip is the exterior's own skin;
  and its side frames (`sides`, `sides()`), from the bow frame's feet to the aft frame along each sill: a closed
  box whose outer wall stands inside the exterior canopy's skin, cast from it at each station, its web `depth` in
  inboard pierced by lightening holes over a riveted doubler, on a seal along the rail top, carrying what the
  photos show on it (the video camera, the electronics box and its lamps, the jettison rocket motor, the cable
  bundle in its grommets); and its aft end inside (`shelf`, `shelf()`): the bulkhead, shelf and floor with their seal
  and cable, the lining under the glass's end, and the actuator's gearbox, motor and lugs. `SightTest` holds that no piece riding the canopy crosses the fixed cockpit with it shut;
- `arch`: the windscreen's arch inside its aft edge (`bow`, foot to foot): a face hanging from the bow square to it
  in the plane the bow leans in, `depth` in on the legs and `crown` face depth at the crown (between the two over
  `crown` face blend), an inner face running forward from the face's inner edge, on the legs to the glass line
  (`glass`, the windscreen a little forward of the bow) and at the crown `crown` run forward of the bow (between the
  two over `crown` blend), its forward corner as deep under the glass as the face on the legs and `crown` depth
  under it at the crown, and closing up to the glass there, with a row of domed bolt heads `along` its run facing into the cockpit, both
  legs carried down to WL `foot`; on the face a black `band` along the whole bow and, over the crown, the pale `bead`
  of sealant along its inner edge; the canopy's bow frame lies on its face while the canopy is shut;
- `glareshield` (its top stopping on the windscreen's base at FS `end` each side, so the corner by the arch's
  foot stays open), `hud` (its posts, each through its `legs` in the solve or, with `frame` `jet`, the jet's own frame,
  its glass, and its video `camera` lying across on its clamp, the camera's
  corners and rims written to the points file (`cockpit.camera`): the engine cuts their outline on the screen out of
  the glass's clip, hiding the symbology behind the camera and not beside it, and the window (`cockpit.window`)
  looks past it), `stick` (pitch and roll joints about a pivot below its grip, flown from the hands) and `throttles`, each
  grip's body one `casting`: solids (`casting.py`: limbs through sections, plates cut to an outline, rods, bowls, swells) joined
  by distance with a blend where they meet, some cutting, meshed and thinned to `faces`, in a frame of the grip's own.
  Its `switches` (a throttle's `parts`) stand where a line leaves the casting, or at a `place`, and its `fittings` round and under it, each made
  of `shapes` (`shaped()`: profiles turned about an axis, outlines carried from one height to another, ribs, teeth, screws, lettering, a
  casting), `still` ones staying on the grip as the switch moves. A grip's `lever` makes it the joint `throttle_<name>`, swung through its
  `slot` about a pivot below where it crosses at `rest` (a stop's drive value), the grip square on it; each
  stop lies level with its legend along the slot (`swing` solves its turn from where the lever crosses the
  face), and the lever's `bar` rises through the slot, runs under the grip to its bracket and up into it. A module's parts include
  `strip` (a raised bar with screw heads, a quadrant's legend strip), `brush` (a slot's brushes), `boss` (a round
  fitting in `steps`, each a disc or a ring), `plaque` (a raised plate of any outline) and `tab` (an upright slotted
  plate, a strap's anchor), and a module legend can stand `out` on such a part. A grip's named part is a switch on a joint riding its lever
  (`press`, `rock`, `slide` or `wheel`; `hat`, two rocking joints springing back to the middle; `slew`, two smooth turns and
  a press; `squeeze`, a trigger or paddle swung into the grip about its top edge; `lift`, a finger lift swung out
  of it). A throttle is `flown`: no grip
  ring, its drive set each frame from the engine's lever travel (`fly` in `game/cockpit.ts`).

No pilot sits in it: his body, seen from the seat, hid the consoles' controls beside him (the user, 2026-12-18). The
exterior's figure (`pilot.py`, `layout.pilot`) is the exterior's alone.

The panels wear atlases of their own (`paint()`, `layout.panel` paint; `--draft` keeps the flat swatches and skips
the bakes), one a region (`regions`: the instrument panel forward of the consoles, each console with its wall and sill,
and the rest in the panels' own `cockpit`, the seat, the stick and the floor between the consoles, `rest` a side
where each region's is its own `atlas`): each piece goes whole to the first region its middle lies in
(`regioned()`), and each region is a mesh of its own (`panels_<name>`, `divided()`) in a material of its own
(`cockpit_<name>`), so the seat sees four atlases' texels where it saw one. `--cache DIR` keeps each region's bakes
between builds (`tools/cache.py`), under a key of the faces of every mesh the bakes' rays meet, the other regions',
lenses', screens' and combiner's with its own (`keyed()`, which `--keys FILE` writes for every region and stops,
`test_cockpit.py` `KeyTest`). Each face takes a place of its own in its region's atlas (Blender's smart projection),
each island scaled to `near` over its distance from the design eye (held at `near` and `far`, `distance`), so
the screen gets about as many texels a pixel close by as across the cockpit, and to `hidden` of that across where
the eye sees none of its faces, and packed by their outlines, so the small ones nest inside the canopy bow's arcs
(`AtlasTest`). An island longer than `longest` inches is cut across its length (`shortened()`): a wall strip 88 in
(2.2 m) long, laid across the square, otherwise set the scale of everything else on it.

The painted build leaves out what nothing in the game can see (`sighted()`, `sight.py`, `test_sight.py`), and paints the
rest by who sees it:

- at full size, what the eye sees from where the game puts it (`places()`: the seat's travel, and the shake buffet
  adds), with every control anywhere in its travel, and the canopy open, shut or gone;
- at `hidden`, what only a canopy mirror, the canopy glass's reflection (from straight above) or a head leaned further
  than the game's (`beyond()`) shows;
- no texels, what nothing sees but which alone keeps the sun off a face that is seen: the game casts its shadows
  from this mesh. It takes one point of the atlas;
- and the rest is cut off (`trimmed()`) once the bakes, whose rays it stands in the way of, are done.

A face counts as hidden only where the still cockpit, or one moving part wherever its own drives put it, stands in
the way, so a control that moves alone never hides one that shows when it does. Lines are cast to every face, then at
random from random places with every control at a random value, which finds the slivers the first miss. They are cast at
the triangles the file holds, not at the drawing's faces: a four-sided face that is not flat bulges or dips by the
corners it is cut between, and cut the other way seven panels of the right wall, in front of its skin in the game,
counted as buried behind it (`AtlasTest` looks from the seat at the finished file for any face left bare). A drawing whose
new part moves in a way none did before needs nothing more; a camera the game puts anywhere new in this cockpit does
(`head`, or a view of its own in `sight.py`), or it will see holes. The backs of the panels are open in the model
viewer, which looks from where the game never does.

Cycles bakes each texel's finish, place and facing, its occlusion out to `reach` and to `cavity`, and
the normal of its faces rounded `bevel` over every edge, in tangent space (`maps()`); `painted()` lays each finish's
measured colour over them in linear light with its grain and mottle (each noise scaled to the spread the photos
measure), the cushions' waffle weave, dust on what faces up as far as it does, the most in the hollows and none on a wall (the photos show the bezels clean black), and the convex edges of the black,
grey and cap finishes worn lighter (by the bevel's turn from the face), the occlusion left out; `normalled()` makes
the normal map, the bevel's rounded edges with the weave's pads raised; `surfaced()` makes the surface map (glTF's
metallicRoughness, `layout.panel` paint surface, at `surface atlas` a side), each finish's roughness and metalness,
the worn edges rubbed smoother and the dust rougher by the shares `painted()` lays their colours by, and the
occlusion in its red, named again as glTF's occlusionTexture. All three go into the GLB as JPEG, without tangents
(the exporter computes none over the panels' polygons; the loader takes them from the screen, `game/model.ts`
`load()`), and `../texswap.py` encodes every one UASTC before it ships (below), at quality 3 as the other cockpits are (the
colours 43 dB from the build's own, the normals 40, for a sixth less to download than quality 8): ETC1S's blocks blot the grain,
bend the bevels and band the occlusion. The engine's loader (`game/model.ts` `load()`) applies the normal and
surface maps, and the occlusion where it names the surface map's image, which shades the sky's light and its
reflection (`sky`, `occlude()`). The occlusion reaches across the whole cockpit (`reach`), so it is the share of
the sky each texel sees past the glareshield, the bow, the seat and the consoles: the cockpit's black and dark grey
throw little back (one bounce off its sunlit faces gives the shaded panel about a hundredth of the sun's light),
and out to 4 in the shade was lit near evenly, the panel's faces and walls taking two to four times the sky they
see. A texel as rough as the lusterless paints (0.88 and over) and not metal takes no specular reflection
(`sky`): the finishes' colours, read from photos, hold their sheen, and three's on top doubled the black. The engine gives these panels the sky's reflection the glass and mirrors take,
re-baked with the time of day (`engine.ts` `mirror_mats`). `test_cockpit.py` `PaintTest` holds the painter
without Blender, and `AtlasTest` the shipped model's maps.

The panels' mesh is shaded smooth, but across edges turning more than 46 degrees, each corner's normal weighted by
its faces' areas (`smoothed()`, `SmoothTest`): a knob's or a dial's side shades round, while a broad face keeps
its own normal beside a narrow chamfer. The combiner's panes, the screens and the lenses stay flat as built.

A toggle's or a knob's `ring` (radius, line height) paints a white ring round its pivot. A knob's body (`cap()`) is
round, its `flutes` (count, depth) cutting its side in lands and grooves, or its `shape` a `wedge` (a teardrop
narrowing to its nose, `tapered()`) or a `bar` across a low base; a skirt's third item scallops it. Its `pointer` is
the raised ridge unless named: a `slot` (black, its outline painted in it), an `arrow` (a black notch inside the
rim holding a white arrow), a `line`, a `dot`, a `tab` standing past the rim, or `none`; an inner knob takes its own.
Each painted mark is a legend drawn in the engine's stroke at its line height: its `strokes` (polylines in line
heights from its middle) in place of text (`game/legends.ts`), lit with its group. `MarkTest` builds each on a
flat face.

Each display's glass (`screens`) goes into the points file for the engine to draw on: the DDIs' and the AMPCD's
pages, and the IFEI's and UFC's readouts, each window on a canvas of its own (`cockpit.ts` WINDOWS). Each legend's
lighting group is lit by its interior lights knob in the engine: instrument panel, consoles, warning and caution.
`--prototype` builds the prototype (#302) instead: six stand-in controls of every kind on a plate, and a toggle on
a level console beside the seat. With it, `--copies N` lays N sets of them, for the cost of a whole cockpit's worth
of joints, and `--parts` builds each control as a node of its own, the comparison. The model viewer shows it when copied into the client's assets as `fa18c-cockpit-new.glb` (with
`fa18c-cockpit-new.json`; both kept out of git): delete them after, since every build carries them. The game flies `fa18c-cockpit.glb` and `fa18c-cockpit.json`, copied in together from one build as the
exterior's are, the model through the encoder on the way:

```
python3 ../texswap.py OUT.glb ../../web/src/assets/fa18c-cockpit.glb uastc "" 3
```
