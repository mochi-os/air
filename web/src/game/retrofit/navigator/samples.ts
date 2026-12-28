// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What this unit's tests share: a country made up for them, with an airport that has every
// kind of procedure, beacons, airways, airspaces and masts, a unit flying over it, and a
// hand to work the unit with.

import { destination, type Place } from '../../earth'
import { type Airport, type Airspace, type Beacon, Database, type Fix, memory, type Part, type Procedure } from '../../garmin/database'
import { adopt, begin as start } from '../../garmin/guidance'
import { arrive, depart, fresh as blank, insert, type Plan } from '../../garmin/plan'
import { Relief } from '../../garmin/terrain'
import { type Kit, kit } from '../chart'
import type { Flight } from '../flight'
import { D, FOOT, KNOT, MILE } from '../paint'
import { begin, step as advance, type Suite, type World } from '../suite'
import { flight, lit, make, paper, place, poke, profile, see, tap } from '../testing'
import type { Layout, Widget } from '../touch'
import * as unit from './index'
import { type Name, PAGES } from './pages'
import { released } from './sketch'
import { type About, type Desk, go, type Spot, type Unit } from './state'

export const HOME = place(44, 4, 300)
export const from = (p: Place, bearing: number, miles: number, feet = 0): Place => ({ ...destination(p, bearing * D, miles * MILE), altitude: feet * FOOT })
const fix = (identifier: string, at: Place, region = 'LF'): Fix => ({ kind: 'fix', identifier, region, name: identifier, place: at })
const EAST = from(HOME, 90, 0.7, 300), WEST = from(HOME, 270, 0.7, 300)
export const FIXES = {
  final: fix('FINAL', from(EAST, 90, 5)), inter: fix('INTER', from(EAST, 90, 10)), first: fix('CORAL', from(EAST, 70, 17)), missed: fix('MISTY', from(WEST, 270, 8)),
  north: fix('NOVEL', from(HOME, 0, 12)), further: fix('NEVER', from(HOME, 10, 30)), south: fix('SALTY', from(HOME, 170, 20)), nearer: fix('SOBER', from(HOME, 150, 11)), away: fix('AWAYS', from(HOME, 75, 28)), twin: fix('TWINS', from(HOME, 200, 15)), other: fix('TWINS', from(HOME, 330, 25), 'LS'),
}
const part = (path: Part['path'], f: Fix, more: Partial<Part> = {}): Part => ({ path, name: f.identifier, place: f.place, ...more })
const above = (feet: number): Part['limit'] => ({ rule: 'above', altitude: feet * FOOT })
const approach = (name: string, guidance: Procedure['guidance'], vertical: boolean): Procedure => ({
  kind: 'approach', name, runway: '27', guidance, slope: 3 * D, crossing: 15, vertical, minimum: 550 * FOOT,
  transitions: [{ name: 'CORAL', parts: [part('IF', FIXES.first, { role: 'initial' }), part('TF', FIXES.inter, { limit: above(3000) })] }, { name: 'AWAYS', parts: [part('IF', FIXES.away, { role: 'initial' }), part('TF', FIXES.inter, { limit: above(3000) })] }],
  parts: [part('IF', FIXES.inter, { role: 'intermediate' }), part('TF', FIXES.final, { role: 'final', limit: above(2000) }), { path: 'TF', name: 'RW27', place: EAST, role: 'missed', limit: { rule: 'at', altitude: 350 * FOOT }, slope: 3 * D }],
  missed: [{ path: 'CA', name: '1000FT', course: 270 * D, limit: above(1000) }, part('DF', FIXES.missed, { limit: above(3000) }), part('HM', FIXES.missed, { course: 90 * D, distance: 4 * MILE, turn: 'right', limit: above(3000) })],
})
const ways = (kind: 'departure' | 'arrival', name: string, runway: string, parts: Part[], transitions: Procedure['transitions']): Procedure => ({ kind, name, runway, guidance: '', slope: null, crossing: null, vertical: false, minimum: null, transitions, parts, missed: [] })
const end = (name: string, at: Place, bearing: number) => ({ name, place: at, bearing: bearing * D, displaced: 0, crossing: 15, slope: 3 * D })
const blankfield = { kind: 'airport' as const, region: 'LF', variation: 2 * D, private: false, pads: [], frequencies: [], procedures: [] }
export const FIELD: Airport = {
  ...blankfield, identifier: 'LFAA', name: 'ALPHA', city: 'Alphaville', place: HOME,
  runways: [{ length: 2500, width: 45, surface: 'asphalt', lit: true, ends: [end('09', WEST, 90), end('27', EAST, 270)] }],
  frequencies: [{ use: 'ATIS', value: 127.5, name: 'ALPHA' }, { use: 'TOWER', value: 118.1, name: 'ALPHA' }, { use: 'GROUND', value: 121.8, name: 'ALPHA' }, { use: 'ILS', value: 110.3, name: '27' }],
  procedures: [
    approach('ILS RWY 27', 'ils', false), approach('RNAV (GPS) RWY 27', 'gps', true), approach('VOR RWY 27', 'vor', false),
    ways('departure', 'NOVEL1', '27', [{ path: 'CA', name: '1000FT', course: 270 * D, limit: above(1000) }, part('DF', FIXES.north)], [{ name: 'NEVER', parts: [part('TF', FIXES.further)] }]),
    ways('departure', 'NOVEL1', '09', [{ path: 'CA', name: '1000FT', course: 90 * D, limit: above(1000) }, part('DF', FIXES.north)], [{ name: 'NEVER', parts: [part('TF', FIXES.further)] }]),
    ways('arrival', 'SOBER2', '', [part('IF', FIXES.nearer, { limit: { rule: 'at', altitude: 4000 * FOOT } }), part('TF', FIXES.inter, { limit: above(3000) })], [{ name: 'SALTY', parts: [part('IF', FIXES.south), part('TF', FIXES.nearer)] }]),
  ],
}
const strip: Airport = { ...blankfield, identifier: 'LFBB', name: 'BRAVO', city: 'Bravotown', private: true, place: from(HOME, 45, 14, 900), runways: [{ length: 800, width: 20, surface: 'grass', lit: false, ends: [end('18', from(HOME, 45, 14, 900), 180), end('36', from(from(HOME, 45, 14, 900), 180, 0.43, 900), 0)] }] }
const pad: Airport = { ...blankfield, kind: 'heliport', identifier: 'LFHH', name: 'HOSPITAL', city: 'Alphaville', place: from(HOME, 120, 3, 350), runways: [], pads: [{ name: 'H1', place: from(HOME, 120, 3, 350), length: 20, width: 20, surface: 'concrete', approaches: [0, Math.PI] }] }
const beacon = (kind: Beacon['kind'], identifier: string, frequency: number, at: Place): Beacon => ({ kind, identifier, region: 'LF', name: `${identifier} BEACON`, place: at, frequency, variation: 2 * D, ranging: kind !== 'ndb' })
const VOR = beacon('vor', 'ABC', 113, from(HOME, 60, 20, 1000))
const ring = (at: Place, miles: number): Place[] => Array.from({ length: 24 }, (_, i) => from(at, i * 15, miles))
const space = (identifier: string, name: string, kind: string, at: Place, miles: number, floor: number, ceiling: number): Airspace => ({ identifier, name, class: kind, floor: floor * FOOT, ceiling: ceiling * FOOT, grounded: false, ring: ring(at, miles) })
const names = (all: (Fix | Beacon)[], floor: number) => all.map((f) => ({ identifier: f.identifier, region: f.region, place: f.place, floor: floor * FOOT }))
export const RECORDS = {
  airports: [FIELD, strip, pad], beacons: [VOR, beacon('ndb', 'LYO', 350, from(HOME, 300, 9)), beacon('vor', 'ABX', 115.5, from(HOME, 240, 35))], fixes: Object.values(FIXES),
  airspaces: [space('d1', 'ALPHA CTR', 'D', HOME, 5, 0, 2500), space('r1', 'LF-R44', 'restricted', from(HOME, 0, 16), 4, 0, 9000), space('c1', 'ALPHA TMA', 'C', HOME, 25, 4500, 9500)],
  airways: [{ name: 'V12', fixes: names([FIXES.south, FIXES.nearer, VOR, FIXES.away], 3000) }, { name: 'J50', fixes: names([FIXES.further, VOR, FIXES.south], 18000) }],
  obstacles: [{ identifier: 'm1', kind: 'tower' as const, place: from(HOME, 100, 6, 1300), height: 200, lit: true }], lines: [{ identifier: 'l1', places: [from(HOME, 80, 4, 420), from(HOME, 80, 8, 420)] }],
}
let shared: Promise<World> | null = null
export const country = (): Promise<World> => (shared ??= (async () => {
  const database = new Database(memory(RECORDS, { effective: '2025-11-27', expires: '2025-12-25', origin: 'Sample' }))
  await database.load(HOME, 60 * MILE)
  const relief = new Relief((p) => ({ height: 90 + 60 * Math.sin(p.latitude * 500), water: false }))
  while (relief.fill(HOME, 30000, 0, 100000));
  return { database, relief, variation: () => 2 * D }
})())
export const NOWHERE: World = { database: null, relief: null, variation: () => 0 }

