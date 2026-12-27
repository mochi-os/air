// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import * as hud from './j15t-hud'
import * as screens from './j15t-screens'
import * as station from './j15t-station'
import * as words from './j15t-words'
import { enlarged } from './seat'
import { CAUTIONS, type Canvas, type Flight, type Game, type Language, type Pen, type Wire } from './station'

const read = (name: string) => fileURLToPath(new URL(name, import.meta.url))
const file = read('../assets/j15t-cockpit-new.json') // kept out of git until the model is in the game
type Whole = station.Pit & { cockpit: { screens?: Record<string, unknown>; dials?: Record<string, unknown>; lamps?: Record<string, unknown> } }
const points = existsSync(file) ? (JSON.parse(readFileSync(file, 'utf8')) as Whole) : null
const engine = readFileSync(read('./engine.ts'), 'utf8')
const LANGUAGES: Language[] = ['chinese', 'english']

// --- the jet ---
const D = Math.PI / 180
// flying is the jet on patrol: 750 km/h at 6,000 m heading 203 by the compass, a target
// 40 km ahead, and missiles of each kind aboard.
function flying(more: Partial<Flight> = {}): Flight {
  const level = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } }
  const target = { name: 'one', type: '', toward: { x: 0.1, y: 0.02, z: -1 }, north: 40000, east: 4000, altitude: 7000, heading: Math.PI, speed: 250, range: 40300, closure: 450, kind: 'hostile', source: 'radar', chosen: true } as const
  const load = (at: number, name: string) => ({ station: at, fixture: '', name, count: name ? 1 : 0 })
  return {
    time: 100, clock: 43200, day: 20000, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false },
    body: level, head: level, path: { x: 0, y: -0.05, z: -1 }, heading: 203 * D, variation: 0, track: 203 * D, pitch: 3 * D, roll: 12 * D, alpha: 4 * D, slip: 0, side: 0.05, position: { latitude: 18.2, longitude: 109.5, altitude: 6000 }, grounded: false,
    airspeed: 750 / 3.6, true: 280, groundspeed: 275, mach: 0.88, climb: 12, acceleration: 0.05, load: 1.2, most: 5.1, least: 0.4, altitude: 6012, pressure: 1013, sea: 1013, outside: -24, wind: { from: 1, speed: 9 }, radar: null, floor: 150, weight: 26000,
    engines: [0, 1].map(() => ({ speed: 0.92, fan: 0.9, heat: 760, nozzle: 0.2, oil: 330, flow: 0.7, thrust: 0.7, reheat: false })), throttles: [0.8, 0.8],
    fuel: { inside: 6400, capacity: 9500, outside: 0, flow: 1.4, joker: 3000, bingo: 2200, dump: false }, hydraulics: [1, 0.98], auxiliary: 0, cabin: 2800, stick: { right: 0, aft: 0, yaw: 0 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false,
    gear: 0, drive: () => 0, autopilot: { on: true, throttle: true, altitude: 6000, heading: null, speed: 750 / 3.6 }, director: null, mode: 'missile', armed: true,
    weapon: { name: 'pl15', station: 9, count: 4, ready: true, toward: { x: 0.1, y: 0.02, z: -1 }, time: 40 }, zone: { least: 3000, sure: 34000, most: 90000 },
    loads: [load(1, 'pl10'), load(2, 'pl10'), load(3, 'yj83k'), load(4, 'pl15'), load(5, 'pl15'), load(6, ''), load(7, ''), load(8, 'pl15'), load(9, 'pl15'), load(10, 'yj83k'), load(11, 'pl10'), load(12, 'pl10')],
    rounds: [{ name: 'pl15', time: 21, own: false }], gun: 150, shots: [], contacts: [target, { ...target, name: 'two', range: 62000, north: 58000, east: -22000, kind: 'unknown', chosen: false }, { ...target, name: 'friend', kind: 'friend', range: 9000, north: -4000, east: 8000, chosen: false }], target,
    scan: { on: true, mode: 'track', half: 60 * D, middle: 0, elevation: 0, bars: 4, sweep: 15 * D, tilt: 1 * D, range: 80000 }, cursor: { bearing: 0.3, range: 50000 }, threats: [{ name: 'x', letters: '18', bearing: 0.3, level: 'lock', airborne: true, place: null }, { name: 'y', letters: '6', bearing: -0.8, level: 'search', airborne: false, place: { north: 30000, east: -9000 } }],
    countermeasures: { chaff: 60, flares: 30, jamming: false }, route: [1, 2, 3].map((number) => ({ number, name: `point ${number}`, north: -20000 * number, east: 9000 * (number - 2), altitude: null })),
    steer: { number: 2, name: 'point 2', bearing: 190 * D, range: 40000, time: 145, off: 300, altitude: 5000 }, selected: { heading: 220 * D, course: 180 * D }, beacon: { bearing: 170 * D, range: 90000 }, landing: null, radios: ['124.000', '243.000'], code: '7077',
    cautions: [{ name: 'fuel_bingo', level: 'caution' }, { name: 'probe', level: 'advisory' }], caution: true, alarm: '', own: null,
    ...more,
  }
}
// --- end ---
const still = { speed: 0, fan: 0, heat: 0, nozzle: 0, oil: 0, flow: 0, thrust: 0, reheat: false }
const STATES: Record<string, Flight> = {
  flying: flying(),
  landing: flying({ gear: 1, alpha: 11 * D, landing: { across: 0.01, up: -0.02 }, radar: 180, mode: 'navigation', airspeed: 66, drive: (name) => (name === 'hook' ? 1 : 0.2) }),
  parked: flying({ path: null, airspeed: 0, true: 0, groundspeed: 0, mach: 0, altitude: 0, radar: 0, grounded: true, gear: 1, engines: [still, still], fuel: { inside: 0, capacity: 0, outside: 0, flow: 0, joker: 0, bingo: 0, dump: true }, hydraulics: [], loads: [], weapon: null, zone: null, contacts: [], target: null, scan: null, cursor: null, threats: [], route: [], steer: null, beacon: null, selected: { heading: 0, course: null }, radios: [], mode: 'navigation', cautions: [] }),
  wild: flying({ pitch: Math.PI / 2, roll: Math.PI, alpha: 3, load: 14, acceleration: 4, altitude: 24000, heading: -7, body: { forward: { x: 0, y: 1, z: 0 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 0, z: 1 } }, path: { x: 0, y: 1, z: 0 }, zone: { least: 0, sure: 0, most: 0 }, mode: 'gun', shots: [{ toward: { x: 0, y: 1, z: 0 }, range: 0 }, { toward: { x: 0, y: 1, z: 0.1 }, range: 900 }], landing: { across: 1, up: -1 }, gear: 1, alarm: 'terrain', cautions: CAUTIONS.map((name) => ({ name, level: 'warning' })) }),
}

