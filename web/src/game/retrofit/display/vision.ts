// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Synthetic vision: the ground ahead in perspective behind the attitude, from the terrain
// known, with runways, airport signs, obstacles, power lines and traffic on it.
// The ground is three square grids of the relief's own cells, each four times as coarse as
// the one inside it, laid out once and kept until the aircraft has crossed into another
// cell, one grid a frame. A frame then only turns their corners to where they are seen and
// fills the few hundred cells in view, the far ones first.
// (190-01717-10 Rev U, 4-13 to 4-21.)

import type { Kit } from '../chart'
import type { Airport, Line, Obstacle, Runway } from '../../garmin/database'
import type { Place } from '../../earth'
import type { Relief } from '../../garmin/terrain'
import { signed } from '../../garmin/path'
import { box, clamp, type Context, D, INK, KNOT, line, MILE, shape, width, write } from '../paint'
import { final, type Suite, type World } from '../suite'
import { LAND, near } from '../symbols'

const EARTH = 6371008.8, CELL = 280, SPAN = 12, SIDE = 2 * SPAN + 1, CLOSE = 25, LEAST = 2.5 // m of a cell, cells from the middle of a grid to its edge, the nearest drawn, m, and the lowest the eye is over the ground, m
// Grid is one level of the ground: its corners, east and north of the anchor, and its cells' colours.
interface Grid { size: number; level: number; column: number; row: number; heights: Float32Array; colours: (string | null)[]; order: number[]; missing: boolean; time: number }
interface Ground { anchor: Place; stretch: number; grids: (Grid | null)[]; airports: Airport[]; towers: Obstacle[]; wires: Line[]; listed: number; sea: boolean }
const kept = new WeakMap<Kit, Ground>() // drawn from the world alone, so it is no part of the unit's state

interface Eye { x: number; y: number; scale: number; east: number; north: number; up: number; close: number; right: readonly number[]; above: readonly number[]; ahead: readonly number[] }
type Spot = [number, number, number] // right, above and ahead of the eye, m

