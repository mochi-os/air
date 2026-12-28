// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Perspective Touch+'s map display: the engine strip, the data bar and one
// or two panes, each showing the feature chosen for it on a controller, with
// the page Safe Return puts up in their place. Places are the display's own
// dots, 1280 by 800. The look is the pilot's guide's (190-02955-03 Rev A,
// sections 5 and 6 and its captures). A pane remembers nothing itself: what it
// is set to is in the Unit, and what costs time to draw is kept in a Kit.

import { destination, geodesic, type Place } from '../earth'
import type { Airspace, Obstacle } from '../garmin/database'
import * as guide from '../garmin/guidance'
import { type Context, draw as plot, type Item, type Layer, type Make, Picture, project, type Scene, type Show, type Style, type Symbols, type View, view } from '../garmin/map'
import type { Leg, Plan } from '../garmin/plan'
import type { Contact } from '../garmin/traffic'
import { type Band, shade } from '../garmin/terrain'
import * as engine from './engine'
import { box, clamp, clock, D, decimals, fall, far, FOOT, GALLON, INK, KNOT, line, MILE, MINUTE, POUND, shape, bearing as three, width, within, write } from './paint'
import * as rescues from './rescue'
import { type Chart, descending, final, finished, here, lists, magnetic, nearest, PAIRS, type Pane, ROLE, type Unit, type World } from './unit'

export const WIDE = 1280, HIGH = 800
const LEFT = 281, TOP = 32 // where the panes begin
const HEAD = 14 // a pane's title bar

export interface Area { x: number; y: number; w: number; h: number }
export interface Sight { view: View; items: Item[]; area: Area } // what a pane last drew, for the pointer to pick from
export interface Kit { make: Make; pictures: Record<string, Picture>; sights: Record<string, Sight> }
export const kit = (make: Make): Kit => ({ make, pictures: {}, sights: {} })
const picture = (k: Kit, key: string): Picture => (k.pictures[key] ??= new Picture(k.make, 2, 12000, 1))

// ---- colours and symbols ----

const COLOUR = { ground: '#23282a', sea: '#223a9b', red: '#9c2b22', yellow: '#c19f33', green: '#3f9b3c', towered: '#4b83d3', open: '#b14fb5', edge: '#8fd3d3', name: '#49b0ff' }
const LAND: readonly Band[] = [[10000, '#d8d2cb'], [8000, '#b98a62'], [6000, '#b4652c'], [4500, '#c07a34'], [3000, '#c79a45'], [2000, '#b8a34a'], [1000, '#98984a'], [500, '#7d8c43'], [-1500, '#5f7a3c']].map(([feet, colour]) => ({ above: Number(feet) * FOOT, colour: String(colour) }))
const LOW: readonly Band[] = [{ above: -100 * FOOT, colour: COLOUR.red }, { above: -1000 * FOOT, colour: COLOUR.yellow }, { above: -2000 * FOOT, colour: COLOUR.green }]
const TAXI: readonly Band[] = [{ above: 400 * FOOT, colour: COLOUR.red }]
const POINTS: readonly Band[] = [{ above: -100 * FOOT, colour: INK.red }, { above: -1000 * FOOT, colour: INK.yellow }, { above: -Infinity, colour: INK.white }]
const WIRES: readonly Band[] = [{ above: 0, colour: INK.red }, { above: -250 * FOOT, colour: INK.yellow }, { above: -Infinity, colour: INK.white }]

const field = (filled: boolean) => (c: Context, s: number, how: { colour: string }) => {
  const r = s * 0.42
  for (const [x, y] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) line(c, [[x * r * 0.8, y * r * 0.8], [x * r * 1.5, y * r * 1.5]], how.colour, r * 0.5)
  c.beginPath(); c.arc(0, 0, r, 0, 7)
  if (filled) { c.fillStyle = how.colour; c.fill() } else { c.lineWidth = 1.4; c.stroke() }
  if (filled) line(c, [[-r * 0.45, r * 0.55], [r * 0.45, -r * 0.55]], INK.white, 1.3)
}
const tower = (tall: boolean) => (c: Context, s: number, how: { colour: string; lit: boolean }) => {
  const h = tall ? s * 1.1 : s * 0.75, w = s * 0.32
  line(c, [[-w, 0], [0, -h], [w, 0]], how.colour, 1.5)
  c.beginPath(); c.arc(0, -1.2, 1.2, 0, 7); c.fill()
  if (how.lit) for (const a of [-60, -20, 20, 60]) line(c, [[4 * Math.sin(a * D), -h - 4 * Math.cos(a * D)], [7 * Math.sin(a * D), -h - 7 * Math.cos(a * D)]], how.colour, 1)
}
// an arrowhead where a contact's track is known, a diamond where it is not
const contact = (fill: boolean) => (c: Context, s: number, how: { colour: string; pointed: boolean }) => {
  const r = s * 0.5
  shape(c, how.pointed ? [[0, -r * 1.2], [r * 0.85, r], [0, r * 0.45], [-r * 0.85, r]] : [[0, -r], [r, 0], [0, r], [-r, 0]], fill ? how.colour : COLOUR.ground, how.colour, 1.4)
}
const SYMBOLS: Symbols = {
  large: field(true), medium: field(true), small: field(true),
  heliport: (c, s, how) => { c.beginPath(); c.arc(0, 0, s * 0.45, 0, 7); c.stroke(); write(c, 'H', 0, 0, s * 0.62, how.colour, 'center', 700) },
  vor: (c, s, how) => {
    const r = s * 0.5
    shape(c, [0, 1, 2, 3, 4, 5].map((k) => [r * Math.cos(k * 60 * D), r * Math.sin(k * 60 * D)] as const), null, how.colour, 1.5)
    c.beginPath(); c.arc(0, 0, 1.6, 0, 7); c.fill()
  },
  dme: (c, s, how) => { c.strokeRect(-s * 0.4, -s * 0.4, s * 0.8, s * 0.8); c.beginPath(); c.arc(0, 0, 1.6, 0, 7); c.fillStyle = how.colour; c.fill() },
  ndb: (c, s) => { for (const [r, n] of [[0.2, 6], [0.4, 11], [0.58, 16]]) for (let k = 0; k < n; k++) { c.beginPath(); c.arc(s * r * Math.cos((k * 2 * Math.PI) / n), s * r * Math.sin((k * 2 * Math.PI) / n), 0.9, 0, 7); c.fill() } },
  fix: (c, s, how) => shape(c, [[0, -s * 0.38], [s * 0.36, s * 0.26], [-s * 0.36, s * 0.26]], how.colour),
  point: (c, s, how) => shape(c, [[-s * 0.3, -s * 0.3], [s * 0.3, -s * 0.3], [s * 0.3, s * 0.3], [-s * 0.3, s * 0.3]], how.colour),
  obstacle: tower(false), mast: tower(true),
  aircraft: (c) => {
    shape(c, [[0, -13], [2.2, -9], [2.4, -4], [15, -2.6], [15, 0.6], [2.2, 1.6], [1.3, 8], [5.4, 9.4], [5.4, 11.4], [0, 11.2], [-5.4, 11.4], [-5.4, 9.4], [-1.3, 8], [-2.2, 1.6], [-15, 0.6], [-15, -2.6], [-2.4, -4], [-2.2, -9]], INK.white, INK.black, 1)
  },
  advisory: (c, s, how) => {
    c.beginPath(); c.arc(0, 0, s * 0.72, 0, 7); c.fillStyle = how.colour; c.fill()
    const arrow = (ink: string) => { if (how.pointed) shape(c, [[0, -s * 0.42], [s * 0.34, s * 0.34], [0, s * 0.16], [-s * 0.34, s * 0.34]], null, ink, 1.4) }
    arrow(INK.black)
    if (how.beyond === null) return
    // off the scale: the half that lies outward is dark
    const at = how.beyond - Math.PI / 2
    c.beginPath(); c.arc(0, 0, s * 0.74, at - Math.PI / 2, at + Math.PI / 2); c.closePath()
    c.fillStyle = INK.black; c.fill(); c.clip()
    arrow(how.colour)
  },
  near: contact(true), other: contact(false),
}
const STYLE: Style = {
  font: '"Noto Sans", "Open Sans", "Segoe UI", Roboto, Helvetica, Arial, sans-serif', size: 13, mark: 14, background: COLOUR.ground, outline: '#101415', label: INK.white,
  marks: { large: COLOUR.towered, medium: COLOUR.towered, small: COLOUR.open, heliport: COLOUR.open, vor: INK.cyan, dme: INK.cyan, ndb: COLOUR.open, fix: INK.cyan, point: INK.cyan, aircraft: INK.white, advisory: INK.yellow, near: INK.white, other: INK.white },
  symbols: SYMBOLS,
  legs: { active: { colour: INK.magenta, width: 4 }, other: { colour: INK.white, width: 2.6, edge: '#101415' }, heading: [9, 6] },
  airspaces: { B: { colour: COLOUR.towered, width: 2 }, C: { colour: COLOUR.open, width: 2 }, D: { colour: COLOUR.towered, width: 2, dash: [5, 4] }, restricted: { colour: '#3f62ad', width: 3, dash: [2, 3] }, prohibited: { colour: '#3f62ad', width: 3, dash: [2, 3] }, military: { colour: '#7d2f86', width: 3, dash: [2, 3] }, '': { colour: '#7d2f86', width: 1.5 } },
  airway: { colour: '#8d9294', width: 1.2 }, runway: INK.white, water: COLOUR.sea, unknown: null,
  danger: { warning: 'rgba(238,49,36,0.9)', caution: 'rgba(255,222,23,0.9)' },
  motion: '#a6c94a', grid: { colour: '#3b84d8', width: 1, dash: [1.5, 3.5] }, sight: { colour: '#e6c9dd', width: 1.4, dash: [4, 3] },
  vector: { colour: INK.cyan, width: 3 }, intercept: { colour: INK.cyan, width: 3 },
  fuel: { reserve: { colour: INK.green, width: 1.8, dash: [5, 5] }, total: { colour: INK.green, width: 1.8 }, low: { colour: INK.amber, width: 1.8 } },
  glide: { colour: INK.cyan, width: 2 }, ring: { colour: INK.white, width: 1.4 }, wind: { colour: INK.white, width: 2 },
  grades: { large: 8100 * FOOT, medium: 5000 * FOOT }, tall: 1000 * FOOT,
}

// ---- small pieces ----

