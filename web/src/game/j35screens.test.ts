// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'

import type { Points } from './cockpit'
import { start } from './j35cockpit'
import { CLEAR, FIELD, LEGIBLE, draw as look, visible } from './j35hud'
import { CAUTIONS, PAGES, SIDES, TOPICS, begin, clear, display, fresh, keys, options, pick, press, spot, standby, type, upfront, value, type View } from './j35screens'
import { enlarged } from './seat'
import { CAUTIONS as NAMES, type Canvas, type Contact, type Flight, type Game, type Language, type Pen, type Station, type Wire } from './station'

// Every line of words the displays write goes through chinese.ts: said keeps them.
const said = vi.hoisted(() => [] as string[])
vi.mock('./chinese', () => ({ write: (_on: unknown, words: string) => (said.push(words), words.length * 10) }))

const D = Math.PI / 180

// flying is the jet at 6.2 km in a gentle right turn, two compass points east of north,
// with three contacts, its bay full and two PL-15s and a YJ-83K under the wings.
function flying(more: Partial<Flight> = {}): Flight {
  const roll = 20 * D, body = { forward: { x: Math.sin(22 * D), y: 0, z: -Math.cos(22 * D) }, right: { x: Math.cos(22 * D) * Math.cos(roll), y: -Math.sin(roll), z: Math.sin(22 * D) * Math.cos(roll) }, up: { x: Math.cos(22 * D) * Math.sin(roll), y: Math.cos(roll), z: Math.sin(22 * D) * Math.sin(roll) } }
  const toward = (bearing: number, rise: number) => ({ x: Math.sin(bearing) * Math.cos(rise), y: Math.sin(rise), z: -Math.cos(bearing) * Math.cos(rise) })
  const contact = (name: string, bearing: number, range: number, more: Partial<Contact>): Contact => ({
    name, type: 'f35a', toward: toward(bearing, 2 * D), north: range * Math.cos(bearing), east: range * Math.sin(bearing), altitude: 8200, heading: 215 * D, speed: 270, range, closure: 505, kind: 'hostile', source: 'radar', chosen: false, ...more,
  })
  const target = contact('one', 27 * D, 41000, { chosen: true })
  return {
    time: 100.1, clock: 45296, day: 20811, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false },
    body, head: body, path: toward(23 * D, -3 * D), heading: 22 * D, variation: -5 * D, track: 23 * D, pitch: 0, roll, alpha: 4.2 * D, slip: 0, side: 0.05, position: { latitude: 21.35, longitude: 118.72, altitude: 6210 }, grounded: false,
    airspeed: 205, true: 285, groundspeed: 292, mach: 0.9, climb: -15, acceleration: 0.05, load: 1.4, most: 6.8, least: -0.3, altitude: 6210, pressure: 1013, sea: 1011, outside: -25, wind: { from: 240 * D, speed: 12 }, radar: null, floor: 150, weight: 23800,
    engines: [{ speed: 0.96, fan: 0.93, heat: 742, nozzle: 0.31, oil: 320, flow: 1.12, thrust: 0.88, reheat: false }, { speed: 0.97, fan: 0.94, heat: 751, nozzle: 0.55, oil: 318, flow: 3.4, thrust: 1.3, reheat: true }], throttles: [0.9, 1.4],
    fuel: { inside: 6150, capacity: 8300, outside: 0, flow: 4.52, joker: 3200, bingo: 2300, dump: false }, hydraulics: [1, 0.98], auxiliary: 0, cabin: 2300, stick: { right: 0.1, aft: 0.2, yaw: 0 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false,
    gear: 0, drive: (name) => (name === 'bay.right' ? 0.6 : 0),
    autopilot: { on: true, throttle: true, altitude: 6500, heading: null, speed: 210 }, director: { pitch: 2 * D, roll: -8 * D }, mode: 'missile', armed: true,
    weapon: { name: 'pl15', station: 6, count: 6, ready: true, toward: toward(27 * D, 2 * D), time: 48 }, zone: { least: 2500, sure: 34000, most: 82000 },
    loads: [
      { station: 2, fixture: 'launcher', name: 'pl15', count: 1 }, { station: 3, fixture: 'rack', name: 'yj83k', count: 1 }, { station: 4, fixture: 'bay', name: 'pl15', count: 1 }, { station: 5, fixture: 'bay', name: 'pl10', count: 1 },
      { station: 6, fixture: 'bay', name: 'pl15', count: 1 }, { station: 7, fixture: 'bay', name: 'pl15', count: 1 }, { station: 8, fixture: 'bay', name: 'pl10', count: 1 }, { station: 9, fixture: 'bay', name: 'pl15', count: 1 },
      { station: 10, fixture: 'launcher', name: '', count: 0 }, { station: 11, fixture: 'launcher', name: 'pl15', count: 1 },
    ],
    rounds: [{ name: 'pl15', time: 21, own: false }], gun: 0, shots: [], contacts: [target, contact('two', 14 * D, 62000, { kind: 'unknown', altitude: 10400, heading: 170 * D }), contact('three', 48 * D, 18000, { kind: 'friend', type: 'j15t', altitude: 5900, heading: 30 * D, closure: -20 })], target,
    scan: { on: true, mode: 'track', half: 40 * D, middle: 5 * D, elevation: 0, bars: 4, sweep: -12 * D, tilt: 3 * D, range: 80000 }, cursor: { bearing: -20 * D, range: 50000 },
    threats: [{ name: 'a', letters: '35', bearing: 5 * D, level: 'lock', airborne: true, place: null }, { name: 'b', letters: 'SY', bearing: -70 * D, level: 'search', airborne: false, place: { north: 9000, east: -52000 } }],
    countermeasures: { chaff: 48, flares: 60, jamming: true }, route: [1, 2, 3].map((number) => ({ number, name: '', north: 21000 * number - 30000, east: 14000 * number - 16000, altitude: null })),
    steer: { number: 3, name: '', bearing: 38 * D, range: 42000, time: 144, off: 300, altitude: 7000 }, selected: { heading: 60 * D, course: 35 * D }, beacon: { bearing: 200 * D, range: 88000 }, landing: null, radios: ['124.000', '243.000'], code: '5321',
    cautions: [{ name: 'fuel_home', level: 'caution' }, { name: 'generator_left', level: 'caution' }, { name: 'engine_fire_right', level: 'warning' }, { name: 'satellite', level: 'advisory' }], caution: true, alarm: '', own: null,
    ...more,
  }
}

