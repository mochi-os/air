// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Typhoon's three head-down displays (claude/plans/air-typhoon.md, Decided
// 4): square glasses of 1024 by 1024 dots, each with seventeen keys round it, six
// down each side and five along the foot, that are small screens themselves and
// carry whatever the page gives them to do. The pages, their keys, colours and
// places follow the maker's cockpit simulator as airpower.at pictured it
// (ap_mhdd1 to 16 in tools/typhoon/references) and FlightGlobal's account of the
// real jet: attack at the left, the picture all round in the middle, height or
// the jet's own systems at the right. The pictures are 300 dots wide and say
// what stands where, not why, so what a key does is guessed from its words, and
// the fuel, defences, waypoint, radio and checklist pages, which no picture
// shows, are guessed whole in the others' manner.
//
// Pure: the engine says how the jet stands and gives a context for each glass and
// key, and press answers what a key asks of the jet.

import { box, lines, text, type Context } from './panorama'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILE = 1852

// SIZE is a glass's dots each way.
export const SIZE = 1024
const HALF = SIZE / 2
// PAGE is where a page lies on its glass, and its scale there. The glass stands
// behind its frame, which hides the glass's first 37 dots at the top from the
// highest seat, 47 at a corner, and 21 at the side nearer the pilot, 35 at its corner.
export const PAGE = { left: 18, top: 30, scale: 0.965 }
// paged is the place on its page of a dot on the glass.
export const paged = (x: number, y: number): [number, number] => [(x - PAGE.left) / PAGE.scale, (y - PAGE.top) / PAGE.scale]
// EDGE is how far past a page's sides a line is drawn that runs off the glass.
const EDGE = 40

export type Display = 'left' | 'middle' | 'right'
export const DISPLAYS: Display[] = ['left', 'middle', 'right']
export type Format = 'awareness' | 'situation' | 'attack' | 'elevation' | 'fuel' | 'engines' | 'hydraulics' | 'waypoints' | 'radios' | 'stores' | 'defences' | 'checklist' | 'power' | 'warnings' | 'repeater'
export const FORMATS: Format[] = ['awareness', 'situation', 'attack', 'elevation', 'fuel', 'engines', 'hydraulics', 'waypoints', 'radios', 'stores', 'defences', 'checklist', 'power', 'warnings', 'repeater']
export type Phase = 'standby' | 'takeoff' | 'navigation' | 'air' | 'landing'
export type Place = `${'left' | 'right'}_${1 | 2 | 3 | 4 | 5 | 6}` | `foot_${1 | 2 | 3 | 4 | 5}`

// Formats is what the pilot has made of the displays.
export interface Formats {
  phase: Phase
  shown: Record<Display, Format>
  before: Record<Display, Format> // what each showed last, for REV
  range: { awareness: number; attack: number; elevation: number } // nautical miles from the jet to the page's edge
  true: boolean // headings by true north
  north: boolean // the picture lies north up, or along the track
  land: boolean // the map under the picture
  rose: boolean // a compass round the jet
  airborne: boolean // tracks in the air
  surface: boolean // waypoints and route on the ground
  deviation: boolean // the bar that shows how far off the course the jet is
  tactical: boolean // the situation page shows tracks
  plan: boolean // the attack page as a plan, not a B-scope
  scope: boolean // the elevation page as a C-scope: height against bearing
  aged: boolean // tracks no sensor holds any more stay
  clean: boolean // tracks without their numbers
  consequences: boolean // the warnings page tells what follows, not what to do
  warning: number // which warning it is at
  list: number // which checklist
}

export interface Contact {
  name: string // what press answers with
  letter: string // what the jet calls it by
  north: number // m from the jet; for one not ranged, any distance that way
  east: number
  altitude: number // m
  heading: number // rad from north
  speed: number // m/s
  kind: 'friend' | 'unknown' | 'hostile'
  chosen: number // 1 for the one the weapons are pointed at, 2 and on for the next, 0 for none
  radar: boolean // what holds it
  infrared: boolean
  link: boolean
  ranged: boolean // its distance is known
  age: number // s since anything saw it
}
export interface Engine {
  fan: number // share of full speed, NL
  core: number // NH
  area: number // the nozzle's opening, AJ, a share
  heat: number // the turbine blades', TBT, C
  flow: number // kg/s
  reheat: number // 0 to 1
  lane: 1 | 2 // which half of its control unit runs it
  cowl: number // rad, the intake's lip
}
export interface Hydraulics {
  quantity: number // litres
  heat: number // C
  control: number // bar, to the flying controls
  utility: number // bar, to the rest
  manual: boolean // the valve between them left to the pilot
  open: boolean
}
export interface Warning { name: string; words: string; level: 'warning' | 'caution' | 'advisory' }
export interface State {
  clock: number // s since midnight, UTC
  heading: number // rad from true north
  variation: number // rad, + east
  track: number // rad from true north
  pitch: number // rad
  roll: number // rad, + right wing down
  airspeed: number // m/s calibrated
  groundspeed: number // m/s
  mach: number
  altitude: number // m
  climb: number // m/s
  cabin: number // m, the height its air stands at
  engines: [Engine, Engine]
  hydraulics: [Hydraulics, Hydraulics]
  fuel: { forward: number; rear: number; wings: [number, number]; outside: [number, number]; capacity: { forward: number; rear: number; wing: number; outside: number }; joker: number; bingo: number } // kg
  rounds: { station: number; name: string; count: number }[] // what hangs, by the drawn model's stations
  gun: number // rounds left
  weapon: string // the one selected, or ""
  armed: boolean
  defences: { chaff: number; flares: number; decoys: number; programme: 'manual' | 'automatic'; jamming: boolean; towed: boolean }
  threats: { bearing: number; words: string; state: 'search' | 'track' | 'missile'; near: number }[] // bearing off the nose, rad; near 0 far to 1 close
  radar: { on: boolean; velocity: boolean; automatic: boolean; azimuth: number; width: number; elevation: number; height: number } // rad off the nose and the horizon: the middle of what it sweeps and half its extent
  infrared: { on: boolean; left: number; right: number; up: number; down: number } // rad off the nose and the horizon
  cursor: { display: Display; x: number; y: number } | null // dots
  contacts: Contact[]
  route: { name: string; north: number; east: number; altitude: number; next: boolean }[] // m from the jet
  course: number // rad true, into the next waypoint
  land: { north: number; east: number }[][] // coasts and borders, m from the jet
  radios: { name: string; words: string }[]
  gear: number // 0 up to 1 down and locked
  parts: { canopy: number; ladder: boolean; brake: boolean; airbrake: number; probe: number; hook: number; ready: boolean; seat: boolean; align: number } // openings 0 to 1; ready: the flight controls' own test passed; align: s the inertial unit still needs
  warnings: Warning[]
}

// DEFAULTS is what each phase of flight brings up. Attack, awareness and
// elevation in the air and systems at the right otherwise are the accounts'; the
// rest is guessed.
export const DEFAULTS: Record<Phase, Record<Display, Format>> = {
  standby: { left: 'power', middle: 'situation', right: 'engines' },
  takeoff: { left: 'checklist', middle: 'situation', right: 'engines' },
  navigation: { left: 'attack', middle: 'awareness', right: 'fuel' },
  air: { left: 'attack', middle: 'awareness', right: 'elevation' },
  landing: { left: 'checklist', middle: 'situation', right: 'fuel' },
}

export function fresh(phase: Phase = 'navigation'): Formats {
  return {
    phase,
    shown: { ...DEFAULTS[phase] },
    before: { ...DEFAULTS[phase] },
    range: { awareness: 100, attack: 80, elevation: 80 },
    true: false, north: false, land: true, rose: false, airborne: true, surface: true, deviation: false, tactical: false,
    plan: false, scope: false, aged: false, clean: false, consequences: false, warning: 0, list: phase === 'landing' ? 1 : 0,
  }
}

// show brings a page up on a display.
export function show(f: Formats, display: Display, format: Format): void {
  if (f.shown[display] === format) return
  f.before[display] = f.shown[display]
  f.shown[display] = format
}
// enter is a phase's button: the three pages that go with it.
export function enter(f: Formats, phase: Phase): void {
  f.phase = phase
  for (const display of DISPLAYS) show(f, display, DEFAULTS[phase][display])
  f.list = phase === 'landing' ? 1 : phase === 'air' ? 2 : 0
}
// swap is a display change key: two displays trade pages.
export function swap(f: Formats, a: Display, b: Display): void {
  const page = f.shown[a]
  show(f, a, f.shown[b])
  show(f, b, page)
}
// scale is the rocker beside a display: nearer or farther by a factor of two.
const REACH = { awareness: [12.5, 400], attack: [10, 160], elevation: [10, 160] } as const
export function scale(f: Formats, display: Display, farther: boolean): void {
  const page = f.shown[display]
  const which = page === 'situation' ? 'awareness' : page
  if (which !== 'awareness' && which !== 'attack' && which !== 'elevation') return
  const [least, most] = REACH[which]
  f.range[which] = Math.max(least, Math.min(most, f.range[which] * (farther ? 2 : 0.5)))
}

// ---- what a warning asks and what follows from it (guessed throughout) ----