// Bench is a unit at work.
export interface Bench {
  u: Unit
  s: Suite
  w: World
  k: Kit
  f: Partial<Flight> // what the flight is changed to from the next step on
  desk: () => Desk
  layout: () => Layout
  see: () => string
  step: (count?: number, seconds?: number) => void
  tap: (words: string, nth?: number) => void
  type: (text: string) => void
  push: (key: string) => void
  hold: (key: string, seconds: number) => void
  open: (name: Name, about?: About, tab?: string) => void
  draw: () => { words: string[]; marks: number; depth: number }
}
export function bench(w: World, o: Partial<Flight> = {}, k: Kit = kit(make)): Bench {
  let f: Flight = flight({ place: from(HOME, 80, 22, 3500), pressure: 3500 * FOOT, height: null, heading: 262 * D, track: 260 * D, speed: 120 * KNOT, true: 120 * KNOT, airspeed: 116 * KNOT, ...o })
  const s = begin(profile, f, 'FHEUX', w), u = unit.fresh(s, w), b = {} as Bench
  const desk = (): Desk => ({ u, s: u.demo?.suite ?? s, w, k }), layout = (): Layout => unit.layout(desk())
  Object.assign(b, {
    u, s, w, k, f: {}, desk, layout, see: () => see(layout()),
    step: (count = 1, seconds = 0.2) => {
      for (let i = 0; i < count; i++) {
        f = { ...f, time: f.time + seconds, ...b.f }
        b.f = {}
        if (f.speed > 0) f = { ...f, place: { ...destination(f.place, f.track, f.speed * seconds), altitude: f.place.altitude + f.climb * seconds }, pressure: f.pressure + f.climb * seconds, flown: f.flown + seconds }
        advance(s, f, w, seconds)
        unit.step(u, s, w, seconds)
      }
    },
    tap: (words: string, nth = 0) => { u.touched = s.time; tap({ touching: u.touching, layout, now: () => s.time }, words, nth); released(desk()) },
    type: (text: string) => {
      for (const x of text) {
        const find = () => lit(layout()).find((l) => l.widget.name === `letter ${x}` || l.widget.name === `figure ${x}`)
        if (!find()) b.tap(/[0-9]/.test(x) ? '123' : x > 'M' ? 'N–Z' : 'A–M')
        b.tap(find()?.widget.name ?? `letter ${x}`)
      }
    },
    push: (key: string) => { unit.push(u, s, w, key, true); unit.push(u, s, w, key, false) },
    hold: (key: string, seconds: number) => { unit.push(u, s, w, key, true); b.step(Math.ceil(seconds / 0.2)); unit.push(u, s, w, key, false) },
    open: (name: Name, about: About = {}, tab = '') => go(desk(), name, about, tab),
    draw: () => { const p = paper(); unit.draw(p.c, u, s, w, k); return { words: p.words.map((x) => x.text), marks: p.marks(), depth: p.depth() } },
  })
  b.step(6)
  return b
}
// planned puts a plan before it: from the strip by way of the south to the airport.
export const PLAN = (): Plan => arrive(insert(insert(depart(blank(), strip), FIXES.away), FIXES.first), FIELD)
export function planned(b: Bench, plan: Plan = PLAN()): Bench {
  adopt(b.s.navigator, plan)
  start(b.s.navigator)
  b.step(6)
  return b
}