// drawn is what a screen writes, each line with its place, after checking that every
// number handed to the canvas is one and that it is left as it was found. A Chinese
// character is filled as an outline and not written, so said gathers only the letters.
function drawn(own: screens.Own, f: Flight, screen: screens.Screen, language: Language): string[] {
  const said: string[] = [], state: Record<string, unknown> = {}
  let depth = 0
  const canvas = new Proxy(state, {
    get: (target, name: string) => name in target ? target[name] : name === 'measureText' ? (what: string) => ({ width: what.length * 10 }) : (...list: unknown[]) => {
      if (list.some((v) => typeof v === 'number' && !Number.isFinite(v))) throw new Error(`${screen}: ${name}(${list})`)
      if (name === 'fillText') said.push(String(list[0]))
      depth += name === 'save' ? 1 : name === 'restore' ? -1 : 0
    },
    set: (target, name: string, value) => ((target[name] = value), true),
  })
  screens.draw(canvas as unknown as Canvas, own, f, screen, language)
  expect(depth, screen).toBe(0)
  return said
}
const showing = (page: screens.Page, low = 0, lines = 0): screens.Own => ({ ...screens.fresh(), page: { left: page, middle: page, right: page }, low: { left_low: low, right_low: low }, lines })

describe('the J-15T’s screens', () => {
  it('draw every page in either language and any state', () => {
    for (const f of Object.values(STATES))
      for (const language of LANGUAGES)
        for (const screen of Object.keys(screens.SIZE) as screens.Screen[])
          screens.PAGES.forEach((page, k) => { for (const what of drawn(showing(page, k % 4, k % 2), f, screen, language)) expect(what, `${screen} ${page}`).not.toMatch(/NaN|undefined|Infinity|null/) })
  })
  it('are metric', () => {
    expect(drawn(showing('attitude'), flying(), 'middle', 'english')).toEqual(expect.arrayContaining(['750', '203°', '6012', 'IAS km/h', 'ALT m', '0.88', '12']))
    expect(drawn(showing('situation'), flying(), 'right', 'english')).toEqual(expect.arrayContaining(['40', '7000', '900', '1620', 'TWS']))
    expect(drawn(showing('stores', 1), flying(), 'right_low', 'english')).toEqual(expect.arrayContaining(['6400', '2200', '84']))
  })
  it('give each key that is lettered something to ask, and no key two things', () => {
    for (const f of Object.values(STATES)) for (const page of screens.PAGES) {
      const own = showing(page), numbers = screens.keys(own, f, 'left').map((one) => one.number)
      expect(new Set(numbers).size, page).toBe(numbers.length)
      expect(Math.min(...numbers)).toBeGreaterThanOrEqual(1)
      expect(Math.max(...numbers)).toBeLessThanOrEqual(22)
    }
    expect(screens.press(showing('map'), flying(), 'left', 23)).toBe('')
  })
  it('turn to the page their keys along the foot name, port to starboard', () => {
    expect([16, 15, 14, 13, 12].map((number) => screens.press(screens.fresh(), flying(), 'middle', number))).toEqual(screens.PAGES.map((page) => `page:middle:${page}`))
  })
  it('keep a radio’s channel and frequency clear of its name', () => {
    for (const language of LANGUAGES) {
      const rows = new Map<number, [number, number][]>()
      const canvas = { font: '', measureText: (what: string) => ({ width: what.length * 0.6 * Number.parseFloat(canvas.font) }), fillText: (what: string, x: number, y: number) => { const row = Math.round(y / 20); rows.set(row, [...(rows.get(row) ?? []), [x, x + canvas.measureText(what).width]]) } }
      const quiet = new Proxy(canvas as Record<string, unknown>, { get: (target, name: string) => target[name] ?? (() => undefined), set: (target, name: string, value) => ((target[name] = value), true) })
      screens.draw(quiet as unknown as Canvas, showing('map'), flying({ radios: ['12 305.000', '12 262.500'] }), 'upfront', language)
      expect(rows.size, language).toBeGreaterThan(4)
      for (const all of rows.values()) all.sort((a, b) => a[0] - b[0]).forEach(([from], k) => k && expect(from, language).toBeGreaterThan(all[k - 1][1]))
    }
  })
  it('hang every station of the flight model on the picture', () => {
    expect(Object.keys(screens.HANG).map(Number)).toEqual(flying().loads.map((one) => one.station))
  })
})

