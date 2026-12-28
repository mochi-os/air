// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Perspective Touch+ as a whole: what is selected and set, what each knob
// and softkey does, and one step a frame. Everything it remembers is in one
// Unit. The displays and controllers draw it, and the controllers' pages change
// it through the functions here.
// Design: claude/plans/air-sr22.md, The Perspective Touch+.

import { destination, geodesic, type Place } from '../earth'
import { type Airport, type Database, inside, type Procedure, type Transition, type Waypoint } from '../garmin/database'
import * as guide from '../garmin/guidance'
import { type Layer, zoom } from '../garmin/map'
import { signed, turned } from '../garmin/path'
import * as plans from '../garmin/plan'
import { type Alert as Threat, type Limits, look, type Relief, watch as lookout, type Watch as Lookout } from '../garmin/terrain'
import { type Contact, type Rule as Closeness, scan, sighting, type Watch as Heard } from '../garmin/traffic'
import * as alerts from './alert'
import * as autopilot from './director'
import { reading, type System } from './engine'
import type { Flight, Profile } from './flight'
import { clamp, D, decimals, FOOT, INCH, type Key, KNOT, MILE, MINUTE } from './paint'
import { need } from './perform'
import type { Alert, Course, Face, Pointer } from './primary'
import * as radios from './radio'
import * as rescues from './rescue'
import * as servos from './servo'
import { type Call, type Quiet, unsettled } from './stable'
import * as surfaces from './surface'

export interface World {
  database: Database | null
  relief: Relief | null
  variation: (place: Place) => number // east positive
}

// ---- what is set ----

export const RANGES = [250, 500, 750, 1000, 1500].map((f) => f * FOOT).concat([0.5, 0.75, 1, 1.5, 2.5, 5, 7.5, 10, 15, 25, 50, 75, 100, 150, 250, 500, 750, 1000].map((m) => m * MILE))
export type Feature = 'map' | 'traffic' | 'terrain' | 'weather' | 'plan' | 'chart' | 'checklist' | 'trip' | 'weight' | System
export interface Chart {
  up: 'north' | 'track' | 'heading'
  range: number
  automatic: boolean // the range follows the next fix
  held: { since: number; fix: Place | null; aloft: boolean } | null // set by hand meanwhile
  above: number | null // north up beyond this range
  terrain: 'off' | 'absolute' | 'relative' | 'both'
  detail: 0 | 1 | 2 | 3 // how much is left off
  shown: Record<Layer, boolean>
  reach: Partial<Record<Layer, number>> // each layer's furthest range
  vector: number // s ahead
  inset: 'off' | 'profile' | 'plan' | 'progress' // the window under the map
  along: 'automatic' | 'plan' | 'track' // what the side view is cut along
}
export interface Pane {
  feature: Feature
  chart: Chart
  middle: Place | null // where it has been panned to
  pointer: Place | null
  marked: Place | null // what the pointer measures from
  about: string // the airport or chart it shows
  row: number // the first line of a list
}
export interface Timer { count: number; from: number; up: boolean; running: boolean; words: string }
export interface Settings {
  wind: 0 | 1 | 2 | 3
  attack: 'on' | 'off' | 'automatic'
  vision: 'automatic' | 'flight' | 'off'
  pathways: boolean
  locator: boolean
  signs: boolean
  wires: boolean
  compass: boolean // headings along the horizon
  celsius: boolean
  metric: boolean
  hectopascals: boolean
  clock: 'zulu' | 'twelve' | 'twenty'
  offset: number // h from UTC
  layout: 'off' | 'inset' | 'rose' | 'inset traffic' | 'rose traffic' // the flight display's own map: in its corner, or in the rose
  scope: number // how far that map reaches where it shows traffic alone
  zoom: { most: number; least: number; hold: number } // automatic zoom: minutes to look ahead at the most and the least, and until a range set by hand is given up; 0 is no limit
  legend: boolean
  runway: { hard: boolean; length: number } // the least the nearest airports are to have
  buffer: number // m, round an airspace
  arrival: number | null // m from the destination that it is called at
  quiet: boolean // terrain warnings held off
  settled: Quiet // the calls of an approach that is not
  unwatched: boolean // SurfaceWatch inhibited
  height: 'below' | 'normal' | 'above' | 'all' // the traffic shown
  motion: 'none' | 'absolute' | 'relative'
  standby: boolean // the traffic system
  fields: string[] // of the data bar
  voice: 'female' | 'male'
}
export type Pointing = 'off' | 'nav1' | 'nav2' | 'gps' | 'glide' | 'fix'
export type Menu = 'top' | 'map' | 'layout' | 'overlays' | 'more' | 'terrain' | 'settings' | 'synthetic' | 'vision' | 'display' | 'attitude' | 'other' | 'wind' | 'units' | 'sensors' | 'air' | 'attitudes'
export interface Trip { distance: number; total: number; air: number; moving: number; fastest: number; used: number; departed: number | null; landed: number | null }
// Page is one of a controller's screens, with what it was opened on: a leg's key, a waypoint, a list to choose from or a value to ask for.
export interface Choice { words: string; value?: string; chosen?: boolean; off?: boolean; press: () => void }
export interface Ask {
  title: string
  kind: 'figures' | 'letters'
  text: string // as it stands, which the first figure typed replaces
  most: number // characters
  unit: string
  read?: (text: string) => string // how it is shown
  done: (text: string) => boolean // false where it is refused
  modes?: Choice[]
}
export type Spot = Waypoint | { identifier: string; place: Place }
// Draft is what a page is making before the pilot says so: a direct-to, a hold or a waypoint of their own.
export interface Draft {
  spot: Spot | null
  key: number | null // the leg it is, where it is one
  course: number | null // true
  altitude: number | null
  hold: { turn: 'left' | 'right'; outbound: boolean; course: number; timed: boolean; time: number; distance: number; until: number | null } | null // the course true, as the pilot gives it
  name: string
  mode: 'here' | 'radial' | 'degrees'
  radial: number // true
  distance: number
}
export interface Page { name: string; about?: string; key?: number; draft?: Draft; ask?: Ask; choices?: Choice[]; waypoint?: Spot; procedure?: { airport: Airport; procedure: Procedure; transition: Transition | null; runway: string }; pick?: (w: Spot) => void }
export interface Entry { text: string; at: number; fresh: boolean; refused: boolean } // what is being typed, whether the first figure replaces it, and whether it was turned down
export interface Controller {
  mode: 'map' | 'primary' | 'radio'
  pages: Page[] // the last is shown; none is the mode's home
  tab: Record<string, string>
  scroll: Record<string, number>
  entry: Entry | null
  touch: { x: number; y: number; from: { x: number; y: number }; began: number; name: string; scrolled: boolean } | null
  row: number // the line of a list picked
  volume: number // when its lower knob last changed a volume
  held: number | null // when its upper knob was pushed in
  cleaning: boolean
}