const flat = (g: Ground, p: { latitude: number; longitude: number }): [number, number] => [signed(p.longitude - g.anchor.longitude) * g.stretch * EARTH, (p.latitude - g.anchor.latitude) * EARTH]
function known(relief: Relief, place: { latitude: number; longitude: number }, level: number): { height: number; water: boolean } | null {
  for (const l of [level, level - 1, level + 1, level + 2, level - 2]) { const at = l >= 0 && l < 4 ? relief.at(place, l) : null; if (at) return at }
  return null
}
const mixed = (a: string, b: string, share: number): [number, number, number] => [1, 3, 5].map((i) => { const x = parseInt(a.slice(i, i + 2), 16); return x + (parseInt(b.slice(i, i + 2), 16) - x) * share }) as [number, number, number]
// tone is the ground's colour at a height, between the bands of the topographic scale.
function tone(height: number): [number, number, number] {
  for (let i = 0; i < LAND.length - 1; i++) if (height >= LAND[i + 1].above) return mixed(LAND[i + 1].colour, LAND[i].colour, clamp((height - LAND[i + 1].above) / (LAND[i].above - LAND[i + 1].above), 0, 1))
  return mixed(LAND[LAND.length - 1].colour, LAND[LAND.length - 1].colour, 0)
}
const WATER = '#0a1c96'
function lay(g: Ground, relief: Relief, level: number, column: number, row: number, time: number): Grid {
  const size = CELL * 4 ** level, heights = new Float32Array(SIDE * SIDE), wet = new Uint8Array(SIDE * SIDE), colours: (string | null)[] = [], order: number[] = []
  let missing = false
  for (let j = 0; j < SIDE; j++) for (let i = 0; i < SIDE; i++) {
    const at = known(relief, { latitude: g.anchor.latitude + ((row + j - SPAN) * size) / EARTH, longitude: g.anchor.longitude + ((column + i - SPAN) * size) / (EARTH * g.stretch) }, level), k = j * SIDE + i
    heights[k] = at ? Math.max(at.height, -400) : 0
    wet[k] = !at ? 2 : at.water ? 1 : 0
    if (!at) missing = true
  }
  for (let j = 0; j < SIDE - 1; j++) for (let i = 0; i < SIDE - 1; i++) {
    const a = j * SIDE + i, all = [a, a + 1, a + SIDE + 1, a + SIDE]
    if (all.every((k) => wet[k] === 1)) { colours[a] = WATER; continue }
    if (all.some((k) => wet[k] === 2)) { colours[a] = null; continue }
    // lit from the north-west: a slope that faces it is brighter
    const east = (heights[a + 1] + heights[a + SIDE + 1] - heights[a] - heights[a + SIDE]) / (2 * size), north = (heights[a + SIDE] + heights[a + SIDE + 1] - heights[a] - heights[a + 1]) / (2 * size)
    const light = clamp(0.82 + (east - north) * 1.7, 0.45, 1.25), t = tone((heights[a] + heights[a + 1] + heights[a + SIDE] + heights[a + SIDE + 1]) / 4)
    colours[a] = `rgb(${t.map((v) => Math.round(Math.min(255, v * light))).join(',')})`
  }
  for (let j = 0; j < SIDE - 1; j++) for (let i = 0; i < SIDE - 1; i++) order.push(j * SIDE + i)
  const far = (k: number) => Math.hypot((k % SIDE) + 0.5 - SPAN, Math.floor(k / SIDE) + 0.5 - SPAN)
  return { size, level, column, row, heights, colours, order: order.sort((a, b) => far(b) - far(a)), missing, time }
}
// refresh brings the grids and the lists up to where the aircraft is: at most one grid a call, once all are there.
function refresh(k: Kit, w: World, relief: Relief, here: Place, now: number): Ground {
  let g = kept.get(k)
  if (!g || Math.hypot(...flat(g, here)) > 60000) { g = { anchor: here, stretch: Math.cos(here.latitude), grids: [null, null, null], airports: [], towers: [], wires: [], listed: -Infinity, sea: false }; kept.set(k, g) }
  const [east, north] = flat(g, here)
  for (let level = 0; level < 3; level++) {
    const size = CELL * 4 ** level, column = Math.round(east / size / 4) * 4, row = Math.round(north / size / 4) * 4, old = g.grids[level] // whole cells of the next grid out
    if (old && old.column === column && old.row === row && !(old.missing && now - old.time > 2) && now >= old.time) continue
    g.grids[level] = lay(g, relief, level, column, row, now)
    if (old) break
  }
  if (now - g.listed > 3 || now < g.listed) {
    g.listed = now
    g.airports = (w.database?.within(here, 15 * MILE, ['airport', 'heliport']) ?? []).map((f) => f.record as Airport)
    g.towers = w.database?.obstacles(here, 6 * MILE) ?? []
    g.wires = w.database?.lines(here, 4 * MILE) ?? []
    const wide = g.grids[2]?.colours ?? []
    g.sea = wide.filter((x) => x === WATER).length > wide.length / 2
  }
  return g
}
// able is whether there is what synthetic vision needs: a place, the ground there and the pilot's wish.
export const able = (s: Suite, w: World): boolean => !!w.relief && known(w.relief, s.flight.place, 0) !== null

