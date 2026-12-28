// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The navigation database a Garmin flight deck reads: airports and heliports,
// beacons, fixes, airways, procedures, airspace, obstacles and power lines
// (claude/plans/air-sr22.md, The common Garmin layer). Records are kept by
// square degree and loaded as an aircraft nears them; an index of every name
// is loaded once, so that a search needs no records. Angles are radians and
// lengths metres; the files hold degrees and metres, and are read by whoever
// supplies the Source.

import { DEGREE, geodesic, type Place } from '../earth'

export type Kind = 'airport' | 'heliport' | 'vor' | 'dme' | 'ndb' | 'fix'
export const KINDS: readonly Kind[] = ['airport', 'heliport', 'vor', 'dme', 'ndb', 'fix']

// Entry is a name in the index: enough to list a search's answers by distance.
export interface Entry {
  kind: Kind
  identifier: string
  name: string
  region: string // the two-letter region that tells one ABC from another
  latitude: number
  longitude: number
}

// Threshold is one end of a runway. Its place's altitude is its elevation.
export interface Threshold {
  name: string
  place: Place
  bearing: number // true, landing on it
  displaced: number // from the pavement's end to the threshold
  crossing: number | null // the height its approach path crosses it at
  slope: number | null // that path's angle
}
export interface Runway {
  length: number
  width: number
  surface: string
  lit: boolean
  ends: [Threshold, Threshold]
}
// Pad is a heliport's, or an airport's helicopter pad. Neither guide lists its fields: these are a guess.
export interface Pad {
  name: string
  place: Place
  length: number
  width: number
  surface: string
  approaches: number[] // true bearings to land along, where published
}
export interface Frequency {
  use: string // CTAF, TOWER, GROUND, ATIS, ...
  value: number // MHz
  name: string
}
export interface Airport {
  kind: 'airport' | 'heliport'
  identifier: string
  region: string
  name: string
  city: string
  place: Place
  variation: number // as published, east positive: its procedures' courses are magnetic by it
  private: boolean
  runways: Runway[]
  pads: Pad[]
  frequencies: Frequency[]
  procedures: Procedure[]
}
export interface Beacon {
  kind: 'vor' | 'dme' | 'ndb'
  identifier: string
  region: string
  name: string
  place: Place
  frequency: number // MHz for a VOR or DME, kHz for an NDB
  variation: number // the one its radials are set to, which may be years old
  ranging: boolean // a DME answers with it
}
export interface Fix {
  kind: 'fix'
  identifier: string
  region: string
  name: string
  place: Place
}
export type Waypoint = Airport | Beacon | Fix

// Path is a leg's kind: how it is flown, then what ends it, as the coded procedures name them.
//   I initial, T track between fixes, D direct, C course, F from a fix on a course, V heading,
//   R arc of constant radius, A arc about a DME, P procedure turn, H hold;
//   F to a fix, A until an altitude, C a distance along, D a DME distance, I to intercept the next leg,
//   R to a radial, M until the pilot ends it.
export const PATHS = ['IF', 'TF', 'RF', 'CF', 'DF', 'FA', 'FC', 'FD', 'FM', 'CA', 'CD', 'CI', 'CR', 'AF', 'VA', 'VD', 'VI', 'VM', 'VR', 'PI', 'HA', 'HF', 'HM'] as const
export type Path = (typeof PATHS)[number]

