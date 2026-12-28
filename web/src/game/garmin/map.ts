// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The moving map: what a Garmin flight deck draws on a canvas it is handed.
// Colours, widths, lettering and symbols come as a Style, what is shown and
// out to which range as Show; nothing here is one aircraft's. The map is true
// in distance and direction from its centre. What draw answers is everything
// it drew and where, so that a pointer finds what the pilot sees.

import { destination, geodesic, type Place } from '../earth'
import { inside, type Airport, type Database, type Kind, type Waypoint } from './database'
import type { Navigator } from './guidance'
import { at, curve, length, near, signed, turned, type Piece } from './path'
import type { Leg } from './plan'
import { shade, type Band, type Relief } from './terrain'
import type { Contact, Level } from './traffic'

const FULL = 2 * Math.PI

export type Context = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D
export interface Point { x: number; y: number }

// View is where a map stands: the place at its anchor, the true bearing at its top, and its scale.
export interface View {
  centre: Place
  up: number
  range: number // from the anchor to the range ring, m
  ring: number // the same in points
  scale: number // points a metre
  x: number // the anchor
  y: number
  width: number
  height: number
  radius: number // from the anchor to the furthest corner, m
}
export function view(centre: Place, up: number, range: number, ring: number, width: number, height: number, x = width / 2, y = height / 2): View {
  const scale = ring / range
  return { centre, up: turned(up), range, ring, scale, x, y, width, height, radius: Math.hypot(Math.max(x, width - x), Math.max(y, height - y)) / scale }
}
// project is where a place is drawn, and under what place a point lies.
export function project(v: View, place: Place): Point {
  const g = geodesic(v.centre, place), angle = g.bearing - v.up, r = g.distance * v.scale
  return { x: v.x + r * Math.sin(angle), y: v.y - r * Math.cos(angle) }
}
export function under(v: View, x: number, y: number): Place {
  const dx = x - v.x, dy = v.y - y
  return destination(v.centre, v.up + Math.atan2(dx, dy), Math.hypot(dx, dy) / v.scale)
}

// zoom is the smallest range that shows a distance, held between the least and the most: automatic zoom, whose bounds are minutes ahead on ours and ranges on the GTN.
export function zoom(ranges: readonly number[], needed: number, least = 0, most = Infinity): number {
  const allowed = ranges.filter((r) => r <= most)
  const from = allowed.length ? allowed : [ranges[0]]
  return from.find((r) => r >= Math.max(needed, least)) ?? from[from.length - 1]
}

// trail is a piece of a path as runs of points: only what the view reaches, however long the piece, and bent finely enough to look round.
export function trail(v: View, piece: Piece): Point[][] {
  const long = length(piece), spans: [number, number][] = []
  let step = 60 / v.scale
  if (piece.kind === 'line') {
    const n = near(piece, v.centre)
    if (Math.abs(n.across) > v.radius) return []
    const half = Math.sqrt(v.radius * v.radius - n.across * n.across) + step
    spans.push([n.along - half, n.along + half])
  } else {
    const g = geodesic(piece.centre, v.centre), r = piece.radius
    if (Math.abs(g.distance - r) > v.radius) return []
    step = r * Math.min(Math.PI / 12, 2 * Math.acos(Math.max(0, 1 - 0.4 / (r * v.scale))))
    const half = g.distance > v.radius ? Math.asin(v.radius / g.distance) : Math.PI
    const middle = signed((g.bearing - piece.start) * Math.sign(piece.sweep || 1))
    for (const turn of half >= Math.PI ? [] : [-FULL, 0, FULL]) spans.push([(middle - half + turn) * r - step, (middle + half + turn) * r + step])
    if (half >= Math.PI) spans.push([0, long])
  }
  const out: Point[][] = []
  for (const [a, b] of spans) {
    const from = Math.max(0, a), to = Math.min(long, b)
    if (to <= from) continue
    const count = Math.max(1, Math.ceil((to - from) / step))
    out.push(Array.from({ length: count + 1 }, (_, k) => project(v, at(piece, from + ((to - from) * k) / count).place)))
  }
  return out
}