export interface Unit {
  profile: Profile
  name: string // the aircraft's registration
  time: number // s since power came on
  flight: Flight
  altitude: number // as the altimeter reads
  variation: number
  radio: radios.Radio
  heard: { nav1: radios.Heard | null; nav2: radios.Heard | null; time: number }
  marker: 'O' | 'M' | 'I' | null
  director: autopilot.Director
  navigator: guide.Navigator
  crew: alerts.Crew
  messages: alerts.Messages
  baro: { pressure: number; standard: boolean; preview: number | null }
  chosen: { heading: number; altitude: number | null; near: number } // the heading magnetic
  asked: { heading: number; course: number } // when each was last changed
  source: 'gps' | 'nav1' | 'nav2'
  courses: { nav1: number; nav2: number } // magnetic
  pointers: [Pointing, Pointing]
  minimums: { kind: 'off' | 'baro' | 'temperature'; altitude: number; temperature: number; stage: 'waiting' | 'armed' | 'called' | 'over' } // temperature: the field's, C
  bugs: string[]
  speeds: Record<string, number> // those changed from the profile's
  timers: [Timer, Timer, Timer] // the flight display's, and two of the pilot's own
  notices: { words: string; every: number; next: number }[] // the pilot's own messages
  settings: Settings
  panes: [Pane, Pane, Pane] // the one beside the flight display, and the map display's left and right
  inset: Pane // the flight display's own map
  split: boolean // the flight display shows its pane
  full: boolean // the map display shows one
  selected: 0 | 1 | 2
  backup: boolean // each display showing what both would
  sensed: number // the standby altimeter's own setting, Pa
  metric: boolean // whether it reads in metres
  menu: { name: Menu; since: number }
  controllers: [Controller, Controller]
  checklist: { list: number; item: number; done: Record<string, boolean> }
  profileOn: boolean // VNAV enabled
  away: { plan: plans.Plan; active: number | null } | null // the plan set aside by a direct-to off it
  standby: plans.Plan
  catalogue: plans.Plan[]
  fixes: { identifier: string; place: Place; words: string }[] // the pilot's own
  recent: string[]
  contacts: Contact[]
  hearing: Heard
  lookout: Lookout
  threats: Threat[]
  danger: { places: Place[]; level: 'warning' | 'caution' } | null
  cry: { words: string; level: alerts.Level; since: number }[]
  target: { on: boolean; name: string | null } // the contact picked out on the traffic map
  unsettled: Call | null // what is wrong with the approach being flown
  surface: surfaces.Surface // which runway it is on or coming to
  terrain: { state: 'well' | 'test' | 'absent' | 'failed'; until: number; lost: number | null; told: boolean } // whether the ground's warnings work: when a test of them ends, since when no ground is known here, and whether their loss has been said
  shouted: number // when a terrain warning was last said
  looked: number // when the terrain and traffic were last gone through
  alarmed: number // when the last traffic was warned of
  idle: number
  descent: number | null // when the automatic descent began
  rescue: rescues.Rescue | null
  trip: Trip
  load: { front: number; rear: number; baggage: number } // lb, as the pilot has entered it
  approached: string // which approach the radios were set for
  announced: string[] // the alerts already sounded
  cued: { name: string; start: boolean; end: boolean } // the descent called of, and which of its ends has been
  going: Record<string, number> // when each sound that goes on was last made
  slowed: boolean // the airspeed is on its way under the least the autopilot flies at
  servo: servos.Servo
  sounds: Sound[] // what is to be heard since the caller last took them
}
// Sound is a voice's words, first of what waits to be said where it cannot wait, or a tone.
export type Sound = { say: string; first?: true } | { ring: 'warning' | 'caution' | 'altitude' | 'message' | 'disconnect' | 'stall' | 'click' }
// hushed is whether Safe Return flies, which speaks to the passengers: the pilot's own calls and chimes are held back.
const hushed = (u: Unit): boolean => rescues.flying(u) && u.rescue!.phase !== 'warning'
const say = (u: Unit, words: string): void => { if (!hushed(u)) u.sounds.push({ say: words }) }
const chime = (u: Unit, ring: 'altitude' | 'message'): void => { if (!hushed(u)) u.sounds.push({ ring }) }
// again is whether a sound that goes on is due: as it begins, and then every so many seconds.
function again(u: Unit, name: string, on: boolean, every: number): boolean {
  if (!on) delete u.going[name]
  if (!on || u.time - (u.going[name] ?? -Infinity) < every) return false
  u.going[name] = u.time
  return true
}
// How often each goes, s. The guide gives the airspeed's; the rest are ours.
const EVERY = { warning: 2.5, disconnect: 0.72, stall: 0.6, stalled: 2.6, airspeed: 5 }
const TEST = 5 // s the terrain warnings' own test takes, a guess

export const chart = (range = 25 * MILE): Chart => ({
  up: 'north', range, automatic: false, held: null, above: null, terrain: 'absolute', detail: 0,
  shown: { terrain: true, obstacles: true, lines: true, airways: false, airspaces: true, large: true, medium: true, small: true, heliport: false, vor: true, dme: true, ndb: true, fix: true, runways: true, traffic: true, plan: true, missed: true, vector: true, grid: false, sight: false, intercept: true, fuel: true, glide: false, wind: true, ring: true },
  reach: { grid: MILE, obstacles: 10 * MILE, lines: 10 * MILE, airways: 50 * MILE, airspaces: 150 * MILE, large: 250 * MILE, medium: 100 * MILE, small: 50 * MILE, heliport: 25 * MILE, vor: 150 * MILE, dme: 150 * MILE, ndb: 50 * MILE, fix: 15 * MILE, runways: 15 * MILE, traffic: 50 * MILE },
  vector: 60, inset: 'off', along: 'automatic',
})
const pane = (feature: Feature): Pane => ({ feature, chart: chart(), middle: null, pointer: null, marked: null, about: '', row: 0 })
const controller = (mode: Controller['mode']): Controller => ({ mode, pages: [], tab: {}, scroll: {}, entry: null, touch: null, row: -1, volume: -Infinity, held: null, cleaning: false })
const timer = (words: string): Timer => ({ count: 0, from: 0, up: true, running: false, words })
const DECK: guide.Unit = { leave: 30 * MILE, arrive: 31 * MILE, bank: 25 * D, rate: 3 * D, descent: 3 * D, width: null }

// begin is the unit as power comes to it.
export function begin(profile: Profile, flight: Flight, name: string, w: World): Unit {
  const variation = w.variation(flight.place)
  const u: Unit = {
    profile, name, time: 0, flight, altitude: 0, variation,
    radio: radios.fresh(), heard: { nav1: null, nav2: null, time: -Infinity }, marker: null,
    director: autopilot.fresh(), navigator: guide.navigator(DECK, plans.fresh()), crew: alerts.quiet(), messages: {},
    baro: { pressure: Math.round(flight.setting / INCH * 100) / 100 * INCH, standard: false, preview: null },
    chosen: { heading: Math.round(turned(flight.heading - variation) / D) * D, altitude: null, near: Infinity }, asked: { heading: -Infinity, course: -Infinity },
    source: 'gps', courses: { nav1: 0, nav2: 0 }, pointers: ['off', 'off'], minimums: { kind: 'off', altitude: 0, temperature: 15, stage: 'waiting' },
    bugs: profile.speeds.filter((s) => s.group === 'general').map((s) => s.name), speeds: {},
    timers: [timer('PFD 1 Timer'), timer('User Timer 1'), timer('User Timer 2')], notices: [],
    settings: {
      zoom: { most: 0, least: 0, hold: 0 }, wind: 2, attack: 'automatic', vision: 'automatic', pathways: true, locator: true, signs: true, wires: true, compass: true, celsius: true, metric: false, hectopascals: false,
      clock: 'zulu', offset: 0, layout: 'off', scope: 6 * MILE, legend: false, runway: { hard: false, length: 0 }, buffer: 200 * FOOT, arrival: MILE, quiet: false, settled: { all: false, flaps: false, glide: false, wind: false }, unwatched: false, height: 'normal', motion: 'absolute', standby: false,
      fields: ['GS', 'DTK', 'TRK', 'ETE', 'DEST', 'FOD', 'ENR', 'DTG'], voice: 'female',
    },
    panes: [pane('map'), pane('map'), pane('traffic')], inset: pane('map'), split: false, full: false, selected: 1, backup: false, sensed: 101325, metric: false, menu: { name: 'top', since: 0 },
    controllers: [controller('map'), controller('radio')], checklist: { list: 0, item: 0, done: {} }, profileOn: true, away: null,
    standby: plans.fresh('Standby'), catalogue: [], fixes: [], recent: [], contacts: [], hearing: new Map(), lookout: lookout(), threats: [], danger: null, cry: [], target: { on: false, name: null }, unsettled: null, surface: surfaces.nowhere(), terrain: { state: 'well', until: 0, lost: null, told: false }, shouted: -Infinity, looked: -Infinity, alarmed: -Infinity,
    idle: 0, descent: null, rescue: null, trip: { distance: 0, total: 0, air: 0, moving: 0, fastest: 0, used: 0, departed: null, landed: null }, load: { front: 200, rear: 0, baggage: 0 }, approached: '', announced: [], cued: { name: '', start: false, end: false }, going: {}, slowed: false, servo: servos.rest(), sounds: [],
  }
  u.altitude = indicated(flight.pressure, shown(u))
  if (flight.grounded && !flight.engine.running) { // switched on before a flight, it asks for what it needs to know
    u.panes[0].feature = 'checklist'
    u.controllers[0].mode = 'primary'
    u.controllers[1].mode = 'map'
    u.controllers[1].pages = [{ name: 'initialization' }]
    proven(u)
  }
  return u
}

// ---- the altimeter ----

const height = (pressure: number) => 44330.77 * (1 - (pressure / 101325) ** 0.1902632)
export const indicated = (pressure: number, setting: number): number => pressure - height(setting)
export const shown = (u: Unit): number => (u.baro.standard ? 101325 : u.baro.pressure)
export function setting(u: Unit, clicks: number): void {
  const by = u.settings.hectopascals ? 100 : 0.01 * INCH
  const next = (from: number) => clamp(Math.round(from / by + clicks) * by, 28 * INCH, 31 * INCH)
  if (u.baro.standard) u.baro.preview = next(u.baro.preview ?? u.baro.pressure) // turned at standard it sets what comes back
  else u.baro.pressure = next(u.baro.pressure)
}
export function standard(u: Unit): void {
  if (u.baro.standard) u.baro = { pressure: u.baro.preview ?? u.baro.pressure, standard: false, preview: null }
  else u.baro.standard = true
}

// ---- navigation ----