const quiet = flying({
  power: { battery: true, main: false }, path: null, contacts: [], target: null, threats: [], weapon: null, zone: null, scan: null, cursor: null, loads: [], rounds: [], cautions: [], director: null, steer: null, beacon: null, route: [], radios: [],
  airspeed: 0, true: 0, groundspeed: 0, mach: 0, climb: 0, altitude: 0, fuel: { inside: 0, capacity: 0, outside: 0, flow: 0, joker: 0, bingo: 0, dump: false }, hydraulics: [0, 0], engines: [], throttles: [], mode: 'navigation',
})
const wild = flying({ pitch: Math.PI / 2, roll: Math.PI, alpha: 3, side: 4, load: 14, climb: -400, altitude: 24000, mach: 2.6, heading: -7, radar: 3, gear: 1, landing: { across: 1, up: -1 }, fuel: { inside: 9000, capacity: 8300, outside: 900, flow: 0, joker: 1, bingo: 2, dump: true }, cautions: NAMES.map((name) => ({ name, level: 'caution' as const })) })
const LANGUAGES: Language[] = ['chinese', 'english']

// written is what a drawing writes, after checking that every number handed to the
// canvas is one and that it is left as it was found.
function written(draw: (on: Canvas) => void): string[] {
  said.length = 0
  let depth = 0
  const kept: Record<string, unknown> = {}
  const canvas = new Proxy(kept, {
    get: (target, name: string) =>
      name in target
        ? target[name]
        : (...list: unknown[]) => {
            if (list.some((v) => typeof v === 'number' && !Number.isFinite(v))) throw new Error(`${name}(${list})`)
            depth += name === 'save' ? 1 : name === 'restore' ? -1 : 0
          },
    set(target, name: string, v) {
      target[name] = v
      return true
    },
  })
  draw(canvas as unknown as Canvas)
  expect(depth).toBe(0)
  return [...said]
}
const showing = (page: View['pages']['left']): View => ({ ...fresh(), pages: { left: page, centre: page, right: page } })