export function eye(s: Suite, x: number, y: number, scale: number): Eye {
  const f = s.flight, [sh, ch] = [Math.sin(f.heading), Math.cos(f.heading)], [sp, cp] = [Math.sin(f.pitch), Math.cos(f.pitch)], [sr, cr] = [Math.sin(f.roll), Math.cos(f.roll)]
  const ahead = [sh * cp, ch * cp, sp], lifted = [-sh * sp, -ch * sp, cp], level = [ch, -sh, 0]
  return { x, y, scale, east: 0, north: 0, up: f.place.altitude, close: CLOSE, ahead, right: level.map((v, i) => v * cr - lifted[i] * sr), above: level.map((v, i) => v * sr + lifted[i] * cr) }
}
function spot(e: Eye, east: number, north: number, up: number): Spot {
  const x = east - e.east, y = north - e.north, z = up - e.up - (x * x + y * y) / (2 * EARTH) // the earth falls away
  return [x * e.right[0] + y * e.right[1] + z * e.right[2], x * e.above[0] + y * e.above[1] + z * e.above[2], x * e.ahead[0] + y * e.ahead[1] + z * e.ahead[2]]
}
const seen = (e: Eye, p: Spot): [number, number] => [e.x + (e.scale * p[0]) / p[2], e.y - (e.scale * p[1]) / p[2]]
function cut(points: readonly Spot[], close: number): Spot[] { // what of a shape lies ahead of the eye
  if (points.every((p) => p[2] >= close)) return [...points]
  const out: Spot[] = []
  points.forEach((a, i) => {
    const b = points[(i + 1) % points.length]
    if (a[2] >= close) out.push(a)
    if (a[2] >= close !== b[2] >= close) { const t = (close - a[2]) / (b[2] - a[2]); out.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, close]) }
  })
  return out
}
function filled(c: Context, e: Eye, points: readonly Spot[], fill: string | null, edge: string | null = null, thick = 1): void {
  const ahead = cut(points, e.close)
  if (ahead.length > 2) shape(c, ahead.map((p) => seen(e, p)), fill, edge, thick)
}

// beneath is the height of the ground as it is drawn under the eye, between the corners of the cell it lies in: null where none is.
function beneath(g: Ground, e: Eye): number | null {
  const grid = g.grids[0]
  if (!grid) return null
  const x = e.east / grid.size - grid.column + SPAN, y = e.north / grid.size - grid.row + SPAN, i = Math.floor(x), j = Math.floor(y), k = j * SIDE + i, u = x - i, v = y - j, h = grid.heights
  if (i < 0 || j < 0 || i >= SIDE - 1 || j >= SIDE - 1 || grid.colours[k] === null) return null
  return (h[k] * (1 - u) + h[k + 1] * u) * (1 - v) + (h[k + SIDE] * (1 - u) + h[k + SIDE + 1] * u) * v
}

