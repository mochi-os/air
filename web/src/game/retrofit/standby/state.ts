// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the GI 275 keeps: its pages and how each is set, its own altimeter setting and
// needle, its menus as they stand open, and its battery. All of it is one plain value.
// The page numbers are those of its pilot's guide (190-02246-01 Rev T).

import type { Kind } from '../../garmin/database'
import { turned } from '../../garmin/path'
import { chart, type Chart, type Kit } from '../chart'
import { clamp, FOOT, KNOT, MILE } from '../paint'
import { height, needle, type Needle, slope, type Slope, type Source, STANDARD, type Suite, type World } from '../suite'
import { touching, type Touching } from '../touch'
import { angle, type Figure, north, type Units, UNITS } from '../units'

// The glass is a circle cut flat at its foot. The guide's own pictures of it are 480 dots
// across, and every place here is in those; the face is drawn larger.
export const DOTS = 480, FLOOR = 434, SIZE = 700, RATIO = SIZE / DOTS

// The pages in the order the large knob turns through them (12). Those of an engine are left out, as none is wired to it.
export const PAGES = ['ADI', 'CDI', 'HSI', 'HSI Map', 'Traffic', 'Terrain', 'Map', 'MFD Data', 'Lightning', 'Rad Alt', 'SXM WX', 'FIS-B WX', 'XPDR'] as const
export type Page = (typeof PAGES)[number]
// Focus is what the small knob sets.
export type Focus = 'baro' | 'heading' | 'altitude' | 'course' | 'range' | 'decision' | 'level' | 'keys'
export type Field = 'TAS' | 'GS' | 'OAT' | 'ISA' | 'TAT' | 'Wind' | 'G Meter'
export const FIELDS: readonly Field[] = ['TAS', 'GS', 'OAT', 'ISA', 'TAT', 'Wind', 'G Meter']
export type Mapped = 'Map' | 'HSI Map' | 'SXM WX' | 'FIS-B WX'
export const mapped = (page: Page): page is Mapped => page === 'Map' || page === 'HSI Map' || page === 'SXM WX' || page === 'FIS-B WX'

// Sheet is one menu open over the page: which of its keys the knob is on, and what has been typed.
export interface Sheet { name: string; at: number; text: string | null; place: number } // at: -1 until it is first shown; text: null until something is typed
// Skies are the airspaces a map shows (116): by kind, and by whether they reach this height.
export interface Skies { show: 'Off' | 'All' | 'Below'; card: 'Off' | 'All' | 'Below'; ceiling: number; smart: boolean; labels: boolean; reach: number; kinds: Record<string, { on: boolean; reach: number }> }
export const SKIES = ['Class B', 'Class C', 'Class D', 'Restricted', 'MOA', 'Other'] as const
export interface Settings {
  units: Units
  clock: { kind: 'utc' | 'local' | 'twelve'; offset: number }
  speeds: { off: string[]; set: Record<string, number> } // the reference speeds left out, and those the pilot has changed, knots
  symbol: 'Standard' | 'Chevron'
  deviations: boolean // the needle on the ADI
  overlay: boolean // the altitude in the other unit too
  vision: { on: boolean; headings: boolean; signs: boolean }
  field: { ADI: Field | null; HSI: Field | null }
  wind: 1 | 2 | 3 // how the wind is written
  pointers: [{ on: boolean; source: 'gps' | 'nav1' }, { on: boolean; source: 'gps' | 'nav2' }]
  minimums: 'altitude' | 'height' // what the minimum is measured by when it is next set
  preview: boolean // the needle of the source to come
  prompting: boolean // a word when a localiser should be chosen
  charts: Record<Mapped, Chart>
  skies: Skies
  strips: { on: boolean; reach: number } // private airports
  roses: { on: boolean; reach: number } // a compass round each VOR
  extension: { on: boolean; reach: number } // the runway's centreline drawn out
  airways: Record<'Map' | 'HSI Map', { low: boolean; high: boolean; reach: { low: number; high: number } }>
  layers: Record<Mapped, string[]> // the weather asked for
  radar: Record<Mapped, string> // whose picture of the rain
  advice: { off: string[]; forecast: 'Off' | 'Current (Auto)' | 'All Forecasts'; surface: string; city: string } // kinds of advisory left out, and the hours ahead
  legend: boolean // which weather is on, on the maps
  terrain: { chart: Chart; view: 'full' | 'arc'; plan: boolean; legend: boolean }
  traffic: { range: number; filter: 'Normal' | 'Above' | 'Below' | 'Unrestricted'; motion: 'absolute' | 'relative' | 'none'; seconds: number; grouping: boolean; display: boolean }
  storm: { range: number; view: 'full' | 'arc'; mode: 'Strike' | 'Cell' }
  decision: { height: number; muted: boolean }
  boxes: string[] // what the MFD Data page shows in each of its six
  criteria: { surface: 'Any' | 'Hard Only' | 'Hard/Soft'; length: number }
  click: number // a share
  close: number // s until a menu left alone shuts, 0 never
}
export interface Unit extends Settings {
  fitted: { heading: boolean; altitude: boolean; field: boolean } // what the installer has it show on the ADI
  powered: boolean // its glass is lit
  supplied: boolean // the aircraft feeds it
  charge: number // s its battery will last
  begun: number // when it was last switched on
  leaving: number | null // when it goes dark
  staying: boolean // the pilot has had it stay on
  aligned: number // s it has been level since
  backlight: { automatic: boolean; level: number }
  baro: { pressure: number; standard: boolean }
  altitude: number // by its own altimeter
  source: Source
  sync: { baro: boolean; source: boolean } // with the rest of the cockpit
  page: Page
  turned: number // when the large knob last turned the page
  spin: { since: number; clicks: number } // how fast it is being turned back
  focus: Partial<Record<Page, Focus>>
  picked: number // the key the small knob is on, on the pages that are keys
  sheets: Sheet[]
  small: boolean // a keypad of letters gives small ones
  used: number // when it was last touched
  knob: { since: number; used: boolean } | null // held down
  touching: Touching
  swipe: number | null // where a finger landed at the foot
  subject: { kind: Kind | 'airspace'; record: unknown } | null // what the information page tells of
  level: number // the height the winds aloft are asked for
  code: string // the one before
  previous: boolean // the code was just changed, so the one before can be had back
  chosen: string // the contact in the traffic page's banner
  tested: { traffic: number; radar: number } // when each test was begun
  stage: 'waiting' | 'armed' | 'called' // the decision height's
  shut: string // the ground's warning whose window has been closed
  window: { advised: number; traffic: boolean } // the traffic warnings there were, and whether their window is up
  lost: boolean // the word of the lost supply is up
  silent: number // s the traffic receiver has been in standby in the air
  localiser: string // the one whose prompt has been answered
  profiles: { active: string; kept: Record<string, Settings> }
  wireless: { name: string; password: string; update: boolean }
  copying: 'Disabled' | 'Enabled' | 'GI 275 Only' // of databases between units
  logs: 'All' | 'New' // which flights' records would be sent out
  failed: { attitude: boolean; air: boolean; heading: boolean; position: boolean } // for the aircraft to set
}

