// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the GTN 650Xi keeps to itself, as one plain value: the pages opened, what is
// being typed, the knob's place, the pilot's settings, his waypoints and stored plans,
// the timers and the figures of the planning pages. The flight plan, the radios, the
// transponder and the messages are the suite's.

import { type Place } from '../../earth'
import type { Airport, Airway, Entry, Kind, Limit, Waypoint } from '../../garmin/database'
import type { Pattern, Plan } from '../../garmin/plan'
import { type Chart, chart, type Kit } from '../chart'
import { FOOT, KNOT, MILE } from '../paint'
import { ring, type Station, type Suite, type World } from '../suite'
import { touching, type Touching } from '../touch'
import { type Form, UNITS, type Units } from '../units'
import type { Field } from './fields'
import type { Name } from './pages'

// Spot is anything a pilot can name on this unit: a record of the database, a waypoint of his own or a place on the map.
export interface Spot { kind: Kind | 'user' | 'point' | 'runway'; name: string; title: string; region: string; place: Place }
// Own is a user waypoint (3-66 to 3-74).
export interface Own {
  name: string
  words: string // the comment
  place: Place
  temporary: boolean // forgotten when the unit is switched off
  field: { length: number; surface: 'hard' | 'soft' | 'water'; bearing: number } | null // a user airport's runway
}
// Page is one of the pages opened. ask is what it waits to be told, which its keypad or window is for.
export interface Page { name: Name; tab: string; ask: string; about: About }
// About is what a page has been opened on, or what its window is about.
export interface About {
  kind?: string
  source?: string
  spot?: Spot | null
  key?: number | null // a leg of the plan
  stations?: Station[] // frequencies to choose from
  station?: Station // the one to load
  index?: number
  name?: string
  course?: number | null // to fly to it on, true
  hold?: Holding | null
  search?: Searching | null
  contact?: Contact // someone being written down
  draft?: Draft
}
// Holding is a hold as it is being set out (3-117).
export interface Holding { course: number; inbound: boolean; turn: 'left' | 'right'; timed: boolean; time: number; distance: number; expected: number | null }
// Searching is a search pattern as it is being set out (3-119).
export interface Searching { kind: Pattern['kind']; track: number; turn: 'left' | 'right'; length: number; spacing: number; count: number }
// Bounding is an altitude or speed a waypoint is to be crossed at, as it is being set (3-93, 3-99).
export interface Bounding { key: number; what: 'altitude' | 'speed'; rule: Limit['rule']; high: number; low: number; offset: number }
export interface Typed { // what is being typed, on whichever keypad is up
  text: string
  at: number // where the next goes
  fresh: boolean // the first key replaces the whole
  keys: 'first' | 'second' | 'figures' | 'marks'
  slide: number
  wrong: string // why what was entered will not do
  finding: boolean // the Find pages are up in place of the keys
  tab: string // which of them
  filter: string
  choosing: boolean // the filter's own list is up
  doubt: boolean // a figure that could not follow was tried
  query: { name: string; city: string }
  asking: '' | 'name' | 'city' // the keys are up for one of those
  several: Spot[] // all that bear the name entered
}
export interface Stopwatch { up: boolean; preset: number; run: number; since: number | null } // run: what it held when last started
export interface Notice { name: number; kind: 'once' | 'periodic' | 'event'; words: string; period: number; at: number; done: boolean } // a scheduled message
export interface Contact { name: string; phone: string; mail: string }
export interface Draft { to: string; words: string }
export interface Settings {
  units: Units
  form: Form | 'military' | 'mercator' | 'swiss' | 'irish' | 'british'
  clock: { kind: 'utc' | 'local' | 'twelve'; offset: number }
  capture: boolean // the needle goes over to a localiser by itself
  nearest: { surface: 'any' | 'hard' | 'soft' | 'water'; length: number; own: boolean }
  lookup: boolean
  sidetone: { linked: boolean; offset: number }
  knob: 'page' | 'com'
  weight: boolean
  speeds: boolean
  start: string // the place opened first, by its letters
  keyboard: 'alphabet' | 'typewriter' | 'slider'
  click: number
  light: number
  slots: string[]
  side: Field
  corners: Field[]
  fields: Field[] // the Default NAV page's
  columns: ('altitude' | 'total' | 'distance' | 'track' | 'safe' | 'arrival' | 'time' | 'speed' | 'none')[]
  arrival: { on: boolean; distance: number }
  alerts: Record<'b' | 'c' | 'd' | 'restricted' | 'military' | 'other', boolean>
  buffer: number
  priority: 'pilot' | 'copilot' // whose side of the panel the windows of the ground and traffic come up on
  follow: boolean // the flight plan scrolls to the active leg
  vertical: { on: boolean; steep: boolean; angle: number; speed: number; arrive: boolean; rule: 'at' | 'above' | 'below'; height: number } // steep: the path down is set by its angle, not by a rate; arrive: down to a height above the destination without being asked (3-89)
  satellites: Record<'WAAS' | 'EGNOS' | 'MSAS' | 'GAGAN', boolean>
  suppress: 'off' | 'on' | 'approach'
  report: { on: boolean; period: number } // the position sent by satellite every so many s
  sorted: 'time' | 'address' // text messages
}
export type Space = 'b' | 'c' | 'd' | 'restricted' | 'military' | 'other'
// Mapping is what the map's setup pages hold beyond the chart's own (3-8 to 3-28). A range of 0 is off.
export interface Mapping {
  ring: 'off' | 'on' | 'enhanced'
  selector: number // from the destination, m, where the Visual key comes up
  constraints: 'off' | 'selected' | 'next' | 'all'
  reserve: number // s of fuel kept in hand
  scale: boolean // the colours of the ground's heights
  spaces: Record<Space, number>
  labels: number // the furthest range with airspaces' heights on them
  smart: boolean
  below: number // no airspace is shown that starts above this
  airways: 'off' | 'low' | 'high' | 'all'
  own: number // user waypoints
  visual: number // reporting points
  temporary: boolean // flight restrictions
  taxiways: number
  land: { road: string; city: string; names: boolean; river: string }
  traffic: 'all' | 'advisories' | 'alerts'
  altitudes: 'normal' | 'above' | 'below' | 'unrestricted' // which traffic is shown, by its height against ours (5-89)
  rain: boolean
  storm: boolean
}
// Outlook is what one of the weather pages is set to show (5-37 to 5-51).
export interface Outlook {
  shown: Record<string, string> // each product chosen, and which of its forms
  level: number // the height looked at, of those the source has
  enabled: boolean
  region: { place: boolean; end: boolean; route: boolean; far: number; spot: Spot | null; wide: number } // what a request is for: round here, round the destination, along the plan for a distance, or round a waypoint, this wide
}
export type Source = 'broadcast' | 'satellite' | 'connext' | 'storm'
// Making is a user waypoint as it is being set out (3-68).
export interface Making {
  name: string
  words: string | null // null: the unit writes its own
  way: 'both' | 'radial' | 'place' // where it is: on two radials, on one at a distance, or by its position
  place: Place
  first: Spot | null
  radial: number // true
  distance: number
  second: Spot | null
  cross: number // the other's radial
  temporary: boolean
  field: Own['field'] // a user airport's
  old: string | null // the one being changed
}
// Sketch is a flight plan being changed by hand on the map: nothing of it is flown until Done (3-32).
export interface Sketch {
  plan: Plan
  past: Plan[] // up to nine, to undo
  dragged: { key: number; whole: boolean; x: number; y: number } | null // the leg that ends at a key, or that waypoint itself, and where the finger has it
  near: Spot[] // those a touch may have meant
  before: number | null // the leg such a one goes in before
  over: number | null // or the one it takes the place of
}
export interface Unit {
  touching: Touching
  on: boolean // whether it has a supply
  powered: number // when it was switched on
  stage: 'demo' | 'splash' | 'databases' | 'fuel' | 'panel' | 'on'
  time: number // when the slower of its looks round was last taken
  stack: Page[] // the last is shown
  typed: Typed
  knob: { mode: 'page' | 'com' | 'nav'; turned: number; slot: number }
  held: Partial<Record<string, { since: number; done: boolean }>>
  camera: number // when a picture of the screen was last tried
  loud: number // when the volume was last turned
  alarm: { tag: string; since: number } // the alert shown, which flashes at first
  silenced: string // the traffic alert whose words the pilot has muted
  shut: string // the alert whose window he has closed
  monitor: boolean
  shown: 'pressure' | 'flight' // the transponder's data field
  settings: Settings
  chart: Chart // the Map page's
  charts: Record<string, Chart> // the others'
  mapping: Mapping
  arcs: Record<string, boolean>
  legend: Record<string, boolean>
  outlook: Record<Source, Outlook>
  watched: { tested: number; chosen: string; zoomed: string } // the Traffic page: when its test was begun, the aircraft picked out; and the alert the Terrain page has drawn in for
  measure: Spot | null // what the DIS/BRG WPT key of the map measures to
  sketch: Sketch | null // the plan being drawn on the map
  own: Own[]
  making: Making | null
  recent: Spot[]
  catalogue: Plan[]
  near: Record<string, { time: number; spots: Spot[] }>
  // the plan as the pilot has added to it
  track: { distance: number; side: 'left' | 'right' } | null // a parallel track
  under: Plan | null // the plan as it stands without its parallel track
  collapsed: boolean // the airways not being flown show only their ends
  folded: Record<string, boolean> // the search patterns that do
  searches: Record<string, Searching> // how each pattern in a plan was set out
  bounding: Bounding | null
  aiming: { distance: number; side: 'left' | 'right' } // a parallel track being set
  landing: Limit | null // the altitude set at the destination itself
  airway: Airway | null // the one an exit is being chosen from
  visual: { angle: number; length: number } // a visual approach's path down and final leg
  missing: boolean // the missed approach was asked for ahead of its point
  prompt: string // a question that comes up over whatever page is open
  touched: number // when the glass or a knob last was
  direct: { key: number; course: number | null } | null // flown direct
  aside: Plan | null // the plan a direct-to off it was flown in place of
  expected: number | null // a hold's further clearance, time of day in s
  cold: number | null // the destination's temperature, for compensation
  // the clocks
  watch: Stopwatch
  trip: { when: 'power' | 'air'; reset: number; run: number; departed: number | null; landed: number | null } // reset: when the pilot last set it to nothing; run: the flights before this one
  notices: Notice[]
  noted: Notice | null // one being written
  // the calculators
  descent: { on: boolean; altitude: number; above: boolean; rate: number; offset: number; before: boolean; key: number | null; told: boolean }
  journey: { route: boolean; here: boolean; from: Spot | null; to: Spot | null; plan: number; leg: number; time: number; sensors: boolean; speed: number; safe: number | null }
  fuel: { route: boolean; here: boolean; from: Spot | null; to: Spot | null; plan: number; leg: number; sensors: boolean; speed: number; mass: number; flow: number; empty: number }
  air: { sensors: boolean; altitude: number; pressure: number; airspeed: number; outside: number; heading: number; track: number; speed: number }
  raim: { spot: Spot | null; time: number; asked: number }
  preset: { full: number; tabs: number }
  ticked: Record<string, boolean>
  // the services
  contacts: Contact[]
  drafts: Draft[]
  // what has been told or asked once
  spaces: { name: string; state: string }[] // the airspace alerts told
  settled: { source: string; approach: string } // the approach the needle's source has been changed for, so that it is done once
  known: Record<string, number> // what holds now, and since when
  demo: Demo | null
}
// Demo is demo mode (10-2): what the unit makes believe is a flight in a suite of its own, so that nothing of it reaches the aircraft.
export interface Demo {
  suite: Suite
  mode: 'plan' | 'vertical' | 'manual'
  scale: number // how many times faster than the clock
  fix: 'none' | 'plain' | 'aided'
  limits: { plain: number; aided: number; vertical: number } // the protection levels, m
}
// Desk is all a page needs to lay itself out.
export interface Desk { u: Unit; s: Suite; w: World; k: Kit | null }

