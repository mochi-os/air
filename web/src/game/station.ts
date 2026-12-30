// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the engine and an aircraft's cockpit tell each other (claude/plans/air-j20.md,
// Groundwork 6 and 7). An aircraft's entry in engine.ts AIRCRAFT_MODELS carries a
// Cockpit; several may share one. The engine draws its model from the pilot's seat,
// tells it each frame how the jet stands (Flight), and hands it the controls every
// jet has (Game). The cockpit owns the rest: what its displays, head-up display and
// helmet show, what its keys do, which lamps are lit and the words they use. The
// radar, the weapons, the navigation and the systems stay the engine's.
//
// Everything is metric and in radians, whatever the jet's own dials read. Every
// heading, track and bearing is true, clockwise from north, but those said to be off
// the nose; a compass reads each less Flight.variation.

import type { MessageDescriptor } from '@lingui/core'
import type { Heard } from './cabin'
import type { Points } from './cockpit'
import type { Own, Pod, Sight, World } from './pod'
import type { Alarm, Cabin } from './rotorcraft'

// ---- the language ----

// Language is one a cockpit is lettered in. A legend in a points file has its
// English as `text`, and beside it under the language's name what that says.
export type Language = 'english' | 'chinese' | 'russian'

// spoken is the language a cockpit is shown in: its own, the first of its list,
// unless the pilot asks for English and it has it.
export function spoken(languages: readonly Language[], english: boolean): Language {
  return english && languages.includes('english') ? 'english' : (languages[0] ?? 'english')
}

// lettered is a cockpit's legends in one language. What has no word there (a digit,
// a mark, a name that stays) keeps its text.
export function lettered<T extends { text: string }>(legends: readonly T[], language: Language): T[] {
  return legends.map((legend) => {
    const words = language === 'english' ? undefined : (legend as Record<string, unknown>)[language]
    return typeof words === 'string' && words ? { ...legend, text: words } : legend
  })
}

// ---- how the jet stands ----

export interface Vector { x: number; y: number; z: number }
// Attitude is three unit vectors in the world: x east, y up, z south.
export interface Attitude { forward: Vector; right: Vector; up: Vector }

export type Kind = 'friend' | 'unknown' | 'hostile'

// SCANS are the radar's modes: a search, a search that keeps files of what it finds,
// one target alone, close combat's, which locks the first thing in it, and the
// ground's.
export const SCANS = ['search', 'track', 'single', 'close', 'ground'] as const
export type Scan = (typeof SCANS)[number]

// CAUTIONS are every name Flight.cautions can carry, by what is wrong and not by any
// jet's own words: a cockpit's test can hold that each is worded, and a jet without
// the thing leaves it out.
export const CAUTIONS = [
  'engine_fire_left', 'engine_fire_right', 'fuel_fire', 'flameout_left', 'flameout_right', 'engine_left', 'engine_right',
  'generator_left', 'generator_right', 'generators', 'battery', 'bleed_left', 'bleed_right', 'accumulator_auxiliary', 'accumulator_brake',
  'fuel_low', 'fuel_bingo', 'fuel_home', 'fuel_leak', 'flight_controls', 'mechanical', 'structure', 'gear_nose', 'gear_left', 'gear_right',
  'wing_unlocked', 'canopy', 'probe', 'brake_parking', 'antiskid', 'seat', 'autopilot', 'computer_one', 'computer_two',
  'inertial', 'position', 'satellite', 'identification', 'helmet', 'countermeasures', 'lift',
] as const
export type Caution = (typeof CAUTIONS)[number]

// Contact is an aircraft or a thing on the ground that a sensor or the link holds.
export interface Contact {
  name: string // what Game.choose takes
  type: string // its catalogue name where the sensor knows it, or ""
  toward: Vector // unit, from the pilot's eye
  north: number // m from the jet
  east: number
  altitude: number // m
  heading: number
  speed: number // m/s
  range: number // m
  closure: number // m/s, + closing
  kind: Kind
  source: 'radar' | 'link' | 'infrared' // the first of them that has it
  infrared?: boolean // the infrared sensor sees it, whatever else does
  ranged?: boolean // false where only its direction is known, and range is a guess
  chosen: boolean // the one the weapons are pointed at
  ship?: boolean // a ship the radar holds while it works the sea
}

