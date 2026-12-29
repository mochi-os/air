// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

import { figures, lacks } from './edge'
import { STATE } from './flight'
import { D, FOOT, KNOT, MILE, MINUTE } from './garmin/draw'
import { ahead, turned } from './garmin/path'
import { AMBER, draw, FIELD, fresh, glide, HOVERING, LEGIBLE, reach, reached, RED, ringed, ROOMS, sight, watch, type Sight } from './h125-hud'
import { H125 } from './h125-profile'
import * as systems from './h125-systems'
import { core, flying, type Core } from './h125-testing'
import { begin, type Suite } from './retrofit/suite'
import { enlarged } from './seat'
import { tangents, type Attitude, type Flight, type Pen, type Vector } from './station'

const DOT = FIELD.top / 450
type Spot = [number, number]

// toward is a direction by its bearing and how far above the level, degrees, x east, y up and z south.
const toward = (bearing: number, up: number): Vector => ({ x: Math.sin(bearing * D) * Math.cos(up * D), y: Math.sin(up * D), z: -Math.cos(bearing * D) * Math.cos(up * D) })
function facing(heading: number, pitch = 0, roll = 0): Attitude {
  const flat = toward(heading + 90, 0), over = toward(heading, pitch + 90), c = Math.cos(roll * D), s = Math.sin(roll * D)
  const mix = (a: number, b: number): Vector => ({ x: flat.x * a + over.x * b, y: flat.y * a + over.y * b, z: flat.z * a + over.z * b })
  return { forward: toward(heading, pitch), right: mix(c, -s), up: mix(s, c) }
}
const about = (o: Partial<Sight> = {}): Sight => ({
  body: facing(73, (o.pitch ?? 0) / D, (o.roll ?? 0) / D), pitch: 0, roll: 0, heading: 64 * D, chosen: 74 * D, path: toward(73, 0), airspeed: 118 * KNOT, never: 151, over: 109 * KNOT, altitude: 1236 * FOOT, height: 1183 * FOOT, climb: 0,
  wind: { from: 40 * D, speed: 14 * KNOT }, first: 7.6, torque: 74.4, rotor: 386, changing: 0, fuel: { mass: 285, low: false, time: 6370, range: 208 * MILE }, hovering: false, drift: { ahead: 0, right: 0 }, going: { ahead: 0, right: 0 },
  ring: null, pedals: 0.56, next: null, silent: '', glide: null, time: 100.2, ...o,
})
const out = (o: Partial<Sight> = {}): Sight => about({ silent: 'ENGINE OUT', never: 122, climb: -2100 * MINUTE, glide: { far: 88, slow: 48, reach: 0.62 * MILE, edge: Array.from({ length: 49 }, (_, i) => toward(73 + (i - 24) * 3, -14)) }, ...o })

interface Drawn { fills: { points: Spot[]; colour?: string }[]; lines: { from: Spot; to: Spot; colour?: string }[]; rings: [number, number, number][]; words: { words: string; x: number; y: number; size: number; align: string; colour?: string }[] }
// drawn is all of it, in dots from the picture's middle, x right and y down.
function drawn(s: Sight, scale = 1): Drawn {
  const all: Drawn = { fills: [], lines: [], rings: [], words: [] }
  let colour: string | undefined
  const finite = (...v: number[]) => { for (const n of v) if (!Number.isFinite(n)) throw new Error('drawn nowhere') }
  const spots = (p: readonly number[]) => Array.from({ length: p.length / 2 }, (_, i): Spot => [p[2 * i] / DOT, -p[2 * i + 1] / DOT])
  const pen: Pen = {
    line: (a, b, c, d) => pen.path([a, b, c, d]),
    fill: (p) => { finite(...p); all.fills.push({ points: spots(p), colour }) },
    path: (p) => {
      finite(...p)
      const points = spots(p)
      for (let k = 1; k < points.length; k++) all.lines.push({ from: points[k - 1], to: points[k], colour })
    },
    ring: (x, y, radius) => { finite(x, y); all.rings.push([x / DOT, -y / DOT, radius / DOT]) },
    dot: (x, y) => finite(x, y),
    text: (words, x, y, size, align) => { finite(x, y, size); all.words.push({ words, x: x / DOT, y: -y / DOT, size: size / DOT, align, colour }) },
    ink: (c) => { colour = c },
  }
  draw(pen, s, scale)
  expect(colour).toBeUndefined() // the display's own again at the end
  return all
}
const said = (d: Drawn) => d.words.map((w) => w.words)
const word = (d: Drawn, words: string) => d.words.find((w) => w.words === words)
const place = (body: Attitude, way: Vector, scale = 1): Spot => { const t = tangents(body, way); return [t.x / scale / DOT, -t.y / scale / DOT] }
const near = (a: readonly number[], b: readonly number[], room = 0.6) => a.every((v, i) => Math.abs(v - b[i]) < room)
const marker = (d: Drawn) => d.rings.find(([, , radius]) => Math.abs(radius - 9.5) < 0.01)?.slice(0, 2) as Spot | undefined
const heading = (d: Drawn) => d.lines.filter((l) => Math.hypot(l.to[0] - l.from[0], l.to[1] - l.from[1]) > 60 && Math.abs(l.to[0] - l.from[0]) > 1)

