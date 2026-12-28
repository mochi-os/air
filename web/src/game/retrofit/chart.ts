// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The moving map as the G500H TXi, the GTN Xi and the GI 275 all have it: how it is
// set, how its range follows the flight, and its picture with the compass ring round the
// aircraft. Each unit holds a Chart of its own for every map it shows, lays its own keys
// over the picture, and asks the Sight what a finger landed on.
// (190-02327-03 Rev H, 3-5 to 3-30; 190-01717-10 Rev U, 5-6 to 5-25.)

import { destination, geodesic, type Place } from '../earth'
import { type Context, draw, type Item, type Layer, type Make, pick, Picture, project, type Scene, type Show, under, view, type View, zoom } from '../garmin/map'
import { type Band } from '../garmin/terrain'
import { box, D, FOOT, INK, KNOT, line, MILE, put, shape, within, write } from './paint'
import { here, magnetic, reading, type Suite, type World } from './suite'
import { LAND, near, style } from './symbols'
import { near as short, type Units, UNITS } from './units'

// The scales, from the ring to the aircraft. The guides name only some of them; the rest are a guess after Garmin's other maps.
export const RANGES: readonly number[] = [250, 500, 750, 1000, 1500].map((f) => f * FOOT).concat([0.5, 0.75, 1, 1.5, 2.5, 5, 7.5, 10, 15, 25, 40, 50, 75, 100, 150, 250, 400, 500, 750, 1000].map((m) => m * MILE))
export interface Chart {
  up: 'north' | 'track' | 'heading'
  above: number | null // north up beyond this range
  range: number
  automatic: { on: boolean; least: number; most: number }
  held: { key: number | null; aloft: boolean } | null // the pilot has set the range: until the next waypoint or the take-off
  topography: boolean
  terrain: boolean // the ground against the aircraft's own height, in place of the topography
  detail: 0 | 1 | 2 | 3 // full, high, medium, low
  shown: Partial<Record<Layer, boolean>>
  reach: Partial<Record<Layer, number>> // each layer's furthest range
  vector: number // s ahead, 0 for none
  motion: 'none' | 'absolute' | 'relative'
  extended: boolean // the destination runway's centreline, 5 NM out
  ring: boolean
  middle: Place | null // where it has been dragged to
  pointer: Place | null // where it was touched
  chosen: number // which of the things under the pointer
}
export const chart = (range = 10 * MILE): Chart => ({
  up: 'track', above: null, range, automatic: { on: false, least: 1500 * FOOT, most: 100 * MILE }, held: null, topography: true, terrain: false, detail: 0,
  shown: { terrain: true, obstacles: true, lines: true, airways: false, airspaces: true, large: true, medium: true, small: true, heliport: true, vor: true, dme: true, ndb: true, fix: true, runways: true, traffic: true, plan: true, missed: true, vector: true, intercept: true, fuel: false },
  reach: { obstacles: 10 * MILE, lines: 10 * MILE, airways: 50 * MILE, airspaces: 150 * MILE, large: 250 * MILE, medium: 100 * MILE, small: 50 * MILE, heliport: 25 * MILE, vor: 75 * MILE, dme: 75 * MILE, ndb: 25 * MILE, fix: 10 * MILE, runways: 10 * MILE, traffic: 75 * MILE },
  vector: 60, motion: 'absolute', extended: true, ring: true, middle: null, pointer: null, chosen: 0,
})
// What each lower level of detail leaves off (TXi guide, 5-18).
const LEFT: Partial<Record<Layer, number>> = { vor: 2, ndb: 2, dme: 2, lines: 2, obstacles: 2, airspaces: 3, fix: 3, airways: 3, small: 3, heliport: 3 }

export function scale(m: Chart, s: Suite, clicks: number): void { // the pilot's own range, a step at a time
  const at = RANGES.findIndex((r) => r >= m.range * 0.999), next = Math.min(RANGES.length - 1, Math.max(0, (at < 0 ? RANGES.length - 1 : at) + clicks))
  m.range = RANGES[next]
  if (m.automatic.on) m.held = { key: s.navigator.active, aloft: !s.flight.grounded }
}
// follow is automatic zoom: the closest range with the next waypoint on the map. A helicopter low and slow keeps the closest (3-11).
export function follow(m: Chart, s: Suite): void {
  if (!m.automatic.on) return
  if (m.held && (m.held.key !== s.navigator.active || (!m.held.aloft && !s.flight.grounded))) m.held = null
  const f = s.flight, r = reading(s), low = s.profile.rotor && (f.height ?? Infinity) < 400 * FOOT && f.speed < 40 * KNOT
  const wanted = low || f.grounded ? 1500 * FOOT : r ? zoom(RANGES, r.distance, m.automatic.least, m.automatic.most) : null
  if (wanted === null) return
  if (m.held) { if (m.range === wanted) m.held = null } else m.range = wanted
}
export const drag = (m: Chart, sight: Sight | undefined, x: number, y: number): void => { // the finger takes the ground with it
  if (!sight) return
  m.middle = under(sight.view, sight.view.x - x, sight.view.y - y)
}
export function point(m: Chart, sight: Sight | undefined, x: number, y: number): void {
  if (!sight) return
  m.pointer = under(sight.view, x, y)
  m.chosen = 0
  m.middle ??= sight.view.centre
}
export const home = (m: Chart): void => { m.middle = m.pointer = null; m.chosen = 0 }
export const panned = (m: Chart): boolean => m.middle !== null