// Threat is a radar that the warning receiver hears.
export interface Threat {
  name: string
  letters: string // what an American receiver writes for it: its type's number, or letters
  bearing: number // off the nose, clockwise
  level: 'search' | 'lock' | 'launch'
  airborne: boolean
  place: { north: number; east: number } | null // m from the jet, once a sensor has worked it out
}

// Zone is where a shot at the chosen contact counts, m: from least to most, and
// within sure even if it turns away.
export interface Zone { least: number; sure: number; most: number }

export interface Weapon {
  name: string // its store code, or "gun"
  station: number // the one it goes from next, 0 for the gun
  count: number
  ready: boolean // a shot now would count
  toward: Vector | null // where its seeker looks, where the gun's rounds pass the target's range, or where a bomb let go now would land
  time: number | null // s a shot now would fly
}

// Round is one of the pilot's own missiles in flight.
export interface Round { name: string; time: number | null; own: boolean } // its store code; s to go; whether its own seeker has the target now

// Load is what a station carries: the rack, pylon or rail there by its own code, or
// "", and what hangs from it, a tank or a pod included. An empty rail has none.
export interface Load { station: number; fixture: string; name: string; count: number; jammed?: boolean } // jammed: a hit has jammed its rack, and what it holds leaves only with it

export interface Waypoint { number: number; name: string; north: number; east: number; altitude: number | null }

export interface Engine {
  speed: number // the core's share of its full speed
  fan: number // the fan's
  heat: number // C
  nozzle: number // 0 shut to 1 open
  oil: number // kPa
  flow: number // kg/s
  thrust: number // the share of full dry thrust, past 1 in reheat
  reheat: boolean
}

// Flight is how the jet stands: one object, filled afresh each frame, so a cockpit
// copies what it keeps.
export interface Flight {
  time: number // s of the game, for what flashes and what eases
  clock: number // s since midnight, UTC
  day: number // since 1 January 1970, UTC
  power: { battery: boolean; main: boolean } // what the battery alone keeps alive, and what needs a generator
  lights: { instrument: number; console: number; warning: number; night: boolean; test: boolean } // the knobs, 0 to 1

  body: Attitude // the jet's own line
  head: Attitude // the way the pilot looks
  path: Vector | null // unit: the way it goes through the world, the wind's drift in it; null where it stands still
  heading: number
  variation: number // + east: what a compass's north lies off the true one
  track: number // the way it goes over the ground
  pitch: number
  roll: number // + right wing down
  alpha: number
  slip: number // + nose left of the airflow
  side: number // g felt sideways, + pushed to starboard: a slip ball's
  position: { latitude: number; longitude: number; altitude: number } // degrees, and its true height above the sea, m
  grounded: boolean // weight on the wheels

  airspeed: number // m/s calibrated
  true: number // m/s through the air
  groundspeed: number // m/s
  mach: number
  climb: number // m/s
  acceleration: number // g along the path
  load: number // g
  most: number // g: the most and the least since they were last cleared
  least: number
  altitude: number // m, by the pressure set
  pressure: number // hPa set
  sea: number // hPa: the air's true pressure at the sea's level
  outside: number // C, the air's
  wind: { from: number; speed: number } // m/s
  radar: number | null // m above the ground; null where the altimeter reads none
  floor: number // m: the height above the ground it warns below
  weight: number // kg

  engines: Engine[] // port first
  throttles: number[] // each lever: 1 at full dry, 2 at full reheat
  fuel: { inside: number; capacity: number; outside: number; flow: number; joker: number; bingo: number; dump: boolean } // kg, kg/s
  hydraulics: number[] // each system's share of full pressure
  auxiliary: number // the auxiliary power unit's speed, 0 to 1, where it is ready
  cabin: number // m: the height its air is kept at
  stick: { right: number; aft: number; yaw: number } // -1 to 1, yaw the pedals', + right
  trim: { pitch: number; roll: number; yaw: number } // -1 to 1, + nose up, right wing down, nose right
  steering: boolean // the nosewheel's, engaged
  gear: number // 0 up to 1 down and locked
  drive: (name: string) => number // any moving part's setting, by its joint's drive ("bay.main", "surface.slat")

  autopilot: { on: boolean; throttle: boolean; altitude: number | null; heading: number | null; speed: number | null } // what it holds, m and m/s calibrated
  director: { pitch: number; roll: number } | null // from here to where the autopilot or the route wants the jet
  mode: 'navigation' | 'missile' | 'gun' | 'ground'
  armed: boolean
  weapon: Weapon | null
  zone: Zone | null
  loads: Load[]
  rounds: Round[] // soonest first
  gun: number // rounds left
  shots: { toward: Vector; range: number }[] // where the gun's rounds fired a moment ago are now, nearest first, m

