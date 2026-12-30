// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Flight recorder (#212): the whole flight, sampled as it flies and written out
// as TacView ACMI 2.2 text; it unit-tests in isolation. Positions are recorded
// in the world frame (earth.ts EARTH, Earth-centred) and written as their true
// latitude, longitude and height above sea level on the WGS84 earth, which the
// header says (EARTH). A recording from before the earth was round carries no
// such line: its world was flat about Midway, and its degrees convert back to
// that flat world as they were written.

import { DEGREE, EARTH as WORLD, HOME, MIDWAY, between, point, rotate } from './earth'

export { MIDWAY }
const METRES_PER_DEGREE = 111320
// FLAT is the point the flat world's recordings were projected about: the
// world frame's anchor while they were written (from #212 to #166), 2.9 km
// south of the map's origin, where the map's (0, 0) was hung then.
const FLAT = { latitude: 28.2072, longitude: -177.3735 } // degrees
// EARTH is the header line a recording on the ellipsoid carries.
export const EARTH = 'WGS84'

// Heard is one RWR contact as a recording carries it: its bearing over the
// ground in radians, whether it locked, is a missile's seeker or engages us
// (#241), and the seconds since its last paint, which the search symbols fade by.
export interface Heard {
  bearing: number
  locked: boolean
  missile: boolean
  engaged?: boolean
  age: number
  symbol?: string // the radar's symbol where it is not the standard aircraft's (aircraft.ts)
}

export interface Sample {
  time: number // seconds since the recording started
  objects: Recorded[]
}

// WRECK_KIND is a pilotless wreck's type (#185): not Air, which a debrief and a
// replay read as a jet someone flies.
export const WRECK_KIND = 'Misc+Shrapnel'
// SPLASH_KIND is where a wreck met the sea: an object of one sample, since the
// server names the place and not the wreck. A replay made before it skips it,
// as it skips every type it does not know.
export const SPLASH_KIND = 'Misc+Explosion'
// BOMB_KIND is a bomb in its fall (#36), from its release to the sample that
// writes its fate: burst, or dud for one whose fuze did not function.
export const BOMB_KIND = 'Weapon+Bomb'

export interface Recorded {
  id: number // stable per object for the whole recording
  x: number // world frame metres (earth.ts EARTH): Earth-centred, Earth-fixed
  y: number
  z: number
  roll: number // degrees
  pitch: number
  yaw: number // true heading, degrees
  name: string // airframe, e.g. FA-18C
  label: string // pilot or bandit name
  colour: 'Blue' | 'Red' | 'Orange'
  kind: string // TacView type tag, e.g. Air+FixedWing
  mode?: string // bot doctrine state — developer builds only
  skill?: string // a bot's tier (novice / intermediate / expert / superhuman) — shipped: the context that decides whether a play was reasonable
  registration?: string // the registration painted on it, where its model carries one
  data?: Flight // per-sample flight data: TacView graphs these natively
  condition?: string // a ship's, where it has changed since the last sample that carried it (condition.ts written)
  arms?: string // what a ship's weapons have done since then (arms.ts written)
  lie?: string // how she lies in the water: how deep, m, and the slopes of the sea across her (condition.ts rode)
  round?: Round // a missile in flight (#33 debrief): its guidance state and, on its last sample, its fate
}

// Round is a missile's per-sample state. Missiles are recorded as their own
// ACMI objects (Weapon+Missile, which TacView flies natively), so a debrief
// sees who fired, at whom, whether the seeker held, how close it came, and how
// it ended.
interface Round {
  shooter: number // recorded id of the launcher
  target?: number // recorded id of the target it was fired at, if any
  seeker?: string // guidance state: track / loose (lock broken, ballistic) / lure (seduced by a flare) / midcourse / active / pitbull; none for a match's AIM-120, which the server guides
  least?: number // closest approach to the target so far, metres (per-frame sampled)
  // Why the lock broke, once it has: 'gimbal' (past the seeker's cone), 'rate'
  // (the sight line turned faster than it can track), 'flare' (seduced and not
  // recovered) or 'cold' (launched without acquisition). Seeker says THAT it is
  // loose; only this says whether the target beat it. With rate, the sight-line
  // rate the seeker measured on the breaking step, rad/s.
  reason?: string
  rate?: number
  // Whether the shooter's own radar still held this round's trackfile THIS
  // step (#33 debrief) - AMRAAM only, a heater has no midcourse phase to lose.
  // A shot that goes long with this false partway through lost its shooter's
  // guidance before it ever reached the target; one that stays true the whole
  // flight and still misses is a seeker/geometry failure instead - the same
  // distinction Reason draws for a heater's broken lock, drawn here for the
  // radar round's own midcourse support.
  support?: boolean
  motor?: boolean // the motor still burns this step (#205): a replay lights the round's flame from it
  sustaining?: boolean // and it is a ducted rocket's past its boost, written as Motor=2
  open?: number // how far a falling store's tail, wings or parachute stand open, 0 to 1 (#68)
  burst?: number // the fuse's CONTINUOUS closest approach, metres — written with the fate (#58)
  closure?: number // relative speed at detonation, m/s
  when?: number // exact sim time of the fuse, s (the frame grid is ~9 Hz)
  off?: { ahead: number; above: number; right: number } // target -> burst in the target's body frame
  judged?: number // the miss as the damage core measured it, metres (#85) — disagreement with burst is a client/core position split
  fate?: string // written once, on the last sample: fuse / energy / life / ocean / lost / battery; a bomb's burst / dud
  aloft?: boolean // with a bomb's fate: it met a jet it struck in the air, so a replay draws an air burst (#44)
  crater?: [number, number] // with a bomb's fate: the crater its burst dug, radius and depth in metres, which a replay lays
  pieces?: number[] // with a cluster bomb's fate: where its pieces landed from where it opened, x and z in metres, and how long after, s, three words each
  killed?: boolean // the fuse's verdict, when it fused
}

