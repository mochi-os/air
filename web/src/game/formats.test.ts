// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, test } from 'vitest'
import { DEFAULTS, DISPLAYS, FAILURES, FORMATS, LISTS, SIZE, draw, enter, fresh, keys, legend, press, scale, show, swap, touch, type Contact, type Formats, type Format, type Place, type State } from './formats'
import type { Context } from './panorama'

const D = Math.PI / 180
const enemy: Contact = { name: 'bandit', letter: 'A', north: 20000, east: 9000, altitude: 8000, heading: 180 * D, speed: 250, kind: 'hostile', chosen: 1, radar: true, infrared: false, link: false, ranged: true, age: 0 }
const wing: Contact = { ...enemy, name: 'wingman', letter: 'W', north: -4000, east: 15000, kind: 'friend', chosen: 0, radar: false, link: true }
const warm: Contact = { ...enemy, name: 'warm', letter: 'Q', north: 30000, east: -21000, kind: 'unknown', chosen: 2, radar: false, infrared: true, ranged: false }
const engine = { fan: 0.8, core: 0.9, area: 0.4, heat: 700, flow: 0.7, reheat: 0, lane: 1 as const, cowl: 0 }
const oil = { quantity: 20, heat: 50, control: 280, utility: 280, manual: false, open: true }
const flying = (over: Partial<State> = {}): State => ({
  clock: 49327, heading: 0, variation: 0, track: 0, pitch: 0, roll: 0, airspeed: 200, groundspeed: 250, mach: 0.8, altitude: 5000, climb: 0, cabin: 2000,
  engines: [engine, { ...engine, lane: 2 }], hydraulics: [oil, oil],
  fuel: { forward: 1500, rear: 1500, wings: [700, 700], outside: [0, 0], capacity: { forward: 1800, rear: 1800, wing: 700, outside: 800 }, joker: 1500, bingo: 1000 },
  rounds: [{ station: 1, name: 'ASRAAM', count: 1 }, { station: 9, name: 'Meteor', count: 1 }, { station: 10, name: 'Meteor', count: 0 }, { station: 5, name: '1000L', count: 1 }], gun: 150, weapon: 'Meteor', armed: true,
  defences: { chaff: 60, flares: 30, decoys: 2, programme: 'automatic', jamming: false, towed: false }, threats: [{ bearing: 40 * D, words: '29', state: 'track', near: 0.5 }],
  radar: { on: true, velocity: false, automatic: true, azimuth: 0, width: 60 * D, elevation: 0, height: 10 * D }, infrared: { on: true, left: 70 * D, right: 70 * D, up: 40 * D, down: 10 * D }, cursor: null,
  contacts: [enemy, wing, warm], route: [{ name: '1', north: 30000, east: 5000, altitude: 6000, next: true }, { name: '2', north: 60000, east: 25000, altitude: 6000, next: false }], course: 10 * D,
  land: [[{ north: -90000, east: 4000 }, { north: 90000, east: 40000 }]], radios: [{ name: 'V/UHF 1', words: '305.00' }, { name: 'V/UHF 2', words: '243.00' }], gear: 0,
  parts: { canopy: 0, ladder: false, brake: false, airbrake: 0, probe: 0, hook: 0, ready: true, seat: true, align: 0 }, warnings: [], ...over,
})
// broken is a state with nothing where something is expected, and everything at
// an end of its range.
const broken = flying({
  pitch: 90 * D, roll: 180 * D, airspeed: 0, groundspeed: 0, mach: 0, altitude: -30, climb: -300, contacts: [{ ...enemy, north: 0, east: 0, altitude: -30, speed: 0, age: 90 }, { ...warm, north: 0, east: 0 }], route: [], land: [[]], radios: [], rounds: [], gun: 0, weapon: '', threats: [],
  fuel: { forward: 0, rear: 0, wings: [0, 0], outside: [0, 0], capacity: { forward: 0, rear: 0, wing: 0, outside: 0 }, joker: 0, bingo: 0 },
  engines: [{ ...engine, fan: 0, core: 0, heat: 0, flow: 0 }, { ...engine, reheat: 1, heat: 1500, cowl: 0.4 }], hydraulics: [{ ...oil, quantity: 0, control: 0, utility: 0, manual: true, open: false }, { ...oil, manual: true }],
  radar: { on: false, velocity: true, automatic: false, azimuth: 0, width: 0, elevation: 0, height: 0 }, infrared: { on: false, left: 0, right: 0, up: 0, down: 0 }, cursor: { display: 'left', x: 0, y: SIZE },
  parts: { canopy: 1, ladder: true, brake: true, airbrake: 1, probe: 1, hook: 1, ready: false, seat: false, align: 200 }, gear: 0.5,
  warnings: [{ name: 'unheard of', words: 'UNHEARD OF', level: 'warning' }, ...Object.keys(FAILURES).flatMap((name) => (['warning', 'caution', 'advisory'] as const).map((level) => ({ name, words: name.toUpperCase(), level })))],
})