export interface Failure { also: string[]; actions: [string, string][]; mission: string; safety: string }
export const FAILURES: Record<string, Failure> = {
  fire: { also: ['ENG', 'GEN'], actions: [['THROTTLE', 'SHUT'], ['LP COCK', 'SHUT'], ['EXTINGUISHER', 'PRESS'], ['LAND', 'ASAP']], mission: 'ABORT', safety: 'ONE ENGINE ONLY' },
  flame: { also: ['ENG', 'GEN'], actions: [['THROTTLE', 'IDLE'], ['RELIGHT', 'BELOW 25 000 FT'], ['IF NOT LIT', 'LAND ASAP']], mission: 'ABORT', safety: 'ONE ENGINE ONLY' },
  engine: { also: [], actions: [['THROTTLE', 'IDLE'], ['TBT', 'CHECK'], ['LAND', 'ASAP']], mission: 'ABORT', safety: 'LESS THRUST' },
  hydraulics: { also: ['UTIL P', 'CONT P'], actions: [['ISOL', 'MAN CLSD'], ['AIRBRAKE', 'IN'], ['LAND', 'ASAP']], mission: 'ABORT', safety: 'RELATED TO SINGLE SYSTEM OPS' },
  controls: { also: ['FCS'], actions: [['SPEED', 'BELOW 300 KT'], ['FCS', 'RESET'], ['LAND', 'ASAP']], mission: 'ABORT', safety: 'GENTLE HANDLING' },
  leak: { also: ['FUEL'], actions: [['XFER', 'NORM'], ['FUEL', 'CHECK'], ['LAND', 'ASAP']], mission: 'ABORT', safety: 'WATCH FUEL' },
  fuel: { also: [], actions: [['THROTTLE', 'AS NEEDED'], ['LAND', 'ASAP']], mission: 'RETURN', safety: 'LITTLE FUEL' },
  radar: { also: [], actions: [['RADAR', 'OFF THEN ON'], ['IRST', 'ON']], mission: 'NO RADAR MISSILES', safety: 'NONE' },
  gear: { also: [], actions: [['SPEED', 'BELOW 250 KT'], ['GEAR', 'DOWN AGAIN'], ['EMGY GEAR', 'PULL']], mission: 'NONE', safety: 'NO LANDING YET' },
  canopy: { also: [], actions: [['CANOPY', 'SHUT'], ['SPEED', 'BELOW 250 KT']], mission: 'ABORT', safety: 'NO CABIN AIR' },
  cabin: { also: ['OXY'], actions: [['OXYGEN', '100'], ['HEIGHT', 'BELOW 10 000 FT']], mission: 'ABORT', safety: 'NO CABIN AIR' },
  electrics: { also: ['GEN'], actions: [['GEN', 'OFF THEN ON'], ['APU', 'START']], mission: 'REDUCED', safety: 'ONE GENERATOR ONLY' },
}
const UNKNOWN: Failure = { also: [], actions: [['SYSTEM', 'CHECK']], mission: 'NONE', safety: 'NONE' }

// ---- checklists: what the jet can see for itself ----

interface Item { words: string; answer: string; done: (s: State) => boolean }
export const LISTS: { title: string; items: Item[] }[] = [
  { title: 'TAKEOFF', items: [
    { words: 'CANOPY', answer: 'SHUT', done: (s) => s.parts.canopy <= 0 },
    { words: 'SEAT', answer: 'ARMED', done: (s) => s.parts.seat },
    { words: 'FCS', answer: 'READY', done: (s) => s.parts.ready },
    { words: 'INERTIAL', answer: 'ALIGNED', done: (s) => s.parts.align <= 0 },
    { words: 'AIRBRAKE', answer: 'IN', done: (s) => s.parts.airbrake <= 0 },
    { words: 'PROBE', answer: 'IN', done: (s) => s.parts.probe <= 0 },
    { words: 'HYD', answer: 'BOTH 280', done: (s) => s.hydraulics.every((h) => h.control > 250 && h.utility > 250) },
    { words: 'WARNINGS', answer: 'NONE', done: (s) => !s.warnings.some((w) => w.level !== 'advisory') },
    { words: 'PARK BRAKE', answer: 'OFF', done: (s) => !s.parts.brake },
  ] },
  { title: 'LANDING', items: [
    { words: 'MASS', answer: 'SAFE', done: (s) => !s.armed },
    { words: 'FUEL', answer: 'ABOVE BINGO', done: (s) => total(s) > s.fuel.bingo },
    { words: 'SPEED', answer: 'BELOW 250 KT', done: (s) => s.airspeed * KNOTS < 250 },
    { words: 'GEAR', answer: 'DOWN', done: (s) => s.gear >= 1 },
    { words: 'HYD', answer: 'BOTH 280', done: (s) => s.hydraulics.every((h) => h.control > 250 && h.utility > 250) },
    { words: 'PARK BRAKE', answer: 'OFF', done: (s) => !s.parts.brake },
    { words: 'HOOK', answer: 'UP', done: (s) => s.parts.hook <= 0 },
  ] },
  { title: 'COMBAT', items: [
    { words: 'MASS', answer: 'LIVE', done: (s) => s.armed },
    { words: 'RADAR', answer: 'ON', done: (s) => s.radar.on },
    { words: 'IRST', answer: 'ON', done: (s) => s.infrared.on },
    { words: 'DASS', answer: 'AUTO', done: (s) => s.defences.programme === 'automatic' },
    { words: 'WEAPON', answer: 'CHOSEN', done: (s) => s.weapon !== '' },
    { words: 'FUEL', answer: 'ABOVE JOKER', done: (s) => total(s) > s.fuel.joker },
  ] },
]

const total = (s: State) => s.fuel.forward + s.fuel.rear + s.fuel.wings[0] + s.fuel.wings[1] + s.fuel.outside[0] + s.fuel.outside[1]

// ---- keys ----

// Key is one soft key: a word or two, which of them is in force, with a line
// over and under it, and what it does. Words that only name what the key does
// have none in force.
export interface Key { words: string[]; on: number; act: string }
export type Keys = Partial<Record<Place, Key>>

const one = (word: string, act: string, on = false): Key => ({ words: [word], on: on ? 0 : -1, act })
const two = (first: string, second: string, act: string, on = -1): Key => ({ words: [first, second], on, act })

// systems is what the pages of the jet's own systems share: their foot, and the
// way back at the right.
function systems(page: Format): Keys {
  const go = (word: string, format: Format) => one(word, `show:${format}`, page === format)
  return {
    left_6: go('ELEV', 'elevation'),
    right_1: one('NORM', 'default'),
    right_2: go('DASS', 'defences'),
    right_5: go('HUD', 'repeater'),
    right_6: go('STOR', 'stores'),
    foot_1: go('FUEL', 'fuel'),
    foot_2: go('ENG', 'engines'),
    foot_3: go('HYD', 'hydraulics'),
    foot_4: go('WPT', 'waypoints'),
    foot_5: go('FREQ', 'radios'),
  }
}

// keys is what a display's keys say and do now.
export function keys(f: Formats, s: State, display: Display): Keys {
  const page = f.shown[display]
  const warned: Keys = s.warnings.some((w) => w.level !== 'advisory') ? { left_1: one('W', 'show:warnings') } : { left_1: one('CHKL', 'show:checklist') }
  switch (page) {
    case 'awareness':
      return {
        left_1: two('MAG', 'TRUE', 'true', f.true ? 1 : 0),
        left_2: two('TRK', 'NTH', 'north', f.north ? 1 : 0),
        left_3: one('COMP', 'rose', f.rose),
        left_4: two('MAP', 'TAC', 'land', f.land ? 0 : 1),
        left_5: two('AIR', 'OFF', 'airborne', f.airborne ? 0 : 1),
        right_1: one('DFLT', 'default'),
        right_2: one('DASS', 'show:defences'),
        right_4: one('REV', 'back'),
        right_5: two('A/C', 'GND', 'surface', f.surface ? 1 : 0),
        right_6: two('C/D', 'BALL', 'deviation', f.deviation ? 1 : -1),
        foot_4: one('WPT', 'show:waypoints'),
        foot_5: one('HSI', 'show:situation'),
      }
    case 'situation':
      return {
        left_1: two('MAG', 'TRUE', 'true', f.true ? 1 : 0),
        right_1: one('DFLT', 'default'),
        right_4: one('REV', 'back'),
        right_6: two('C/D', 'BALL', 'deviation', f.deviation ? 1 : -1),
        foot_3: two('NAV', 'TAC', 'tactical', f.tactical ? 1 : 0),
        foot_4: one('WPT', 'show:waypoints'),
        foot_5: one('HSI', 'show:awareness', true),
      }
    case 'attack':
      return {
        left_1: two('PPI', 'B-SP', 'plan', f.plan ? 0 : 1),
        left_3: two('TWS', 'VS', 'ask:velocity', s.radar.velocity ? 1 : 0),
        left_4: two('SCAN', 'AUTO', 'ask:scan', s.radar.automatic ? 1 : 0),
        right_1: one('DFLT', 'default'),
        right_2: one('REV', 'back'),
        right_3: two('AGE', 'AUTO', 'aged', f.aged ? 0 : 1),
        right_4: two('DCLT', 'NOR+', 'clean', f.clean ? 0 : 1),
        right_5: one('HUD', 'show:repeater'),
        right_6: one('ELEV', 'show:elevation'),
        foot_2: one('UNDO', 'ask:undo'),
        foot_3: one('VIS', 'ask:visual'),
      }
    case 'elevation':
      return {
        ...systems(page),
        ...warned,
        left_2: two('PROF', 'CSCP', 'scope', f.scope ? 1 : 0),
        left_4: two('IRST', 'OFF', 'ask:infrared', s.infrared.on ? 0 : 1),
        right_1: one('DFLT', 'default'),
        right_4: one('REV', 'back'),
      }
    case 'engines':
      return {
        ...systems(page),
        ...warned,
        left_4: two('L1', 'L2', 'ask:lane:left', s.engines[0].lane - 1),
        right_4: two('L1', 'L2', 'ask:lane:right', s.engines[1].lane - 1),
      }
    case 'hydraulics': {
      const list: Keys = { ...systems(page), ...warned }
      const [left, right] = s.hydraulics
      list.left_4 = two('AUTO', 'MAN', 'ask:manual:left', left.manual ? 1 : 0)
      list.right_4 = two('AUTO', 'MAN', 'ask:manual:right', right.manual ? 1 : 0)
      if (left.manual) list.left_3 = two('OPEN', 'CLSD', 'ask:valve:left', left.open ? 0 : 1)
      if (right.manual) list.right_3 = two('OPEN', 'CLSD', 'ask:valve:right', right.open ? 0 : 1)
      return list
    }
    case 'stores': {
      const list: Keys = { ...systems(page), ...warned }
      const places: Place[] = ['left_2', 'left_3', 'left_4', 'left_5', 'right_4']
      carried(s).slice(0, places.length).forEach((name, i) => (list[places[i]] = { words: SHORT[name] ?? [name.slice(0, 5)], on: name === s.weapon ? 0 : -1, act: `ask:weapon:${name}` }))
      list.right_3 = one('REV', 'back')
      return list
    }
    case 'defences':
      return {
        ...systems(page),
        ...warned,
        left_3: two('AUTO', 'MAN', 'ask:programme', s.defences.programme === 'automatic' ? 0 : 1),
        left_4: two('JAM', 'OFF', 'ask:jam', s.defences.jamming ? 0 : 1),
        left_5: two('TRD', 'OFF', 'ask:decoy', s.defences.towed ? 0 : 1),
        right_4: one('REV', 'back'),
      }
    case 'waypoints':
      return { ...systems(page), ...warned, left_3: one('NEXT', 'ask:waypoint:next'), left_4: one('LAST', 'ask:waypoint:last'), right_4: one('REV', 'back') }
    case 'checklist':
      return { ...systems(page), left_3: one('NEXT', 'list'), right_4: one('REV', 'back') }
    case 'warnings': {
      const list: Keys = {
        ...systems(page),
        left_1: one('W', 'back', true),
        left_2: two('PROC', 'CONS', 'consequences', f.consequences ? 1 : 0),
        left_5: one('CHKL', 'show:checklist'),
      }
      if (serious(s).length > 1) list.left_3 = one('NEXT', 'warning')
      return list
    }
    case 'power':
      return { ...systems(page), ...warned, foot_1: one('ATCK', 'show:attack') }
    case 'repeater':
      return { ...(display === 'left' ? {} : systems(page)), right_1: one('DFLT', 'default'), right_4: one('REV', 'back') }
    default:
      return { ...systems(page), ...warned, right_4: one('REV', 'back') }
  }
}