// Limit is an altitude to cross at: at, at or above, at or below, or between two.
export interface Limit {
  rule: 'at' | 'above' | 'below' | 'between'
  altitude: number
  floor?: number // the lower of two
}
// Part is one leg as published. Courses are true: whoever reads the file turns the charted ones by the procedure's own variation.
export interface Part {
  path: Path
  name: string // what the page calls its end
  place?: Place // the fix it ends at, or starts from where its path begins with F
  overfly?: boolean
  course?: number // the course or heading flown, the inbound course of a hold, or the one out of a procedure turn's fix
  distance?: number // along the leg, a DME distance, or a hold's leg
  time?: number // a hold's leg, s
  turn?: 'left' | 'right'
  centre?: Place // an arc's, or the beacon a radial or DME distance is measured from
  radius?: number
  radial?: number // true, from the centre
  limit?: Limit
  speed?: number // not above, m/s indicated
  slope?: number // the path down to its end
  role?: 'initial' | 'intermediate' | 'final' | 'missed' // which part of an approach its end is: the initial, intermediate or final fix, or the missed approach point
}
export interface Transition {
  name: string
  parts: Part[]
}
export interface Procedure {
  kind: 'departure' | 'arrival' | 'approach'
  name: string
  runway: string // '' where it serves several
  guidance: 'gps' | 'ils' | 'localiser' | 'vor' | 'ndb' | 'visual' | ''
  slope: number | null // the path down its chart prints
  crossing: number | null // the height that path crosses the threshold at
  vertical: boolean // published with minimums for that path; without, a glidepath is only advisory
  minimum: number | null // the lowest altitude without the runway in sight
  transitions: Transition[]
  parts: Part[]
  missed: Part[]
}
export interface Airway {
  name: string
  fixes: { identifier: string; region: string; place: Place; floor: number | null }[] // floor: the least altitude from it to the next
}
// Way is one stretch of an airway, as a map draws it.
export interface Way {
  airway: string
  from: Place
  to: Place
  floor: number | null
}
export interface Airspace {
  identifier: string // one record's own, the same in every square it touches
  name: string
  class: string // B, C, D, restricted, prohibited, warning, ...
  floor: number // above sea level, or above the ground where grounded
  ceiling: number
  grounded: boolean
  ring: Place[] // closed: the last joins the first
}
export interface Obstacle {
  identifier: string
  kind: 'tower' | 'turbine' | 'building' | 'other'
  place: Place // altitude: its top's
  height: number // above the ground
  lit: boolean
}
// Line is a run of power line between supports, each place's altitude the wire's top.
export interface Line {
  identifier: string
  places: Place[]
}
export interface Square {
  airports: Airport[]
  beacons: Beacon[]
  fixes: Fix[]
  airspaces: Airspace[]
  obstacles: Obstacle[]
  lines: Line[]
  ways: Way[]
}
export const empty = (): Square => ({ airports: [], beacons: [], fixes: [], airspaces: [], obstacles: [], lines: [], ways: [] })

// Source is where records come from. A square that holds nothing answers null.
export interface Source {
  effective: string // the data's date
  expires: string
  origin: string
  index: Entry[]
  square(key: string): Promise<Square | null>
  airway(name: string): Promise<Airway | null>
}

const MILE = 1852
export const FAR = 200 * MILE // how far round an aircraft is kept loaded
const MEAN = 6371008.8 // the earth's mean radius
const wrap = (longitude: number) => longitude - 2 * Math.PI * Math.floor((longitude + Math.PI) / (2 * Math.PI))

// key names the square degree a place lies in by its south-west corner, degrees.
export function key(latitude: number, longitude: number): string {
  const row = Math.min(89, Math.floor(latitude / DEGREE + 1e-9))
  const column = Math.floor(wrap(longitude) / DEGREE + 1e-9)
  return `${row},${column >= 180 ? column - 360 : column}`
}

// squares is every square degree a circle on the earth reaches into: all the way round where it takes in a pole.
export function squares(centre: Place, radius: number): string[] {
  const angle = (radius * 1.004) / MEAN // the ellipsoid's own radius runs up to a third of a per cent from the mean
  const south = centre.latitude - angle, north = centre.latitude + angle
  const out: string[] = []
  const first = Math.max(-90, Math.floor(south / DEGREE)), last = Math.min(89, Math.floor(north / DEGREE))
  const round = north >= Math.PI / 2 || south <= -Math.PI / 2
  // the widest reach east or west, which a circle makes a little poleward of its centre
  const half = round ? Math.PI : Math.asin(Math.min(1, Math.sin(Math.min(angle, Math.PI / 2)) / Math.cos(centre.latitude)))
  const west = Math.floor((centre.longitude - half) / DEGREE)
  const count = half >= Math.PI ? 360 : Math.min(360, Math.floor((centre.longitude + half) / DEGREE) - west + 1)
  for (let row = first; row <= last; row++)
    for (let k = 0; k < count; k++) out.push(`${row},${((((west + k + 180) % 360) + 360) % 360) - 180}`)
  return out
}