interface Said { words: string; x: number; y: number }
// listen is a context that keeps the words drawn on it, and fails on a number
// that is none or a transform left on.
function listen(work: (c: Context) => void): Said[] {
  const said: Said[] = [], kept: Record<string, unknown> = {}
  let at = { x: 0, y: 0 }
  const stack: (typeof at)[] = []
  work(new Proxy(kept, {
    get(target, name: string) {
      if (name in target) return target[name]
      return (...list: unknown[]) => {
        for (const v of list.flat()) if (typeof v === 'number') expect(Number.isFinite(v), `${name}(${list})`).toBe(true)
        if (name === 'save') stack.push({ ...at })
        else if (name === 'restore') at = stack.pop()!
        else if (name === 'translate') at = { x: at.x + Number(list[0]), y: at.y + Number(list[1]) }
        else if (name === 'fillText') said.push({ words: String(list[0]), x: at.x + Number(list[1]), y: at.y + Number(list[2]) })
      }
    },
    set(target, name: string, value) {
      target[name] = value
      return true
    },
  }) as unknown as Context)
  expect(stack).toHaveLength(0)
  return said
}
const words = (f: Formats, s: State, display: (typeof DISPLAYS)[number] = 'left') => listen((c) => draw(c, f, s, display)).map((w) => w.words)
const showing = (format: Format, over: Partial<Formats> = {}): Formats => ({ ...fresh(), shown: { left: format, middle: format, right: format }, ...over })
const FLAGS = ['true', 'north', 'land', 'rose', 'airborne', 'surface', 'deviation', 'tactical', 'plan', 'scope', 'aged', 'clean', 'consequences'] as const

test('every page draws in any state, with each of its choices either way', () => {
  for (const s of [flying(), broken])
    for (const format of FORMATS) {
      words(showing(format), s)
      for (const flag of FLAGS) words(showing(format, { [flag]: !fresh()[flag] }), s)
      words(showing(format, Object.fromEntries(FLAGS.map((flag) => [flag, true]))), s)
      for (const reach of [12.5, 400]) words(showing(format, { range: { awareness: reach, attack: reach, elevation: reach } }), s)
      for (let i = 0; i < Math.max(LISTS.length, s.warnings.length); i++) words(showing(format, { warning: i, list: i % LISTS.length }), s)
    }
}, 60000)

test('every key works on every page, and says something that fits its face', () => {
  for (const s of [flying(), broken])
    for (const format of FORMATS)
      for (const display of DISPLAYS)
        for (const [place, key] of Object.entries(keys(showing(format), s, display))) {
          const f = showing(format), asked = press(f, s, display, place as Place)
          expect(key.words.length).toBeLessThanOrEqual(2)
          expect(key.on).toBeLessThan(key.words.length)
          for (const word of key.words) expect(word.length, word).toBeLessThanOrEqual(5)
          for (const now of DISPLAYS) expect(FORMATS).toContain(f.shown[now])
          expect(asked.includes('undefined'), `${format} ${place}`).toBe(false)
          // it asks the jet for something, or changes the display: no key is dead but the one for the page already up
          if (!asked && !['show', 'default', 'back'].includes(key.act.split(':')[0])) expect(f, `${format} ${place}`).not.toEqual(showing(format))
          words(f, s, display)
          listen((c) => legend(c, key, 133, 133))
        }
}, 60000)