describe('the displays', () => {
  it('draw every page in any state, in both languages, and write no gaps', () => {
    for (const state of [flying(), quiet, wild])
      for (const language of LANGUAGES) {
        for (const page of PAGES) for (const side of SIDES) for (const words of written((on) => display(on, side, showing(page), state, language))) expect(words, page).not.toMatch(/NaN|undefined|null|Infinity|^$/)
        for (const topic of TOPICS) for (const words of written((on) => upfront(on, { ...fresh(), topic }, state, language))) expect(words, topic).not.toMatch(/NaN|undefined|null|Infinity|^$/)
        written((on) => standby(on, state))
      }
  })

  it('have every caution in both languages, and leave no Chinese in English', () => {
    for (const name of NAMES) {
      expect(CAUTIONS[name][0], name).toMatch(/[\u4e00-\u9fff]/)
      expect(CAUTIONS[name][1], name).toMatch(/^[ -~]+$/)
    }
    const all = (language: Language) => [...PAGES.flatMap((page) => written((on) => display(on, 'left', showing(page), wild, language))), ...TOPICS.flatMap((topic) => written((on) => upfront(on, { ...fresh(), topic }, wild, language)))].join('')
    expect(all('english')).not.toMatch(/[\u4e00-\u9fff]/)
    expect(all('chinese')).toMatch(/[\u4e00-\u9fff]/)
  })

  it('read true directions less the variation, as a compass does', () => {
    expect(written((on) => display(on, 'left', showing('flight'), flying(), 'english'))).toContain('027') // 22 degrees true, 5 west
    expect(written((on) => display(on, 'left', showing('map'), flying(), 'english'))).toContain('043')
  })
  it('gives where the jet is on the map, in degrees and minutes', () => {
    const at = (latitude: number, longitude: number) => written((on) => display(on, 'left', showing('map'), { ...flying(), position: { latitude, longitude, altitude: 6210 } }, 'english'))
    expect(at(21.35, 118.72)).toEqual(expect.arrayContaining(["N 21° 21.00'", "E 118° 43.20'"]))
    expect(at(-0.5, -177.99999)).toEqual(expect.arrayContaining(["S 0° 30.00'", "W 178° 0.00'"]))
  })

  it('turn the page by the keys along the top and the foot, and swap with the middle one', () => {
    const view = fresh(), f = flying()
    for (const [number, page] of [[1, 'flight'], [2, 'map'], [3, 'radar'], [4, 'stores'], [5, 'defence'], [17, 'engine'], [16, 'fuel'], [15, 'system']] as const) {
      expect(press(view, 'left', number, f)).toBe('')
      expect(view.pages.left).toBe(page)
    }
    press(view, 'left', 13, f)
    expect(view.pages).toEqual({ left: 'map', centre: 'system', right: 'flight' })
    press(view, 'centre', 13, f)
    expect(view.pages.centre).toBe('system')
    for (const number of [0, 14, 25, NaN]) expect(press(view, 'right', number, f)).toBe('')
  })

  it('ask the jet for what stands beside a side key', () => {
    const f = flying(), ask = (page: View['pages']['left'], number: number) => press(showing(page), 'left', number, f)
    expect(ask('stores', 6)).toBe('weapon:pl15')
    expect(ask('stores', 7)).toBe('weapon:yj83k')
    expect(ask('stores', 8)).toBe('weapon:pl10')
    expect(ask('stores', 9)).toBe('')
    expect(ask('radar', 12)).toBe('target')
    expect(ask('radar', 18)).toBe('act:radar.silent')
    expect(ask('flight', 24)).toBe('load')
    const view = showing('map')
    for (let i = 0; i < 9; i++) press(view, 'left', 7, f)
    expect(view.range).toBe(10)
    for (let i = 0; i < 9; i++) press(view, 'left', 6, f)
    expect(view.range).toBe(640)
  })

  it('stand each label level with its key', () => {
    // tools/j35 panels.py: 27 mm between the keys along the top, 26 mm down the sides, 5 dots to a millimetre
    expect(spot(1)).toMatchObject({ x: 110, edge: 'top' })
    expect(spot(6)).toMatchObject({ y: 117.5, edge: 'right' })
    expect(spot(13)).toMatchObject({ x: 650, edge: 'foot' })
    expect(spot(18)).toMatchObject({ y: 897.5, edge: 'left' })
    for (const page of PAGES) for (const number of Object.keys(keys(showing(page), 'left', flying(), 'chinese'))) expect(Number(number)).toBeLessThanOrEqual(24)
  })
})

