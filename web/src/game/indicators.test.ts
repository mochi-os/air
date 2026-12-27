// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, test } from 'vitest'
import { FAILURES } from './formats'
import { CAPTIONS, FIELDS, SCREENS, SYSTEMS, attention, draw, entries, fresh, heads, lit, panel, press, standbys, type Field, type Panel, type Screen, type State, type System } from './indicators'
import type { Context } from './panorama'

const engine = { fan: 0.93, core: 0.9, area: 0.4, heat: 700, flow: 0.7, reheat: 0, lane: 1 as const, cowl: 0 }
const oil = { quantity: 20, heat: 50, control: 280, utility: 280, manual: false, open: true }
const codes = { mode: '1', code: '52', number: '7000' }
const flying = (over: Partial<State> = {}): State => ({
  clock: 0, heading: 0, variation: 0, track: 0, pitch: 0, roll: 0, airspeed: 200, groundspeed: 250, mach: 0.8, altitude: 5000, climb: 0, cabin: 2000,
  engines: [engine, engine], hydraulics: [oil, oil],
  fuel: { forward: 1500, rear: 1300, wings: [600, 600], outside: [0, 0], capacity: { forward: 1800, rear: 1800, wing: 700, outside: 800 }, joker: 1500, bingo: 1000 },
  rounds: [], gun: 150, weapon: '', armed: false, defences: { chaff: 60, flares: 30, decoys: 2, programme: 'automatic', jamming: false, towed: false }, threats: [],
  radar: { on: true, velocity: false, automatic: true, azimuth: 0, width: 1, elevation: 0, height: 0.2 }, infrared: { on: true, left: 1, right: 1, up: 0.7, down: 0.2 }, cursor: null, contacts: [], route: [], course: 0, land: [],
  radios: [{ name: 'CLR', words: '251.75' }, { name: 'GRD', words: '243.00' }], gear: 0, parts: { canopy: 0, ladder: false, brake: false, airbrake: 0, probe: 0, hook: 0, ready: true, seat: true, align: 0 }, warnings: [],
  slip: 0, pressure: 1013, low: 150, entered: { waypoint: '3' }, modes: { autopilot: true, autothrottle: false, heading: true, track: false, altitude: false, climb: false, attack: false, approach: false }, silent: false,
  messages: Array.from({ length: 9 }, (_, i) => `LINE ${i + 1}`), flight: ['2 FUEL 3200'], codes: { interrogator: codes, transponder: codes }, answering: true, link: { on: true, nets: ['127', '1', '2'], modes: ['F', 'L'] }, channel: '42X', ...over,
})
const bare = flying({
  engines: [{ ...engine, fan: 0 }, { ...engine, fan: 1.2 }], radios: [], messages: [], flight: [], entered: {}, answering: false, link: { on: false, nets: ['', '', ''], modes: ['', ''] }, channel: '', pitch: Math.PI / 2, roll: Math.PI, heading: -1, altitude: -40, airspeed: 0, low: 0, slip: 3,
  fuel: { forward: 0, rear: 0, wings: [0, 0], outside: [0, 0], capacity: { forward: 0, rear: 0, wing: 0, outside: 0 }, joker: 0, bingo: 0 },
  warnings: Array.from({ length: 50 }, (_, i) => ({ name: `n${i}`, words: `CAPTION ${i}`, level: (['warning', 'caution', 'advisory'] as const)[i % 3] })),
})
// words is what a screen says, after checking that every number drawn is one.
function words(name: Screen, p: Panel, s: State): string[] {
  const said: string[] = [], kept: Record<string, unknown> = {}
  let depth = 0
  draw(new Proxy(kept, {
    get(target, key: string) {
      if (key in target) return target[key]
      return (...list: unknown[]) => {
        for (const v of list.flat()) if (typeof v === 'number') expect(Number.isFinite(v), `${name} ${key}(${list})`).toBe(true)
        if (key === 'save') depth++
        else if (key === 'restore') depth--
        else if (key === 'fillText') said.push(String(list[0]))
      }
    },
    set(target, key: string, value) {
      target[key] = value
      return true
    },
  }) as unknown as Context, name, p, s)
  expect(depth).toBe(0)
  return said
}
const type = (p: Panel, s: State, keys: string) => keys.split(' ').map((key) => press(p, s, `keypad_${key}`)).pop()

test('every screen draws, whatever the panel and the jet are doing', () => {
  for (const s of [flying(), bare])
    for (const name of Object.keys(SCREENS) as Screen[])
      for (const system of Object.keys(SYSTEMS) as System[])
        for (const field of [null, ...(Object.keys(FIELDS) as Field[])])
          for (const over of [{}, { compass: true, page: 'target', refused: true, typed: '12345' }, { page: 'flight', back: 4 }] as Partial<Panel>[])
            for (const word of words(name, { ...fresh(), system, field, ...over }, s)) expect(word).not.toMatch(/NaN|undefined/)
}, 60000)