test('a page a key brings up goes back where it came from', () => {
  const f = fresh('air'), s = flying()
  expect(f.shown).toEqual({ left: 'attack', middle: 'awareness', right: 'elevation' })
  expect(press(f, s, 'middle', 'right_2')).toBe('')
  expect(f.shown.middle).toBe('defences')
  press(f, s, 'middle', 'right_4')
  expect(f.shown.middle).toBe('awareness')
  press(f, s, 'middle', 'foot_4')
  press(f, s, 'middle', 'foot_1')
  expect(f.shown).toEqual({ left: 'attack', middle: 'fuel', right: 'elevation' })
  press(f, s, 'middle', 'right_1')
  expect(f.shown.middle).toBe('awareness')
})

test('a phase brings its three pages up, and displays trade them', () => {
  const f = fresh()
  for (const phase of ['standby', 'takeoff', 'air', 'landing'] as const) {
    enter(f, phase)
    expect(f.shown).toEqual(DEFAULTS[phase])
  }
  expect(LISTS[f.list].title).toBe('LANDING')
  swap(f, 'left', 'right')
  expect(f.shown).toEqual({ left: 'fuel', middle: 'situation', right: 'checklist' })
})

test('the scale halves and doubles, within what the page can show', () => {
  const f = showing('attack')
  scale(f, 'left', false)
  expect(f.range.attack).toBe(40)
  for (let i = 0; i < 9; i++) scale(f, 'left', true)
  expect(f.range).toEqual({ awareness: 100, attack: 160, elevation: 80 })
  show(f, 'left', 'fuel')
  scale(f, 'left', false)
  expect(f.range.attack).toBe(160)
})

test('the warnings key stands only while something is wrong, and opens the worst first', () => {
  const f = showing('fuel'), fine = flying({ warnings: [{ name: 'note', words: 'NOTE', level: 'advisory' }] })
  expect(keys(f, fine, 'left').left_1?.words).toEqual(['CHKL'])
  const [first, second] = Object.keys(FAILURES), bad = flying({ warnings: [{ name: first, words: 'LESSER', level: 'caution' }, { name: second, words: 'WORSE', level: 'warning' }] })
  expect(keys(f, bad, 'left').left_1?.words).toEqual(['W'])
  press(f, bad, 'left', 'left_1')
  expect(words(f, bad).join(' ')).toContain('WORSE')
  press(f, bad, 'left', 'left_3')
  expect(words(f, bad).join(' ')).toContain('LESSER')
})

test('the stores page offers each weapon aboard once, and asks for the one pressed', () => {
  const f = showing('stores'), s = flying()
  const names = (['left_2', 'left_3', 'left_4', 'left_5'] as const).map((place) => press(f, s, 'left', place))
  expect(names).toEqual(['weapon:ASRAAM', 'weapon:Meteor', 'weapon:GUN', ''])
  expect(keys(f, s, 'left').left_3?.on).toBe(0) // the one selected, and only that
  expect(keys(f, s, 'left').left_2?.on).toBe(-1)
})

test('the cursor finds a track where each page draws it', () => {
  const s = flying()
  for (const [format, over] of [['awareness', {}], ['situation', { tactical: true }], ['attack', {}], ['attack', { plan: true }], ['elevation', {}], ['elevation', { scope: true }]] as const) {
    const f = showing(format, over), at = listen((c) => draw(c, { ...f, clean: true }, s, 'left')).find((w) => w.words === 'A')
    expect(at, `${format} ${JSON.stringify(over)}`).toBeDefined()
    expect(touch(f, { ...s, cursor: { display: 'left', x: at!.x + 4, y: at!.y - 4 } })).toBe('bandit')
    expect(touch(f, { ...s, cursor: { display: 'left', x: at!.x, y: at!.y + 90 } })).not.toBe('bandit')
  }
  expect(touch(showing('fuel'), { ...s, cursor: { display: 'left', x: 500, y: 500 } })).toBe('')
  expect(touch(showing('attack'), s)).toBe('')
})