export const LASTS = 3600 // s of battery (13)
export const FILL = 7200 // s the empty battery takes to fill: a guess
export const COUNT = 30 // s it counts before it goes dark on the ground: a guess, as the guide's picture says only "x"
export const START = 4 // s its maker's name stands: a guess
export const ALIGN = 25 // s still and level before its attitude can be trusted: the guide says within the first minute (16)
export const REACHES: readonly number[] = [1, 2.5, 5, 10, 25, 50, 100].map((m) => m * MILE) // the terrain page's (174)
export const LEVEL = { step: 3000 * FOOT, most: 42000 * FOOT } // the heights winds aloft are given for (157)
export const RINGS: readonly number[] = [2, 6, 12, 24, 40].map((m) => m * MILE) // the traffic page's
export const STORMS: readonly number[] = [25, 50, 100, 200].map((m) => m * MILE) // the lightning page's

const SHOWN = ['units', 'clock', 'speeds', 'symbol', 'deviations', 'overlay', 'vision', 'field', 'wind', 'pointers', 'minimums', 'preview', 'prompting', 'charts', 'skies', 'strips', 'roses', 'extension', 'airways', 'layers', 'radar', 'advice', 'legend', 'terrain', 'traffic', 'storm', 'decision', 'boxes', 'criteria', 'click', 'close'] as const satisfies readonly (keyof Settings)[]
const pick = (from: Settings): Settings => structuredClone(Object.fromEntries(SHOWN.map((name) => [name, from[name]]))) as unknown as Settings