test('every key of every system has words that fit it, and asks for something or changes the panel', () => {
  for (const s of [flying(), bare])
    for (const system of Object.keys(SYSTEMS) as System[]) {
      const p = { ...fresh(), system, field: null }
      const list = entries(p, s)
      expect(list.length).toBeLessThanOrEqual(12)
      const keys = [...list.map((key, i) => [`entry_${i + 1}`, key] as const), ...Object.entries(heads(p)), ...Object.entries(standbys(p))]
      for (const [joint, key] of keys) {
        if (!key) continue
        for (const word of key.words) expect(word.length, word).toBeLessThanOrEqual(5)
        const after = { ...p }, asked = press(after, s, joint)
        expect(asked).not.toMatch(/undefined/)
        if (!asked && !/head_(1|left|right)/.test(joint)) expect(after, `${system} ${joint}`).not.toEqual(p)
      }
    }
})

test('a system comes up with its first field, and the keypad enters it', () => {
  const p = fresh(), s = flying()
  press(p, s, 'radio_two')
  expect(p).toMatchObject({ system: 'radio_two', field: 'radio_two' })
  expect(type(p, s, '2 5 1 7 5')).toBe('')
  expect(words('keypad', p, s)).toContain('251.75')
  expect(type(p, s, 'enter')).toBe('radio_two:251.75')
  expect(p.typed).toBe('')
  expect(lit(p, s)).toEqual(['radio_two', 'autopilot', 'heading'])
})

test('a number out of its range is refused until it is cleared', () => {
  const p = fresh(), s = flying()
  press(p, s, 'airspeed')
  expect(type(p, s, '9 9 9 enter')).toBe('')
  expect(words('keypad', p, s)).toContain('NOT VALID')
  type(p, s, '1') // no figure joins one refused
  expect(p.typed).toBe('999')
  expect(type(p, s, 'clear 3 5 0 0 enter')).toBe('speed:350') // a fourth figure has no place
  press(p, s, 'transponder')
  expect(type(p, s, '7 8 0 0 enter')).toBe('') // no eights in a code
  expect(type(p, s, 'clear 0 0 2 1 enter')).toBe('code:0021')
  expect(type(p, s, 'enter')).toBe('') // nothing typed
})

test('CMD steps through a system\'s fields, and SWP trades radios only for a radio', () => {
  const p = fresh(), s = flying()
  press(p, s, 'miscellaneous')
  const seen = [p.field]
  for (let i = 0; i < 3; i++) {
    type(p, s, 'command')
    seen.push(p.field)
  }
  expect(seen).toEqual(['joker', 'bingo', 'low', 'joker'])
  expect(press(p, s, 'keypad_swap')).toBe('')
  press(p, s, 'radio_one')
  expect(press(p, s, 'keypad_swap')).toBe('swap')
  expect(press(p, s, 'altitude')).toBe('altitude') // a mode of the autopilot leaves the panel as it was
  expect(p.system).toBe('radio_one')
})

test('the warning panel lights each caption in its place, and finds room for others', () => {
  const at = (words: string) => CAPTIONS.findIndex(([, said]) => said === words)
  for (const name of Object.keys(FAILURES)) expect(CAPTIONS.map(([known]) => known)).toContain(name)
  expect(new Set(CAPTIONS.map(([, said]) => said)).size).toBe(CAPTIONS.length)
  const hydraulics = { name: 'hydraulics', words: 'R HYD', level: 'warning' as const }, odd = { name: 'odd', words: 'ODD', level: 'caution' as const }
  const lamps = panel({ warnings: [odd, hydraulics] })
  expect(lamps[at('R HYD')]).toBe(hydraulics)
  expect(lamps[at('L HYD')]).toBeNull()
  expect(lamps[CAPTIONS.length]).toBe(odd)
  expect(panel(bare)).toHaveLength(36) // more than it has places for
})

test('the attention lamps are red until a warning is seen, and green only when nothing is wrong', () => {
  const wrong = { warnings: [{ name: 'fuel', words: 'FUEL LO', level: 'caution' as const }] }
  expect(attention({ warnings: [] }, new Set())).toEqual({ red: false, green: true })
  expect(attention(wrong, new Set())).toEqual({ red: true, green: false })
  expect(attention(wrong, new Set(['FUEL LO']))).toEqual({ red: false, green: false })
  expect(attention({ warnings: [...wrong.warnings, { ...wrong.warnings[0], words: 'BINGO' }] }, new Set(['FUEL LO']))).toEqual({ red: true, green: false }) // of one system, but news
  expect(attention({ warnings: [{ ...wrong.warnings[0], level: 'advisory' }] }, new Set())).toEqual({ red: false, green: true })
})

test('the text screen scrolls back through the messages and comes back to the newest', () => {
  const p = fresh(), s = flying()
  expect(words('head_screen', p, s)).toEqual(expect.arrayContaining(['LINE 9', 'LINE 4']))
  expect(words('head_screen', p, s)).not.toContain('LINE 3')
  for (let i = 0; i < 3; i++) press(p, s, 'head_left_1')
  expect(words('head_screen', p, s)).toEqual(expect.arrayContaining(['LINE 1', 'LINE 6']))
  expect(words('head_screen', p, s)).not.toContain('LINE 9')
  press(p, s, 'head_right_3')
  expect(words('head_screen', p, s)).toContain('LINE 9')
  press(p, s, 'head_3')
  expect(words('head_screen', p, s)).toEqual(['NO TARGET'])
})