  contacts: Contact[]
  target: Contact | null // the chosen one
  scan: { on: boolean; mode: Scan; half: number; middle: number; elevation: number; bars: number; sweep: number; tilt: number; range: number } | null // off the nose: half its width, its middle and the middle's height, and where the antenna points now, across and up; the range its picture is set to, m, which the range keys step. null for a jet without a radar
  cursor: { bearing: number; range: number } | null // off the nose; m
  threats: Threat[]
  countermeasures: { chaff: number; flares: number; jamming: boolean }

  route: Waypoint[]
  steer: { number: number; name: string; bearing: number; range: number; time: number | null; off: number; altitude: number | null } | null // to the waypoint steered to: m, s, m to starboard of the leg
  selected: { heading: number; course: number | null } // the heading marker, and the course set
  beacon: { bearing: number; range: number | null } | null // the ship's or the field's, where it is tuned and heard
  landing: { across: number; up: number } | null // how far the jet stands off the landing beam, radians, + right of it and above it
  radios: string[] // as set: a channel or a frequency
  code: string // the transponder's
  cautions: { name: Caution; level: 'warning' | 'caution' | 'advisory' }[]
  caution: boolean // the master caution's lamp
  alarm: '' | 'terrain' | 'missile' | 'gear' | 'stall' // the one that comes before all

  own: Readonly<Float64Array> | null // the flight core's state as it stands, by flight.ts STATE, for what one airframe alone keeps there; null while nothing is flown
}

// ---- what a cockpit is handed ----

// Wire ties a control to the game. read gives its drive from what the game holds (a
// position, or a smooth knob's 0 to 1), so that it shows the game's state whatever
// set it. set puts the game where a click or the wheel moved it; without read the
// control moves by itself and only tells the game where it went. press is a button's
// action, run as it is pushed in, and release as it comes up; pull the middle
// button's; act a control the game steps itself, +1 for the right button or a notch of
// the wheel away from the pilot. A knob without stops (`endless` in the points file)
// takes act, and goes on turning.
export interface Wire {
  read?: () => number
  set?: (value: number) => void
  press?: (value?: number) => void // the position it is pushed to, of one that goes two ways
  release?: () => void
  pull?: () => void
  act?: (way: number) => void
}

// Hold is what the autopilot can keep: the attitude, the heading marked, the pressure or
// the radar altitude, or the steering.
export type Hold = 'attitude' | 'select' | 'barometric' | 'radar' | 'coupled'

// Entry is what a number typed in a cockpit can set, and in what: a radio's MHz, the
// transponder's four digits, a channel, m, hPa, m/s or radians, kg, s.
export type Entry = 'radio_one' | 'radio_two' | 'code' | 'beacon' | 'landing' | 'timer' | 'floor' | 'bingo' | 'pressure' | 'heading' | 'course' | 'altitude' | 'speed'

export interface Game {
  type: string // which aircraft this is, by its catalogue name, for a cockpit that serves several
  // The controls the game has already, by the names the F/A-18C's joints give them
  // (engine.ts pit_wiring). A cockpit whose own switch runs its positions in another
  // order takes it through ordered.
  wires: Readonly<Record<string, Wire>>
  doors?: Wire // the weapon bay doors' switch, which the F/A-18C has none of: 0 keeps them shut, 1 leaves them to the rounds, 2 holds them open
  act: (action: string, way?: number) => void // a key's action, by its name in keys.ts ("mode.air", "gear"), and "radar.width", which has no key
  enter: (what: Entry, value: number) => boolean // false where it cannot be that
  clear: () => void // forgets the most and the least load
  hold: (mode: Hold | '') => void // has the autopilot take up a mode, or let go
  choose: (contact: string) => void // points the weapons at a contact
  select: (weapon: string) => void // a store code, or "gun"
  steer: (waypoint: number) => void
  ground: (latitude: number, longitude: number) => number | null // m above the sea; null where the world has none yet
  language: () => Language
  say: (phrase: string) => void // a voice's phrase: one of the cockpit's own sounds, or a voice alert by its message (voice.ts)
  // a targeting pod, stepped by the game while the station's own pod answers: its state, worked by pod.ts's verbs; what it
  // sees; its picture, a square, and whether that is of what it looks at now; a place of its as the navigation holds one;
  // and where the place steered to stands, null with none
  pod?: { state: Pod; world: World; picture: HTMLCanvasElement; ready: () => boolean; fix: (place: Vector) => { x: number; z: number; elevation: number }; steer: () => Vector | null }
  ring: (tone: string) => void // a tone: one of the cockpit's own sounds, or 'caution' or 'altitude' as the F/A-18C sounds them
}