// press works a key and answers what it asks of the jet: "velocity", "scan",
// "undo", "visual", "infrared", "lane:SIDE", "manual:SIDE", "valve:SIDE",
// "weapon:NAME", "programme", "jam", "decoy", "waypoint:next" or
// "waypoint:last", or "" for one the display answers itself or a blank key.
export function press(f: Formats, s: State, display: Display, place: Place): string {
  const key = keys(f, s, display)[place]
  if (!key) return ''
  const at = key.act.indexOf(':'), act = at < 0 ? key.act : key.act.slice(0, at), rest = at < 0 ? '' : key.act.slice(at + 1)
  switch (act) {
    case 'ask':
      return rest
    case 'show':
      if (rest === 'warnings') f.warning = 0
      show(f, display, rest as Format)
      break
    case 'default':
      show(f, display, DEFAULTS[f.phase][display])
      break
    case 'back':
      show(f, display, f.before[display])
      break
    case 'list':
      f.list = (f.list + 1) % LISTS.length
      break
    case 'warning':
      f.warning = (f.warning + 1) % Math.max(1, serious(s).length)
      break
    default: {
      const flags = f as unknown as Record<string, boolean>
      flags[act] = !flags[act]
    }
  }
  return ''
}

// serious is the warnings that have a page, the worst first.
const serious = (s: State) => [...s.warnings.filter((w) => w.level === 'warning'), ...s.warnings.filter((w) => w.level === 'caution')]

// carried is the weapons aboard, each name once: by station, then the gun.
function carried(s: State): string[] {
  return [...new Set([...s.rounds.filter((r) => r.count > 0 && !TANKS.includes(r.name) && r.name !== POD).map((r) => r.name), ...(s.gun > 0 ? ['GUN'] : [])])]
}
const TANKS = ['1000L']
const POD = 'LDP' // the targeting pod, which is no weapon
// The jet's own words for what it carries: medium and short range air to air
// missiles (ap_mhdd3). The bomb's is a guess, no source showing one.
const KIND: Record<string, string> = { Meteor: 'MRAAM', 'AIM-120C': 'MRAAM', ASRAAM: 'SRAAM', 'Paveway IV': 'PWIV' }
const SHORT: Record<string, string[]> = { Meteor: ['METR'], 'AIM-120C': ['AMRM'], ASRAAM: ['ASRM'], 'Paveway IV': ['PWIV'], GUN: ['GUN'] }

// ---- drawing ----

export const C = {
  back: '#030405', white: '#f1f4f2', grid: '#2a25b4', blue: '#1417e0', pale: '#b9b6f2', green: '#16e41a', key: '#dcfa88', cyan: '#19f0ee',
  orange: '#f7a03c', red: '#ee1a1e', dark: '#101214', grey: '#6b7278', land: '#4a5a3c', sky: '#2f6fc4', ground: '#7a5230',
}
const LETTER = 34 // the height of the pages' words, dots

const words = (c: Context, said: string, x: number, y: number, colour: string = C.white, align: CanvasTextAlign = 'left', size = LETTER) => text(c, said, x, y, size, colour, align)
function ring(c: Context, x: number, y: number, radius: number, colour: string, from = 0, to = Math.PI * 2, width = 3): void {
  c.beginPath()
  c.arc(x, y, radius, from, to)
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
function fill(c: Context, points: readonly (readonly number[])[], colour: string): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fillStyle = colour
  c.fill()
}
// caption is words on a block of colour, as the warnings and stores are named.
function caption(c: Context, said: string, x: number, y: number, w: number, colour: string, ink: string = C.white, high = 44): void {
  c.fillStyle = colour
  c.fillRect(x, y - high / 2, w, high)
  words(c, said, x + w / 2, y + 1, ink, 'center', 32)
}

const whole = (v: number) => String(Math.round(v) + 0) // no "-0"
const digits = (v: number, width: number) => String(v).padStart(width, '0')
const tenth = (v: number) => {
  const said = v.toFixed(1) // i18n-format-ok: the jet's own display
  return said === '-0.0' ? '0.0' : said
}
const degrees = (v: number) => ((Math.round(v / D) % 360) + 360) % 360
const bearing = (v: number) => digits(degrees(v), 3)
const wrapped = (v: number) => Math.atan2(Math.sin(v), Math.cos(v))
const minutes = (time: number) => (time < 3600 ? `${Math.floor(time / 60)}:${digits(Math.floor(time) % 60, 2)}` : `${Math.floor(time / 3600)}H${digits(Math.floor(time / 60) % 60, 2)}`)
const thousands = (metres: number) => tenth((metres * FEET) / 1000)
// flow is what the engines burn together, kg/s.
const flow = (s: State) => s.engines[0].flow + s.engines[1].flow

// read is a true direction as the pilot asked to see it.
const read = (f: Formats, s: State, angle: number) => bearing(f.true ? angle : angle - s.variation)

// height writes a height as the jet does: thousands of feet, a point, hundreds,
// and the last two figures small, to ten feet.
function height(c: Context, metres: number, right: number, y: number, size = LETTER): void {
  const feet = Math.round((metres * FEET) / 10) * 10, figures = Math.abs(feet)
  words(c, 'FT', right, y + 3, C.white, 'right', size * 0.72)
  words(c, digits(figures % 100, 2), right - size * 1.05, y + 3, C.white, 'right', size * 0.72)
  words(c, `${feet < 0 ? '-' : ''}${Math.floor(figures / 1000)}.${Math.floor((figures % 1000) / 100)}`, right - size * 1.95, y, C.white, 'right', size)
}

// header is the line across the top of every picture of the world.
function header(c: Context, f: Formats, s: State, ground: boolean): void {
  words(c, `${whole(s.airspeed * KNOTS)}KT`, 104, 34)
  if (ground) words(c, `${whole(s.groundspeed * KNOTS)}GS`, 104, 76)
  words(c, `${read(f, s, s.heading)}°`, HALF, 34, C.white, 'center')
  if (f.true) words(c, 'T', HALF + 62, 34, C.white, 'center', 26)
  height(c, s.altitude, 1000, 34)
}

const COLOUR = { friend: C.green, unknown: C.orange, hostile: C.red } as const

// symbol is a track: its colour who it is, its shape what holds it (a square the
// radar, a circle the infrared sensor alone, a hexagon another jet's word over
// the link), its letter the jet's name for it, and a tail the way it flies, a
// minute long at the page's scale up to a point. A bar beneath says the infrared
// sensor has it as well as the radar. The accounts say colour, shape and content
// carry who and what; which is which is guessed.
function symbol(c: Context, t: Contact, x: number, y: number, way: number | null, clean: boolean): void {
  const colour = COLOUR[t.kind], first = t.chosen === 1, r = first ? 25 : 18
  if (way !== null) {
    const long = r + 16 + 26 * Math.min(1.6, t.speed / 340)
    lines(c, [[x + r * Math.sin(way), y - r * Math.cos(way)], [x + long * Math.sin(way), y - long * Math.cos(way)]], C.white, 3)
  }
  const six = [0, 60, 120, 180, 240, 300].map((a) => [x + 1.15 * r * Math.sin(a * D), y - 1.15 * r * Math.cos(a * D)])
  const four = [[x - r, y - r], [x + r, y - r], [x + r, y + r], [x - r, y + r]]
  if (t.radar) fill(c, four, colour)
  else if (t.infrared) {
    c.beginPath()
    c.arc(x, y, r * 1.1, 0, Math.PI * 2)
    c.fillStyle = colour
    c.fill()
  } else fill(c, six, colour)
  if (first) box(c, x - r - 5, y - r - 5, 2 * r + 10, 2 * r + 10, C.white, 4)
  else if (t.chosen > 0) box(c, x - r - 3, y - r - 3, 2 * r + 6, 2 * r + 6, C.grey, 4)
  else if (t.radar) lines(c, four, C.white, 2, true)
  else if (!t.infrared) lines(c, six, C.white, 2, true)
  if (t.radar && t.infrared) lines(c, [[x - r, y + r + 11], [x + r, y + r + 11]], colour, 5)
  words(c, t.letter, x, y + 1, C.white, 'center', first ? 34 : 27)
  if (!clean) words(c, whole((t.altitude * FEET) / 1000), x + r + 9, y - r - 4, C.white, 'left', 25)
}

