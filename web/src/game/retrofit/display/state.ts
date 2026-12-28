// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The flight display's whole state as one plain value: how its screen is shared between
// the map and the flight display, the page and the windows open on each, the control its
// knob works, and everything the pilot has set, which is what a crew profile keeps.
// Pages are named by path, as "system/units"; a window by what kind it is and which, as
// "menu:map", "choice:detail" or "entry:heading".
// (190-01717-10 Rev U, sections 1 and 2.)

import { type Chart, chart, type Kit } from '../chart'
import type { Entry, Waypoint } from '../../garmin/database'
import { FOOT, MILE } from '../paint'
import type { Suite, World } from '../suite'
import { type Layout, type Touching, touching } from '../touch'
import { type Units, UNITS } from '../units'

export type Control = 'heading' | 'altitude' | 'climb' | 'course' | 'setting' | 'airspeed'
export type Half = 'map' | 'flight'
// Pane is one side of the screen: its windows, the last on top, and the finger on it.
export interface Pane { windows: string[]; touching: Touching; used: number }

// Mapped is one of the three views of the map page, with what the guide adds to the shared Chart (5-13 to 5-33).
export interface Mapped {
  name: string
  chart: Chart
  constraints: 'off' | 'selected' | 'next' | 'all'
  reserve: number // s of fuel kept in the inner ring
  enhanced: boolean // a second ring at half the range
  sight: boolean // the synthetic picture's field of view
  scale: boolean // the topography's colours
  night: boolean // charts white on black
  charts: boolean
  smart: boolean // airspaces far above or below are dimmed
  airways: 'off' | 'low' | 'high' | 'all'
  labels: boolean // airspaces' altitudes
  rose: boolean // round each VOR
  private: boolean // private fields
  below: number // m, only airspaces that begin below it; Infinity for all
  classes: Record<Zone, { on: boolean; range: number }>
  traffic: 'all' | 'advisories' | 'alerts'
  notices: Service | 'off' // who brings the temporary restrictions
  link: Service // whose weather it shows
  strikes: boolean // the Stormscope's
  weather: Record<string, { on: boolean; range: number }>
}
export type Zone = 'bravo' | 'charlie' | 'delta' | 'restricted' | 'military' | 'other'
export type Service = 'sirius' | 'broadcast' | 'connext'
// Picture is one of a weather service's views: each product's setting by its name.
export interface Picture { name: string; products: Record<string, string> }
export interface Sky { title: string; chart: Chart; legend: boolean; view: number; views: Picture[] }
export type Pointer = 'gps' | 'nav1' | 'nav2'

// Setup is what the pilot has set, and what a crew profile keeps (2-33 to 2-35).
export interface Setup {
  units: Units
  clock: { shown: boolean; mode: 'clock' | 'timer'; form: 'utc' | 'local' | 'twelve'; offset: number }
  light: number // the backlight's manual offset, a share
  click: number
  criteria: { surface: 'any' | 'firm' | 'hard' | 'water'; length: number }
  start: string // the page it opens with
  shortcut: string // the weather page on the locater bar
  carbon: boolean // carbon monoxide alerts inhibited
  synchronised: boolean
  streaming: boolean
  vision: { on: boolean; headings: boolean; signs: boolean }
  rose: { map: boolean; range: number; topography: boolean; terrain: boolean; obstacles: boolean; traffic: boolean; weather: boolean; lightning: boolean; link: Service }
  pointers: { on: boolean; source: Pointer }[]
  speeds: Record<string, { on: boolean; speed: number }> // knots, by the profile's labels
  temperature: { show: 'temperature' | 'density' | 'none'; reference: 'static' | 'total' | 'standard' }
  timeout: number // s a menu stays, 0 for ever
  prompting: boolean // to change the needle to the localiser
  wind: boolean
  preview: boolean // of the localiser to come
  approach: Record<string, boolean> // the unstable approach alerts inhibited
  height: boolean // above the ground by the satellites, where there is no radar altitude
  steering: boolean // the navigator's roll command
  transition: { alert: boolean; altitude: number }
  knob: 'push' | 'coarse'
  load: { on: boolean; style: 'gauge' | 'digital' }
  ranging: boolean // the DME window
  tuned: { source: 'auto' | 'nav1' | 'nav2'; held: number | null }
  declutter: boolean
  symbol: 'standard' | 'chevron' // an aeroplane's
  views: Mapped[]
  view: number
  traffic: { filter: 'normal' | 'above' | 'below' | 'unrestricted'; motion: 'absolute' | 'relative' | 'off'; duration: number; range: number }
  terrain: { arc: boolean; plan: boolean; legend: boolean; range: number }
  columns: string[]
  collapsed: boolean
  weather: Record<Service, Sky>
  scope: { arc: boolean; strikes: boolean; range: number }
  chart: { part: string; night: boolean; kind: 'view' | 'flite' }
  music: { group: number; category: string }
}