describe('what is always there', () => {
  it('gives each figure as it is flown', () => {
    const d = drawn(about()), words = said(d)
    for (const each of ['118', 'GS 109', 'VNE 151', '1240', 'R 1180', '7.6', 'TRQ 74%', '386', 'FUEL 285 KG', 'TIME 1:46', 'RANGE 208 NM', '14', '060', '070', '080']) expect(words, each).toContain(each)
    expect(said(drawn(about({ climb: 480 * MINUTE })))).toContain('+480')
    expect(said(drawn(about({ climb: -30 * MINUTE }))).some((w) => /^[+-]\d/.test(w))).toBe(false)
    expect(d.words.every((w) => w.colour === undefined)).toBe(true)
  })
  it('stays put however the view is zoomed', () => {
    const kept = (scale: number) => drawn(about({ next: null }), scale).words.filter((w) => !['10', '20', '30'].includes(w.words)).map((w) => [w.words, w.x, w.y])
    expect(kept(0.4)).toEqual(kept(1))
  })
  it('colours what is near or past its limit', () => {
    const colour = (o: Partial<Sight>, words: string) => { const w = word(drawn(about(o)), words); expect(w, words).toBeDefined(); return w!.colour }
    expect([colour({ first: 9.2 }, '9.2'), colour({ first: 9.5 }, '9.5'), colour({ first: 10.2 }, '10.2')]).toEqual([undefined, AMBER, RED])
    expect([colour({ rotor: 380 }, '380'), colour({ rotor: 365 }, '365'), colour({ rotor: 312 }, '312'), colour({ rotor: 433 }, '433')]).toEqual([undefined, AMBER, RED, RED])
    expect([colour({ airspeed: 153 * KNOT }, '153'), colour({ airspeed: 150 * KNOT }, '150')]).toEqual([RED, undefined])
    expect(colour({ fuel: { mass: 40, low: true, time: 900, range: null } }, 'FUEL 40 KG')).toBe(AMBER)
    // and a rotor standing still on the ground is no fault
    expect(colour({ rotor: 0, torque: 0, height: 1, hovering: true }, '0')).toBeUndefined()
  })
  it('fills the limit\'s bar as far as it reads, and the rotor\'s band', () => {
    const bar = (first: number) => { const f = drawn(about({ first })).fills.find((p) => p.points.every(([x]) => Math.abs(x + 442) < 6)); return f && Math.min(...f.points.map(([, y]) => y)) }
    expect(bar(10)).toBeCloseTo(110 - (260 * 10) / 11)
    expect(bar(5)).toBeCloseTo(110 - (260 * 5) / 11)
    expect(bar(0)).toBeUndefined()
    const band = (s: Sight) => drawn(s).fills.find((p) => p.points.every(([x]) => Math.abs(x + 366) < 5))!.points.map(([, y]) => 300 + ((110 - y) * 140) / 260)
    expect([Math.min(...band(out())), Math.max(...band(out()))].map(Math.round)).toEqual([320, 430])
    expect(Math.max(...band(about()))).toBeLessThan(410)
  })
  it('points the wind the way it blows', () => {
    const tip = (from: number) => { const d = drawn(about({ wind: { from: from * D, speed: 9 * KNOT } })), arrow = d.lines.filter((l) => Math.hypot(l.from[0] - 404, l.from[1] - 222) < 26 && Math.hypot(l.to[0] - l.from[0], l.to[1] - l.from[1]) > 40)[0]; return [Math.sign(Math.round(arrow.to[0] - arrow.from[0])), Math.sign(Math.round(arrow.to[1] - arrow.from[1]))] }
    expect(tip(0)).toEqual([0, 1]) // on the nose: down the picture
    expect(tip(90)).toEqual([-1, 0]) // from the right: to the left
    expect(said(drawn(about({ wind: { from: 0, speed: 0.2 } })))).not.toContain('WIND')
  })
  it('holds the selected heading at the scale\'s end, on its side', () => {
    const at = (chosen: number) => { const { points } = drawn(about({ heading: 350 * D, chosen: chosen * D })).fills.find((p) => p.points.every(([, y]) => y > -394 && y < -381))!; return points.reduce((a, [x]) => a + x, 0) / points.length }
    expect(at(355)).toBeCloseTo(5 * 8.3)
    expect(at(120)).toBeCloseTo(24 * 8.3)
    expect(at(200)).toBeCloseTo(-24 * 8.3)
  })
  it('keeps its words off one another, and all of it on the picture', () => {
    const next = { name: 'PMDY', toward: toward(80, -1), distance: 4.2 * MILE, time: 127 }, long: Partial<Sight> = { torque: 104, first: 10.4, altitude: 12340 * FOOT, height: 990 * FOOT, climb: -2980 * MINUTE, fuel: { mass: 425, low: false, time: 11400, range: 388 * MILE } }
    for (const s of [about({ ...long, next }), out(long), about({ ...long, hovering: true, ring: [5, 15] }), out({ ...long, glide: { ...out().glide!, reach: 12.3 * MILE } })]) {
      const boxes = drawn(s).words.map((w) => { const wide = w.words.length * w.size * 0.55, left = w.align === 'left' ? w.x : w.align === 'right' ? w.x - wide : w.x - wide / 2; return { words: w.words, left, right: left + wide, top: w.y - w.size * 0.4, bottom: w.y + w.size * 0.4 } })
      for (const a of boxes) {
        expect(a.left > -500 && a.right < 500 && a.top > -440 && a.bottom < 440, a.words).toBe(true)
        for (const b of boxes) if (a !== b) expect(a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom, `${a.words} on ${b.words}`).toBe(false)
      }
    }
  })
  it('is drawn in every attitude', () => {
    for (let pitch = -90; pitch <= 90; pitch += 15) for (let roll = -180; roll <= 180; roll += 30) for (const scale of [0.4, 1.3]) for (const make of [about, out]) {
      const body = facing(73, pitch, roll)
      expect(said(drawn(make({ body, pitch: pitch * D, roll: roll * D, path: body.forward, next: { name: 'PMDY', toward: toward(70, -3), distance: 9000, time: 130 } }), scale))).toContain('118')
    }
  })
})