// seen is the tracks a page draws: the old ones only when asked for, and the
// chosen last, on top.
const seen = (f: Formats, s: State) => s.contacts.filter((t) => f.aged || t.age < 8).sort((a, b) => (b.chosen || 99) - (a.chosen || 99))

// footer is the line of the two tracks that matter most: letter, speed, heading
// and height.
function footer(c: Context, f: Formats, s: State): void {
  const list = [1, 2].map((k) => s.contacts.find((t) => t.chosen === k))
  lines(c, [[-EDGE, 966], [SIZE + EDGE, 966]], C.green, 3)
  lines(c, [[HALF, 966], [HALF, SIZE + EDGE]], C.white, 3)
  list.forEach((t, i) => {
    if (!t) return
    const x = i * HALF
    words(c, t.letter, x + 36, 994, C.white, 'center', 30)
    words(c, `${whole(t.speed * KNOTS)}KT`, x + 214, 994, C.white, 'right', 30)
    words(c, read(f, s, t.heading), x + 330, 994, C.white, 'right', 30)
    words(c, thousands(t.altitude), x + 480, 994, C.white, 'right', 30)
  })
}

function cross(c: Context, x: number, y: number): void {
  for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) lines(c, [[x + a * 22, y + b * 22], [x + a * 66, y + b * 66]], C.white, 4)
}

// The jet from above, half of it, m aft of the nose and out to the side (the
// drawn model's own planform, tools/typhoon/facts.json).
const PLAN: [number, number][] = [
  [0, 0], [0.4, 0.13], [1.2, 0.33], [2.1, 0.46], [2.34, 0.5], [3.7, 1.9], [4.14, 1.9], [3.8, 0.65], [5.2, 0.9], [5.66, 0.95], [6.07, 1.13], [11.45, 5.22], [11.1, 5.4], [11.05, 5.58], [13.2, 5.58], [13.25, 5.36],
  [12.72, 5.22], [12.92, 1.3], [13.3, 1.15], [14.6, 1.0], [14.9, 0.55], [14.6, 0],
]
function outline(c: Context, x: number, y: number, dots: number, colour: string, width = 3): void {
  const side = (sign: number) => PLAN.map(([aft, out]) => [x + sign * out * dots, y + (aft - 7.45) * dots])
  lines(c, [...side(-1), ...side(1).reverse()], colour, width, true)
}

// STATION is where each of the model's stations hangs, m aft of the nose and out
// to starboard, those under the body and the two beside it set apart so that they read.
const STATION: Record<number, [number, number]> = {
  1: [11.3, 4.57], 2: [11.3, -4.57], 3: [10.7, 3.9], 4: [10.7, -3.9], 5: [9.45, 2.79], 6: [9.45, -2.79], 7: [6.9, 1.9], 8: [6.9, -1.9], 9: [7, 0.9], 10: [7, -0.9], 11: [11.3, 0.9], 12: [11.3, -0.9], 13: [8.9, 0],
}

type Drawn = (c: Context, f: Formats, s: State) => void

// Over draws on a picture that lies along a direction: over is where a place
// north and east of the jet falls, dots.
type Over = (north: number, east: number) => [number, number]
function chart(f: Formats, s: State, x: number, y: number, radius: number): { over: Over; up: number } {
  const up = f.north ? 0 : s.track, k = radius / (f.range.awareness * MILE), cos = Math.cos(up), sin = Math.sin(up)
  return { up, over: (north, east) => [x + (east * cos - north * sin) * k, y - (north * cos + east * sin) * k] }
}

function route(c: Context, s: State, over: Over): void {
  if (!s.route.length) return
  const at = s.route.map((r) => over(r.north, r.east))
  if (at.length > 1) lines(c, at, C.green, 3)
  const next = s.route.findIndex((r) => r.next)
  if (next >= 0) lines(c, [over(0, 0), at[next]], C.green, 3)
  s.route.forEach((r, i) => {
    const [x, y] = at[i]
    lines(c, [[x - 9, y], [x + 9, y]], C.cyan, 3)
    lines(c, [[x, y - 9], [x, y + 9]], C.cyan, 3)
    words(c, r.name, x + 26, y - 22, r.next ? C.white : C.cyan, 'center', 32)
  })
}

// compass is a rose of marks round a middle, up being the direction at its top.
function compass(c: Context, f: Formats, s: State, x: number, y: number, radius: number, up: number): void {
  ring(c, x, y, radius, C.white)
  const zero = f.true ? 0 : s.variation
  for (let k = 0; k < 36; k++) {
    const a = k * 10 * D + zero - up, sin = Math.sin(a), cos = -Math.cos(a), long = k % 3 ? 12 : 22
    lines(c, [[x + radius * sin, y + radius * cos], [x + (radius - long) * sin, y + (radius - long) * cos]], C.white)
    if (k % 3 === 0) words(c, ['N', '030', '060', 'E', '120', '150', 'S', '210', '240', 'W', '300', '330'][k / 3], x + (radius - 58) * sin, y + (radius - 58) * cos, C.white, 'center', 30)
  }
}

// astray is how far the jet is off the course into the next waypoint, m, + when
// the course lies to starboard.
function astray(s: State): number | null {
  const next = s.route.find((r) => r.next)
  return next ? next.east * Math.cos(s.course) - next.north * Math.sin(s.course) : null
}
// deviation is the bar that stands off the course by up to two dots, five miles
// each.
function deviation(c: Context, s: State, x: number, y: number, up: number, long: number): void {
  const off = astray(s)
  if (off === null) return
  c.save()
  c.translate(x, y)
  c.rotate(s.course - up)
  const at = Math.max(-1, Math.min(1, off / (10 * MILE))) * 112
  lines(c, [[at, -long], [at, long]], C.white, 5)
  for (const k of [-2, -1, 1, 2]) ring(c, k * 56, 0, 4, C.pale, 0, Math.PI * 2, 4)
  c.restore()
}