// vector is the path the aircraft is on for so many seconds: round a turn, to a quarter circle, where it looks a minute ahead or less, else straight.
export function vector(here: { place: Place; track: number; speed: number; turn: number }, seconds: number): Place[] {
  if (seconds > 60 || Math.abs(here.turn) < 0.003 || here.speed < 1) return [here.place, destination(here.place, here.track, here.speed * seconds)]
  const sweep = Math.sign(here.turn) * Math.min(Math.PI / 2, Math.abs(here.turn) * seconds)
  const arc = curve({ place: here.place, course: here.track }, sweep, here.speed / Math.abs(here.turn)), long = length(arc)
  return Array.from({ length: 13 }, (_, k) => at(arc, (long * k) / 12).place)
}

// Picture is the ground under a map, coloured cell by cell a few thousand at a time, and drawn turned and shifted to where the map has gone since.
export type Make = (width: number, height: number) => { canvas: CanvasImageSource; context: Context }
interface Sheet {
  view: View
  side: number // cells
  data: ImageData
  corners: { x: number; y: number; z: number }[]
  next: number // the next row
  begun: number
}
const SPAN = 16 // cells between the places worked out in full; those between lie on the chord
export class Picture {
  private readonly make: Make
  private readonly cell: number // points a cell
  private readonly budget: number // cells a call
  private readonly every: number // s from one picture to the next
  private shown: { sheet: Sheet; canvas: CanvasImageSource } | null = null
  private coming: Sheet | null = null
  private surfaces: { side: number; made: ReturnType<Make> }[] = []
  constructor(make: Make, cell = 3, budget = 12000, every = 0.5) {
    this.make = make
    this.cell = cell
    this.budget = budget
    this.every = every
  }

  private begin(v: View, now: number): Sheet | null {
    const side = Math.ceil((2.2 * v.radius * v.scale) / this.cell)
    const spare = this.surfaces.find((s) => s.side === side && s.made.canvas !== this.shown?.canvas)
    const surface = spare ?? { side, made: this.make(side, side) }
    if (!spare) this.surfaces = [...this.surfaces.filter((s) => s.made.canvas === this.shown?.canvas), surface]
    const over = Math.ceil(side / SPAN) + 1, corners = []
    for (let row = 0; row < over; row++)
      for (let column = 0; column < over; column++) {
        const x = (column * SPAN - side / 2) * this.cell, y = (side / 2 - row * SPAN) * this.cell
        const p = destination(v.centre, v.up + Math.atan2(x, y), Math.hypot(x, y) / v.scale), c = Math.cos(p.latitude)
        corners.push({ x: c * Math.cos(p.longitude), y: c * Math.sin(p.longitude), z: Math.sin(p.latitude) })
      }
    return { view: v, side, data: surface.made.context.createImageData(side, side), corners, next: 0, begun: now }
  }
  // work colours the next rows. colour answers a cell's, or null for none.
  private work(sheet: Sheet, colour: (place: { latitude: number; longitude: number }) => string | null): boolean {
    const { side, corners, data } = sheet, over = Math.ceil(side / SPAN) + 1
    const last = Math.min(side, sheet.next + Math.max(1, Math.floor(this.budget / side)))
    for (; sheet.next < last; sheet.next++) {
      const row = sheet.next + 0.5, r = Math.floor(row / SPAN), v = row / SPAN - r
      for (let column = 0; column < side; column++) {
        const c = Math.floor((column + 0.5) / SPAN), u = (column + 0.5) / SPAN - c
        const a = corners[r * over + c], b = corners[r * over + c + 1], d = corners[(r + 1) * over + c], e = corners[(r + 1) * over + c + 1]
        const mix = (p: number, q: number, s: number, t: number) => (p * (1 - u) + q * u) * (1 - v) + (s * (1 - u) + t * u) * v
        const x = mix(a.x, b.x, d.x, e.x), y = mix(a.y, b.y, d.y, e.y), z = mix(a.z, b.z, d.z, e.z)
        const found = colour({ latitude: Math.atan2(z, Math.hypot(x, y)), longitude: Math.atan2(y, x) })
        if (!found) continue
        const ink = this.ink(found), i = 4 * (sheet.next * side + column)
        data.data[i] = ink >> 16
        data.data[i + 1] = (ink >> 8) & 255
        data.data[i + 2] = ink & 255
        data.data[i + 3] = 255
      }
    }
    return sheet.next >= side
  }
  private readonly inks = new Map<string, number>()
  private ink(colour: string): number {
    let ink = this.inks.get(colour)
    if (ink === undefined) this.inks.set(colour, (ink = parseInt(colour.slice(1), 16)))
    return ink
  }