describe('what lies on the world', () => {
  it('stands where the world does, however it is turned and zoomed', () => {
    for (const [pitch, roll] of [[0, 0], [6, 20], [-12, -40], [3, 170]]) for (const scale of [1, 0.4, 1.3]) {
      const body = facing(73, pitch, roll), path = toward(75, pitch - 3), field = toward(68, -2)
      const d = drawn(about({ body, pitch: pitch * D, roll: roll * D, path, next: { name: 'PMDY', toward: field, distance: 4.2 * MILE, time: 127 } }), scale), at = place(body, path, scale)
      if (Math.abs(at[0]) < 130 && Math.abs(at[1]) < 250) expect(near(marker(d)!, at), `${pitch} ${roll} ${scale}`).toBe(true)
      if (said(d).includes('PMDY')) expect(d.lines.some((l) => near(l.from, place(body, field, scale)))).toBe(true)
      // the horizon passes through every place on the level
      const [a, b] = [place(body, toward(68, 0), scale), place(body, toward(78, 0), scale)], level = heading(d).filter((l) => [a, b].every((p) => { const dx = l.to[0] - l.from[0], dy = l.to[1] - l.from[1]; return Math.abs((p[0] - l.from[0]) * dy - (p[1] - l.from[1]) * dx) / Math.hypot(dx, dy) < 0.6 }))
      expect(level.length, `${pitch} ${roll} ${scale}`).toBeGreaterThan(0)
    }
  })
  it('marks the next point over the plan, with how far and how long', () => {
    const d = drawn(about({ next: { name: 'PMDY', toward: toward(80, -1), distance: 4.24 * MILE, time: 127 } }))
    expect(said(d)).toEqual(expect.arrayContaining(['PMDY', '4.2 NM  02:07']))
    expect(word(d, 'PMDY')!.x).toBeCloseTo(place(facing(73), toward(80, -1))[0])
    expect(said(drawn(about({ next: { name: 'PMDY', toward: toward(200, -1), distance: 4.2 * MILE, time: null } })))).not.toContain('PMDY') // behind
  })
  it('flashes the flight path held at the edge, and shows none standing still', () => {
    const away = { path: toward(120, 0) }
    expect(marker(drawn(about(away)))![0]).toBeCloseTo(155)
    expect(marker(drawn(about({ ...away, time: 100.7 })))).toBeUndefined()
    expect(marker(drawn(about({ over: 4 })))).toBeUndefined()
  })
  it('leaves the figures clear', () => {
    const kept = /^(FUEL|TIME|RANGE|GS|VNE|GLIDE|SLOWEST|REACH|R |TRQ|LIMIT|ROTOR|[+-]\d)/, held = [about({ climb: 8 }), out()].flatMap((s) => drawn(s).words.filter((w) => kept.test(w.words)))
    expect(held.length).toBeGreaterThan(14)
    for (const w of held) { const wide = w.words.length * w.size * 0.55, left = w.align === 'left' ? w.x : w.x - wide / 2; expect(ROOMS.some((r) => left >= r.left && left + wide <= r.right && w.y - w.size / 2 >= r.top && w.y + w.size / 2 <= r.bottom), w.words).toBe(true) }
    for (const roll of [0, 25, -60, 90]) for (const pitch of [0, -8, 14]) for (const make of [about, out, (o: Partial<Sight>) => about({ ...o, hovering: true })]) for (const up of [0, -9, -25]) {
      const world = drawn(make({ roll: roll * D, pitch: pitch * D, path: toward(up ? 30 : 73, up) })), still = new Set(drawn(make({ body: facing(253, 0), pitch: 85 * D, path: null, glide: make({}).glide && { ...make({}).glide!, edge: [] } })).lines.map((l) => String([l.from, l.to])))
      const rooms = make({}).hovering ? HOVERING : ROOMS, over: string[] = []
      for (const l of world.lines) {
        if (still.has(String([l.from, l.to]))) continue
        for (let k = 0; k <= 40; k++) {
          const x = l.from[0] + ((l.to[0] - l.from[0]) * k) / 40, y = l.from[1] + ((l.to[1] - l.from[1]) * k) / 40
          if (rooms.some((r) => x > r.left + 0.1 && x < r.right - 0.1 && y > r.top + 0.1 && y < r.bottom - 0.1)) over.push(`${x} ${y}`)
        }
      }
      expect(over, `${roll} ${pitch} ${up}`).toEqual([])
    }
  })
})