export const DRAWN: Record<Format, Drawn> = {
  // ap_mhdd1: fifty mile squares, the route green, the radar's sector white
  awareness(c, f, s) {
    const x = HALF, y = HALF, { over, up } = chart(f, s, x, y, HALF)
    if (f.land) for (const shore of s.land) if (shore.length > 1) lines(c, shore.map((p) => over(p.north, p.east)), C.land, 4)
    for (const k of [-1, 0, 1]) {
      lines(c, [[x + (k * HALF) / 2, -EDGE], [x + (k * HALF) / 2, SIZE + EDGE]], C.grid, 3)
      lines(c, [[-EDGE, y + (k * HALF) / 2], [SIZE + EDGE, y + (k * HALF) / 2]], C.grid, 3)
    }
    const half = f.range.awareness / 2, said = Number.isInteger(half) ? whole(half) : tenth(half)
    words(c, whole(f.range.awareness), 24, 30, C.white, 'left', 28)
    for (const [mark, at] of [[said, HALF / 2], ['0', HALF], [said, HALF * 1.5]] as const) words(c, mark, 10, at + 22, C.white, 'left', 28)
    if (f.rose) compass(c, f, s, x, y, HALF * 0.8, up)
    if (s.radar.on) {
      const a = s.heading + s.radar.azimuth - up - Math.PI / 2, r = HALF * 0.8
      lines(c, [[x + r * Math.cos(a - s.radar.width), y + r * Math.sin(a - s.radar.width)], [x, y], [x + r * Math.cos(a + s.radar.width), y + r * Math.sin(a + s.radar.width)]], C.pale)
      ring(c, x, y, r, C.pale, a - s.radar.width, a + s.radar.width)
    }
    if (f.surface) route(c, s, over)
    if (f.deviation) deviation(c, s, x, y, up, 170)
    if (f.airborne)
      for (const t of seen(f, s)) {
        if (t.ranged) {
          const [a, b] = over(t.north, t.east)
          symbol(c, t, a, b, t.heading - up, f.clean)
          continue
        }
        // only a direction: a broken line out to the edge, the track at its end
        const a = Math.atan2(t.east, t.north) - up, r = HALF * 0.72
        c.setLineDash([14, 12])
        lines(c, [[x + 40 * Math.sin(a), y - 40 * Math.cos(a)], [x + r * Math.sin(a), y - r * Math.cos(a)]], COLOUR[t.kind])
        c.setLineDash([])
        symbol(c, t, x + r * Math.sin(a), y - r * Math.cos(a), null, f.clean)
      }
    c.save()
    c.translate(x, y)
    c.rotate(s.heading - up)
    outline(c, 0, 0, 3.6, C.white, 3)
    c.restore()
    header(c, f, s, true)
    const next = s.route.find((r) => r.next)
    if (next) {
      const range = Math.hypot(next.north, next.east)
      ;[next.name, `${read(f, s, Math.atan2(next.east, next.north))}/${tenth(range / MILE).padStart(5)}`, s.groundspeed > 20 ? minutes(range / s.groundspeed) : '--:--'].forEach((row, i) => words(c, row, 34, 142 + i * 42))
    }
    const count = (kind: string) => s.rounds.reduce((sum, r) => sum + (KIND[r.name] === kind ? r.count : 0), 0)
    ;[`M ${count('MRAAM')}`, `S ${count('SRAAM')}`, `G ${s.gun}`].forEach((row, i) => words(c, row, 24, 892 + i * 42))
    words(c, `U${digits(Math.floor(s.clock / 3600) % 24, 2)}:${digits(Math.floor(s.clock / 60) % 60, 2)}:${digits(Math.floor(s.clock) % 60, 2)}`, 1006, 990, C.white, 'right')
  },

  // ap_mhdd4: the compass, the way to the next waypoint boxed in the corners
  situation(c, f, s) {
    const x = HALF, y = 504, radius = 333, up = s.heading, next = s.route.find((r) => r.next)
    compass(c, f, s, x, y, radius, up)
    header(c, f, s, true)
    for (const a of [-22, 0, 22]) lines(c, [[x, y - radius], [x + 66 * Math.sin(a * D), y - radius - 66 * Math.cos(a * D)]], C.white)
    const boxed = (name: string, value: string, left: number, top: number, w: number) => {
      words(c, name, left + w / 2, top - 24, C.white, 'center', 28)
      box(c, left, top, w, 48, C.white, 3)
      words(c, value, left + w - 12, top + 25, C.white, 'right')
    }
    const range = next ? Math.hypot(next.north, next.east) : 0, to = next ? Math.atan2(next.east, next.north) : 0
    boxed('WPT', next ? next.name : '--', 16, 150, 82)
    boxed('BRG', next ? read(f, s, to) : '---', 306, 92, 86)
    boxed('RNG', next ? tenth(range / MILE) : '--.-', 624, 92, 118)
    boxed('CRSE', next ? read(f, s, s.course) : '---', 850, 858, 86)
    // pointer gives a mark's own places, out along a direction and to its side
    const pointer = (angle: number, draw: (put: (out: number, side: number) => number[]) => void) => {
      const a = angle - up, sin = Math.sin(a), cos = -Math.cos(a)
      draw((out, side) => [x + out * sin - side * cos, y + out * cos + side * sin])
    }
    // the track, white, and its other end
    pointer(s.track, (put) => lines(c, [put(radius + 6, 0), put(radius + 34, 14), put(radius + 34, -14)], C.white, 4, true))
    if (next) {
      // the waypoint: a green block outside the rose and a tail across from it
      pointer(to, (put) => {
        fill(c, [put(radius + 8, 26), put(radius + 62, 26), put(radius + 62, -26), put(radius + 8, -26)], C.green)
        lines(c, [put(radius + 20, 16), put(radius + 50, 0), put(radius + 20, -16)], C.white, 4)
        lines(c, [put(-radius - 6, 0), put(-radius - 70, 0)], C.green, 6)
      })
      // the course and how far off it the jet is
      pointer(s.course, (put) => {
        lines(c, [put(150, 0), put(210, 0)], C.white, 5)
        lines(c, [put(210, 26), put(262, 0), put(210, -26)], C.white, 5, true)
        lines(c, [put(-150, 0), put(-250, 0)], C.white, 5)
      })
      deviation(c, s, x, y, up, 128)
      words(c, s.groundspeed > 20 ? minutes(range / s.groundspeed) : '--:--', 34, 880)
    }
    if (f.tactical) {
      const { over } = chart({ ...f, north: false }, { ...s, track: s.heading }, x, y, radius)
      for (const t of seen(f, s)) {
        const [a, b] = over(t.north, t.east)
        if (t.ranged && Math.hypot(a - x, b - y) < radius - 20) symbol(c, t, a, b, t.heading - up, f.clean)
      }
      words(c, `${f.range.awareness}`, 1000, 940, C.white, 'right')
    }
    c.save()
    c.translate(x, y)
    outline(c, 0, 0, 4.4, C.green, 3)
    c.restore()
  },

  // ap_mhdd6: bearing across, range up; or a plan, the jet at its foot
  attack(c, f, s) {
    const x = HALF, foot = 966, turn = 6.63 / D, reach = f.range.attack * MILE
    const over = (azimuth: number, range: number): [number, number] => {
      const r = (Math.min(1.2, range / reach)) * foot
      return f.plan ? [x + r * Math.sin(azimuth), foot - r * Math.cos(azimuth)] : [x + azimuth * turn, foot - r]
    }
    if (f.plan) {
      for (const k of [1, 2, 3, 4]) ring(c, x, foot, (k * foot) / 4, C.grid, (-90 - 70) * D, (-90 + 70) * D)
      for (const a of [-60, -30, 30, 60]) lines(c, [[x, foot], over(a * D, reach)], C.grid)
      for (const side of [-1, 1]) lines(c, [[x, foot], over(side * 70 * D, reach)], C.pale)
      lines(c, [[x, foot], [x, -EDGE]], C.white)
    } else {
      for (const a of [-30, 30]) lines(c, [[x + a * D * turn, -EDGE], [x + a * D * turn, foot]], C.grid)
      for (const k of [1, 2, 3]) lines(c, [[x - 70 * D * turn, (k * foot) / 4], [x + 70 * D * turn, (k * foot) / 4]], C.grid)
      for (const side of [-1, 1]) lines(c, [[x + side * 70 * D * turn, -EDGE], [x + side * 70 * D * turn, foot]], C.pale)
      lines(c, [[x, -EDGE], [x, foot]], C.white)
    }
    for (const k of [1, 2, 3]) words(c, Number.isInteger((f.range.attack * k) / 4) ? whole((f.range.attack * k) / 4) : tenth((f.range.attack * k) / 4), 932, foot - (k * foot) / 4 - 20, C.pale, 'right', 27)
    // what the radar sweeps, and its place up and down on the strip at the right
    if (s.radar.on) {
      for (const side of [-1, 1]) lines(c, [over(s.radar.azimuth + side * s.radar.width, 0.02 * reach), over(s.radar.azimuth + side * s.radar.width, 0.99 * reach)], C.green, 2)
      const level = (a: number) => 483 - Math.max(-60, Math.min(60, a / D)) * 6
      lines(c, [[990, level(60 * D)], [990, level(-60 * D)]], C.white)
      for (let a = -60; a <= 60; a += 20) lines(c, [[990, level(a * D)], [a ? 1000 : 1012, level(a * D)]], C.white)
      const low = level(s.radar.elevation - s.radar.height), high = level(s.radar.elevation + s.radar.height)
      lines(c, [[976, high], [964, high], [964, low], [976, low]], C.green, 4)
    } else words(c, 'RADAR OFF', x, foot / 2 + 60, C.orange, 'center', 40)
    for (const t of seen(f, s)) {
      const azimuth = wrapped(Math.atan2(t.east, t.north) - s.heading), range = Math.hypot(t.north, t.east)
      if (Math.abs(azimuth) > 72 * D || (t.ranged && range > reach)) continue
      const [a, b] = over(azimuth, t.ranged ? range : reach * Math.min(0.94, f.plan ? 460 / (foot * Math.abs(Math.sin(azimuth)) + 1) : 1))
      if (!t.ranged) {
        c.setLineDash([14, 12])
        lines(c, [over(azimuth, 0.02 * reach), [a, b]], COLOUR[t.kind])
        c.setLineDash([])
      }
      symbol(c, t, a, Math.max(80, b), t.ranged ? wrapped(t.heading - s.heading) : null, f.clean)
    }
    header(c, f, s, false)
    words(c, `${s.climb >= 0 ? '+' : ''}${tenth((s.climb * FEET * 60) / 1000)}`, 1000, 76, C.white, 'right', 26)
    const at = s.cursor?.display !== undefined && f.shown[s.cursor.display] === 'attack' ? s.cursor : null
    if (at && s.radar.on && !f.plan) {
      // where the cursor lies, and the heights the sweep covers there, thousands of feet
      const range = ((foot - at.y) / foot) * reach, azimuth = (at.x - x) / turn
      words(c, `${read(f, s, s.heading + azimuth)}/${whole(range / MILE).padStart(3)}`, 76, 152)
      const covers = (a: number) => whole(Math.max(0, ((s.altitude + range * Math.tan(a)) * FEET) / 1000))
      words(c, covers(s.radar.elevation + s.radar.height), at.x - 12, at.y - 86, C.white, 'center', 28)
      words(c, covers(s.radar.elevation - s.radar.height), at.x - 12, at.y + 86, C.white, 'center', 28)
    }
    footer(c, f, s)
  },

  // ap_mhdd7 and 12: height up, range across; or a C-scope, bearing across
  elevation(c, f, s) {
    const left = 46, foot = 966, top = 60000 / FEET, reach = f.range.elevation * MILE
    for (const k of [1, 2, 3]) lines(c, [[-EDGE, foot - k * 241], [SIZE + EDGE, foot - k * 241]], C.grid)
    lines(c, [[-EDGE, foot], [SIZE + EDGE, foot]], C.grid)
    if (f.scope) {
      const x = (a: number) => HALF + (a / D) * 6.63, y = (a: number) => 483 - (a / D) * 6.63
      for (const a of [-60, -30, 0, 30, 60]) lines(c, [[x(a * D), 60], [x(a * D), foot]], a ? C.grid : C.white)
      lines(c, [[-EDGE, y(0)], [SIZE + EDGE, y(0)]], C.white)
      const window = (l: number, r: number, u: number, d: number, colour: string) => lines(c, [[x(l), y(u)], [x(r), y(u)], [x(r), y(d)], [x(l), y(d)]], colour, 3, true)
      if (s.radar.on) window(s.radar.azimuth - s.radar.width, s.radar.azimuth + s.radar.width, s.radar.elevation + s.radar.height, s.radar.elevation - s.radar.height, C.white)
      if (s.infrared.on) window(-s.infrared.left, s.infrared.right, s.infrared.up, -s.infrared.down, C.pale)
      for (const t of seen(f, s)) {
        const azimuth = wrapped(Math.atan2(t.east, t.north) - s.heading), up = Math.atan2(t.altitude - s.altitude, Math.max(1, Math.hypot(t.north, t.east)))
        if (Math.abs(azimuth) < 75 * D && Math.abs(up) < 60 * D) symbol(c, t, x(azimuth), y(up), null, f.clean)
      }
      header(c, f, s, false)
      footer(c, f, s)
      return
    }
    const x = (range: number) => left + (range / reach) * 964, y = (metres: number) => foot - (metres / top) * 964
    for (const k of [1, 2, 3, 4]) {
      lines(c, [[left + k * 241, 60], [left + k * 241, foot]], C.grid)
      words(c, whole((f.range.elevation * k) / 4), left + k * 241 - 14, foot - 26, C.white, 'right', 28)
    }
    words(c, '0', left + 14, foot - 26, C.white, 'left', 28)
    for (const k of [1, 2, 3]) words(c, whole(k * 15), 14, foot - k * 241 + 26, C.white, 'left', 28)
    words(c, '60', 14, 76, C.white, 'left', 28)
    // a sensor's limits, cut where they leave the page
    const ray = (up: number, colour: string) => {
      const slope = Math.tan(up), end = s.altitude + reach * slope, edge = end > top ? (top - s.altitude) / slope : end < 0 ? -s.altitude / slope : reach
      lines(c, [[x(0), y(s.altitude)], [x(edge), y(s.altitude + edge * slope)]], colour)
    }
    const held = (a: number) => Math.max(-80 * D, Math.min(80 * D, a))
    if (s.infrared.on) for (const a of [s.infrared.up, -s.infrared.down]) ray(held(a), C.pale)
    if (s.radar.on) for (const a of [s.radar.elevation + s.radar.height, s.radar.elevation - s.radar.height]) ray(held(a), C.white)
    fill(c, [[4, y(s.altitude) - 13], [left, y(s.altitude)], [4, y(s.altitude) + 13]], C.green)
    const next = s.route.find((r) => r.next)
    if (next) {
      const at = Math.hypot(next.north, next.east)
      if (at < reach) {
        lines(c, [[x(at), y(next.altitude)], [x(at), y(next.altitude) - 36]], C.white, 4)
        ring(c, x(at), y(next.altitude) - 45, 9, C.green, 0, Math.PI * 2, 8)
      }
    }
    for (const t of seen(f, s)) {
      const range = Math.hypot(t.north, t.east), ahead = Math.abs(wrapped(Math.atan2(t.east, t.north) - s.heading)) < 90 * D
      if (!ahead) continue
      if (!t.ranged) {
        // a direction only: the line it lies along
        c.setLineDash([14, 12])
        ray(held(Math.atan2(t.altitude - s.altitude, Math.max(1, range))), COLOUR[t.kind])
        c.setLineDash([])
      } else if (range < reach) symbol(c, t, x(range), Math.max(70, y(t.altitude)), Math.cos(t.heading - s.heading) < 0 ? -90 * D : 90 * D, f.clean)
    }
    header(c, f, s, false)
    words(c, `${s.climb >= 0 ? '+' : ''}${tenth((s.climb * FEET * 60) / 1000)}`, 1000, 76, C.white, 'right', 26)
    footer(c, f, s)
  },

  // No picture: the jet from above with its tanks, filled as the hydraulics'
  // columns are, the total and what it will do beneath
  fuel(c, _f, s) {
    outline(c, HALF, 440, 52, C.blue, 4)
    const { capacity } = s.fuel
    const tank = (x: number, y: number, w: number, high: number, held: number, room: number) => {
      const share = room > 0 ? Math.max(0, Math.min(1, held / room)) : 0
      c.fillStyle = C.back
      c.fillRect(x - w / 2, y - high / 2, w, high)
      c.fillStyle = C.blue
      c.fillRect(x - w / 2, y + high / 2 - high * share, w, high * share)
      box(c, x - w / 2, y - high / 2, w, high, C.green, 4)
      words(c, whole(held), x, y, C.white, 'center', 32)
    }
    tank(HALF, 330, 104, 190, s.fuel.forward, capacity.forward)
    tank(HALF, 560, 104, 190, s.fuel.rear, capacity.rear)
    s.fuel.wings.forEach((held, i) => tank(HALF + (i ? 1 : -1) * 140, 580, 104, 120, held, capacity.wing))
    s.fuel.outside.forEach((held, i) => {
      if (s.rounds.some((r) => r.count > 0 && TANKS.includes(r.name) && STATION[r.station] && Math.sign(STATION[r.station][1]) === (i ? 1 : -1))) tank(HALF + (i ? 1 : -1) * 290, 600, 96, 150, held, capacity.outside)
    })
    const all = total(s), burn = flow(s), low = all < s.fuel.bingo
    words(c, 'TOTAL', 40, 60, C.white, 'left', 40)
    box(c, 190, 34, 160, 54, low ? C.red : all < s.fuel.joker ? C.orange : C.green, 4)
    words(c, whole(all / 10) + '0', 338, 62, C.white, 'right', 40)
    words(c, 'KG', 364, 62, C.white, 'left', 30)
    if (low) caption(c, 'BINGO', 190, 122, 160, C.red)
    else if (all < s.fuel.joker) caption(c, 'JOKER', 190, 122, 160, C.orange)
    const rows: [string, string][] = [['JOKER', whole(s.fuel.joker)], ['BINGO', whole(s.fuel.bingo)], ['FF', `${whole(burn * 60)}/MIN`], ['TIME', burn > 0.01 ? minutes(Math.min(35999, all / burn)) : '--:--']]
    rows.forEach(([name, value], i) => {
      words(c, name, 700, 60 + i * 46)
      words(c, value, 990, 60 + i * 46, C.white, 'right')
    })
    const next = s.route.find((r) => r.next)
    if (next && s.groundspeed > 20) {
      const time = Math.hypot(next.north, next.east) / s.groundspeed, left = all - time * burn
      words(c, `AT WPT ${next.name}`, 40, 980)
      words(c, `${whole(left / 10)}0 KG`, 470, 980, left < s.fuel.bingo ? C.orange : C.white, 'right')
    }
  },

  // ap_mhdd5
  engines(c, _f, s) {
    s.engines.forEach((e, i) => {
      const side = i ? 1 : -1, x = HALF + side * 265, from = -90 * D
      const dial = (cx: number, cy: number, r: number, turn: number, mark: number, round = 360) => {
        const to = from + Math.max(0, Math.min(330, turn)) * D
        ring(c, cx, cy, r, C.blue, from, from + round * D, 6)
        ring(c, cx, cy, r - 5, C.white, from, to, 14)
        lines(c, [[cx + r * 0.42 * Math.cos(to), cy + r * 0.42 * Math.sin(to)], [cx + (r + 18) * Math.cos(to), cy + (r + 18) * Math.sin(to)]], C.white, 5)
        lines(c, [[cx, cy - r - 14], [cx, cy - r + 14]], C.white, 5)
        const a = from + mark * D
        fill(c, [[r + 2, 0], [r + 30, 16], [r + 30, -16]].map(([out, across]) => [cx + out * Math.cos(a) - across * Math.sin(a), cy + out * Math.sin(a) + across * Math.cos(a)]), C.cyan)
      }
      // the fan's speed on the dial, 2.24 degrees a hundredth, the limit's mark at 100
      dial(x, 192, 138, e.fan * 224, 224)
      words(c, 'AJ', x, 122, C.white, 'center')
      words(c, whole(e.area * 100), x, 164, C.white, 'center')
      words(c, tenth(e.fan * 100), x, 216, C.white, 'center')
      words(c, 'NL', x, 262, C.white, 'center')
      words(c, whole(e.flow * 60), HALF + side * 106, 52, C.white, 'center')
      words(c, tenth(e.core * 100), HALF + side * 112, 366, C.white, 'center')
      if (e.reheat > 0) caption(c, 'RHT', x - 46, 366, 92, C.green, C.dark)
      dial(x, 840, 114, (e.heat - 600) * 0.6, 270, 270)
      words(c, 'TBT', x - 116, 758, C.white, 'center')
      words(c, whole(e.heat), x - 116, 800, C.white, 'center')
      words(c, `${whole(e.cowl / D)}°`, HALF + side * 72, 894, C.white, side > 0 ? 'left' : 'right')
      fill(c, [[HALF + side * 12, 894], [HALF + side * 36, 882], [HALF + side * 36, 906]], C.white)
    })
    words(c, '-FF-', HALF, 52, C.cyan, 'center')
    words(c, '-NH-', HALF, 366, C.cyan, 'center')
    words(c, 'INTK', HALF, 810, C.white, 'center')
    lines(c, [[HALF, 836], [HALF, 970]], C.green, 4)
    const list = s.warnings.filter((w) => w.level !== 'advisory' && ['fire', 'flame', 'engine', 'electrics'].includes(w.name))
    list.slice(0, 5).forEach((w, i) => caption(c, w.words, HALF - 116, 440 + i * 56, 232, w.level === 'warning' ? C.red : C.orange))
    words(c, 'CAB ALT', 10, 996)
    height(c, s.cabin, 410, 996)
  },

  // ap_mhdd2
  hydraulics(c, _f, s) {
    words(c, 'QTY', HALF, 212, C.white, 'center')
    words(c, 'LTR', HALF, 258, C.white, 'center')
    ;['FLT', 'CONT', 'PRES'].forEach((row, i) => words(c, row, HALF, 394 + i * 48, C.white, 'center'))
    words(c, 'ISOL', HALF, 646, C.white, 'center')
    words(c, 'UTIL', HALF, 796, C.white, 'center')
    words(c, 'PRES', HALF, 842, C.white, 'center')
    s.hydraulics.forEach((h, i) => {
      const side = i ? 1 : -1, x = HALF + side * 160
      const column = (top: number, foot: number, w: number, value: number, most: number, limit: number, said: string) => {
        const bad = value < limit, share = Math.max(0, Math.min(1, value / most))
        c.fillStyle = C.blue
        c.fillRect(x - w / 2, foot - (foot - top) * share, w, (foot - top) * share)
        box(c, x - w / 2, top, w, foot - top, bad ? C.red : C.green, 5)
        lines(c, [[x - w / 2, foot - (foot - top) * (limit / most)], [x + w / 2, foot - (foot - top) * (limit / most)]], C.white, 4)
        const y = Math.max(top + 14, Math.min(foot - 14, foot - (foot - top) * share)), at = x + side * (w / 2 + 12)
        fill(c, [[at, y], [at + side * 20, y - 12], [at + side * 20, y + 12]], C.white)
        if (bad) caption(c, said, side < 0 ? at - 112 : at + 26, y, 86, C.red)
        else words(c, said, at + side * 32, y, C.white, side < 0 ? 'right' : 'left')
      }
      words(c, i ? 'R' : 'L', x, 154, C.white, 'center')
      lines(c, [[x, 290], [x, 362]], C.green, 5)
      lines(c, [[x, 548], [x, 744]], C.green, 5)
      column(186, 290, 94, h.quantity, 14.8, 4, tenth(h.quantity))
      column(362, 548, 50, h.control, 290, 140, whole(h.control))
      column(744, 928, 50, h.utility, 290, 140, whole(h.utility))
      // the valve between the two halves: along the pipe when open
      ring(c, x, 646, 34, C.green, 0, Math.PI * 2, 5)
      c.fillStyle = C.back
      c.fillRect(x - 28, 624, 56, 44)
      lines(c, h.open ? [[x, 612], [x, 680]] : [[x - 34, 646], [x + 34, 646]], C.white, 5)
      if (h.manual) caption(c, 'MAN', side < 0 ? x - 176 : x + 84, 646, 92, C.orange)
      else words(c, 'AUTO', x + side * 80, 646, C.green, side < 0 ? 'right' : 'left')
      // the fluid's heat, on a thread at the edge
      const thread = HALF + side * 382
      lines(c, [[thread, 122], [thread, 312]], C.green, 4)
      for (const at of [122, 164, 312]) lines(c, [[thread - 10, at], [thread + 10, at]], C.green, 4)
      words(c, '°C', thread, 90, C.white, 'center')
      const y = 312 - Math.max(0, Math.min(1, (h.heat + 40) / 170)) * 190
      fill(c, [[thread + side * 10, y], [thread + side * 30, y - 11], [thread + side * 30, y + 11]], C.white)
      words(c, whole(h.heat), thread + side * 40, y, h.heat > 110 ? C.orange : C.white, side < 0 ? 'right' : 'left')
    })
  },

  // ap_mhdd3
  stores(c, _f, s) {
    const dots = 62, top = 26, put = (aft: number, out: number): [number, number] => [HALF + out * dots, top + aft * dots]
    outline(c, HALF, top + 7.45 * dots, dots, C.blue, 4)
    ;[['CHAFF', s.defences.chaff], ['FLARE', s.defences.flares], ['DECOY', s.defences.decoys]].forEach(([name, count], i) => {
      words(c, String(name), 36, 36 + i * 42)
      words(c, String(count), 274, 36 + i * 42, C.white, 'right')
    })
    words(c, 'MASS', 830, 156)
    words(c, s.armed ? 'LIVE' : 'SAFE', 830, 202, s.armed ? C.red : C.white)
    // the gun, at the starboard wing's root
    lines(c, [put(5.6, 0.87), put(4.4, 0.87)], C.white, 6)
    box(c, HALF - 48, 262, 96, 54, s.weapon === 'GUN' ? C.green : C.white, 4)
    words(c, String(s.gun), HALF, 290, C.white, 'center')
    const hung = s.rounds.filter((r) => STATION[r.station])
    for (const r of hung) {
      const [aft, out] = STATION[r.station], [x, y] = put(aft, out)
      if (r.count <= 0) continue
      if (TANKS.includes(r.name)) fill(c, Array.from({ length: 25 }, (_, k) => (k * Math.PI) / 12).map((a) => [x + 24 * Math.sign(Math.sin(a)) * Math.pow(Math.abs(Math.sin(a)), 0.5), y - 200 * Math.cos(a)]), C.cyan)
      else if (KIND[r.name] === 'PWIV') {
        // a bomb: a blunt body, its four wings folded along it, and its tail's fins
        lines(c, [[x, y - 92], [x + 13, y - 62], [x + 15, y + 46], [x + 28, y + 62], [x + 28, y + 92], [x - 28, y + 92], [x - 28, y + 62], [x - 15, y + 46], [x - 13, y - 62]], C.white, 3, true)
      } else if (r.name === POD) {
        // a plain round body, its nose a ball that turns on the joint behind it
        fill(c, [...Array.from({ length: 13 }, (_, k) => Math.PI + (k * Math.PI) / 12).map((a): [number, number] => [x + 13 * Math.cos(a), y - 55 + 13 * Math.sin(a)]), [x + 13, y + 68], [x - 13, y + 68]], C.white)
        lines(c, [[x - 13, y - 27], [x + 13, y - 27]], C.dark, 3)
      } else {
        const long = KIND[r.name] === 'SRAAM' ? 90 : 112
        lines(c, [[x, y - long], [x + 10, y - long + 34], [x + 10, y + long - 40], [x + 22, y + long - 16], [x + 22, y + long], [x - 22, y + long], [x - 22, y + long - 16], [x - 10, y + long - 40], [x - 10, y - long + 34]], C.white, 3, true)
      }
    }
    // each one's word over all of them, the chosen weapon's boxed
    for (const r of hung) {
      const [aft, out] = STATION[r.station], [x, y] = put(aft, out)
      if (r.count <= 0) continue
      const said = KIND[r.name] ?? r.name, w = said.length * 22 + 14, side = Math.sign(out), at = Math.abs(out) < 1 && side ? HALF + side * (w / 2 + 6) : x, down = Math.abs(out) > 4.2 ? 30 : Math.abs(out) > 3.5 ? -34 : Math.abs(out) > 1 && Math.abs(out) < 2 ? -62 : r.name === POD ? 15 : 0
      caption(c, said, at - w / 2, y + down, w, r.name === s.weapon ? C.white : C.green, C.dark, 40)
    }
    if (hung.every((r) => r.count <= 0)) words(c, 'NO STORES', HALF, 700, C.green, 'center')
    if (s.weapon) {
      words(c, 'SELECTED', 36, 900, C.white, 'left', 28)
      caption(c, s.weapon.toUpperCase(), 36, 948, 210, s.armed ? C.green : C.grey, s.armed ? C.dark : C.white)
    }
  },

  // No picture of it: threats round the jet as the warning receiver places them,
  // the nearer the more they matter, the counts and the suite's state beneath
  defences(c, _f, s) {
    const x = HALF, y = 440
    ring(c, x, y, 380, C.grid)
    ring(c, x, y, 220, C.grid)
    for (let k = 0; k < 12; k++) {
      const a = k * 30 * D
      lines(c, [[x + 380 * Math.sin(a), y - 380 * Math.cos(a)], [x + 398 * Math.sin(a), y - 398 * Math.cos(a)]], C.white, 4)
    }
    outline(c, x, y, 12, C.green, 3)
    for (const t of s.threats) {
      const r = 360 - 260 * Math.max(0, Math.min(1, t.near)), a = x + r * Math.sin(t.bearing), b = y - r * Math.cos(t.bearing)
      const colour = t.state === 'missile' ? C.red : t.state === 'track' ? C.orange : C.white
      if (t.state === 'missile') {
        lines(c, [[x + 100 * Math.sin(t.bearing), y - 100 * Math.cos(t.bearing)], [a, b]], C.red, 5)
        fill(c, [[a, b - 34], [a + 34, b + 26], [a - 34, b + 26]], C.red)
        words(c, 'M', a, b + 8, C.white, 'center', 28)
      } else {
        const w = Math.max(48, t.words.length * 20 + 14)
        box(c, a - w / 2, b - 23, w, 46, colour, t.state === 'track' ? 5 : 3)
        words(c, t.words, a, b + 1, colour, 'center', 30)
      }
    }
    const row = (i: number, name: string, value: string, good: boolean) => {
      words(c, name, 30, 858 + i * 42)
      words(c, value, 190, 858 + i * 42, good ? C.green : C.orange)
    }
    row(0, 'PROG', s.defences.programme === 'automatic' ? 'AUTO' : 'MAN', s.defences.programme === 'automatic')
    row(1, 'JAM', s.defences.jamming ? 'ON' : 'OFF', s.defences.jamming)
    row(2, 'TRD', s.defences.towed ? 'OUT' : 'IN', true)
    row(3, 'RWR', 'ON', true)
    ;[['CHAFF', s.defences.chaff], ['FLARE', s.defences.flares], ['DECOY', s.defences.decoys]].forEach(([name, count], i) => {
      words(c, String(name), 760, 900 + i * 42)
      words(c, String(count), 996, 900 + i * 42, Number(count) > 0 ? C.white : C.orange, 'right')
    })
    if (s.threats.some((t) => t.state === 'missile')) caption(c, 'MISSILE', HALF - 100, 900, 200, C.red)
  },

  waypoints(c, f, s) {
    words(c, 'WAYPOINTS', HALF, 40, C.white, 'center', 40)
    ;['BRG', 'RNG', 'TIME', 'HT'].forEach((name, i) => words(c, name, [370, 550, 750, 960][i], 110, C.cyan, 'right'))
    if (!s.route.length) words(c, 'NO ROUTE', HALF, HALF, C.white, 'center')
    // the way there along the route: straight to the next, then leg by leg
    const next = Math.max(0, s.route.findIndex((r) => r.next))
    let along = 0
    s.route.forEach((r, i) => {
      const before = i > next ? s.route[i - 1] : { north: 0, east: 0 }
      if (i >= next) along += Math.hypot(r.north - before.north, r.east - before.east)
      if (i > 17) return
      const y = 164 + i * 46, colour = r.next ? C.green : i < next ? C.grey : C.white
      if (r.next) box(c, 24, y - 22, 976, 44, C.green, 3)
      words(c, r.name, 48, y, colour)
      words(c, read(f, s, Math.atan2(r.east, r.north)), 370, y, colour, 'right')
      words(c, tenth(Math.hypot(r.north, r.east) / MILE), 550, y, colour, 'right')
      words(c, i >= next && s.groundspeed > 20 ? minutes(along / s.groundspeed) : '--:--', 750, y, colour, 'right')
      words(c, thousands(r.altitude), 960, y, colour, 'right')
    })
  },

  radios(c, _f, s) {
    words(c, 'FREQUENCIES', HALF, 40, C.white, 'center', 40)
    s.radios.slice(0, 9).forEach((r, i) => {
      const y = 150 + i * 92
      box(c, 40, y - 34, SIZE - 80, 68, C.grid, 3)
      words(c, r.name, 70, y, C.cyan, 'left', 40)
      words(c, r.words, SIZE - 70, y, C.white, 'right', 40)
    })
  },

  checklist(c, f, s) {
    const list = LISTS[f.list % LISTS.length]
    words(c, list.title, HALF, 40, C.white, 'center', 40)
    list.items.forEach((item, i) => {
      const y = 128 + i * 74, done = item.done(s), w = item.answer.length * 23 + 22, from = 60 + (item.words.length + 1) * 23
      words(c, item.words, 60, y, done ? C.green : C.white)
      for (let x = from; x < SIZE - 60 - w - 16; x += 46) words(c, '.', x, y, done ? C.green : C.white)
      if (done) words(c, item.answer, SIZE - 71, y, C.green, 'right')
      else caption(c, item.answer, SIZE - 60 - w, y, w, C.pale, C.dark)
    })
    const left = list.items.filter((item) => !item.done(s)).length
    words(c, left ? `${left} LEFT` : 'COMPLETE', HALF, 860, left ? C.white : C.green, 'center')
    words(c, `PAGE ${(f.list % LISTS.length) + 1} OF ${LISTS.length}`, HALF, 940, C.white, 'center')
  },

  // ap_mhdd8: the jet waking up
  power(c, _f, s) {
    const list = s.warnings.filter((w) => w.level !== 'advisory')
    list.slice(0, 6).forEach((w, i) => caption(c, w.words, 24 + Math.floor(i / 3) * 380, 46 + (i % 3) * 54, w.words.length * 23 + 20, w.level === 'warning' ? C.red : C.orange, C.dark))
    // the ladder and the canopy, red while they stand in the way
    box(c, 856, 40, 148, 276, C.white, 4)
    lines(c, [[856, 178], [1004, 178]], C.white, 4)
    const ladder = s.parts.ladder ? C.red : C.grey
    for (const x of [900, 960]) lines(c, [[x, 58], [x, 162]], ladder, 9)
    for (const y of [82, 110, 138]) lines(c, [[900, y], [960, y]], ladder, 9)
    const up = s.parts.canopy > 0, tilt = up ? 34 : 0
    lines(c, [[876, 292], [984, 292]], C.white, 5)
    c.save()
    c.translate(976, 284)
    c.rotate(tilt * D)
    lines(c, [[0, 0], [-90, 0], [-64, -28], [-22, -30]], up ? C.red : C.green, 6, true)
    c.restore()
    if (up) caption(c, 'OPEN', 868, 206, 124, C.orange, C.dark, 38)
    lines(c, [[10, 344], [1014, 344]], C.blue, 4)
    lines(c, [[10, 572], [1014, 572]], C.blue, 4)
    for (const x of [414, 610]) lines(c, [[x, 344], [x, 572]], C.blue, 4)
    words(c, 'FCS', 26, 386)
    caption(c, s.parts.ready ? 'READY' : 'NOT READY', 118, 386, s.parts.ready ? 140 : 236, s.parts.ready ? C.green : C.orange, C.dark)
    const go = s.parts.ready && s.parts.align <= 0 && !s.warnings.some((w) => w.level === 'warning')
    words(c, 'PWR UP', 512, 386, C.white, 'center')
    caption(c, go ? 'GO' : 'NOGO', 452, 446, 120, go ? C.green : C.red, go ? C.dark : C.white)
    if (s.warnings.some((w) => w.level === 'warning')) caption(c, 'WARNING', 430, 506, 164, C.red)
    words(c, 'ALIGN', 632, 386)
    if (s.parts.align > 0) {
      caption(c, 'FINE', 780, 386, 110, C.orange, C.dark)
      words(c, `READY IN ${Math.ceil(s.parts.align)} S`, 632, 440)
    } else caption(c, 'DONE', 780, 386, 110, C.green, C.dark)
    const rows: [string, string][] = [
      ['CANOPY', up ? 'OPEN' : 'SHUT'], ['PARK BRAKE', s.parts.brake ? 'ON' : 'OFF'], ['SEAT', s.parts.seat ? 'ARMED' : 'SAFE'], ['FUEL', `${whole(total(s) / 10)}0 KG`],
      ['CLOCK', `${digits(Math.floor(s.clock / 3600) % 24, 2)}:${digits(Math.floor(s.clock / 60) % 60, 2)} HOURS`], ...s.radios.slice(0, 2).map((r): [string, string] => [r.name, r.words]),
    ]
    rows.forEach(([name, value], i) => words(c, `${name.padEnd(11)}- ${value}`, 26, 616 + i * 54))
  },

  // ap_mhdd15 and 16: what to do, and what follows
  warnings(c, f, s) {
    const list = serious(s)
    words(c, f.consequences ? 'CONSEQUENCES' : 'PROCEDURES', HALF, 34, C.white, 'center', 40)
    if (!list.length) return words(c, 'NO WARNINGS', HALF, HALF, C.green, 'center', 40)
    const at = f.warning % list.length, w = list[at], failure = FAILURES[w.name] ?? UNKNOWN, side = /^[LR] /.exec(w.words)?.[0] ?? ''
    c.fillStyle = w.level === 'warning' ? C.red : C.orange
    c.fillRect(40, 78, 306, 62)
    box(c, 40, 78, 306, 62, C.white, 4)
    words(c, w.words, 193, 110, C.white, 'center', 40)
    // the captions that come with it: what the same failure lights, then the rest
    const others = [...new Set([...failure.also.map((also) => side + also), ...list.filter((v) => v !== w).map((v) => v.words)])].slice(0, 8)
    const level = (said: string) => (list.find((v) => v.words === said)?.level === 'warning' ? C.red : C.orange)
    others.forEach((said, i) => caption(c, said, 110 + (i % 2) * 300, 182 + Math.floor(i / 2) * 62, 250, level(said)))
    let y = 210 + Math.ceil(others.length / 2) * 62
    if (f.consequences) {
      for (const [name, said] of [['MISSION PERFORMANCE:', failure.mission], ['FLIGHT SAFETY:', failure.safety]]) {
        words(c, name, 110, y)
        words(c, said, SIZE - 30, y + 62, C.white, 'right')
        y += 128
      }
      words(c, 'END', HALF, 880, C.white, 'center')
    } else
      for (const [name, answer] of failure.actions) {
        const wide = answer.length * 23 + 22, from = 110 + (name.length + 1) * 23
        words(c, name, 110, y)
        for (let x = from; x < SIZE - 30 - wide - 16; x += 46) words(c, '.', x, y)
        caption(c, answer, SIZE - 30 - wide, y, wide, C.pale, C.dark)
        y += 64
      }
    if (list.length > 1) words(c, `PAGE ${at + 1} OF ${list.length}`, HALF, 944, C.white, 'center')
    box(c, 26, 936, 212, 54, C.white, 4)
    words(c, f.consequences ? 'PROCED' : 'CONSEQ', 132, 964, C.white, 'center', 38)
  },

  // what the head-up display shows: the engine lays its symbols over this
  repeater() {},
}