// plan is one map as it is delivered. The Map page has north at its top and the HSI's the nose (120).
export function plan(page: Mapped): Chart {
  const m = chart((page === 'SXM WX' || page === 'FIS-B WX' ? 100 : 10) * MILE)
  m.up = page === 'HSI Map' ? 'heading' : 'north'
  m.motion = 'none'
  m.ring = page === 'HSI Map'
  m.topography = page === 'HSI Map' || page === 'Map'
  m.shown = { ...m.shown, intercept: false, fuel: false, missed: true, grid: false, dme: true }
  if (page === 'SXM WX' || page === 'FIS-B WX') m.shown = { ...m.shown, obstacles: false, lines: false, airspaces: false, fix: false, ndb: false, vor: false, dme: false, traffic: false }
  return m
}
export const skies = (): Skies => ({ show: 'All', card: 'All', ceiling: 10000 * FOOT, smart: false, labels: false, reach: 25 * MILE, kinds: Object.fromEntries(SKIES.map((name) => [name, { on: true, reach: 150 * MILE }])) })
const ground = (): Chart => {
  const m = chart(5 * MILE)
  Object.assign(m, { up: 'heading', terrain: true, topography: false, ring: false, extended: false, motion: 'none', vector: 0 })
  m.shown = { terrain: true, obstacles: true, lines: true, plan: false }
  m.reach = { obstacles: 10 * MILE, lines: 10 * MILE, plan: Infinity }
  return m
}
export const settings = (): Settings => ({
  units: { ...UNITS, pressure: 'millibars', fuel: 'kilograms' }, clock: { kind: 'utc', offset: 0 }, speeds: { off: [], set: {} }, symbol: 'Standard', deviations: false, overlay: false, vision: { on: false, headings: true, signs: true },
  field: { ADI: null, HSI: 'GS' }, wind: 1, pointers: [{ on: false, source: 'nav1' }, { on: false, source: 'nav2' }], minimums: 'altitude', preview: false, prompting: true,
  charts: { Map: plan('Map'), 'HSI Map': plan('HSI Map'), 'SXM WX': plan('SXM WX'), 'FIS-B WX': plan('FIS-B WX') }, skies: skies(), strips: { on: true, reach: 25 * MILE }, roses: { on: false, reach: 10 * MILE }, extension: { on: true, reach: 10 * MILE }, airways: { Map: { low: false, high: false, reach: { low: 50 * MILE, high: 100 * MILE } }, 'HSI Map': { low: false, high: false, reach: { low: 50 * MILE, high: 100 * MILE } } },
  layers: { 'SXM WX': ['NEXRAD', 'METARs'], 'FIS-B WX': ['NEXRAD', 'METARs'], Map: [], 'HSI Map': [] }, radar: { 'SXM WX': 'Composite', 'FIS-B WX': 'Regional', Map: 'FIS-B', 'HSI Map': 'FIS-B' }, advice: { off: [], forecast: 'Current (Auto)', surface: 'Off', city: 'Off' }, legend: true, terrain: { chart: ground(), view: 'full', plan: false, legend: true },
  traffic: { range: 6 * MILE, filter: 'Normal', motion: 'absolute', seconds: 30, grouping: true, display: true }, storm: { range: 100 * MILE, view: 'full', mode: 'Strike' }, decision: { height: 200 * FOOT, muted: false },
  boxes: ['Active WPT', 'BRG', 'DIS', 'DIS to DEST', 'GS', 'ETA'], criteria: { surface: 'Any', length: 0 }, click: 0.5, close: 0,
})
export const begin = (s: Suite): Unit => ({
  ...settings(), fitted: { heading: false, altitude: false, field: true }, powered: true, supplied: true, charge: LASTS, begun: s.time - 3600, leaving: null, staying: false, aligned: 3600, backlight: { automatic: true, level: 0.8 },
  baro: { ...s.baro }, altitude: s.altitude, source: s.source, sync: { baro: false, source: false }, page: 'ADI', turned: -Infinity, spin: { since: -Infinity, clicks: 0 }, focus: {}, picked: 0, sheets: [], small: false, used: s.time, knob: null, touching: touching(), swipe: null,
  subject: null, level: 9000 * FOOT, code: s.transponder.code, previous: false, chosen: '', tested: { traffic: -Infinity, radar: -Infinity }, stage: 'waiting', shut: '', window: { advised: 0, traffic: false }, lost: false, silent: 0, localiser: '',
  profiles: { active: 'Default', kept: { Default: settings() } }, wireless: { name: 'GI275', password: '00000000', update: true }, copying: 'Enabled', logs: 'All', failed: { attitude: false, air: false, heading: false, position: false },
})

// ---- the pilots' profiles (20) ----

export const MOST = 7
// keep puts the settings as they stand into the profile that is in use.
export const keep = (u: Unit): void => { u.profiles.kept[u.profiles.active] = pick(u) }
export function create(u: Unit, name: string): boolean {
  if (!name || name in u.profiles.kept || Object.keys(u.profiles.kept).length >= MOST) return false
  keep(u)
  u.profiles.kept[name] = pick(u)
  u.profiles.active = name
  return true
}
export function activate(u: Unit, name: string): void {
  if (!(name in u.profiles.kept)) return
  keep(u)
  u.profiles.active = name
  Object.assign(u, structuredClone(u.profiles.kept[name]))
}

// ---- small questions ----

