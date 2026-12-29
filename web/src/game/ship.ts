// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A ship file in the plan's contract (tools/ford/build.py writes ford.json)
// read into the deck layout engine.ts and the flight core take: the deck,
// its catapults, the landing line and its wires, the lens, the elevators, the
// deck texture's extent and the waterline the bow wave and wake draw from.
// The engine draws a ship from its model and this file alone: the lens housed
// by the model, each pendant between its measured sheaves, and each catapult's
// shuttle and blast deflector as the model's own joints are required, and a
// file without them is refused where it is read (layout, read). A ship without
// a section - a destroyer has no catapults, no wires and no lens, a ski-jump
// carrier no catapults - is read without it.
// The contract's frame is the engine's deck frame: x forward, y up from the
// waterline, z to starboard, metres; headings in degrees, positive to port.
// Free of the engine and the page, so the reading is testable.
import type { Region } from './damage'
import { schedule } from './joints'
import type { Cell, Pattern } from './lids'

type Plan = [number, number]
// A deck's height over the waterline: one number, or places along her, in x, and
// the height at each where the deck falls or rises along its length, as a
// destroyer's helicopter deck does toward the stern
type Height = number | [number, number][]
type Point = [number, number, number]

export interface Contract {
  deck: { height: Height; outline: Plan[] }
  catapults: {
    x: number
    z: number
    heading: number
    stroke: number
    speed: number // the end speed a shot is capped at, m/s
    deflector?: {
      x: number
      z: number
      width: number
      depth: number
      heading: number
    }
  }[]
  landing: {
    line: [Plan, Plan]
    wires: { number: number; x: number; ends: [Point, Point] }[]
    target: number
    ramp: number
  }
  lens: Lens
  lights?: Record<string, Lights>
  parking?: { x: number; z: number; heading: number }
  vehicles?: Vehicle[]
  joints: Record<string, Joint>
  elevators: { number: number; side: string; outline: Plan[] }[]
  texture: { x: [number, number]; z: [number, number] }
  hull?: {
    draught: number
    entrance: number
    waterline: { stern: number; stem: number; half: Plan[] }
    screws?: { lateral: number[]; diameter: number }
  }
  ramp?: { lane: Plan; profile: number[][] }
  rolling?: Rolling
  takeoff?: Takeoff
  spots?: { name: string; centre: number[]; heading: number }[] // where a jet lands without a run
  indicators?: { name: string; position: Point; facing: Point }[]
  hidden?: string[]
  cells?: Cell[] // launch cells, and the hatches her launchers' exhaust leaves by (lids.ts)
  vents?: Cell[]
  lids?: Record<string, Pattern>
  stages?: { far?: number }
  radars?: Radar[]
  regions?: Region[]
  mounts?: Mount[]
  directors?: Mount[]
  launchers?: Launcher[]
}

// Any is a ship file with any of its sections missing
export type Any = Pick<Contract, 'deck'> & Partial<Omit<Contract, 'deck'>>

// A rolling landing's lane, for a deck without wires: the line it is flown
// down, aft end first, the angle of the approach to it, where it is aimed, and
// where along it the aircraft has stopped
export interface Rolling {
  line: [Plan, Plan]
  angle: number
  aim: Plan
  stop: number
  lights?: { limit?: boolean; position: Point }[]
}

// A takeoff run without a catapult: its line, aft end first, and the places
// along it aircraft start from, each with the run to the deck's forward end
// (lip) and to the foot of the ramp where there is one, metres
interface Takeoff {
  line: [Plan, Plan]
  starts: { name: string; x: number; foot?: number; lip: number }[]
}

// A radar that turns by itself: the joint it turns on, a turn's time from its
// rate (turns a minute)
interface Radar {
  name: string
  turn?: string
  rate: number
}