describe('the up-front panel', () => {
  it('has ten lines on every page, and opens the place beside a key', () => {
    for (const topic of TOPICS) expect(options({ ...fresh(), topic }, flying(), 'chinese')).toHaveLength(10)
    const view = fresh()
    expect(pick(view, 1, flying())).toBe('')
    expect(view.typed).toEqual({ place: 'radio_one', digits: '', wrong: false })
    pick(view, 1, flying())
    expect(view.typed).toBeNull()
    expect(pick({ ...fresh(), topic: 'held' }, 3, flying())).toBe('hold:barometric')
  })

  it('takes digits, starts again after a wrong one, and clears', () => {
    const view = fresh()
    type(view, '4')
    expect(view.typed).toBeNull()
    begin(view, 'altitude')
    for (const digit of '12345678') type(view, digit)
    expect(view.typed?.digits).toBe('123456')
    view.typed = { ...view.typed!, wrong: true }
    type(view, '7')
    expect(view.typed).toEqual({ place: 'altitude', digits: '7', wrong: false })
    clear(view)
    expect(view.typed?.digits).toBe('')
    clear(view)
    expect(view.typed).toBeNull()
  })

  it('reads a number in its place’s own units', () => {
    const read = (place: NonNullable<View['typed']>['place'], digits: string) => value({ place, digits, wrong: false }, -5 * D)
    expect(read('radio_one', '124500')).toBe(124.5)
    expect(read('radio_one', '12')).toBeNull()
    expect(read('code', '7000')).toBe(7000)
    expect(read('code', '700')).toBeNull()
    expect(read('speed', '720')).toBe(200)
    expect(read('heading', '90')).toBeCloseTo(85 * D)
    expect(read('heading', '2')).toBeCloseTo(357 * D)
    expect(read('heading', '361')).toBeNull()
    expect(read('timer', '130')).toBe(90)
    expect(read('floor', '')).toBeNull()
  })
})