// ---- a hand that tries everything ----

// copy is another of a plain value; the database's own records, which nothing changes, are left as they are.
function copy<T>(value: T): T {
  if (typeof value !== 'object' || value === null) return value
  if (Array.isArray(value)) return value.map(copy) as T
  if (value instanceof Map) return new Map([...value].map(([name, one]) => [name, copy(one)])) as T
  if (value instanceof Set) return new Set(value) as T
  if ('procedures' in value) return value
  const out: Record<string, unknown> = {}
  for (const name in value) out[name] = copy(value[name])
  return out as T
}
export interface Kept { unit: Unit; suite: Suite }
export const keep = (b: Bench): Kept => ({ unit: copy(b.u), suite: copy(b.s) })
export const restore = (b: Bench, was: Kept): void => { Object.assign(b.u, copy(was.unit)); Object.assign(b.s, copy(was.suite)) }
// where says what is up, near enough that two places a finger can be in are told apart.
export function where(u: Unit): string {
  const p = u.stack[u.stack.length - 1], t = u.typed
  return [u.stage, u.prompt, p.name, p.tab, p.ask, p.about.kind, p.about.source, p.about.spot?.kind, t.keys, t.finding && t.tab, t.choosing, t.asking, !!t.wrong, !!t.several.length, !!u.sketch, !!u.charts.preview.middle, !!u.chart.middle].join('|')
}
export interface Tour { places: string[]; pages: Set<string>; touches: number; wrong: string[] }
// tour touches every key that is lit wherever it comes to, once each from the same start, and draws what comes of it.
export function tour(b: Bench, most = Infinity, about: (place: string) => boolean = () => true): Tour {
  const start = keep(b), queue: { was: Kept; way: string[] }[] = [{ was: start, way: [] }], seen = new Set([where(b.u)]), out: Tour = { places: [], pages: new Set(), touches: 0, wrong: [] }
  for (let at = queue.shift(); at && out.touches < most; at = queue.shift()) {
    restore(b, at.was)
    const place = where(b.u), all = lit(b.layout())
    out.places.push(place)
    out.pages.add(b.u.stack[b.u.stack.length - 1].name)
    for (let i = 0; i < all.length; i++) {
      restore(b, at.was)
      const now = lit(b.layout())[i], way = [...at.way, now?.widget.name ?? now?.widget.words ?? '?']
      out.touches++
      b.u.touched = b.s.time
      try {
        poke({ touching: b.u.touching, layout: b.layout, now: () => b.s.time }, now.widget, now.list)
        const drawn = b.draw()
        if (drawn.depth !== 0 || !drawn.marks) out.wrong.push(`${way.join(' > ')}: depth ${drawn.depth}, ${drawn.marks} marks`)
      } catch (e) { out.wrong.push(`${way.join(' > ')}: ${(e as Error).message.slice(0, 200)}`) }
      const next = where(b.u)
      if (!seen.has(next) && about(next)) { seen.add(next); queue.push({ was: keep(b), way }) }
    }
  }
  restore(b, start)
  return out
}