// Seen is a waypoint the pilot has looked at.
export type Seen = Pick<Entry, 'kind' | 'identifier' | 'region'>
export type Stage = 'splash' | 'databases' | 'running' | 'off'
export interface Unit {
  clock: number // s since it was made
  supplied: boolean // the aircraft's supply is on
  power: { stage: Stage; since: number }
  held: { key: string; since: number; turned: boolean; done: boolean }[] // what is pushed in
  split: 'narrow' | 'wide' | 'full' // the map's side: 40%, 60% or none
  trail: string[] // the map side's pages, the one open last
  map: Pane
  flight: Pane
  finger: Half | null // the side a finger is on
  borrowed: boolean // the left knob works the flight display too
  control: { which: Control; used: number; open: boolean }
  fitted: { airspeed: boolean; climb: boolean } // the selected airspeed's and climb's controls, which some fits leave out
  entry: { text: string; begun: boolean; at: number; letters: 'alphabet' | 'typewriter'; shift: boolean }
  setup: Setup
  profiles: { name: string; setup: Setup }[]
  active: number
  marked: number // the profile picked out in the list, -1 for none
  timer: { running: boolean; since: number; held: number }
  extreme: { least: number; most: number } // g attained
  gyro: number | null // the free heading's slip against the magnetic, while it is chosen
  attitude: number // the aircraft symbol moved to the horizon, rad
  radar: number | null // when a test of the radar altimeter was begun
  compensation: { altitude: number; temperature: number | null; airport: string } | null
  altitude: { near: 'far' | 'near' | 'met'; since: number; strayed: boolean } // against the selected altitude
  pressure: { since: number | null; above: boolean | null } // the altimeter setting's alert
  slewed: string // the localiser the course was last turned to
  phase: string // the navigator's, when last looked at
  warned: { terrain: number; traffic: number } // when each alert began
  unstable: string // what is wrong with the approach being flown
  swiped: number // dots a finger has gone up the compass's map
  reference: number // when the heading bug was last turned
  closed: string[] // the alerts whose windows the pilot has closed, while they last
  pattern: number | null // when a test of the traffic display was begun
  contact: string | null // the traffic looked at
  space: string // the airspace looked at
  waypoints: Partial<Record<'airport' | 'fix' | 'vor' | 'point' | 'ndb', Seen>>
  recent: Seen[]
  span: number // the range of the map on a waypoint's page
  tab: Record<string, string> // each tabbed page's
  runway: number
  search: { name: string; city: string; filter: string }
  picture: { airport: string; condition: string } // the field whose charts the pilot chose, and what the unit's own choice hung on then
  ticks: Record<string, boolean>
  frequency: { value: number; name: string } | null
  tuner: { station: number; presets: (number | null)[] }
  camera: { source: number; setting: string; levels: Record<string, number>; controls: boolean }
  antenna: { mode: string; vertical: boolean; bearing: number; tilt: number; gain: number; range: number }
  level: number // the weather altitude, m
  request: { region: 'position' | 'destination' | 'plan' | 'waypoint'; waypoint: string; distance: number; diameter: number; automatic: number } // of the Connext service; the last in minutes, 0 for none
  flown: number // s of flight before this one
}