// A gun, a launcher or a director that turns and rises: the joints it does so by, where they
// turn about, and which way it points at rest, degrees to port of the bow and above the deck.
// A muzzle is where a round leaves it, as it stands at rest; a director has none
export interface Mount {
  name: string
  weapon?: string
  train: string
  elevation: string
  pivot: Point
  trunnion: Point
  heading: number
  laid?: number
  muzzles?: Point[]
  covers?: string // the node of the covers over its muzzles, each off from when its missile leaves until the mount is filled again (lids.ts)
}

// Tubes that do not move
export interface Launcher {
  name: string
  weapon: string
  tubes: { position: Point; direction: Point }[]
}

// The lens: its cell column's centre at datum height, the way it faces, its
// cells and their pitch, and its datum, cut and wave-off lights; housed: the
// model carries its housing, mast and arms, so the engine draws only the lights
interface Lens {
  position: Point
  facing: Point
  cells: number
  pitch: number
  lights: { datum: Point[]; cut: Point[]; waveoff: Point[] }
  housed: boolean
}

// A group of the ship's lights: where each stands, its colour's name and
// which of the engine's groups lights it (recovery, outline, navigation,
// flood, beacon, status, and those lamps makes: lane, aim, indicator: see lit).
// A beacon's or status light's colour is the red its lamps at positions show,
// and green where its green lamps stand, beside them, or with them when not
// given. An aim light's reach is the stretch of the deck, in x, that it is lit
// for (Deck.aim). A deck flood's wash is which two of its lamps the engine
// lights the deck from, the place each is aimed at, and how far to each side
// of that its light reaches, in radians, where not the engine's own
export interface Lights {
  positions: Point[]
  colour: string
  kind: string
  green?: Point[]
  reach?: Plan
  wash?: { from: Point; aim: Point; spread?: number }[]
}

// A vehicle parked on the deck as the flight core collides with it: its
// kind, its footprint in the ship's plan and the height of its top over the
// waterline
interface Vehicle {
  kind: string
  outline: Plan[]
  top: number
}

// A rigged part of the model (the plan's contract): it slides along its axis or
// turns about it, by what its drive sets through its keys, [input, output]
// pairs read piecewise linearly; at rest it stands as the model is built. One
// that follows another joint takes that joint's value as its input (a blast
// deflector's struts follow its panel)
export interface Joint {
  motion: string
  axis: Point
  drive: string
  keys: [number, number][]
  follows?: string
  rate?: number // what goes round without end: turns a minute at her best speed
  pace?: number // a rudder or a fin: degrees a second
}

export interface Layout {
  deck: number // the deck's height over the waterline
  outline: Plan[] // what a wheel stands on: the deck with its elevators' platforms (surface)
  catapults: {
    x: number
    z: number
    heading: number
    stroke: number
    speed: number
    deflector?: {
      x: number
      z: number
      width: number
      depth: number
      heading: number
    }
  }[]
  // wires: where each pendant crosses the landing line, in x; ends: where it
  // leaves its sheaves; span: the mean distance between them; ramp: the ramp
  // stripe's forward edge on the centreline, in x, aft of which the deck
  // rounds down to the stern; touchdown: where the hook is flown to, or a rolling
  // landing aimed, and slope the approach's angle to it, degrees
  landing: {
    line: [Plan, Plan]
    wires: number[]
    ends: [Point, Point][]
    span: number
    target: number
    ramp: number
    touchdown: Plan
    slope: number
  }
  ols: { x: number; z: number }
  lens: Lens
  lights: Record<string, Lights>
  parking?: { x: number; z: number; heading: number }
  vehicles: Vehicle[]
  joints: Record<string, Joint>
  // followers: each joint some others follow, and those joints, by name
  followers: Record<string, string[]>
  elevators: { aft: number; forward: number; side: number }[]
  texture: { x: [number, number]; z: [number, number] }
  waterline?: { stern: number; stem: number; sides: number[][] }
  draught?: number
  entrance?: number
  screws?: { lateral: number[]; diameter: number }
  hidden: string[] // nodes of the model the game never shows
  cells: Cell[]
  vents: Cell[]
  lids: Record<string, Pattern>
  radars: Radar[]
  regions: Region[] // the parts her damage is counted in
  mounts: Mount[]
  directors: Mount[]
  launchers: Launcher[]
  takeoff?: Takeoff
  spots?: Contract['spots']
  rolling?: Rolling
}

