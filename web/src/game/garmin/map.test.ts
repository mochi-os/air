// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { DEGREE, destination, geodesic, type Place } from '../earth'
import { Database, memory, type Airport } from './database'
import { activate, navigator, type Unit } from './guidance'
import { draw, grade, measure, pick, Picture, project, tag, trail, under, vector, view, zoom, type Context, type Item, type Mark, type Scene, type Show, type Style } from './map'
import midway from './midway.json'
import { between, curve, out } from './path'
import { arrive, depart, fresh, load } from './plan'
import { read } from './records'
import { Relief } from './terrain'

const D = DEGREE, MILE = 1852, FOOT = 0.3048
const spot = (latitude: number, longitude: number, altitude = 0): Place => ({ latitude: latitude * D, longitude: longitude * D, altitude })

// Recorder is a canvas that writes down what is drawn on it, in the canvas's own points.
type Matrix = [number, number, number, number, number, number]
class Recorder {
  m: Matrix = [1, 0, 0, 1, 0, 0]
  private readonly stack: Matrix[] = []
  private path: { x: number; y: number }[][] = []
  strokes: { colour: string; dash: number[]; points: { x: number; y: number }[] }[] = []
  words: { text: string; x: number; y: number; colour: string }[] = []
  images: { image: { pixels: Uint8ClampedArray; side: number }; m: Matrix; size: number }[] = []
  pixels = new Uint8ClampedArray(0)
  strokeStyle = ''; fillStyle = ''; lineWidth = 1; font = ''; textAlign = ''; textBaseline = ''; lineJoin = ''; imageSmoothingEnabled = true
  private dash: number[] = []
  private spot(x: number, y: number) {
    for (const n of [x, y]) if (!Number.isFinite(n)) throw new Error('not a number drawn')
    const [a, b, c, d, e, f] = this.m
    return { x: a * x + c * y + e, y: b * x + d * y + f }
  }
  private times(n: Matrix) {
    const [a, b, c, d, e, f] = this.m, [g, h, i, j, k, l] = n
    this.m = [a * g + c * h, b * g + d * h, a * i + c * j, b * i + d * j, a * k + c * l + e, b * k + d * l + f]
  }
  save() { this.stack.push([...this.m]) }
  restore() { this.m = this.stack.pop()! }
  translate(x: number, y: number) { this.times([1, 0, 0, 1, x, y]) }
  rotate(a: number) { this.times([Math.cos(a), Math.sin(a), -Math.sin(a), Math.cos(a), 0, 0]) }
  beginPath() { this.path = [] }
  moveTo(x: number, y: number) { this.path.push([this.spot(x, y)]) }
  lineTo(x: number, y: number) { this.path[this.path.length - 1].push(this.spot(x, y)) }
  closePath() { const last = this.path[this.path.length - 1]; if (last) last.push(last[0]) }
  arc(x: number, y: number, r: number) { this.path.push([this.spot(x - r, y), this.spot(x + r, y)]) }
  rect() {}
  clip() {}
  fill() {}
  fillRect() {}
  setLineDash(d: number[]) { this.dash = d }
  stroke() { for (const points of this.path) this.strokes.push({ colour: this.strokeStyle, dash: this.dash, points }) }
  measureText(text: string) { return { width: text.length * 7 } }
  strokeText() {}
  fillText(text: string, x: number, y: number) { this.words.push({ text, ...this.spot(x, y), colour: this.fillStyle }) }
  createImageData(width: number, height: number) { return { width, height, data: new Uint8ClampedArray(width * height * 4) } }
  putImageData(data: { data: Uint8ClampedArray }) { this.pixels = new Uint8ClampedArray(data.data) }
  drawImage(image: Recorder, x: number, _y: number, size: number) { this.images.push({ image: { pixels: image.pixels, side: Math.sqrt(image.pixels.length / 4) }, m: [...this.m], size }); if (x !== -size / 2) throw new Error('off its middle') }
}
const canvas = () => { const r = new Recorder(); return { r, c: r as unknown as Context } }
const make = () => { const r = new Recorder(); return { canvas: r as unknown as CanvasImageSource, context: r as unknown as Context } }