// glass is the head-up display's or the helmet's letters with their places, degrees.
function glass(put: (pen: Pen) => void) {
  const said: { words: string; x: number; y: number }[] = [], sound = (...list: number[]) => { if (!list.every(Number.isFinite)) throw new Error(String(list)) }
  put({ line: sound, path: (all) => sound(...all), ring: sound, dot: sound, text: (what, x, y) => { sound(x, y); said.push({ words: what, x: Math.atan(x) / D, y: Math.atan(y) / D }) } })
  return said
}

describe('the head-up display and the helmet', () => {
  it('draw in any state, language and with anything left off', () => {
    for (const f of Object.values(STATES)) for (const language of LANGUAGES) for (const less of [0, 1, 2]) for (const { words: what } of glass((pen) => hud.draw(pen, f, language, less))) expect(what).not.toMatch(/NaN|undefined|Infinity|null/)
    const aside = { forward: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: 0, y: 1, z: 0 } }
    for (const f of Object.values(STATES)) for (const { words: what } of glass((pen) => hud.glance(pen, { ...f, head: aside }, 'chinese'))) expect(what).not.toMatch(/NaN|undefined|Infinity|null/)
  })
  it('have the strokes of every Chinese character they write', () => {
    const used = new Set(['./j15t-hud.ts', './j15t-words.ts'].flatMap((name) => readFileSync(read(name), 'utf8').match(/[\u4e00-\u9fff]/g) ?? []))
    expect([...used].filter((character) => !words.STROKES[character]?.length)).toEqual([]) // tools/j15t/strokes.py
  })
  it('say what an anti-ship missile waits for, on the glass and the stores page', () => {
    const ship = { ...flying().target!, name: 'ship carrier', range: 90000, north: 0, east: 90000, kind: 'unknown', ship: true } as const, weapon = { name: 'yj83k', station: 3, count: 2, ready: true, toward: null, time: null }
    const at = (more: Partial<Flight>) => {
      const f = flying({ time: 100, mode: 'ground', weapon, contacts: [ship], target: ship, zone: null, rounds: [], ...more }), page = drawn(screens.fresh(), f, 'left', 'english')
      const said = [glass((pen) => hud.draw(pen, f, 'english')).map((one) => one.words), page]
      return said.map((all) => ['SAFE', 'NO SHIP', 'LAUNCH', 'HOLD', 'SHOOT'].filter((cue) => all.includes(cue)))
    }
    expect(at({})).toEqual([['LAUNCH'], ['LAUNCH']])
    expect(at({ target: null, contacts: [], weapon: { ...weapon, ready: false } })).toEqual([['NO SHIP'], ['NO SHIP']])
    expect(at({ target: flying().target, weapon: { ...weapon, ready: false } }), 'an aircraft is no ship').toEqual([['NO SHIP'], ['NO SHIP']])
    expect(at({ armed: false, weapon: { ...weapon, ready: false } })).toEqual([['SAFE'], ['SAFE']])
    expect(at({ weapon: { ...weapon, ready: false } })).toEqual([['HOLD'], ['HOLD']])
    const page = drawn(screens.fresh(), flying({ mode: 'ground', weapon, contacts: [ship], target: ship, rounds: [] }), 'left', 'english')
    expect(page).toEqual(expect.arrayContaining(['STA', '3', 'KM', '90', 'BRG', '090']))
  })
  it('lay the ladder on the world, and leave it off when asked', () => {
    const tens = (less: number) => glass((pen) => hud.draw(pen, flying({ steer: null, roll: 0 }), 'english', less)).filter((one) => one.words === '10')
    expect(tens(0).map((one) => Math.round(one.y))).toEqual([-10, -10])
    expect(tens(2)).toEqual([])
  })
  it('drawn larger than life in the HUD view, keep what lies on the world on it and grow the rest', () => {
    const shots = [{ toward: { x: 0.01, y: -0.02, z: -1 }, range: 200 }, { toward: { x: 0.03, y: -0.05, z: -1 }, range: 700 }], times = 1.7, { middle } = hud.LEGIBLE
    const f = flying({ roll: 0, steer: null, mode: 'gun', shots, weapon: { ...flying().weapon!, name: 'gun' } })
    const shapes = (more?: number) => {
      const lines: number[][] = [], paths: number[][] = [], letters: { what: string; x: number; y: number; size: number }[] = []
      hud.draw({ line: (...all) => lines.push(all), path: (all) => paths.push([...all]), ring: () => {}, dot: () => {}, text: (what, x, y, size) => letters.push({ what, x, y, size }) }, f, 'english', 0, more)
      return { lines, paths, letters }
    }
    const life = shapes(), large = shapes(times), seen = (all: number[]) => all.map((v, k) => (k % 2 ? middle + (v - middle) * times : v * times)) // as the pen lays it
    const said = (one: typeof life, what: string) => one.letters.filter((letter) => letter.what === what)
    expect(shapes(1)).toEqual(life)
    expect(said(large, '750')).toEqual(said(life, '750')) // laid out as ever, for the pen to enlarge
    // the chosen target's square: about the same place in the world, its side a mark's
    const square = (one: typeof life) => one.paths.filter((all) => all.length === 10 && Math.abs(all[2] - all[0] - 2 * Math.tan(0.62 * D)) < 1e-9)
    expect(square(life)).toHaveLength(1)
    expect(square(large)).toHaveLength(1)
    const centre = ([x0, y0, , , x1, y1]: number[]) => [(x0 + x1) / 2, (y0 + y1) / 2], close = (a: number[], b: number[]) => a.length === b.length && a.every((v, k) => Math.abs(v - b[k]) < 1e-9)
    expect(close(centre(square(life)[0]), [0.1, 0.02])).toBe(true)
    expect(close(seen(centre(square(large)[0])), [0.1, 0.02])).toBe(true)
    // the ladder's tens below the horizon: at the same height in the world, further out. Those above it come into view too
    const [tens, wide] = [said(life, '10'), said(large, '10').filter((one) => one.y < 0)]
    expect(tens).toHaveLength(2)
    expect(said(large, '10')).toHaveLength(4)
    expect(wide).toHaveLength(2)
    tens.forEach((one, k) => expect(close(seen([wide[k].x, wide[k].y]), [one.x * times, Math.tan(-10 * D)])).toBe(true))
    // the lines a fighter's wings touch: an angle on the world, the same however it is drawn
    const same = life.lines.filter((all) => large.lines.some((other) => close(seen(other), all)))
    expect(same).toHaveLength(2)
  })
  it('end the horizon clear of the readouts whose height it crosses near level flight', () => {
    for (const language of LANGUAGES) for (const gear of [0, 1]) for (const times of [1, 1.7]) {
      const lines: number[][] = [], letters: { what: string; x: number }[] = []
      const f = flying({ roll: 0, path: { x: 0, y: 0, z: -1 }, alpha: 12.3 * D, gear, steer: { ...flying().steer!, range: 108000 } }), high = hud.LEGIBLE.middle * (1 - 1 / times)
      hud.draw({ line: (...all) => lines.push(all), path: () => {}, ring: () => {}, dot: () => {}, text: (what, x) => letters.push({ what, x }) }, f, language, 0, times)
      const ends = lines.filter(([x0, y0, x1, y1]) => Math.abs(y0 - high) < 1e-9 && Math.abs(y1 - high) < 1e-9 && Math.abs(x1 - x0) > Math.tan(1 * D)).flatMap(([x0, , x1]) => [x0, x1])
      expect(ends).toHaveLength(20)
      const half = (what: string) => (words.runs(what).wide * Math.tan(0.54 * D)) / 2, side = Math.tan(8.95 * D)
      expect(letters.some((one) => one.what === '02  108' && Math.abs(one.x - side) < 1e-9)).toBe(true)
      expect(Math.max(...ends)).toBeLessThan(side - half('02  108'))
      expect(Math.min(...ends)).toBeGreaterThan(-side + half(language === 'english' ? 'A 12.3' : '攻角 12.3'))
    }
  })
  it('stand as large as they need to in the HUD view, within the picture', () => {
    const symbols = { field: hud.FIELD, legible: hud.LEGIBLE, draw: () => {} }, focal = 540 / Math.tan(30 * D)
    const scale = enlarged(symbols, 1080, focal)
    expect(scale * hud.LEGIBLE.letter * focal).toBeGreaterThan(10) // px, from 6 at life size
    expect((hud.FIELD.top - hud.LEGIBLE.middle) * scale + hud.LEGIBLE.middle).toBeLessThan(Math.tan(30 * D))
    expect((hud.FIELD.bottom - hud.LEGIBLE.middle) * scale + hud.LEGIBLE.middle).toBeGreaterThan(-Math.tan(30 * D))
  })
  it.runIf(points)('is told by the station how much larger it is drawn', () => {
    const symbols = station.start(desk().game, points!).symbols!, tens = (times: number) => {
      const out: number[] = []
      symbols.draw({ line: () => {}, path: () => {}, ring: () => {}, dot: () => {}, text: (what, _x, y) => { if (what === '10' && y < 0) out.push(y) } }, flying({ steer: null, roll: 0 }), times)
      return out
    }
    const { middle } = hud.LEGIBLE, low = Math.tan(-10 * D)
    expect(symbols.legible).toEqual(hud.LEGIBLE)
    expect(tens(1)).toEqual([expect.closeTo(low, 9), expect.closeTo(low, 9)])
    expect(tens(1.7)).toEqual([expect.closeTo(middle + (low - middle) / 1.7, 9), expect.closeTo(middle + (low - middle) / 1.7, 9)])
  })
  // faced is a head turned so far right and so far up, degrees
  const faced = (turn: number, rise = 0) => {
    const [s, c, u, v] = [Math.sin(turn * D), Math.cos(turn * D), Math.sin(rise * D), Math.cos(rise * D)]
    return { forward: { x: s * v, y: u, z: -c * v }, right: { x: c, y: 0, z: s }, up: { x: -s * u, y: v, z: c * u } }
  }
  it('keep the helmet dark while the pilot looks through the glass', () => {
    expect(glass((pen) => hud.glance(pen, flying({ head: faced(10) }), 'english'))).toEqual([])
    expect(glass((pen) => hud.glance(pen, flying({ head: faced(40) }), 'english')).map((one) => one.words)).toEqual(expect.arrayContaining(['750', '6010']))
  })
  it('keep the helmet dark over the instruments, and lit over the sill', () => {
    const sill = [[0, -20 * D], [90 * D, -40 * D]], lit = (turn: number, rise: number) => glass((pen) => hud.glance(pen, flying({ head: faced(turn, rise) }), 'english', sill)).length > 0
    expect([lit(0, -30), lit(45, -31), lit(-45, -31), lit(170, -41)]).toEqual([false, false, false, false])
    expect([lit(0, 30), lit(45, -29), lit(-45, -29), lit(170, -39)]).toEqual([true, true, true, true])
  })
  it.runIf(points?.cockpit.sill)('find every display under the cockpit’s own sill', () => {
    const { eye, screens: faces, sill } = points!.cockpit as unknown as { eye: number[]; screens: Record<string, number[][]>; sill: number[][] }
    for (const [name, corners] of Object.entries(faces)) {
      const [x, y, z] = [0, 1, 2].map((k) => corners.reduce((sum, p) => sum + p[k], 0) / corners.length - eye[k])
      const head = faced(Math.atan2(z, x) / D, Math.atan2(y, Math.hypot(x, z)) / D)
      expect(hud.outside(flying({ head }), sill), name).toBe(false)
    }
    for (const turn of [-120, -90, -60, 60, 90, 120]) expect(hud.outside(flying({ head: faced(turn) }), sill), `${turn}`).toBe(true)
  })
})