// Ship is a ship as the engine draws her, whatever she lacks: no landing area on a
// destroyer, no lens where nothing is flown down to wires
export interface Ship extends Omit<Layout, 'landing' | 'lens' | 'ols' | 'texture'> {
  landing: Layout['landing'] | null
  lens: Lens | null
  ols: Layout['ols'] | null
  texture: Layout['texture'] | null
  ramp?: Contract['ramp']
}

// followers groups the joints that follow another by the joint they follow,
// each group in name order
export function followers(joints: Record<string, Joint>): Record<string, string[]> {
  const out: Record<string, string[]> = {}
  for (const name of Object.keys(joints).sort()) {
    const leader = joints[name].follows
    if (leader) (out[leader] ??= []).push(name)
  }
  return out
}

// A blast deflector's joint: its keys are seconds into its raise against its
// angle, and a lowering runs back along them
const DEFLECTOR = /^catapult_\d+_deflector$/

// deflectors gives every blast deflector's joint value a number of seconds
// into its raise, through its keys, and each of its followers' through their
// own keys on that value: the pose the engine moves a deflector through
export function deflectors(ship: Ship, seconds: number): Record<string, number> {
  const out: Record<string, number> = {}
  for (const name of Object.keys(ship.joints).sort()) {
    if (!DEFLECTOR.test(name)) continue
    const angle = schedule(ship.joints[name].keys, seconds)
    out[name] = angle
    for (const follower of ship.followers[name] ?? []) out[follower] = schedule(ship.joints[follower].keys, angle)
  }
  return out
}

// raising is how many seconds the slowest blast deflector takes to rise: its
// keys' last input (0 on a ship without any)
export function raising(ship: Ship): number {
  let most = 0
  for (const [name, joint] of Object.entries(ship.joints))
    if (DEFLECTOR.test(name) && joint.keys.length) most = Math.max(most, joint.keys[joint.keys.length - 1][0])
  return most
}

// meatball is what the lens shows an eye at a point in the ship's frame, as
// the game draws it for the pilot's (engine.ts update_ols): its datum lights
// lit to an eye astern of the touchdown, within 7 km and 40° either side of
// the approach; and on an approach (40 m to 5 km out, above the deck) the
// ball's height on the cell column, from the hook's deviation off the 3.5°
// glideslope to the touchdown (the hook 4 m under the eye and 9 m aft): 0.8°
// takes it to the column's end, and it turns red 0.7° low. The touchdown is
// halfway between the wire before the target and the target, on the landing
// line. Its cut lights stay dark: the LSO lights them only for signals given
// without the radio (LSO NATOPS 4.2.4 and 6.4: under EMCON or to a jet without
// one, his control at the ball call and power; the bingo with the wave-off
// lights), and the game's LSO talks
export function meatball(
  ship: Layout,
  eye: Point
): { lit: boolean; ball: { height: number; low: boolean } | null } {
  const lens = ship.lens
  const [aft, forward] = ship.landing.line
  const [x, z] = ship.landing.touchdown
  const length = Math.hypot(aft[0] - forward[0], aft[1] - forward[1])
  const [ax, az] = [
    (aft[0] - forward[0]) / length,
    (aft[1] - forward[1]) / length,
  ]
  const [rx, rz] = [eye[0] - x, eye[2] - z]
  const seen = view(rx * ax + rz * az, -rx * az + rz * ax, eye[1] - ship.deck)
  const travel = (lens.cells * lens.pitch) / 2
  return {
    lit: seen.lit,
    ball: seen.ball && {
      height: lens.position[1] + seen.ball.share * travel,
      low: seen.ball.low,
    },
  }
}