// Flight is the standard ACMI telemetry set. TacView knows these property
// names and plots them, which is what makes a recording a handling-analysis
// tool and not just a 3D replay (#216).
interface Flight {
  aoa?: number // degrees
  g?: number // load factor
  gear?: number // gear position, 0 down .. 1 up (#86)
  flaps?: number // flap SELECT: 0 auto, 1 half, 2 full (#86) — the FCS configuration, not the surface
  trim?: number // pitch trim (#86)
  hook?: number // tailhook position, 0 stowed .. 1 down: a replay of a carrier pass draws it, and it is written with the configuration
  speedbrake?: number // the speed brake's position, 0 stowed .. 1 out: a replay draws it
  buffet?: number // the jet's own buffet, 0..1, which a replay shakes the seat with and sounds
  tremor?: number // how hard rough air shakes it, 0..1, felt and heard the same way
  lateral?: number // roll stick input (#86): shipped, like the pitch stick
  // The g-limit override paddle switch and its cost (#33 debrief): held, the
  // FCS commands to 10 g instead of the airframe's own 7.5 g ceiling, and the
  // exposure between those two - g·s beyond 7.5 g - accrues into `stress`
  // whether or not the pull ever nears 10 g. Structural failure (a shed wing)
  // is judged against 1.5x the UN-raised ceiling, weakened by accumulated
  // stress, so a pilot can shed a wing under override alone with no enemy
  // fire at all - the exact margin isn't recorded (it needs the battle
  // package's own wing-health state, which never reaches the client), but
  // override held plus a rising Stress trace is the same finding a real
  // structural-limits overstress would leave.
  override?: boolean
  stress?: number // accumulated overstress exposure, g·s beyond the airframe's un-raised limit
  // Yaw rate, degrees/second, real-world convention (positive = nose right)
  // (#33 debrief). NOT a departure flag - it is the raw rate the cockpit's
  // own departure/AoA tone is proxied from (engine.ts's departure_drive); it
  // fires on a deliberate hard yaw check that never departed anything and
  // misses a low-speed ballistic departure with a weak yaw signature. The
  // flight model's actual departure signature is the sideslip, beside it.
  // Written every sample like AOA/G - a debrief reads its trace.
  yawrate?: number
  // Sideslip, degrees, positive with the flow from the right: the core's own
  // angle against the air, for every jet - a remote's off the pose wire,
  // where the ground track would read a crab into a crosswind as a slip.
  beta?: number
  tas?: number // true airspeed, m/s
  ias?: number // indicated/calibrated airspeed, m/s
  mach?: number
  fuel?: number // kilograms remaining — ACMI's standard FuelWeight, which TacView plots like any other channel
  // The external tanks, kilograms: ACMI's second and third tanks, FuelWeight2
  // and FuelWeight3. The transfer keeps the internal tanks full while they
  // last, so FuelWeight alone reads a jet burning from its externals as
  // burning nothing.
  pylon?: number // the wing pylon tanks
  centre?: number // the centreline tank
  rounds?: number // gun rounds remaining
  // The battle channels (#238), from the wasm battle module. Struck is
  // CUMULATIVE rounds taken, so sampling loses nothing: its steps are the hits.
  struck?: number // cumulative rounds taken
  burning?: boolean // an engine or fuel fire is alight
  thrust?: number // thrust fraction lost, 0..1
  structure?: number // whole-airframe element loss, summed: what a hit counter reads
  wing?: number // wing loss the aero flies: what a performance claim rests on
  leak?: number // fuel loss, kg/s
  cooking?: string // the rounds whose motors burn on the rails, catalog names joined by '+', empty when none
  fate?: string // how this life ended: pilot / eject / parachute / fire / sea / midair / wreck / building / post / island / verdict / probe / battle / surface / self (its own weapon); a wreck's own, shatter
  intact?: boolean // with the fate: the pilot alone was lost, and the airframe flew on as a wreck, so a replay draws no fireball
  // Who ended it, when anyone is credited: the debrief keeps the mechanism in
  // Fate and gains the attribution here, the way a missile carries Parent.
  killer?: string
  wreck?: number // with the fate: the wreck whose doing the death was, when one claimed it - a joust's winner its pieces or a clip killed, whatever the mechanism
  stick?: number // pitch stick input: shipped, for handling debriefs (it was developer-only)
  stabilator?: number // degrees, developer builds
  // The weapons channels (#33). Missiles is the stores count, so a launch is a
  // step like a gun burst. Cue is what the HUD was telling the pilot (gun /
  // heater / radar SHOOT states, the breakaway X, or empty).
  missiles?: number // heaters + radar rounds remaining
  cue?: string // '' | 'gun' | '9m' | 'steady' | 'flash' | 'break'
  // Single player's time compression, the world's seconds to the pilot's
  // (0.25 to 64), written at the start and on each change: a replay can play a
  // compressed stretch back as the pilot saw it, and a debrief can tell a long
  // compressed cruise from a long fight.
  compression?: number
  // This burst's closest MISS: how far the nearest round passed from the
  // target's skin, and which way it went by, in the TARGET's body frame. The
  // gun's answer to a missile's least and off. Struck counts what connected,
  // so a burst that hits is fully described; without these a burst that misses
  // says nothing at all, and a debrief can only reconstruct it from the tracks
  // against the body ORIGIN, which on a 17 m airframe seen end-on is the wrong
  // body. Shipped, not developer-only: "why did I miss" sits with fuel and
  // rounds, not with the control-law channels.
  graze?: number // metres from the skin, 0 for a graze
  miss?: { ahead: number; above: number; right: number }
  // The bandit's decision journal (journal.ts), left out of the player's own
  // download (conceal):
  // what the arbiter weighed at each re-plan, how far its forecasts landed from
  // the truth, the reflexes that pre-empted it, and the g it asked for at each
  // stage between the play and the stick. The first three are EVENTS - each
  // value opens with the brain's tick, so no two are alike and the delta
  // encoding below emits every one.
  decision?: string
  forecast?: string
  bypass?: string
  demand?: string
  // Countermeasures: the ownship's flare and chaff INVENTORIES (a dispense is
  // a step); the bandit records a cumulative flare dispense COUNT instead —
  // same shape, same information (its steps are the dispenses). Both carry a
  // 40/20 load since #43; before it the bandit's dispenser was bottomless.
  flares?: number
  chaff?: number
  drogue?: string // the braking parachute (drogue.ts told), on a jet with one: the seconds since it was called out, and whether it is let go
  // Energy management, TacView-native: throttle 0..1 to MIL and the burner
  // fraction beyond it — the channel that turns "you flew too fast" from an
  // inference off alpha into a recorded fact.
  throttle?: number
  burner?: number
  parachute?: { seconds: number; torn: number } | null // the aircraft's own, once pulled: how long ago, and the share torn away
  propeller?: number[] // a propeller's engine: its speed and manifold pressure as shares, and the blades' angle, radians; or a helicopter's whole drive (rotorcraft.ts told)
  // The sensor picture: radar mode (rws / tws / stt / sil), the L&S target's
  // recorded id, whether the RWR held a hard-lock warning and a MISSILE call,
  // the ECM knob and whether the jammer radiated, the DISPENSER switch and the
  // DISP light, and the pilot's designated/boxed target — "no shot" and
  // "shooting at the wrong thing" are different findings.
  radar?: string
  antenna?: number // the scan's centre, whole degrees off the horizontal
  bars?: number // the bars the scan swept
  lock?: number // recorded id of the STT / L&S target, if any
  rwrlock?: boolean
  rwrmissile?: boolean
  rwrengaged?: boolean // a threat engaging us (#241): the flashing symbol, light and fast warble
  jammer?: string // the ECM knob: off, standby, test, receive or transmit
  radiating?: boolean // the jammer transmitting: on transmit and painted, or inside the hold after
  dispenser?: string // the DISPENSER switch: off, on or bypass
  dispensing?: boolean // the DISP light: a programme running, or its last release under a second ago
  rwr?: Heard[] // what the RWR display draws
  target?: number // recorded id of the boxed target the HUD was flying against, if any
  // Acquire/undesignate presses that actually changed the lock state (#33
  // debrief): "sim time|acquire or undesignate|effect", effect one of ls / stt
  // / cone / lost (acquire) or step / break / clear (undesignate), and the
  // RWS/TWS key leaving ACM, "acm|search" (#330), or with the gun selected
  // returning to GACQ, "acm|gacq" (#334). Several
  // landing between two samples join with ';', like the bandit's own journal
  // below - the timestamp is what keeps two landings from ever reading alike,
  // so the delta encoding never mistakes a repeat for no change. A press with
  // no effect writes nothing: the Radar channel not moving already says so,
  // and this channel exists precisely to stop guessing whether a lock the
  // pilot expected ever actually formed.
  input?: string
  // Why the ownship's own hard lock (STT) dropped, when it did (#33 debrief):
  // "sim time|reason", reason one of lost (the target vanished from the
  // truth feed), gimbal (past the ±70° antenna limit), range (past the
  // tracker's hold multiple), jam (a jammer starved it past burn-through) or
  // notch (near-zero closing speed starved it - a beaming defence). This is
  // the automatic, physics-driven counterpart to Input above: a lock can
  // break with no press at all, so it rides its own channel rather than
  // borrowing that vocabulary. A SIL break writes nothing here - the Radar
  // channel already shows that one directly. Event-encoded like Input;
  // several breaks between two kept samples join with ';'.
  break?: string
  // When weapons went free, and why (#33 debrief): "sim time|reason", reason
  // 'merge' (an actual 3/9-line crossing opened a hold, single- or
  // multiplayer) or 'start' (a BVR joust that never held at all - weapons
  // free from spawn). Without this, a debrief could only infer the merge
  // from geometry against the first 3/9 crossing; this removes the need.
  // Event-encoded like Input and Break.
  merge?: string
  // What the screen showed and what changed it (#70): "sim time|kind|value|
  // source", kind one of view (cockpit, hud, ddi, chase, flypast, weapon, map; padlock
  // before #262), display (the DDI view's display), overlay (the HUD view's:
  // full, edge, clean or bare), weapon (the weapon view's weapon), vantage (its
  // camera before #315: weapon, behind or target), zoom (the view's optical zoom target),
  // reset, padlock (on / off) or map (open / closed, before it was a view); source one of start, key,
  // stick, wheel, axis, mouse, look, view (the zoom a view switch recalls),
  // reset, dev or auto. The first entry of a match is its starting view and
  // zoom. Event-encoded like Input; several between two samples join with ';'.
  view?: string
  // The bandit's own control state, so its plays can be judged from its inputs
  // rather than inferred from position at 9 Hz.
  spool?: number // engine spool 0..1 (a Mochi extension; TacView will not plot it)
  // What a replay draws and a debrief reads that the recording once lacked
  // (2026-09-26). The state channels are written when they change; radio and
  // notice are events, written on the sample they happened on.
  pedal?: number // rudder pedal input
  surfaces?: number[] // radians, as the core reports them: left and right stabilator, left and right aileron, rudder, leading-edge flaps, left and right trailing-edge flap, toe-in, left and right canard
  master?: string // the weapon selected: gun / 9m / 120c / nav
  declutter?: number // the HUD reject switch: 0 NORM, 1 REJ 1, 2 REJ 2
  stores?: string // the loadout as JSON: it changes when stores are jettisoned
  heaters?: number // AIM-9s on the rails
  amraams?: number // AIM-120s on the rails
  catapult?: number // the catapult the jet is hooked to, -1 none
  stroke?: number // metres the shot has run, -1 before it fires
  wire?: number // the wire caught, 0 none
  waving?: boolean // the LSO waving the pass off
  // The landing. approach: the path flown while on an approach, "surface|along|
  // deviation|right" - carrier (the hook on the lens's 3.5° to its touchdown
  // point between the target wire and the one before it, what the ball shows
  // and the LSO grades) or runway (the jet on the PAPI's 3° from its lights),
  // metres the jet stands short of that aim point, degrees
  // above (+) or below the path, metres right of the centreline; written every
  // sample on the approach and cleared once with an empty field off it.
  // touchdown: each first contact, "sim time|surface|sink|bank|position|right",
  // event-encoded like Input. autothrottle: the ATC engaged, on change.
  approach?: { surface: string; along: number; deviation: number; right: number }
  touchdown?: string
  autothrottle?: boolean
  lights?: boolean // position, strobe and formation lights
  bar?: boolean // the LAUNCH BAR switch at EXTEND (#127): a replay lowers the bar before the shot from it
  hoses?: number[] // a tanker's (refuelling.ts noted): each hose's length out and its drogue's place in the tanker's axes, metres, left then right
  boom?: number[] // and its boom's pitch, roll and run, its nozzle's pitch and yaw, and its left and right ruddervators, radians and metres
  lamps?: number[] // and its left and right pods' lights
  lost?: number // what has come away of it (refuelling.ts PIECES)
  fires?: number[] // and the fire in its left and right engines, 0 to 1
  bays?: number // a bit for each weapon bay called for, in the aircraft's order (bays.ts), whose doors a replay moves
  canopy?: number // 0 closed .. 1 open
  fold?: number // 0 spread .. 1 folded
  probe?: number // refuelling probe, 0 stowed .. 1 out
  damage?: number[] // the core's per-element losses, then the three gear struts the eight jammed channels and the two canards' jams, 0..1
  eject?: boolean // this life ended in the seat
  radio?: string[] // radio and chat lines raised on this sample, each "#colour text" or text alone
  notice?: string[] // centre banners raised on this sample
}