  draw(c: Context, v: View, colour: (place: { latitude: number; longitude: number }) => string | null, now: number): void {
    // one begun at another scale is of no use once the range has changed
    if (this.coming && Math.abs(Math.log(this.coming.view.scale / v.scale)) > 0.01) this.coming = null
    const stale = !this.shown || now - this.shown.sheet.begun >= this.every || this.shown.sheet.view.scale !== v.scale
    if (!this.coming && stale) this.coming = this.begin(v, now)
    if (this.coming && this.work(this.coming, colour)) {
      const surface = this.surfaces.find((s) => s.side === this.coming!.side && s.made.canvas !== this.shown?.canvas)!
      surface.made.context.putImageData(this.coming.data, 0, 0)
      this.shown = { sheet: this.coming, canvas: surface.made.canvas }
      this.coming = null
    }
    if (!this.shown) return
    const old = this.shown.sheet.view, g = geodesic(v.centre, old.centre), middle = project(v, old.centre)
    const size = this.shown.sheet.side * this.cell * (v.scale / old.scale)
    c.save()
    c.translate(middle.x, middle.y)
    // the same direction, as each centre's own north has it
    c.rotate(g.distance < 1 ? old.up - v.up : g.bearing - v.up - (g.arrival - old.up))
    c.imageSmoothingEnabled = false
    c.drawImage(this.shown.canvas, -size / 2, -size / 2, size, size)
    c.restore()
  }
}

export interface Stroke {
  colour: string
  width: number
  dash?: number[]
  edge?: string // a darker line under it, a point wider each side
}
export type Mark = 'large' | 'medium' | 'small' | 'heliport' | 'vor' | 'dme' | 'ndb' | 'fix' | 'point' | 'obstacle' | 'mast' | 'aircraft' | Level
export type Symbols = Record<Mark, (c: Context, size: number, how: { colour: string; lit: boolean; pointed: boolean; beyond: number | null }) => void> // beyond: the way the thing itself lies, from a symbol held at the edge, as the symbol stands
export interface Style {
  font: string
  size: number // of its letters, points
  mark: number // of its symbols
  background: string
  outline: string // round letters, over any ground
  label: string
  marks: Partial<Record<Mark, string>> // colours
  symbols: Symbols
  legs: { active: Stroke; other: Stroke; heading: number[] } // heading: the dashes of a leg flown by heading
  airspaces: Record<string, Stroke> // by class, '' for any other
  airway: Stroke
  runway: string
  water: string
  unknown: string | null // ground not surveyed yet
  danger: { warning: string; caution: string }
  vector: Stroke
  motion: string | null // a contact's line, or its own colour
  grid: Stroke
  sight: Stroke
  intercept: Stroke
  fuel: { reserve: Stroke; total: Stroke; low: Stroke }
  glide: Stroke
  ring: Stroke
  wind: Stroke
  grades: { large: number; medium: number } // the runway lengths that divide airports, m
  tall: number // above the ground, an obstacle drawn as a mast
}
export type Layer = 'terrain' | 'obstacles' | 'lines' | 'airways' | 'airspaces' | 'large' | 'medium' | 'small' | 'heliport' | 'vor' | 'dme' | 'ndb' | 'fix' | 'runways' | 'traffic' | 'plan' | 'missed' | 'vector' | 'grid' | 'sight' | 'intercept' | 'fuel' | 'glide' | 'wind' | 'ring'
// Show is each layer's furthest range, m: one left out is not drawn.
export type Show = Partial<Record<Layer, number>>
export interface Scene {
  here: { place: Place; track: number; heading: number; speed: number; turn: number }
  database: Database | null
  navigator: Navigator | null
  relief: Relief | null
  bands: { ground: readonly Band[]; obstacles: readonly Band[]; lines: readonly Band[]; land?: readonly Band[] } // land: by height above the sea, under the rest
  contacts: readonly Contact[]
  motion: 'none' | 'absolute' | 'relative' // what a contact's line shows
  within?: number // points from the aircraft: no contact is shown further out, and one to be warned of is held there
  sight?: number // rad either side of the nose that the pilot's own display takes in
  danger: { places: readonly Place[]; level: 'warning' | 'caution' } | null
  seconds: number // the track vector's
  intercept: number | null // m ahead, where the selected altitude is met
  fuel: { reserve: number; total: number } | null // m left until the reserve, and in all
  glide: readonly Place[] | null
  wind: { from: number; speed: number } | null
}
// Item is one thing drawn: a symbol's single point, or a line's.
export interface Item {
  kind: Kind | 'leg' | 'obstacle' | 'line' | 'airway' | 'airspace' | 'traffic'
  name: string
  record: unknown
  points: Point[]
}