// HOOK is where the F/A-18C's tailhook's point rides from the jet's position,
// its centre of gravity, metres, on-speed in the groove: the meatball flies the
// hook onto the wire, and every reader of the lens (the drawn ball, the
// needles, the LSO) measures from that position. Another jet's is in its sheet
// (airframes.ts claw), and the lens is set for the jet that flies it, as a
// ship's is for each type she recovers. It
// is the flight core's hook, the one the wires catch: the points file's
// pivot (fa18c.json hook) and its length hung 60° below the fuselage
// (carrier.go hook), at the 5° of pitch on-speed AOA flies down the slope.
// Taken at 4 m under and 9 m aft, the hook rode 1.5 m over the slope on a
// centred ball and met the deck past the 3-wire.
export const HOOK: Ride = { below: 2.7, aft: 5.5 }
export interface Ride {
  below: number
  aft: number
}
// SLOPE is the lens's glideslope to the touchdown, degrees.
const SLOPE = 3.5

// glide is the hook's deviation off the glideslope to the touchdown, degrees,
// high positive, for an eye `above` the deck and `along` astern of the
// touchdown, metres, in a jet whose hook rides at `hook`.
export function glide(above: number, along: number, hook: Ride = HOOK): number {
  return (Math.atan2(above - hook.below, Math.max(along + hook.aft, 1)) * 180) / Math.PI - SLOPE
}

// view is what the lens shows an eye `along` astern of the touchdown, `across`
// the approach from it and `above` the deck, metres: its datum lights lit
// within 7 km and 40° either side of the approach; and on an approach, 40 m to
// 5 km out and above the deck, the ball's place on its column from -1 at the
// foot to 1 at the head, and whether it shows red.
export function view(
  along: number,
  across: number,
  above: number,
  hook: Ride = HOOK
): { lit: boolean; ball: { share: number; low: boolean } | null } {
  const distance = Math.hypot(along, across)
  const lit = along > 10 && distance < 7000 && Math.abs(across) < along * Math.tan((40 * Math.PI) / 180)
  if (distance <= 40 || distance >= 5000 || along <= 40 || above <= 0) return { lit, ball: null }
  const deviation = glide(above, along, hook)
  return { lit, ball: { share: Math.max(-1, Math.min(1, deviation / 0.8)), low: deviation < -0.7 } }
}

// The deck as the ship's lights show it: dark from dusk to dawn (the game's
// night); closed while she turns, or steams away from the wind, and takes no
// one; and aboard, where the player's jet stands on her deck in her frame
// (x, z), or null
export interface Deck {
  dark: boolean
  closed: boolean
  aboard: Plan | null
  dead?: boolean // the ship has no power for a light
  eye?: Point // the pilot's eye in her frame, its height over her waterline
  aim?: number // where along her the path of a rolling landing meets the deck as she lies (aim), in x
}

// LANDING is the landing area's half-width: its outer edge stripes' outer
// edges, 40 ft either side of the centreline (NAVAIR 51-50AAA-2 WP 006 04,
// which the Ford's measured stripes match within 3 cm)
const LANDING = 12.192

// foul is whether the deck is foul (CV NATOPS 00-80T-105, 2004, 5.5): closed,
// or the player's jet in the landing area, within its half-width of the
// landing line and between the line's ends
export function foul(ship: Pick<Ship, 'landing'>, deck: Deck): boolean {
  if (deck.closed) return true
  if (!deck.aboard || !ship.landing) return false
  const [[ax, az], [bx, bz]] = ship.landing.line
  const length = Math.hypot(bx - ax, bz - az)
  const [ux, uz] = [(bx - ax) / length, (bz - az) / length]
  const [rx, rz] = [deck.aboard[0] - ax, deck.aboard[1] - az]
  const along = rx * ux + rz * uz
  return along >= 0 && along <= length && Math.abs(rz * ux - rx * uz) <= LANDING
}