export interface Sight { view: View; items: Item[] } // what a map last drew and where, by its own corner
export interface Kit { make: Make; pictures: Record<string, Picture>; sights: Record<string, Sight> }
export const kit = (make: Make): Kit => ({ make, pictures: {}, sights: {} })
// found is what lies at the pointer, the thing chosen of it first.
export function found(m: Chart, sight: Sight | undefined): Item[] {
  if (!sight || !m.pointer) return []
  const p = project(sight.view, m.pointer), all = pick(sight.items, p.x, p.y, 16).filter((i) => i.kind !== 'line'), at = all.length ? m.chosen % all.length : 0
  return [...all.slice(at), ...all.slice(0, at)]
}

export interface Look {
  key: string // the unit's own name for this map, which keeps its picture
  x: number
  y: number
  w: number
  h: number
  ring: number // dots from the aircraft to the ring
  middle?: { x: number; y: number } // where the aircraft stands, from the corner; the middle if not given
  size?: number // of its letters
  units?: Units
  arc?: boolean // the ring's forward part only
  plain?: boolean // no ring, tag, north mark or label: the unit draws its own
  bands?: readonly Band[] // the ground's colours, where not the chart's own
}
const LETTERS = ['N', 'E', 'S', 'W']
export function plot(c: Context, k: Kit, s: Suite, w: World, m: Chart, a: Look, now = s.time): Sight {
  const f = s.flight, size = a.size ?? 15, up = m.above !== null && m.range > m.above ? 'north' : m.up, top = up === 'north' ? 0 : up === 'track' && f.speed > 2 ? f.track : f.heading
  const at = m.middle ? { x: a.w / 2, y: a.h / 2 } : (a.middle ?? { x: a.w / 2, y: a.h / 2 }), v = view(m.middle ?? f.place, top, m.range, a.ring, a.w, a.h, at.x, at.y), bands = near(s.profile.rotor)
  const show: Show = {}
  for (const [layer, on] of Object.entries(m.shown) as [Layer, boolean][]) if (on && m.detail < (LEFT[layer] ?? 9)) show[layer] = m.reach[layer] ?? Infinity
  show.vector = m.vector > 0 && f.speed > 30 * KNOT ? Infinity : -1
  if (a.bands || m.terrain || m.topography) show.terrain = Infinity; else delete show.terrain
  const altitude = s.bugs.altitude, meets = altitude !== null && Math.abs(f.climb) > 0.5 && (altitude - s.altitude) / f.climb > 0 ? ((altitude - s.altitude) / f.climb) * f.speed : null
  const left = f.fuel.flow > 0 ? f.fuel.mass / f.fuel.flow : null
  const scene: Scene = {
    here: { place: f.place, track: f.track, heading: f.heading, speed: f.speed, turn: f.turn }, database: w.database, navigator: s.navigator, relief: w.relief,
    bands: { ...bands, ground: a.bands ?? (m.terrain ? bands.ground : []), land: m.topography && !m.terrain && !a.bands ? LAND : [] }, contacts: s.contacts, motion: m.motion, within: m.middle ? undefined : a.ring, danger: s.danger, seconds: m.vector, intercept: meets,
    fuel: left === null ? null : { reserve: Math.max(0, left - s.profile.fuel.reserve) * f.speed, total: left * f.speed }, glide: null, wind: null,
  }
  const look = style(s.profile.rotor, size, size * 1.15), sight: Sight = { view: v, items: [] }
  c.save()
  c.translate(a.x, a.y)
  sight.items = draw(c, v, scene, look, show, (k.pictures[a.key] ??= new Picture(k.make, 2, 12000, 0.5)), now)
  within(c, 0, 0, a.w, a.h, () => {
    if (m.extended) centreline(c, v, s)
    if (!a.plain) dress(c, v, s, m, a, up, size)
    if (m.pointer) pointer(c, v, m.pointer)
  })
  c.restore()
  return (k.sights[a.key] = sight)
}
function centreline(c: Context, v: View, s: Suite): void {
  const plan = s.navigator.plan
  for (const e of plan.destination?.runways.flatMap((r) => r.ends) ?? []) {
    if (plan.approach && plan.approach.runway && plan.approach.runway !== e.name) continue
    const from = project(v, e.place), to = project(v, destination(e.place, e.bearing + Math.PI, 5 * MILE))
    if (Math.hypot(to.x - from.x, to.y - from.y) < 24) continue
    c.setLineDash([10, 6])
    line(c, [[from.x, from.y], [to.x, to.y]], INK.white, 2)
    c.setLineDash([])
  }
}
function pointer(c: Context, v: View, place: Place): void {
  const p = project(v, place), r = 15
  c.beginPath()
  c.arc(p.x, p.y, r, 0, 7)
  c.strokeStyle = '#a9b0b8'
  c.lineWidth = 3
  c.stroke()
  for (const k of [0, 90, 180, 270]) line(c, [[p.x + r * 0.3 * Math.cos(k * D), p.y + r * 0.3 * Math.sin(k * D)], [p.x + r * 1.5 * Math.cos(k * D), p.y + r * 1.5 * Math.sin(k * D)]], INK.white, 2.2)
}
// tag is a range written on the ring.
export function tag(c: Context, metres: number, x: number, y: number, size: number, units: Units = UNITS): void {
  const f = short(metres, units), wide = (f.text.length * 0.6 + 1.4) * size
  box(c, x - wide / 2, y - size * 0.68, wide, size * 1.36, 2, INK.black, INK.white, 1.2)
  put(c, f, x, y, size, INK.white, 'center')
}
function dress(c: Context, v: View, s: Suite, m: Chart, a: Look, up: Chart['up'], size: number): void {
  const units = a.units ?? UNITS
  // true north, by the corner
  c.save()
  c.translate(size * 2, size * 3.2)
  c.rotate(-v.up)
  shape(c, [[0, -size * 1.5], [size * 0.75, size * 0.9], [0, size * 0.4], [-size * 0.75, size * 0.9]], '#dfe3e8', INK.black, 1)
  c.rotate(v.up)
  write(c, 'N', 0, 0, size * 0.85, INK.black, 'center', 700)
  c.restore()
  write(c, up === 'north' ? 'NORTH UP' : up === 'track' ? 'TRK UP' : 'HDG UP', size * 0.5, size * 1, size * 0.85, INK.white)
  if (m.middle) { // half the range, in place of the ring
    const x = v.width - size * 2 - v.ring / 2, y = v.height - size * 1.6
    line(c, [[x, y - 7], [x, y], [x + v.ring / 2, y], [x + v.ring / 2, y - 7]], INK.white, 2.4)
    put(c, short(m.range / 2, units), x + v.ring / 4, y - size * 0.8, size, INK.white, 'center')
    return
  }
  if (!m.ring) return
  const north = v.up - s.variation, from = a.arc ? -60 : 0, to = a.arc ? 60 : 360 // the ring is a compass, by magnetic north
  c.beginPath()
  c.arc(v.x, v.y, v.ring, (from - 90) * D, (to - 90) * D)
  c.strokeStyle = INK.white
  c.lineWidth = 2
  c.stroke()
  for (let k = 0; k < 12; k++) {
    const angle = k * 30 * D - north, off = Math.atan2(Math.sin(angle), Math.cos(angle)) / D
    if (a.arc && Math.abs(off) > 60) continue
    const sin = Math.sin(angle), cos = -Math.cos(angle)
    line(c, [[v.x + v.ring * sin, v.y + v.ring * cos], [v.x + (v.ring - size * 0.6) * sin, v.y + (v.ring - size * 0.6) * cos]], INK.white, 2)
    if (k % 3 === 0) write(c, LETTERS[k / 3], v.x + (v.ring - size * 1.35) * sin, v.y + (v.ring - size * 1.35) * cos, size * 1.1, INK.white, 'center', 600)
  }
  tag(c, m.range, v.x - v.ring * 0.72, v.y - v.ring * 0.72, size * 0.9, units)
}
// told is what the banner under a touched map says of the pointer: how far, which way, how long, and how high the ground is.
export function told(s: Suite, w: World, m: Chart): { distance: number; bearing: number; time: number | null; height: number | null } | null {
  if (!m.pointer) return null
  const g = geodesic(here(s).place, m.pointer)
  return { distance: g.distance, bearing: magnetic(s, g.bearing), time: s.flight.speed > 5 ? g.distance / s.flight.speed : null, height: w.relief?.at(m.pointer)?.height ?? null }
}