// desk is a game whose every wire remembers where it was put and what was done to it.
function desk(f: Flight | null = flying(), held: Record<string, number> = {}, taken = true) {
  const done: string[] = []
  const wires = new Proxy({} as Record<string, Wire>, {
    get: (_, name: string): Wire => ({ read: () => held[name] ?? 0, set: (v) => { held[name] = v; done.push(`${name} ${v}`) }, press: () => void done.push(name), pull: () => void done.push(`${name} pulled`), act: (way) => void done.push(`${name} by ${way}`) }),
  })
  const note = (what: string) => (...list: unknown[]) => void done.push([what, ...list].join(' ').trim())
  const game = { type: 'j15t', wires, act: note('act'), enter: (what: string, value: number) => { done.push(`enter ${what} ${Math.round(value * 1000) / 1000}`); return taken }, clear: note('clear'), hold: note('hold'), choose: note('choose'), select: note('select'), steer: note('steer'), language: () => 'chinese' } as unknown as Game
  const own = station.kept(points ?? { joints: {} }), w = station.wired(game, own, () => f)
  return { game, held, done, own, wires: w, press: (...names: string[]) => names.forEach((name) => w[name].press!()), ask: (...asked: string[]) => asked.forEach((one) => f && station.perform(game, own, f, one)) }
}