export const typed = (text = ''): Typed => ({ text, at: text.length, fresh: true, keys: 'first', slide: 0, wrong: '', finding: false, tab: 'Recent', filter: 'All', choosing: false, doubt: false, query: { name: '', city: '' }, asking: '', several: [] })
export const SLOTS = ['NAV', 'MAP', 'FPL', 'TERR', 'TRFC', 'PROC', 'APT', 'OFF', 'NRST'] // slot 1 and slot 9 are fixed (2-95)
export const settings = (): Settings => ({
  units: { ...UNITS }, form: 'minutes', clock: { kind: 'utc', offset: 0 }, capture: true, nearest: { surface: 'any', length: 0, own: false }, lookup: true, sidetone: { linked: true, offset: 0 }, knob: 'page', weight: true, speeds: false,
  start: 'home', keyboard: 'alphabet', click: 0.5, light: 0, slots: [...SLOTS], side: 'arrivals', corners: ['distance', 'speed', 'track', 'heading'], fields: ['distance', 'track', 'bearing', 'speed', 'heading', 'waypoint'],
  columns: ['altitude', 'track', 'distance'], arrival: { on: false, distance: 5 * MILE }, alerts: { b: true, c: true, d: true, restricted: true, military: true, other: false }, buffer: 200 * FOOT, priority: 'pilot', follow: true, vertical: { on: true, steep: true, angle: (3 * Math.PI) / 180, speed: 2.54, arrive: false, rule: 'at', height: 1000 * FOOT },
  satellites: { WAAS: true, EGNOS: true, MSAS: true, GAGAN: true }, suppress: 'off', report: { on: false, period: 600 }, sorted: 'time',
})
export const mapping = (): Mapping => ({
  ring: 'on', selector: 10 * MILE, constraints: 'next', reserve: 1200, scale: false, spaces: { b: 100 * MILE, c: 50 * MILE, d: 25 * MILE, restricted: 50 * MILE, military: 50 * MILE, other: 50 * MILE }, labels: 10 * MILE, smart: true, below: Infinity, airways: 'off', own: 25 * MILE, visual: 10 * MILE, temporary: true, taxiways: 1 * MILE,
  land: { road: 'Medium', city: 'Medium', names: true, river: 'Medium' }, traffic: 'all', altitudes: 'normal', rain: false, storm: false,
})
const outlook = (shown: Record<string, string>): Outlook => ({ shown, level: 0, enabled: true, region: { place: true, end: false, route: false, far: 0, spot: null, wide: 100 * MILE } })
const map = (range: number): Chart => ({ ...chart(range), extended: true })
export function begin(s: Suite): Unit {
  const f = s.flight, fuel = s.profile.fuel
  return {
    touching: touching(), on: true, powered: s.time, stage: 'on', time: -Infinity, stack: [home()], typed: typed(), knob: { mode: 'page', turned: -Infinity, slot: 0 }, held: {}, camera: -Infinity, loud: -Infinity, alarm: { tag: '', since: -Infinity }, silenced: '', shut: '', monitor: false, shown: 'pressure',
    settings: settings(), chart: map(10 * MILE), charts: { terrain: { ...map(5 * MILE), terrain: true, topography: false }, traffic: { ...map(6 * MILE), up: 'heading', topography: false, vector: 30 }, broadcast: { ...map(50 * MILE), up: 'north' }, satellite: { ...map(50 * MILE), up: 'north' }, connext: { ...map(50 * MILE), up: 'north' }, storm: { ...map(100 * MILE), up: 'heading' }, info: { ...map(5 * MILE), up: 'north', ring: false }, preview: { ...map(25 * MILE), up: 'north', ring: false } },
    mapping: mapping(), arcs: {}, legend: {}, outlook: { broadcast: outlook({ NEXRAD: 'CONUS', METAR: 'On' }), satellite: outlook({ NEXRAD: 'On', METAR: 'On' }), connext: outlook({ PRECIP: 'On', METAR: 'On' }), storm: outlook({ Mode: 'Strike' }) }, watched: { tested: -Infinity, chosen: '', zoomed: '' }, measure: null, sketch: null, own: [], making: null, recent: [], catalogue: [], near: {}, track: null, under: null, collapsed: false, folded: {}, searches: {}, bounding: null, aiming: { distance: MILE, side: 'right' }, landing: null, airway: null, visual: { angle: (3 * Math.PI) / 180, length: 3 * MILE }, missing: false, prompt: '', touched: -Infinity, direct: null, aside: null, expected: null, cold: null,
    watch: { up: true, preset: 0, run: 0, since: null }, trip: { when: 'air', reset: -Infinity, run: 0, departed: f.grounded ? null : f.time - f.flown, landed: null }, notices: [], noted: null,
    descent: { on: false, altitude: 1000 * FOOT, above: true, rate: 500 * FOOT / 60, offset: 3 * MILE, before: true, key: null, told: false },
    journey: { route: false, here: true, from: null, to: null, plan: -1, leg: -1, time: f.time, sensors: true, speed: 120 * KNOT, safe: null },
    fuel: { route: false, here: true, from: null, to: null, plan: -1, leg: -1, sensors: true, speed: 120 * KNOT, mass: f.fuel.mass, flow: f.fuel.flow, empty: s.profile.weight.empty },
    air: { sensors: true, altitude: f.pressure, pressure: f.setting, airspeed: f.airspeed, outside: f.outside, heading: f.heading, track: f.track, speed: f.speed },
    raim: { spot: null, time: f.time, asked: -Infinity }, preset: { full: fuel.capacity, tabs: fuel.capacity / 2 }, ticked: {}, contacts: [], drafts: [], spaces: [], settled: { source: '', approach: '' }, known: {}, demo: null,
  }
}