// lit is the colour a group of the ship's lights shows for the deck, or null
// while it is out (CV NATOPS 00-80T-105, 2004, and LSO NATOPS 00-80T-104):
// - recovery, the landing area's lights, the drop line and the elevators'
//   edges: at night while the deck is open, out while it is closed (the
//   closed-deck signal, Figure 5-9), lit while it is only foul (5.5)
// - outline, the blue deck-edge lights, and navigation: all night
// - flood, the island's floods: at night while the player's jet is aboard,
//   work lights doused for the flight operations around it
// - beacon, the island's rotating beacons, and status, the deck status
//   lights: day and night, green for a clear deck and red for a foul one.
//   PriFly turns the beacons green to clear a launch (4.2) and the deck is
//   foul while they are red (5.5); the arresting gear officer sets the status
//   lights (LSO NATOPS 6.4.1)
// - lane, the runway's lights in a rolling landing's row: at night while the
//   player's jet is aboard, for its takeoff, and out for a landing, which that
//   row's own lights guide
// - aim, that row's lights: day and night while the deck is open, to a jet
//   coming from astern: those the path down meets, and the two that end the row
// - indicator, a glide path indicator: the same, over the half circle astern:
//   green on the path, amber above it and red below
export function lit(lights: Lights, ship: Pick<Ship, 'landing'>, deck: Deck): string | null {
  if (deck.dead) return null
  switch (lights.kind) {
    case 'recovery':
      return deck.dark && !deck.closed ? lights.colour : null
    case 'outline':
    case 'navigation':
      return deck.dark ? lights.colour : null
    case 'flood':
      return deck.dark && deck.aboard ? lights.colour : null
    case 'beacon':
    case 'status':
      return foul(ship, deck) ? lights.colour : 'green'
    case 'lane':
      return deck.dark && !deck.closed && deck.aboard ? lights.colour : null
    case 'aim':
    case 'indicator':
      return deck.closed || deck.aboard || !deck.eye ? null : guiding(lights, deck.eye, deck.aim ?? NaN)
  }
  return null
}

// GUIDE is how far a landing's lights are seen, metres, and INDICATOR a glide
// path indicator's path, half the depth of its green and the top of its beam,
// degrees: guesses, no public source giving any. The path is the usual one of a
// helicopter's, which these are for
const GUIDE = 9000
const INDICATOR = { path: 3, half: 0.5, top: 8 }

// guiding is what an aim light or a glide path indicator shows an eye astern
// of it, or null
function guiding(lights: Lights, eye: Point, aim: number): string | null {
  const [x, y, z] = lights.positions[0]
  const range = Math.hypot(eye[0] - x, eye[2] - z)
  if (eye[0] >= x || eye[1] <= y || range > GUIDE) return null
  if (lights.kind === 'aim') return lights.reach && aim >= lights.reach[0] && aim <= lights.reach[1] ? lights.colour : null
  const angle = (Math.atan2(eye[1] - y, range) * 180) / Math.PI
  if (angle > INDICATOR.top) return null
  return angle > INDICATOR.path + INDICATOR.half ? 'amber' : angle < INDICATOR.path - INDICATOR.half ? 'red' : 'green'
}

// aim is where along her the path of a rolling landing meets the deck, in x. The
// path stays where it is over the sea, down to the aim on a level deck, as the
// deck sinks, trims by the bow and lists to starboard under it (condition.ts
// lies): a deck that has sunk is met further forward (the array's patent, US 8669883)
export function aim({ aim: [x, z], angle }: Rolling, { sink, trim, list }: { sink: number; trim: number; list: number }): number {
  const slope = Math.tan((angle * Math.PI) / 180)
  return (slope * x + sink + list * z) / (slope - trim)
}