// ---- every page ----

const spot: Spot = { kind: 'fix', name: 'NEVER', title: 'NEVER', region: 'LF', place: FIXES.further.place }
// WAYS is what each page is opened with, where the bare page is not all there is of it.
export const WAYS: Partial<Record<Name, [About, string][]>> = {
  waypoints: [[{}, '']], waypoint: ['airport', 'fix', 'vor', 'ndb', 'user'].flatMap((kind): [About, string][] => (kind === 'airport' ? ['Info', 'Preview', 'Procedures', 'Runways', 'Frequencies', 'WX Data', 'NOTAMs', 'NRST VRPs'].map((tab): [About, string] => [{ kind }, tab]) : [[{ kind }, '']])),
  near: ['airport', 'fix', 'vor', 'ndb', 'user', 'airspace', 'centre', 'visual'].map((kind) => [{ kind }, '']),
  mapping: ['Map', 'Aviation', 'Airspace', 'Land', 'Traffic', 'Weather'].map((tab) => [{}, tab]), search: ['Recent', 'Nearest', 'Flight Plan', 'User', 'Search Name', 'Search City'].map((tab) => [{}, tab]),
  procedure: ['departure', 'arrival', 'approach'].map((kind) => [{ kind }, '']), weather: ['broadcast', 'satellite', 'connext', 'storm'].flatMap((source) => ['', 'legend', 'status', 'reports', 'stations', 'settings'].map((tab): [About, string] => [{ source }, tab])),
  hold: [[{ key: 2 }, ''], [{ spot, name: 'NEVER' }, '']], pattern: [[{ key: 2 }, ''], [{ spot, name: 'NEVER' }, '']], airway: [[{ key: 2 }, '']], constraint: [[{ key: 3 }, '']], direct: [[{ spot }, ''], [{}, '']], create: [[{}, ''], [{ spot }, '']],
  airspace: [[{ name: 'ALPHA CTR' }, '']], timers: [[{}, 'Generic'], [{}, 'Trip/Departure']], demo: ['', 'gps', 'nav', 'clock'].map((tab) => [{}, tab]), notice: [[{}, ''], [{ index: 0 }, '']], stored: [[{}, ''], [{ index: 0 }, '']], preview: [[{ index: 0 }, '']], status: [[{}, 'Active'], [{}, 'Standby'], [{}, 'SYNC']],
}
// laden is a unit with something of everything in it.
export function laden(t: Bench): Bench {
  planned(t)
  t.open('plan')
  t.tap('Menu')
  t.tap('Store')
  t.tap('OK')
  t.open('create', {})
  t.tap('Create')
  t.u.notices = [{ name: 1, kind: 'once', words: 'CHECK FUEL', period: 60, at: Infinity, done: false }]
  t.open('home')
  return t
}
// all opens each page every way it is opened, and touches every key on it and on the windows it puts up.
export function all(t: Bench, names: Name[], most: number): string[] {
  const was = keep(t), wrong: string[] = []
  for (const name of names) for (const [about, tab] of WAYS[name] ?? [[{}, ''] as [About, string]]) {
    restore(t, was)
    go(t.desk(), name, structuredClone(about), tab)
    const drawn = t.draw()
    if (drawn.depth !== 0 || !drawn.marks || !drawn.words.length) wrong.push(`${name} ${tab}: opened`)
    const here = where(t.u).split('|').slice(0, 4).join('|'), r = tour(t, most, (place) => place.startsWith(here))
    wrong.push(...r.wrong.map((x) => `${name} ${JSON.stringify(about).slice(0, 40)} ${tab}: ${x}`))
  }
  restore(t, was)
  return wrong
}
export const NAMES = Object.keys(PAGES) as Name[]
// idle is every option of every window of choices that changes nothing when it is taken, but for the one that stands already.
export function idle(t: Bench): string[] {
  const was = keep(t), out: string[] = [], options = () => lit(t.layout()).filter((x) => x.widget.name?.startsWith('choice ') && !x.widget.chosen)
  const poked = (one: { widget: Widget; list: string }): void => { t.u.touched = t.s.time; poke({ touching: t.u.touching, layout: t.layout, now: () => t.s.time }, one.widget, one.list) }
  const told = (): string => { const { touching: _, ...unit } = t.u, page = t.u.stack[t.u.stack.length - 1]; return JSON.stringify([{ ...unit, touched: 0, stack: [{ ...page, ask: '' }] }, t.s.radio, t.s.terrain, t.s.transponder, t.s.source, t.s.navigator.plan, t.s.navigator.unit]) }
  for (const name of NAMES) for (const [about, tab] of WAYS[name] ?? [[{}, ''] as [About, string]]) {
    restore(t, was)
    go(t.desk(), name, structuredClone(about), tab)
    const page = keep(t), count = lit(t.layout()).length
    for (let i = 0; i < count; i++) {
      restore(t, page)
      const one = lit(t.layout())[i]
      poked(one)
      if (!t.layout().over) continue
      const window = keep(t), many = options().length
      for (let k = 0; k < many; k++) {
        restore(t, window)
        const before = told(), option = options()[k]
        poked(option)
        if (told() === before) out.push(`${name} ${tab} ${one.widget.name}: ${option.widget.name}`)
      }
    }
  }
  restore(t, was)
  return out
}