// apart is the distance between two places on a sphere: for sorting and sifting, within half a per cent of the ellipsoid's.
export function apart(a: { latitude: number; longitude: number }, b: { latitude: number; longitude: number }): number {
  const p = Math.sin((b.latitude - a.latitude) / 2), q = Math.sin((b.longitude - a.longitude) / 2)
  return 2 * MEAN * Math.asin(Math.min(1, Math.sqrt(p * p + Math.cos(a.latitude) * Math.cos(b.latitude) * q * q)))
}

export interface Found<T> {
  record: T
  distance: number
  bearing: number // true, from where it was asked
}

// Database holds a source's index and the squares loaded so far.
export class Database {
  readonly source: Source
  private readonly held = new Map<string, Square | null>()
  private readonly asked = new Map<string, Promise<void>>()
  private readonly names = new Map<string, Entry[]>()
  private readonly sorted: Entry[]

  constructor(source: Source) {
    this.source = source
    this.sorted = [...source.index].sort((a, b) => (a.identifier < b.identifier ? -1 : a.identifier > b.identifier ? 1 : 0))
    for (const entry of this.sorted) {
      const same = this.names.get(entry.identifier)
      if (same) same.push(entry)
      else this.names.set(entry.identifier, [entry])
    }
  }

  // load asks for every square within reach of a place that is not here yet. A square that fails to come is asked for again next time.
  load(place: Place, radius = FAR): Promise<void> {
    return Promise.all(squares(place, radius).map((k) => this.ask(k))).then(() => undefined)
  }
  private ask(k: string): Promise<void> {
    if (this.held.has(k)) return Promise.resolve()
    let coming = this.asked.get(k)
    if (!coming) {
      coming = this.source.square(k).then(
        (square) => {
          this.held.set(k, square)
          this.asked.delete(k)
        },
        () => {
          this.asked.delete(k)
        }
      )
      this.asked.set(k, coming)
    }
    return coming
  }
  // ready reports whether every square within reach is here: a page asks it before it says there is nothing near.
  ready(place: Place, radius: number): boolean {
    return squares(place, radius).every((k) => this.held.has(k))
  }
  // drop forgets the squares out of reach of a place, so that a flight round the world does not keep all of it.
  drop(place: Place, radius = 2 * FAR): void {
    const keep = new Set(squares(place, radius))
    for (const k of this.held.keys()) if (!keep.has(k)) this.held.delete(k)
  }
  // near is the loaded squares a circle reaches.
  *near(place: Place, radius: number): Generator<Square> {
    for (const k of squares(place, radius)) {
      const square = this.held.get(k)
      if (square) yield square
    }
  }

  // named is every entry of exactly one identifier, the nearest first.
  named(identifier: string, from: Place | null = null): Entry[] {
    return this.order(this.names.get(identifier.toUpperCase()) ?? [], from)
  }
  // search is what a page offers as letters are entered: identifiers that begin so, the nearest first.
  search(text: string, from: Place | null = null, kinds: readonly Kind[] = KINDS, most = 100): Entry[] {
    const wanted = text.toUpperCase()
    if (!wanted) return []
    let low = 0, high = this.sorted.length
    while (low < high) {
      const middle = (low + high) >> 1
      if (this.sorted[middle].identifier < wanted) low = middle + 1
      else high = middle
    }
    const out: Entry[] = []
    for (let i = low; i < this.sorted.length && this.sorted[i].identifier.startsWith(wanted); i++)
      if (kinds.includes(this.sorted[i].kind)) out.push(this.sorted[i])
    // the whole word as entered comes before longer ones, however near those are
    const whole = out.filter((e) => e.identifier === wanted), longer = out.filter((e) => e.identifier !== wanted)
    return [...this.order(whole, from), ...this.order(longer, from)].slice(0, most)
  }
  // titled searches the names of facilities and cities in place of identifiers.
  titled(text: string, from: Place | null = null, most = 100): Entry[] {
    const wanted = text.toUpperCase()
    return wanted ? this.order(this.sorted.filter((e) => e.name.toUpperCase().includes(wanted)), from).slice(0, most) : []
  }
  private order(entries: Entry[], from: Place | null): Entry[] {
    if (!from) return entries
    return entries.map((entry) => ({ entry, distance: apart(from, entry) })).sort((a, b) => a.distance - b.distance).map((o) => o.entry)
  }