export const magnetic = (u: Unit, bearing: number): number => turned(bearing - u.variation)
export const here = (u: Unit): guide.Here => ({ place: { ...u.flight.place, altitude: u.altitude }, track: u.flight.track, speed: u.flight.speed, climb: u.flight.climb, remote: false })
// direct flies straight to a waypoint: one of the plan's own, or any other, which then stands by itself.
// away is the pilot's flight plan while a direct-to somewhere off it is flown: it waits as it was, and is flown again when one
// of its legs is, or when the direct-to is removed.
export const filed = (u: Unit): plans.Plan => u.away?.plan ?? u.navigator.plan
export const edit = (u: Unit, plan: plans.Plan): void => { if (u.away) u.away.plan = plan; else guide.adopt(u.navigator, plan) }
function clear(u: Unit, plan: plans.Plan): void { // keys begin again in another plan, so none is carried over
  u.navigator.active = u.navigator.start = null
  guide.adopt(u.navigator, plan)
}
export function restore(u: Unit): void {
  if (!u.away) return
  const { plan, active } = u.away
  u.away = null
  clear(u, plan)
  if (active !== null) guide.activate(u.navigator, active)
}
// fly makes a leg of the pilot's plan the active one, along the plan's own path to it.
export function fly(u: Unit, key: number): boolean {
  restore(u)
  return guide.activate(u.navigator, key)
}
export interface How { course?: number; key?: number | null; altitude?: number | null; hold?: plans.Hold | null }
export function direct(u: Unit, waypoint: Waypoint | { identifier: string; place: Place }, how: How = {}): void {
  remember(u, waypoint.identifier)
  const n = u.navigator
  let at = how.key ?? plans.route(filed(u)).find((l) => l.name === waypoint.identifier && l.place)?.key ?? null
  if (at !== null) restore(u)
  else {
    const empty = plans.fresh()
    const next = 'kind' in waypoint ? plans.insert(empty, waypoint) : plans.point(empty, waypoint.identifier, waypoint.place)
    if (!u.away && n.legs.length) u.away = { plan: n.plan, active: n.active }
    clear(u, next)
    at = plans.route(next)[0]?.key ?? null
  }
  if (at === null) return
  const held = how.hold && plans.hold(n.plan, at, how.hold)
  if (held) guide.adopt(n, held)
  if (how.altitude != null) guide.adopt(n, plans.amend(n.plan, at, { chosen: { rule: 'at', altitude: how.altitude }, angle: null }))
  guide.direct(n, at, here(u), how.course)
  u.source = 'gps'
}
export const remember = (u: Unit, name: string): void => { u.recent = [name, ...u.recent.filter((n) => n !== name)].slice(0, 20) }

// final is the approach's runway end, its path down, and whether that path is published or our own.
export interface Final { airport: Airport; place: Place; bearing: number; length: number; width: number; name: string; slope: number; crossing: number; published: boolean; elevation: number }
export function final(u: Unit): Final | null {
  const plan = u.navigator.plan, loaded = plan.approach
  if (!loaded) return null
  const airport = plan.destination?.identifier === loaded.airport ? plan.destination : null
  if (!airport) return null
  for (const runway of airport.runways)
    for (const end of runway.ends)
      if (end.name === loaded.runway)
        return { airport, place: end.place, bearing: end.bearing, length: runway.length, width: runway.width, name: end.name, slope: loaded.slope ?? end.slope ?? 3 * D, crossing: loaded.crossing ?? end.crossing ?? 50 * FOOT, published: loaded.vertical, elevation: end.place.altitude }
  return null
}
const last = (u: Unit): boolean => { // on the approach's own legs, up to the runway
  const leg = u.navigator.legs.find((l) => l.key === u.navigator.active)
  return !!leg && leg.segment === 'approach' && !u.navigator.missed
}
function slide(u: Unit): guide.Glide | null {
  const f = final(u)
  if (!f || !last(u) || !u.flight.position) return null
  const at = { ...u.flight.place, altitude: u.altitude }, g = geodesic(f.place, at)
  if (g.distance > 25 * MILE || Math.abs(signed(g.bearing - f.bearing - Math.PI)) > 35 * D) return null
  return guide.glide(f.place, f.crossing, f.slope, at, f.published)
}
export const ROLE: Record<string, string> = { initial: 'iaf', intermediate: 'if', final: 'faf', missed: 'map' }

type Station = 'nav1' | 'nav2'
const station = (u: Unit) => (u.source === 'gps' ? null : u.heard[u.source])
// sense is what the flight director goes by. Its bearings are true.
export function sense(u: Unit): autopilot.Sense {
  const f = u.flight, r = guide.read(u.navigator, here(u)), h = station(u)
  let path: autopilot.Sense['path'] = null
  if (u.source === 'gps') {
    if (r && !r.heading && f.position) path = { course: r.course, across: r.across, curve: guide.steer(u.navigator, here(u))?.curve ?? 0, scale: r.scale }
  } else if (h) {
    const course = h.course ?? u.courses[u.source as Station] + h.variation, off = radios.deviation(h, course)
    path = { course, across: h.distance * Math.sin(off.angle), curve: 0, scale: Math.max(100, h.distance * Math.tan(radios.FULL[h.kind])) }
  }
  const along = f.speed, g = slide(u), v = u.profileOn ? guide.vertical(u.navigator, here(u)) : null, end = final(u)
  let glide: autopilot.Sense['glide'] = null
  if (u.source === 'gps' && g && end) glide = { kind: 'GP', deviation: g.deviation, climb: -along * Math.tan(end.slope) }
  else if (h?.slope) glide = { kind: 'GS', deviation: h.slope.deviation * h.distance * Math.tan(0.7 * D), climb: -along * Math.tan(3 * D) }
  const i = f.flap > 0.75 ? 2 : f.flap > 0.25 ? 1 : 0
  return {
    grounded: f.grounded, stalling: f.stalling, pitch: f.pitch, roll: f.roll, heading: f.heading, track: f.track, airspeed: f.airspeed, quickening: f.quickening, true: f.true, speed: f.speed,
    altitude: u.altitude, climb: f.climb, chosen: { heading: turned(u.chosen.heading + u.variation), altitude: u.chosen.altitude },
    source: h ? h.kind : u.source === 'gps' ? 'GPS' : 'VOR', path, glide,
    descent: v ? { altitude: v.target.altitude, deviation: v.deviation, climb: v.path } : null,
    protect: { slow: u.profile.protect.slow[i] * KNOT, fast: u.profile.protect.fast[i] * KNOT }, change: [u.profile.change[0] * KNOT, u.profile.change[1] * KNOT],
  }
}

// ---- the panel's knobs and keys ----

const awake = (u: Unit) => { u.idle = 0 }
export function press(u: Unit, key: autopilot.Key): boolean {
  awake(u)
  if (rescues.flying(u) && key === 'AP') { rescues.cancel(u); return true }
  if (u.descent && key === 'AP') u.descent = null
  return autopilot.press(u.director, key, sense(u))
}
export function release(u: Unit): void { // the red button on the stick
  awake(u)
  if (u.rescue) rescues.cancel(u)
  u.descent = null
  autopilot.disconnect(u.director)
}
// trimmed is the trim switch on the stick, moved with the autopilot in: the autopilot lets go by itself, warning until the red button is pressed.
export function trimmed(u: Unit): void {
  if (!u.director.autopilot || rescues.flying(u)) return
  awake(u)
  u.descent = null
  autopilot.disconnect(u.director, true)
}
export const around = (u: Unit): void => {
  awake(u)
  autopilot.around(u.director, sense(u))
  if (last(u) || u.navigator.suspended) {
    guide.begin(u.navigator)
    if (u.navigator.suspended) guide.resume(u.navigator)
  }
}
export const wheel = (u: Unit, clicks: number): void => autopilot.wheel(u.director, clicks, sense(u))
export function heading(u: Unit, clicks: number): void {
  u.chosen.heading = turned(Math.round(u.chosen.heading / D + clicks) * D)
  u.asked.heading = u.time
  autopilot.swing(u.director, clicks * D)
}
export function ahead(u: Unit): void { // the heading knob pushed
  u.chosen.heading = turned(Math.round(magnetic(u, u.flight.heading) / D) * D)
  u.asked.heading = u.time
  if (u.director.lateral === 'HDG') u.director.sweep = signed(u.chosen.heading + u.variation - u.flight.heading)
}
export function altitude(u: Unit, clicks: number): void {
  const from = u.chosen.altitude ?? Math.round(u.altitude / FOOT / 100) * 100 * FOOT
  const feet = from / FOOT / 100
  const next = clicks > 0 ? Math.floor(feet + 1e-6) + clicks : Math.ceil(feet - 1e-6) + clicks
  u.chosen = { ...u.chosen, altitude: clamp(next * 100, -1000, 50000) * FOOT, near: Infinity }
  autopilot.choose(u.director, sense(u))
}
export function level(u: Unit): void { // the altitude knob pushed
  u.chosen = { ...u.chosen, altitude: Math.round(u.altitude / FOOT / 10) * 10 * FOOT, near: Infinity }
}
// navigate steps the needle through GPS and the two radios.
export function navigate(u: Unit, source?: Unit['source']): void {
  u.source = source ?? (u.source === 'gps' ? 'nav1' : u.source === 'nav1' ? 'nav2' : 'gps')
  autopilot.switched(u.director, sense(u))
}
// observe is the OBS key, and SUSP while the plan is held.
export function observe(u: Unit): void {
  const n = u.navigator
  if (n.observed !== null) guide.observe(n, null)
  else if (n.suspended) guide.resume(n)
  else {
    const r = guide.read(n, here(u))
    if (r) guide.observe(n, r.course)
  }
}
export function course(u: Unit, clicks: number): void { // the needle's own course, where it has one to set
  u.asked.course = u.time
  if (u.source === 'gps') {
    if (u.navigator.observed !== null) guide.observe(u.navigator, turned(u.navigator.observed + clicks * D))
  } else u.courses[u.source] = turned(Math.round(u.courses[u.source] / D + clicks) * D)
}
export function centre(u: Unit): void {
  u.asked.course = u.time
  if (u.source === 'gps') {
    const r = guide.read(u.navigator, here(u))
    if (u.navigator.observed !== null && r) guide.observe(u.navigator, r.bearing)
  } else {
    const h = u.heard[u.source]
    if (h) u.courses[u.source] = Math.round(turned(h.radial + Math.PI - h.variation) / D) * D
  }
}
// the flight display's own maps, as their softkeys and buttons name them
export const LAYOUTS: readonly (readonly [string, Settings['layout']])[] = [['Map Off', 'off'], ['Inset Map', 'inset'], ['HSI Map', 'rose'], ['Inset Traffic', 'inset traffic'], ['HSI Traffic', 'rose traffic']]
export const PAIRS = [[1, 2], [2, 6], [6, 12], [12, 24], [24, 40]] as const // NM: the traffic map's two rings
const toward = (u: Unit): Place | null => u.navigator.legs.find((l) => l.key === u.navigator.active)?.place ?? null // the fix being flown to
export function range(u: Unit, p: Pane, clicks: number): void {
  if (p === u.inset && u.settings.layout.endsWith('traffic')) {
    const reaches = PAIRS.map((r) => r[1] * MILE)
    u.settings.scope = reaches[clamp(reaches.findIndex((r) => r >= u.settings.scope - 1) + clicks, 0, reaches.length - 1)]
    return
  }
  const ranges = p.feature === 'traffic' ? PAIRS.map((r) => r[1] * MILE) : RANGES
  const i = ranges.findIndex((r) => r >= p.chart.range - 1)
  p.chart.range = ranges[clamp((i < 0 ? ranges.length - 1 : i) + clicks, 0, ranges.length - 1)]
  if (p.chart.automatic) p.chart.held = { since: u.time, fix: toward(u), aloft: !u.flight.grounded }
}