// Room is what a page is laid out with: the unit, what it reads, its side and how wide that is.
export interface Room { u: Unit; s: Suite; w: World; k: Kit; p: Pane; wide: number }
export type Page = (r: Room) => Layout

export const maps = (name: string): Mapped => ({
  name, chart: { ...chart(10 * MILE), motion: 'absolute' }, constraints: 'selected', reserve: 2700, enhanced: false, sight: false, scale: false, night: false, charts: false, smart: true, airways: 'off', labels: true, rose: false,
  private: true, below: Infinity, classes: Object.fromEntries((['bravo', 'charlie', 'delta', 'restricted', 'military', 'other'] as const).map((n) => [n, { on: true, range: (n === 'bravo' ? 150 : n === 'charlie' ? 100 : 50) * MILE }])) as Mapped['classes'],
  traffic: 'all', notices: 'broadcast', link: 'broadcast', strikes: false, weather: Object.fromEntries(['NEXRAD', 'Lightning', 'Cell Movement', 'METAR', 'Cloud Tops', 'Echo Tops', 'IR Satellite'].map((n) => [n, { on: false, range: 500 * MILE }])),
})
const sky = (title: string): Sky => ({ title, chart: { ...chart(250 * MILE), up: 'north', topography: false }, legend: false, view: 0, views: [1, 2, 3].map((n) => ({ name: `${title} ${n}`, products: {} })) })
export function setup(s: Suite): Setup {
  return {
    units: { ...UNITS }, clock: { shown: true, mode: 'clock', form: 'utc', offset: 0 }, light: 0, click: 0.5, criteria: { surface: 'any', length: 0 }, start: 'map', shortcut: 'weather/broadcast', carbon: false, synchronised: false, streaming: false,
    vision: { on: true, headings: true, signs: true }, rose: { map: false, range: 10 * MILE, topography: true, terrain: false, obstacles: true, traffic: true, weather: false, lightning: false, link: 'broadcast' },
    pointers: [{ on: true, source: 'nav1' }, { on: true, source: 'nav2' }], speeds: Object.fromEntries(s.profile.speeds.map((v) => [v.label, { on: true, speed: v.speed }])),
    temperature: { show: 'temperature', reference: 'static' }, timeout: 0, prompting: true, wind: true, preview: true, approach: {}, height: false, steering: true, transition: { alert: false, altitude: 5000 * FOOT }, knob: 'push',
    load: { on: false, style: 'digital' }, ranging: false, tuned: { source: 'auto', held: null }, declutter: true, symbol: 'standard', views: ['Map 1', 'Map 2', 'Map 3'].map(maps), view: 0,
    traffic: { filter: 'normal', motion: 'absolute', duration: 30, range: 6 * MILE }, terrain: { arc: false, plan: true, legend: true, range: 4 * MILE }, columns: ['DTK', 'DIS', 'CUM'], collapsed: false,
    weather: { sirius: sky('SXM'), broadcast: sky('FIS-B'), connext: sky('Connext') }, scope: { arc: false, strikes: false, range: 100 * MILE }, chart: { part: 'All', night: false, kind: 'view' }, music: { group: 0, category: 'ALL CATEGORIES' },
  }
}
// copied is a setting up of its own: a change to one never reaches another.
export const copied = (o: Setup): Setup => structuredClone(o)
// activate changes to another profile. What was set under the one before stays with it (2-36).
export function activate(u: Unit, to: number): void {
  if (!u.profiles[to]) return
  if (u.profiles[u.active]) u.profiles[u.active].setup = u.setup
  u.active = to
  u.setup = copied(u.profiles[to].setup)
}
const pane = (): Pane => ({ windows: [], touching: touching(), used: 0 })
// fresh is the display running, as it stands once its start-up is over.
export function fresh(s: Suite): Unit {
  const own = setup(s)
  return {
    clock: 0, supplied: true, power: { stage: 'running', since: 0 }, held: [], split: 'narrow', trail: ['home', 'map'], map: pane(), flight: pane(), finger: null, borrowed: false, control: { which: 'heading', used: 0, open: false }, fitted: { airspeed: false, climb: false },
    entry: { text: '', begun: false, at: 0, letters: 'alphabet', shift: false }, setup: own, profiles: [{ name: 'Default', setup: own }], active: 0, marked: -1, timer: { running: false, since: 0, held: 0 }, extreme: { least: 1, most: 1 },
    gyro: null, attitude: 0, radar: null, compensation: null, altitude: { near: 'far', since: -Infinity, strayed: false }, pressure: { since: null, above: null }, slewed: '', phase: '', warned: { terrain: -Infinity, traffic: -Infinity }, unstable: '', swiped: 0, reference: -Infinity, closed: [], pattern: null, contact: null, space: '', waypoints: {}, recent: [], span: 5 * MILE,
    tab: {}, runway: 0, search: { name: '', city: '', filter: 'All' }, picture: { airport: '', condition: '' }, ticks: {}, frequency: null, tuner: { station: 0, presets: Array.from({ length: 30 }, () => null) },
    camera: { source: 0, setting: 'Brightness', levels: {}, controls: false }, antenna: { mode: 'Standby', vertical: false, bearing: 0, tilt: 0, gain: 0, range: 40 * MILE }, level: 3000 * FOOT, request: { region: 'position', waypoint: '', distance: 100 * MILE, diameter: 100 * MILE, automatic: 0 }, flown: 0,
  }
}