describe('the J-15T’s controls', () => {
  it('are tied to the game’s own by names it has', () => {
    const asked = new Set<string>()
    const wires = new Proxy({} as Record<string, Wire>, { get: (_, name: string) => { asked.add(name); return {} } })
    station.wired({ ...desk().game, wires }, station.kept({ joints: {} }), () => null)
    const from = engine.indexOf('function pit_wiring()'), wiring = engine.slice(from, engine.indexOf('pit_wires=w; return w; }', from))
    const missing = [...asked].filter((name) => !wiring.includes(`w.${name}=`) && !['upfront_volume_1', 'threat_power'].includes(name))
    expect(asked.size).toBeGreaterThan(60)
    expect(missing).toEqual([])
  })
  it('stand on the model, each turned switch with a place for each of its positions, and leave no key idle', () => {
    if (!points) return
    const { wires } = desk()
    expect(Object.keys(wires).filter((name) => !points.joints[name])).toEqual([])
    for (const [name, order] of Object.entries(station.TURNED)) expect((points.joints[name] as { positions?: number }).positions, name).toBe(order.length)
    const idle = Object.entries(points.joints).filter(([name, joint]) => (joint as { momentary?: boolean }).momentary && !wires[name]).map(([name]) => name)
    expect(idle.sort()).toEqual(['stick_event', 'suit_valve_test', 'throttle_communication_lateral', 'throttle_communication_longitudinal']) // the game has nothing for them
  })
  it('show what the game holds and put it where they are thrown', () => {
    const { wires, held } = desk(null, { master_arm: 1, battery: 0, jammer_mode: 4, flap: 0 })
    expect([wires.master_arm, wires.battery, wires.jammer_mode, wires.flap].map((one) => one.read!())).toEqual([0, 2, 3, 2])
    wires.master_arm.set!(1)
    wires.battery.set!(0)
    wires.launch_bar_switch.set!(0)
    wires.symbology_mode.set!(0)
    wires.brake_parking.set!(1)
    expect(held).toMatchObject({ master_arm: 0, battery: 2, launch_bar_switch: 1, symbology_reject: 2, brake_handle_twist: 1 })
    wires.brake_parking.set!(0)
    expect(held.brake_handle).toBe(0)
  })
  it('run the seat up and down its rails, with all that rides it and the eye', () => {
    if (!points) return
    const { wires, done } = desk(null, { seat_height: 0, seat_bucket: -0.4 })
    expect([wires.seat_bucket.read!(), wires.seat_height.read!()]).toEqual([-0.4, 1])
    wires.seat_height.act!(1)
    expect(done).toEqual(['seat_height by 1'])
    const { seat_bucket: bucket, seat_height: lever } = points.joints as Record<string, { motion: string; axis: number[]; drive: string; flown?: boolean; keys: number[][]; positions?: number }>
    expect(bucket).toMatchObject({ motion: 'slide', drive: 'cockpit.seat_bucket', flown: true }) // the names engine.ts stands the eye by (seat_rise)
    expect(bucket.axis[1]).toBeGreaterThan(0.9) // up is up
    const keys = bucket.keys
    expect([keys[0][0], keys[keys.length - 1][0]]).toEqual([-1, 1])
    expect(keys[keys.length - 1][1]).toBeCloseTo(-keys[0][1], 6)
    expect(keys[keys.length - 1][1]).toBeGreaterThan(0.03)
    expect(lever.positions).toBe(3)
    expect(Object.entries(points.joints).filter(([, one]) => (one as { parent?: string }).parent === 'seat_bucket').map(([name]) => name).sort()).toEqual(['seat_ejection', 'seat_safety'])
  })
  it('turn the fold’s handle a place at a time, and lock it spread', () => {
    const places = ['fold', 'hold', 'spread', 'lock'] // engine.ts FOLD_HANDLE
    let at = 3
    const { game } = desk(), wires: Record<string, Wire> = {
      wing_fold: { read: () => ({ spread: 0, lock: 0, hold: 1, fold: 2 })[places[at]] ?? 0, act: (way) => { at = Math.max(0, Math.min(3, at + way)) } },
      wing_fold_pull: { read: () => (places[at] === 'lock' ? 0 : 1) },
    }
    const fold = station.wired({ ...game, wires }, station.kept({ joints: {} }), () => null).wing_fold, seen: string[] = []
    for (const to of [0, 1, 2, 1, 2]) {
      fold.set!(to)
      seen.push(`${places[at]} ${fold.read!()}`)
    }
    expect(seen).toEqual(['fold 0', 'hold 1', 'lock 2', 'hold 1', 'lock 2'])
  })
  it('type a radio, a time, a height, a speed, a course and a waypoint in the pilot’s units', () => {
    const at = desk(flying({ variation: 2 * D })), type = (place: string, digits: string) => at.ask(`type:${place}`, ...[...digits].map((one) => `digit:${one}`), 'enter')
    type('radio_one', '12450')
    type('timer', '0230')
    type('altitude', '6000')
    type('speed', '720')
    type('course', '088')
    type('waypoint', '3')
    expect(at.done).toEqual(['enter radio_one 124.5', 'enter timer 150', 'enter altitude 6000', 'enter speed 200', `enter course ${Math.round(90 * D * 1000) / 1000}`, 'steer 3'])
    expect(at.own.screens.entry).toBeNull()
    type('waypoint', '9')
    expect(at.own.screens.entry).toMatchObject({ digits: '9', wrong: true })
    at.ask('digit:1')
    expect(at.own.screens.entry).toMatchObject({ digits: '1', wrong: false })
  })
  it('work the key panel’s lines by the keys beside them', () => {
    const at = desk()
    const by = (name: string) => { at.own.screens.entry = null; at.press(name); return at.own.screens.entry as screens.Own['entry'] }
    expect([1, 5, 6, 10].map((k) => by(`upfront_option_${k}`)?.place)).toEqual(['radio_one', 'bingo', 'radio_two', 'timer'])
    at.press('upfront_menu')
    expect([1, 2, 6, 7, 5].map((k) => by(`upfront_option_${k}`)?.place)).toEqual(['heading', 'altitude', 'course', 'speed', undefined])
    at.press('upfront_communication', 'upfront_communication')
    expect(at.own.screens.entry?.place).toBe('radio_two')
  })
  it('hold, let go, steer, choose, scale and change mode by the displays’ keys', () => {
    const at = desk()
    at.ask('hold:barometric', 'hold:select', 'step:1', 'step:-1', 'target', 'reach:1', 'mode:air', 'mode:navigation', 'mode:ground', 'weapon:pl10', 'turn:course.left')
    expect(at.done).toEqual(['hold', 'hold select', 'steer 3', 'steer 1', 'choose two', 'act range.up', 'act mode.air', 'act mode.ground', 'select pl10', 'act course.left'])
    at.ask(...Array<string>(9).fill('range:-1'))
    expect(at.own.screens.range).toBe(10000)
    at.ask(...Array<string>(9).fill('range:1'))
    expect(at.own.screens.range).toBe(320000)
    at.press('display_left_button_16', 'display_right_low_button_3')
    expect(at.own.screens.page.left).toBe('attitude')
    expect(at.own.screens.low.right_low).toBe(2)
  })
  it('step through the ships alone while the radar works the sea, and the aircraft alone in the air', () => {
    const ship = { ...flying().target!, name: 'ship carrier', range: 90000, kind: 'unknown', chosen: false, ship: true } as const, contacts = [...flying().contacts, ship]
    const sea = desk(flying({ mode: 'ground', contacts, target: null })), air = desk(flying({ contacts }))
    sea.ask('target')
    air.ask('target', 'target')
    expect([sea.done, air.done]).toEqual([['choose ship carrier'], ['choose two', 'choose two']])
  })
  it('do nothing on a dark display', () => {
    const at = desk(flying({ power: { battery: true, main: false } }))
    at.press('display_left_button_16')
    expect(at.own.screens.page.left).toBe('stores')
  })
})

