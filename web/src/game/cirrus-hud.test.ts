// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { SR22 } from './cirrus'
import { AMBER, draw, FIELD, LEGIBLE, outside, ROSE, sight, TAPES, type Sight } from './cirrus-hud'
import { lacks } from './edge'
import { Database, type Airport } from './garmin/database'
import { D, FOOT, INCH, KNOT, MILE, MINUTE } from './garmin/draw'
import midway from './garmin/midway.json'
import { ahead } from './garmin/path'
import { read } from './garmin/records'
import { fresh, type Director } from './perspective/director'
import type { Face } from './perspective/primary'
import { flight } from './perspective/testing'
import type { Unit, World } from './perspective/unit'
import { enlarged } from './seat'
import { tangents, type Attitude, type Flight, type Pen, type Vector } from './station'

const DOT = FIELD.top / 450

// toward is a direction by its bearing and how far above the level, degrees, x east, y up and z south.
const toward = (bearing: number, up: number): Vector => ({ x: Math.sin(bearing * D) * Math.cos(up * D), y: Math.sin(up * D), z: -Math.cos(bearing * D) * Math.cos(up * D) })
function facing(heading: number, pitch = 0, roll = 0): Attitude {
  const flat = toward(heading + 90, 0), over = toward(heading, pitch + 90), c = Math.cos(roll * D), s = Math.sin(roll * D)
  const mix = (a: number, b: number): Vector => ({ x: flat.x * a + over.x * b, y: flat.y * a + over.y * b, z: flat.z * a + over.z * b })
  return { forward: toward(heading, pitch), right: mix(c, -s), up: mix(s, c) }
}
const face = (o: Partial<Face> = {}): Face => ({
  flight: flight({ heading: 73 * D, track: 73 * D }), profile: SR22, variation: 10 * D, altitude: 3000 * FOOT, setting: { pressure: 29.92 * INCH, standard: false, hectopascals: false, preview: null },
  chosen: { heading: 90 * D, altitude: null, near: 99 }, asked: { heading: 99, course: 99 }, director: fresh(), trim: null, armed: [], course: null, glide: null, descent: null, to: null, pointers: [null, null],
  minimums: null, bugs: new Set(['Vy', 'Vglide']), settings: { wind: 2, attack: 'automatic', rose: 'dial', celsius: false, metric: false }, attack: 0.3, marker: null,
  radio: { name: 'COM1', frequency: '126.200', receiving: false, mode: 'ALT', code: '1200' }, timer: 0, messages: null, alerts: [], cries: [], notes: [], keys: [], time: 100.2, ...o,
})
const flown = (o: Partial<Director>): Director => Object.assign(fresh(), { on: true, time: 100 }, o)
const about = (o: Partial<Sight> = {}): Sight => ({ body: facing(73), path: toward(73, 0), push: 0, speed: 100 * KNOT, runways: [], airports: [], traffic: [], ...o })

interface Drawn { lines: { from: [number, number]; to: [number, number]; colour?: string }[]; rings: [number, number, number][]; dots: { x: number; y: number; colour?: string }[]; words: { words: string; x: number; y: number; colour?: string }[] }
// drawn is all of it, in dots from the picture's middle, x right and y down.
function drawn(f: Face, s: Sight, scale = 1): Drawn {
  const out: Drawn = { lines: [], rings: [], dots: [], words: [] }
  let colour: string | undefined
  const finite = (...v: number[]) => { for (const n of v) if (!Number.isFinite(n)) throw new Error('drawn nowhere') }
  const pen: Pen = {
    line: (a, b, c, d) => { finite(a, b, c, d); out.lines.push({ from: [a / DOT, -b / DOT], to: [c / DOT, -d / DOT], colour }) },
    path: (points) => { for (let k = 2; k < points.length; k += 2) pen.line(points[k - 2], points[k - 1], points[k], points[k + 1]) },
    ring: (x, y, radius) => { finite(x, y); out.rings.push([x / DOT, -y / DOT, radius / DOT]) },
    dot: (x, y) => { finite(x, y); out.dots.push({ x: x / DOT, y: -y / DOT, colour }) },
    text: (words, x, y) => { finite(x, y); out.words.push({ words, x: x / DOT, y: -y / DOT, colour }) },
    ink: (c) => { colour = c },
  }
  draw(pen, f, s, scale)
  expect(colour).toBeUndefined() // the display's own again at the end
  return out
}
const said = (d: Drawn) => d.words.map((w) => w.words)
const place = (body: Attitude, way: Vector, scale: number): [number, number] => { const t = tangents(body, way); return [t.x / scale / DOT, -t.y / scale / DOT] }
const near = (a: readonly number[], b: readonly number[], room = 0.6) => a.every((v, i) => Math.abs(v - b[i]) < room)
const marker = (d: Drawn): Spot | undefined => d.rings.find(([, , radius]) => Math.abs(radius - 9) < 0.01)?.slice(0, 2) as Spot | undefined
type Spot = [number, number]

