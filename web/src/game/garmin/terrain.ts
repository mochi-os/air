// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The ground a flight deck knows, and its warnings of it. Heights come only
// from the function the engine hands in, kept in a grid that fills over many
// frames, so that the map, the synthetic view and the warnings all read one
// set. What is warned of, and how high, is each unit's own (Limits); how a
// recovery is flown, and the least and most a warning may leave, are the
// terrain warning standard's (ETSO-C151b, appendices 1 and 3, which the FAA's
// TSO-C151b shares).

import { destination, geodesic, type Place } from '../earth'
import { apart, type Airport, type Line, type Obstacle } from './database'
import { signed, turned } from './path'

const MILE = 1852
const FOOT = 0.3048
const GRAVITY = 9.80665
const D = Math.PI / 180

// Ground is what an aircraft would hit at a place: how high above the sea, and whether it is water. Null is the open sea.
export interface Ground {
  height: number
  water: boolean
}
export type Survey = (place: Place) => Ground | null

// The grid: tiles about as wide as they are high at any latitude, CELLS a side. Each level's are four times the size of the one below's.
// Surveying them all takes a while, so each is sketched first, BLOCKS a side: enough for a picture until the rest is known, never for a warning.
const TILE = 0.25 * D // 15 NM
const CELLS = 100 // so 280 m a cell
const BLOCKS = 10
export const LEVELS = 4
interface Grid {
  side: number // cells
  heights: Float32Array
  kinds: Uint8Array // 0 not surveyed yet, 1 land, 2 water
  next: number // the next cell to survey
}
type Tile = { whole: Grid; sketch: Grid }
interface Spot { key: number; up: number; along: number } // the tile, and the shares of it below and beside the place
const grid = (side: number): Grid => ({ side, heights: new Float32Array(side * side), kinds: new Uint8Array(side * side), next: 0 })

export class Relief {
  private readonly survey: Survey
  private readonly levels: Map<number, Tile>[] = Array.from({ length: LEVELS }, () => new Map())
  constructor(survey: Survey) {
    this.survey = survey
  }

  // level is the coarsest grid that still shows as much as a picture so many metres a point can.
  static level(metres: number): number {
    let level = 0
    while (level < LEVELS - 1 && (TILE * 6371008.8 * 4 ** (level + 1)) / CELLS <= metres * 1.5) level++
    return level
  }
  // columns is how many tiles go round the earth in a band: fewer toward the poles.
  private static columns(band: number, size: number): number {
    return Math.max(1, Math.round((2 * Math.PI * Math.max(Math.cos((band + 0.5) * size), 0)) / size))
  }
  private static spot(latitude: number, longitude: number, size: number): Spot {
    const bands = Math.round(Math.PI / size)
    const up = Math.min(bands - 1e-9, Math.max(0, (latitude + Math.PI / 2) / size))
    const band = Math.floor(up)
    const count = Relief.columns(band - bands / 2, size)
    const round = (turned(longitude + Math.PI) / (2 * Math.PI)) * count
    const across = Math.min(count - 1, Math.floor(round))
    return { key: band * 65536 + across, up: up - band, along: round - across }
  }
  private static middle(band: number, across: number, size: number, row = 0, column = 0, side = 1): Place {
    const bands = Math.round(Math.PI / size), count = Relief.columns(band - bands / 2, size)
    return { latitude: (band + (row + 0.5) / side) * size - Math.PI / 2, longitude: ((across + (column + 0.5) / side) / count) * 2 * Math.PI - Math.PI, altitude: 0 }
  }