  // record is an entry's own, loading its square if need be.
  async record(entry: Entry): Promise<Waypoint | null> {
    const k = key(entry.latitude, entry.longitude)
    await this.ask(k)
    return this.waypoint(entry)
  }
  // waypoint is an entry's record if its square is loaded.
  waypoint(entry: Entry): Waypoint | null {
    const square = this.held.get(key(entry.latitude, entry.longitude))
    if (!square) return null
    const same = (w: Waypoint) => w.kind === entry.kind && w.identifier === entry.identifier && w.region === entry.region && apart(w.place, entry) < 100
    return square.airports.find(same) ?? square.beacons.find(same) ?? square.fixes.find(same) ?? null
  }

  // within is every loaded waypoint of these kinds in a circle, the nearest first, by the ellipsoid's own distance.
  within(place: Place, radius: number, kinds: readonly Kind[] = KINDS): Found<Waypoint>[] {
    const out: Found<Waypoint>[] = []
    const look = (list: readonly Waypoint[]) => {
      for (const record of list) {
        if (!kinds.includes(record.kind) || apart(place, record.place) > radius * 1.006) continue
        const { distance, bearing } = geodesic(place, record.place)
        if (distance <= radius) out.push({ record, distance, bearing })
      }
    }
    for (const square of this.near(place, radius)) {
      if (kinds.includes('airport') || kinds.includes('heliport')) look(square.airports)
      if (kinds.includes('vor') || kinds.includes('dme') || kinds.includes('ndb')) look(square.beacons)
      if (kinds.includes('fix')) look(square.fixes)
    }
    return out.sort((a, b) => a.distance - b.distance)
  }
  // nearest is what the nearest pages list: up to so many of a kind within a range, 25 within 200 NM on both units.
  nearest(place: Place, kinds: readonly Kind[], most = 25, radius = FAR, fits: (w: Waypoint) => boolean = () => true): Found<Waypoint>[] {
    return this.within(place, radius, kinds).filter((f) => fits(f.record)).slice(0, most)
  }
  // airspaces is each airspace of the loaded squares in reach, once, though it lies in many.
  airspaces(place: Place, radius: number): Airspace[] {
    const out = new Map<string, Airspace>()
    for (const square of this.near(place, radius)) for (const a of square.airspaces) out.set(a.identifier, a)
    return [...out.values()]
  }
  obstacles(place: Place, radius: number): Obstacle[] {
    const out: Obstacle[] = []
    for (const square of this.near(place, radius)) for (const o of square.obstacles) if (apart(place, o.place) <= radius) out.push(o)
    return out
  }
  lines(place: Place, radius: number): Line[] {
    const out = new Map<string, Line>()
    for (const square of this.near(place, radius)) for (const l of square.lines) out.set(l.identifier, l)
    return [...out.values()]
  }
  // ways is each stretch of airway in reach, once.
  ways(place: Place, radius: number): Way[] {
    const out = new Set<Way>()
    for (const square of this.near(place, radius)) for (const w of square.ways) out.add(w)
    return [...out]
  }
  airway(name: string): Promise<Airway | null> {
    return this.source.airway(name.toUpperCase())
  }
}