// position converts a world frame point to the degrees and height ACMI
// carries: its place on the earth, its height above sea level.
export function position(p: { x: number; y: number; z: number }): {
  longitude: number
  latitude: number
  altitude: number
} {
  const place = WORLD.place(p)
  const longitude = ((((place.longitude / DEGREE + 180) % 360) + 360) % 360) - 180
  return { longitude, latitude: place.latitude / DEGREE, altitude: place.altitude }
}

// metres is position's inverse, for a replay: a recording's degrees and
// height back to the world frame. earth says the recording is on the
// ellipsoid (its header carries EARTH); one from the flat world converts as
// it was written, about Midway at a constant metres to the degree, and stands
// at the height it had over the sea, which curves away below Midway's chart.
export function metres(
  longitude: number,
  latitude: number,
  altitude: number,
  earth: boolean
): { x: number; y: number; z: number } {
  if (earth)
    return WORLD.position({ latitude: latitude * DEGREE, longitude: longitude * DEGREE, altitude })
  const z = (FLAT.latitude - latitude) * METRES_PER_DEGREE
  const x =
    (longitude - FLAT.longitude) *
    METRES_PER_DEGREE *
    Math.cos((FLAT.latitude * Math.PI) / 180)
  const sea = HOME.sea(x, z)
  const up = rotate(sea.level, { x: 0, y: 1, z: 0 })
  return point(between(HOME, WORLD), { x: sea.point.x + up.x * altitude, y: sea.point.y + up.y * altitude, z: sea.point.z + up.z * altitude })
}

// airspeed is the true airspeed, m/s, that the flight core flew at Mach
// number mach and altitude metres: its own standard atmosphere
// (world/games/air/flight/atmosphere.go, which a match flies with no
// temperature offset), so it gives back the core's speed through the air,
// wind and gusts removed. A jet's speed over the ground is not it: in single
// player the trades blow 21 kt at the surface and over 60 kt at 15,000 ft.
export function airspeed(mach: number, altitude: number): number {
  const h = Math.max(0, altitude)
  const temperature = 288.15 - 0.0065 * Math.min(h, 11000)
  return mach * Math.sqrt(1.4 * 287.053 * temperature)
}