// ---- spots ----

export const spot = (w: Waypoint): Spot => ({ kind: w.kind, name: w.identifier, title: w.name, region: w.region, place: w.place })
export const owned = (o: Own): Spot => ({ kind: 'user', name: o.name, title: o.words, region: '', place: o.place })
export const entered = (e: Entry): Spot => ({ kind: e.kind, name: e.identifier, title: e.name, region: e.region, place: { latitude: e.latitude, longitude: e.longitude, altitude: 0 } })
export const entry = (p: Spot): Entry => ({ kind: p.kind as Kind, identifier: p.name, name: p.title, region: p.region, latitude: p.place.latitude, longitude: p.place.longitude })
export const listed = (p: Spot): boolean => p.kind !== 'user' && p.kind !== 'point' && p.kind !== 'runway'
// record is a spot's own record, once the square it lies in is loaded; a user airport's is made up from what the pilot has said of it.
export function record(d: Desk, p: Spot): Waypoint | null {
  if (listed(p)) return d.w.database?.waypoint(entry(p)) ?? null
  const own = p.kind === 'user' ? d.u.own.find((o) => o.name === p.name) : undefined
  return own?.field ? landing(own) : null
}
export const airport = (d: Desk, p: Spot | null): Airport | null => {
  const r = p ? record(d, p) : null
  return r && (r.kind === 'airport' || r.kind === 'heliport') ? r : null
}
export function landing(o: Own): Airport {
  const f = o.field!, half = f.length / 2, name = (bearing: number) => `RW${String(Math.round(((bearing * 18) / Math.PI + 36) % 36) || 36).padStart(2, '0')}`
  const end = (way: number) => ({ name: name(f.bearing + way), place: shifted(o.place, f.bearing + way + Math.PI, half), bearing: (f.bearing + way) % (2 * Math.PI), displaced: 0, crossing: null, slope: null })
  return { kind: 'airport', identifier: o.name, region: '', name: o.words, city: '', place: o.place, variation: 0, private: true, runways: !f.length ? [] : [{ length: f.length, width: 0, surface: f.surface, lit: false, ends: [end(0), end(Math.PI)] }], pads: [], frequencies: [], procedures: [] }
}
const shifted = (p: Place, bearing: number, distance: number): Place => ({ ...p, latitude: p.latitude + (distance * Math.cos(bearing)) / 6371008, longitude: p.longitude + (distance * Math.sin(bearing)) / (6371008 * Math.cos(p.latitude)) })
export function remember(u: Unit, p: Spot): void { u.recent = [p, ...u.recent.filter((x) => x.name !== p.name || x.region !== p.region || x.kind !== p.kind)].slice(0, 20) }