// draw puts a display's page on its canvas, SIZE dots each way, where PAGE says.
export function draw(c: Context & Pick<CanvasRenderingContext2D, 'scale'>, f: Formats, s: State, display: Display): void {
  c.setLineDash([])
  c.fillStyle = C.back
  c.fillRect(0, 0, SIZE, SIZE)
  c.save()
  c.translate(PAGE.left, PAGE.top)
  c.scale(PAGE.scale, PAGE.scale)
  DRAWN[f.shown[display]](c, f, s)
  if (s.cursor?.display === display) cross(c, s.cursor.x, s.cursor.y)
  c.restore()
}

// touch answers the name of the track under the cursor, or "", for the throttle's
// switch that takes one.
export function touch(f: Formats, s: State): string {
  if (!s.cursor) return ''
  const page = f.shown[s.cursor.display], x = s.cursor.x, y = s.cursor.y
  let best = '', near = 46
  // where each page lays its tracks is asked of the page itself: it draws them on
  // a context that only listens
  if (page !== 'awareness' && page !== 'attack' && page !== 'elevation' && page !== 'situation') return ''
  for (const t of seen(f, s)) {
    const at = placed(page, f, s, t)
    if (at && Math.hypot(at[0] - x, at[1] - y) < near) {
      near = Math.hypot(at[0] - x, at[1] - y)
      best = t.name
    }
  }
  return best
}
// placed is where a page draws a track, or null when it draws none.
function placed(page: Format, f: Formats, s: State, t: Contact): [number, number] | null {
  let at: [number, number] | null = null
  const quiet = new Proxy({} as Record<string, unknown>, {
    get: (_, name: string) => (name === 'fillText' ? (said: string, x: number, y: number) => { if (said === t.letter && !at) at = [x, y] } : () => undefined),
    set: () => true,
  })
  DRAWN[page](quiet as unknown as Context, { ...f, clean: true }, { ...s, contacts: [t], route: [], land: [] })
  return at
}