// ordered is a wire worked by a switch whose positions stand in another order: order
// is, for each of the switch's own, the wire's. A position the wire has and the
// switch lacks shows as the switch's first.
export function ordered(wire: Wire, order: readonly number[]): Wire {
  const { read, set } = wire
  return {
    ...wire,
    ...(read && { read: () => Math.max(0, order.indexOf(Math.round(read()))) }),
    ...(set && { set: (value: number) => set(order[Math.min(order.length - 1, Math.max(0, Math.round(value)))]) }),
  }
}

// ---- what a cockpit gives back ----

export type Canvas = CanvasRenderingContext2D

// Face is what one display shows: a sheet of dots laid on the glass that the points
// file puts it on (cockpit.screens, or cockpit.dials for a round one).
export interface Face {
  glass: string
  width: number // dots; a round one's are square
  height: number
  round?: boolean // laid on a round glass of cockpit.dials
  reflective?: boolean // seen by the light that falls on it and the instrument lights, as a dial is, not by its own
  every?: number // s between drawings; each frame without it
  bright?: (flight: Flight) => number // 0 dark to 1; 1 without it. A dark one is not drawn, and a reflective one has none
  draw: (on: Canvas, flight: Flight) => void
  touch?: (x: number, y: number, phase: Touch, way: number) => void // in dots; way is the wheel's notches, + away from the pilot, or the button's, as Wire.act's
  parts?: readonly Part[] // laid on several small glasses, a piece of the sheet on each, and not on one named glass, which is then only what the face is called: keys that are little screens, drawn together
}
// Part is a piece of a sheet, in its dots from its top left, and the glass of
// cockpit.screens that shows it.
export interface Part { glass: string; x: number; y: number; width: number; height: number }
export type Touch = 'down' | 'move' | 'up' | 'wheel'

// Field is what a glass can show, as tangents of angles off its line: the jet's own
// for a head-up display, the head's for a helmet.
export interface Field { left: number; right: number; bottom: number; top: number }

// Pen writes on a collimated glass, in those tangents, x right and y up. size is the
// font's, of which a capital stands CAPITAL high, turn a rotation, anticlockwise, and
// wide how wide the letters are drawn, of the font's own.
export const CAPITAL = 0.7
export interface Pen {
  line: (x0: number, y0: number, x1: number, y1: number) => void
  path: (points: readonly number[]) => void // x and y in turn, joined
  ring: (x: number, y: number, radius: number) => void
  dot: (x: number, y: number, radius: number) => void
  text: (words: string, x: number, y: number, size: number, align: 'left' | 'center' | 'right', turn: number, wide?: number) => void
  fill?: (points: readonly number[]) => void // a shape, x and y of its corners in turn; not drawn where any lies off the glass
  ink?: (colour?: string) => void // what follows is in this colour, or without one in the display's own again
}

export interface Symbols {
  field: Field
  colour?: string // green without it
  font?: string // its letters', the F/A-18C's without it
  combiner?: false // the aircraft has none, and only the plain forward view draws it
  bright?: (flight: Flight) => number // 0 dark to 1; 1 without it. A dark one is not drawn
  // How the HUD view draws it larger than life, so that it reads there: about middle, a
  // tangent up its line, till its capitals, letter high, are large enough (seat.ts enlarged).
  // draw is told how many times, and brings what lies on the world in by as much. One that
  // fills the picture stands as high as it at every size and zoom.
  legible?: { letter: number; middle: number; fills?: boolean }
  draw: (on: Pen, flight: Flight, scale: number) => void
}