const MARKS: Mark[] = ['large', 'medium', 'small', 'heliport', 'vor', 'dme', 'ndb', 'fix', 'point', 'obstacle', 'mast', 'aircraft', 'advisory', 'near', 'other']
const line = (colour: string) => ({ colour, width: 2 })
const style: Style = {
  font: 'sans-serif', size: 12, mark: 12, background: '#000000', outline: '#000000', label: '#ffffff', marks: { advisory: '#ffaa00' },
  symbols: Object.fromEntries(MARKS.map((k) => [k, () => undefined])) as unknown as Style['symbols'],
  legs: { active: line('#ff00ff'), other: line('#ffffff'), heading: [6, 6] }, airspaces: { '': line('#8888ff') }, airway: line('#88aaff'), runway: '#cccccc', water: '#0000ff', unknown: null,
  danger: { warning: '#ff0000', caution: '#ffff00' }, vector: line('#00ffff'), motion: null, grid: line('#3366ff'), sight: line('#ffccff'), intercept: line('#00eeee'), fuel: { reserve: line('#00ff00'), total: line('#00ff01'), low: line('#ffaa01') }, glide: line('#00ddff'), ring: line('#aaaaaa'), wind: line('#fefefe'),
  grades: { large: 8100 * FOOT, medium: 5000 * FOOT }, tall: 1000 * FOOT,
}
const FAR = 1000 * MILE
const EVERYTHING: Show = { terrain: FAR, obstacles: FAR, lines: FAR, airways: FAR, airspaces: FAR, large: FAR, medium: FAR, small: FAR, heliport: FAR, vor: FAR, dme: FAR, ndb: FAR, fix: FAR, runways: FAR, traffic: FAR, plan: FAR, missed: FAR, vector: FAR, intercept: FAR, fuel: FAR, glide: FAR, wind: FAR, ring: FAR }
const scene = (place: Place, more: Partial<Scene> = {}): Scene => ({
  here: { place, track: 0, heading: 0, speed: 80, turn: 0 }, database: null, navigator: null, relief: null,
  bands: { ground: [{ above: -30, colour: '#ff0000' }, { above: -300, colour: '#ffff00' }], obstacles: [{ above: -30, colour: '#ff0000' }, { above: -300, colour: '#ffff00' }, { above: -Infinity, colour: '#ffffff' }], lines: [] },
  contacts: [], motion: 'none', danger: null, seconds: 60, intercept: null, fuel: null, glide: null, wind: null, ...more,
})
const UNIT: Unit = { leave: 30 * MILE, arrive: 31 * MILE, bank: 25 * D, rate: 3 * D, descent: 3 * D, width: null }