// lamps is a ship's lights as the engine lights them: the file's groups, and the
// lights a deck without wires is landed on by. Each pair of a rolling landing's
// row is a group of its own, lit alone where the path meets the deck within a
// quarter of their spacing of it and with its neighbour between the two (the
// patent's figure 7); the runway's own lights in that row leave the runway's
// group for one of theirs (row). No source gives a colour: white, as the runway's
function lamps(c: Any): Record<string, Lights> {
  const out: Record<string, Lights> = { ...c.lights }
  const row = c.rolling?.lights ?? []
  const held = (p: Point) => row.some((l) => Math.hypot(l.position[0] - p[0], l.position[2] - p[2]) < 0.05)
  if (row.length && out.runway) {
    const { positions } = out.runway
    out.row = { ...out.runway, positions: positions.filter(held), kind: 'lane' }
    out.runway = { ...out.runway, positions: positions.filter((p) => !held(p)) }
  }
  const places = (limit: boolean) => [...new Set(row.filter((l) => !!l.limit === limit).map((l) => l.position[0]))].sort((a, b) => a - b)
  const pair = (x: number) => ({ positions: row.filter((l) => l.position[0] === x).map((l) => l.position), colour: 'white', kind: 'aim' })
  places(true).forEach((x, i) => (out[`limit_${i + 1}`] = { ...pair(x), reach: [-Infinity, Infinity] }))
  places(false).forEach((x, i, all) => {
    const reach: Plan = [i ? x - 0.75 * (x - all[i - 1]) : -Infinity, i < all.length - 1 ? x + 0.75 * (all[i + 1] - x) : Infinity]
    out[`aim_${i + 1}`] = { ...pair(x), reach }
  })
  for (const { name, position } of c.indicators ?? []) out[name] = { positions: [position], colour: 'green', kind: 'indicator' }
  return out
}

// starts is where a jet starts from aboard and its heading in degrees, positive
// to port: on the catapults, its nose wheel at each, or for one without a hook on
// a ship with takeoff runs, itself (its origin) at each run's place on their line
export function starts(ship: Pick<Ship, 'catapults' | 'takeoff'>, hook: boolean): { x: number; z: number; heading: number }[] {
  if (hook || !ship.takeoff) return ship.catapults
  const { line } = ship.takeoff
  const [[ax, az], [bx, bz]] = line
  const heading = (Math.atan2(az - bz, bx - ax) * 180) / Math.PI
  return ship.takeoff.starts.map(({ x }) => ({ x, z: along(line, x), heading }))
}

// STATIONS is how many stations the waterline is given at, stern to stem: the
// wake's limit (wake.ts HULL)
export const STATIONS = 42

// crossing is where the segment a-b crosses the line through p and q, in x
function crossing(a: Plan, b: Plan, p: Plan, q: Plan): number {
  const dx = q[0] - p[0]
  const dz = q[1] - p[1]
  const side = (s: Plan) => (s[0] - p[0]) * dz - (s[1] - p[1]) * dx
  const t = side(a) / (side(a) - side(b))
  return a[0] + (b[0] - a[0]) * t
}

// half is the waterline's half-breadth at x, piecewise linear between its
// stations and nothing past its ends
function half(stations: Plan[], x: number): number {
  if (x <= stations[0][0] || x >= stations[stations.length - 1][0]) {
    const end =
      x <= stations[0][0] ? stations[0] : stations[stations.length - 1]
    return x === end[0] ? end[1] : 0
  }
  for (let i = 1; i < stations.length; i++) {
    const [x0, h0] = stations[i - 1]
    const [x1, h1] = stations[i]
    if (x <= x1) return h0 + ((h1 - h0) * (x - x0)) / (x1 - x0)
  }
  return 0
}

// missing names what a ship file lacks of what the engine draws the ship
// from, each section she has complete: the housed lens, the ramp, each wire's
// two ends, and each catapult's shuttle and blast deflector joints. A whole one
// (layout's) lacks the lens and the landing area too when they are not there
export function missing(c: Any, whole = true): string[] {
  const out: string[] = []
  if (c.lens ? !c.lens.lights : whole) out.push('lens')
  else if (c.lens && c.lens.housed !== true) out.push('lens.housed')
  if (c.landing ? typeof c.landing.ramp !== 'number' : whole) out.push('landing.ramp')
  c.landing?.wires.forEach((w, i) => {
    if (!Array.isArray(w.ends) || w.ends.length !== 2) out.push(`landing.wires[${i}].ends`)
  })
  c.catapults?.forEach((_, i) => {
    for (const part of ['shuttle', 'deflector']) {
      const name = `catapult_${i + 1}_${part}`
      if (!c.joints?.[name]) out.push(`joints.${name}`)
    }
  })
  return out
}