// Hands is what a cockpit does with the controls itself, read each frame: shares of
// full travel, up and to the right positive, in place of the pilot's where whole, else
// added to them, so none of either is a jet flown by hand. null leaves a control as it
// stands.
export interface Hands {
  pitch: number
  roll: number
  yaw: number
  whole: boolean
  engaged: boolean // its autopilot flies, for a view that shows none of its displays
  lever: number | null
  flap: number | null
  brake: number | null
  mixture: number | null // a piston engine's, 0 full rich to 1 cut off
  crank: boolean // the starter turns the first engine, with nothing asked of an auxiliary power unit or bleed air
  stop: boolean // holds the engines shut down, and leaves them free again once it is false
  idle?: boolean // a helicopter's twist grip or engine switch at idle: the governor lets go
  isolated?: boolean // its servos cut off from the pressure, as by the switch on the collective
  released?: boolean // its yaw load compensator let out: the pedals bear their whole load
}

// Carrier is what an aircraft asks of its targeting pod: what it sees from where it
// hangs, its switches (pod.ts Own), and whether a display shows its picture.
export type Carrier = Omit<Own, 'position' | 'forward' | 'up' | 'right'> & { sight: Sight; shown: boolean }

// Station is a cockpit in use, from the moment the pilot sits in it.
export interface Station {
  wires: Record<string, Wire> // by joint name; a control without one moves only itself
  faces: Face[]
  symbols?: Symbols // its head-up display, on its combiner and in the plain forward view
  visor?: Symbols // its helmet's, wherever the head turns
  lamps?: (flight: Flight) => Iterable<string> // those lit now, by their names in the points file
  step?: (flight: Flight, seconds: number) => void // once a frame before anything is drawn
  trim?: (pitch: number, roll: number) => { pitch: number; roll: number } // how its trim motors run for the pilot's switches, -1 to 1, nose up and right wing down positive; without it, as the switches say
  trimmed?: (flight: Flight) => { pitch: number; roll: number } // the trim it has set, where the F/A-18C's own words do not say: degrees nose up, and the roll's share of its travel
  safe?: () => boolean // true while a switch of its own keeps its gun from firing
  alarm?: () => Alarm | null // a tone that goes on for as long as its cause does (rotorcraft.ts), read after step
  cabin?: () => Cabin | null // what is heard inside it beside, the same
  hands?: () => Hands | null // read after step; a cockpit that has this flies by its own autopilot, and the game's stands aside
  pod?: () => Carrier | null // read each step of the world: the targeting pod it carries, null with none aboard
  // The hands' controls before the game's radar has them, each true where the cockpit took it. key is a key of the radar's
  // or the designator's as it goes down, by its name in keys.ts ("acquire", "radar.undesignate", "sensor.left",
  // "tdc.designate", "range.up"); slew the designator, -1 to 1 right and up, each frame, 0 and 0 with it let go.
  key?: (action: string) => boolean
  slew?: (x: number, y: number) => boolean
  hidden?: readonly string[] // nodes of its model that this aircraft has not
  heard?: () => Heard | null // read after step: what its motors and fans are heard doing, in a propeller's aircraft, in place of the F/A-18C's flap motors
  through?: () => boolean // read each frame: true while the helmet shows the pilot the world through the jet, when none of the jet is drawn in the cockpit view, only the symbols
}

// Cockpit is an aircraft's: its model and points file, the languages it is lettered
// in, its own first, and what starts it afresh for a flight.
export interface Cockpit {
  model: string
  points: Points
  languages: readonly Language[]
  sounds?: Readonly<Record<string, string>> // its own recordings, each address by the name Game.say or ring gives
  start: (game: Game) => Station
  offset?: number // how far forward of where its own file has it the cockpit stands in this jet, m: one cockpit serves jets whose models' origins differ
  glance?: number // how far above the head's line the pilot's eyes rest, degrees, minus below; without it, where they do in the F/A-18C
  warnings?: { fuel: number } // it gives its own, so the F/A-18C's tones, voices and BINGO stay silent: the fuel aboard, kg, at which its own says the tanks are low, for the views that show none of its displays
  names?: (control: string) => MessageDescriptor | undefined // what a control is called, by joint name, in the player's language, shown as the pointer rests on it; nothing is shown without it
}

// ---- help for those who write one ----

// tangents is where a direction in the world stands on a glass that looks along
// line, x right and y up; ahead false where it lies behind.
export function tangents(line: Attitude, toward: Vector): { x: number; y: number; ahead: boolean } {
  const dot = (a: Vector) => a.x * toward.x + a.y * toward.y + a.z * toward.z
  const deep = dot(line.forward)
  const over = Math.max(Math.abs(deep), 1e-9)
  return { x: dot(line.right) / over, y: dot(line.up) / over, ahead: deep > 1e-6 }
}