describe('what lies on the world', () => {
  it('names no airfield over the compass, whose figures the name would cover', () => {
    const named = (below: number) => { const field = toward(74, -below), d = drawn(face(), about({ airports: [{ name: 'PMDY', toward: field }] }), 1); return { at: place(facing(73), field, 1), said: said(d).includes('PMDY') } }
    const seen = Array.from({ length: 40 }, (_, k) => named(k)), over = ({ at }: { at: [number, number] }) => Math.hypot(at[0], at[1] - ROSE.middle) < ROSE.radius + 10
    expect(seen.filter((s) => over(s)).length).toBeGreaterThan(3)
    for (const s of seen) if (over(s)) expect(s.said, String(s.at)).toBe(false)
    expect(seen.filter((s) => s.said).length).toBeGreaterThan(10)
  })
  it('names an airfield clear of the horizon, from far off to near, at any bank', () => {
    const WIDE = 36, TALL = 15 // dots, four letters
    for (const roll of [0, 25, -40, 90, 135, 180]) for (const below of [0.5, 1, 2, 2.5, 3, 4, 6]) for (const at of [70, 71.5, 73, 78]) {
      const body = facing(73, 0, roll), d = drawn(face({ flight: flight({ heading: 73 * D, pitch: 0, roll: roll * D }) }), about({ body, airports: [{ name: 'PMDY', toward: toward(at, -below) }] }), 1)
      const name = d.words.find((w) => w.words === 'PMDY')
      if (Math.abs(roll) < 90) expect(name, `${roll} ${below} ${at}`).toBeDefined()
      if (!name) continue // over a tape or the compass
      const c = Math.cos(roll * D), n = Math.sin(roll * D), over = -(name.y * c + name.x * n)
      expect(over, `${roll} ${below} ${at}`).toBeGreaterThan((WIDE * Math.abs(n) + TALL * Math.abs(c)) / 2)
    }
  })
  it('stands where the world does, however it is turned and zoomed', () => {
    for (const [pitch, roll] of [[0, 0], [6, 20], [-12, -40], [3, 170]]) for (const scale of [1, 0.4, 1.3]) {
      const body = facing(73, pitch, roll), path = toward(75, pitch - 3), field = toward(66, -2)
      const d = drawn(face({ flight: flight({ heading: 73 * D, pitch: pitch * D, roll: roll * D }) }), about({ body, path, airports: [{ name: 'PMDY', toward: field }] }), scale)
      const at = place(body, path, scale)
      if (Math.abs(at[0]) < 190 && Math.abs(at[1]) < 210) expect(near(marker(d)!, at)).toBe(true)
      const sign = place(body, field, scale)
      if (Math.abs(sign[0]) < 200 && sign[1] < 200) expect(d.lines.some((l) => near(l.from, sign))).toBe(true)
      // the horizon passes through every place on the level
      const [a, b] = [place(body, toward(68, 0), scale), place(body, toward(78, 0), scale)], long = d.lines.filter((l) => Math.hypot(l.to[0] - l.from[0], l.to[1] - l.from[1]) > 300 && Math.abs(l.to[0] - l.from[0]) > 1) // the tapes' edges stand upright
      expect(long.length).toBeGreaterThan(0)
      for (const l of long) for (const p of [a, b]) {
        const dx = l.to[0] - l.from[0], dy = l.to[1] - l.from[1]
        expect(Math.abs((p[0] - l.from[0]) * dy - (p[1] - l.from[1]) * dx) / Math.hypot(dx, dy)).toBeLessThan(0.6)
      }
    }
  })
  it('draws the horizon between the tapes, level with the world, and no wider', () => {
    for (const roll of [0, 25, -60, 90]) {
      const d = drawn(face({ flight: flight({ roll: roll * D, heading: 73 * D }) }), about({ body: facing(73, 0, roll) }))
      const c = Math.cos(roll * D), n = Math.sin(roll * D)
      const along = d.lines.filter((l) => [l.from, l.to].every(([x, y]) => Math.abs(x * n + y * c) < 0.6) && Math.hypot(l.to[0] - l.from[0], l.to[1] - l.from[1]) > 100)
      expect(along.length, String(roll)).toBe(1)
      const ends = [along[0].from, along[0].to].map(([x, y]) => x * c - y * n).sort((a, b) => a - b)
      expect(near(ends, [-190, 190]), `${roll}: ${ends}`).toBe(true)
    }
  })
  it('writes no headings along the horizon', () => {
    const d = drawn(face(), about())
    expect(d.words.filter((w) => Math.abs(w.y) < 60 && !TAPES.some((r) => w.x > r.left - 40 && w.x < r.right + 40))).toEqual([])
  })
  it('leaves the tapes clear', () => {
    for (const roll of [0, 25, -60]) for (const l of drawn(face({ flight: flight({ roll: roll * D, heading: 73 * D }) }), about({ body: facing(73, 0, roll) })).lines) {
      if (Math.hypot(l.to[0] - l.from[0], l.to[1] - l.from[1]) < 300 || Math.abs(l.from[0] - l.to[0]) < 1) continue
      for (let k = 0; k <= 50; k++) {
        const x = l.from[0] + ((l.to[0] - l.from[0]) * k) / 50, y = l.from[1] + ((l.to[1] - l.from[1]) * k) / 50
        for (const r of TAPES) expect(x > r.left + 0.1 && x < r.right - 0.1 && y > r.top + 0.1 && y < r.bottom - 0.1).toBe(false)
      }
    }
    expect(outside([-10, 0], [10, 0], [{ left: -2, right: 3, top: -1, bottom: 1 }])).toEqual([[[-10, 0], [-2, 0]], [[3, 0], [10, 0]]])
    expect(outside([-10, 5], [10, 5], [{ left: -2, right: 3, top: -1, bottom: 1 }])).toEqual([[[-10, 5], [10, 5]]])
  })
  it('draws a runway round the pilot as far as it lies ahead', () => {
    const strip = [[-400, -20], [-400, 20], [900, 20], [900, -20]].map(([far, right]) => ({ x: Math.sin(73 * D) * far + Math.cos(73 * D) * right, y: -30, z: -Math.cos(73 * D) * far + Math.sin(73 * D) * right }))
    const d = drawn(face(), about({ runways: [strip] })), end = strip.slice(2).map((v) => place(facing(73), v, 1))
    expect(d.lines.some((l) => near(l.from, end[0]) && near(l.to, end[1]))).toBe(true)
    // and its sides, from there back under the nose
    for (const e of end) expect(d.lines.some((l) => (near(l.from, e) || near(l.to, e)) && Math.hypot(l.to[0] - l.from[0], l.to[1] - l.from[1]) > 60)).toBe(true)
  })
  it('flashes the flight path held at the edge, and shows none standing still', () => {
    const away = about({ path: toward(110, 0) })
    expect(marker(drawn(face({ time: 100.2 }), away))![0]).toBeCloseTo(190)
    expect(marker(drawn(face({ time: 100.7 }), away))).toBeUndefined()
    expect(marker(drawn(face(), about({ speed: 5 })))).toBeUndefined()
  })
  it('shows traffic that comes too near in amber, with its height and which way it goes', () => {
    const d = drawn(face({ cries: [{ words: 'TRAFFIC', level: 'caution', since: 0 }] }), about({ traffic: [{ toward: toward(70, -3), level: 'advisory', height: -300 * FOOT, trend: 1 }, { toward: toward(78, 3), level: 'other', height: 400 * FOOT, trend: 0 }] }))
    expect(d.dots).toEqual([expect.objectContaining({ colour: AMBER })])
    expect(d.words).toContainEqual(expect.objectContaining({ words: '–03', colour: AMBER }))
    expect(d.words).toContainEqual(expect.objectContaining({ words: '+04', colour: undefined }))
    expect(d.words).toContainEqual(expect.objectContaining({ words: 'TRAFFIC', colour: AMBER }))
  })
})