describe('the J-15T’s lamps', () => {
  const ALL = ['attack_fast', 'attack_slow', 'attack_speed', 'auxiliary_ready', 'extinguisher', 'fire_left', 'fire_right', 'gear_left', 'gear_nose', 'gear_right', 'gear_warning', 'hook_light', 'launch_ready', 'master_caution', 'selector_air', 'selector_ground', 'selector_navigation', 'threat_power', 'warning_fold', 'warning_gear', 'warning_launch_bar', 'warning_missile', 'warning_probe', 'warning_terrain', 'warning_wave']
  const calm = { cautions: [], caution: false, threats: [], mode: 'navigation' } as const
  const on = (more: Partial<Flight> = {}) => [...station.lit(flying({ ...calm, ...more } as Partial<Flight>), ALL)]
  const drives = (...names: string[]) => ({ drive: (name: string) => (names.includes(name) ? 1 : 0) })

  it('are those the model has', () => { if (points) expect(Object.keys(points.cockpit.lamps!).sort()).toEqual(ALL) })
  it('are all dark without power and all lit by the test', () => {
    expect(on({ power: { battery: false, main: false } })).toEqual([])
    expect(on({ lights: { ...flying().lights, test: true } })).toEqual(ALL)
    expect(on()).toEqual(['selector_navigation', 'threat_power'])
  })
  it('index the angle of attack on the approach alone, two at once between', () => {
    const at = (degrees: number, more: Partial<Flight> = {}) => on({ gear: 1, alpha: degrees * D, ...more }).filter((name) => name.startsWith('attack'))
    expect([8, 10, 11, 12, 14].map((degrees) => at(degrees))).toEqual([['attack_fast'], ['attack_fast', 'attack_speed'], ['attack_speed'], ['attack_slow', 'attack_speed'], ['attack_slow']])
    expect(at(11, { gear: 0 })).toEqual([])
    expect(at(11, { grounded: true })).toEqual([])
  })
  it('show what is out, and the jet held ready on the catapult', () => {
    expect(on(drives('hook', 'fold', 'bar', 'probe'))).toEqual(expect.arrayContaining(['hook_light', 'warning_fold', 'warning_launch_bar', 'warning_probe']))
    expect(on({ ...drives('holdback'), throttles: [0.3, 0.3] })).not.toContain('launch_ready')
    expect(on({ ...drives('holdback'), throttles: [2, 2] })).toContain('launch_ready')
  })
  it('wave the jet off below the beam', () => {
    expect(on({ gear: 1, time: 0.1, landing: { across: 0, up: -1 * D } })).toContain('warning_wave')
    expect(on({ gear: 1, time: 0.1, landing: { across: 0, up: 0 } })).not.toContain('warning_wave')
  })
})