// ---- the pages opened ----

export const home = (): Page => ({ name: 'home', tab: '', ask: '', about: {} })
export const top = (u: Unit): Page => u.stack[u.stack.length - 1]
export function open(d: Desk, name: Name, about: About = {}, tab = ''): void {
  const u = d.u
  u.stack = [u.stack[0], ...u.stack.slice(1).filter((p) => p.name !== name || p.ask).slice(-20), { name, tab, ask: '', about }]
  u.typed = typed()
  u.touching.finger = null
  u.charts.preview.middle = null
}
export function go(d: Desk, name: Name, about: About = {}, tab = ''): void { // from the locater bar and the Home key: nothing lies beneath
  d.u.stack = [home()]
  if (name !== 'home') open(d, name, about, tab)
}
export function leave(d: Desk): void {
  if (d.u.stack.length > 1) d.u.stack = d.u.stack.slice(0, -1)
  d.u.typed = typed()
}
// ask has the page wait for something: its keypad or window comes up, with what stands there now in the field.
export function ask(d: Desk, what: string, text = ''): void {
  const p = top(d.u)
  p.ask = what
  d.u.typed = typed(text)
  delete d.u.touching.scroll.choose
}
export const tone = (d: Desk): void => { if (d.u.settings.click > 0) ring(d.s, 'click') } // as a key is touched