const SIGHT = 35 * D // what the flight display takes in either side of the nose, read off figure 5-31
const plate = (c: Context, words: string, x: number, y: number, size: number, colour: string, align: 'left' | 'center' | 'right' = 'left', fill = '#0d1112', edge: string | null = null): number => {
  const w = width(c, words, size) + 8, left = align === 'left' ? x : align === 'right' ? x - w : x - w / 2
  box(c, left, y - size * 0.72, w, size * 1.44, 2, fill, edge, 1)
  write(c, words, left + 4, y, size, colour)
  return w
}
const span = (metres: number): string => (metres < 0.4 * MILE ? `${Math.round(metres / FOOT)}FT` : `${Number(decimals(metres / MILE, 2))}NM`)
const feet = (metres: number): string => String(Math.round(metres / FOOT))
export function degrees(angle: number, kind: 'latitude' | 'longitude'): string {
  const a = Math.abs(angle / D), whole = Math.floor(a + 1e-9), minutes = (a - whole) * 60
  const side = kind === 'latitude' ? (angle < 0 ? 'S' : 'N') : angle < 0 ? 'W' : 'E'
  return `${side}${String(whole).padStart(kind === 'latitude' ? 2 : 3, '0')}°${decimals(minutes, 2).padStart(5, '0')}'`
}
function frame(c: Context, a: Area, title: string, chosen: boolean, colour: string = COLOUR.edge): void {
  c.fillStyle = COLOUR.ground
  c.fillRect(a.x, a.y, a.w, a.h)
  c.fillStyle = chosen ? colour : '#4a5a60'
  c.fillRect(a.x, a.y, a.w, HEAD)
  plate(c, title, a.x + a.w / 2, a.y + HEAD / 2, 11, INK.white, 'center', '#15191a')
}
const bound = (c: Context, a: Area, chosen: boolean, colour: string = COLOUR.edge): void => {
  c.strokeStyle = chosen ? colour : '#4a5a60'
  c.lineWidth = 2
  c.strokeRect(a.x + 1, a.y + 1, a.w - 2, a.h - 2)
}

// ---- the data bar ----

const mass = (u: Unit) => u.flight.supplies.fuel[0] + u.flight.supplies.fuel[1]
const gallons = (u: Unit, kilograms: number): string => decimals(Math.max(0, kilograms) / u.profile.density / GALLON, 1)
export const FIELDS: Record<string, string> = {
  BRG: 'Bearing', CCG: 'Current Climb Gradient', DEST: 'Destination Airport', DIS: 'Distance', DNALT: 'Density Altitude', DTG: 'Distance to Go', DTK: 'Desired Track', END: 'Endurance', ENR: 'ETE to Destination', EOD: 'Endurance Over Destination',
  ESA: 'Enroute Safe Altitude', ETA: 'Estimated Time of Arrival', ETE: 'Estimated Time Enroute', FLT: 'Flight Timer', FOB: 'Fuel on Board', FOD: 'Fuel Over Destination', GAGL: 'GPS AGL Altitude', GS: 'Groundspeed', ISA: 'International Standard Atmosphere',
  LDG: 'ETA at Final Destination', LFE: 'Landing Field Elevation', MSA: 'Minimum Safe Altitude', TAS: 'True Airspeed', TKE: 'Track Angle Error', TOD: 'Time of Top of Descent', TRK: 'Track', VSR: 'Vertical Speed Required', XTK: 'Cross-track Error',
}
const time = (seconds: number | null): string => (seconds === null || !Number.isFinite(seconds) ? '__:__' : seconds >= 3600 ? `${Math.floor(seconds / 3600)}+${String(Math.floor(seconds / 60) % 60).padStart(2, '0')}` : clock(seconds, false))
export const hour = (u: Unit, at: number): string => {
  const s = u.settings, t = at + (s.clock === 'zulu' ? 0 : s.offset * 3600), h = Math.floor(t / 3600) % 24, m = String(Math.floor(t / 60) % 60).padStart(2, '0')
  return s.clock === 'twelve' ? `${h % 12 || 12}:${m}${h < 12 ? 'AM' : 'PM'}` : `${String(h).padStart(2, '0')}:${m}${s.clock === 'zulu' ? 'UTC' : 'LCL'}`
}
export function ahead(u: Unit): { distance: number; time: number | null } | null { // to the destination
  const n = u.navigator, gone = n.legs.findIndex((l) => l.segment === 'missed'), i = (gone < 0 ? n.legs.length : gone) - 1
  if (i < 0) return null
  const distance = guide.remaining(n, here(u), i)
  return distance === null ? null : { distance, time: u.flight.speed > 10 ? distance / u.flight.speed : null }
}
// safe is the lowest height a thousand feet over everything known within a distance, by whole hundreds.
export function safe(u: Unit, w: World, reach: number): number | null {
  let top: number | null = null
  for (let r = 0; r <= 6; r++) for (let k = 0; k < (r ? 12 : 1); k++) {
    const p = destination(u.flight.place, (k * Math.PI) / 6, (reach * r) / 6), g = w.relief?.drawn(p, reach / 40)
    if (g) top = Math.max(top ?? -Infinity, g.height)
  }
  for (const o of w.database?.obstacles(u.flight.place, reach) ?? []) top = Math.max(top ?? -Infinity, o.place.altitude)
  return top === null ? null : Math.ceil((top / FOOT + 1000) / 100) * 100 * FOOT
}
export function datum(u: Unit, w: World, name: string): string {
  const f = u.flight, r = guide.read(u.navigator, here(u)), end = ahead(u), v = descending(u), fuel = mass(u), burn = f.engine.flow
  const direction = (a: number | null | undefined) => (a === null || a === undefined ? '___°' : `${three(magnetic(u, a))}°`)
  const standard = 15 - 0.0019812 * (f.pressure / FOOT), after = end?.time != null && burn > 0 ? fuel - burn * end.time : null
  switch (name) {
    case 'BRG': return direction(r?.bearing)
    case 'CCG': return f.speed > 10 ? `${Math.round((f.climb / FOOT / f.speed) * MILE)}FT/NM` : '____'
    case 'DEST': return u.navigator.plan.destination?.identifier ?? '____'
    case 'DIS': return r ? `${far(r.distance)}NM` : '____NM'
    case 'DNALT': return `${feet(f.pressure + 118.8 * FOOT * (f.outside - standard))}FT`
    case 'DTG': return end ? `${far(end.distance)}NM` : '____NM'
    case 'DTK': return direction(r?.course)
    case 'END': return time(burn > 0 ? fuel / burn : null)
    case 'ENR': return time(end?.time ?? null)
    case 'EOD': return time(after !== null && burn > 0 ? after / burn : null)
    case 'ESA': case 'MSA': { const s = safe(u, w, 10 * MILE); return s === null ? '____FT' : `${feet(s)}FT` }
    case 'ETA': return r?.time != null ? hour(u, f.time + r.time) : '__:__'
    case 'ETE': return time(r?.time ?? null)
    case 'FLT': return clock(f.flown)
    case 'FOB': return `${gallons(u, fuel)}GAL`
    case 'FOD': return after === null ? '____GAL' : `${gallons(u, after)}GAL`
    case 'GAGL': { const g = w.relief?.at(f.place); return g ? `${feet(f.place.altitude - g.height)}FT` : '____FT' }
    case 'GS': return `${Math.round(f.speed / KNOT)}KT`
    case 'ISA': return `${f.outside >= standard ? '+' : '-'}${Math.round(Math.abs(f.outside - standard))}°C`
    case 'LDG': return end?.time != null ? hour(u, f.time + end.time) : '__:__'
    case 'LFE': { const e = u.navigator.plan.destination?.place.altitude; return e === undefined ? '____FT' : `${feet(e)}FT` }
    case 'TAS': return `${Math.round(f.true / KNOT)}KT`
    case 'TKE': return r ? `${Math.round(Math.atan2(Math.sin(f.track - r.course), Math.cos(f.track - r.course)) / D)}°` : '___°'
    case 'TOD': return time(v && v.descent > 0 ? v.time : null)
    case 'TRK': return f.speed > 2 ? direction(f.track) : '___°'
    case 'VSR': return v ? `${Math.round(v.required / MINUTE)}FPM` : '____FPM'
    case 'XTK': return r ? `${far(Math.abs(r.across))}NM` : '____NM'
  }
  return ''
}
function bar(c: Context, u: Unit, w: World): void {
  c.fillStyle = INK.black
  c.fillRect(LEFT, 0, WIDE - LEFT, TOP)
  const each = (WIDE - LEFT) / 8
  u.settings.fields.slice(0, 8).forEach((name, i) => {
    const x = LEFT + i * each + (i > 3 ? 8 : 0), ink = i < 4 ? INK.magenta : INK.white
    write(c, name, x + 8, TOP / 2 + 1, 14, INK.white)
    const at = x + 14 + width(c, name, 14)
    unitised(c, datum(u, w, name), at, TOP / 2, 19, ink)
  })
  line(c, [[LEFT + 4 * each + 2, 5], [LEFT + 4 * each + 2, TOP - 5]], '#6b7478', 1)
}
// unitised writes a value with the letters after its figures small.
function unitised(c: Context, words: string, x: number, y: number, size: number, colour: string, align: 'left' | 'right' | 'center' = 'left'): number {
  const m = /^([^A-Z]*)([A-Z/°]*)$/.exec(words), [head, tail] = m && m[1] ? [m[1], m[2]] : [words, '']
  const a = width(c, head, size), b = tail ? width(c, tail, size * 0.66) : 0, from = align === 'left' ? x : align === 'right' ? x - a - b : x - (a + b) / 2
  write(c, head, from, y, size, colour)
  if (tail) write(c, tail, from + a + 1, y + size * 0.1, size * 0.66, colour)
  return a + b
}

// ---- a map ----