// surface is what a wheel stands on, in plan: the deck's outline with each
// elevator's platform joined into it. The ship file's outline leaves the
// platforms out, as the model builds each one as a part of its own, so the
// outline is notched where each one stands, its two inboard corners two of the
// notch's corners; the platforms stand at deck level (none is driven down), and
// a jet taxiing onto one must not fall through it. The two inboard corners give
// way to the platform's other corners, in order around its outboard side, which
// closes the notch and the narrow gap between the platform and its well's sides. A platform that
// does not close a notch so is refused, rather than leaving a hole in the deck.
// The ship file writes a corner the deck and a platform share as one pair of
// numbers, so a shared corner is the same numbers
export function surface(outline: Plan[], elevators: NonNullable<Contract['elevators']>): Plan[] {
  const same = (p: Plan, q: Plan) => p[0] === q[0] && p[1] === q[1]
  const adjacent = (i: number, j: number, n: number) => (i - j + n) % n === 1 || (j - i + n) % n === 1
  let out = [...outline]
  for (const e of elevators) {
    const m = e.outline.length
    const inboard = [...e.outline].sort((a, b) => Math.abs(a[1]) - Math.abs(b[1])).slice(0, 2)
    const on = inboard.map((q) => e.outline.indexOf(q))
    const at = inboard.map((q) => out.findIndex((p) => same(p, q)))
    if (!adjacent(on[0], on[1], m) || at.some((i) => i < 0) || !adjacent(at[0], at[1], out.length))
      throw new Error(`elevator ${e.number}'s platform does not close a notch in the deck's outline`)
    // i the inboard corner the deck's outline reaches first, j the other: the
    // platform's other corners, walked from i away from j, take their place
    const [i, j] = (at[0] + 1) % out.length === at[1] ? [0, 1] : [1, 0]
    const step = (on[i] + 1) % m === on[j] ? m - 1 : 1
    const around: Plan[] = []
    for (let k = (on[i] + step) % m; k !== on[j]; k = (k + step) % m) around.push(e.outline[k])
    if (at[j] === at[i] + 1) out.splice(at[i], 2, ...around)
    else {
      out.splice(at[i], 1, ...around) // the outline ends at i and begins at j
      out.shift()
    }
    out = out.filter((p, n, all) => !same(p, all[(n + all.length - 1) % all.length]))
  }
  return out
}

// along is a line's lateral at x
function along([p, q]: [Plan, Plan], x: number): number {
  return p[1] + ((q[1] - p[1]) * (x - p[0])) / (q[0] - p[0])
}

// approach is a ship's landing area: her wires' - the touchdown halfway between
// the wire before the target and the target, on the landing line, so that the
// hook drags into the target, NATOPS's rule for a four-wire deck (halfway
// between the 2 and 3) carried to three - or, without any, a rolling landing's
// lane, aimed where its lights stand
function approach(c: Any): Layout['landing'] | null {
  if (c.landing) {
    const [p, q] = c.landing.line
    const { ramp, target } = c.landing
    const ends = c.landing.wires.map((w) => w.ends)
    const wires = ends.map(([a, b]) => crossing([a[0], a[2]], [b[0], b[2]], p, q))
    const x = target > 1 ? (wires[target - 2] + wires[target - 1]) / 2 : wires[0]
    const span = ends.reduce((sum, [a, b]) => sum + Math.hypot(b[0] - a[0], b[2] - a[2]), 0) / Math.max(ends.length, 1)
    return { line: c.landing.line, wires, ends, span, target, ramp, touchdown: [x, along(c.landing.line, x)], slope: SLOPE }
  }
  if (!c.rolling) return null
  const { line, aim, angle } = c.rolling
  return { line, wires: [], ends: [], span: 0, target: 0, ramp: line[0][0], touchdown: aim, slope: angle }
}