describe('in the hover', () => {
  const hover = (o: Partial<Sight> = {}) => about({ hovering: true, over: 4 * KNOT, height: 12 * FOOT, altitude: 25 * FOOT, airspeed: 8 * KNOT, ...o })
  it('puts the drift where it goes, seen from above, and what is over the ground in the boxes', () => {
    const d = drawn(hover({ drift: { ahead: 3 * KNOT, right: 4 * KNOT }, going: { ahead: -10 * KNOT, right: 0 } }))
    expect(d.lines.some((l) => near(l.from, [0, 0]) && near(l.to, [4 * 7.6, -3 * 7.6]))).toBe(true)
    expect(d.rings.some((r) => near(r, [0, 76, 8]))).toBe(true) // ten knots astern, on the circle
    for (const each of ['GS', '4', 'IAS ---', 'R', '12', 'ALT 25', 'PEDAL']) expect(said(d), each).toContain(each)
    expect(said(d).filter((w) => /^VNE|^10$/.test(w))).toEqual([])
    expect(marker(d)).toBeUndefined()
    // faster than its circle, the line still grows, and never reaches the boxes
    const long = (knots: number) => Math.max(...drawn(hover({ drift: { ahead: 0, right: knots * KNOT } })).lines.filter((l) => near(l.from, [0, 0], 0.01)).map((l) => l.to[0]))
    expect(long(20)).toBeGreaterThan(long(10))
    expect(long(60)).toBeLessThan(180)
  })
  it('shows the pedals\' travel, amber where little is left', () => {
    const mark = (pedals: number) => { const p = drawn(hover({ pedals })).fills.find((q) => q.points.every(([, y]) => y > 194 && y < 209))!; return [p.points.reduce((a, [x]) => a + x, 0) / p.points.length, p.colour] as const }
    expect(mark(0.5)[0]).toBeCloseTo(0, 0)
    expect(mark(0.75)[0]).toBeCloseTo(65, 0)
    expect([mark(0.5)[1], mark(0.05)[1], mark(0.95)[1]]).toEqual([undefined, AMBER, AMBER])
  })
  it('bars the sinks that bring its own wash back, and says when it is in them', () => {
    const d = drawn(hover({ ring: [1000 * MINUTE, 2500 * MINUTE] })), bars = d.lines.filter((l) => l.colour === AMBER && l.from[0] > 340)
    expect(Math.min(...bars.map((l) => l.to[1]))).toBeCloseTo(35)
    expect(Math.max(...bars.map((l) => l.to[1]))).toBeLessThan(2.5 * 35)
    const said_ = (rate: number) => word(drawn(hover({ ring: [1000 * MINUTE, 2500 * MINUTE], climb: rate * MINUTE })), String(rate))!.colour
    expect([said_(-900), said_(-1100), said_(-2600)]).toEqual([undefined, AMBER, undefined])
  })
})