// steps is how much each click of the detail slider leaves off (table 5-4): from this step on, a layer is not drawn.
const STEPS: Partial<Record<Layer, number>> = { lines: 2, obstacles: 2, fix: 2, vor: 2, dme: 2, ndb: 2, airspaces: 2, large: 3, medium: 3, small: 3, heliport: 3, runways: 3 }
const wanted = (chart: Chart): Show => {
  const show: Show = {}
  for (const [layer, on] of Object.entries(chart.shown) as [Layer, boolean][]) if (on && chart.detail < (STEPS[layer] ?? 9)) show[layer] = chart.reach[layer] ?? Infinity
  delete show.ring
  delete show.wind
  return { ...show, terrain: Infinity }
}
// glide is how far the aircraft would reach unpowered each way round, down to a thousand feet over the ground it comes to: wind carries it, and ground cuts it short.
export function glide(u: Unit, w: World): Place[] | null {
  const f = u.flight, floor = 1000 * FOOT, speed = (u.profile.speeds.find((s) => s.name === 'Vglide')?.speed ?? 92) * KNOT / Math.sqrt(Math.max(0.3, (1 - 2.25577e-5 * f.pressure) ** 4.2559)), out: Place[] = []
  const ground = (p: Place) => w.relief?.at(p, 1)?.height ?? w.relief?.at(p, 2)?.height ?? 0
  if (f.place.altitude - ground(f.place) < floor) return null
  const blown = { x: -f.wind.speed * Math.sin(f.wind.from), y: -f.wind.speed * Math.cos(f.wind.from) }
  for (let k = 0; k < 48; k++) {
    const a = (k * Math.PI) / 24, turning = Math.abs(Math.atan2(Math.sin(a - f.heading), Math.cos(a - f.heading))) / (15 * D) // s to come round to it
    const x = speed * Math.sin(a) + blown.x, y = speed * Math.cos(a) + blown.y, over = Math.max(1, Math.hypot(x, y)), sink = speed / u.profile.glide, way = Math.atan2(x, y)
    let far_ = 0
    for (let s = 1; s <= 40; s++) {
      const distance = s * 0.75 * MILE, left = f.place.altitude - (turning + distance / over) * sink
      if (left - ground(destination(f.place, way, distance)) < floor) break
      far_ = distance
    }
    out.push(destination(f.place, way, Math.max(far_, 200)))
  }
  return out
}
function scene(u: Unit, w: World, chart: Chart, how: { relative?: boolean; plain?: boolean } = {}): Scene {
  const f = u.flight, altitude = f.place.altitude, burn = f.engine.flow, fuel = mass(u)
  const level = u.chosen.altitude, rise = level === null ? 0 : level - u.altitude
  const terrain = how.relative ? 'relative' : how.plain ? 'off' : chart.terrain
  return {
    here: { place: { ...f.place, altitude }, track: f.track, heading: f.heading, speed: f.speed, turn: f.turn }, database: w.database, navigator: u.navigator, relief: w.relief,
    bands: { ground: terrain === 'relative' || terrain === 'both' ? (f.grounded ? TAXI : terrain === 'both' ? LOW.slice(0, 2) : LOW) : [], land: terrain === 'absolute' || terrain === 'both' ? LAND : [], obstacles: POINTS, lines: WIRES },
    contacts: u.contacts, motion: u.settings.motion, sight: SIGHT, danger: u.danger, seconds: chart.vector,
    intercept: Math.abs(rise) > 60 && rise * f.climb > 0 && Math.abs(f.climb) > 0.8 ? (rise / f.climb) * f.speed : null,
    fuel: burn > 0 ? { reserve: Math.max(0, (fuel / burn - 2700) * f.speed), total: (fuel / burn) * f.speed } : null,
    glide: chart.shown.glide ? glide(u, w) : null, wind: null,
  }
}
const facing = (chart: Chart): 'north' | 'track' | 'heading' => (chart.above !== null && chart.range > chart.above ? 'north' : chart.up)
const turnedTo = (u: Unit, up: 'north' | 'track' | 'heading') => (up === 'north' ? 0 : up === 'track' && u.flight.speed > 2 ? u.flight.track : u.flight.heading)
// lens is a pane's view: north up the aircraft stands in the middle of a full ring, else two thirds of the way down under an arc.
function lens(u: Unit, p: Pane, w: number, h: number): View {
  const up = facing(p.chart), middle = up === 'north' || !!p.middle
  const ring = middle ? Math.min(w * 0.3, h * 0.245) : Math.min(w * 0.34, h * 0.34)
  return view(p.middle ?? u.flight.place, turnedTo(u, up), p.chart.range, ring, w, h, w / 2, middle ? h / 2 : h * 0.68)
}
function ring(c: Context, u: Unit, v: View, up: 'north' | 'track' | 'heading', automatic: boolean): void {
  const full = up === 'north', at = (a: number, r: number) => [v.x + r * Math.sin(a), v.y - r * Math.cos(a)] as const
  c.strokeStyle = INK.white
  c.lineWidth = 1.5
  c.beginPath()
  if (full) c.arc(v.x, v.y, v.ring, 0, 7)
  else c.arc(v.x, v.y, v.ring, -Math.PI / 2 - 60 * D, -Math.PI / 2 + 60 * D)
  c.stroke()
  if (full) for (let k = 0; k < 4; k++) line(c, [at(k * 90 * D, v.ring), at(k * 90 * D, v.ring - 7)], INK.white, 1.5)
  else {
    for (const s of [-1, 1]) line(c, [at(s * 60 * D, v.ring), at(s * 60 * D, v.ring - 11)], INK.white, 1.5)
    for (let k = 0; k < 12; k++) {
      const a = Math.atan2(Math.sin(k * 30 * D - v.up + u.variation), Math.cos(k * 30 * D - v.up + u.variation))
      if (Math.abs(a) > 58 * D) continue
      line(c, [at(a, v.ring), at(a, v.ring + 5)], INK.white, 1.5)
      const [x, y] = at(a, v.ring - 11)
      write(c, three(k * 30 * D), x, y, 10, INK.white, 'center')
    }
    shape(c, [at(0, v.ring - 1), [v.x - 7, v.y - v.ring - 11], [v.x + 7, v.y - v.ring - 11]], up === 'heading' ? INK.white : null, INK.white, 1.2)
  }
  const [x, y] = at(-45 * D, v.ring)
  if (automatic) plate(c, 'AUTO', x, y - 17, 11, INK.cyan, 'center', '#0d1112', '#9fb4b6')
  plate(c, span(v.range), x, y, 13, INK.cyan, 'center', '#0d1112', '#9fb4b6')
}
function compass(c: Context, x: number, y: number, up: number, words: string): void {
  plate(c, words, x, y, 11, INK.cyan)
  c.save()
  c.translate(x + 18, y + 27)
  c.rotate(-up)
  shape(c, [[0, -15], [11, 13], [0, 8], [-11, 13]], '#c9d6d8', '#5d6b6e', 1)
  write(c, 'N', 0, 3, 11, '#1a2022', 'center', 700)
  c.restore()
}
const UPS = { north: 'NORTH UP', track: 'TRK UP', heading: 'HDG UP' } as const
function legend(c: Context, x: number, y: number, grounded: boolean): void { // its foot's right corner
  const rows = grounded ? [['400', COLOUR.red, INK.white], ['', '#0d1112', INK.white]] : [['', COLOUR.red, INK.white], ['-100', COLOUR.yellow, INK.black], ['-1000', COLOUR.green, INK.black], ['-2000', '#0d1112', INK.white]]
  box(c, x - 46, y - rows.length * 13 - 15, 46, rows.length * 13 + 15, 2, '#0d1112', '#7b8a8d')
  write(c, 'Terrain', x - 23, y - rows.length * 13 - 7, 10, INK.white, 'center')
  rows.forEach(([words, fill, ink], i) => { c.fillStyle = fill; c.fillRect(x - 45, y - (rows.length - i) * 13, 44, 13); write(c, words, x - 4, y - (rows.length - i) * 13 + 6, 10, ink, 'right') })
}
const PLATE = { warning: [INK.white, INK.red], caution: [INK.black, INK.yellow], advisory: [INK.black, INK.white] } as const
const cry = (u: Unit, c: Context, x: number, y: number): void => { const s = u.cry.find((t) => t.words !== 'TRAFFIC' && t.words !== 'XPDR STBY'); if (s) plate(c, s.words, x, y, 14, PLATE[s.level][0], 'left', PLATE[s.level][1]) }

// labels are the floors and ceilings of the airspaces, in hundreds of feet, on their north sides.
function labels(c: Context, sight: Sight): void {
  const taken: [number, number][] = []
  for (const i of sight.items) {
    if (i.kind !== 'airspace') continue
    const a = i.record as Airspace
    if (!['B', 'C', 'D'].includes(a.class)) continue
    const p = i.points.reduce((m, q) => (q.y < m.y ? q : m)), y = Math.max(p.y, 26)
    if (p.x < 20 || p.x > sight.view.width - 20 || y > sight.view.height - 20 || taken.some(([m, n]) => Math.abs(m - p.x) < 30 && Math.abs(n - y) < 30)) continue
    taken.push([p.x, y])
    const top = String(Math.round(a.ceiling / FOOT / 100)), foot = a.class === 'D' ? null : a.floor <= 0 || (a.grounded && a.floor < 1) ? 'SFC' : String(Math.round(a.floor / FOOT / 100))
    box(c, p.x - 14, y - (foot ? 14 : 8), 28, foot ? 28 : 16, 2, 'rgba(30,58,110,0.85)')
    write(c, top, p.x, y - (foot ? 7 : 0), 12, INK.white, 'center', 600)
    if (foot) { line(c, [[p.x - 11, y], [p.x + 11, y]], INK.white, 1); write(c, foot, p.x, y + 7, 12, INK.white, 'center', 600) }
  }
}
const chevrons = (c: Context, from: readonly [number, number], to: readonly [number, number]): void => {
  const n = Math.hypot(to[0] - from[0], to[1] - from[1]), a = Math.atan2(to[0] - from[0], from[1] - to[1]), s = Math.sin(a), k = Math.cos(a)
  for (let d = 18; d < n - 8; d += 9) line(c, [[from[0] + d * s - 5 * s - 5 * k, from[1] - d * k + 5 * k - 5 * s], [from[0] + d * s, from[1] - d * k], [from[0] + d * s - 5 * s + 5 * k, from[1] - d * k + 5 * k + 5 * s]], INK.cyan, 1.8)
}
// chart draws a map into an area whose corner is the origin, and answers what it drew.
function chart(c: Context, u: Unit, w: World, k: Kit, key: string, p: Pane, area: Area, how: { relative?: boolean; plain?: boolean; show?: Show; near?: Place | null } = {}): Sight {
  const v = lens(u, p, area.w, area.h), show = how.show ?? wanted(p.chart)
  c.save()
  c.translate(area.x, area.y)
  const items = plot(c, v, scene(u, w, p.chart, how), STYLE, show, picture(k, key), u.time), sight = { view: v, items, area }
  k.sights[key] = sight
  within(c, 0, 0, area.w, area.h, () => {
    if (show.airspaces) labels(c, sight)
    if (how.near) { const a = project(v, u.flight.place), b = project(v, how.near); chevrons(c, [a.x, a.y], [b.x, b.y]) }
  })
  c.restore()
  return sight
}
function pointer(c: Context, u: Unit, w: World, p: Pane, sight: Sight): void {
  if (!p.pointer) return
  const { area, view: v } = sight, q = project(v, p.pointer), from = p.marked ?? u.flight.place, g = geodesic(from, p.pointer), ground = w.relief?.at(p.pointer)
  if (p.marked) { const a = project(v, p.marked); c.save(); c.setLineDash([4, 4]); line(c, [[area.x + a.x, area.y + a.y], [area.x + q.x, area.y + q.y]], INK.white, 1.4); c.restore() }
  line(c, [[area.x + v.x - 4, area.y + v.y], [area.x + v.x + 4, area.y + v.y]], INK.white, 1)
  line(c, [[area.x + v.x, area.y + v.y - 4], [area.x + v.x, area.y + v.y + 4]], INK.white, 1)
  c.save(); c.translate(area.x + q.x, area.y + q.y); shape(c, [[0, 0], [15, 6], [9.5, 8.5], [14, 14.5], [11, 16.5], [7, 10.5], [3.5, 14]], INK.white, INK.black, 1); c.restore()
  box(c, area.x + 72, area.y + 1, 262, 32, 0, 'rgba(13,17,18,0.88)', '#7b8a8d')
  write(c, `DIS ${far(g.distance)}NM  BRG ${three(magnetic(u, g.bearing))}°`, area.x + 78, area.y + 10, 13, INK.white)
  write(c, `ELEV ${ground ? feet(ground.height) : '____'}FT`, area.x + 78, area.y + 24, 13, INK.white)
  write(c, degrees(p.pointer.latitude, 'latitude'), area.x + 329, area.y + 10, 13, INK.white, 'right')
  write(c, degrees(p.pointer.longitude, 'longitude'), area.x + 329, area.y + 24, 13, INK.white, 'right')
}