// inside reports whether a place lies in a ring of places: by the winding of the ring as seen from the place, each
// side taken as a straight line on the map laid about it, so that a ring across the 180th meridian or round a pole
// is judged as any other.
export function inside(place: { latitude: number; longitude: number }, ring: readonly Place[]): boolean {
  const sin = Math.sin(place.latitude), cos = Math.cos(place.latitude)
  // each corner on a map true in direction about the place, scaled so that a corner far round the earth is still finite
  const flat = ring.map((p) => {
    const d = p.longitude - place.longitude, s = Math.sin(p.latitude), c = Math.cos(p.latitude)
    const x = c * Math.sin(d), y = cos * s - sin * c * Math.cos(d), z = sin * s + cos * c * Math.cos(d)
    const k = Math.hypot(x, y) || 1, angle = Math.atan2(k, z)
    return { x: (x / k) * angle, y: (y / k) * angle }
  })
  let odd = false
  for (let i = 0, j = flat.length - 1; i < flat.length; j = i++) {
    const a = flat[i], b = flat[j]
    if (a.y > 0 !== b.y > 0 && a.x - ((b.x - a.x) * a.y) / (b.y - a.y) > 0) odd = !odd
  }
  return odd
}

// memory is a source of records held whole, sorted into their squares: what a test or a single place's data uses.
export function memory(records: Partial<Square> & { airways?: Airway[] }, stamp = { effective: '', expires: '', origin: '' }): Source {
  const held = new Map<string, Square>()
  const at = (p: { latitude: number; longitude: number }) => {
    const k = key(p.latitude, p.longitude)
    let square = held.get(k)
    if (!square) held.set(k, (square = empty()))
    return square
  }
  const index: Entry[] = []
  const list = (w: Waypoint) => index.push({ kind: w.kind, identifier: w.identifier, name: w.name, region: w.region, latitude: w.place.latitude, longitude: w.place.longitude })
  for (const a of records.airports ?? []) {
    at(a.place).airports.push(a)
    list(a)
  }
  for (const b of records.beacons ?? []) {
    at(b.place).beacons.push(b)
    list(b)
  }
  for (const f of records.fixes ?? []) {
    at(f.place).fixes.push(f)
    list(f)
  }
  for (const o of records.obstacles ?? []) at(o.place).obstacles.push(o)
  const touch = (places: readonly Place[], put: (square: Square) => void) => {
    for (const k of covered(places)) {
      let square = held.get(k)
      if (!square) held.set(k, (square = empty()))
      put(square)
    }
  }
  for (const a of records.airspaces ?? []) touch([...a.ring, a.ring[0]], (s) => s.airspaces.push(a))
  for (const l of records.lines ?? []) touch(l.places, (s) => s.lines.push(l))
  const ways = [...(records.ways ?? [])]
  for (const a of records.airways ?? []) for (let i = 1; i < a.fixes.length; i++) ways.push({ airway: a.name, from: a.fixes[i - 1].place, to: a.fixes[i].place, floor: a.fixes[i - 1].floor })
  for (const w of ways) touch([w.from, w.to], (s) => s.ways.push(w))
  return {
    ...stamp,
    index,
    square: (k) => Promise.resolve(held.get(k) ?? null),
    airway: (name) => Promise.resolve(records.airways?.find((a) => a.name === name) ?? null),
  }
}

// covered is every square a run of places passes over: the box of each stretch between two of them, the short way round.
export function covered(places: readonly Place[]): Set<string> {
  const out = new Set<string>()
  if (places.length === 1) out.add(key(places[0].latitude, places[0].longitude))
  for (let i = 1; i < places.length; i++) {
    const a = places[i - 1], b = places[i]
    const across = wrap(b.longitude - a.longitude)
    const west = Math.floor(Math.min(a.longitude, a.longitude + across) / DEGREE), east = Math.floor(Math.max(a.longitude, a.longitude + across) / DEGREE)
    const south = Math.max(-90, Math.floor(Math.min(a.latitude, b.latitude) / DEGREE)), north = Math.min(89, Math.floor(Math.max(a.latitude, b.latitude) / DEGREE))
    for (let row = south; row <= north; row++) for (let column = west; column <= east; column++) out.add(`${row},${((((column + 180) % 360) + 360) % 360) - 180}`)
  }
  return out
}