describe('with the engine out', () => {
  it('says so, with the speeds to glide at and how far that reaches', () => {
    const d = drawn(out())
    expect(word(d, 'ENGINE OUT')!.colour).toBe(AMBER)
    for (const each of ['GLIDE 88', 'SLOWEST 48', 'VNE 122', 'REACH 0.6 NM', 'FUEL 285 KG']) expect(said(d), each).toContain(each)
    expect(said(d).filter((w) => /^TIME|^RANGE/.test(w))).toEqual([])
    // the rotor may then turn as slowly as 320 and as fast as 430 rpm
    expect(word(drawn(out({ rotor: 340 })), '340')!.colour).toBeUndefined()
    expect(word(drawn(out({ rotor: 318 })), '318')!.colour).toBe(RED)
  })
  it('shows which way the rotor\'s speed goes', () => {
    const arrow = (changing: number) => drawn(out({ changing })).lines.filter((l) => l.from[0] === l.to[0] && Math.abs(l.from[0] + 339) < 0.01).map((l) => Math.sign(l.to[1] - l.from[1]))
    expect([arrow(-12), arrow(12), arrow(1)]).toEqual([[1], [-1], []])
  })
  it('lays the reach on the surface in dashes', () => {
    const d = drawn(out()), at = place(facing(73), toward(73, -14)), dashes = d.lines.filter((l) => Math.abs(l.from[1] - at[1]) < 30 && Math.abs(l.from[0]) < 320 && Math.abs(l.to[0] - l.from[0]) > 1 && Math.abs(l.to[0] - l.from[0]) < 20)
    expect(dashes.length).toBeGreaterThan(8)
    expect([Math.min(...dashes.map((l) => l.to[0])) < -150, Math.max(...dashes.map((l) => l.to[0])) > 150]).toEqual([true, true])
    expect(Math.min(...dashes.map((l) => Math.abs(l.from[1] - at[1])))).toBeLessThan(1)
    // and in a bank none stands alone between the speeds and the rotor's scale
    const banked = { body: facing(73, -6, -20), pitch: -6 * D, roll: -20 * D }, bare = new Set(drawn(out({ ...banked, glide: { ...out().glide!, edge: [] } })).lines.map((l) => String([l.from, l.to]))), laid = drawn(out(banked)).lines.filter((l) => !bare.has(String([l.from, l.to])))
    expect(laid.length).toBeGreaterThan(8)
    expect(Math.max(...laid.flatMap((l) => [l.from, l.to]).map(([x]) => Math.abs(x)))).toBeLessThan(289)
    // nor does it go on past the figures it meets
    for (const roll of [-35, -20, -8, 0, 8, 20, 35]) for (const pitch of [-14, -6, 0, 6]) {
      const turned = { body: facing(73, pitch, roll), pitch: pitch * D, roll: roll * D }, without = new Set(drawn(out({ ...turned, glide: { ...out().glide!, edge: [] } })).lines.map((l) => String([l.from, l.to])))
      const x = drawn(out(turned)).lines.filter((l) => !without.has(String([l.from, l.to]))).map((l) => [Math.min(l.from[0], l.to[0]), Math.max(l.from[0], l.to[0])]).sort((a, b) => a[0] - b[0])
      for (let k = 1; k < x.length; k++) expect(x[k][0] - x[k - 1][1], `${roll} ${pitch}`).toBeLessThan(30)
    }
  })
})