  // at is the ground at a place as far as it is known: null where it is not surveyed yet.
  at(place: { latitude: number; longitude: number }, level = 0): Ground | null {
    return this.read(place, level, 'whole')
  }
  private read(place: { latitude: number; longitude: number }, level: number, part: keyof Tile): Ground | null {
    const s = Relief.spot(place.latitude, place.longitude, TILE * 4 ** level), g = this.levels[level].get(s.key)?.[part]
    if (!g) return null
    const cell = (share: number) => Math.min(g.side - 1, Math.floor(share * g.side)), i = cell(s.up) * g.side + cell(s.along)
    return g.kinds[i] ? { height: g.heights[i], water: g.kinds[i] === 2 } : null
  }
  // drawn is the ground for a picture so many metres a point: from the grid that suits it or, while that is not surveyed there, the
  // finest of the wider grids and the sketches that is, or else a finer one.
  drawn(place: { latitude: number; longitude: number }, metres: number): Ground | null {
    const suited = Relief.level(metres)
    for (let level = suited; level <= LEVELS; level++) {
      const found = (level < LEVELS ? this.read(place, level, 'whole') : null) ?? (level > suited ? this.read(place, level - 1, 'sketch') : null)
      if (found) return found
    }
    for (let level = suited - 1; level >= 0; level--) {
      const found = this.read(place, level, 'whole') ?? this.read(place, level, 'sketch')
      if (found) return found
    }
    return null
  }

  // fill surveys up to so many cells round a place, the nearest tiles first, and answers whether there are more to do; sketch does the
  // tiles' sketches.
  fill(centre: Place, radius: number, level: number, budget: number): boolean {
    return this.work(centre, radius, level, budget, 'whole')
  }
  sketch(centre: Place, radius: number, level: number, budget: number): boolean {
    return this.work(centre, radius, level, budget, 'sketch')
  }
  private work(centre: Place, radius: number, level: number, budget: number, part: keyof Tile): boolean {
    const size = TILE * 4 ** level, bands = Math.round(Math.PI / size), held = this.levels[level]
    const angle = radius / 6371008.8
    const first = Math.max(0, Math.floor((centre.latitude - angle + Math.PI / 2) / size)), last = Math.min(bands - 1, Math.floor((centre.latitude + angle + Math.PI / 2) / size))
    const wanted: { key: number; band: number; across: number; distance: number }[] = []
    // how far round the earth the circle reaches: all the way where a pole lies in it
    const round = Math.abs(centre.latitude) + angle >= Math.PI / 2 ? Math.PI : Math.asin(Math.min(1, Math.sin(angle) / Math.cos(centre.latitude)))
    for (let band = first; band <= last; band++) {
      const count = Relief.columns(band - bands / 2, size)
      const reach = Math.min(Math.PI, round + (2 * Math.PI) / count)
      const from = Math.floor(((centre.longitude - reach + Math.PI) / (2 * Math.PI)) * count), steps = Math.min(count, Math.ceil((reach / Math.PI) * count) + 1)
      for (let k = 0; k < steps; k++) {
        const across = (((from + k) % count) + count) % count, key = band * 65536 + across
        const g = held.get(key)?.[part]
        if (g && g.next >= g.side * g.side) continue
        const distance = apart(centre, Relief.middle(band, across, size))
        if (distance <= radius + size * 6371008.8) wanted.push({ key, band, across, distance })
      }
    }
    wanted.sort((a, b) => a.distance - b.distance)
    for (const w of wanted) {
      let tile = held.get(w.key)
      if (!tile) held.set(w.key, (tile = { whole: grid(CELLS), sketch: grid(BLOCKS) }))
      const g = tile[part]
      for (; g.next < g.side * g.side; g.next++) {
        if (budget-- <= 0) return true
        const found = this.survey(Relief.middle(w.band, w.across, size, Math.floor(g.next / g.side), g.next % g.side, g.side))
        g.heights[g.next] = found?.height ?? 0
        g.kinds[g.next] = !found || found.water ? 2 : 1
      }
    }
    return false
  }
  // drop forgets the tiles out of reach of a place.
  drop(centre: Place, radius: number): void {
    this.levels.forEach((held, level) => {
      const size = TILE * 4 ** level
      for (const key of held.keys()) if (apart(centre, Relief.middle(Math.floor(key / 65536), key % 65536, size)) > radius * 4 ** level + size * 6371008.8) held.delete(key)
    })
  }
}