// pointed is where the radar's cursor, so far off the nose and away, lies on the
// display that shows the attack picture, or null when none does.
export function pointed(f: Formats, s: State, to: { bearing: number; range: number }): State['cursor'] {
  const display = DISPLAYS.find((one) => f.shown[one] === 'attack'), way = s.heading + to.bearing
  const at = display && placed('attack', f, s, {
    name: '', letter: '+', north: Math.cos(way) * to.range, east: Math.sin(way) * to.range, altitude: s.altitude, heading: 0, speed: 0, kind: 'unknown', chosen: 0, radar: true, infrared: false, link: false, ranged: true, age: 0,
  })
  return display && at ? { display, x: at[0], y: at[1] } : null
}

// legend draws a soft key's face, wide by high dots: its words, yellow-green on
// black, the one in force between two lines.
export function legend(c: Context, key: Key | undefined, wide: number, high: number): void {
  c.setLineDash([])
  c.fillStyle = C.dark
  c.fillRect(0, 0, wide, high)
  if (!key) return
  const size = Math.min(high * 0.3, (wide * 0.92) / Math.max(4, ...key.words.map((w) => w.length)) / 0.62)
  key.words.forEach((said, i) => {
    const y = high * (0.3 + 0.38 * i)
    text(c, said, wide * 0.06, y, size, C.key)
    if (key.on !== i) return
    const long = wide * 0.06 + said.length * size * 0.62
    for (const at of [y - size * 0.68, y + size * 0.62]) lines(c, [[wide * 0.05, at], [Math.min(wide * 0.97, long), at]], C.key, size * 0.09)
  })
}