export function grade(airport: Airport, grades: Style['grades']): 'large' | 'medium' | 'small' | 'heliport' {
  if (airport.kind === 'heliport') return 'heliport'
  const longest = Math.max(0, ...airport.runways.map((r) => r.length))
  return longest >= grades.large ? 'large' : longest >= grades.medium || airport.frequencies.some((f) => f.use === 'TOWER') ? 'medium' : 'small'
}
// tag is a contact's height against this aircraft in hundreds of feet, as every traffic display writes it.
export const tag = (height: number): string => {
  const hundreds = Math.round(height / 30.48)
  return `${hundreds < 0 ? '-' : '+'}${String(Math.abs(hundreds)).padStart(2, '0')}`
}

const POLE = 0.001
const STEPS = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800] // minutes between the lines of latitude and of longitude
const stroke = (c: Context, points: readonly Point[], s: Stroke, closed = false): void => {
  if (points.length < 2) return
  c.beginPath()
  points.forEach((p, i) => (i ? c.lineTo(p.x, p.y) : c.moveTo(p.x, p.y)))
  if (closed) c.closePath()
  c.setLineDash(s.dash ?? [])
  if (s.edge) {
    c.strokeStyle = s.edge
    c.lineWidth = s.width + 2
    c.stroke()
  }
  c.strokeStyle = s.colour
  c.lineWidth = s.width
  c.stroke()
  c.setLineDash([])
}

// Lettering keeps names from lying over one another: the first asked for stands, and one that would cover it is left out.
class Lettering {
  private readonly boxes: { left: number; right: number; top: number; bottom: number }[] = []
  private readonly c: Context
  private readonly style: Style
  constructor(c: Context, style: Style) {
    this.c = c
    this.style = style
  }
  put(text: string, x: number, y: number, colour = this.style.label, always = false): boolean {
    if (!text) return false
    const c = this.c, size = this.style.size
    c.font = `${size}px ${this.style.font}`
    const box = { left: x, right: x + c.measureText(text).width, top: y - size / 2, bottom: y + size / 2 }
    if (!always && this.boxes.some((b) => box.left < b.right && box.right > b.left && box.top < b.bottom && box.bottom > b.top)) return false
    this.boxes.push(box)
    c.textAlign = 'left'
    c.textBaseline = 'middle'
    c.lineJoin = 'round'
    c.strokeStyle = this.style.outline
    c.lineWidth = 3
    c.strokeText(text, x, y)
    c.fillStyle = colour
    c.fillText(text, x, y)
    return true
  }
}