// ---- pages and windows ----

export const page = (u: Unit): string => u.trail[u.trail.length - 1]
export const wide = (u: Unit): number => (u.split === 'narrow' ? 512 : u.split === 'wide' ? 768 : 0) // of the map's side
export function visit(u: Unit, to: string): void { // opens a page over the one shown, or goes back to it where it is open beneath
  const at = u.trail.indexOf(to)
  u.trail = to === 'home' ? ['home'] : at >= 0 ? u.trail.slice(0, at + 1) : [...u.trail, to]
  u.map.windows = []
}
export function back(u: Unit): void {
  if (u.map.windows.length) shut(u.map)
  else if (u.trail.length > 1) u.trail = u.trail.slice(0, -1)
}
export function open(u: Unit, p: Pane, name: string): void {
  if (name.startsWith('entry:')) u.entry = { ...u.entry, text: '', begun: false, at: 0, shift: false }
  p.windows = [...p.windows, name]
  p.used = u.clock
}
export const shut = (p: Pane): void => { p.windows = p.windows.slice(0, -1) }
export const clear = (p: Pane): void => { p.windows = [] }
export const swap = (u: Unit, p: Pane, name: string): void => { shut(p); open(u, p, name) }

// ---- waypoints looked at ----

export const seen = (x: Seen): Seen => ({ kind: x.kind, identifier: x.identifier, region: x.region })
export function remember(u: Unit, x: Seen): void { // the last twenty (5-56)
  const own = seen(x)
  u.recent = [own, ...u.recent.filter((o) => o.kind !== own.kind || o.identifier !== own.identifier || o.region !== own.region)].slice(0, 20)
}
export function recall(w: World, x: Seen | undefined | null): Waypoint | null {
  const entry = x && w.database?.named(x.identifier).find((e) => e.kind === x.kind && e.region === x.region)
  return entry ? w.database!.waypoint(entry) : null
}

// blinks is whether something that flashes is lit at this moment.
export const blinks = (time: number): boolean => Math.floor(time * 2) % 2 === 0
export const view = (u: Unit): Mapped => u.setup.views[u.setup.view]