describe('the cockpit', () => {
  it('has a word in both languages for every caution', () => { for (const name of CAUTIONS) for (const language of LANGUAGES) expect(words.say(words.CAUTIONS[name], language), name).not.toBe('') })
  it('lays each face on a glass the model has, darkens them by their switch, and hears no beam with its switch off', () => {
    if (!points) return
    const { game } = desk(), seat = station.start(game, points), f = flying({ landing: { across: 0, up: -0.02 }, gear: 1, time: 0.1 })
    seat.step!(f, 0.02)
    for (const face of seat.faces) expect(Object.keys((face.round ? points.cockpit.dials : points.cockpit.screens)!), face.glass).toContain(face.glass)
    expect(seat.faces.filter((face) => !face.reflective).every((face) => face.bright!(f) > 0.5)).toBe(true)
    seat.wires.display_night.press!()
    expect(seat.faces[0].bright!(f)).toBeLessThan(0.4)
    seat.wires.display_power.set!(0)
    expect(seat.faces.filter((face) => !face.reflective).map((face) => face.bright!(f))).toEqual([0, 0, 0, 0, 0, 0])
    expect([...seat.lamps!(f)]).toContain('warning_wave')
    seat.wires.landing_beam.set!(0)
    expect([...seat.lamps!(f)]).not.toContain('warning_wave')
  })
})