describe('the head-up display', () => {
  const symbols = (f: Flight, scale = 1) => {
    const words: string[] = [], rings: number[][] = [], paths: number[][] = [], lines: number[][] = [], places: { line: string; left: number; right: number; low: number; high: number }[] = []
    const whole = (...list: number[]) => { for (const v of list) if (!Number.isFinite(v)) throw new Error(`${list}`) }
    const pen: Pen = { line: (...ends) => { whole(...ends); lines.push(ends) }, path: (points) => { whole(...points); paths.push([...points]) }, ring: (x, y, r) => { whole(x, y, r); rings.push([x, y, r]) }, dot: whole, text: (line, x, y, size, align, turn) => { whole(x, y, size, turn); words.push(line); const wide = line.length * 0.6 * size, left = x - wide * { left: 0, center: 0.5, right: 1 }[align]; places.push({ line, left, right: left + wide, low: y - size / 2, high: y + size / 2 }) } }
    look(pen, f, scale)
    return { words, rings, paths, lines, places }
  }
  const level = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } } // the wings level, the nose on the horizon
  it('draws in any state, in letters alone', () => {
    for (const f of [flying(), quiet, wild]) for (const words of symbols(f).words) expect(words).toMatch(/^[ -~]+$/)
  })

  it('lays the flight path where the jet goes', () => {
    // one degree right of the nose and three below it, the wings level
    const [ring] = symbols(flying({ body: level, roll: 0, mode: 'navigation', path: { x: Math.tan(D), y: -Math.tan(3 * D), z: -1 } })).rings
    expect(ring[0]).toBeCloseTo(Math.tan(D))
    expect(ring[1]).toBeCloseTo(-Math.tan(3 * D))
    expect(FIELD.left).toBeLessThan(0)
  })

  // everything there is to say
  const full = (more: Partial<Flight> = {}) => flying({ time: 100, body: level, roll: 0, heading: 0, path: { x: 0, y: -Math.tan(3 * D), z: -1 }, radar: 1480, altitude: 14850, airspeed: 390, ...more })

  it('keeps every word where the pilot sees the glass, and clear of the others', () => {
    for (const f of [full(), full({ mode: 'navigation' }), full({ armed: false, weapon: { ...flying().weapon!, name: 'yj83k' } }), full({ mode: 'ground', target: null, weapon: { ...flying().weapon!, name: 'yj83k', ready: false } })]) for (const scale of [1, 2]) {
      const { places } = symbols(f, scale)
      expect(places.length).toBeGreaterThan(12)
      for (const one of places) for (const x of [one.left, one.right]) for (const y of [one.low, one.high]) expect(visible(x, y), one.line).toBe(true)
      const crossed = places.flatMap((a, k) => places.slice(k + 1).filter((b) => a.left < b.right && b.left < a.right && a.low < b.high && b.low < a.high).map((b) => `${a.line} on ${b.line}`))
      expect(crossed).toEqual([])
    }
  })

  it('keeps the pitch lines off every readout, however the jet is banked, at life size and enlarged', () => {
    for (const mode of ['navigation', 'missile'] as const) for (const scale of [1, 2]) for (const pitch of [-6, 1, 7]) for (let bank = 0; bank < 360; bank += 5) {
      const { lines, places } = symbols(full({ mode, roll: bank * D, pitch: pitch * D, target: null, weapon: { ...flying().weapon!, toward: null } }), scale), size = Math.tan(0.62 * D) * 0.8
      const figure = (one: (typeof places)[number]) => /^\d+$/.test(one.line) && Math.abs(one.high - one.low - size) < 1e-9
      const crossed = places.filter((one) => !figure(one) && lines.some(([x0, y0, x1, y1]) => Array.from({ length: 41 }, (_, k) => k / 40).some((k) => { const x = x0 + (x1 - x0) * k, y = y0 + (y1 - y0) * k; return x > one.left && x < one.right && y > one.low && y < one.high })))
      const under = places.filter(figure).flatMap((a) => places.filter((b) => !figure(b) && a.left < b.right && b.left < a.right && a.low < b.high && b.low < a.high))
      // a horizon above the nose or below it is let lie on the heading and the cue
      const free = (one: { low: number; high: number }) => pitch !== 1 && (one.low > Math.tan(3.3 * D) || one.high < -Math.tan(9.4 * D))
      expect([...crossed, ...under].filter((one) => !free(one)).map((one) => one.line), `${mode} ${scale} ${pitch} ${bank}`).toEqual([])
    }
  })

  it("strikes out the weapon's name, and no more, while the master switch is safe", () => {
    for (const [name, count] of [['pl15', 4], ['yj83k', 12]] as const) {
      const struck = (armed: boolean) => {
        const { places, paths } = symbols(full({ armed, weapon: { ...flying().weapon!, name, count } })), words = places.find((one) => one.line.endsWith(` ${count}`))!
        return paths.filter((path) => path.length === 4 && path[1] === path[3] && path[0] <= words.left && path[1] > words.low && path[1] < words.high).map((path) => (path[2] - words.right) / D)
      }
      expect(struck(true)).toEqual([])
      const [past, ...more] = struck(false)
      expect(more).toEqual([])
      expect(Math.abs(past)).toBeLessThan(0.3) // under a letter
    }
  })

  it('grows for the HUD view, what lies on the world staying on it', () => {
    const f = full({ mode: 'missile', path: { x: Math.tan(D), y: -Math.tan(3 * D), z: -1 }, target: { ...flying().target!, toward: { x: Math.tan(5 * D), y: -Math.tan(4 * D), z: -1 } }, weapon: { ...flying().weapon!, toward: { x: Math.tan(4 * D), y: -Math.tan(2 * D), z: -1 } } })
    const life = symbols(f), scale = 2, large = symbols(f, scale), pitch = f.pitch / D
    expect(large.rings.map(([x, y, r]) => [x * scale, y * scale, r])).toEqual(life.rings.map((ring) => ring.map((v) => expect.closeTo(v, 12)))) // the flight path and the missile's eye
    expect(life.rings.length).toBe(2)
    const box = (from: typeof life) => { const [path] = from.paths.filter((one) => one.length === 10 && Math.abs(one[2] - one[0] - Math.tan(0.8 * D) * 2) < 1e-9); return [(path[0] + path[2]) / 2, (path[1] + path[5]) / 2] }
    expect(box(large).map((v) => v * scale)).toEqual(box(life).map((v) => expect.closeTo(v, 12)))
    // each pitch line's figure at its own height above the horizon
    for (const [from, by] of [[life, 1], [large, scale]] as const) {
      const figures = from.places.filter((one) => /^\d+$/.test(one.line) && Math.abs(one.high - one.low - Math.tan(0.62 * D) * 0.8) < 1e-9)
      expect(figures.length).toBeGreaterThan(1) // one line's, at both its ends
      for (const one of figures) expect(Math.abs(Math.atan(((one.low + one.high) / 2) * by) / D + pitch), one.line).toBeCloseTo(Number(one.line), 6)
    }
    const speed = (from: typeof life) => from.places.find((one) => one.line === String(Math.round(f.airspeed * 3.6)))
    expect(speed(large)).toEqual(speed(life)) // laid out as ever, for the pen to enlarge
  })

  it('points the way to a target behind the frame, as to one off the glass', () => {
    const boxed = (across: number, up: number) => symbols(full({ target: { ...flying().target!, toward: { x: Math.tan(across * D), y: Math.tan(up * D), z: -1 } } })).paths
      .some((path) => path.length === 10 && Math.abs((path[0] + path[2]) / 2 - Math.tan(across * D)) < 1e-9 && Math.abs((path[1] + path[5]) / 2 - Math.tan(up * D)) < 1e-9)
    expect(boxed(6, -5)).toBe(true)
    expect(boxed(9, -11)).toBe(false)
    expect(boxed(20, 0)).toBe(false)
  })

  it('says to shoot only while the switch is armed and a shot would count', () => {
    const says = (more: Partial<Flight>) => symbols(flying({ time: 100, ...more })).words.includes('SHOOT')
    expect(says({})).toBe(true)
    expect(says({ armed: false })).toBe(false)
    expect(says({ weapon: { ...flying().weapon!, ready: false } })).toBe(false)
    expect(says({ mode: 'navigation' })).toBe(false)
  })

  describe('with the anti-ship missile', () => {
    const ship: Contact = { ...flying().target!, name: 'ship carrier', type: '', altitude: 0, range: 90000, kind: 'unknown', ship: true }, weapon = { name: 'yj83k', station: 3, count: 2, ready: false, toward: null, time: null }
    const sea = (more: Partial<Flight> = {}) => flying({ time: 100, mode: 'ground', weapon, contacts: [ship], target: ship, zone: null, rounds: [], ...more })
    const CUES = ['SAFE', 'NO SHIP', 'SHOOT', 'READY', 'HOLD']

    it('says on the glass, the radar and the stores page what it waits for', () => {
      const says = (f: Flight) => [symbols(f).words, ...(['radar', 'stores'] as const).map((page) => written((on) => display(on, 'left', showing(page), f, 'english')))].map((all) => CUES.filter((cue) => all.includes(cue)))
      expect(says(sea({ weapon: { ...weapon, ready: true } }))).toEqual([['SHOOT'], ['SHOOT'], ['READY']])
      expect(says(sea({ contacts: [], target: null }))).toEqual([['NO SHIP'], ['NO SHIP'], ['NO SHIP']])
      expect(says(sea({ target: flying().target })), 'an aircraft is no ship').toEqual([['NO SHIP'], ['NO SHIP'], ['NO SHIP']])
      expect(says(sea())).toEqual([['HOLD'], ['HOLD'], ['HOLD']])
      expect(says(sea({ armed: false }))).toEqual([[], ['SAFE'], ['SAFE']]) // struck through on the glass
      expect(says(flying({ time: 100, weapon: { ...flying().weapon!, ready: false } })), 'no other weapon waits for a ship').toEqual([[], [], []])
    })

    it('gives a ship no height', () => {
      const page = (contact: Contact, name: 'map' | 'radar') => written((on) => display(on, 'left', showing(name), sea({ contacts: [contact], target: contact, scan: { ...flying().scan!, mode: 'ground', range: 150000 } }), 'english'))
      const height = (words: string) => /(^| )0\.0( |$)/.test(words)
      for (const name of ['map', 'radar'] as const) {
        expect(page({ ...ship, ship: false }, name).some(height)).toBe(true)
        expect(page(ship, name).some(height)).toBe(false)
      }
    })
  })
})