export interface Show { headings: boolean; signs: boolean; wide: number; high: number }
// scene is everything outside, in the display's own dots. scale is dots a radian at the middle.
export function scene(c: Context, k: Kit, s: Suite, w: World, x: number, y: number, scale: number, how: Show): Eye {
  const f = s.flight, e = eye(s, x, y, scale), g = refresh(k, w, w.relief!, f.place, s.time)
  ;[e.east, e.north] = flat(g, f.place)
  const foot = beneath(g, e)
  if (foot !== null) { // never under the ground, and low over it the ground is drawn from nearer by, so that it reaches the picture's foot
    e.up = Math.max(e.up, foot + LEAST)
    e.close = clamp((e.up - foot) / 2, 1, CLOSE)
  }
  // the sky, and flat ground or sea to the horizon
  const reach = 1700, dip = Math.sqrt(Math.max(0, 2 * f.place.altitude) / EARTH)
  c.save()
  c.translate(x, y)
  c.rotate(-f.roll)
  const middle = scale * Math.tan(clamp(f.pitch, -1.3, 1.3)), blue = c.createLinearGradient(0, middle - 420, 0, middle)
  blue.addColorStop(0, INK.sky)
  blue.addColorStop(1, INK.haze)
  c.fillStyle = blue
  c.fillRect(-reach, middle - 2 * reach, 2 * reach, 2 * reach + scale * dip)
  c.fillStyle = g.sea ? WATER : '#4e6a36'
  c.fillRect(-reach, middle + scale * dip, 2 * reach, 2 * reach)
  c.restore()
  ground(c, e, g, s, how)
  runways(c, e, g, s)
  things(c, e, g, s, how)
  if (how.signs) signs(c, e, g, s)
  traffic(c, e, g, s, how)
  return e
}
function ground(c: Context, e: Eye, g: Ground, s: Suite, how: Show): void {
  const side = (Math.max(e.x, how.wide - e.x) + 30) / e.scale, tall = (Math.max(e.y, how.high - e.y) + 30) / e.scale, slack = Math.hypot(side, tall), alert = s.danger
  const lit = alert ? (alert.level === 'warning' ? ['#ff1a1a', '#b80000'] : ['#fff200', '#c4b600']) : null
  const at = new Float32Array(SIDE * SIDE * 3)
  c.strokeStyle = 'rgba(20, 24, 10, 0.28)'
  c.lineWidth = 1
  for (let level = 2; level >= 0; level--) {
    const grid = g.grids[level], within = level ? g.grids[level - 1] : null
    if (!grid) continue
    for (let j = 0, k = 0; j < SIDE; j++) for (let i = 0; i < SIDE; i++, k++) {
      const p = spot(e, (grid.column + i - SPAN) * grid.size, (grid.row + j - SPAN) * grid.size, grid.heights[k])
      at[k * 3] = p[0]; at[k * 3 + 1] = p[1]; at[k * 3 + 2] = p[2]
    }
    const hot = new Set<number>()
    if (alert) for (const p of alert.places) { const [x, y] = flat(g, p), i = Math.floor(x / grid.size) - grid.column + SPAN, j = Math.floor(y / grid.size) - grid.row + SPAN; if (i >= 0 && j >= 0 && i < SIDE - 1 && j < SIDE - 1) hot.add(j * SIDE + i) }
    // where the finer grid inside begins, in these cells
    const left = within ? within.column / 4 - 3 - grid.column + SPAN : 0, foot = within ? within.row / 4 - 3 - grid.row + SPAN : 0, hole = within ? 2 * SPAN / 4 : 0
    for (const k of grid.order) {
      const i = k % SIDE, j = (k - i) / SIDE
      if (within && i >= left && i < left + hole && j >= foot && j < foot + hole) continue
      const colour = grid.colours[k]
      if (colour === null || (colour === WATER && g.sea && !hot.size)) continue
      const a = k * 3, b = a + 3, d = (k + SIDE + 1) * 3, f = (k + SIDE) * 3, most = Math.max(at[a + 2], at[b + 2], at[d + 2], at[f + 2])
      if (most < e.close) continue
      const wide = Math.max(most, 0) * slack + grid.size
      if (Math.min(Math.abs(at[a]), Math.abs(at[d])) > wide) continue
      c.fillStyle = lit && hot.has(k) ? lit[(i + j) % 2] : colour
      if (Math.min(at[a + 2], at[b + 2], at[d + 2], at[f + 2]) >= e.close) {
        c.beginPath()
        c.moveTo(e.x + (e.scale * at[a]) / at[a + 2], e.y - (e.scale * at[a + 1]) / at[a + 2])
        c.lineTo(e.x + (e.scale * at[b]) / at[b + 2], e.y - (e.scale * at[b + 1]) / at[b + 2])
        c.lineTo(e.x + (e.scale * at[d]) / at[d + 2], e.y - (e.scale * at[d + 1]) / at[d + 2])
        c.lineTo(e.x + (e.scale * at[f]) / at[f + 2], e.y - (e.scale * at[f + 1]) / at[f + 2])
        c.closePath()
        c.fill()
        if (level < 2 && most < 9000 * 4 ** level) c.stroke() // the lines over it, in the ground's own order
      } else {
        const part = cut([[at[a], at[a + 1], at[a + 2]], [at[b], at[b + 1], at[b + 2]], [at[d], at[d + 1], at[d + 2]], [at[f], at[f + 1], at[f + 2]]], e.close)
        if (part.length < 3) continue
        c.beginPath()
        part.forEach((p, n) => { const [x, y] = seen(e, p); if (n) c.lineTo(x, y); else c.moveTo(x, y) })
        c.fill()
      }
    }
  }
}
// tarmac is a runway: white where it lies within 45 degrees of the nose, else grey; numbered and lined when near, and boxed when an approach leads to it (4-19).
function runways(c: Context, e: Eye, g: Ground, s: Suite): void {
  const chosen = s.source === 'gps' || s.navigator.plan.approach ? final(s.navigator.plan) : null
  for (const a of [...g.airports].reverse()) for (const r of a.runways) tarmac(c, e, g, s, r, !!chosen && a.identifier === s.navigator.plan.destination?.identifier && r.ends.some((x) => x.name === chosen.name))
}
function tarmac(c: Context, e: Eye, g: Ground, s: Suite, r: Runway, chosen: boolean): void {
  const [a, b] = r.ends.map((x) => [...flat(g, x.place), x.place.altitude + 1.5]) as [number[], number[]], far = Math.hypot((a[0] + b[0]) / 2 - e.east, (a[1] + b[1]) / 2 - e.north)
  if (far > 15 * MILE) return
  const long = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, x = (b[0] - a[0]) / long, y = (b[1] - a[1]) / long, bearing = Math.atan2(x, y), turn = Math.abs(signed(bearing - s.flight.heading)), half = Math.max(r.width, 20) / 2
  const on = (along: number, across: number, lift = 0): Spot => spot(e, a[0] + x * along + y * across, a[1] + y * along - x * across, a[2] + ((b[2] - a[2]) * along) / long + lift)
  const aligned = turn < 45 * D || turn > 135 * D
  if (chosen) filled(c, e, [on(-90, -half - 45), on(-90, half + 45), on(long + 90, half + 45), on(long + 90, -half - 45)], null, INK.white, 2)
  filled(c, e, [on(0, -half), on(0, half), on(long, half), on(long, -half)], chosen ? '#4a4d52' : aligned ? '#5b5e63' : '#4c4f52', aligned ? INK.white : '#9aa0a6', chosen ? 2.4 : 1.4)
  if (far > 5000) return
  for (let m = 330; m < long - 330; m += 110) filled(c, e, [on(m, -1), on(m, 1), on(m + 60, 1), on(m + 60, -1)], INK.white)
  const first = turn < Math.PI / 2, own = r.ends[first ? 0 : 1], middle = on(first ? 130 : long - 130, 0)
  if (middle[2] > CLOSE * 2 && middle[2] < 3500) { const [u, v] = seen(e, middle), size = clamp((e.scale * half * 1.3) / middle[2], 0, 60); if (size > 7) write(c, own.name, u, v, size, INK.white, 'center', 700) }
}
// things is the obstacles and the power lines, in the colours they have on the map.
function things(c: Context, e: Eye, g: Ground, s: Suite, how: Show): void {
  const bands = near(s.profile.rotor), high = s.flight.place.altitude, hot = s.danger?.level === 'warning' ? INK.red : INK.yellow
  const colour = (top: number, set: readonly { above: number; colour: string }[]) => set.find((b) => top - high >= b.above)?.colour ?? null
  const warned = (p: Place) => s.alerts.some((a) => a.threat !== 'terrain' && a.place && Math.abs(a.place.latitude - p.latitude) < 2e-5 && Math.abs(a.place.longitude - p.longitude) < 2e-5)
  if (s.profile.rotor) for (const l of g.wires) { // drawn for a helicopter alone
    let last: Spot | null = null
    for (const p of l.places) {
      const ink = colour(p.altitude, bands.lines), at = spot(e, ...flat(g, p), p.altitude)
      if (ink && last && last[2] > CLOSE && at[2] > CLOSE) line(c, [seen(e, last), seen(e, at)], ink, 1.6)
      if (ink && at[2] > CLOSE && at[2] < 6000) { const low = spot(e, ...flat(g, p), p.altitude - 30); if (low[2] > CLOSE) line(c, [seen(e, low), seen(e, at)], ink, 2.4) }
      last = at
    }
  }
  for (const o of g.towers) {
    const danger = warned(o.place), ink = danger ? hot : colour(o.place.altitude, bands.obstacles)
    if (!ink) continue
    const top = spot(e, ...flat(g, o.place), o.place.altitude), low = spot(e, ...flat(g, o.place), o.place.altitude - o.height)
    if (top[2] < 60 || low[2] < 60) continue
    const [x, y] = seen(e, top), [u, v] = seen(e, low)
    if (x < -60 || x > how.wide + 60 || y > how.high) continue
    const wide = clamp((e.scale * o.height * 0.16) / top[2], 1.6, 30)
    if (o.kind === 'turbine') { line(c, [[u, v], [x, y]], ink, wide * 0.6); for (const n of [90, 210, 330]) line(c, [[x, y], [x + Math.cos(n * D) * wide * 2.6, y - Math.sin(n * D) * wide * 2.6]], ink, wide * 0.55) } else shape(c, [[u - wide, v], [x - wide * 0.25, y], [x + wide * 0.25, y], [u + wide, v]], ink, INK.black, 0.8)
    if (o.lit) for (const n of [30, 90, 150]) line(c, [[x + Math.cos(n * D) * wide, y - Math.sin(n * D) * wide], [x + Math.cos(n * D) * wide * 2, y - Math.sin(n * D) * wide * 2]], ink, 1.4)
  }
}
// signs stand over the airports: a bare frame from 15 NM, its name in it from 8, and none from 4.5 (4-20).
function signs(c: Context, e: Eye, g: Ground, s: Suite): void {
  const plan = s.navigator.plan
  for (const a of [...g.airports].reverse()) {
    if (a.kind === 'heliport' || (a.private && a.identifier !== plan.origin?.identifier && a.identifier !== plan.destination?.identifier)) continue
    const p = spot(e, ...flat(g, a.place), a.place.altitude), far = Math.hypot(p[0], p[1], p[2]) / MILE
    if (p[2] < 500 || far > 15 || far < 4.5) continue
    const [x, y] = seen(e, p), named = far < 8, wide = named ? width(c, a.identifier, 17, 600) + 12 : 34, top = y - 46
    line(c, [[x, y], [x, top]], '#c9d3de', 2)
    box(c, x - wide / 2, top - 22, wide, 22, 3, 'rgba(60, 84, 120, 0.55)', '#d7e0ea', 1.8)
    if (named) write(c, a.identifier, x, top - 11, 17, INK.white, 'center', 600)
  }
}
function traffic(c: Context, e: Eye, g: Ground, s: Suite, how: Show): void { // a yellow disc for an advisory and a white diamond for what is near (4-19)
  for (const t of [...s.contacts].reverse()) {
    if (t.height === null || t.level === 'other') continue
    const p = spot(e, ...flat(g, t.place), s.flight.place.altitude + t.height)
    if (p[2] < CLOSE) continue
    const [x, y] = seen(e, p), r = clamp(16000 / Math.max(t.distance, 400), 6, 22)
    if (x < 0 || x > how.wide || y < 0 || y > how.high) continue
    if (t.level === 'advisory') { c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = INK.yellow; c.fill(); c.strokeStyle = INK.black; c.lineWidth = 1; c.stroke() } else shape(c, [[x, y - r], [x + r, y], [x, y + r], [x - r, y]], INK.white, INK.black, 1)
  }
}
// marker is where the aircraft is going, over the ground and up or down; null too slow to say (4-16).
export function marker(s: Suite): { across: number; up: number } | null {
  const f = s.flight
  return f.speed < 30 * KNOT ? null : { across: signed(f.track - f.heading), up: Math.atan2(f.climb, f.speed) }
}
export const FIELD = (wide: number, scale: number): number => 2 * Math.atan(wide / 2 / scale) // how wide the picture looks