describe('the figures', () => {
  it('are the flight display\'s, and stay put at every zoom', () => {
    const f = face({
      flight: flight({ heading: 73 * D, airspeed: 108 * KNOT, speed: 117 * KNOT, climb: 480 * MINUTE, wind: { from: 110 * D, speed: 14 * KNOT } }), altitude: 5496 * FOOT, chosen: { heading: 90 * D, altitude: 6500 * FOOT, near: 99 },
      director: flown({ autopilot: true, damper: true, lateral: 'HDG', vertical: 'VS', climb: 500 * MINUTE, waiting: 'GPS' }), armed: ['ALTS'], to: { name: 'PMDY', direct: true, distance: 4.12 * MILE, time: 127 },
      course: { source: 'GPS', course: 60 * D, across: 0, scale: MILE, label: 'LNAV', from: false, held: null }, minimums: { altitude: 4000 * FOOT, kind: 'BARO' },
    })
    const one = drawn(f, about()), words = said(one)
    for (const each of ['108', 'GS 117', '5500', '6500', '+500', '29.92 IN', 'HDG', 'AP  YD', 'VS  +500', 'GPS  ALTS', '063°', 'GPS  LNAV', 'PMDY  4.1 NM', '02:07', '14', 'MIN 4000', 'Y']) expect(words).toContain(each)
    const kept = (d: Drawn) => d.words.filter((w) => ['108', 'GS 117', 'HDG', '063°', 'PMDY  4.1 NM'].includes(w.words))
    expect(kept(drawn(f, about(), 0.4))).toEqual(kept(one))
  })
  it('say so when the autopilot goes, the trim fails and a glidepath is lost', () => {
    const d = drawn(face({ director: Object.assign(fresh(), { time: 100, notice: { what: 'both', automatic: true, time: 99 } }), trim: 'PTRM', glide: { kind: 'GP', deviation: null } }), about())
    for (const words of ['AP', 'PTRM', 'NO GP']) expect(d.words).toContainEqual(expect.objectContaining({ words, colour: AMBER }))
  })
  it('put the glidepath and the course on the side they lie', () => {
    const diamond = (deviation: number) => drawn(face({ glide: { kind: 'GP', deviation } }), about()).lines.filter((l) => Math.abs(l.from[0] - 216) < 0.01 && Math.abs(l.to[0] - 223) < 0.01)[0].from[1] + 9
    expect(diamond(0.5)).toBeCloseTo(34) // the aircraft above it, so it lies below
    expect(diamond(-0.5)).toBeCloseTo(-34)
    const bar = (across: number, course: number) => drawn(face({ course: { source: 'GPS', course: course * D, across, scale: 100, label: 'LNAV', from: false, held: null } }), about()).lines.filter((l) => Math.abs(l.from[1] - 383) < 0.01 && Math.abs(l.to[1] - 409) < 0.01)[0].from[0] - 1.5
    expect(bar(50, 63)).toBeCloseTo(-26) // right of it, so it lies to the left
    expect(bar(50, 243)).toBeCloseTo(26) // and to the right on the way back
  })
  it('bar the speed under the stall at the flap it has', () => {
    const top = (flap: number) => Math.min(...drawn(face({ flight: flight({ heading: 73 * D, airspeed: 80 * KNOT, flap }) }), about()).lines.filter((l) => Math.abs(l.from[0] + 238) < 0.01 && Math.abs(l.to[0] + 231) < 0.01).map((l) => l.to[1]))
    expect(top(0)).toBeCloseTo((80 - SR22.tape.slowest) * 4)
    expect(top(1)).toBeCloseTo((80 - SR22.tape.white[0]) * 4)
  })
  it('are drawn in every attitude', () => {
    for (let pitch = -90; pitch <= 90; pitch += 15) for (let roll = -180; roll <= 180; roll += 30) for (const scale of [0.4, 1.3]) {
      const body = facing(73, pitch, roll)
      expect(said(drawn(face({ flight: flight({ heading: 73 * D, pitch: pitch * D, roll: roll * D }), director: flown({ autopilot: true }) }), about({ body, path: body.forward }), scale))).toContain('063°')
    }
  })
})