// Band is a colour for ground, or an obstacle's top, from a height against the aircraft up.
export interface Band {
  above: number // m, negative below the aircraft
  colour: string
}
// shade is the colour of a height against the aircraft's, by bands listed from the highest down: null below them all.
export function shade(bands: readonly Band[], height: number, altitude: number): string | null {
  for (const b of bands) if (height - altitude >= b.above) return b.colour
  return null
}

// Graph is a line of points read straight between, held at its ends.
export type Graph = readonly (readonly [number, number])[]
export function along(graph: Graph, x: number): number {
  if (x <= graph[0][0]) return graph[0][1]
  for (let i = 1; i < graph.length; i++) {
    const [a, b] = [graph[i - 1], graph[i]]
    if (x <= b[0]) return a[1] + ((b[1] - a[1]) * (x - a[0])) / (b[0] - a[0])
  }
  return graph[graph.length - 1][1]
}

// Limits are what a unit warns of. Lengths are metres, times seconds, rates metres a second.
export interface Limits {
  look: { caution: number; warning: number } // how far ahead, in time
  near: number // that time's share close to a runway, whole again 15 NM off
  delay: { caution: number; warning: number } // how long a descent is taken to go on before the pilot levels off
  width: { least: number; spread: number } // half the path ahead: at the aircraft, and per metre ahead
  clearance: Graph // the least height over ground ahead, by distance to the nearest runway
  cautions: boolean // whether anything short of a warning is given
  quiet: { height: number; distance: number } | null // none ahead, this low over the runway and this near it
  slow: number | null // nor below this speed
  descent: { caution: Graph; warning: Graph } | null // the height a rate of descent is too much below
  premature: Graph | null // the height over the destination that is too low, by distance to it
  sink: { loss: Graph; rate: Graph; height: number; distance: number; turn: number } | null // after take-off, by height
  calls: readonly number[] // heights spoken on the way down
  datum: number // within this of an airport they are over its nearest threshold, else over the ground
}

export type Threat = 'terrain' | 'obstacle' | 'wire'
export interface Alert {
  kind: 'impact' | 'clearance' | 'descent' | 'premature' | 'sink' | 'call'
  threat: Threat
  level: 'warning' | 'caution' | 'advisory'
  place: Place | null // where the danger is
  height: number // a call's, or the danger's top
}
export interface Flight {
  place: Place
  track: number
  speed: number // over the ground
  climb: number
  turn: number // rad/s, right positive
}
export interface Strip {
  airport: Airport
  distance: number // to the nearest point of the runway
  elevation: number // of its nearer threshold
  between: boolean // the aircraft is over it, end to end
}

// strip is the runway nearest an aircraft, of the airports given.
export function strip(airports: readonly Airport[], here: Place): Strip | null {
  let best: Strip | null = null
  const offer = (s: Strip) => {
    if (!best || s.distance < best.distance) best = s
  }
  for (const airport of airports) {
    if (apart(here, airport.place) > 40 * MILE) continue
    for (const r of airport.runways) {
      const [a, b] = r.ends
      const whole = geodesic(a.place, b.place), from = geodesic(a.place, here)
      const x = from.distance * Math.cos(from.bearing - whole.bearing), y = from.distance * Math.sin(from.bearing - whole.bearing)
      const beyond = Math.max(-x, x - whole.distance, 0)
      offer({ airport, distance: Math.hypot(beyond, y), elevation: x < whole.distance / 2 ? a.place.altitude : b.place.altitude, between: beyond === 0 && Math.abs(y) < Math.max(r.width, 60) })
    }
    for (const p of airport.pads) offer({ airport, distance: apart(here, p.place), elevation: p.place.altitude, between: false })
    if (!airport.runways.length && !airport.pads.length) offer({ airport, distance: apart(here, airport.place), elevation: airport.place.altitude, between: false })
  }
  return best
}

// Watch is what the warnings remember from one look to the next.
export interface Watch {
  departure: { place: Place; track: number; elevation: number } | null
  highest: number // since take-off
  before: number | null // the height the calls are made on, last time
  flying: boolean
}
export const watch = (): Watch => ({ departure: null, highest: -Infinity, before: null, flying: false })