export function draw(c: Context, v: View, scene: Scene, style: Style, show: Show, picture: Picture | null = null, now = 0): Item[] {
  const items: Item[] = []
  const shown = (layer: Layer) => v.range <= (show[layer] ?? -1)
  const visible = (p: Point, margin = 0) => p.x > -margin && p.y > -margin && p.x < v.width + margin && p.y < v.height + margin
  const { here, database, navigator } = scene
  const altitude = here.place.altitude
  const words = new Lettering(c, style)
  const mark = (kind: Mark, p: Point, how: { colour?: string; lit?: boolean; turn?: number; beyond?: number } = {}) => {
    c.save()
    c.translate(p.x, p.y)
    if (how.turn !== undefined) c.rotate(how.turn)
    const colour = how.colour ?? style.marks[kind] ?? style.label
    c.strokeStyle = c.fillStyle = colour
    c.lineWidth = 1.5
    style.symbols[kind](c, style.mark, { colour, lit: how.lit ?? false, pointed: how.turn !== undefined, beyond: how.beyond === undefined ? null : how.beyond - (how.turn ?? 0) })
    c.restore()
  }

  // meridians are the lines of latitude and longitude, at the closest round step that leaves room between them
  const meridians = () => {
    const far = v.radius / 6371008.8, { latitude, longitude } = v.centre, round = Math.max(0.02, Math.cos(latitude))
    const step = (STEPS.find((m) => ((m * Math.PI) / 10800) * 6371008.8 * v.scale > 110) ?? 1800) * (Math.PI / 10800), half = Math.min(Math.PI, far / round)
    const run = (n: number, along: boolean) => {
      const points = Array.from({ length: 25 }, (_, k) => (k / 12 - 1) * (along ? half : far)).map((d) => project(v, along ? { latitude: n * step, longitude: longitude + d, altitude: 0 } : { latitude: Math.max(-1.55, Math.min(1.55, latitude + d)), longitude: n * step, altitude: 0 }))
      if (!points.some((p) => visible(p)) && !crosses(points, v)) return
      stroke(c, points, style.grid)
      // its name a third of the way across the map
      const at = points.reduce((best, p) => (apart(p, along) < apart(best, along) ? p : best)), turned = Math.atan2(Math.sin(n * step), Math.cos(n * step)), minutes = Math.round((Math.abs(along ? n * step : turned) * 10800) / Math.PI)
      if (visible(at)) names.push({ text: `${along ? (n < 0 ? 'S' : 'N') : turned < 0 ? 'W' : 'E'}${String(Math.floor(minutes / 60)).padStart(along ? 2 : 3, '0')}°${String(minutes % 60).padStart(2, '0')}.00'`, x: at.x, y: at.y })
    }
    const apart = (p: Point, along: boolean) => Math.abs(along ? p.x - v.width * 0.7 : p.y - v.height * 0.25)
    for (let n = Math.ceil(Math.max(-1.5, latitude - far) / step); n * step <= Math.min(1.5, latitude + far); n++) run(n, true)
    for (let n = Math.ceil((longitude - half) / step); n * step <= longitude + half; n++) run(n, false)
  }
  const names: { text: string; x: number; y: number }[] = []

  c.save()
  c.beginPath()
  c.rect(0, 0, v.width, v.height)
  c.clip()
  c.fillStyle = style.background
  c.fillRect(0, 0, v.width, v.height)

  const relief = scene.relief
  if (shown('terrain') && relief && picture)
    picture.draw(c, v, (place) => {
      const ground = relief.drawn(place, 1 / v.scale)
      return ground ? (shade(scene.bands.ground, ground.height, altitude) ?? (ground.water ? style.water : shade(scene.bands.land ?? [], ground.height, 0))) : style.unknown
    }, now)

  if (shown('grid')) meridians()
  if (database && shown('airspaces'))
    for (const a of database.airspaces(v.centre, v.radius)) {
      const points = a.ring.map((p) => project(v, p))
      if (!points.some((p) => visible(p)) && !crosses(points, v) && !inside(v.centre, a.ring)) continue
      stroke(c, points, style.airspaces[a.class] ?? style.airspaces[''], true)
      items.push({ kind: 'airspace', name: a.name, record: a, points: [...points, points[0]] })
    }
  if (database && shown('airways')) {
    const named = new Set<string>()
    for (const w of database.ways(v.centre, v.radius)) {
      const a = project(v, w.from), b = project(v, w.to)
      if (!visible(a) && !visible(b) && !crosses([a, b], v)) continue
      stroke(c, [a, b], style.airway)
      items.push({ kind: 'airway', name: w.airway, record: w, points: [a, b] })
      const middle = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
      if (!named.has(w.airway) && visible(middle) && Math.hypot(b.x - a.x, b.y - a.y) > 6 * style.size && words.put(w.airway, middle.x, middle.y, style.airway.colour)) named.add(w.airway)
    }
  }
  if (database && shown('lines'))
    for (const l of database.lines(v.centre, v.radius)) {
      const points = l.places.map((p) => project(v, p)), top = Math.max(...l.places.map((p) => p.altitude))
      stroke(c, points, { colour: shade(scene.bands.lines, top, altitude) ?? style.label, width: 1.5 })
      items.push({ kind: 'line', name: '', record: l, points })
    }
  if (database && shown('obstacles'))
    for (const o of database.obstacles(v.centre, v.radius)) {
      const p = project(v, o.place), colour = shade(scene.bands.obstacles, o.place.altitude, altitude)
      if (!colour || !visible(p, style.mark)) continue
      mark(o.height >= style.tall ? 'mast' : 'obstacle', p, { colour, lit: o.lit })
      items.push({ kind: 'obstacle', name: '', record: o, points: [p] })
    }

  const round = (distance: number, s: Stroke) => {
    const r = distance * v.scale
    if (r > 4 && r < 20000) stroke(c, Array.from({ length: 121 }, (_, k) => ({ x: v0.x + r * Math.sin((k * FULL) / 120), y: v0.y - r * Math.cos((k * FULL) / 120) })), s)
  }
  const v0 = project(v, here.place)
  if (scene.fuel && shown('fuel')) {
    if (scene.fuel.reserve > 0) {
      round(scene.fuel.reserve, style.fuel.reserve)
      round(scene.fuel.total, style.fuel.total)
    } else round(scene.fuel.total, style.fuel.low)
  }
  if (scene.glide && shown('glide')) stroke(c, scene.glide.map((p) => project(v, p)), style.glide, true)

  // The plan: every leg but the active one first, so that nothing covers that.
  const ends: { leg: Leg; active: boolean }[] = []
  if (navigator && shown('plan')) {
    const legs = navigator.stretches.filter((s) => s.leg.segment !== 'missed' || navigator.missed || shown('missed'))
    const active = legs.find((s) => s.leg.key === navigator.active)
    for (const s of [...legs.filter((l) => l !== active), ...(active ? [active] : [])]) {
      const how = s === active ? style.legs.active : style.legs.other
      for (const piece of [...s.pieces, ...s.round])
        for (const points of trail(v, piece)) {
          stroke(c, points, s.heading ? { ...how, dash: style.legs.heading } : how)
          items.push({ kind: 'leg', name: s.leg.name, record: s.leg, points })
        }
    }
    for (const s of legs) if (s.leg.place) ends.push({ leg: s.leg, active: s === active })
  }

  // Waypoints: the plan's own first, whatever the range, then the rest by their importance.
  const taken: Point[] = []
  const put = (kind: Mark, name: string, place: Place, record: unknown, colour?: string, always = false) => {
    const p = project(v, place)
    if (!visible(p, style.mark)) return
    if (taken.some((t) => Math.hypot(t.x - p.x, t.y - p.y) < 1)) return
    taken.push(p)
    mark(kind, p, { colour })
    words.put(name, p.x + style.mark * 0.8, p.y - style.mark * 0.6, colour ?? style.label, always)
    items.push({ kind: kind === 'large' || kind === 'medium' || kind === 'small' ? 'airport' : (kind as Kind), name, record, points: [p] })
  }
  for (const e of ends.sort((a, b) => Number(b.active) - Number(a.active))) {
    const kind: Mark = e.leg.kind === 'airport' ? 'medium' : e.leg.kind === 'runway' ? 'point' : e.leg.kind
    put(kind, e.leg.name, e.leg.place!, e.leg, e.active ? style.legs.active.colour : undefined, e.active)
  }
  if (database) {
    const wanted = (['airport', 'heliport', 'vor', 'dme', 'ndb', 'fix'] as const).filter((k) => (k === 'airport' ? shown('large') || shown('medium') || shown('small') : shown(k)))
    const order: Mark[] = ['large', 'medium', 'vor', 'small', 'ndb', 'dme', 'heliport', 'fix']
    const found = wanted.length ? database.within(v.centre, v.radius, wanted).map((f) => ({ record: f.record, mark: sort(f.record, style.grades) })) : []
    found.sort((a, b) => order.indexOf(a.mark) - order.indexOf(b.mark))
    for (const f of found) {
      if (!shown(f.mark as Layer)) continue
      const field = f.record.kind === 'airport' && shown('runways') ? (f.record as Airport) : null
      const strips = (field?.runways ?? []).filter((r) => r.length * v.scale > 2 * style.mark)
      for (const r of strips) stroke(c, r.ends.map((e) => project(v, e.place)), { colour: style.runway, width: Math.max(2, r.width * v.scale) })
      if (strips.length) {
        const p = project(v, f.record.place)
        if (visible(p)) words.put(f.record.identifier, p.x + style.mark, p.y - style.mark)
        items.push({ kind: 'airport', name: f.record.identifier, record: f.record, points: [p] })
      } else put(f.mark, f.record.identifier, f.record.place, f.record)
    }
  }

  if (scene.danger) {
    c.fillStyle = style.danger[scene.danger.level]
    for (const place of scene.danger.places) {
      const p = project(v, place), r = Math.max(2, 140 * v.scale)
      if (!visible(p, r)) continue
      c.beginPath()
      c.arc(p.x, p.y, r, 0, FULL)
      c.fill()
    }
  }

  if (shown('sight') && scene.sight) for (const side of [-1, 1]) {
    const a = here.heading - v.up + side * scene.sight, long = Math.max(v.ring * 1.15, 40)
    stroke(c, [v0, { x: v0.x + long * Math.sin(a), y: v0.y - long * Math.cos(a) }], style.sight)
  }
  if (shown('vector') && here.speed > 5) stroke(c, vector(here, scene.seconds).map((p) => project(v, p)), style.vector)
  if (shown('intercept') && scene.intercept !== null && scene.intercept > 0) {
    const r = scene.intercept * v.scale, middle = here.track - v.up
    if (r > 4 && r < 20000) stroke(c, Array.from({ length: 21 }, (_, k) => middle + ((k - 10) * Math.PI) / 120).map((a) => ({ x: v0.x + r * Math.sin(a), y: v0.y - r * Math.cos(a) })), style.intercept)
  }

  if (shown('traffic'))
    for (const t of [...scene.contacts].reverse()) {
      let p = project(v, t.place), beyond: number | undefined
      const out = Math.hypot(p.x - v0.x, p.y - v0.y), round = scene.within ?? Infinity
      if (!visible(p) || out > round) {
        // one to be warned of is held at the edge, half of it showing
        if (t.level !== 'advisory') continue
        beyond = Math.atan2(p.x - v0.x, v0.y - p.y)
        p = out > round ? { x: v0.x + ((p.x - v0.x) * round) / out, y: v0.y + ((p.y - v0.y) * round) / out } : edge(v, p)
      }
      const colour = style.marks[t.level] ?? style.label
      if (t.track !== null && scene.motion !== 'none') {
        const of = scene.motion === 'absolute' ? { x: 0, y: 0 } : { x: here.speed * Math.sin(here.track), y: here.speed * Math.cos(here.track) }
        const x = t.speed * Math.sin(t.track) - of.x, y = t.speed * Math.cos(t.track) - of.y
        stroke(c, [p, project(v, destination(t.place, Math.atan2(x, y), Math.hypot(x, y) * scene.seconds))], { colour: style.motion ?? colour, width: 1.5 })
      }
      mark(t.level, p, { colour, turn: t.track === null ? undefined : t.track - v.up, beyond })
      if (t.height !== null) words.put(tag(t.height), p.x - style.mark, p.y + (t.height >= 0 ? -1.4 : 1.4) * style.mark, colour, true)
      if (t.trend) words.put(t.trend > 0 ? '↑' : '↓', p.x + style.mark * 0.85, p.y, colour, true)
      items.push({ kind: 'traffic', name: t.identifier, record: t, points: [p] })
    }

  for (const n of names) words.put(n.text, n.x - 30, n.y, style.grid.colour)
  if (shown('ring')) {
    round(v.range, style.ring)
    for (let k = 0; k < 12; k++) {
      const a = (k * Math.PI) / 6 - v.up, sin = Math.sin(a), cos = Math.cos(a), long = k % 3 ? 5 : 9
      stroke(c, [{ x: v0.x + v.ring * sin, y: v0.y - v.ring * cos }, { x: v0.x + (v.ring - long) * sin, y: v0.y - (v.ring - long) * cos }], style.ring)
    }
  }
  if (shown('wind') && scene.wind && scene.wind.speed >= 0.5) {
    // it points the way the wind blows
    const a = scene.wind.from + Math.PI - v.up, x = v.width - 28, y = 28, sin = Math.sin(a), cos = Math.cos(a)
    const tip = { x: x + 14 * sin, y: y - 14 * cos }
    stroke(c, [{ x: x - 14 * sin, y: y + 14 * cos }, tip], style.wind)
    stroke(c, [{ x: tip.x - 6 * Math.sin(a + 0.5), y: tip.y + 6 * Math.cos(a + 0.5) }, tip, { x: tip.x - 6 * Math.sin(a - 0.5), y: tip.y + 6 * Math.cos(a - 0.5) }], style.wind)
  }
  mark('aircraft', v0, { turn: here.heading - v.up })
  c.restore()
  return items
}