describe('how it flies', () => {
  it('sinks into its own wash from about 1,000 ft/min to 3,300 straight down, and not at speed', () => {
    const [from, to] = ringed(2250, 1.225, 0)!.map((v) => v / MINUTE)
    expect(from).toBeGreaterThan(900)
    expect(from).toBeLessThan(1080)
    expect(to).toBeGreaterThan(3200)
    expect(to).toBeLessThan(3450)
    const [slow, fast] = [ringed(1900, 1.225, 5)!, ringed(1900, 1.225, 9)!]
    expect(slow[1]).toBeGreaterThan(fast[1])
    expect(ringed(1900, 1.225, 12)).toBeNull()
  })
  it('glides further the higher it is and down the wind', () => {
    const g = glide(1700, 300, 15), calm = { from: 0, speed: 0 }, wind = { from: 0, speed: 10 }
    expect(g.far).toBeGreaterThan(g.slow)
    expect(reached(g, 304.8, calm, 0) / MILE).toBeCloseTo((4 * 304.8) / MILE, 2)
    expect(reached(g, 600, calm, 1)).toBeCloseTo(2 * reached(g, 300, calm, 1))
    const time = 300 / g.down
    expect(reached(g, 300, wind, 0)).toBeCloseTo((g.across - 10) * time)
    expect(reached(g, 300, wind, Math.PI)).toBeCloseTo((g.across + 10) * time)
    expect(reached(g, 300, { from: 90 * D, speed: 10 }, 0)).toBeCloseTo(Math.sqrt(g.across ** 2 - 100) * time)
    expect(reached(g, 300, { from: 0, speed: 200 }, 0)).toBe(0)
    // the line on the surface is where those ends lie
    for (const from of [0, 0.8, 4]) for (const way of [0, 0.4, 2]) { const blown = { from, speed: 10 }, p = reach(g, 300, blown, way), far = Math.hypot(p.x, p.z); expect(reached(g, 300, blown, Math.atan2(p.x, -p.z))).toBeCloseTo(far, 3) }
  })
})