const beyond = (v: View, at: Place): boolean => { const q = project(v, at); return q.x < 0 || q.y < 0 || q.x > v.width || q.y > v.height }
function map(c: Context, u: Unit, w: World, k: Kit, key: string, p: Pane, a: Area): void {
  const inset = p.chart.inset === 'off' ? 0 : p.chart.inset === 'progress' ? 74 : Math.round(a.h * (a.w > 700 ? 0.36 : 0.3)), area = { x: a.x, y: a.y, w: a.w, h: a.h - inset }
  const near = p.chart.shown.glide && u.pointers.includes('glide') ? (nearest(u, w, 1)[0]?.airport.place ?? null) : null
  const sight = chart(c, u, w, k, key, p, area, { near }), up = facing(p.chart)
  c.save()
  c.translate(area.x, area.y)
  ring(c, u, sight.view, up, p.chart.automatic)
  c.restore()
  compass(c, area.x + 4, area.y + 10, sight.view.up, UPS[up])
  if (p.chart.shown.wind && u.flight.speed > 10 && u.flight.wind.speed >= KNOT) {
    const words = `${Math.round(u.flight.wind.speed / KNOT)}KT`, x = area.x + area.w - 6, wide = plate(c, `     ${words}`, x, area.y + 14, 14, INK.white, 'right')
    const angle = u.flight.wind.from + Math.PI - sight.view.up, s = Math.sin(angle), t = Math.cos(angle), m = x - wide + 13, n = area.y + 14
    line(c, [[m - 7 * s, n + 7 * t], [m + 7 * s, n - 7 * t]], INK.white, 1.6)
    shape(c, [[m + 8 * s, n - 8 * t], [m + 2 * s - 4 * t, n - 2 * t - 4 * s], [m + 2 * s + 4 * t, n - 2 * t + 4 * s]], INK.white)
  }
  if (p.chart.terrain === 'relative' || p.chart.terrain === 'both') legend(c, area.x + area.w - 5, area.y + area.h - 5, u.flight.grounded)
  if (p.chart.detail) for (let i = 0; i < 4; i++) box(c, area.x + area.w - (p.chart.terrain === 'relative' || p.chart.terrain === 'both' ? 82 : 32), area.y + area.h - 27 + i * 5.6, 24 - i * 5, 4, 0, i < 4 - p.chart.detail ? INK.cyan : '#4d5759')
  cry(u, c, area.x + 6, area.y + area.h - 14)
  if (p.chart.shown.traffic && u.contacts.some((t) => t.level === 'advisory' && beyond(sight.view, t.place))) plate(c, 'TA OFF SCALE', area.x + 6, area.y + area.h - 34, 14, INK.black, 'left', INK.yellow)
  pointer(c, u, w, p, sight)
  if (!inset) return
  const foot = { x: a.x, y: a.y + a.h - inset, w: a.w, h: inset }
  c.fillStyle = '#1b2022'
  c.fillRect(foot.x, foot.y, foot.w, foot.h)
  line(c, [[foot.x, foot.y], [foot.x + foot.w, foot.y]], COLOUR.edge, 1.5)
  if (p.chart.inset === 'profile') { const left = a.w > 700 ? 230 : 146; vertical(c, u, { ...foot, w: left }); side(c, u, w, p, { ...foot, x: foot.x + left, w: foot.w - left }) }
  else if (p.chart.inset === 'plan') { const left = a.w > 700 ? 230 : 0; if (left) vertical(c, u, { ...foot, w: left }); legs(c, u, { ...foot, x: foot.x + left, w: foot.w - left }, null) }
  else progress(c, u, foot)
}
function vertical(c: Context, u: Unit, a: Area): void { // the path down
  const v = descending(u), small = a.w < 200, size = small ? 12 : 14, right = a.x + a.w - 10, step = Math.min(19, (a.h - 60) / 5)
  box(c, a.x + 4, a.y + 6, a.w - 8, a.h - 11, 5, null, '#7b8a8d')
  write(c, small ? 'VNAV Profile' : 'Current VNAV Profile', a.x + 12, a.y + 17, size, INK.white)
  write(c, v ? `${v.target.leg.name}${v.target.leg.role ? ` ${ROLE[v.target.leg.role]}` : ''}` : '______', a.x + 12, a.y + 37, size, INK.white)
  unitised(c, v ? `${feet(v.target.altitude)}FT` : '_____FT', right, a.y + 37, size + 1, v ? INK.cyan : INK.white, 'right')
  const down = v?.descent === 0
  const rows = [[down ? 'BOD' : 'TOD', v ? time(down ? (u.flight.speed > 10 ? v.target.distance / u.flight.speed : null) : v.time) : '__:__'], ['FPA', v ? `${decimals(-v.target.angle / D, 2)}°` : '____°'], ['VS TGT', v ? `${Math.round(v.path / MINUTE)}FPM` : '____FPM'], ['VS REQ', v && v.required < 0 ? `${Math.round(v.required / MINUTE)}FPM` : '____FPM'], ['V DEV', v && down ? `${feet(v.deviation)}FT` : '____FT']]
  rows.forEach(([name, value], i) => { const y = a.y + a.h - 14 - (4 - i) * step; write(c, name, a.x + 12, y, size - 1, INK.white); unitised(c, value, right, y, size, INK.white, 'right') })
}
// path is where a distance ahead lies: along the plan, or straight on.
function course(u: Unit, how: Chart['along']): { at: (distance: number) => Place | null; length: number; plan: boolean } {
  const n = u.navigator, f = u.flight, straight = { at: (d: number) => destination(f.place, f.speed > 2 ? f.track : f.heading, d), length: Infinity, plan: false }
  if (how === 'track') return straight
  const r = guide.read(n, here(u)), i = n.legs.findIndex((l) => l.key === n.active)
  const nothing = { at: () => null, length: 0, plan: true }
  if (!r || i < 0 || Math.abs(r.across) > 4 * MILE) return how === 'plan' ? nothing : straight
  const points: { place: Place; distance: number }[] = [{ place: f.place, distance: 0 }]
  for (const t of guide.trip(n, here(u))) if (t.leg.place && t.leg.segment !== 'missed') points.push({ place: t.leg.place, distance: t.distance })
  const last = points[points.length - 1]
  return {
    plan: true, length: last.distance,
    at: (d) => {
      const j = points.findIndex((q) => q.distance >= d)
      if (j < 0) return null
      if (j === 0) return f.place
      const a = points[j - 1], b = points[j], g = geodesic(a.place, b.place), share = (d - a.distance) / Math.max(1, b.distance - a.distance)
      return destination(a.place, g.bearing, g.distance * share)
    },
  }
}
function side(c: Context, u: Unit, w: World, p: Pane, a: Area): void {
  const f = u.flight, way = course(u, p.chart.along), left = a.x + 46, right = a.x + a.w - 8, top = a.y + 22, foot = a.y + a.h - 8, high = foot - top
  const words = p.chart.along === 'automatic' ? (way.plan ? 'AUTO FPL' : 'AUTO TRK') : p.chart.along === 'plan' ? 'FPL' : 'TRK'
  if (!way.length) { write(c, 'Flight Plan Not Available', a.x + a.w / 2, a.y + a.h / 2, 15, INK.white, 'center'); return }
  const wide = Math.max(MILE, way.plan ? Math.min(2 * p.chart.range, Math.max(way.length, MILE)) : p.chart.range)
  const tall = clamp(wide / 12, 2000 * FOOT, 30000 * FOOT), climbing = f.climb > 200 * MINUTE, falling = f.climb < -200 * MINUTE
  const base = Math.max(-500 * FOOT, f.place.altitude - tall * (climbing ? 0.2 : falling ? 0.75 : 0.5))
  const x = (d: number) => left + ((right - left) * d) / wide, y = (h: number) => foot - (high * (h - base)) / tall
  within(c, left, top, right - left, high, () => {
    const cut = 120, tops = Array.from({ length: cut + 1 }, (_, i) => {
      const q = way.at((wide * i) / cut)
      if (!q) return null
      let best: number | null = null
      for (const s of [0, -300, 300]) { const g = w.relief?.drawn(s ? destination(q, f.track + Math.PI / 2, s) : q, wide / cut); if (g) best = Math.max(best ?? -Infinity, g.height) }
      return best
    })
    const relative = p.chart.terrain === 'relative' || p.chart.terrain === 'both'
    for (let i = 0; i < cut; i++) {
      const t = tops[i]
      if (t === null) { if (way.at((wide * i) / cut) === null) line(c, [[x((wide * i) / cut), foot], [x((wide * i) / cut) + 14, top]], '#4d5759', 1); continue }
      // each height's own colour, from the ground's top down
      const bounds = relative ? [t, ...LOW.map((b) => f.place.altitude + b.above).filter((b) => b < t), -1e5] : [t, -1e5]
      for (let j = 0; j + 1 < bounds.length; j++) {
        c.fillStyle = relative ? (shade(LOW, bounds[j] - 0.01, f.place.altitude) ?? '#6d7376') : p.chart.terrain === 'absolute' ? (shade(LAND, bounds[j], 0) ?? '#6d7376') : '#6d7376'
        c.fillRect(x((wide * i) / cut) - 0.3, y(bounds[j]), (right - left) / cut + 0.8, y(Math.max(bounds[j + 1], base - 1)) - y(bounds[j]) + 0.5)
      }
    }
    if (p.chart.shown.obstacles && !way.plan) for (const o of (w.database?.obstacles(f.place, wide) ?? []) as Obstacle[]) {
      const g = geodesic(f.place, o.place), off = g.bearing - f.track
      if (Math.cos(off) < 0 || Math.abs(g.distance * Math.sin(off)) > 0.3 * MILE) continue
      const m = x(g.distance * Math.cos(off)), n = y(o.place.altitude)
      line(c, [[m, n], [m, y(o.place.altitude - o.height)]], shade(POINTS, o.place.altitude, f.place.altitude)!, 1.4)
    }
    const goal = u.chosen.altitude
    if (goal !== null) { c.setLineDash([5, 4]); line(c, [[left, y(goal)], [right, y(goal)]], INK.cyan, 1.2); c.setLineDash([]) }
    if (way.plan) {
      // the path: level to the first descent, then down through each altitude set, and the approach's own to the runway
      const steps = guide.targets(u.navigator, here(u)), end = final(u), points: [number, number][] = [[0, u.altitude]]
      for (const t of steps) {
        const from = points[points.length - 1][1], start = Math.max(points[points.length - 1][0], t.distance - (from - t.altitude) / Math.tan(Math.max(t.angle, 0.5 * D)))
        points.push([start, from], [t.distance, t.altitude])
      }
      const runway = u.navigator.legs.findIndex((l) => l.role === 'missed'), off = runway < 0 ? null : guide.remaining(u.navigator, here(u), runway)
      if (end && off !== null) {
        const now = points[points.length - 1], meet = off - (now[1] - end.elevation - end.crossing) / Math.tan(end.slope)
        if (meet > now[0]) points.push([meet, now[1]])
        points.push([off, end.elevation + end.crossing])
      } else points.push([wide, points[points.length - 1][1]])
      line(c, points.map(([d, h]) => [x(d), y(h)] as const), INK.white, 1.8)
      if (points.length > 1) line(c, points.slice(0, 2).map(([d, h]) => [x(d), y(h)] as const), INK.magenta, 2.2)
      let edge = -99
      for (const t of guide.trip(u.navigator, here(u))) {
        if (t.leg.segment === 'missed' || t.distance > wide) continue
        const m = x(t.distance)
        c.setLineDash([3, 4]); line(c, [[m, top + 24], [m, foot]], m - edge < 40 ? '#4d5759' : '#9ba4a7', 1); c.setLineDash([])
        if (m - edge < 40) continue
        edge = m
        const ink = t.leg.key === u.navigator.active ? INK.magenta : INK.white
        write(c, t.leg.name, m, top + 7, 11, ink, 'center')
        if (t.leg.chosen) write(c, `${feet(t.leg.chosen.altitude)}FT`, m, top + 19, 10, INK.cyan, 'center')
      }
    }
    // where it is going, up or down
    line(c, [[left + 14, y(f.place.altitude)], [left + 14 + 34, y(f.place.altitude + (f.climb / Math.max(f.speed, 20)) * ((34 / (right - left)) * wide))]], INK.white, 2)
    shape(c, [[left + 16, y(f.place.altitude) + 1.6], [left + 3, y(f.place.altitude) + 1.6], [left, y(f.place.altitude) - 5], [left + 3, y(f.place.altitude) - 5], [left + 6, y(f.place.altitude) - 1.6], [left + 13, y(f.place.altitude) - 1.6]], INK.white)
  })
  const tick = [500, 1000, 2000, 5000, 10000].find((t) => (t * FOOT * high) / tall > 24) ?? 10000
  for (let h = Math.ceil(base / FOOT / tick) * tick; h * FOOT < base + tall; h += tick) { line(c, [[left - 5, y(h * FOOT)], [left, y(h * FOOT)]], INK.white, 1); write(c, String(h), left - 7, y(h * FOOT), 11, INK.white, 'right') }
  line(c, [[left, top], [left, foot], [right, foot]], '#9ba4a7', 1)
  write(c, words, left - 38, a.y + 11, 11, INK.cyan)
  if (u.chosen.altitude !== null) unitised(c, `${feet(u.chosen.altitude)}FT`, left + 40, a.y + 11, 13, INK.cyan)
  plate(c, '0NM', left + 3, foot - 9, 10, INK.white)
  plate(c, span(wide), right - 2, foot - 9, 10, INK.white, 'right')
}