// ---- checklists ----

// zoomed is automatic zoom: the closest range that shows the fix being flown to, or the traffic or the ground just warned of. It is left alone while the pilot points at the map, and where they have set a range by hand, until the next fix, a warning, the take-off or its time is up.
function zoomed(u: Unit, p: Pane, warned: boolean): void {
  const h = p.chart, s = u.settings.zoom, far = (q: Place) => geodesic(u.flight.place, q).distance
  if (!h.automatic || p.pointer) return
  if (h.held && (warned || h.held.fix?.latitude !== toward(u)?.latitude || h.held.fix?.longitude !== toward(u)?.longitude || h.held.aloft === u.flight.grounded || (s.hold > 0 && u.time - h.held.since > s.hold * 60))) h.held = null
  if (h.held) return
  if (u.danger) { h.range = zoom(RANGES, Math.min(...u.danger.places.map(far))); return }
  const advisories = h.shown.traffic ? u.contacts.filter((c) => c.level === 'advisory') : []
  if (advisories.length) { h.range = zoom(RANGES, Math.max(...advisories.map((c) => c.distance))); return }
  const to = toward(u)
  if (to) h.range = zoom(RANGES, far(to), Math.max(0.75 * MILE, s.least * 60 * u.flight.speed), s.most > 0 ? Math.max(0.75 * MILE, s.most * 60 * u.flight.speed) : Infinity)
}
export const lists = (u: Unit) => u.profile.lists
const tick = (u: Unit) => `${u.checklist.list}.${u.checklist.item}`
export function scroll(u: Unit, clicks: number): void {
  const items = lists(u)[u.checklist.list]?.items.length ?? 0
  u.checklist.item = clamp(u.checklist.item + clicks, 0, items) // the last is the question whether to go on to the next
}
export function check(u: Unit): void {
  const list = lists(u)[u.checklist.list]
  if (!list) return
  if (u.checklist.item >= list.items.length) {
    if (u.checklist.list + 1 < lists(u).length) u.checklist = { ...u.checklist, list: u.checklist.list + 1, item: 0 }
    return
  }
  const was = !!u.checklist.done[tick(u)]
  u.checklist.done[tick(u)] = !was
  if (!was) scroll(u, 1)
}
export const finished = (u: Unit, list: number): boolean => lists(u)[list].items.every((_, i) => u.checklist.done[`${list}.${i}`])

// ---- softkeys ----

const REVERT = 45 // s a lower level stands untouched
const SOURCES: Pointing[] = ['off', 'nav1', 'nav2', 'gps']
const POINTED: Record<Pointing, string> = { off: 'Off', nav1: 'NAV1', nav2: 'NAV2', gps: 'GPS', glide: 'BEST GLIDE', fix: 'WPT' }
type Soft = { key: Key; press?: (u: Unit) => void; open?: Menu } | null
const NEEDLE = { gps: 'GPS', nav1: 'NAV1', nav2: 'NAV2' }
const cycle = <T>(list: readonly T[], now: T): T => list[(list.indexOf(now) + 1) % list.length]

// keys are the twelve under the flight display, by the level they are at (tables 1-1 and 1-2), or the seven it has
// beside a pane. The last tells of the worst alert not yet acknowledged, and acknowledges it.
const TOLD = { warning: 'WARNING', caution: 'CAUTION', advisory: 'ALERTS' } as const
export function keys(u: Unit): Soft[] {
  const narrow = u.split || u.backup, list = menu(u, narrow), last = narrow ? 6 : 11, told = alerts.calling(u.crew)
  while (list.length <= last) list.push(null)
  if (told) list[last] = { key: { words: [TOLD[told]], tone: u.time % 1 < 0.5 ? told : undefined }, press: (v) => alerts.acknowledge(v.crew) }
  return list
}
function menu(u: Unit, narrow: boolean): Soft[] {
  const s = u.settings, n = u.navigator, inset = u.inset.chart
  const lamp = (words: string[], on: boolean, press: (u: Unit) => void, off = false): Soft => ({ key: { words, lamp: on, off }, press: off ? undefined : press })
  const go = (words: string[], open: Menu, off = false): Soft => ({ key: { words, off }, open: off ? undefined : open })
  const pick = <T>(words: string[], now: T, value: T, set: (v: T) => void): Soft => lamp(words, now === value, () => set(value))
  const absent = (words: string[], value?: string): Soft => ({ key: { words, value, off: true } })
  const row = (back: Menu, ...list: Soft[]): Soft[] => { while (list.length < (narrow ? 5 : 10)) list.push(null); return [...list, { key: { words: ['Back'] }, open: back }] }
  const watched = n.observed !== null || n.suspended
  const obs = lamp([n.suspended && n.observed === null ? 'SUSP' : 'OBS'], watched, observe, u.source !== 'gps' || n.active === null)
  const active: Soft = { key: { words: ['Active NAV'], value: NEEDLE[u.source] }, press: (v) => navigate(v) }
  const bearing = (i: 0 | 1): Soft => ({ key: { words: [`Bearing ${i + 1}`], value: POINTED[u.pointers[i]] }, press: (v) => { v.pointers[i] = cycle(SOURCES, v.pointers[i]) } })
  const mapped = s.layout === 'inset' || s.layout === 'rose'
  const turn = (name: string, clicks: number): Soft => ({ key: { words: ['Map', name], off: s.layout === 'off' }, press: (v) => range(v, v.inset, clicks) }), ranges = [turn('Range -', -1), turn('Range +', 1)]
  const detail: Soft = { key: { words: ['Detail'], value: ['All', 'DCLTR 1', 'DCLTR 2', 'Least'][inset.detail], off: !mapped }, press: (v) => { v.inset.chart.detail = ((v.inset.chart.detail + 1) % 4) as Chart['detail'] } }
  const traffic = lamp(['Traffic'], inset.shown.traffic, (v) => { v.inset.chart.shown.traffic = !v.inset.chart.shown.traffic }, !mapped)
  const terrain = go(['Terrain', 'Settings'], 'terrain', !mapped), legend = absent(['Weather', 'Legend']), link = absent(['Data Link', 'Settings']), weather = absent(['WX Overlay'], 'Off')
  const mode: Soft = { key: { words: ['PFD Mode'], value: u.split ? 'Split' : 'Full' }, press: (v) => split(v, !v.split) }
  const vision = go(['SVT Mode'], 'vision'), shown = go(['SVT', 'Settings'], 'display', s.vision === 'off'), instruments = go(['Attitude', 'Instruments'], 'attitude'), sensors = go(['Sensors'], 'sensors')
  switch (u.menu.name) {
    case 'top':
      return narrow
        ? [lamp(['Traffic'], u.panes[0].feature === 'traffic', (v) => { v.panes[0].feature = v.panes[0].feature === 'traffic' ? 'map' : 'traffic' }), go(['PFD', 'Settings'], 'settings'), obs, active, go(['PFD Map', 'Settings'], 'map')]
        : [...ranges, go(['PFD Map', 'Settings'], 'map'), lamp(['Traffic', 'Map'], s.layout === 'inset traffic', (v) => { v.settings.layout = v.settings.layout === 'inset traffic' ? 'off' : 'inset traffic' }), go(['PFD', 'Settings'], 'settings'), obs, active, sensors]
    case 'map':
      return narrow ? row('top', go(['HSI Map', 'Layout'], 'layout'), ...ranges, go(['Map', 'Overlays'], 'overlays', !mapped)) : row('top', go(['Map', 'Layout'], 'layout'), detail, legend, traffic, terrain, link, weather)
    case 'overlays':
      return row('map', terrain, link, weather, absent(['Datalink', 'Lightning']), go(['More'], 'more'))
    case 'more':
      return row('overlays', absent(['METAR']), detail, legend, traffic)
    case 'layout':
      return row('map', ...LAYOUTS.filter(([, value]) => !narrow || !value.startsWith('inset')).map(([name, value]) => pick<Settings['layout']>(name.split(' '), s.layout, value, (v) => { s.layout = v })))
    case 'terrain': {
      const set = (v: Chart['terrain']) => { inset.terrain = v }, now = inset.terrain
      return row(narrow ? 'overlays' : 'map', pick(['Off'], now, 'off', set), pick(['Absolute'], now, 'absolute', set), pick(['Relative'], now, 'relative', set), pick(['Absolute +', 'Relative'], now, 'both', set))
    }
    case 'settings':
      return row('top', ...(narrow ? [go(['Attitude', 'Settings'], 'synthetic'), mode] : [vision, shown, instruments, mode]), bearing(0), bearing(1), go(['Other PFD', 'Settings'], 'other'))
    case 'synthetic':
      return row('settings', vision, shown, instruments)
    case 'vision': {
      const set = (v: Settings['vision']) => { s.vision = v }
      return row(narrow ? 'synthetic' : 'settings', pick(['Auto'], s.vision, 'automatic', set), pick(['Flight'], s.vision, 'flight', set), pick(['Off'], s.vision, 'off', set))
    }
    case 'display':
      return row(narrow ? 'synthetic' : 'settings', lamp(['Pathways'], s.pathways, (v) => { v.settings.pathways = !v.settings.pathways }), lamp(['Runway', 'Locator'], s.locator, (v) => { v.settings.locator = !v.settings.locator }), lamp(['Airport', 'Signs'], s.signs, (v) => { v.settings.signs = !v.settings.signs }), lamp(['Wire'], s.wires, (v) => { v.settings.wires = !v.settings.wires }))
    case 'attitude':
      return row(narrow ? 'synthetic' : 'settings', lamp(['Horizon', 'Heading'], s.compass, (v) => { v.settings.compass = !v.settings.compass }))
    case 'other':
      return row('settings', go(['Wind'], 'wind'), { key: { words: ['AOA'], value: { automatic: 'Auto', on: 'On', off: 'Off' }[s.attack] }, press: (v) => { v.settings.attack = cycle(['automatic', 'on', 'off'] as const, v.settings.attack) } }, go(['Altitude', 'Units'], 'units'), ...(narrow ? [sensors] : []))
    case 'wind': {
      const set = (v: Settings['wind']) => { s.wind = v }
      return row('other', pick(['➝DEG KT'], s.wind, 2, set), pick(['↑➝KT'], s.wind, 1, set), pick(['Off'], s.wind, 0, set))
    }
    case 'units':
      return row('other', lamp(['Meters'], s.metric, (v) => { v.settings.metric = !v.settings.metric }), pick(['IN'], s.hectopascals, false, (v) => { s.hectopascals = v }), pick(['HPA'], s.hectopascals, true, (v) => { s.hectopascals = v }))
    case 'sensors':
      return row(narrow ? 'other' : 'top', go(['ADC', 'Settings'], 'air'), go(['AHRS', 'Settings'], 'attitudes'))
    case 'air':
      return row('sensors', lamp(['ADC 1'], true, () => undefined))
    case 'attitudes':
      return row('sensors', lamp(['AHRS 1'], true, () => undefined), lamp(['AHRS 2'], false, () => undefined))
  }
}
export function softkey(u: Unit, n: number): void {
  awake(u)
  const key = keys(u)[n]
  if (!key || key.key.off) return
  key.press?.(u)
  u.menu = { name: key.open ?? u.menu.name, since: u.time }
}
export function split(u: Unit, on: boolean): void {
  u.split = on
  if (on && u.settings.layout.startsWith('inset')) u.settings.layout = 'off' // there is no room for it beside a pane
  if (!on && u.selected === 0) u.selected = 1
  u.menu = { name: 'top', since: u.time }
}