const round = (v: number, places: number) => {
  const f = Math.pow(10, places)
  return Math.round(v * f) / f
}

// field makes a value safe to interpolate into an ACMI line. The comma
// separates properties and the newline separates records, so a value carrying
// either writes structure rather than text: a multiplayer pilot named
// `x,Type=Ground+Static` reaches the object line through the wire and adds a
// property to their own object in everyone else's recording. Space, not
// removal, so a field keeps its visible length and cannot fuse two words. The
// backslash is doubled, as text() doubles it: every reader of the format takes
// a backslash as escaping the character after it, so a pilot named `x\` would
// otherwise escape the comma after his name and swallow the next property.
// Every interpolation goes through here rather than only the ones that come
// from the network today - "escape the untrusted ones" is the rule that let
// nine of eleven sites go unescaped.
const field = (v: string) => v.replace(/\\/g, '\\\\').replace(/[,\n\r]/g, ' ')

// rwr_text writes the RWR's contacts as the Rwr channel carries them:
// "bearing[l][m][e][@age][#symbol];...", the bearing in whole degrees over the ground, l
// for a lock, m for a missile's seeker, e for a threat engaging us (#241), and
// the age in whole seconds when a contact has gone a second or more without a
// paint. The symbol is written only for a radar other than the standard
// aircraft's. rwr_read reads it back; a recording older than e reads none
// engaged.
export function rwr_text(contacts: readonly Heard[]): string {
  return contacts
    .map((c) => {
      const degrees = ((Math.round((c.bearing * 180) / Math.PI) % 360) + 360) % 360
      const age = Math.round(c.age)
      const flags =
        (c.locked ? 'l' : '') + (c.missile ? 'm' : '') + (c.engaged ? 'e' : '')
      return `${degrees}${flags}${age >= 1 ? `@${age}` : ''}${c.symbol ? `#${c.symbol}` : ''}`
    })
    .join(';')
}
export function rwr_read(text: string): Heard[] {
  const out: Heard[] = []
  for (const item of text.split(';')) {
    const m = /^(\d+)(l?)(m?)(e?)(?:@(\d+))?(?:#(\w{1,3}))?$/.exec(item.trim())
    if (!m) continue
    out.push({
      bearing: (Number(m[1]) * Math.PI) / 180,
      locked: m[2] === 'l',
      missile: m[3] === 'm',
      engaged: m[4] === 'e',
      age: m[5] ? Number(m[5]) : 0,
      ...(m[6] ? { symbol: m[6] } : {}),
    })
  }
  return out
}

// The AI's hand: the bandit's chosen manoeuvre and its decision journal. Every
// recording carries them, for the developers a player lets read their
// recordings; conceal takes them out of the copy the player downloads.
const CONCEALED = new Set(['Doctrine', 'Decision', 'Forecast', 'Bypass', 'Demand'])

// fields splits an object line on the commas no backslash escapes: text()
// escapes a comma inside free text, and that one belongs to its value.
function fields(line: string): string[] {
  const out: string[] = []
  let start = 0
  for (let i = 0; i < line.length; i++) {
    if (line[i] === '\\') i++
    else if (line[i] === ',') {
      out.push(line.slice(start, i))
      start = i + 1
    }
  }
  out.push(line.slice(start))
  return out
}

// conceal returns a recording without the concealed channels. A line left
// holding nothing but its object's id says nothing, and goes.
export function conceal(recording: string): string {
  return recording
    .split('\n')
    .flatMap((line) => {
      if (!line.includes('=') || line.startsWith('#')) return [line]
      const all = fields(line)
      const kept = all.filter(
        (f, i) => i === 0 || !CONCEALED.has(f.slice(0, f.indexOf('=')))
      )
      if (kept.length === all.length) return [line]
      return kept.length > 1 ? [kept.join(',')] : []
    })
    .join('\n')
}

// text keeps free text's commas, where field drops them: a backslash escapes a
// comma, a semicolon and itself, as TacView escapes a comma, and a line break
// becomes a space. list joins several texts with semicolons. The replay reads
// both back (playback.ts items).
const text = (v: string) =>
  v
    .replace(/\\/g, '\\\\')
    .replace(/,/g, '\\,')
    .replace(/;/g, '\\;')
    .replace(/[\n\r]/g, ' ')
const list = (values: readonly string[]) => values.map(text).join(';')

// acmi renders samples as an ACMI 2.2 recording; `started` stamps the reference
// time. Match describes the fight's rules in the header (mode, duel, weapons
// class, bot tier, live cheats) as free-text ACMI global properties.
export interface Match {
  [key: string]: string | number | boolean | undefined
}

// channels maps a multiplayer remote to the data the recorder writes for it
// (#163/#164). Pure, and separate from the engine, for the same reason stamp
// is: the engine cannot be loaded in a test, and this mapping is the part that
// was missing - a remote used to record as position and attitude alone, so a
// debrief of the mode where every opponent is a person knew everything about
// one aircraft and nothing about the other.
//
// Every value here already reached the client on the pose wire. Rounds and
// Struck are the server's own cumulative counts - the belt he has burned, and
// the rounds that have landed on him - so their steps are his bursts and his
// wounds, and they survive the recorder's sampling losslessly. TAS is the
// pose's own speed, which is why a remote no longer has to be
// finite-differenced from position (#161).
export function channels(
  remote: {
    spent?: number
    struck?: number
    speed?: number
    burning?: boolean
    burn?: [number, number]
    thrust?: number
    leak?: number
    reheat?: number
    gear?: number
    speedbrake?: number // the board's commanded position, off the pose wire
    missiles?: number
    aoa?: number // degrees, off the pose wire (#164)
    g?: number // load factor (#164)
    beta?: number // sideslip, degrees, off the pose wire
    cooking?: string[] // the rounds burning on his rails, from the store events
    drogue?: string // his braking parachute, as the player's
    parachute?: { seconds: number; torn: number } | null // his aircraft's own, once pulled
  },
  emitter?: { mode: number; target: number },
  mine?: number
): Record<string, string | number | boolean | { seconds: number; torn: number }> {
  const burn = remote.burn ?? [0, 0]
  const out: Record<string, string | number | boolean | { seconds: number; torn: number }> = {
    rounds: remote.spent ?? 0,
    struck: remote.struck ?? 0,
    tas: remote.speed ?? 0,
    burning: !!remote.burning || Math.max(burn[0] ?? 0, burn[1] ?? 0) > 0,
    thrust: remote.thrust ?? 0,
    leak: remote.leak ?? 0,
    cooking: (remote.cooking ?? []).join('+'),
    burner: remote.reheat ?? 0,
    gear: remote.gear ?? 1,
    speedbrake: remote.speedbrake ?? 0,
    missiles: Math.max(0, Math.trunc(remote.missiles ?? 0)),
    // What a debrief cannot reconstruct from the pose stream: #44 measured a
    // derived nose disagreeing with recorded AOA by up to 80 degrees, and the
    // ground track reads a crab into a crosswind as a slip, so these are
    // recorded or they are guessed.
    aoa: remote.aoa ?? 0,
    g: remote.g ?? 0,
    beta: remote.beta ?? 0,
    radar: emitter
      ? emitter.mode >= 2
        ? 'stt'
        : emitter.mode >= 1
          ? 'rws'
          : 'sil'
      : 'sil',
  }
  if (remote.drogue) out.drogue = remote.drogue
  // Only a lock on US is ours to record: the emitter byte names one slot, and
  // claiming his lock on someone else would be a guess about a fight we cannot
  // see.
  if (emitter && mine !== undefined && emitter.target === mine) out.lock = 1
  if (remote.parachute) out.parachute = { ...remote.parachute }
  return out
}

// stamp decides what the header says the fight WAS: its title and the Match_
// block a debrief reads to choose its rules. Pure, and separate from the
// engine, because the engine cannot be loaded in a test and this is the part
// that was wrong (#171).
//
// In multiplayer the SERVER is the authority. The client forces cfg.task to
// "joust" for every match at module init, and cfg.duel and cfg.bandit are the
// player's last SINGLE-PLAYER settings, so a furball against a person recorded
// as "joust-ace" - named after a bot that was not in it - and a debrief read
// the opening seconds under a merge weapons hold that never applied. The
// welcome carries the real mode and the match's weapons rule; both are already
// used elsewhere in the client, so nothing new has to reach the recorder.
export function stamp(fight: {
  multiplayer: boolean
  mode: string // multiplayer: the welcome's session mode. Single player: cfg.task
  duel: string // single player only: the joust's start shape
  bandit: string // single player only: the bandit's tier - a multiplayer match has none
  opening?: string // single-player BVR joust only: the start drawn (#46), the player's block|the bandit's (m)|the player's speed|the bandit's (m/s, #319)|the player's flank|the bandit's (deg, #319)|separation (m)|the line's bearing from east toward +z (deg, #295)
  weapons: string // 'guns' | 'fox2' | 'open'
  start: string
  clouds: string
  tod: string
  world: string
  callsign: string
  cheats: Record<string, boolean> | undefined
  effects: number | undefined
  version: number
  // What the INPUT DEVICE was, as the browser reported it (#152). A stick in
  // a degraded state flies the jet on its good axes while its hat and trigger
  // send nothing, and the 2026-09-09 sortie was spent before anyone could
  // tell: establishing "was the stick healthy?" afterwards cost a debrief and
  // a code audit, and replugging the stick erased the evidence. Recorded here
  // it survives the replug and the question is a grep.
  stick: string // the pad's id as the Gamepad API gave it, '' for keyboard
  mapping: string // 'standard' when the browser remapped it, else ''
  axes: number
  buttons: number
  unreachable: string // bound actions the device does not report, comma-separated
  aircraft?: string // the aircraft flown (aircraft.ts), '' or absent for the standard one
  passes?: string // the sortie's passes as the LSO wrote them up, '' or absent when none was flown
  wind?: string // the day's surface wind as from/knots, e.g. 070/25
  sea?: number // the sea's clock as the recording began, s, so that a replay has its waves where they were
}): { kind: string; match: Match } {
  const joust = !fight.multiplayer && fight.mode === 'joust'
  // The kind names the fight for the title, the history row and the file: a
  // multiplayer match by its mode, a single-player joust by the bandit it was
  // flown against, anything else a flight.
  const kind = fight.multiplayer
    ? fight.mode || 'furball'
    : joust
      ? 'joust-' + (fight.bandit || 'expert')
      : 'flight'
  return {
    kind,
    match: {
      task: fight.multiplayer ? fight.mode || 'furball' : fight.mode || '',
      // A duel shape and a bandit belong to a single-player joust and to
      // nothing else: empty here means "there was none", and acmi() omits it.
      duel: joust ? fight.duel || 'merge' : '',
      bandit: joust ? fight.bandit || 'expert' : '',
      opening: joust ? fight.opening ?? '' : '',
      weapons: fight.weapons,
      start: fight.start,
      clouds: fight.clouds,
      tod: fight.tod,
      multiplayer: fight.multiplayer ? 1 : 0,
      world: fight.multiplayer ? fight.world : '',
      callsign: fight.callsign,
      cheats: Object.entries(fight.cheats ?? {})
        .filter(([, on]) => on)
        .map(([name]) => name)
        .join('+'),
      effects: String(fight.effects ?? 2),
      version: String(fight.version),
      // Omitted entirely when no pad is attached: acmi() drops empty values,
      // so a keyboard flight carries none of these rather than a row of
      // zeroes that would read as a device reporting nothing.
      stick: fight.stick,
      mapping: fight.stick ? fight.mapping || 'direct' : '',
      axes: fight.stick ? String(fight.axes) : '',
      buttons: fight.stick ? String(fight.buttons) : '',
      unreachable: fight.unreachable,
      // The landings, last of all: "OK (H) X 3 wire | BOLTER LO IC | ...".
      passes: fight.passes ?? '',
      wind: fight.wind ?? '',
      sea: fight.sea === undefined ? '' : fight.sea.toFixed(2), // i18n-format-ok: written to a file, never shown to a user
      aircraft: fight.aircraft ?? '',
    },
  }
}

// header is a recording's opening lines: the format, the reference time, the
// title and the match block. It is written afresh on every render, since the
// match block is the fight as it stands when the file is rendered.
function header(started: Date, title: string, match?: Match): string[] {
  const out: string[] = [
    'FileType=text/acmi/tacview',
    'FileVersion=2.2',
    `0,ReferenceTime=${started.toISOString().replace(/\.\d+Z$/, 'Z')}`,
    '0,DataSource=Mochi Air',
    `0,Earth=${EARTH}`,
    `0,Title=${field(title)}`,
    '0,Category=Flight',
  ]
  if (match) {
    for (const [key, value] of Object.entries(match)) {
      if (value === undefined || value === '') continue
      // Match_ prefix keeps these clear of ACMI's reserved global names.
      out.push(`0,Match_${key}=${field(String(value))}`)
    }
  }
  return out
}

// writer converts samples to ACMI lines one at a time, keeping between them
// the state its delta suppression needs, so a recording can be written out as
// it grows (#16) and not rebuilt from its first sample on every save.
function writer(): (sample: Sample, out: string[]) => void {
  // Declared properties are written once per object and repeated only when
  // they change — ACMI is a delta format, and repeating them every frame
  // multiplies the file size for no information.
  const declared = new Map<number, string>()
  const counted = new Map<number, number>() // last written round count, per object
  const battled = new Map<number, string>() // last written battle channels, per object
  const armed = new Map<number, number>() // last written missiles count, per object
  const landed = new Map<number, string>() // last written gear|flaps|trim, per object (#86)
  const braked = new Map<number, number>() // last written speed brake position, per object
  const held = new Map<string, string>() // last written value of each replay state channel, per object and channel
  const cued = new Map<number, string>() // last written cue, per object
  const compressed = new Map<number, number>() // last written time compression, per object
  const overridden = new Map<number, boolean>() // last written g-limit override state, per object (#33)
  const grazed = new Map<number, number>() // last written burst miss, per object
  const approached = new Set<number>() // objects whose last sample was on an approach
  const journalled = new Map<string, string>() // last written decision-journal value, per object and channel
  const countered = new Map<number, number>() // last written flares, per object
  const bloomed = new Map<number, number>() // last written chaff, per object
  const trailed = new Map<number, string>() // and braking parachute
  const slung = new Set<number>() // whose parachutes were last written out
  const sensed_last = new Map<number, string>() // last written sensor group, per object
  const heard_last = new Map<number, string>() // last written RWR contacts, per object
  const guided = new Map<number, string>() // last written seeker channels, per missile object
  const tanked = new Map<string, string>() // last written external tank weight, per object and tank
  return (sample: Sample, out: string[]) => {
    out.push(`#${round(sample.time, 2)}`)
    for (const o of sample.objects) {
      const { longitude, latitude, altitude } = position(o)
      const transform = [
        round(longitude, 7),
        round(latitude, 7),
        round(altitude, 1),
        round(o.roll, 1),
        round(o.pitch, 1),
        round(o.yaw, 1),
      ].join('|')
      let line = `${o.id.toString(16)},T=${transform}`
      // Flight data rides on the same line. These change every sample, so they
      // are never delta-suppressed the way the identity properties are.
      const d = o.data
      if (d) {
        if (d.aoa !== undefined) line += `,AOA=${round(d.aoa, 2)}`
        if (d.beta !== undefined) line += `,Beta=${round(d.beta, 2)}`
        if (d.g !== undefined) line += `,G=${round(d.g, 2)}`
        if (d.tas !== undefined) line += `,TAS=${round(d.tas, 1)}`
        if (d.ias !== undefined) line += `,IAS=${round(d.ias, 1)}`
        if (d.mach !== undefined) line += `,Mach=${round(d.mach, 3)}`
        if (d.fuel !== undefined) line += `,FuelWeight=${round(d.fuel, 1)}`
        // The external tanks on change: one full or dry holds still for minutes.
        for (const [tank, weight] of [[2, d.pylon], [3, d.centre]] as const) {
          if (weight === undefined) continue
          const text = `${round(weight, 1)}`
          if (tanked.get(`${o.id}|${tank}`) === text) continue
          tanked.set(`${o.id}|${tank}`, text)
          line += `,FuelWeight${tank}=${text}`
        }
        // Overstress exposure (#33 debrief): g·s beyond the airframe's OWN
        // limit, whether or not the g-limit override raised the commanded
        // ceiling - it accrues in that 7.5-10 g band precisely because the
        // override let the pilot hold it. Written every sample like G/AOA,
        // not delta-suppressed: a debrief reads its TRACE, not its steps.
        if (d.stress !== undefined) line += `,Stress=${round(d.stress, 2)}`
        if (d.yawrate !== undefined) line += `,YawRate=${round(d.yawrate, 1)}`
        // Rounds are delta-suppressed, unlike the rest: they hold still for
        // whole minutes and then step during a burst, so writing them every
        // sample would be pure padding. Written on change, which is also
        // exactly where a debrief looks - the samples that moved are the shots.
        if (d.rounds !== undefined && counted.get(o.id) !== d.rounds) {
          counted.set(o.id, d.rounds)
          line += `,Rounds=${Math.round(d.rounds)}`
        }
        // The battle channels are delta-suppressed together: they hold for
        // minutes and step at hits, which is exactly where a debrief looks.
        {
          let battle = ''
          if (d.struck !== undefined)
            battle += `,Struck=${Math.round(d.struck)}`
          if (d.burning !== undefined) battle += `,Burning=${d.burning ? 1 : 0}`
          if (d.thrust !== undefined) battle += `,Thrust=${round(d.thrust, 2)}`
          // Structure is the whole-airframe element total; Wing is the worse
          // wing's outboard loss, which the bot's spiral logic reads (the
          // Damage vector carries every element the flight model flies). These were
          // one channel named `Wing` carrying the total (#103), which is what
          // made a fight's damage impossible to attribute from the recording.
          if (d.structure !== undefined)
            battle += `,Structure=${round(d.structure, 2)}`
          if (d.wing !== undefined) battle += `,Wing=${round(d.wing, 2)}`
          if (d.leak !== undefined) battle += `,Leak=${round(d.leak, 2)}`
          if (d.cooking !== undefined)
            battle += `,Cooking=${field(d.cooking)}`
          if (d.fate !== undefined) battle += `,Fate=${field(d.fate)}`
          if (d.intact !== undefined) battle += `,Intact=${d.intact ? 1 : 0}` // with its Fate, in each life it ends: a replay forgets the last life's
          if (d.killer) battle += `,Killer=${field(d.killer)}`
          if (d.wreck && Number.isInteger(d.wreck)) battle += `,Wreck=${d.wreck}`
          if (battle && battled.get(o.id) !== battle) {
            battled.set(o.id, battle)
            line += battle
          }
        }
        if (d.stick !== undefined) line += `,Stick=${round(d.stick, 3)}`
        if (d.stabilator !== undefined)
          line += `,Stabilator=${round(d.stabilator, 2)}`
        if (d.lateral !== undefined) line += `,Lateral=${round(d.lateral, 3)}`
        // Configuration (#86): holds for minutes, steps at the moments an
        // approach debrief needs — which pitch law the FCS was flying.
        if (
          d.gear !== undefined ||
          d.flaps !== undefined ||
          d.trim !== undefined ||
          d.hook !== undefined
        ) {
          const state = `${round(d.gear ?? 1, 2)}|${d.flaps ?? 0}|${round(d.trim ?? 0, 3)}|${d.hook === undefined ? '' : round(d.hook, 2)}`
          if (landed.get(o.id) !== state) {
            landed.set(o.id, state)
            line += `,Gear=${round(d.gear ?? 1, 2)},Flaps=${d.flaps ?? 0},Trim=${round(d.trim ?? 0, 3)}`
            if (d.hook !== undefined) line += `,Hook=${round(d.hook, 2)}`
          }
        }
        // The replay's channels: states written when they change, events on
        // the sample they happened on.
        const changed = (channel: string, value: string) => {
          const key = `${o.id}:${channel}`
          if (held.get(key) === value) return false
          held.set(key, value)
          return true
        }
        if (d.pedal !== undefined) line += `,Pedal=${round(d.pedal, 3)}`
        if (d.surfaces) {
          const value = d.surfaces
            .map((r) => Math.round((r * 180) / Math.PI))
            .join('|')
          if (changed('Surfaces', value)) line += `,Surfaces=${value}`
        }
        const flag = (v: boolean | undefined) =>
          v === undefined ? undefined : v ? 1 : 0
        for (const [channel, value] of [
          ['Master', d.master],
          ['Declutter', d.declutter],
          ['Heaters', d.heaters],
          ['Amraams', d.amraams],
          ['Catapult', d.catapult],
          ['Stroke', d.stroke === undefined ? undefined : round(d.stroke, 1)],
          ['Wire', d.wire],
          ['Waving', flag(d.waving)],
          ['Buffet', d.buffet === undefined ? undefined : round(d.buffet, 2)],
          ['Tremor', d.tremor === undefined ? undefined : round(d.tremor, 2)],
          ['Autothrottle', flag(d.autothrottle)],
          ['Lights', flag(d.lights)],
          ['Canopy', d.canopy === undefined ? undefined : round(d.canopy, 2)],
          ['Fold', d.fold === undefined ? undefined : round(d.fold, 2)],
          ['Probe', d.probe === undefined ? undefined : round(d.probe, 2)],
          ['Bar', flag(d.bar)],
          ['Bays', d.bays],
          ['Hoses', d.hoses?.map((v) => round(v, 2)).join('|')],
          ['Boom', d.boom?.map((v) => round(v, 3)).join('|')],
          ['Lamps', d.lamps?.join('|')],
          ['Lost', d.lost],
          ['Fires', d.fires?.map((v) => round(v, 1)).join('|')],
        ] as const) {
          if (value === undefined) continue
          const v = String(value)
          if (changed(channel, v)) line += `,${channel}=${field(v)}`
        }
        if (d.stores !== undefined && changed('Stores', d.stores))
          line += `,Stores=${text(d.stores)}`
        if (d.damage) {
          const value = d.damage.map((v) => round(v, 2)).join('|')
          if (changed('Damage', value)) line += `,Damage=${value}`
        }
        // The seat as it fires, and its clearing when the server's kill of the
        // pilot overtook the pull: held, the 1 was read as an ejection. A
        // later life's ejection is written again.
        if (!d.eject) {
          if (held.get(`${o.id}:Eject`) === '1') line += ',Eject=0'
          held.delete(`${o.id}:Eject`)
        } else if (changed('Eject', '1')) line += ',Eject=1'
        if (d.radio && d.radio.length) line += `,Radio=${list(d.radio)}`
        if (d.notice && d.notice.length) line += `,Notice=${list(d.notice)}`
        // Written as it moves and not while it rests, like the configuration.
        if (d.speedbrake !== undefined) {
          const out = round(d.speedbrake, 2)
          if (braked.get(o.id) !== out) {
            braked.set(o.id, out)
            line += `,SpeedBrake=${out}`
          }
        }
        // The g-limit override switch (#33 debrief): held rarely and briefly,
        // so delta-suppressed on its own rather than folded into Gear/Flaps/
        // Trim, which read as a landing configuration, not a combat one.
        if (
          d.override !== undefined &&
          overridden.get(o.id) !== d.override
        ) {
          overridden.set(o.id, d.override)
          line += `,Override=${d.override ? 1 : 0}`
        }
        // Missiles and the cue are delta-suppressed like the rounds: the count
        // steps at a launch, the cue at the moments the HUD's advice changed.
        if (d.missiles !== undefined && armed.get(o.id) !== d.missiles) {
          armed.set(o.id, d.missiles)
          line += `,Missiles=${Math.round(d.missiles)}`
        }
        if (d.cue !== undefined && cued.get(o.id) !== d.cue) {
          cued.set(o.id, d.cue)
          line += `,Cue=${field(d.cue)}`
        }
        if (d.compression !== undefined && compressed.get(o.id) !== d.compression) {
          compressed.set(o.id, d.compression)
          line += `,Compression=${d.compression}`
        }
        // The burst's miss. Written whenever it improves within a burst and
        // once more when it clears, so the value standing at any sample is
        // this burst's best and a reader is never handed the last burst's.
        if (d.graze !== undefined && grazed.get(o.id) !== d.graze) {
          grazed.set(o.id, d.graze)
          line += `,Graze=${round(d.graze, 1)}`
          if (d.miss)
            line += `,Miss=${round(d.miss.ahead, 1)}|${round(d.miss.above, 1)}|${round(d.miss.right, 1)}`
        } else if (d.graze === undefined && grazed.has(o.id)) {
          grazed.delete(o.id)
          line += `,Graze=` // the burst is over: an empty field, as the cue channel does it
        }
        // The approach changes every sample while it lasts, and is cleared
        // once on leaving it, so a reader never carries the last point on.
        if (d.approach) {
          approached.add(o.id)
          const a = d.approach
          line += `,Approach=${field(a.surface)}|${Math.round(a.along)}|${round(a.deviation, 2)}|${round(a.right, 1)}`
        } else if (approached.delete(o.id)) line += `,Approach=`
        for (const [channel, value] of [
          ['Decision', d.decision],
          ['Forecast', d.forecast],
          ['Bypass', d.bypass],
          ['Demand', d.demand],
          ['Input', d.input],
          ['Break', d.break],
          ['Merge', d.merge],
          ['View', d.view],
          ['Touchdown', d.touchdown],
        ] as const) {
          if (value === undefined) continue
          const key = `${o.id}:${channel}`
          if (journalled.get(key) === value) continue
          journalled.set(key, value)
          line += `,${channel}=${field(value)}`
        }
        if (d.flares !== undefined && countered.get(o.id) !== d.flares) {
          countered.set(o.id, d.flares)
          line += `,Flares=${Math.round(d.flares)}`
        }
        if (d.drogue !== undefined && trailed.get(o.id) !== d.drogue) {
          trailed.set(o.id, d.drogue)
          line += `,Drogue=${field(d.drogue)}`
        }
        if (d.chaff !== undefined && bloomed.get(o.id) !== d.chaff) {
          bloomed.set(o.id, d.chaff)
          line += `,Chaff=${Math.round(d.chaff)}`
        }
        // Throttle and burner change constantly under a pilot's hand: written
        // every sample, like the flight data.
        if (d.throttle !== undefined)
          line += `,Throttle=${round(d.throttle, 2)}`
        if (d.burner !== undefined) line += `,Afterburner=${round(d.burner, 2)}`
        if (d.spool !== undefined) line += `,Spool=${round(d.spool, 2)}`
        if (d.parachute) slung.add(o.id)
        if (slung.has(o.id)) line += `,Parachute=${round(d.parachute?.seconds ?? 0, 2)}|${round(d.parachute?.torn ?? 0, 2)}`
        if (!d.parachute) slung.delete(o.id) // a property holds until it is written again: the next life's starts packed
        if (d.propeller) line += `,Propeller=${d.propeller.map((v) => round(v, 3)).join('|')}`
        // The sensor picture is delta-suppressed as one group: it holds for
        // seconds and steps at exactly the moments a debrief cares about.
        {
          let sensed = ''
          if (d.radar !== undefined) sensed += `,Radar=${field(d.radar)}`
          if (d.antenna !== undefined) sensed += `,Antenna=${d.antenna}`
          if (d.bars !== undefined) sensed += `,Bars=${d.bars}`
          if (d.lock !== undefined) sensed += `,Lock=${d.lock.toString(16)}`
          if (d.rwrlock !== undefined) sensed += `,RwrLock=${d.rwrlock ? 1 : 0}`
          if (d.rwrmissile !== undefined)
            sensed += `,RwrMissile=${d.rwrmissile ? 1 : 0}`
          if (d.rwrengaged !== undefined)
            sensed += `,RwrEngaged=${d.rwrengaged ? 1 : 0}`
          if (d.jammer !== undefined) sensed += `,Jammer=${field(d.jammer)}`
          if (d.radiating !== undefined)
            sensed += `,Radiating=${d.radiating ? 1 : 0}`
          if (d.dispenser !== undefined)
            sensed += `,Dispenser=${field(d.dispenser)}`
          if (d.dispensing !== undefined)
            sensed += `,Dispensing=${d.dispensing ? 1 : 0}`
          if (d.target !== undefined)
            sensed += `,Target=${d.target.toString(16)}`
          if (sensed && sensed_last.get(o.id) !== sensed) {
            sensed_last.set(o.id, sensed)
            line += sensed
          }
        }
        // The RWR's contacts, on their own channel: bearings move with every
        // turn, and riding in the sensor group they would rewrite it whole.
        if (d.rwr !== undefined) {
          const heard = rwr_text(d.rwr)
          if (heard_last.get(o.id) !== heard) {
            heard_last.set(o.id, heard)
            line += `,Rwr=${heard}`
          }
        }
      }
      // A missile's guidance rides on its own object. Shooter and target are
      // identity (written once); the seeker state and closest approach are
      // delta-suppressed; the fate is written on the last sample only, and
      // TacView's Weapon type gives the debrief a track it can fly forward.
      const r = o.round
      if (r) {
        let guide = r.seeker !== undefined ? `,Seeker=${field(r.seeker)}` : ''
        if (r.support !== undefined) guide += `,Support=${r.support ? 1 : 0}`
        if (r.motor !== undefined) guide += `,Motor=${r.motor ? (r.sustaining ? 2 : 1) : 0}`
        if (r.open !== undefined) guide += `,Open=${round(r.open, 2)}`
        if (r.least !== undefined) guide += `,Least=${round(r.least, 1)}`
        if (r.reason) {
          guide += `,Reason=${field(r.reason)}`
          if (r.rate !== undefined) guide += `,Rate=${round(r.rate, 3)}`
        }
        if (r.fate !== undefined) {
          guide += `,Fate=${field(r.fate)},Killed=${r.killed ? 1 : 0}`
          if (r.aloft) guide += ',Aloft=1'
          if (r.crater) guide += `,Crater=${round(r.crater[0], 1)}|${round(r.crater[1], 1)}`
          if (r.pieces) guide += `,Pieces=${r.pieces.map((v) => round(v, 1)).join('|')}`
        }
        if (r.burst !== undefined) {
          guide += `,Burst=${round(r.burst, 1)},Closure=${round(r.closure ?? 0, 0)},When=${round(r.when ?? 0, 2)}`
          if (r.off)
            guide += `,Off=${round(r.off.ahead, 1)}|${round(r.off.above, 1)}|${round(r.off.right, 1)}`
          // Judged (#85): the miss as the damage core measured it. Burst is the
          // client's continuous CPA; a fusing where the two disagree is the
          // client/core position split that let a 2.0 m detonation do nothing.
          if (r.judged !== undefined) guide += `,Judged=${round(r.judged, 1)}`
        }
        if (guided.get(o.id) !== guide) {
          guided.set(o.id, guide)
          line += guide
        }
      }
      if (o.condition) line += `,Condition=${text(o.condition)}`
      if (o.lie) line += `,Lie=${o.lie}`
      if (o.arms) line += `,Arms=${text(o.arms)}`
      const properties = `${o.name}|${o.label}|${o.colour}|${o.kind}|${o.mode ?? ''}|${o.skill ?? ''}|${o.registration ?? ''}|${r ? `${r.shooter}>${r.target ?? ''}` : ''}`
      if (declared.get(o.id) !== properties) {
        declared.set(o.id, properties)
        line += `,Name=${field(o.name)},Pilot=${field(o.label)},Color=${field(o.colour)},Type=${field(o.kind)}`
        if (o.skill) line += `,Skill=${field(o.skill)}` // the bot's tier, on the object itself: the mission title named it only for jousts, and only in the header
        if (o.registration) line += `,Registration=${field(o.registration)}`
        if (o.mode) line += `,Doctrine=${field(o.mode)}` // the bot's chosen manoeuvre, left out of the player's own download (conceal)
        if (r) {
          // ACMI's own parent/target linkage, in the object ids the file uses.
          line += `,Parent=${r.shooter.toString(16)}`
          if (r.target !== undefined)
            line += `,LockedTarget=${r.target.toString(16)}`
        }
      }
      out.push(line)
    }
  }
}

export function acmi(
  samples: Sample[],
  started: Date,
  title: string,
  match?: Match
): string {
  const out = header(started, title, match)
  const write = writer()
  for (const sample of samples) write(sample, out)
  return out.join('\n') + '\n'
}

// Recorder samples a flight and renders it as a recording. By default it keeps
// the whole flight, as text: render converts each sample once and lets it go,
// so what grows with the sortie is the recording itself, not every aircraft's
// full record at every sample. Given a window it is a rolling buffer instead:
// samples older than the window are dropped from the front, and the samples
// it still holds are kept whole, since a drop rebases every time on the new
// first one and the recording is written again from it.
export class Recorder {
  private samples: Sample[] = [] // the whole flight: those render has not written yet; a window: every sample in it
  private base = 0 // the first sample's time, which every written time is rebased on
  private count = 0 // samples recorded, written or not
  private last = -1
  // What render has already written (#16): the body's lines for the first
  // `written` samples and the writer's delta state after them, so a render -
  // one a minute while the flight saves itself - converts only the samples
  // added since, not the whole flight again.
  private body: string[] = []
  private written = 0
  private write = writer()
  constructor(
    private window = 0, // seconds kept; 0 = the WHOLE flight (a debrief wants the takeoff, not the last few minutes)
    private rate = 10 // samples per second
  ) {}

  clear() {
    this.samples = []
    this.count = 0
    this.last = -1
    this.restart()
  }

  // restart drops what render has written: the samples it rebased on changed.
  private restart() {
    this.body = []
    this.written = 0
    this.write = writer()
  }

  // due reports whether a sample offered at `time` would be kept: the caller
  // builds the sample before offering it, and anything it DRAINS to build it
  // (the bandit's decision journal) is lost with a sample this drops. At 60
  // frames a second into an 8 Hz recording that was seven drains in eight.
  due(time: number) {
    return this.last < 0 || time - this.last >= 1 / this.rate
  }

  // add samples at the configured rate and drops anything older than the
  // window. `time` is seconds since the mission started.
  add(time: number, objects: Recorded[]) {
    if (!this.due(time)) return
    this.last = time
    if (!this.count) this.base = time
    this.samples.push({ time, objects })
    this.count++
    if (!this.window) return // whole-flight recording: ~35 KB of text per minute of a two-ship, so an hour still fits comfortably in memory
    const cut = time - this.window
    let drop = 0
    while (drop < this.samples.length && this.samples[drop].time < cut) drop++
    if (drop) {
      this.samples.splice(0, drop)
      this.count = this.samples.length
      this.base = this.samples[0].time
      this.restart() // the first sample moved, and every time is rebased on it
    }
  }

  get length() {
    return this.count
  }

  // render writes the buffer out, re-basing time so the file starts at zero.
  render(started: Date, title: string, match?: Match): string {
    if (!this.count) return ''
    for (; this.written < this.samples.length; this.written++) {
      const s = this.samples[this.written]
      this.write({ time: s.time - this.base, objects: s.objects }, this.body)
    }
    // The whole flight never rewrites what it has written, so the samples are
    // done with: only their text is kept.
    if (!this.window) {
      this.samples = []
      this.written = 0
    }
    return header(started, title, match).concat(this.body).join('\n') + '\n'
  }
}