// trimmed is a line cut to a field, or null where none of it shows.
export function trimmed(field: Field, x0: number, y0: number, x1: number, y1: number): [number, number, number, number] | null {
  let from = 0, to = 1
  const dx = x1 - x0, dy = y1 - y0
  for (const [step, room] of [[-dx, x0 - field.left], [dx, field.right - x0], [-dy, y0 - field.bottom], [dy, field.top - y0]]) {
    if (step === 0) {
      if (room < 0) return null
    } else {
      const at = room / step
      if (step < 0) from = Math.max(from, at)
      else to = Math.min(to, at)
    }
  }
  return from > to ? null : [x0 + dx * from, y0 + dy * from, x0 + dx * to, y0 + dy * to]
}

// Sheet is where a glass lies on the picture: its line's place, css px, and the px
// of one tangent.
export interface Sheet { x: number; y: number; scale: number; turn?: number }
// Place is the same for a glass seen askew: where each of its tangents lies, css px.
export type Place = (x: number, y: number) => [number, number]

// pen writes on a canvas for a glass laid at sheet, every line cut to the field and
// nothing written whose middle lies outside it. turn is how far the glass stands
// turned on the picture, anticlockwise. On a glass seen askew a letter takes the size
// and the slope of the place it stands at.
export function pen(on: Canvas, field: Field, sheet: Sheet | Place, font: string): Pen {
  let place: Place
  if (typeof sheet === 'function') place = sheet
  else {
    const { x: left, y: top, scale, turn = 0 } = sheet
    const c = Math.cos(turn) * scale, s = Math.sin(turn) * scale
    place = (x, y) => [left + x * c - y * s, top - x * s - y * c]
  }
  const own = on.strokeStyle
  const inside = (x: number, y: number) => x >= field.left && x <= field.right && y >= field.bottom && y <= field.top
  const line = (x0: number, y0: number, x1: number, y1: number) => {
    const cut = trimmed(field, x0, y0, x1, y1)
    if (!cut) return
    on.beginPath()
    on.moveTo(...place(cut[0], cut[1]))
    on.lineTo(...place(cut[2], cut[3]))
    on.stroke()
  }
  return {
    line,
    path: (points) => {
      for (let k = 2; k + 1 < points.length; k += 2) line(points[k - 2], points[k - 1], points[k], points[k + 1])
    },
    ring: (x, y, radius) => {
      if (typeof sheet !== 'function' && inside(x - radius, y - radius) && inside(x + radius, y + radius)) {
        on.beginPath()
        on.arc(...place(x, y), radius * sheet.scale, 0, Math.PI * 2)
        on.stroke()
      } else {
        const sides = 48
        for (let k = 0; k < sides; k++) {
          const a = (k / sides) * Math.PI * 2, b = ((k + 1) / sides) * Math.PI * 2
          line(x + radius * Math.cos(a), y + radius * Math.sin(a), x + radius * Math.cos(b), y + radius * Math.sin(b))
        }
      }
    },
    dot: (x, y, radius) => {
      if (!inside(x, y)) return
      const [left, top] = place(x, y), [over, under] = place(x + radius, y)
      on.beginPath()
      on.arc(left, top, Math.hypot(over - left, under - top), 0, Math.PI * 2)
      on.fill()
    },
    text: (words, x, y, size, align, turn, wide = 1) => {
      if (!inside(x, y)) return
      const [left, top] = place(x, y)
      const [over, under] = place(x + size * Math.cos(turn), y + size * Math.sin(turn))
      const high = Math.hypot(over - left, under - top)
      if (!(high > 0)) return
      on.save()
      on.translate(left, top)
      on.rotate(Math.atan2(under - top, over - left))
      on.font = `${high}px ${font}`
      on.textAlign = align
      on.textBaseline = 'middle'
      if (wide !== 1) on.scale(wide, 1)
      on.fillText(words, 0, 0)
      on.restore()
    },
    fill: (points) => {
      for (let k = 0; k + 1 < points.length; k += 2) if (!inside(points[k], points[k + 1])) return
      on.beginPath()
      for (let k = 0; k + 1 < points.length; k += 2) k ? on.lineTo(...place(points[k], points[k + 1])) : on.moveTo(...place(points[k], points[k + 1]))
      on.fill()
    },
    ink: (colour) => {
      on.strokeStyle = on.fillStyle = colour ?? own
    },
  }
}