describe('where things lie on the map', () => {
  it('puts north at the top and east to the right, and turns to a heading', () => {
    const here = spot(28, -177), v = view(here, 0, 10 * MILE, 100, 400, 300), n = project(v, destination(here, 0, 10 * MILE)), e = project(v, destination(here, 90 * D, 10 * MILE))
    expect([n.x, n.y, e.x, e.y].map((k) => Math.round(k * 100) / 100)).toEqual([200, 50, 300, 150])
    const turned = project(view(here, 90 * D, 10 * MILE, 100, 400, 300, 200, 250), destination(here, 90 * D, 10 * MILE))
    expect([turned.x, turned.y].map(Math.round)).toEqual([200, 150])
  })
  it('finds the place under any point, everywhere on the earth', () => {
    for (const here of [spot(28, -179.99), spot(0, 0), spot(89.9, 40), spot(-72, 170)])
      for (const range of [250 * FOOT, 10 * MILE, 1000 * MILE]) {
        const v = view(here, 1, range, 100, 400, 300)
        for (const [x, y] of [[0, 0], [400, 300], [201, 149], [30, 290]]) {
          const p = project(v, under(v, x, y))
          expect(Math.hypot(p.x - x, p.y - y)).toBeLessThan(0.01)
        }
      }
  })
  it('draws only the stretch of a long line that it reaches, and lays it where the line runs', () => {
    const from = spot(35, -140), to = spot(21, 160), whole = between(from, to), here = destination(from, whole.bearing, 1500 * MILE), v = view(here, 0.3, MILE, 100, 400, 300)
    const [points] = trail(v, whole)
    expect(points.length).toBeLessThan(20)
    for (const p of points) expect(Math.abs(geodesic(from, under(v, p.x, p.y)).bearing - whole.bearing)).toBeLessThan(1e-6)
    expect(points[0].y < 0 || points[0].x < 0 || points[0].y > 300 || points[0].x > 400).toBe(true)
    expect(trail(view(destination(here, 0, 50 * MILE), 0, MILE, 100, 400, 300), whole)).toEqual([])
    expect(trail(view(destination(from, whole.bearing + Math.PI, 20 * MILE), 0, MILE, 100, 400, 300), whole)).toEqual([])
  })
  it('bends an arc finely enough at any scale, wherever the map stands on it', () => {
    const start = { place: spot(28, 179.9), course: 0 }
    for (const sweep of [1.5 * Math.PI, -1.5 * Math.PI])
      for (const share of [0, 0.25, 0.5, 0.75, 1]) {
        const arc = curve(start, sweep, 20 * MILE), on = destination(arc.centre, arc.start + arc.sweep * share, arc.radius)
        for (const range of [0.5 * MILE, 5 * MILE, 60 * MILE]) {
          const v = view(on, 0, range, 100, 400, 300), runs = trail(v, arc)
          expect(runs.length, `${sweep} ${share} ${range}`).toBeGreaterThan(0)
          let near = Infinity
          for (const run of runs) for (let i = 1; i < run.length; i++) {
            const m = under(v, (run[i].x + run[i - 1].x) / 2, (run[i].y + run[i - 1].y) / 2)
            expect(Math.abs(geodesic(arc.centre, m).distance - arc.radius) * v.scale).toBeLessThan(0.6)
            near = Math.min(near, Math.hypot(run[i].x - 200, run[i].y - 150), Math.hypot(run[i - 1].x - 200, run[i - 1].y - 150))
          }
          expect(near).toBeLessThan(70)
        }
      }
  })
  it('zooms to the smallest range that shows the waypoint, between its bounds', () => {
    const ranges = [1, 2, 5, 10, 25, 50]
    expect([zoom(ranges, 6), zoom(ranges, 0.1), zoom(ranges, 0.1, 5), zoom(ranges, 40, 0, 10), zoom(ranges, 999), zoom(ranges, 3, 0, 0.5)]).toEqual([10, 1, 5, 10, 50, 1])
  })
  it('looks ahead along the track: round a turn to a quarter circle, straight when further ahead', () => {
    const here = { place: spot(28, -177), track: 0, speed: 80, turn: 3 * D }
    const round = vector(here, 60), end = geodesic(here.place, round[round.length - 1]), r = 80 / (3 * D)
    expect(end.distance).toBeCloseTo(r * Math.SQRT2, 0)
    expect(end.bearing / D).toBeCloseTo(45, 1)
    expect(vector(here, 120)).toHaveLength(2)
    expect(geodesic(here.place, vector({ ...here, turn: 0 }, 60)[1]).distance).toBeCloseTo(4800, 0)
  })
})