// layout reads a contract ship file, refusing one that lacks what the engine
// draws a ship jets are caught on from (missing)
export function layout(c: Contract): Layout {
  const absent = missing(c)
  if (absent.length) throw new Error('the ship file lacks ' + absent.join(', '))
  return read(c) as Layout
}

// read reads any ship's file, with whatever sections she has, refusing one of
// which a section is incomplete (missing)
export function read(c: Any): Ship {
  const absent = missing(c, false)
  if (absent.length) throw new Error('the ship file lacks ' + absent.join(', '))
  const elevators = c.elevators ?? []
  const joints = c.joints ?? {}
  const out: Ship = {
    deck: typeof c.deck.height === 'number' ? c.deck.height : Math.max(...c.deck.height.map(([, y]) => y)), // where it stands highest, as the core counts it (fleet.go)
    outline: surface(c.deck.outline, elevators),
    catapults: (c.catapults ?? []).map((cat) => ({
      x: cat.x,
      z: cat.z,
      heading: cat.heading,
      stroke: cat.stroke,
      speed: cat.speed,
      ...(cat.deflector ? { deflector: cat.deflector } : {}),
    })),
    landing: approach(c),
    ols: c.lens ? { x: c.lens.position[0], z: c.lens.position[2] } : null,
    elevators: elevators.map((e) => {
      // the platform's outboard side, along the deck's edge: its two points
      // furthest from the centreline
      const outboard = [...e.outline]
        .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
        .slice(0, 2)
      return {
        aft: Math.min(outboard[0][0], outboard[1][0]),
        forward: Math.max(outboard[0][0], outboard[1][0]),
        side: e.side === 'port' ? -1 : 1,
      }
    }),
    texture: c.texture ? { x: c.texture.x, z: c.texture.z } : null,
    lens: c.lens ?? null,
    lights: lamps(c),
    vehicles: c.vehicles ?? [],
    ...(c.parking ? { parking: c.parking } : {}),
    joints,
    followers: followers(joints),
    hidden: c.hidden ?? [],
    cells: c.cells ?? [],
    vents: c.vents ?? [],
    lids: c.lids ?? {},
    radars: c.radars ?? [],
    regions: c.regions ?? [],
    mounts: c.mounts ?? [],
    directors: c.directors ?? [],
    launchers: c.launchers ?? [],
    ...(c.takeoff ? { takeoff: c.takeoff } : {}),
    ...(c.rolling ? { rolling: c.rolling } : {}),
    ...(c.spots ? { spots: c.spots } : {}),
    ...(c.ramp ? { ramp: c.ramp } : {}),
  }
  if (c.hull) {
    const w = c.hull.waterline
    // the stations end short of the stem, where the breadth closes to nothing
    const stations = [...w.half].sort((a, b) => a[0] - b[0])
    if (stations[stations.length - 1][0] < w.stem) stations.push([w.stem, 0])
    out.waterline = {
      stern: w.stern,
      stem: w.stem,
      sides: Array.from({ length: STATIONS }, (_, i) => {
        const h = half(
          stations,
          w.stern + ((w.stem - w.stern) * i) / (STATIONS - 1)
        )
        return [-h, h]
      }),
    }
    out.draught = c.hull.draught
    out.entrance = c.hull.entrance
    if (c.hull.screws)
      out.screws = { ...c.hull.screws, lateral: [...new Set(c.hull.screws.lateral.map(Math.abs))] } // some files write both sides, some one
  }
  return out
}

// The offset that stands each catapult control station up (its slide at its
// last key), by node name, for a view that shows them raised rather than
// stowed under the deck
export function stations(joints: Record<string, Joint>): Record<string, Point> {
  const out: Record<string, Point> = {}
  for (const [name, j] of Object.entries(joints)) {
    if (!name.startsWith('catapult_console_') || j.motion !== 'slide' || !j.keys.length) continue
    const top = j.keys[j.keys.length - 1][1]
    out[name] = [j.axis[0] * top, j.axis[1] * top, j.axis[2] * top]
  }
  return out
}