const file = fileURLToPath(new URL('../assets/j35-cockpit.json', import.meta.url))
describe.runIf(existsSync(file))('the cockpit at work', () => {
  const points = JSON.parse(existsSync(file) ? readFileSync(file, 'utf8') : '{}') as Points & { cockpit: { screens: Record<string, unknown> } }
  const sit = (f = flying(), refuse = false): { done: string[]; made: Station; push: (...names: string[]) => void } => {
    const done: string[] = [], note = (what: string) => (...list: unknown[]) => void done.push([what, ...list].join(' ').trim())
    const wires: Record<string, Wire> = { master_caution: { press: note('master_caution') }, jammer_mode: { read: () => 4, set: note('jammer_mode') }, upfront_brightness: { read: () => 0.5, set: () => {} } }
    const game: Game = {
      type: 'j35', wires, act: note('act'), enter: (what, v) => { done.push(`enter ${what} ${Math.round(v * 1000) / 1000}`); return !refuse }, clear: note('clear'), hold: note('hold'), choose: note('choose'), select: note('select'), steer: note('steer'),
      ground: () => 0, language: () => 'chinese', say: note('say'), ring: note('ring'),
    }
    const made = start(game, points)
    made.step?.(f, 0.02)
    return { done, made, push: (...names) => names.forEach((name) => made.wires[name].press!()) }
  }

  it('wires only controls the model has, and a face to every glass', () => {
    const { made } = sit()
    expect(Object.keys(made.wires).filter((name) => !(name in points.joints))).toEqual([])
    expect(made.faces.map((face) => face.glass).sort()).toEqual(Object.keys(points.cockpit.screens).sort())
  })

  it('reads in the HUD view, its capitals 12 px high in a window of 900 and near it in a smaller one', () => {
    const { symbols } = sit().made, high = (tall: number) => { const focal = tall / 2 / Math.tan(30 * D); return enlarged(symbols!, tall, focal) * LEGIBLE.letter * focal }
    expect(high(900)).toBeCloseTo(12, 6)
    expect(high(760)).toBeGreaterThan(10)
  })

  it('sees the whole head-up display through its glass', () => {
    // the engine fits the symbols to the glass by its window, and without one cuts them at a small box
    const { eye, combiner, window } = points.cockpit as unknown as { eye: number[]; combiner: number[][][]; window: { rise: number; floor: number; side: number }[] }
    const along = combiner[0].map((p) => p[0]), away = (Math.min(...along) + Math.max(...along)) / 2 - eye[0]
    const level = window.find((row) => row.rise === 0)!
    expect((level.floor - eye[1]) / away).toBeLessThan(FIELD.bottom + 0.01)
    expect(level.side / away).toBeGreaterThan(FIELD.right - 0.01)
    expect((Math.max(...combiner[0].map((p) => p[1])) - eye[1]) / away).toBeGreaterThan(FIELD.top - 0.01)
    // and the part taken for clear lies on the glass
    const ring = combiner[0].map((p) => [(p[2] - eye[2]) / (p[0] - eye[0]), (p[1] - eye[1]) / (p[0] - eye[0])])
    for (const [across, up] of CLEAR) {
      const x = Math.tan(across * D), y = Math.tan(up * D)
      const inside = ring.filter(([ax, ay], k) => { const [bx, by] = ring[(k + 1) % ring.length]; return ay > y !== by > y && x < ax + ((y - ay) / (by - ay)) * (bx - ax) }).length % 2
      expect(inside, `${across}, ${up}`).toBe(1)
    }
  })

  it('has something behind every key round the displays and on the up-front panel', () => {
    const { made } = sit(), silent = ['upfront_emission', 'upfront_direction', 'upfront_link', 'upfront_mark'] // the game’s own, not given here, and two it has nothing for
    const missing = Object.keys(points.joints).filter((name) => /^(display_\w+_button|upfront)_/.test(name) && !made.wires[name] && !silent.includes(name))
    expect(missing).toEqual(['upfront_volume_1', 'upfront_volume_2'].filter((name) => missing.includes(name)))
  })

  it('does what the keys say', () => {
    const f = flying(), { done, push } = sit(f)
    push('display_left_button_12') // the radar’s next target, by range, from the one held
    expect(done.pop()).toBe('choose two')
    const ship: Contact = { ...f.target!, name: 'ship carrier', range: 90000, kind: 'unknown', chosen: false, ship: true }, contacts = [...f.contacts, ship]
    for (const [mode, next] of [['ground', 'ship carrier'], ['missile', 'two']] as const) { // the ships alone in the one, the aircraft in the other
      const other = sit(flying({ mode, contacts }))
      other.push('display_left_button_12')
      expect(other.done).toEqual([`choose ${next}`])
    }
    push('display_centre_button_12', 'display_centre_button_11') // round the route’s end, and back
    expect(done.splice(0)).toEqual(['steer 1', 'steer 2'])
    push('display_right_button_11', 'display_right_button_18', 'display_right_button_24')
    expect(done.splice(0)).toEqual(['enter floor 160', 'enter pressure 1012', 'clear'])
    push('display_right_button_5', 'display_right_button_6')
    expect(done.splice(0)).toEqual(['jammer_mode 1'])
    push('upfront_autopilot', 'upfront_option_3', 'upfront_option_10', 'upfront_throttle')
    expect(done.splice(0)).toEqual(['hold barometric', 'hold', 'act atc'])
  })

  it('sends what is typed, and says so where it is refused', () => {
    const one = sit()
    one.push('upfront_communication', ...[...'124500'].map((digit) => `upfront_key_${digit}`), 'upfront_key_enter')
    expect(one.done).toEqual(['enter radio_one 124.5'])
    one.push('upfront_key_enter')
    expect(one.done).toHaveLength(1) // taken, so nothing stands open
    one.push('upfront_waypoint', 'upfront_key_9', 'upfront_key_enter', 'upfront_key_2', 'upfront_key_enter')
    expect(one.done.slice(1)).toEqual(['steer 2'])
    const two = sit(flying(), true), panel = two.made.faces.find((face) => face.glass === 'upfront')!
    two.push('upfront_fuel', 'upfront_key_5', 'upfront_key_enter')
    expect(written((on) => panel.draw(on, flying()))).toContain('无效')
  })

  it('goes dark with the power, the small glasses on the battery', () => {
    const { made } = sit(), lit = (f: Flight) => made.faces.filter((face) => (face.bright?.(f) ?? 1) > 0).map((face) => face.glass)
    expect(lit(flying())).toHaveLength(5)
    expect(lit(quiet)).toEqual(['upfront', 'standby_flight'])
    expect(lit(flying({ power: { battery: false, main: false } }))).toEqual([])
    const left = made.faces.find((face) => face.glass === 'display_left')!, before = left.bright!(flying())
    made.wires.display_left_brightness.act!(-1)
    expect(left.bright!(flying())).toBeLessThan(before)
    made.wires.display_left_brightness.act!(1)
    made.wires.display_left_brightness.act!(1)
    expect(left.bright!(flying())).toBeCloseTo(before)
  })

  it('moves the throttles and the needles by the game', () => {
    const { made } = sit(), at = (name: string) => made.wires[name].read!()
    expect(at('throttle_left')).toBeCloseTo(0.675)
    expect(at('throttle_right')).toBeCloseTo(0.85)
    expect(at('cabin_altitude')).toBeCloseTo(2.3 / 12)
    expect(at('hydraulic_pressure')).toBeCloseTo(28 / 30)
  })
})