describe('the ground under it', () => {
  // squares a tenth of a degree high and, by `wide`, about as far across, told apart by colour
  let wide = 0.1
  const colour = (p: { latitude: number; longitude: number }) => `#${(((Math.floor(p.latitude / D / 0.1) % 200) + 200) % 200 + 16).toString(16).padStart(2, '0')}${(((Math.floor(p.longitude / D / wide) % 200) + 200) % 200 + 16).toString(16).padStart(2, '0')}20`
  // what shows at a point of the last picture drawn
  const seen = (r: Recorder, x: number, y: number) => {
    const { image, m, size } = r.images[r.images.length - 1], [a, b, c, d, e, f] = m, det = a * d - b * c
    const u = (d * (x - e) - c * (y - f)) / det, w = (a * (y - f) - b * (x - e)) / det
    const column = Math.floor((u / size + 0.5) * image.side), row = Math.floor((w / size + 0.5) * image.side), i = 4 * (row * image.side + column)
    return `#${[...image.pixels.slice(i, i + 3)].map((n) => n.toString(16).padStart(2, '0')).join('')}`
  }
  it('fills over many frames, then stays true while the map moves and turns under it, at any latitude', () => {
    for (const here of [spot(28.03, 179.97), spot(75.03, 20.02), spot(-0.02, 0.01)]) {
      wide = 0.1 / Math.cos(here.latitude)
      const { r, c } = canvas(), picture = new Picture(make, 3, 3000, 1e9)
      const v = view(here, 0.4, 20 * MILE, 100, 400, 300)
      let frames = 0
      while (!r.images.length && frames < 100) picture.draw(c, v, colour, frames++)
      expect(frames).toBeGreaterThan(3)
      const moved = view(destination(here, 2, 3 * MILE), 1.1, 20 * MILE, 100, 400, 300)
      picture.draw(c, v, colour, frames)
      const still = r.images.length
      for (const [w, k] of [[v, still], [moved, still + 1]] as const) {
        if (w === moved) picture.draw(c, moved, colour, frames)
        expect(r.images.length).toBe(k)
        let same = 0, all = 0
        for (let x = 20; x < 400; x += 37) for (let y = 10; y < 300; y += 31) {
          // points within a cell of a square's edge may fall either side
          const near = [[-4, 0], [4, 0], [0, -4], [0, 4], [0, 0]].map(([dx, dy]) => colour(under(w, x + dx, y + dy)))
          if (new Set(near).size > 1) continue
          all++
          if (seen(r, x, y) === near[4]) same++
        }
        expect(all).toBeGreaterThan(20)
        expect(same, `${here.latitude / D}`).toBe(all)
      }
    }
  })
  it('starts afresh when the range changes, showing the old one stretched until then', () => {
    wide = 0.1
    const { r, c } = canvas(), picture = new Picture(make), here = spot(28, -177)
    for (let k = 0; k < 30; k++) picture.draw(c, view(here, 0, 20 * MILE, 100, 400, 300), colour, k / 60)
    const before = r.images[r.images.length - 1].size
    picture.draw(c, view(here, 0, 10 * MILE, 100, 400, 300), colour, 0.6)
    expect(r.images[r.images.length - 1].size).toBeCloseTo(before * 2, 3)
    for (let k = 0; k < 30; k++) picture.draw(c, view(here, 0, 10 * MILE, 100, 400, 300), colour, 0.6 + k / 60)
    expect(r.images[r.images.length - 1].size).toBeCloseTo(before, 3)
  })
})