const sort = (w: Waypoint, grades: Style['grades']): Mark => (w.kind === 'airport' || w.kind === 'heliport' ? grade(w, grades) : w.kind)

// edge is where a line from the anchor to a point beyond the map leaves it.
function edge(v: View, p: Point): Point {
  const dx = p.x - v.x, dy = p.y - v.y
  const across = dx > POLE ? (v.width - v.x) / dx : dx < -POLE ? -v.x / dx : Infinity
  const down = dy > POLE ? (v.height - v.y) / dy : dy < -POLE ? -v.y / dy : Infinity
  const t = Math.min(across, down, 1)
  return { x: v.x + dx * t, y: v.y + dy * t }
}
// crosses reports whether a run of points passes over the map though none of them may lie on it.
function crosses(points: readonly Point[], v: View): boolean {
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1], b = points[i]
    let from = 0, to = 1
    for (const [p, d, most] of [[a.x, b.x - a.x, v.width], [a.y, b.y - a.y, v.height]]) {
      if (Math.abs(d) < POLE) {
        if (p < 0 || p > most) to = -1
        continue
      }
      const s = -p / d, t = (most - p) / d
      from = Math.max(from, Math.min(s, t))
      to = Math.min(to, Math.max(s, t))
    }
    if (to >= from) return true
  }
  return false
}

