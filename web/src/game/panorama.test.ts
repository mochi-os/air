// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, test } from 'vitest'
import { PAGES, SIZE, STRIP, draw, drained, fresh, press, type Contact, type Panorama, type State } from './panorama'

const D = Math.PI / 180
const enemy: Contact = { name: 'bandit', north: 20000, east: 0, altitude: 8000, heading: 180 * D, speed: 250, kind: 'hostile', chosen: true }
const flying = (over: Partial<State> = {}): State => ({
  mode: 'NAV', clock: 49327, heading: 0, pitch: 0, roll: 0, path: 0, airspeed: 200, groundspeed: 250, mach: 0.8, load: 1, alpha: 2 * D, altitude: 5000, radar: 4800, climb: 0, weight: 17800,
  engine: { thrust: 0.6, heat: 600, nozzle: 0.2, fan: 0.8, core: 0.9, oil: 80, flow: 1 }, hydraulics: [4000, 4000],
  fuel: { inside: 6000, capacity: 8278, outside: 0, joker: 2300, bingo: 1600, dump: false, refuel: false },
  surfaces: { flaperon: [0, 0], tail: [0, 0], rudder: [0, 0], slat: 0 }, stick: [0, 0], gear: 0, autopilot: false, throttle: false,
  rounds: [{ station: 8, name: 'AIM-120C', count: 1 }, { station: 4, name: 'AIM-120C', count: 1 }, { station: 5, name: 'AIM-120C', count: 0 }], gun: 181, weapon: 'AIM-120C', armed: false,
  cautions: [], contacts: [enemy], route: [], steer: null, radios: ['305.00', '243.00'], ...over,
})
interface Said { words: string; x: number; y: number; colour: string }
// drawn is a half's words, each where its transforms put it, after checking that
// every number handed to the canvas is one.
function drawn(p: Panorama, s: State, half: 0 | 1): Said[] {
  const said: Said[] = []
  let at = { x: 0, y: 0, turned: false }
  const stack: (typeof at)[] = []
  const canvas: Record<string, unknown> = { fillStyle: '', strokeStyle: '' }
  const context = new Proxy(canvas, {
    get(target, name: string) {
      if (name in target) return target[name]
      return (...list: unknown[]) => {
        for (const v of list.flat()) if (typeof v === 'number') expect(Number.isFinite(v), `${name}(${list})`).toBe(true)
        if (name === 'save') stack.push({ ...at })
        else if (name === 'restore') at = stack.pop()!
        else if (name === 'translate') at = { ...at, x: at.x + Number(list[0]), y: at.y + Number(list[1]) }
        else if (name === 'rotate') at = { ...at, turned: true }
        else if (name === 'fillText' && !at.turned) said.push({ words: String(list[0]), x: at.x + Number(list[1]), y: at.y + Number(list[2]), colour: String(target.fillStyle) })
      }
    },
    set(target, name: string, value) {
      target[name] = value
      return true
    },
  })
  draw(context as unknown as Parameters<typeof draw>[0], p, s, half)
  expect(stack).toHaveLength(0)
  return said
}
const words = (p: Panorama, s: State, half: 0 | 1) => drawn(p, s, half).map((w) => w.words)
// touch presses where a word stands.
function touch(p: Panorama, s: State, half: 0 | 1, word: string): string {
  const at = drawn(p, s, half).filter((w) => w.words === word).pop()
  if (!at) throw new Error(`${word} is not on the display`)
  return press(p, s, half, at.x, at.y)
}

test('every page draws in every portal, narrow and wide, in any state', () => {
  const odd = flying({ radar: null, contacts: [{ ...enemy, north: 0, east: 0, speed: 0 }], fuel: { inside: 0, capacity: 0, outside: 0, joker: 0, bingo: 0, dump: true, refuel: true }, rounds: [], gun: 0, weapon: '', steer: { name: 'A', bearing: -1, range: 0, time: -5 }, pitch: 90 * D, cautions: Array.from({ length: 30 }, () => ({ words: 'X', level: 'warning' as const })) })
  for (const s of [flying(), odd])
    for (const page of PAGES)
      for (let index = 0; index < 4; index++)
        for (const wide of [false, true]) {
          const p = fresh(), half = index < 2 ? 0 : 1
          p.pages[index] = page
          if (wide) p.wide[half] = index
          expect(words(p, s, half)).toContain(page)
        }
})

test('a wide portal covers its neighbour, and the other half stays as it was', () => {
  const p = fresh(), s = flying()
  const right = words(p, s, 1)
  p.wide[0] = 1
  expect(words(p, s, 0)).not.toContain('AIM-120C SAFE')
  expect(words(p, s, 1)).toEqual(right)
})