// legs is the plan as a list. ALL is the page of its own; without it only the legs round the one being flown are shown.
export interface Row { leg: Leg | null; words: string; index: number }
export function rows(plan: Plan, list: readonly Leg[]): Row[] {
  const out: Row[] = []
  let segment = ''
  list.forEach((leg, index) => {
    if (leg.segment !== segment) {
      segment = leg.segment
      const loaded = segment === 'missed' ? plan.approach : segment === 'enroute' ? null : plan[segment as 'departure' | 'arrival' | 'approach']
      out.push({ leg: null, index, words: segment === 'enroute' ? 'Enroute' : segment === 'missed' ? 'Missed Approach' : `${segment[0].toUpperCase()}${segment.slice(1)} – ${loaded ? `${loaded.airport}-${loaded.name}` : ''}` })
    }
    out.push({ leg, index, words: leg.name || 'manseq' })
  })
  return out
}
function legs(c: Context, u: Unit, a: Area, p: Pane | null): void {
  const n = u.navigator, all = rows(n.plan, n.legs), trip = new Map(guide.trip(n, here(u)).map((t) => [t.leg.key, t])), on = all.findIndex((r) => r.leg?.key === n.active)
  const wide = a.w > 600, high = p ? 25 : 21, head = p ? 34 : 24, room = Math.floor((a.h - head - 6) / high), size = p ? 14 : 13
  const most = Math.max(0, all.length - room), from = clamp(p ? p.row : on - 1, 0, most)
  if (p) p.row = from
  const columns: [string, number][] = wide ? [['DTK', 0.3], ['Leg DIS', 0.42], ['ALT', 0.55], ['Fuel REM', 0.68], ['Leg ETE', 0.8], ['ETA', 0.97]] : [['DTK', 0.45], ['DIS', 0.62], ['ALT', 0.8], ['ETE', 0.98]]
  if (!p) { box(c, a.x + 4, a.y + 6, a.w - 8, a.h - 11, 5, null, '#7b8a8d'); write(c, wide ? 'Active Flight Plan' : 'Flight Plan', a.x + 12, a.y + 15, 12, INK.white) }
  for (const [name, at] of columns) write(c, name, a.x + at * (a.w - 24), a.y + (p ? 17 : 15), 12, INK.white, 'right')
  if (p) line(c, [[a.x + 6, a.y + 29], [a.x + a.w - 6, a.y + 29]], '#7b8a8d', 1)
  if (!all.length) write(c, 'No Active Flight Plan', a.x + a.w / 2, a.y + a.h / 2, 16, INK.white, 'center')
  let before: number | null = null
  all.slice(from, from + room).forEach((r, i) => {
    const y = a.y + head + (i + 0.5) * high
    if (!r.leg) { write(c, r.words, a.x + 14, y, size, INK.cyan); return }
    const t = trip.get(r.leg.key), active = r.leg.key === n.active, ink = active ? INK.magenta : INK.white, stretch = n.stretches[r.index]
    const lead = n.legs[r.index - 1]?.place, course = lead && r.leg.place ? geodesic(lead, r.leg.place).bearing : null
    const own = t ? (active || before === null ? t.distance : t.distance - before) : null
    if (t) before = t.distance
    const spare = t?.time != null ? mass(u) - u.flight.engine.flow * t.time : null
    write(c, `${r.words}${r.leg.role ? ` ${ROLE[r.leg.role]}` : ''}`, a.x + 34, y, size + 1, active ? INK.magenta : INK.cyan)
    const read: Record<string, string> = {
      DTK: stretch?.heading ? `hdg ${course === null ? '___' : three(magnetic(u, course))}°` : course === null ? '___°' : `${three(magnetic(u, course))}°`, 'Leg DIS': own === null ? '____NM' : `${far(own)}NM`, DIS: own === null ? '____NM' : `${far(own)}NM`,
      ALT: r.leg.chosen ? `${feet(r.leg.chosen.altitude)}FT` : '_____FT', 'Fuel REM': spare === null ? '___GAL' : `${gallons(u, spare)}GAL`, 'Leg ETE': time(own !== null && u.flight.speed > 10 ? own / u.flight.speed : null), ETE: time(own !== null && u.flight.speed > 10 ? own / u.flight.speed : null), ETA: t?.time != null ? hour(u, u.flight.time + t.time) : '__:__UTC',
    }
    for (const [name, at] of columns) unitised(c, read[name], a.x + at * (a.w - 24), y, size, name === 'ALT' && r.leg.chosen ? INK.cyan : ink, 'right')
    if (active) { // from the fix behind to the one ahead
      const x = a.x + 14
      line(c, i > 0 && all[from + i - 1].leg ? [[x + 12, y - high], [x, y - high], [x, y], [x + 12, y]] : [[x, y - high / 2], [x, y], [x + 12, y]], INK.magenta, 2.4)
      shape(c, [[x + 18, y], [x + 11, y - 5], [x + 11, y + 5]], INK.magenta)
    }
  })
  if (most) { const run = a.h - head - 12; box(c, a.x + a.w - 9, a.y + head + 4, 4, run, 2, '#33393b'); box(c, a.x + a.w - 9, a.y + head + 4 + (run * from) / all.length, 4, (run * room) / all.length, 2, '#c5ced0') }
}
function progress(c: Context, u: Unit, a: Area): void { // from the fix behind to the end
  const r = guide.read(u.navigator, here(u)), i = u.navigator.legs.findIndex((l) => l.key === u.navigator.active), end = ahead(u), next = u.navigator.legs[i + 1]
  const cells: [string, string, string][] = [['FROM', u.navigator.legs[i - 1]?.name ?? '____', INK.white], ['TO', r?.leg.name ?? '____', INK.magenta], ['NEXT', next?.name ?? '____', INK.white], ['DEST', u.navigator.plan.destination?.identifier ?? '____', INK.white]]
  const under = ['', r ? `${far(r.distance)}NM  ${time(r.time)}` : '', next?.place && r?.leg.place ? `${far(geodesic(r.leg.place, next.place).distance)}NM` : '', end ? `${far(end.distance)}NM  ${time(end.time)}` : '']
  cells.forEach(([title, name, ink], k) => { const x = a.x + (a.w * (k + 0.5)) / 4; write(c, title, x, a.y + 14, 11, INK.grey, 'center'); write(c, name, x, a.y + 34, 17, ink, 'center'); write(c, under[k], x, a.y + 56, 13, ink, 'center'); if (k) line(c, [[a.x + (a.w * k) / 4, a.y + 10], [a.x + (a.w * k) / 4, a.y + a.h - 8]], '#5b6266', 1) })
}