// ---- a step ----

// Terrain and obstacles as a class B terrain warning system of RTCA DO-161A and TSO-C151 has them.
const graph = (points: readonly (readonly [number, number])[], x: number, y: number) => points.map(([a, b]) => [a * x, b * y] as const)
export const HAZARD: Limits = {
  look: { caution: 60, warning: 30 }, near: 1, delay: { caution: 3, warning: 1 }, width: { least: 0.1 * MILE, spread: 0.05 },
  clearance: graph([[0.5, 0], [1.7, 100], [3.3, 160], [5, 300], [13, 300], [15, 500]], MILE, FOOT), cautions: true, quiet: { height: 200 * FOOT, distance: 0.5 * MILE }, slow: 60 * KNOT,
  descent: { caution: graph([[1300, 0], [2400, 1500], [4900, 3070], [12000, 5500]], MINUTE, FOOT), warning: graph([[1300, 0], [2400, 1200], [4900, 2450], [12000, 4400]], MINUTE, FOOT) },
  premature: graph([[0.5, 0], [1, 120], [2, 205], [3, 265], [5, 350], [10, 420], [13, 500], [14, 540], [15, 700]], MILE, FOOT),
  sink: { loss: graph([[50, 10], [700, 70]], FOOT, FOOT), rate: graph([[50, 80], [700, 500]], FOOT, MINUTE), height: 700 * FOOT, distance: 5 * MILE, turn: 110 * D }, calls: [500 * FOOT], datum: 5 * MILE,
}
const CLOSE: [Closeness, Closeness] = [ // near the ground, and away from it
  { time: 20, height: 600 * FOOT, range: 0.2 * MILE, silent: { time: 15, range: 0.2 * MILE } },
  { time: 30, height: 800 * FOOT, range: 0.55 * MILE, silent: { time: 20, range: 0.55 * MILE } },
]
const SPAN = { below: [-9000, 2700], normal: [-2700, 2700], above: [-2700, 9000], all: [-1e6, 1e6] }
// tells is what a terrain alert puts on the flight display and over the map, and what it says (table 6-14).
export function tells(a: Threat): { cry: string; over: string; words: string } {
  const what = a.threat, upper = what.toUpperCase(), name = `${upper[0]}${what.slice(1)}`, warning = a.level === 'warning'
  switch (a.kind) {
    case 'descent': return warning ? { cry: 'PULL UP', over: 'PULL-UP', words: 'Pull up' } : { cry: 'TERRAIN', over: 'SINK RATE', words: 'Sink rate' }
    case 'impact': return warning ? { cry: 'PULL UP', over: `${upper} AHEAD - PULL-UP`, words: `${name} ahead, pull up; ${what} ahead, pull up` } : { cry: 'TERRAIN', over: `${upper} AHEAD`, words: `${name} ahead; ${what} ahead` }
    case 'clearance': return warning ? { cry: 'PULL UP', over: `${upper} - PULL-UP`, words: `${name}, ${what}; pull up, pull up` } : { cry: 'TERRAIN', over: `CAUTION - ${upper}`, words: `Caution, ${what}; caution, ${what}` }
    case 'premature': return { cry: 'TERRAIN', over: 'TOO LOW - TERRAIN', words: 'Too low, terrain' }
    case 'sink': return { cry: 'TERRAIN', over: 'DONT SINK', words: "Don't sink" }
    case 'call': return { cry: '', over: '', words: 'Five hundred' }
  }
}
const CLOCK = ['', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve']

// aim picks out a contact on the traffic map: the nearest, then those further out, or nearer, in turn.
export function aim(u: Unit, clicks: number): void {
  const near = [...u.contacts].sort((a, b) => a.distance - b.distance), at = near.findIndex((t) => t.identifier === u.target.name)
  u.target.name = near[at < 0 ? 0 : clamp(at + Math.sign(clicks), 0, near.length - 1)]?.identifier ?? null
}

function about(u: Unit, w: World): void {
  const f = u.flight, s = u.settings
  const own = { place: f.place, track: f.track, heading: f.heading, speed: f.speed, climb: f.climb }
  const low = f.height !== null && f.height < 1500 * FOOT
  const [under, over] = SPAN[s.height]
  const was = new Set(u.contacts.filter((c) => c.level === 'advisory').map((c) => c.identifier))
  const contacts = s.standby ? [] : scan(u.hearing, own, f.others, { rule: CLOSE[low ? 0 : 1], near: { range: 6 * MILE, height: 1200 * FOOT }, reach: { range: 40 * MILE, height: 10000 * FOOT }, most: 30 }, u.time)
  u.contacts = contacts.filter((c) => c.level === 'advisory' || c.height === null || (c.height >= under * FOOT && c.height <= over * FOOT))
  const fresh = contacts.filter((c) => c.level === 'advisory' && !was.has(c.identifier))
  if (fresh.length) {
    u.alarmed = u.time
    // a flight display that stands alone shows it: on the map it has, or on one that comes up by itself
    if (!u.split && !u.backup && u.settings.layout === 'off') u.settings.layout = 'inset traffic'
    else if (!u.split && !u.backup) u.inset.chart.shown.traffic = true
  }
  for (const c of fresh)
    if (!(f.height !== null && f.height < 400 * FOOT)) {
      const at = sighting(c)
      say(u, `Traffic, ${CLOCK[at.clock]} o'clock, ${at.height === null ? '' : at.height === 'same' ? 'same altitude, ' : `${at.height}, `}${at.miles === 0 ? 'less than one mile' : at.miles > 10 ? 'more than ten miles' : at.miles === 1 ? 'one mile' : `${CLOCK[at.miles]} miles`}`)
    }
  u.cry = []
  const cry = (words: string, level: alerts.Level, since = -Infinity) => { if (words) u.cry.push({ words, level, since }) }
  const threatened = !!u.danger
  proving(u, w)
  if (!f.position) { u.threats = []; u.danger = null }
  if (w.relief && f.position) {
    const near = w.database ? w.database.within(f.place, 40 * MILE, ['airport', 'heliport']).map((x) => x.record as Airport) : []
    const out = look(u.lookout, HAZARD, w.relief, { place: f.place, track: f.track, speed: f.speed, climb: f.climb, turn: f.turn }, near, u.navigator.plan.destination, w.database?.obstacles(f.place, 10 * MILE) ?? [], w.database?.lines(f.place, 10 * MILE) ?? [], s.quiet)
    const before = u.threats[0]
    u.threats = f.grounded ? [] : out.alerts
    const worst = u.threats[0]
    if (worst) {
      const told = tells(worst)
      cry(told.cry, worst.level === 'warning' ? 'warning' : 'caution')
      if (!before || before.kind !== worst.kind || before.level !== worst.level || (worst.level === 'warning' && u.time - u.shouted > 3)) {
        say(u, told.words)
        u.shouted = u.time
      }
    }
    u.danger = out.danger.length ? { places: out.danger, level: worst?.level === 'warning' ? 'warning' : 'caution' } : null
  }
  const works = u.terrain.state
  cry({ well: s.quiet ? 'TAWS INH' : '', test: 'TAWS TEST', absent: 'TAWS N/A', failed: 'TAWS FAIL' }[works], works === 'absent' || works === 'failed' ? 'caution' : 'advisory')
  if (contacts.some((c) => c.level === 'advisory')) cry('TRAFFIC', 'caution', u.alarmed)
  if (!f.grounded && u.radio.mode === 'standby') cry('XPDR STBY', 'caution')
  for (const p of [...u.panes, u.inset]) zoomed(u, p, fresh.length > 0 || (!!u.danger && !threatened))
}

// proven starts the terrain warnings' own test.
export const proven = (u: Unit): void => { u.terrain = { ...u.terrain, state: 'test', until: u.time + TEST } }
// proving follows whether the terrain warnings can be trusted, and says when that changes (table 6-16).
function proving(u: Unit, w: World): void {
  const t = u.terrain, f = u.flight, was = t.state
  t.lost = f.position && w.relief?.at(f.place) ? null : (t.lost ?? u.time)
  t.state = u.time < t.until ? 'test' : !w.relief || (!w.database && u.time > 60) ? 'failed' : t.lost !== null && u.time - t.lost >= 5 ? 'absent' : 'well'
  if (t.state === was) return
  if (t.state === 'failed') say(u, 'TAWS system failure')
  else if (t.state === 'absent' && !f.grounded) say(u, 'TAWS not available')
  else if (t.state === 'well' && t.told) say(u, 'TAWS available')
  else if (t.state === 'well' && was === 'test') chime(u, 'message')
  if (t.state !== 'test') t.told = t.state === 'failed' || (t.state === 'absent' && !f.grounded)
}

// entered is the runway the pilot has given: on a PERF page, or in the flight plan.
function entered(u: Unit, w: World, which: 'takeoff' | 'landing'): surfaces.Entered | null {
  const plan = u.navigator.plan, runway = u.controllers.map((c) => c.tab[which]).find(Boolean) ?? plan[which === 'takeoff' ? 'departure' : 'approach']?.runway
  const airport = (which === 'takeoff' ? plan.origin : plan.destination)?.identifier ?? w.database?.nearest(u.flight.place, ['airport'], 1)[0]?.record.identifier
  return runway && airport ? { airport, runway } : null
}
// surface follows the runways about, and calls where a take-off or a landing goes wrong.
function surface(u: Unit, w: World): void {
  const f = u.flight
  if (!w.database || !f.position || u.settings.unwatched || u.backup || hushed(u)) { u.surface = surfaces.nowhere(); return }
  const wants = (which: 'takeoff' | 'landing', part: 'roll' | 'obstacle') => (x: surfaces.Way) => need(f, u.profile, which, x.bearing, x.altitude)[part]
  const all = surfaces.ways(w.database.within(f.place, 5 * MILE, ['airport']).map((x) => x.record as Airport), f.place)
  u.surface = surfaces.step(u.surface, { ...f, power: f.engine.power }, all, {
    takeoff: entered(u, w, 'takeoff'), landing: entered(u, w, 'landing'), destination: u.navigator.plan.destination?.identifier ?? null, roll: wants('takeoff', 'roll'), stop: wants('landing', 'obstacle'),
  })
  const words = surfaces.spoken(u.surface)
  if (words) say(u, words)
}

// settle watches the approach being flown.
function settle(u: Unit): void {
  const f = u.flight, end = last(u) && !f.grounded && f.position ? final(u) : null, before = u.unsettled?.words
  u.unsettled = null
  if (!end) return
  const g = geodesic(end.place, f.place), off = g.bearing - end.bearing - Math.PI, n = needle(u), p = u.source === 'gps' ? slide(u) : null, h = station(u)
  const over = u.altitude - end.elevation, standard = 288.15 - 0.0065 * end.elevation, air = f.outside + 0.0065 * (f.place.altitude - end.elevation) + 273.15
  u.unsettled = unsettled({
    instrument: u.navigator.plan.approach!.guidance !== 'visual', before: g.distance * Math.cos(off), aside: g.distance * Math.sin(off), length: end.length, width: end.width, height: f.height,
    altimeter: over * (air / standard), satellite: f.place.altitude - end.elevation, path: n && n.across !== null ? n.across / n.scale : null,
    glide: p ? { kind: 'GP', deviation: p.deviation / p.scale } : h?.kind === 'LOC' && h.slope ? { kind: 'GS', deviation: h.slope.deviation } : null, flap: f.flap,
  }, u.settings.settled)
  if (u.unsettled && u.unsettled.words !== before) say(u, u.unsettled.spoken)
}

function tuned(u: Unit, w: World): void {
  const at = { ...u.flight.place, altitude: u.flight.place.altitude }
  u.heard = { nav1: radios.receive(u.radio.tuned.nav1.active, w.database, at), nav2: radios.receive(u.radio.tuned.nav2.active, w.database, at), time: u.time }
  const h = u.heard.nav1?.kind === 'LOC' ? u.heard.nav1 : u.heard.nav2
  const airport = h ? (w.database?.within(at, 25 * MILE, ['airport']).map((x) => x.record as Airport).find((a) => h.identifier.startsWith(a.identifier)) ?? null) : null
  u.marker = radios.marker(h, airport, at, u.radio.sensitive)
  // an ILS approach tunes itself, and the needle goes over to it once its course is met
  const loaded = u.navigator.plan.approach, name = loaded ? `${loaded.airport} ${loaded.name}` : ''
  if (loaded && name !== u.approached && (loaded.guidance === 'ils' || loaded.guidance === 'localiser')) {
    const f = u.navigator.plan.destination?.frequencies.find((x) => x.use === 'ILS' && x.name === loaded.runway)
    if (f) for (const set of ['nav1', 'nav2'] as const) radios.put(u.radio, set, 'active', Math.round(f.value * 1e6))
  }
  u.approached = name
  if (u.source === 'gps' && last(u) && loaded?.guidance === 'ils' && u.heard.nav1?.kind === 'LOC' && Math.abs(radios.deviation(u.heard.nav1, 0).across) < 1) u.source = 'nav1'
}

// step brings the unit up to a frame. What is worth saying aloud is left in spoken.
export function step(u: Unit, f: Flight, w: World, dt: number): void {
  u.time += dt
  const before = u.flight
  u.flight = f
  u.idle += dt
  u.variation = w.variation(f.place)
  u.altitude = indicated(f.pressure, shown(u))
  if (u.menu.name !== 'top' && u.time - u.menu.since > REVERT) u.menu = { name: 'top', since: u.time }

  const at = here(u)
  at.remote = !u.navigator.plan.destination && !(w.database?.within(f.place, 200 * MILE, ['airport']).length ?? 1)
  guide.step(u.navigator, at)
  if (u.time - u.heard.time > 0.5) tuned(u, w)
  if (u.time - u.looked > 0.5 || u.time < u.looked) { u.looked = u.time; about(u, w); settle(u); surface(u, w) }

  if (u.rescue) rescues.step(u, w, dt)
  const now = sense(u)
  autopilot.step(u.director, now, dt)
  // the autopilot let go by hand sounds for three seconds, by itself until the button on the stick, which stops either
  const d = u.director, gone = d.notice
  if (again(u, 'disconnect', !!gone && gone.what !== 'damper' && (gone.automatic || d.time - gone.time < 3), EVERY.disconnect)) u.sounds.push({ ring: 'disconnect' })
  if (again(u, 'stall', f.stalling, EVERY.stall)) u.sounds.push({ ring: 'stall' })
  if (again(u, 'stalled', f.stalling, EVERY.stalled)) u.sounds.push({ say: 'Stall, stall, stall', first: true })
  slowing(u, now)

  // the altitude chosen: what is called on the way to it
  if (u.chosen.altitude !== null) {
    const off = Math.abs(u.altitude - u.chosen.altitude)
    if (off < 200 * FOOT) u.chosen.near = u.chosen.near === Infinity ? 0 : u.chosen.near + dt
  }
  call(u, before)
  const v = descending(u)
  const l: alerts.Look = {
    flight: f, profile: u.profile, read: reading(f, u.profile), director: u.director, altitude: u.altitude, chosen: u.chosen.altitude,
    path: now.path ? { course: now.path.course, across: now.path.across } : null, descent: v && v.descent > 0 ? v.time : null, idle: u.idle, rescue: !u.rescue ? 'off' : u.rescue.phase === 'warning' ? 'soon' : u.rescue.phase === 'over' ? 'off' : 'on',
    unwatched: u.settings.unwatched,
  }
  if (servos.overworked(u.servo) && !u.director.autopilot) { // a pilot who keeps leaning on the protection is taken to have lost the aircraft
    u.servo.spent = []
    autopilot.press(u.director, 'LVL', now)
    say(u, 'Engaging autopilot')
  }
  alerts.watch(u.crew, [...u.profile.alerts, ...alerts.OWN], l, u.time)
  const raised = alerts.raised(u.crew)
  // a warning chimes until it is acknowledged, but once on the ground, and so does an automatic descent for as long as it lasts; a caution chimes once. The stall has a horn of its own
  const fresh = raised.filter((a) => a.fresh && a.words !== 'STALL'), first = (level: alerts.Level) => fresh.some((a) => a.level === level && !u.announced.includes(a.level + a.words))
  const goes = u.descent !== null || (!f.grounded && fresh.some((a) => a.level === 'warning'))
  if (!hushed(u)) {
    if (again(u, 'warning', goes, EVERY.warning) || (!goes && first('warning'))) u.sounds.push({ ring: 'warning' })
    if (first('caution')) u.sounds.push({ ring: 'caution' })
  }
  u.announced = raised.map((a) => a.level + a.words)
  if (u.rescue === null && u.idle >= alerts.patience(f.pressure) + 180 && u.director.autopilot && !f.grounded) {
    if (f.pressure > alerts.HIGH) u.descent ??= u.time
    else rescues.start(u, 'alertness')
  }
  if (u.descent !== null) descend(u)
  count(u, before, w, dt)
  servos.step(u, dt)
}

// ---- what a step watches ----

export const minimum = (u: Unit): number => { // the altitude called at: colder than standard, an altimeter reads high, so the figure is raised
  const m = u.minimums
  if (m.kind !== 'temperature') return m.altitude
  const ground = u.navigator.plan.destination?.place.altitude ?? 0, over = Math.max(0, m.altitude - ground), standard = 15 - 0.0065 * ground
  return m.altitude + Math.max(0, (over * (standard - m.temperature)) / (273.15 + m.temperature))
}
// slowing says the airspeed as its trend comes to the least the autopilot flies at, and every five seconds once it holds an altitude down to the stall warning.
function slowing(u: Unit, s: autopilot.Sense): void {
  const d = u.director, on = d.autopilot && !s.grounded && !hushed(u), coming = s.airspeed + 6 * Math.min(0, s.quickening)
  if (!on || coming > s.protect.slow + 3 * KNOT) u.slowed = false
  else if (!u.slowed && coming <= s.protect.slow) {
    u.slowed = true
    u.going.airspeed = u.time
    say(u, 'Airspeed')
  }
  if (on && d.guard === 'slow' && autopilot.critical(d) && again(u, 'airspeed', true, EVERY.airspeed)) say(u, 'Airspeed')
}
function call(u: Unit, before: Flight): void {
  const chosen = u.chosen.altitude
  if (chosen !== null && u.chosen.near !== Infinity) {
    const was = Math.abs(indicated(before.pressure, shown(u)) - chosen)
    if (Math.abs(u.altitude - chosen) > 200 * FOOT && was <= 200 * FOOT) {
      chime(u, 'altitude')
      u.chosen.near = 0 // its figure flashes again
    }
  }
  const m = u.minimums
  if (m.kind === 'off') return
  const over = u.altitude - minimum(u)
  if (u.flight.grounded) m.stage = 'waiting'
  else if (m.stage === 'waiting') { if (over > 150 * FOOT) m.stage = 'armed' }
  else if (m.stage === 'armed') {
    if (over <= 0) {
      m.stage = 'called'
      say(u, 'Minimums, minimums')
    }
  } else if (m.stage === 'called' && over > 50 * FOOT) m.stage = 'over'
}
// descend is the automatic descent of a pilot who answers nothing: to 14,000 ft at the highest speed. Passing 15,000 ft on the way it hands over to Safe Return.
function descend(u: Unit): void {
  const d = u.director, f = u.flight
  if (!d.autopilot || u.idle < 1) { // the pilot is back
    u.descent = null
    return
  }
  if (f.pressure < 15000 * FOOT) {
    u.descent = null
    rescues.start(u, 'alertness')
    return
  }
  if (u.chosen.altitude !== 14000 * FOOT) u.chosen = { ...u.chosen, altitude: 14000 * FOOT, near: Infinity }
  if (d.vertical !== 'FLC' && d.vertical !== 'ALTS' && d.vertical !== 'ALT') autopilot.press(d, 'FLC', sense(u))
  d.airspeed = u.profile.change[1] * KNOT
}

const heading3 = (u: Unit, bearing: number) => `${String(Math.round(magnetic(u, bearing) / D) % 360 || 360).padStart(3, '0')}°`
// advice is what the plan is about to do, under the fix flown to.
export function advice(u: Unit): string[] {
  const out: string[] = [], r = guide.read(u.navigator, here(u))
  if (r?.turn && u.flight.speed > 20) {
    const seconds = Math.floor(r.turn.distance / u.flight.speed)
    if (seconds <= 10) {
      const by = signed(r.turn.course - r.course), side = by > 0 ? 'right' : 'left'
      const when = seconds <= 0 ? 'now' : `in ${seconds} second${seconds === 1 ? '' : 's'}`
      out.push(Math.abs(by) < 5 * D ? `Next DTK ${heading3(u, r.turn.course)} ${when}` : `Turn ${side} to ${heading3(u, r.turn.course)} ${when}`)
    }
  }
  const v = descending(u)
  if (v && v.descent > 0 && v.time !== null && v.time < 60) out.push('TOD within 1 minute')
  return out
}
// descending is the path down to the plan's next altitude, up to the approach's final fix: past it the approach has its own.
export const descending = (u: Unit): guide.Vertical | null => {
  const n = u.navigator, at = n.legs.findIndex((l) => l.key === n.active), fix = n.legs.findIndex((l) => l.role === 'final')
  return u.profileOn && (fix < 0 || at <= fix) ? guide.vertical(n, here(u)) : null
}

const tell = (u: Unit, about: string, title: string, text: string): void => {
  const was = u.messages[about]
  alerts.tell(u.messages, about, title, text, u.time)
  if (!was || was.text !== text) chime(u, 'message')
}
const within = (altitude: number, a: { floor: number; ceiling: number }, buffer: number) => altitude > a.floor - buffer && altitude < a.ceiling + buffer
// count keeps the timers and the trip's figures, and raises the messages that go by time and place.
function count(u: Unit, before: Flight, w: World, dt: number): void {
  const f = u.flight, t = u.trip
  if (before.grounded && !f.grounded && t.departed === null) t.departed = f.time
  if (!before.grounded && f.grounded) t.landed = f.time
  if (!f.grounded) {
    t.moving += dt
    t.distance += f.speed * dt
    t.total += f.speed * dt
    t.air += f.true * dt
  }
  t.fastest = Math.max(t.fastest, f.speed)
  t.used += f.engine.flow * dt
  u.timers.forEach((x, i) => {
    if (!x.running) return
    const was = x.count
    x.count += x.up ? dt : -dt
    if (!x.up && was > 0 && x.count <= 0) { // it goes on up from nought
      x.count = -x.count
      x.up = true
      tell(u, `timer ${i}`, 'TIMER EXPIRD', 'Timer has expired.')
    }
  })
  for (const n of u.notices)
    if (u.time >= n.next) {
      tell(u, `notice ${n.words}`, 'SCHD MSG', n.words)
      n.next = n.every > 0 ? u.time + n.every : Infinity
    }
  // a minute before the plan's way down begins, and before it ends, once each: an aircraft a little under the path has still begun
  const v = descending(u), name = v ? `${v.target.leg.key} ${Math.round(v.target.altitude)}` : ''
  if (v && u.cued.name !== name) u.cued = { name, start: false, end: false }
  if (v && !u.cued.end && f.speed > 10 && v.target.distance / f.speed < 60) {
    u.cued.start = u.cued.end = true
    say(u, 'Vertical track')
  } else if (v && !u.cued.start && (v.descent === 0 || (v.time !== null && v.time < 60))) {
    u.cued.start = true
    if (v.descent > 0) say(u, 'Vertical track')
  }
  if (Math.floor(u.time) === Math.floor(u.time - dt)) return
  // once a second
  const home = u.navigator.plan.destination
  if (home && u.settings.arrival !== null && !f.grounded) {
    const away = geodesic(f.place, home.place).distance
    if (away < u.settings.arrival) tell(u, 'arrival', 'WPT ARRIVAL', `Arriving at waypoint - ${home.identifier}`)
    else if (away > u.settings.arrival + MILE) alerts.over(u.messages, 'arrival')
  }
  if (w.database && !f.grounded) {
    const seen = new Set<string>()
    for (const a of w.database.airspaces(f.place, 12 * MILE)) {
      const ground = a.grounded ? f.place.altitude - (f.height ?? f.place.altitude) : 0
      if (!within(u.altitude - ground, a, u.settings.buffer)) continue
      const soon = [0, 120, 300, 600].find((s) => inside(forward(f, s), a.ring))
      if (soon === undefined) continue
      const about = `airspace ${a.identifier}`
      seen.add(about)
      if (soon === 0) tell(u, about, 'INSIDE ARSPC', 'Inside airspace.')
      else tell(u, about, 'ARSPC AHEAD', `Airspace ahead less than ${soon === 600 ? 10 : soon === 300 ? 5 : 2} minutes.`)
    }
    for (const about of Object.keys(u.messages)) if (about.startsWith('airspace ') && !seen.has(about)) alerts.over(u.messages, about)
  }
  const d = u.navigator.plan.approach
  const wrong = d && last(u) && (d.guidance === 'ils' || d.guidance === 'localiser') && u.source !== 'gps' && !u.heard[u.source]
  if (wrong) tell(u, 'frequency', 'SLCT FREQ', 'Select appropriate frequency for approach.')
  else alerts.over(u.messages, 'frequency')
  if (f.position) for (const about of ['position', 'surface']) alerts.over(u.messages, about)
  else {
    tell(u, 'position', 'GPS NAV LOST', 'Loss of GPS navigation. GPS fail.')
    tell(u, 'surface', 'SURFACEWATCH FAIL', 'One or more inputs invalid.')
  }
}
const forward = (f: Flight, seconds: number): Place => destination(f.place, f.track, f.speed * seconds)

// ---- the flight display's face ----

export const profile = (u: Unit): Profile => (Object.keys(u.speeds).length ? { ...u.profile, speeds: u.profile.speeds.map((s) => ({ ...s, speed: u.speeds[s.name] ?? s.speed })) } : u.profile)
// scale is what the needle's width is called: the approach's own kind, or the accuracy it stands for.
export function label(u: Unit): string {
  const n = u.navigator, a = n.plan.approach
  if (n.phase === 'approach' && a) return a.guidance === 'visual' ? 'VISUAL' : a.guidance === 'gps' ? (a.vertical ? 'LPV' : a.slope !== null ? 'LNAV+V' : 'LNAV') : `RNP ${decimals(n.scale / MILE, 2)}`
  return `RNP ${decimals(n.scale / MILE, 2)}`
}
function needle(u: Unit): Course | null {
  const n = u.navigator
  if (u.source === 'gps') {
    const r = guide.read(n, here(u))
    return r && u.flight.position ? { source: 'GPS', course: magnetic(u, r.course), across: r.across, scale: r.scale, label: label(u), from: r.from, held: n.observed !== null ? 'OBS' : n.suspended ? 'SUSP' : null } : { source: 'GPS', course: magnetic(u, u.flight.heading), across: null, scale: n.scale, label: label(u), from: false, held: null }
  }
  const h = u.heard[u.source], number = u.source === 'nav1' ? 1 : 2
  if (!h) return { source: `VOR${number as 1}`, course: u.courses[u.source], across: null, scale: 1, label: '', from: false, held: null }
  const chosen = u.courses[u.source] + h.variation, off = radios.deviation(h, chosen)
  return { source: `${h.kind}${number as 1}`, course: h.kind === 'LOC' ? magnetic(u, h.course!) : u.courses[u.source], across: off.across, scale: 1, label: '', from: off.from, held: null }
}
function pointer(u: Unit, which: Pointing, w: World): Pointer | null {
  if (which === 'off') return null
  const f = u.flight
  if (which === 'gps') {
    const r = guide.read(u.navigator, here(u))
    return { source: 'GPS', name: r?.leg.name ?? '', distance: r?.distance ?? null, direction: r ? magnetic(u, r.bearing) : null }
  }
  if (which === 'nav1' || which === 'nav2') {
    const h = u.heard[which], source = which.toUpperCase()
    if (!h) return { source, name: decimals(u.radio.tuned[which].active / 1e6, 2), distance: null, direction: null }
    return { source, name: h.identifier, distance: h.ranging ? h.distance : null, direction: h.kind === 'LOC' ? null : magnetic(u, h.radial + Math.PI) }
  }
  const to = which === 'glide' ? (nearest(u, w)[0]?.airport.place ?? null) : u.panes[u.selected].marked
  if (!to) return { source: POINTED[which], name: '', distance: null, direction: null }
  const g = geodesic(f.place, to)
  return { source: POINTED[which], name: which === 'glide' ? nearest(u, w)[0].airport.identifier : '', distance: g.distance, direction: magnetic(u, g.bearing) }
}
export interface Near { airport: Airport; distance: number; bearing: number; runway: Airport['runways'][number] | null }
const HARD = /^(ASPH|CONC|PEM|BIT|MAC|BRICK)/
export const hard = (surface: string): boolean => HARD.test(surface)
// nearest is the airports about, nearest first, whose longest runway is as the pilot has asked for.
export function nearest(u: Unit, w: World, most = 25): Near[] {
  const f = u.flight, want = u.settings.runway
  return (w.database?.within(f.place, 200 * MILE, ['airport']) ?? [])
    .map(({ record }) => {
      const airport = record as Airport, g = geodesic(f.place, airport.place)
      const runway = airport.runways.filter((r) => !want.hard || hard(r.surface)).sort((a, b) => b.length - a.length)[0] ?? null
      return { airport, distance: g.distance, bearing: g.bearing, runway }
    })
    .filter((n) => (want.length === 0 && !want.hard) || (n.runway !== null && n.runway.length >= want.length))
    .sort((a, b) => a.distance - b.distance).slice(0, most)
}

const TRIMS = ['↓ELE', null, '↑ELE'] as const
export function face(u: Unit, w: World): Face {
  const f = u.flight, r = guide.read(u.navigator, here(u)), h = station(u), v = descending(u), end = u.source === 'gps' ? slide(u) : null
  const set = u.radio.talk, m = u.minimums
  return {
    flight: f, profile: profile(u), variation: u.variation, altitude: u.altitude,
    setting: { pressure: shown(u), standard: u.baro.standard, hectopascals: u.settings.hectopascals, preview: u.baro.preview },
    trim: f.trimming ? TRIMS[servos.mistrimmed(u.servo, f) + 1] : 'PTRM',
    chosen: u.chosen, asked: { heading: u.time - u.asked.heading, course: u.time - u.asked.course }, director: u.director, armed: autopilot.armed(u.director, sense(u)),
    course: needle(u), glide: end ? { kind: 'GP', deviation: clamp(end.deviation / end.scale, -1.2, 1.2) } : h?.kind === 'LOC' ? { kind: 'GS', deviation: h.slope?.deviation ?? null } : null,
    descent: v && (v.descent === 0 || (v.time !== null && v.time < 60)) ? { deviation: v.deviation, climb: v.descent === 0 ? v.required : v.path, altitude: v.target.altitude } : null,
    to: r ? { name: `${r.leg.name}${r.leg.role ? ` ${ROLE[r.leg.role]}` : ''}`, direct: u.navigator.start?.key === u.navigator.active, distance: r.distance, time: r.time } : null,
    pointers: [pointer(u, u.pointers[0], w), pointer(u, u.pointers[1], w)], minimums: m.kind === 'off' ? null : { altitude: minimum(u), kind: m.kind === 'baro' ? 'BARO' : 'TEMP' }, bugs: new Set(u.bugs),
    settings: { wind: u.settings.wind, attack: u.settings.attack, rose: u.settings.layout.startsWith('rose') ? 'map' : 'dial', celsius: u.settings.celsius, metric: u.settings.metric }, attack: f.lift, marker: u.marker,
    radio: { name: set.toUpperCase(), frequency: radios.spoken(u.radio.tuned[set].active, u.radio.spacing), receiving: false, mode: radios.identifying(u.radio, u.time) ? 'IDENT' : u.radio.mode === 'standby' ? 'STBY' : u.radio.mode === 'on' ? 'ON' : 'ALT', code: u.radio.code },
    timer: u.timers[0].count, messages: alerts.waiting(u.messages), alerts: alerts.raised(u.crew) as Alert[], cries: u.cry, unsettled: u.unsettled, surface: u.surface, notes: advice(u), keys: keys(u).map((k) => k?.key ?? null), time: u.time,
  }
}