// pick is what lies under a pointer, the nearest first; a symbol comes before a line it stands on.
export function pick(items: readonly Item[], x: number, y: number, reach = 12): Item[] {
  const off = (item: Item) => {
    if (item.points.length === 1) return Math.hypot(item.points[0].x - x, item.points[0].y - y)
    let least = Infinity
    for (let i = 1; i < item.points.length; i++) {
      const a = item.points[i - 1], b = item.points[i], dx = b.x - a.x, dy = b.y - a.y
      const t = Math.max(0, Math.min(1, ((x - a.x) * dx + (y - a.y) * dy) / (dx * dx + dy * dy || 1)))
      least = Math.min(least, Math.hypot(a.x + dx * t - x, a.y + dy * t - y))
    }
    return least
  }
  return items
    .map((item) => ({ item, off: off(item), line: item.points.length > 1 }))
    .filter((o) => o.off <= reach)
    .sort((a, b) => Number(a.line) - Number(b.line) || a.off - b.off)
    .map((o) => o.item)
}

// measure is the pointer's own line: from one place to another, and the ground under it.
export function measure(from: Place, to: Place, relief: Relief | null): { distance: number; bearing: number; height: number | null } {
  const g = geodesic(from, to)
  return { distance: g.distance, bearing: g.bearing, height: relief?.at(to)?.height ?? null }
}