export const starting = (u: Unit, s: Suite): boolean => u.powered && s.time - u.begun < START
export const aligning = (u: Unit): boolean => u.aligned < ALIGN
export const attitude = (u: Unit): boolean => !u.failed.attitude && !aligning(u) // whether it has one
export const airspeed = (u: Unit, s: Suite): number | null => (u.failed.air || s.flight.airspeed < s.profile.tape.least * KNOT ? null : s.flight.airspeed)
export const setting = (u: Unit): number => (u.baro.standard ? STANDARD : u.baro.pressure)
export const measured = (u: Unit, s: Suite): number => s.flight.pressure - height(setting(u))
export const brightness = (u: Unit): number => (!u.powered ? 0 : u.backlight.automatic ? 1 : u.backlight.level)
// headed is whether it knows where the nose points. Without that it shows the track (16).
export const headed = (u: Unit): boolean => !u.failed.heading && !u.failed.attitude && !aligning(u)
export const nose = (u: Unit, s: Suite): number => (headed(u) ? s.flight.heading : s.flight.track)
export const located = (u: Unit): boolean => !u.failed.position
export const about = (u: Unit, s: Suite): Suite => (u.source === s.source ? s : { ...s, source: u.source }) // the cockpit as its own needle sees it
export const deviation = (u: Unit, s: Suite, source: Source = u.source): Needle => {
  const n = needle(s, source)
  return source === 'gps' && !located(u) ? { ...n, across: null, distance: null, name: '' } : n
}
export const path = (u: Unit, s: Suite): Slope | null => (u.source === 'gps' && !located(u) ? null : slope(about(u, s)))
const tuned = (s: Suite, source: 'nav1' | 'nav2'): boolean => { const f = Math.round(s.radio.tuned[source].active / 1e4); return f < 11200 && Math.floor(f / 10) % 2 === 1 } // a localiser's channel: odd tenths under 112
// titled is a source's name: numbered where there are two of its kind (52).
export const titled = (s: Suite, source: Source): string => (source === 'gps' ? 'GPS' : `${tuned(s, source) ? 'LOC' : 'VOR'}${source === 'nav1' ? 1 : 2}`)
export const SOURCES: readonly Source[] = ['gps', 'nav1', 'nav2']
export function choose(u: Unit, s: Suite, source: Source): void {
  u.source = source
  if (u.sync.source) s.source = source
}
export const cycle = (u: Unit, s: Suite): void => choose(u, s, SOURCES[(SOURCES.indexOf(u.source) + 1) % 3])
// written is a true or a magnetic bearing as this unit's pilot has asked for angles.
export const written = (u: Unit, s: Suite, bearing: number | null, magnetic = false): Figure => angle(bearing === null ? null : turned(bearing + (magnetic ? s.variation : 0)), s.variation, u.units)
export const card = (u: Unit, s: Suite, bearing: number, magnetic = false): number => turned(bearing + (magnetic ? s.variation : 0) - north(s.variation, u.units)) // the same as an angle on the compass card
export const share = (u: Unit): number => clamp(u.charge / LASTS, 0, 1)
export const focused = (u: Unit): Focus => u.focus[u.page] ?? ({ ADI: 'baro', CDI: 'course', HSI: 'heading', 'Rad Alt': 'decision', XPDR: 'keys', 'MFD Data': 'keys' } as Partial<Record<Page, Focus>>)[u.page] ?? 'range'
export function open(u: Unit, name: string): void { // its highlight starts where the menu says, which is settled when it is first laid out
  u.sheets.push({ name, at: -1, text: null, place: 0 })
  u.touching.scroll[name] = 0
}
export const back = (u: Unit): void => { u.sheets.pop() }
export const sheet = (u: Unit): Sheet | null => u.sheets[u.sheets.length - 1] ?? null

// Radar is what the radar altimeter gives, coarser the higher it is, as a rotorcraft's is shown (255), or its test's.
export const TESTING = 6 // s: a guess
export function radar(u: Unit, s: Suite): number | null {
  const run = s.time - u.tested.radar
  if (run < TESTING) return (run < 1.5 ? run / 1.5 : run < 4 ? 1 : Math.max(0, 1 - (run - 4) / 1.5)) * 50 * FOOT
  const h = s.flight.height
  if (h === null || h > 2500 * FOOT) return null
  const metres = u.units.altitude === 'metres', n = metres ? h : h / FOOT, size = metres ? (n < 16 ? 1 : n <= 60 ? 2 : 5) : n < 50 ? 1 : n <= 200 ? 5 : 10
  return Math.max(0, Math.round(n / size) * size) * (metres ? 1 : FOOT)
}
export const below = (u: Unit, s: Suite): boolean => { const h = radar(u, s); return h !== null && !s.flight.grounded && h <= u.decision.height }

// At is everything a page is drawn from and set through.
export interface At { u: Unit; s: Suite; w: World; k: Kit | null }