const PULL = 0.25 * GRAVITY // the standard's recovery
// loss is how far a descent goes on once a warning is given: the pilot's delay, then the pull out of it.
export const loss = (climb: number, delay: number) => (climb >= 0 ? 0 : -climb * delay + (climb * climb) / (2 * PULL))

export interface Outlook {
  alerts: Alert[] // the most urgent first
  danger: Place[] // where the ground or an obstacle ahead is too high: the area shown on the map
}
const ORDER: Record<Alert['kind'], number> = { descent: 0, impact: 1, clearance: 2, premature: 3, sink: 4, call: 5 }
const URGENT = { warning: 0, caution: 1, advisory: 2 }

// look is every warning due now. Ground not surveyed yet warns of nothing: ready answers whether the path ahead is known.
export function look(state: Watch, limits: Limits, relief: Relief, here: Flight, airports: readonly Airport[], destination_: Airport | null, obstacles: readonly Obstacle[], lines: readonly Line[], inhibited = false): Outlook {
  const alerts: Alert[] = [], danger: Place[] = []
  const altitude = here.place.altitude
  const under = relief.at(here.place)
  const height = under ? altitude - under.height : null
  const near = strip(airports, here.place)
  const distance = near?.distance ?? Infinity
  const rate = -here.climb

  // take-off: what the aircraft climbs away from, and the most it has climbed to
  const flying = here.speed > 20 && height !== null && height > 10
  if (flying && !state.flying) {
    state.departure = near && near.distance < MILE ? { place: here.place, track: here.track, elevation: near.elevation } : null
    state.highest = altitude
  }
  if (!flying && height !== null) state.departure = null
  state.flying = flying
  state.highest = Math.max(state.highest, altitude)

  const quiet = !!limits.quiet && !!near && (near.between || (near.distance < limits.quiet.distance && altitude - near.elevation < limits.quiet.height))
  if (!inhibited && !quiet && flying && !(limits.slow !== null && here.speed < limits.slow)) {
    // Ahead: along the path the turn is taking, as wide as it might stray, for as long as the unit looks.
    const share = limits.near + (1 - limits.near) * Math.min(1, Math.max(0, (distance - 5 * MILE) / (10 * MILE)))
    const long = here.speed * limits.look.caution * share, soon = here.speed * limits.look.warning * share
    const clearance = along(limits.clearance, distance)
    const low = (time: number, delay: number) => (here.climb >= 0 ? altitude + here.climb * time : altitude - Math.min(rate * time, loss(here.climb, delay)))
    const found: Partial<Record<Threat, Alert>> = {}
    const judge = (threat: Threat, place: Place, top: number, ahead: number) => {
      const time = ahead / here.speed
      const warned = ahead <= soon && low(time, limits.delay.warning) - top < clearance
      const cautioned = limits.cautions && ahead <= long && low(time, limits.delay.caution) - top < clearance
      if (!warned && !cautioned) return
      danger.push(place)
      const alert: Alert = { kind: altitude < top ? 'impact' : 'clearance', threat, level: warned ? 'warning' : 'caution', place, height: top }
      const other = found[threat]
      if (!other || rank(alert) < rank(other)) found[threat] = alert
    }
    const curve = Math.abs(here.turn) < 0.2 * D ? 0 : here.turn / here.speed // a turn is followed for a quarter circle at most
    const onto = (ahead: number) => {
      const angle = Math.max(-Math.PI / 2, Math.min(Math.PI / 2, curve * ahead))
      if (!curve || Math.abs(angle) < 1e-6) return { x: ahead, y: 0, angle: 0 }
      const arc = angle / curve, rest = ahead - arc
      return { x: Math.sin(angle) / curve + rest * Math.cos(angle), y: (1 - Math.cos(angle)) / curve + rest * Math.sin(angle), angle }
    }
    const step = 200
    for (let ahead = 0; ahead <= long; ahead += step) {
      const p = onto(ahead), half = limits.width.least + limits.width.spread * ahead
      const across = Math.ceil(half / step)
      for (let k = -across; k <= across; k++) {
        const side = (half * k) / Math.max(across, 1)
        const x = p.x - side * Math.sin(p.angle), y = p.y + side * Math.cos(p.angle)
        const place = destination(here.place, here.track + Math.atan2(y, x), Math.hypot(x, y))
        const ground = relief.at(place)
        if (ground) judge('terrain', { ...place, altitude: ground.height }, ground.height, ahead)
      }
    }
    // an obstacle or a wire is looked for the other way round: how far along the path it lies, and how far off it
    const against = (place: Place): number | null => {
      if (apart(here.place, place) > long + limits.width.least) return null
      const g = geodesic(here.place, place), off = signed(g.bearing - here.track)
      const x = g.distance * Math.cos(off), y = g.distance * Math.sin(off)
      let best = Infinity, where = 0
      for (let ahead = 0; ahead <= long; ahead += step) {
        const p = onto(ahead), miss = Math.hypot(x - p.x, y - p.y)
        if (miss < best) {
          best = miss
          where = ahead
        }
      }
      return best <= limits.width.least + limits.width.spread * where + step / 2 ? where : null
    }
    for (const o of obstacles) {
      const ahead = against(o.place)
      if (ahead !== null) judge('obstacle', o.place, o.place.altitude, ahead)
    }
    for (const line of lines)
      for (let i = 1; i < line.places.length; i++) {
        const a = line.places[i - 1], b = line.places[i], span = geodesic(a, b)
        for (let s = 0; s <= span.distance; s += step) {
          const place = { ...destination(a, span.bearing, s), altitude: a.altitude + ((b.altitude - a.altitude) * s) / span.distance }
          const ahead = against(place)
          if (ahead !== null) judge('wire', place, place.altitude, ahead)
        }
      }
    alerts.push(...Object.values(found))
  }

  // Too fast a descent for the height over the ground.
  if (limits.descent && height !== null && flying && rate > 0) {
    const level = height < along(limits.descent.warning, rate) ? 'warning' : height < along(limits.descent.caution, rate) ? 'caution' : null
    if (level) alerts.push({ kind: 'descent', threat: 'terrain', level, place: null, height })
  }
  // Too low, on the way down to the destination.
  if (limits.premature && !inhibited && destination_ && flying && rate > 0.5 && height !== null && height < 700 * FOOT && !quiet) {
    const to = strip([destination_], here.place)
    if (to && to.distance > 0.5 * MILE && to.distance < 15 * MILE && altitude - to.elevation < along(limits.premature, to.distance)) alerts.push({ kind: 'premature', threat: 'terrain', level: 'caution', place: null, height })
  }
  // Losing height after take-off.
  if (limits.sink && state.departure && height !== null && flying) {
    const from = state.departure, s = limits.sink
    if (apart(from.place, here.place) > s.distance || Math.abs(signed(here.track - from.track)) > s.turn) state.departure = null
    else if (height < s.height && (state.highest - altitude > along(s.loss, height) || rate > along(s.rate, height))) alerts.push({ kind: 'sink', threat: 'terrain', level: 'caution', place: null, height })
  }
  // The heights spoken on the way down.
  const over = distance < limits.datum && near ? altitude - near.elevation : height
  if (over !== null && state.before !== null && flying) for (const call of limits.calls) if (state.before > call && over <= call) alerts.push({ kind: 'call', threat: 'terrain', level: 'advisory', place: null, height: call })
  state.before = over
  alerts.sort((a, b) => rank(a) - rank(b))
  return { alerts, danger }
}
const rank = (a: Alert) => URGENT[a.level] * 10 + ORDER[a.kind]

// ready is whether the ground for as far ahead as the warnings look is surveyed: a unit says it is not available until then.
export function ready(relief: Relief, here: Flight, limits: Limits): boolean {
  const long = here.speed * limits.look.caution
  for (let ahead = 0; ahead <= long; ahead += 1000) if (!relief.at(destination(here.place, here.track, ahead))) return false
  return true
}