test('the menu puts a page where it was opened, and only there', () => {
  const p = fresh(), s = flying()
  expect(press(p, s, 1, 30, STRIP + 30)).toBe('') // the name of the portal's page
  expect(p.menu).toBe(2)
  expect(touch(p, s, 1, 'ENG')).toBe('')
  expect(p.menu).toBe(-1)
  expect(p.pages).toEqual(['SMS', 'TSD', 'ENG', 'FCS'])
  expect(p.tabs[2]).toEqual(['TSD', 'ATT']) // the tab that held it takes what it replaced
})

test('a tab trades places with the page over it', () => {
  const p = fresh(), s = flying()
  touch(p, s, 0, 'FUEL')
  expect(p.pages[0]).toBe('FUEL')
  expect(p.tabs[0]).toEqual(['SMS', 'ENG'])
  touch(p, s, 0, 'SMS')
  expect(p).toEqual({ ...fresh(), chosen: 0 })
})

test('the strip brings its page to the portal last touched', () => {
  const p = fresh(), s = flying()
  press(p, s, 1, SIZE.width - 300, STRIP + 400)
  expect(p.chosen).toBe(3)
  press(p, s, 0, 75, 60)
  expect(p.pages).toEqual(['SMS', 'TSD', 'ATT', 'ENG'])
})

test('the arrows widen a portal and give it back', () => {
  const p = fresh(), s = flying()
  press(p, s, 0, 605, SIZE.height - 40)
  expect(p.wide).toEqual([0, -1])
  press(p, s, 0, SIZE.width - 40, SIZE.height - 40)
  expect(p.wide).toEqual([-1, -1])
})

test('what changes the jet is asked of the engine, and changes nothing here', () => {
  const p = fresh(), s = flying(), before = structuredClone({ ...p, chosen: 0 })
  expect(touch(p, s, 0, 'GUN')).toBe('weapon:GUN')
  expect(touch(p, s, 0, 'SAFE')).toBe('arm')
  expect(touch(p, s, 0, 'AP')).toBe('autopilot')
  expect(p).toEqual(before)
  p.pages[0] = 'FUEL'
  expect(touch(p, s, 0, 'DUMP')).toBe('dump')
  expect(touch(p, s, 0, 'REFUEL')).toBe('refuel')
})

test('a contact lies at its range and bearing, the heading up, and answers a touch there', () => {
  const p = fresh()
  p.range = 20
  const s = flying({ heading: 90 * D }) // the bandit due north lies out to the left
  const reach = ((20000 / 1852) * (640 / 2 - 50)) / 20
  expect(press(p, s, 0, 640 + 320 - reach, STRIP + 560)).toBe('contact:bandit')
  expect(press(p, s, 0, 640 + 320 + reach, STRIP + 560)).toBe('')
  p.range = 5
  expect(press(p, s, 0, 640 + 320 - 270, STRIP + 560)).toBe('') // beyond the page's edge
})

test('the range doubles and halves between its ends', () => {
  const p = fresh(), s = flying(), x = SIZE.width - 50
  for (let i = 0; i < 6; i++) press(p, s, 0, x, STRIP + 150)
  expect(p.range).toBe(160)
  for (let i = 0; i < 9; i++) press(p, s, 0, x, STRIP + 270)
  expect(p.range).toBe(5)
})

test('the stores page counts each weapon and names the station that goes next', () => {
  const said = drawn(fresh(), flying({ armed: true }), 0)
  expect(said.map((w) => w.words)).toContain('AIM-120C RDY')
  expect(said.find((w) => w.words === '2' && w.x < 320)!.colour).toBe('#46ee72')
  expect(said.map((w) => w.words)).not.toContain('AIM-9X') // none aboard
})

test('the tanks hold what is aboard, and the last fuel is in the fourth pair', () => {
  expect(drained(8278, 8278).every((v) => v === 1)).toBe(true)
  expect(drained(0, 8278).every((v) => Math.abs(v) < 1e-9)).toBe(true)
  const last = drained(0.07 * 8278, 8278)
  expect(last.map((v) => v > 0.01)).toEqual([false, false, false, false, false, true, true, false, false, false, false])
  const said = drawn({ ...fresh(), pages: ['FUEL', 'TSD', 'ATT', 'FCS'] }, flying(), 0)
  const held = said.filter((w) => w.x < 500 && w.x > 130 && w.y > STRIP + 100 && w.y < STRIP + 640 && /^\d\.\d$/.test(w.words)).reduce((sum, w) => sum + Number(w.words), 0)
  expect(Math.abs(held - 6000 / 0.45359237 / 1000)).toBeLessThan(0.5) // eleven tanks, each to a tenth
})

test('cautions stand in the strip, a warning over a caution, an advisory on its page alone', () => {
  const p = fresh()
  const s = flying({ cautions: [{ words: 'HOT', level: 'warning' }, { words: 'NOTE', level: 'advisory' }] })
  expect(words(p, s, 0)).toContain('HOT')
  expect(words(p, s, 0)).not.toContain('NOTE')
  p.pages[1] = 'ICAWS'
  expect(words(p, s, 0)).toContain('NOTE')
})