describe('in the game', () => {
  it('fills the forward view\'s height whatever its size and zoom', () => {
    for (const high of [400, 900, 1440]) for (const field of [15, 60, 75]) {
      const focal = high / 2 / Math.tan((field * D) / 2)
      expect(enlarged({ field: FIELD, legible: LEGIBLE, draw: () => {} }, high, focal) * FIELD.top * focal).toBeCloseTo(high / 2)
    }
  })
  it('leaves the edge what it does not show itself', () => {
    for (const kind of ['sr22', 'sr22t']) expect([lacks(kind, 'climb'), lacks(kind, 'autopilot'), lacks(kind, 'peak')]).toEqual([false, false, true])
  })
  it('lays Midway\'s runway and its sign where they are', async () => {
    const database = new Database(read(midway as Parameters<typeof read>[0])), field = { latitude: 28.2015 * D, longitude: -177.3813 * D, altitude: 0 }
    await database.load(field)
    const airport = database.within(field, 5 * MILE, ['airport'])[0].record as Airport, end = airport.runways.flatMap((r) => r.ends).find((e) => e.name === '06')!
    const unit = { navigator: { plan: { approach: null, destination: null } }, contacts: [] } as unknown as Unit, world = { database } as unknown as World
    const from = (miles: number, high: number, o: Partial<Flight> = {}) => {
      const at = ahead(end.place, end.bearing, -miles * MILE)
      return sight({ position: { latitude: at.latitude / D, longitude: at.longitude / D, altitude: end.place.altitude + high }, body: facing(end.bearing / D), path: null, acceleration: 0, groundspeed: 40, grounded: false, radar: high, contacts: [], ...o } as Flight, unit, world)
    }
    const s = from(1, 97), [strip] = s.runways
    expect(s.airports).toEqual([])
    expect(strip).toHaveLength(4)
    const seen = strip.map((v) => place(s.body, v, 1))
    for (const [x, y] of seen) { // dead ahead, and under the horizon
      expect(Math.abs(x)).toBeLessThan(12)
      expect(y).toBeGreaterThan(10)
      expect(y).toBeLessThan(45)
    }
    expect(Math.max(...seen.map(([, y]) => y))).toBeCloseTo((97 - 1.4) / 1852 / DOT, 0) // the near end, 3 degrees down: level is Midway's own, from which the ground a mile further out has fallen 1.4 m more
    expect(from(1, 10).runways).toEqual([])
    expect(from(1, 97, { grounded: true }).runways).toEqual([])
    const away = from(9, 900)
    expect(away.runways).toEqual([])
    expect(away.airports.map((a) => a.name)).toEqual([airport.identifier])
  })
})