describe('a frame from the game', () => {
  const w = { database: null, relief: null, variation: () => 9 * D }
  function frame(o: Partial<Flight> = {}, c: Core = {}, change: (s: Suite) => void = () => {}, idle = false) {
    const f = flying({ own: core(c), ...o }), given = { flight: f, at: (name: string) => systems.POSED[name] ?? 0 }, s = systems.settled(given)
    systems.pass(s, given, 0.05)
    const kept = fresh(), suite = begin(H125, systems.told(s, f), 'M-OCHI', w)
    change(suite)
    watch(kept, f, 386, 0.05)
    return sight(kept, f, systems.reading(s, given), suite, idle, 0)
  }
  it('reads it as the aircraft\'s own displays do', () => {
    const s = frame({ heading: 90 * D, wind: { from: 130 * D, speed: 7 } }, { torque: 0.8 }, (u) => { u.bugs.heading = 100 * D; u.altitude = 456 })
    expect(s.heading / D).toBeCloseTo(81)
    expect(s.chosen! / D).toBeCloseTo(100)
    expect(s.altitude).toBe(456)
    expect(s.wind.from / D).toBeCloseTo(40)
    expect(s.torque).toBeCloseTo(80)
    expect(s.never).toBeCloseTo(155 - 3 * 1.5, 0)
    expect(s.fuel.time).toBeCloseTo(300 / 0.045)
    expect(s.fuel.range! / MILE).toBeCloseTo((123 * 300) / 0.045 / 3600, 0)
    expect([s.silent, s.glide, s.next, s.hovering]).toEqual(['', null, null, false])
  })
  it('knows the engine out in the air, and the twist grip let back', () => {
    const dead = frame({}, { gas: 0.2, torque: 0 })
    expect(dead.silent).toBe('ENGINE OUT')
    expect(dead.never).toBeCloseTo(125 - 3 * 1.5, 0)
    expect(dead.glide!.edge.length).toBe(49)
    expect(dead.glide!.reach / MILE).toBeCloseTo((4 * 1500 * FOOT) / MILE, 1)
    expect(frame({}, {}, () => {}, true).silent).toBe('ENGINE IDLE')
    expect(frame({ grounded: true, groundspeed: 0 }, { gas: 0 }).silent).toBe('')
    expect(frame({ groundspeed: 5 }, { gas: 0.2 }).hovering).toBe(false)
  })
  it('finds the plan\'s next point where it lies', () => {
    const s = frame({ radar: 400 }, {}, (u) => {
      const place = { ...ahead(u.flight.place, 60 * D, 5 * MILE), altitude: 0 }
      u.navigator = { ...u.navigator, legs: [{ key: 7, name: 'ALPHA', path: 'TF', place, segment: 'enroute' }], stretches: [{ pieces: [], round: [], heading: false, own: null }], active: 7 } as unknown as Suite['navigator']
    })
    expect(s.next!.name).toBe('ALPHA')
    expect(s.next!.distance / MILE).toBeCloseTo(5, 2)
    expect(turned(Math.atan2(s.next!.toward.x, -s.next!.toward.z)) / D).toBeCloseTo(60, 0)
    expect(s.next!.toward.y).toBeLessThan(-400)
  })
  it('has the pedals where the tail rotor\'s blades are', () => {
    const at = (degrees: number) => { const own = core(); own[STATE.trailing + 1] = degrees * D; return systems.pedals(flying({ own })) }
    expect([at(-6), at(7.5), at(21)].map((v) => +v.toFixed(3))).toEqual([0, 0.5, 1])
  })
  it('changes to the hover\'s face under 30 knots over the ground, and back past 36', () => {
    const k = fresh(), at = (knots: number) => { watch(k, flying({ groundspeed: knots * KNOT }), 386, 0.05); return k.hovering }
    expect([40, 31, 29, 33, 35, 37, 33].map(at)).toEqual([false, false, true, true, true, false, false])
  })
  it('sees where a drift is heading, whichever way the nose swings, and not a jump', () => {
    const k = fresh()
    for (let i = 0; i <= 60; i++) watch(k, flying({ groundspeed: i * 0.05, track: 0, heading: i * 0.02 }), 386 - i * 0.5, 0.05) // north, 1 m/s faster each second
    expect(k.drift!.faster.north).toBeCloseTo(1, 1)
    expect(k.drift!.faster.east).toBeCloseTo(0, 5)
    expect(k.rotor!.changing).toBeCloseTo(-10, 0)
    watch(k, flying({ groundspeed: 60, track: 1 }), 386, 0.05)
    expect(k.drift!.faster).toEqual({ north: 0, east: 0 })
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
    expect((['alpha', 'climb', 'fuel', 'peak', 'autopilot'] as const).map((part) => lacks('h125', part))).toEqual([false, false, false, true, true])
    expect(lacks('sr22', 'fuel')).toBe(true)
    expect(figures({ turn: null, alpha: -40, climb: 3, peak: 1 }, 'h125')).toEqual(['', '', '', ''])
  })
})