describe('the map drawn', () => {
  const source = read(midway)
  const field = async () => (await source.square('28,-178'))!.airports[0]
  const laid = async () => {
    const database = new Database(source), airport = await field()
    await database.load(airport.place, 60 * MILE)
    const approach = airport.procedures.find((p) => p.runway === '06' && p.guidance === 'gps')!
    let plan = arrive(depart(fresh(), airport), airport)
    plan = load(plan, airport, approach, approach.transitions[0])
    const n = navigator(UNIT, plan)
    activate(n, n.legs[2].key)
    return { database, airport, n }
  }
  it('shows the plan with its active leg in its own colour and last, the field and its waypoints by name', async () => {
    const { database, airport, n } = await laid(), { r, c } = canvas()
    const items = draw(c, view(airport.place, 0, 20 * MILE, 120, 600, 500), scene(airport.place, { database, navigator: n }), style, { ...EVERYTHING, terrain: 0 })
    const legs = r.strokes.filter((s) => s.colour === '#ff00ff' || s.colour === '#ffffff')
    expect(legs.filter((s) => s.colour === '#ff00ff').length).toBeGreaterThan(0)
    expect(legs[legs.length - 1].colour).toBe('#ff00ff')
    const active = n.legs.find((l) => l.key === n.active)!
    expect(r.words.find((w) => w.text === active.name)!.colour).toBe('#ff00ff')
    expect(items.filter((i) => i.kind === 'leg' && (i.record as { segment: string }).segment === 'missed').length).toBeGreaterThan(0)
    const p = project(view(airport.place, 0, 20 * MILE, 120, 600, 500), active.place!)
    const found = pick(items, p.x + 2, p.y - 2)
    expect(found[0].name).toBe(active.name)
    expect(found[0].points).toHaveLength(1)
    expect(found.some((i) => i.kind === 'leg')).toBe(true)
  })
  it('leaves the missed approach out until it is flown, where the pilot has it off', async () => {
    const { database, airport, n } = await laid(), v = view(airport.place, 0, 20 * MILE, 120, 600, 500), show = { ...EVERYTHING, terrain: 0, missed: 0 }
    const missed = (items: Item[]) => items.filter((i) => i.kind === 'leg' && (i.record as { segment: string }).segment === 'missed').length
    expect(missed(draw(canvas().c, v, scene(airport.place, { database, navigator: n }), style, show))).toBe(0)
    n.missed = true
    expect(missed(draw(canvas().c, v, scene(airport.place, { database, navigator: n }), style, show))).toBeGreaterThan(0)
  })
  it('shows each kind only out to its own range, and runways to scale close in', async () => {
    const { database, airport } = await laid(), kinds = (range: number, show: Show) => draw(canvas().c, view(airport.place, 0, range, 120, 600, 500), scene(airport.place, { database }), style, show).map((i) => i.name)
    expect(kinds(10 * MILE, { large: 100 * MILE, medium: 50 * MILE, small: 25 * MILE })).toContain('PMDY')
    expect(kinds(200 * MILE, { large: 100 * MILE, medium: 50 * MILE, small: 25 * MILE })).toEqual([])
    const { r, c } = canvas(), v = view(airport.place, 0, MILE, 120, 600, 500)
    draw(c, v, scene(airport.place, { database }), style, { medium: FAR, large: FAR, small: FAR, runways: 5 * MILE })
    const strip = r.strokes.filter((s) => s.colour === '#cccccc')
    expect(strip).toHaveLength(airport.runways.filter((k) => k.length * v.scale > 24).length)
    expect(Math.hypot(strip[0].points[1].x - strip[0].points[0].x, strip[0].points[1].y - strip[0].points[0].y) / v.scale).toBeCloseTo(airport.runways[0].length, -2)
  })
  it('never lays one name over another, and the more important field keeps its own', () => {
    const at = (k: number, feet: number): Airport => ({ kind: 'airport', identifier: `K${String(k).padStart(3, '0')}`, region: 'K2', name: '', city: '', place: destination(spot(40, -100), k, (k % 7) * 900), variation: 0, private: false, runways: [{ length: feet * FOOT, width: 30, surface: '', lit: true, ends: [0, 1].map((e) => ({ name: '', place: spot(40, -100), bearing: e, displaced: 0, crossing: null, slope: null })) as never }], pads: [], frequencies: [], procedures: [] })
    const database = new Database(memory({ airports: Array.from({ length: 60 }, (_, k) => at(k, k === 33 ? 9000 : 3000)) }))
    return database.load(spot(40, -100), 60 * MILE).then(() => {
      const { r, c } = canvas()
      draw(c, view(spot(40, -100), 0, 5 * MILE, 100, 400, 300), scene(spot(40, -100), { database }), style, { large: FAR, medium: FAR, small: FAR })
      expect(r.words.length).toBeGreaterThan(5)
      expect(r.words[0].text).toBe('K033')
      for (const a of r.words) for (const b of r.words) if (a !== b) expect(Math.abs(a.x - b.x) >= 28 || Math.abs(a.y - b.y) >= 12).toBe(true)
    })
  })
  it('shows airspace, airways and power lines that cross it though none of their corners is on it', async () => {
    const here = spot(40, -100), far = (bearing: number) => destination(here, bearing * D, 40 * MILE)
    const database = new Database(memory({
      airspaces: [{ identifier: 'a', name: 'AROUND', class: 'C', floor: 0, ceiling: 1000, grounded: false, ring: [far(0), far(90), far(180), far(270)] }, { identifier: 'b', name: 'ELSEWHERE', class: 'C', floor: 0, ceiling: 1000, grounded: false, ring: [far(80), far(85), far(90)] }],
      airways: [{ name: 'V1', fixes: [{ identifier: 'A', region: '', place: far(270), floor: 1000 }, { identifier: 'B', region: '', place: far(90), floor: null }] }],
      obstacles: [{ identifier: 'o', kind: 'tower', place: { ...destination(here, 1, 3 * MILE), altitude: 500 }, height: 400, lit: true }],
    }))
    await database.load(here, 60 * MILE)
    const { r, c } = canvas(), items = draw(c, view(here, 0, 10 * MILE, 100, 400, 300), scene({ ...here, altitude: 600 }, { database }), style, { ...EVERYTHING, terrain: 0 })
    expect(items.map((i) => i.name || i.kind).sort()).toEqual(['AROUND', 'V1', 'obstacle'])
    expect(r.words.map((w) => w.text)).toContain('V1')
    expect(pick(items, 200, 152)[0].name).toBe('V1')
  })
  it('holds a threat beyond the map at its edge, and leaves out others there', () => {
    const here = spot(28, -177, 1000), contact = (identifier: string, level: 'advisory' | 'other', miles: number) => ({ identifier, level, place: destination(here, 90 * D, miles * MILE), distance: miles * MILE, bearing: 90 * D, relative: 90 * D, height: -150, trend: 1 as const, track: 0, speed: 60 })
    const { r, c } = canvas(), items = draw(c, view(here, 0, 5 * MILE, 100, 400, 300), scene(here, { contacts: [contact('a', 'advisory', 15), contact('b', 'other', 15), contact('c', 'other', 3)], motion: 'absolute' }), style, { traffic: FAR })
    expect(items.map((i) => i.name).sort()).toEqual(['a', 'c'])
    expect(items.find((i) => i.name === 'a')!.points[0]).toMatchObject({ x: 400, y: expect.closeTo(150, 0) })
    expect(r.words.map((w) => w.text)).toContain('-05')
    expect(r.words.map((w) => w.text)).toContain('↑')
    expect(tag(30)).toBe('+01')
    expect(tag(-1524)).toBe('-50')
  })
  it('holds a threat at the ring of a traffic display, tells its symbol which way it lies, and leaves others beyond the ring out', () => {
    const here = spot(28, -177, 1000), told: (number | null)[] = [], symbols = { ...style.symbols, advisory: (_c: Context, _s: number, how: { beyond: number | null }) => { told.push(how.beyond) } }
    const contact = (identifier: string, level: 'advisory' | 'near', miles: number, track: number | null) => ({ identifier, level, place: destination(here, 90 * D, miles * MILE), distance: miles * MILE, bearing: 90 * D, relative: 90 * D, height: 0, trend: 0 as const, track, speed: 60 })
    const items = draw(canvas().c, view(here, 0, 6 * MILE, 100, 400, 300), scene(here, { within: 100, contacts: [contact('far', 'advisory', 8, 30 * D), contact('silent', 'advisory', 8, null), contact('close', 'advisory', 3, 0), contact('out', 'near', 8, 0)] }), { ...style, symbols }, { traffic: FAR })
    expect(items.map((i) => i.name).sort()).toEqual(['close', 'far', 'silent'])
    expect(items.find((i) => i.name === 'far')!.points[0].x).toBeCloseTo(300, 0)
    // drawn from the last to the first: one within the ring, then two to the right, the last of them turned by its own track
    expect(told[0]).toBeNull()
    expect(told[1]!).toBeCloseTo(90 * D, 2)
    expect(told[2]!).toBeCloseTo(60 * D, 2)
  })
  it('rules latitude and longitude at a step that suits the scale, by name, and shows what the pilot sees ahead', () => {
    const lines = (place: Place, range: number, show: Show) => { const { r, c } = canvas(); draw(c, view(place, 0, range, 100, 400, 300), scene(place, { sight: 35 * D }), style, show); return r }
    const near = lines(spot(28.1, -177.4), 25 * MILE, { grid: FAR })
    expect(near.strokes.length).toBeGreaterThan(3)
    expect(near.strokes.every((s) => s.colour === '#3366ff')).toBe(true)
    expect(near.words.map((w) => w.text)).toContain('N28°00.00\'')
    expect(near.words.map((w) => w.text)).toContain('W177°30.00\'')
    const across = lines(spot(0, 179.9), 25 * MILE, { grid: FAR }).words.map((w) => w.text)
    expect(across.some((w) => w.startsWith('W179'))).toBe(true)
    expect(lines(spot(89.9, 10), 100 * MILE, { grid: FAR }).strokes.length).toBeGreaterThan(0)
    expect(lines(spot(28.1, -177.4), 25 * MILE, {}).strokes).toHaveLength(0)
    const ahead = lines(spot(28.1, -177.4), 25 * MILE, { sight: FAR }).strokes.filter((s) => s.colour === '#ffccff')
    expect(ahead.map((s) => Math.round(Math.atan2(s.points[1].x - s.points[0].x, s.points[0].y - s.points[1].y) / D))).toEqual([-35, 35])
  })
  it('draws the rings, the arc and the vector where the figures say', () => {
    const here = spot(28, -177, 1000), { r, c } = canvas()
    draw(c, view(here, 0, 10 * MILE, 100, 400, 300), scene(here, { fuel: { reserve: 8 * MILE, total: 12 * MILE }, intercept: 5 * MILE, wind: { from: 0, speed: 10 }, glide: [0, 1, 2, 3].map((k) => destination(here, k * 1.57, 4 * MILE)), danger: { places: [destination(here, 0, MILE)], level: 'warning' } }), style, EVERYTHING)
    const size = (colour: string) => { const s = r.strokes.find((k) => k.colour === colour)!; return Math.hypot(s.points[0].x - 200, s.points[0].y - 150) }
    expect(size('#00ff00')).toBeCloseTo(80, 3)
    expect(size('#00ff01')).toBeCloseTo(120, 3)
    expect(size('#00eeee')).toBeCloseTo(50, 3)
    expect(size('#aaaaaa')).toBeCloseTo(100, 3)
    const wind = r.strokes.find((s) => s.colour === '#fefefe')!
    expect(wind.points[1].y).toBeGreaterThan(wind.points[0].y) // from the north, it points down the map
    const low = canvas()
    draw(low.c, view(here, 0, 10 * MILE, 100, 400, 300), scene(here, { fuel: { reserve: 0, total: 6 * MILE } }), style, EVERYTHING)
    expect(low.r.strokes.some((s) => s.colour === '#ffaa01')).toBe(true)
    expect(low.r.strokes.some((s) => s.colour === '#00ff00')).toBe(false)
  })
  it('colours the ground it knows, water apart, and draws at the poles and the 180th meridian without a fault', () => {
    for (const here of [spot(28, 179.99, 200), spot(89.99, 0, 200), spot(-90, 0, 200)]) {
      const relief = new Relief((p) => (p.latitude > here.latitude ? { height: 100, water: false } : null)), { r, c } = canvas(), picture = new Picture(make)
      while (relief.fill(here, 10000, 0, 1e6));
      for (let k = 0; k < 40; k++) draw(c, view(here, 0, 2 * MILE, 100, 400, 300), scene(here, { relief }), style, EVERYTHING, picture, k / 60)
      const { image } = r.images[r.images.length - 1], colours = new Set<string>()
      for (let i = 0; i < image.pixels.length; i += 4) colours.add([...image.pixels.slice(i, i + 4)].join())
      expect(colours.has('255,255,0,255') || here.latitude > 1.5).toBe(true)
      expect([...colours].every((k) => ['255,255,0,255', '0,0,255,255', '0,0,0,0'].includes(k))).toBe(true)
    }
  })
  it('grades a field by its longest runway or its tower, and measures from one place to another', async () => {
    const airport = await field()
    expect(grade(airport, style.grades)).toBe(Math.max(...airport.runways.map((k) => k.length)) >= 8100 * FOOT ? 'large' : 'medium')
    expect(grade({ ...airport, runways: [], frequencies: [{ use: 'TOWER', value: 118, name: '' }] }, style.grades)).toBe('medium')
    expect(grade({ ...airport, runways: [], frequencies: [] }, style.grades)).toBe('small')
    const there = destination(airport.place, 1, 5000)
    expect(measure(airport.place, there, null)).toEqual({ distance: expect.closeTo(5000, 3), bearing: expect.closeTo(1, 6), height: null })
    expect(out(airport.place, 1, 5000).end).toBe(5000)
  })
})