// ---- traffic, terrain and the rest ----

function rings(c: Context, v: View, inner: number, outer: number, square: boolean): void {
  for (const [r, words] of [[(v.ring * inner) / outer, span(inner)], [v.ring, span(outer)]] as const) {
    c.setLineDash([2, 3])
    c.beginPath(); c.arc(v.x, v.y, r, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 1.2; c.stroke()
    c.setLineDash([])
    for (let k = 0; k < 12; k++) { const s = k % 3 ? 1.3 : square ? 3.2 : 2.4, x = v.x + r * Math.sin(k * 30 * D), y = v.y - r * Math.cos(k * 30 * D); c.fillStyle = INK.white; c.fillRect(x - s, y - s, 2 * s, 2 * s) }
    plate(c, words, v.x - r * Math.sin(45 * D), v.y + r * Math.cos(45 * D), 12, INK.cyan, 'center', '#0d1112', '#9fb4b6')
  }
}
const HEIGHTS = { below: 'BELOW', normal: 'NORMAL', above: 'ABOVE', all: 'UNRESTRICTED' } as const
const MOTION = { none: 'Off', absolute: 'ABS', relative: 'REL' } as const
// told is what the picked contact's own transponder says of it, and how fast it comes nearer.
function told(c: Context, u: Unit, t: Contact, x: number, y: number): void {
  const f = u.flight, line_ = (words: string, unit: string, i: number) => { write(c, words, x + 5, y + 72 + i * 18, 14, INK.white); if (unit) write(c, unit, x + 8 + width(c, words, 14), y + 73 + i * 18, 10, INK.white) }
  box(c, x, y, 92, 122, 2, '#1c2123', '#7b8a8d')
  const name = fitted(c, t.identifier, 84, 14)
  write(c, name, x + 46, y + 14, 14, INK.white, 'center')
  const closing = t.track === null ? null : f.speed * Math.cos(f.track - t.bearing) - t.speed * Math.cos(t.track - t.bearing)
  ;[t.category ?? '', t.category ? 'Aircraft' : ''].forEach((words, i) => write(c, words, x + 46, y + 33 + i * 15, 13, INK.white, 'center'))
  line_(`CR: ${closing === null ? '___' : Math.round(closing / KNOT)}`, 'KT', 0)
  line_(`GS: ${t.track === null ? '___' : Math.round(t.speed / KNOT)}`, 'KT', 1)
  line_(`TRK: ${t.track === null ? '___' : three(magnetic(u, t.track))}°`, '', 2)
}
const fitted = (c: Context, words: string, wide: number, size: number): string => { let s = words; while (s.length > 1 && width(c, s, size) > wide) s = s.slice(0, -1); return s }
function traffic(c: Context, u: Unit, w: World, k: Kit, key: string, p: Pane, a: Area): void {
  const small = key === 'inset', reach = small ? u.settings.scope : p.chart.range, pair = PAIRS.find((r) => r[1] * MILE >= reach - 1) ?? PAIRS[PAIRS.length - 1], radius = Math.min(a.w * 0.44, a.h * 0.44)
  const v = view(u.flight.place, u.flight.heading, pair[1] * MILE, radius, a.w, a.h)
  c.save()
  c.translate(a.x, a.y)
  const items = plot(c, v, { ...scene(u, w, { ...p.chart, vector: 60 }, { plain: true }), within: v.ring }, { ...STYLE, mark: 18, size: 15 }, { traffic: Infinity }, null, u.time)
  k.sights[key] = { view: v, items, area: a }
  rings(c, v, pair[0] * MILE, pair[1] * MILE, true)
  const picked = u.target.on ? u.contacts.find((t) => t.identifier === u.target.name) : undefined, at = picked && items.find((i) => i.kind === 'traffic' && i.name === picked.identifier)?.points[0]
  if (at) { c.beginPath(); c.arc(at.x, at.y, 14, 0, 7); c.strokeStyle = '#19b4ae'; c.lineWidth = 3; c.stroke() }
  if (picked) told(c, u, picked, 3, a.h - 124)
  c.restore()
  compass(c, a.x + 4, a.y + 10, u.flight.heading, 'HDG UP')
  const boxes = [`TAS: ${u.settings.standby ? 'STANDBY' : 'OPERATING'}`, 'ADS-B: ON', ...(small ? [] : [HEIGHTS[u.settings.height]])]
  boxes.forEach((words, i) => { box(c, a.x + a.w - 134, a.y + 3 + i * 19, 130, 18, 1, '#0d1112', '#7b8a8d'); write(c, words, a.x + a.w - 69, a.y + 12 + i * 19, 12, INK.white, 'center') })
  box(c, a.x + a.w - 90, a.y + a.h - 22, 86, 18, 1, '#0d1112', '#7b8a8d')
  write(c, `Motion: ${MOTION[u.settings.motion]}`, a.x + a.w - 47, a.y + a.h - 13, 12, INK.white, 'center')
  if (u.settings.standby) write(c, 'STANDBY', a.x + a.w / 2, a.y + a.h * 0.3, 17, INK.white, 'center')
}
function terrain(c: Context, u: Unit, w: World, k: Kit, key: string, p: Pane, a: Area): void {
  const q: Pane = { ...p, chart: { ...p.chart, up: 'heading', above: null } }, base = wanted(p.chart), some = (on: boolean): Show => (on ? { large: base.large, medium: base.medium, small: base.small, vor: base.vor, ndb: base.ndb, fix: base.fix, runways: base.runways } : {})
  const sight = chart(c, u, w, k, key, q, a, { relative: true, show: { terrain: Infinity, obstacles: base.obstacles ?? Infinity, lines: base.lines ?? Infinity, ...some(p.chart.shown.plan) } })
  c.save()
  c.translate(a.x, a.y)
  ring(c, u, sight.view, 'heading', false)
  c.restore()
  compass(c, a.x + 4, a.y + 10, u.flight.heading, 'HDG UP')
  box(c, a.x + a.w - 78, a.y + 3, 74, 34, 1, '#0d1112', '#7b8a8d')
  write(c, 'GPS ALT', a.x + a.w - 41, a.y + 12, 12, INK.white, 'center')
  unitised(c, `${feet(u.flight.place.altitude)}FT`, a.x + a.w - 41, a.y + 27, 15, INK.white, 'center')
  legend(c, a.x + a.w - 5, a.y + a.h - 5, u.flight.grounded)
  cry(u, c, a.x + 6, a.y + a.h - 14)
  const t = u.threats[0], works = { well: '', test: 'TAWS TEST', absent: u.flight.position ? '' : 'NO GPS POSITION', failed: 'TAWS FAIL' }[u.terrain.state]
  if (works) plate(c, works, a.x + a.w / 2, a.y + a.h * 0.22, 20, PLATE[u.terrain.state === 'test' ? 'advisory' : 'caution'][0], 'center', PLATE[u.terrain.state === 'test' ? 'advisory' : 'caution'][1])
  else if (t && u.cry.length && u.time % 1 < 0.7) plate(c, u.cry[0].words, a.x + a.w / 2, a.y + a.h * 0.22, 20, PLATE[u.cry[0].level][0], 'center', PLATE[u.cry[0].level][1])
}
function weather(c: Context, u: Unit, w: World, k: Kit, key: string, p: Pane, a: Area): void { // drawn as a fit without a subscription shows it
  const base = wanted(p.chart), sight = chart(c, u, w, k, key, p, a, { plain: true, show: { terrain: Infinity, large: base.large, medium: base.medium, plan: base.plan, vor: undefined } }), up = facing(p.chart)
  c.save()
  c.translate(a.x, a.y)
  ring(c, u, sight.view, up, false)
  c.restore()
  compass(c, a.x + 4, a.y + 10, sight.view.up, UPS[up])
  plate(c, 'SiriusXM', a.x + a.w - 5, a.y + 12, 13, INK.white, 'right')
  plate(c, 'NEXRAD: NO DATA', a.x + a.w - 5, a.y + 32, 12, INK.white, 'right')
  plate(c, 'WEATHER DATA LINK NOT ACTIVATED', a.x + a.w / 2, a.y + a.h * 0.28, 15, INK.white, 'center')
}
function checklist(c: Context, u: Unit, a: Area): void {
  const { list, item, done } = u.checklist, l = lists(u)[list], x = a.x + 8, w = a.w - 16, size = 17, high = 34
  box(c, x, a.y + 8, w, 66, 0, null, '#cfd8da')
  write(c, 'Checklist', x + 8, a.y + 24, size, INK.cyan)
  write(c, l.name, x + 24, a.y + 50, size + 1, INK.cyan)
  const top = a.y + 82, foot = a.y + a.h - 40, room = Math.floor((foot - top - 8) / high), from = clamp(item - Math.floor(room / 2), 0, Math.max(0, l.items.length - room)), end = item >= l.items.length
  box(c, x, top, w, foot - top, 0, null, '#cfd8da')
  l.items.slice(from, from + room).forEach((t, i) => {
    const n = from + i, y = top + 8 + (i + 0.5) * high, ticked = !!done[`${list}.${n}`], ink = ticked ? INK.bright : INK.white
    if (n === item) box(c, x + 6, y - high / 2 + 2, w - 12, high - 4, 0, null, INK.cyan, 1.5)
    box(c, x + 14, y - 7, 14, 14, 1, null, ink, 1.4)
    if (ticked) line(c, [[x + 16, y], [x + 20, y + 4], [x + 28, y - 8]], ink, 2.4)
    const left = width(c, t.ask, size), right = width(c, t.answer, size), room_ = w - 60 - left - right
    write(c, t.ask, x + 34, y, size, ink)
    write(c, t.answer, x + w - 14, y, size, ink, 'right')
    const dots = Math.floor(room_ / width(c, '. ', size))
    if (dots > 0) write(c, '. '.repeat(dots), x + 34 + left + 6, y, size, ink)
  })
  if (end) write(c, finished(u, list) ? '* Checklist Finished *' : '* Checklist Not Finished *', x + 8, a.y + a.h - 22, 16, finished(u, list) ? INK.bright : INK.amber)
  const words = 'Go to Next Checklist?'
  if (end) box(c, x + w - 14 - width(c, words, 16), a.y + a.h - 35, width(c, words, 16) + 12, 26, 0, null, INK.cyan, 1.5)
  write(c, words, x + w - 8, a.y + a.h - 22, 16, INK.cyan, 'right')
}
function sheet(c: Context, a: Area, groups: readonly { title: string; rows: readonly (readonly [string, string])[] }[]): void {
  let y = a.y + 14
  for (const g of groups) {
    const high = 30 + g.rows.length * 27
    box(c, a.x + 10, y, a.w - 20, high, 5, null, '#7b8a8d')
    write(c, g.title, a.x + a.w / 2, y + 14, 15, INK.cyan, 'center')
    g.rows.forEach(([name, value], i) => { write(c, name, a.x + 24, y + 40 + i * 27, 15, INK.white); unitised(c, value, a.x + a.w - 24, y + 40 + i * 27, 17, INK.white, 'right') })
    y += high + 10
  }
}
function trip(c: Context, u: Unit, w: World, a: Area): void {
  const t = u.trip, end = ahead(u), nautical = (m: number) => `${far(m)}NM`
  sheet(c, a, [
    { title: 'To the Destination', rows: [['Destination', datum(u, w, 'DEST')], ['Distance', end ? nautical(end.distance) : '____NM'], ['Estimated Time Enroute', time(end?.time ?? null)], ['Estimated Time of Arrival', datum(u, w, 'LDG')], ['Fuel Over Destination', datum(u, w, 'FOD')], ['Endurance Over Destination', datum(u, w, 'EOD')]] },
    { title: 'Aircraft', rows: [['Fuel on Board', datum(u, w, 'FOB')], ['Fuel Flow', `${gallons(u, u.flight.engine.flow * 3600)}GPH`], ['Endurance', datum(u, w, 'END')], ['Range', u.flight.engine.flow > 0 ? nautical((mass(u) / u.flight.engine.flow) * u.flight.speed) : '____NM'], ['Density Altitude', datum(u, w, 'DNALT')], ['True Airspeed', datum(u, w, 'TAS')]] },
    { title: 'Trip Statistics', rows: [['Trip Odometer', nautical(t.distance)], ['Odometer', nautical(t.total)], ['Time Airborne', clock(t.air)], ['Average Groundspeed', t.moving > 0 ? `${Math.round(t.distance / t.moving / KNOT)}KT` : '___KT'], ['Maximum Groundspeed', `${Math.round(t.fastest / KNOT)}KT`], ['Fuel Used', `${gallons(u, t.used)}GAL`]] },
  ])
}
// burden is the weight and balance, lb and inches, as it is loaded now.
export function burden(u: Unit): { dry: number; gross: number; arm: number; dryArm: number; inside: boolean } {
  const b = u.profile.balance, l = u.load, fuel = mass(u) / POUND
  const parts: [number, number][] = [[b.empty.weight, b.empty.arm], [l.front, b.arms.front], [l.rear, b.arms.rear], [l.baggage, b.arms.baggage]]
  const dry = parts.reduce((s, [m]) => s + m, 0), turn = parts.reduce((s, [m, x]) => s + m * x, 0), gross = dry + fuel, arm = (turn + fuel * b.arms.fuel) / gross
  const e = b.envelope
  let inside = false
  for (let i = 0, j = e.length - 1; i < e.length; j = i++) if (e[i][0] > gross !== e[j][0] > gross && arm < ((e[j][1] - e[i][1]) * (gross - e[i][0])) / (e[j][0] - e[i][0]) + e[i][1]) inside = !inside
  return { dry, gross, arm, dryArm: turn / dry, inside: inside && dry <= b.dry }
}
function weight(c: Context, u: Unit, a: Area): void {
  const b = burden(u), p = u.profile.balance, pounds = (n: number) => `${Math.round(n)}LB`
  sheet(c, a, [{ title: 'Weight and Balance – Summary', rows: [['Basic Empty Weight', pounds(p.empty.weight)], ['Pilot and Front Passenger', pounds(u.load.front)], ['Rear Passengers', pounds(u.load.rear)], ['Baggage', pounds(u.load.baggage)], ['Zero Fuel Weight', pounds(b.dry)], ['Fuel', pounds(mass(u) / POUND)], ['Aircraft Weight', pounds(b.gross)], ['Center of Gravity', `${decimals(b.arm, 1)}IN`]] }])
  const g = { x: a.x + 62, y: a.y + 300, w: a.w - 90, h: Math.min(a.h - 350, 400) }, x = (s: number) => g.x + (g.w * (s - 136)) / 14, y = (m: number) => g.y + g.h - (g.h * (m - 2000)) / 1800
  for (let m = 2000; m <= 3800; m += 200) { line(c, [[g.x, y(m)], [g.x + g.w, y(m)]], '#3a4245', 1); if (m % 400 === 0) write(c, String(m), g.x - 6, y(m), 12, INK.white, 'right') }
  for (let s = 136; s <= 150; s += 2) { line(c, [[x(s), g.y], [x(s), g.y + g.h]], '#3a4245', 1); write(c, String(s), x(s), g.y + g.h + 12, 12, INK.white, 'center') }
  shape(c, p.envelope.map(([m, s]) => [x(s), y(m)] as const), 'rgba(118,192,78,0.14)', INK.green, 2)
  line(c, [[x(b.dryArm), y(b.dry)], [x(b.arm), y(b.gross)]], INK.white, 1.5)
  shape(c, [[x(b.arm), y(b.gross) - 7], [x(b.arm) + 7, y(b.gross)], [x(b.arm), y(b.gross) + 7], [x(b.arm) - 7, y(b.gross)]], b.inside ? INK.cyan : INK.amber, INK.black)
  write(c, b.inside ? 'CG Within Limits' : 'CG or Weight Out of Limits', a.x + a.w / 2, g.y - 14, 15, b.inside ? INK.bright : INK.amber, 'center')
}

const TITLE: Record<Pane['feature'], string> = { map: 'Navigation Map', traffic: 'Traffic Map', terrain: 'TAWS', weather: 'Datalink Weather', plan: 'Active Flight Plan', chart: 'Charts', checklist: 'Checklist', trip: 'Trip Planning', weight: 'Weight and Balance', ...engine.TITLES }
export function pane(c: Context, u: Unit, w: World, k: Kit, index: 0 | 1 | 2, a: Area): void {
  const p = u.panes[index], chosen = u.selected === index, key = `pane${index}`, colour = u.backup ? INK.magenta : COLOUR.edge
  frame(c, a, TITLE[p.feature], chosen, colour)
  const inner = { x: a.x + 2, y: a.y + HEAD, w: a.w - 4, h: a.h - HEAD - 2 }
  delete k.sights[key]
  within(c, inner.x, inner.y, inner.w, inner.h, () => {
    if (p.feature === 'map') map(c, u, w, k, key, p, inner)
    else if (p.feature === 'traffic') traffic(c, u, w, k, key, p, inner)
    else if (p.feature === 'terrain') terrain(c, u, w, k, key, p, inner)
    else if (p.feature === 'weather') weather(c, u, w, k, key, p, inner)
    else if (p.feature === 'plan') legs(c, u, inner, p)
    else if (p.feature === 'checklist') checklist(c, u, inner)
    else if (p.feature === 'trip') trip(c, u, w, inner)
    else if (p.feature === 'weight') weight(c, u, inner)
    else if (p.feature === 'chart') write(c, 'Chart Not Available', inner.x + inner.w / 2, inner.y + inner.h / 2, 18, INK.white, 'center')
    else {
      const s = Math.min(inner.w / engine.SHEET.width, inner.h / engine.SHEET.height)
      c.save()
      c.translate(inner.x + (inner.w - s * engine.SHEET.width) / 2, inner.y)
      c.scale(s, s)
      engine.system(c, p.feature, u.flight, u.profile, { used: u.trip.used, burn: u.flight.engine.flow, speed: u.flight.speed }, u.name)
      c.restore()
    }
  })
  bound(c, a, chosen, colour)
}

const instruments = (u: Unit): engine.Strip => ({ flight: u.flight, profile: u.profile, elevation: u.navigator.plan.destination?.place.altitude ?? null })
export function strip(c: Context, u: Unit, x: number): void {
  c.save()
  c.translate(x, 0)
  c.scale((LEFT - 3) / engine.STRIP.width, HIGH / engine.STRIP.height)
  engine.strip(c, instruments(u))
  c.restore()
}
// compact is the engine's instruments over a pane, the two beside the flight display.
export function compact(c: Context, u: Unit, w: World, k: Kit, a: Area): void {
  const s = a.w / engine.COMPACT.width, high = Math.round(engine.COMPACT.height * s)
  c.save()
  c.translate(a.x, a.y)
  c.scale(s, s)
  engine.compact(c, instruments(u))
  c.restore()
  pane(c, u, w, k, u.selected, { x: a.x, y: a.y + high, w: a.w, h: a.h - high })
}
// draw is the whole map display.
export function draw(c: Context, u: Unit, w: World, k: Kit): void {
  c.save()
  c.lineJoin = 'round'
  c.fillStyle = INK.black
  c.fillRect(0, 0, WIDE, HIGH)
  if (rescues.flying(u) && u.rescue?.phase !== 'warning') emergency(c, u, w, k)
  else {
    strip(c, u, 0)
    bar(c, u, w)
    if (u.full) pane(c, u, w, k, u.selected === 2 ? 2 : 1, { x: LEFT, y: TOP, w: WIDE - LEFT, h: HIGH - TOP })
    else {
      const half = Math.floor((WIDE - LEFT - 2) / 2)
      pane(c, u, w, k, 1, { x: LEFT, y: TOP, w: half, h: HIGH - TOP })
      pane(c, u, w, k, 2, { x: LEFT + half + 2, y: TOP, w: half, h: HIGH - TOP })
    }
  }
  c.restore()
}

// ---- Safe Return's pages (pages 684-704) ----

// lintel is the silver bar across the head, what is happening on black in its middle, a black tab hung under it and a word at
// each end, and sill the bar at the foot.
export const LINTEL = 121, SILL = 77
const plane = (c: Context, x: number, y: number, r: number, turn: number, ink: string) => { c.save(); c.translate(x, y); c.rotate(turn); shape(c, [[0, -r], [r * 0.16, -r * 0.6], [r * 0.18, -r * 0.2], [r, 0], [r, r * 0.2], [r * 0.15, r * 0.14], [r * 0.1, r * 0.65], [r * 0.4, r * 0.8], [r * 0.4, r * 0.95], [-r * 0.4, r * 0.95], [-r * 0.4, r * 0.8], [-r * 0.1, r * 0.65], [-r * 0.15, r * 0.14], [-r, r * 0.2], [-r, 0], [-r * 0.18, -r * 0.2], [-r * 0.16, -r * 0.6]], ink); c.restore() }
const SIGNS: Record<string, (c: Context, ink: string) => void> = {
  left: (c, ink) => { line(c, [[14, 24], [14, -6], [-6, -6]], ink, 9); shape(c, [[-24, -6], [-4, -20], [-4, 8]], ink) },
  right: (c, ink) => { line(c, [[-14, 24], [-14, -6], [6, -6]], ink, 9); shape(c, [[24, -6], [4, -20], [4, 8]], ink) },
  down: (c, ink) => { plane(c, -8, -8, 17, 115 * D, ink); line(c, [[4, 6], [18, 18]], ink, 6); shape(c, [[27, 25], [9, 22], [22, 8]], ink) },
  up: (c, ink) => { plane(c, -8, 8, 17, 65 * D, ink); line(c, [[4, -6], [18, -18]], ink, 6); shape(c, [[27, -25], [9, -22], [22, -8]], ink) },
  runway: (c, ink) => { shape(c, [[-9, -26], [9, -26], [26, 26], [-26, 26]], ink); for (const y of [-20, -8, 5]) line(c, [[0, y], [0, y + 7]], '#d5dadd', 3); for (const x of [-15, -5, 5, 15]) line(c, [[x, 15], [x * 1.08, 23]], '#d5dadd', 4) },
  airport: (c, ink) => { box(c, -23, -23, 46, 46, 5, ink); plane(c, 0, 0, 17, 0, INK.white) },
  fuel: (c, ink) => { box(c, -18, -22, 24, 40, 4, ink); box(c, -13, -16, 14, 12, 1, '#d5dadd'); c.fillStyle = ink; c.fillRect(-22, 18, 32, 6); line(c, [[6, 0], [13, 2], [13, 14], [20, 14], [20, -10], [12, -18]], ink, 3.4) },
}
export interface End { words: string[]; sign: string | null }
export function lintel(c: Context, words: string, under: string, ends: [End, End]): void {
  c.fillStyle = fall(c, 0, LINTEL, '#d9dde0', '#8a9398')
  c.fillRect(0, 0, WIDE, LINTEL)
  shape(c, [[240, LINTEL], [300, 0], [WIDE - 300, 0], [WIDE - 240, LINTEL]], 'rgba(84,96,102,0.45)')
  if (under) { shape(c, [[338, LINTEL], [948, LINTEL], [922, LINTEL + 56], [364, LINTEL + 56]], INK.black, '#8a9398', 2); write(c, under, 643, LINTEL + 28, 32, INK.white, 'center', 600) }
  box(c, 314, 16, 658, 86, 16, INK.black, '#eef1f2', 3)
  write(c, words, 643, 60, 38, INK.yellow, 'center', 600)
  ends.forEach(({ words: lines, sign }, k) => {
    const at = k ? WIDE - 16 : 16
    lines.forEach((t, i) => write(c, t, at, lines.length === 1 ? 60 : 34 + i * 54, 31, '#1b2124', k ? 'right' : 'left', 600))
    if (!sign) return
    const w = width(c, lines[lines.length - 1] ?? '', 31, 600) + 40
    c.save()
    c.translate(k ? at - Math.max(w, 130) : at + Math.max(w, 130), 88)
    SIGNS[sign]?.(c, '#1b2124')
    c.restore()
  })
}
export function sill(c: Context, words: string): void {
  c.fillStyle = fall(c, HIGH - SILL, SILL, '#d9dde0', '#8a9398')
  c.fillRect(0, HIGH - SILL, WIDE, SILL)
  box(c, 38, HIGH - SILL + 9, WIDE - 76, SILL - 18, 14, INK.black, '#eef1f2', 3)
  write(c, words, WIDE / 2, HIGH - SILL / 2, 33, INK.white, 'center', 600)
}
// journey is Safe Return's map: the way it has come, dotted, and the airport it is going to.
export function journey(c: Context, u: Unit, w: World, k: Kit, key: string, up: Chart['up'], area: Area): void {
  const p: Pane = { ...u.panes[1], middle: null, pointer: null, chart: { ...u.panes[1].chart, up, above: null, inset: 'off', detail: 0, terrain: 'absolute', range: reach(u) } }
  const sight = chart(c, u, w, k, key, p, area, { show: { terrain: Infinity, plan: Infinity, large: Infinity, medium: Infinity, runways: Infinity } })
  within(c, area.x, area.y, area.w, area.h, () => {
    c.translate(area.x, area.y)
    c.fillStyle = INK.white
    for (const at of u.rescue?.trail ?? []) { const q = project(sight.view, at); c.beginPath(); c.arc(q.x, q.y, 2.8, 0, 7); c.fill() }
    const to = u.rescue?.goal && project(sight.view, u.rescue.goal.airport.place)
    if (to) { box(c, to.x - 19, to.y - 19, 38, 38, 3, '#1d8a4a', INK.white, 2); plane(c, to.x, to.y, 14, 0, INK.white) }
  })
}
function emergency(c: Context, u: Unit, w: World, k: Kit): void {
  const t = rescues.told(u), page = rescues.picture(u)
  if (!t) return
  const ends: [End, End] = [{ words: ['Miles Remaining', t.remaining === null ? '__ Miles' : `${far(t.remaining)} Miles`], sign: 'airport' }, { words: ['Fuel Remaining', t.fuel === null ? '__ Hours' : `${decimals(t.fuel / 3600, 1)} Hours`], sign: 'fuel' }]
  if (page) {
    c.fillStyle = '#f4f5f5'
    c.fillRect(0, 0, WIDE, HIGH)
    const lines = wrap(c, page, WIDE - 160, 46)
    lines.forEach((words, i) => write(c, words, WIDE / 2, HIGH / 2 + (i - (lines.length - 1) / 2) * 64 + 30, 46, '#15191b', 'center', 700))
  } else {
    journey(c, u, w, k, 'rescue', 'north', { x: 0, y: LINTEL, w: WIDE, h: HIGH - LINTEL - SILL })
    sill(c, 'No Action Required')
  }
  lintel(c, t.banner, t.under, ends)
}
const reach = (u: Unit): number => { // a range that holds where it is going
  const g = u.rescue?.goal, d = g ? geodesic(u.flight.place, g.end.place).distance : 10 * MILE
  return [1, 2.5, 5, 10, 15, 25, 50, 75, 100].map((m) => m * MILE).find((r) => r * 1.7 > d) ?? 150 * MILE
}
export function wrap(c: Context, words: string, wide: number, size: number, weight = 700): string[] {
  const out: string[] = []
  for (const word of words.split(' ')) {
    const now = out.length ? `${out[out.length - 1]} ${word}` : word
    if (out.length && width(c, now, size, weight) <= wide) out[out.length - 1] = now
    else out.push(word)
  }
  return out
}

// inset is the small map in the full flight display's lower left corner.
export function inset(c: Context, u: Unit, w: World, k: Kit): void {
  const a = { x: 4, y: 405, w: 272, h: 283 }, p = u.inset
  if (u.settings.layout !== 'inset' && u.settings.layout !== 'inset traffic') { delete k.sights.inset; return }
  box(c, a.x, a.y, a.w, a.h, 0, '#101415')
  within(c, a.x, a.y, a.w, a.h, () => { if (u.settings.layout === 'inset') map(c, u, w, k, 'inset', { ...p, chart: { ...p.chart, inset: 'off' } }, a); else traffic(c, u, w, k, 'inset', p, a) })
  box(c, a.x, a.y, a.w, a.h, 0, null, COLOUR.edge, 1)
}

// rose is the map inside the flight display's compass rose, heading up; its caller has clipped to the circle.
export function rose(u: Unit, w: World, k: Kit): (c: Context, x: number, y: number, radius: number, up: number) => void {
  return (c, x, y, radius, up) => {
    const p = u.inset, traffic_ = u.settings.layout === 'rose traffic', v = view(u.flight.place, up, traffic_ ? u.settings.scope : p.chart.range, radius * 0.62, 2 * radius, 2 * radius)
    const base = wanted(p.chart), fine: Style = { ...STYLE, size: 7.5, mark: 8, legs: { ...STYLE.legs, active: { ...STYLE.legs.active, width: 2.4 }, other: { ...STYLE.legs.other, width: 1.6 } }, symbols: { ...SYMBOLS, aircraft: () => {} } }
    c.save()
    c.translate(x - radius, y - radius)
    plot(c, v, scene(u, w, p.chart, { plain: traffic_ }), fine, traffic_ ? { traffic: Infinity } : { ...base, fix: undefined, vector: undefined }, traffic_ ? null : picture(k, 'rose'), u.time)
    if (!traffic_) { c.beginPath(); c.arc(v.x, v.y, v.ring, 0, 7); c.strokeStyle = 'rgba(255,255,255,0.7)'; c.lineWidth = 0.8; c.stroke() }
    plate(c, span(v.range), v.x - v.ring * 0.71, v.y + v.ring * 0.71, 7.5, INK.cyan, 'center', '#0d1112', '#9fb4b6')
    c.restore()
  }
}
