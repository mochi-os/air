// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-20's displays, head-up display and helmet (#16, #17, #18): their words in
// both languages, what a hand on the wide display asks for, and - the one check
// with teeth - that the head-up display's field is the combiner the model
// actually builds, so moving the glass cannot leave the symbols behind.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'

import type { Points } from './cockpit'
import * as helmet from './j20helmet'
import * as hud from './j20hud'
import * as screens from './j20screens'
import { blank } from './seat'
import type { Attitude, Canvas, Contact, Flight, Pen, Vector } from './station'

// The displays write through chinese.ts, which draws Chinese from its own outlines. Here
// a line of words goes down whole, so that where it lies can be kept, but where a test
// asks for the outlines.
const paper = vi.hoisted(() => ({ whole: true }))
vi.mock('./chinese', async (actual) => {
  const real = await actual<typeof import('./chinese')>()
  const write: typeof real.write = (on, words, x, y, size, font, align = 'left') => {
    if (!paper.whole) return real.write(on, words, x, y, size, font, align)
    on.font = `${size}px ${font}`
    on.textAlign = align
    on.fillText(words, x, y)
    return 0
  }
  return { ...real, write }
})

const read = (name: string) => fileURLToPath(new URL(name, import.meta.url))
const file = read('../assets/j20-cockpit.json')
// the glasses the build writes beside what cockpit.ts already declares
type Glasses = { cockpit: { eye: number[]; combiner: number[][][]; screens: Record<string, number[][]>; sill?: number[][] } }
const points = existsSync(file) ? (JSON.parse(readFileSync(file, 'utf8')) as Points & Glasses) : null

const D = Math.PI / 180
const flying = (more: Partial<Flight> = {}): Flight => ({ ...blank(), gear: 0, power: { battery: true, main: true }, ...more })

const contact = (more: Partial<Contact> = {}): Contact => ({
  name: 'one', type: 'j20', toward: { x: 0, y: 0, z: -1 }, north: 20000, east: 0, altitude: 8000,
  heading: 0, speed: 300, closure: 200, range: 20000, kind: 'hostile', source: 'radar', chosen: false, ...more,
})

// Mark is what one stroke, fill or word covers, dots, after whatever it was cut to.
interface Mark { words: string; left: number; right: number; top: number; foot: number }

// broad is about how wide words stand in the displays' face, dots.
const broad = (words: string, size: number) => [...words].reduce((sum, one) => sum + (/[\u2e80-\uffff]/.test(one) ? 1.05 : /[ .:'/|-]/.test(one) ? 0.33 : /[A-Z]/.test(one) ? 0.7 : 0.56), 0) * size

// sheet is a canvas that keeps every word and where every mark on it falls, so a
// page can be drawn without a browser. Its marks are right wherever nothing has
// been turned or moved.
function sheet(): Canvas & { words: string[]; marks: Mark[] } {
  const every: Mark = { words: '', left: -Infinity, right: Infinity, top: -Infinity, foot: Infinity }
  const held: Mark[] = []
  let cut = every, path = { ...every, left: Infinity, right: -Infinity, top: Infinity, foot: -Infinity }
  const both = (a: Mark, b: Mark, words = ''): Mark => ({ words, left: Math.max(a.left, b.left), right: Math.min(a.right, b.right), top: Math.max(a.top, b.top), foot: Math.min(a.foot, b.foot) })
  const put = (mark: Mark) => {
    const seen = both(mark, cut, mark.words)
    if (seen.left <= seen.right && seen.top <= seen.foot) on.marks.push(seen)
  }
  const reach = (left: number, top: number, right = left, foot = top) => {
    path = { words: '', left: Math.min(path.left, left), right: Math.max(path.right, right), top: Math.min(path.top, top), foot: Math.max(path.foot, foot) }
  }
  const nothing = () => undefined
  const on = {
    words: [] as string[], marks: [] as Mark[],
    fillStyle: '', strokeStyle: '', font: '', lineWidth: 1, textAlign: 'left', textBaseline: 'middle',
    beginPath: () => void (path = { ...every, left: Infinity, right: -Infinity, top: Infinity, foot: -Infinity }),
    moveTo: (x: number, y: number) => reach(x, y),
    lineTo: (x: number, y: number) => reach(x, y),
    arc: (x: number, y: number, r: number) => reach(x - r, y - r, x + r, y + r),
    rect: (x: number, y: number, w: number, h: number) => reach(x, y, x + w, y + h),
    clip: () => void (cut = both(path, cut)),
    save: () => void held.push(cut),
    restore: () => void (cut = held.pop() ?? every),
    translate: nothing, rotate: nothing, scale: nothing, closePath: nothing, measureText: (words: string) => ({ width: broad(words, parseFloat(on.font)) }),
    stroke: () => put(path),
    fill: () => put(path),
    fillRect: (x: number, y: number, w: number, h: number) => put({ words: '', left: x, right: x + w, top: y, foot: y + h }),
    strokeRect: (x: number, y: number, w: number, h: number) => put({ words: '', left: x, right: x + w, top: y, foot: y + h }),
    fillText: (words: string, x: number, y: number) => {
      on.words.push(words)
      const size = parseFloat(on.font), wide = broad(words, size), left = on.textAlign === 'right' ? x - wide : on.textAlign === 'center' ? x - wide / 2 : x
      put({ words, left, right: left + wide, top: y - size * 0.45, foot: y + size * 0.45 })
    },
  }
  return on as unknown as Canvas & { words: string[]; marks: Mark[] }
}

// busy is a flight with something to say on every page.
const busy = (): Flight => flying({
  threats: [{ name: 'sam', letters: '10', bearing: 1, level: 'launch', airborne: false, place: null }],
  loads: [{ station: 1, fixture: 'rack', name: 'pl15', count: 4 }, { station: 5, fixture: 'rack', name: 'pl10', count: 2 }],
  rounds: [{ name: 'pl15', time: 20, own: true }],
  route: [{ number: 0, name: 'none', north: 10000, east: 2000, altitude: 8000 }, { number: 1, name: 'one', north: 10000, east: 2000, altitude: 8000 }],
  steer: { number: 1, name: 'one', bearing: 0.2, range: 10200, time: 40, off: 0, altitude: 8000 },
  contacts: [contact({ east: 5000, chosen: true })],
  mode: 'missile', armed: true, weapon: { name: 'pl15', station: 1, count: 4, ready: false, toward: null, time: null },
  airspeed: 330, groundspeed: 520, altitude: 12345, climb: -123, most: 8.9, least: -2.1, radar: 1234, radios: ['1 308.500', '2 265.250'], code: '1200', hydraulics: [1, 1],
  scan: { on: true, mode: 'track', half: 1, middle: 0, sweep: -0.9 } as unknown as Flight['scan'],
  cautions: [{ name: 'engine_left', level: 'caution' }, { name: 'accumulator_brake', level: 'caution' }, { name: 'flight_controls', level: 'warning' }],
  engines: [
    { speed: 0.9, fan: 0.8, heat: 950, nozzle: 0.3, oil: 300000, flow: 1.2, thrust: 1, reheat: true },
    { speed: 0.9, fan: 0.8, heat: 700, nozzle: 0.3, oil: 300000, flow: 1.2, thrust: 1, reheat: false },
  ],
})

// over is every pair of words that lie on one another.
const over = (marks: Mark[]) => {
  const words = marks.filter((one) => one.words)
  return words.flatMap((a, k) => words.slice(k + 1).filter((b) => a.left < b.right && b.left < a.right && a.top < b.foot && b.top < a.foot).map((b) => `${a.words} | ${b.words}`))
}

// nib is a pen that counts strokes and keeps every word written on a glass.
function nib(): Pen & { words: string[]; strokes: number } {
  const on = {
    words: [] as string[], strokes: 0,
    line: () => void on.strokes++,
    path: () => void on.strokes++,
    ring: () => void on.strokes++,
    dot: () => void on.strokes++,
    text: (words: string) => void on.words.push(words),
    fill: () => void on.strokes++,
    ink: () => undefined,
  }
  return on as unknown as Pen & { words: string[]; strokes: number }
}

const level = (): Attitude => ({ forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } })

describe('the J-20’s display words', () => {
  it('name every page and every warning in both languages', () => {
    for (const page of screens.PAGES) {
      for (const language of ['chinese', 'english'] as const) expect(screens.word(language, page), `${page} ${language}`).toBeTruthy()
      // the Chinese cell is not the English one left in place
      expect(screens.word('chinese', page), page).not.toBe(screens.word('english', page))
    }
    for (const [name, pair] of Object.entries(screens.CAUTIONS)) {
      expect(pair[0], name).toBeTruthy()
      expect(pair[1], name).toBeTruthy()
      expect(pair[0], name).not.toBe(pair[1])
      expect(/[\u4e00-\u9fff]/.test(pair[0]), `${name} is Chinese`).toBe(true)
    }
  })

  it('name the two weapons the airframe carries, and fall back to the code for any other', () => {
    expect(screens.store('english', 'pl15')).toBe('PL-15')
    expect(screens.store('chinese', 'pl10')).toBe('霹雳-10')
    expect(screens.store('english', 'zzz')).toBe('ZZZ')
  })
})

describe('the J-20’s wide display', () => {
  it('changes a window’s page when its tab is touched', () => {
    const view = screens.fresh(), f = flying()
    const before = [...view.windows]
    screens.touched(view, 20, 10, 'down', 0, f) // the first tab of the leftmost window
    expect(view.windows[0]).toBe(screens.PAGES[0])
    expect(view.windows[0]).not.toBe(before[0])
  })

  it('swaps two windows rather than showing one page twice', () => {
    const view = screens.fresh(), f = flying()
    view.windows = ['situation', 'flight', 'radar']
    // ask the rightmost window for 'flight', which the middle one holds
    const wide = screens.SIZE.wide.width / screens.WINDOWS
    const at = 2 * wide + wide / 8 // the first of four tabs, in the rightmost window
    screens.touched(view, at, 10, 'down', 0, f)
    expect(view.windows).toEqual(['situation', 'radar', 'flight']) // the two changed places
    expect(new Set(view.windows).size).toBe(3)
  })

  it('chooses the contact a hand lands on, and nothing where none is near', () => {
    const view = screens.fresh(), f = flying({ contacts: [contact()], heading: 0 })
    view.windows = ['radar', 'flight', 'situation']
    view.north = true
    view.range = 40
    const box = screens.pane(0)
    // the contact lies 20 km straight ahead: halfway up the window, on its middle
    const x = box.left + box.width / 2, y = box.top + box.height / 2
    expect(screens.touched(view, x, y, 'down', 0, f)).toBe('target:one')
    expect(screens.touched(view, box.left + 20, box.top + box.height - 20, 'down', 0, f)).toBe('')
  })

  it('steps the reach by the wheel, and stops at the ends', () => {
    const view = screens.fresh(), f = flying()
    view.windows = ['radar', 'flight', 'situation']
    view.range = 10
    screens.touched(view, 20, 400, 'wheel', -1, f)
    expect(view.range).toBe(10) // already the nearest
    screens.touched(view, 20, 400, 'wheel', 1, f)
    expect(view.range).toBe(20)
    for (let k = 0; k < 10; k++) screens.touched(view, 20, 400, 'wheel', 1, f)
    expect(view.range).toBe(320) // and no further
  })

  it('draws every page without fault, empty and full', () => {
    const full = { ...busy(), contacts: [contact(), contact({ name: 'two', kind: 'friend', chosen: true, ship: true })] }
    for (const f of [flying(), full]) {
      for (const page of screens.PAGES) {
        for (const language of ['chinese', 'english'] as const) {
          const view = screens.fresh()
          view.windows = [page, page, page]
          view.page = page
          const on = sheet()
          expect(() => screens.wide(on, view, f, language), `${page} ${language}`).not.toThrow()
          // past what the three tab strips write by themselves, so a page whose
          // body drew nothing cannot pass on their names
          expect(on.words.length, `${page} ${language} wrote only its tabs`).toBeGreaterThan(screens.PAGES.length * screens.WINDOWS)
          expect(() => screens.centre(on, view, f, language)).not.toThrow()
        }
      }
      expect(() => screens.standby(sheet(), f)).not.toThrow()
      expect(() => screens.upfront(sheet(), screens.fresh(), f, 'chinese')).not.toThrow()
    }
  })
})

describe('the J-20’s pages', () => {
  const each = (check: (page: screens.Page, language: 'chinese' | 'english') => void) => screens.PAGES.forEach((page) => (['chinese', 'english'] as const).forEach((language) => check(page, language)))

  it('stay in their own window of the wide display, and off its strip of names', () => {
    const wide = screens.SIZE.wide.width / screens.WINDOWS
    each((page, language) => {
      const view = screens.fresh(), on = sheet()
      view.windows = [page, page, page]
      screens.wide(on, view, busy(), language)
      const [ground, ...marks] = on.marks // the first is the glass itself
      expect(ground.right - ground.left).toBe(screens.SIZE.wide.width)
      for (const mark of marks.filter((one) => one.right - one.left > 2)) expect(Math.floor((mark.left + 1) / wide), `${page} ${language} ${JSON.stringify(mark)}`).toBe(Math.floor((mark.right - 1) / wide))
      // what a page writes ends where its window does, foot and top
      const strip = marks.filter((one) => one.words && one.top < screens.TAB).map((one) => one.words)
      expect(strip.sort()).toEqual(screens.PAGES.flatMap((one) => Array(screens.WINDOWS).fill(screens.word(language, one))).sort())
    })
  })

  it('keep the chosen contact’s height clear of the ring round it', () => {
    const drawn = (chosen: boolean) => {
      const on = sheet(), view = screens.fresh()
      view.page = 'situation'
      screens.centre(on, view, { ...busy(), contacts: [contact({ east: 5000, chosen })] }, 'english')
      return on.marks
    }
    const same = (a: Mark, b: Mark) => a.left === b.left && a.right === b.right && a.top === b.top && a.foot === b.foot
    const plain = drawn(false), marks = drawn(true), ring = marks.filter((one) => !one.words && !plain.some((was) => same(was, one)))
    const height = marks.filter((one) => one.words === '80')
    expect([ring.length, height.length]).toEqual([1, 1])
    expect(height[0].foot).toBeLessThanOrEqual(ring[0].top)
  })

  it('never write one word over another, on any glass', () => {
    each((page, language) => {
      const view = screens.fresh(), [across, small] = [sheet(), sheet()]
      view.windows = [page, page, page]
      view.page = page
      screens.wide(across, view, busy(), language)
      screens.centre(small, view, busy(), language)
      expect(over(across.marks), `wide ${page} ${language}`).toEqual([])
      expect(over(small.marks), `centre ${page} ${language}`).toEqual([])
    })
    for (const topic of screens.TOPICS) {
      for (const language of ['chinese', 'english'] as const) {
        const on = sheet()
        screens.upfront(on, { ...screens.fresh(), topic, typed: { place: 'code', digits: '1234', wrong: false } }, busy(), language)
        expect(over(on.marks), `upfront ${topic} ${language}`).toEqual([])
      }
    }
    const on = sheet()
    screens.standby(on, busy())
    expect(over(on.marks), 'standby').toEqual([])
  })

  it('draw their Chinese themselves, a player’s machine having perhaps none', () => {
    paper.whole = false
    try {
      each((page) => {
        const view = screens.fresh(), on = sheet()
        view.windows = [page, page, page]
        view.page = page
        screens.wide(on, view, busy(), 'chinese')
        screens.centre(on, view, busy(), 'chinese')
        screens.upfront(on, view, busy(), 'chinese')
        expect(on.words.length).toBeGreaterThan(0) // the numbers and the Latin letters
        expect(on.words.join('')).not.toMatch(/[\u4e00-\u9fff]/)
      })
    } finally {
      paper.whole = true
    }
  })

  it('keep every word on the glass', () => {
    each((page, language) => {
      const view = screens.fresh(), on = sheet()
      view.page = page
      screens.centre(on, view, busy(), language)
      for (const mark of on.marks.filter((one) => one.words)) {
        expect(Math.min(mark.left, mark.top), `${page} ${language} ${mark.words}`).toBeGreaterThanOrEqual(0)
        expect(Math.max(mark.right, mark.foot), `${page} ${language} ${mark.words}`).toBeLessThanOrEqual(screens.SIZE.centre.width)
      }
    })
  })

  it('name the small display’s keys beside the keys the model has', () => {
    if (!points || !existsSync(read('../assets/j20-cockpit.glb'))) return
    const bytes = readFileSync(read('../assets/j20-cockpit.glb'))
    const { nodes } = JSON.parse(bytes.toString('utf8', 20, 20 + bytes.readUInt32LE(12))) as { nodes: { name?: string; translation?: number[] }[] }
    const [corner, right, , down] = points.cockpit.screens.display_centre
    const less = (a: number[], b: number[]) => a.map((v, k) => v - b[k]), along = (a: number[], b: number[]) => a.reduce((sum, v, k) => sum + v * b[k], 0)
    const [x, y] = [less(right, corner), less(down, corner)], dots = screens.SIZE.centre.width
    for (let number = 1; number <= 20; number++) {
      const at = less(nodes.find((one) => one.name === `display_centre_button_${number}`)!.translation!, corner), spot = screens.spot(number)
      if (spot.edge === 'top' || spot.edge === 'foot') expect(Math.abs((along(at, x) / along(x, x)) * dots - spot.x), `key ${number}`).toBeLessThan(4)
      else expect(Math.abs((along(at, y) / along(y, y)) * dots - spot.y), `key ${number}`).toBeLessThan(4)
    }
  })
})

describe('the J-20’s up-front panel', () => {
  it('takes a radio in MHz, refuses a transponder code with an eight or a nine, and wraps a heading', () => {
    const typed = (place: screens.Place, digits: string) => screens.value({ place, digits, wrong: false }, 0)
    expect(typed('radio_one', '12345')).toBeCloseTo(12.345, 6)
    expect(typed('radio_one', '123')).toBeNull()
    expect(typed('code', '1234')).toBe(1234)
    expect(typed('code', '1284')).toBeNull()
    expect(typed('code', '123')).toBeNull()
    expect(typed('heading', '360')).toBeCloseTo(0, 6)
    expect(typed('heading', '361')).toBeNull()
    expect(typed('altitude', '8000')).toBe(8000)
  })

  it('holds no more than its own digits, and clears to nothing in two presses', () => {
    const view = screens.fresh()
    screens.begin(view, 'altitude')
    for (const digit of '1234567890') screens.type(view, digit)
    expect(view.typed!.digits.length).toBe(screens.LONGEST)
    screens.clear(view)
    expect(view.typed!.digits).toBe('')
    screens.clear(view)
    expect(view.typed).toBeNull()
  })
})

describe('the J-20’s head-up display', () => {
  it('covers the combiner the model builds, seen from its own design eye', () => {
    if (!points) return
    const eye = points.cockpit.eye
    const glass = points.cockpit.combiner[0]
    let left = 0, right = 0, bottom = 0, top = 0
    for (const corner of glass) {
      const x = (corner[2] - eye[2]) / (corner[0] - eye[0]) // out to starboard over forward
      const y = (corner[1] - eye[1]) / (corner[0] - eye[0]) // up over forward
      left = Math.min(left, x)
      right = Math.max(right, x)
      bottom = Math.min(bottom, y)
      top = Math.max(top, y)
    }
    // the field is the glass, to a twentieth of a degree
    const close = (ours: number, theirs: number) => expect(Math.abs(Math.atan(ours) - Math.atan(theirs)) / D).toBeLessThan(0.1)
    close(hud.FIELD.left, left)
    close(hud.FIELD.right, right)
    close(hud.FIELD.bottom, bottom)
    close(hud.FIELD.top, top)
  })

  // laid is every word on the glass as [words, left, right, foot, top], tangents
  const laid = (f: Flight) => {
    const words: [string, number, number, number, number][] = []
    const text: Pen['text'] = (line, x, y, size, align) => {
      const wide = line.length * size * 0.6, left = align === 'right' ? x - wide : align === 'center' ? x - wide / 2 : x
      words.push([line, left, left + wide, y - size * 0.4, y + size * 0.4])
    }
    hud.draw({ ...nib(), text }, f)
    return words
  }
  const told = (turn: number): Flight => {
    // a target 40 degrees off the nose, that far round from starboard
    const toward = { x: Math.sin(40 * D) * Math.cos(turn * D), y: Math.sin(40 * D) * Math.sin(turn * D), z: -Math.cos(40 * D) }
    const path = { x: 0, y: -Math.sin(1.5 * D), z: -Math.cos(1.5 * D) }
    return { ...busy(), body: level(), head: level(), path, armed: false, target: contact({ toward, closure: 290, chosen: true }), autopilot: { ...busy().autopilot, on: true, throttle: true } }
  }

  it('is clear of the clamps that hold the glass’s lower corners', () => {
    // their edges toward its middle, seen from the design eye, degrees: cockpit.py's
    // own blocks (display, combiner.clamp) worked out from there
    for (const [x, y] of [[10.41, -7.22], [9.55, -8.46], [8.95, -9.38], [7.79, -10.39], [6.63, -11.4]])
      for (const side of [-1, 1]) expect(hud.visible(Math.tan(side * x * D), Math.tan(y * D)), `${side * x}, ${y}`).toBe(false)
  })

  it('writes every word where the glass can be seen, and none over another or over the flight path', () => {
    for (const turn of [0, 45, 90, 135, 180]) {
      const words = laid(told(turn))
      expect(words.length).toBeGreaterThan(15)
      expect(words.map(([line]) => line)).toContain('40')
      const hidden = words.filter(([, left, right, foot, top]) => ![left, right].every((x) => [foot, top].every((y) => hud.visible(x, y))))
      expect(hidden.map(([line]) => line), `${turn}`).toEqual([])
      const crossed = words.flatMap((a, k) => words.slice(k + 1).filter((b) => a[1] < b[2] && b[1] < a[2] && a[3] < b[4] && b[3] < a[4]).map((b) => `${a[0]} | ${b[0]}`))
      expect(crossed, `${turn}`).toEqual([])
      const ring = Math.tan(0.45 * D), middle = Math.tan(-1.5 * D)
      expect(words.filter(([, left, right, foot, top]) => left < ring && right > -ring && foot < middle + ring && top > middle - ring).map(([line]) => line), `${turn}`).toEqual([])
    }
  })

  it('holds its clear part inside its field', () => {
    for (const [x, y] of hud.CLEAR) {
      expect(Math.tan(x * D)).toBeGreaterThanOrEqual(hud.FIELD.left)
      expect(Math.tan(x * D)).toBeLessThanOrEqual(hud.FIELD.right)
      expect(Math.tan(y * D)).toBeGreaterThanOrEqual(hud.FIELD.bottom)
      expect(Math.tan(y * D)).toBeLessThanOrEqual(hud.FIELD.top)
    }
    expect(hud.visible(0, 0)).toBe(true)
    expect(hud.visible(Math.tan(30 * D), 0)).toBe(false)
  })

  it('writes the speed and the height in the jet’s own units, and the shot’s cue when it can go', () => {
    const on = nib()
    hud.draw(on, flying({ airspeed: 100, altitude: 8000 }))
    expect(on.words).toContain('360') // 100 m/s is 360 km/h
    expect(on.words).toContain('8000')
    const shooting = nib()
    hud.draw(shooting, flying({
      time: 0, mode: 'missile', armed: true,
      weapon: { name: 'pl15', station: 4, count: 4, ready: true, toward: null, time: null },
      target: contact({ chosen: true }),
    }))
    expect(shooting.words).toContain('SHOOT')
  })

  it('strikes the weapon through while the master switch is safe', () => {
    const safe = nib()
    hud.draw(safe, flying({ mode: 'missile', armed: false, weapon: { name: 'pl15', station: 4, count: 4, ready: false, toward: null, time: null } }))
    expect(safe.words).toContain('PL-15 4')
    expect(safe.words).toContain('SAFE')
  })
})

describe('the J-20’s helmet', () => {
  it('covers 40 degrees by 30', () => {
    expect(Math.atan(helmet.FIELD.right) / D).toBeCloseTo(20, 6)
    expect(Math.atan(helmet.FIELD.left) / D).toBeCloseTo(-20, 6)
    expect(Math.atan(helmet.FIELD.top) / D).toBeCloseTo(15, 6)
    expect(Math.atan(helmet.FIELD.bottom) / D).toBeCloseTo(-15, 6)
  })

  // faced is a head turned so far right and so far up, degrees
  const faced = (turn: number, rise = 0): Attitude => {
    const [s, c, u, v] = [Math.sin(turn * D), Math.cos(turn * D), Math.sin(rise * D), Math.cos(rise * D)]
    return { forward: { x: s * v, y: u, z: -c * v }, right: { x: c, y: 0, z: s }, up: { x: -s * u, y: v, z: c * u } }
  }
  const shows = (turn: number, rise: number, sill: number[][]) => helmet.shows(flying({ body: level(), head: faced(turn, rise) }), sill)

  it('is dark toward the combiner and over the instruments, and lit looking out', () => {
    const sill = [[0, -14 * D], [90 * D, -40 * D]]
    expect([shows(0, 0, sill), shows(12, -6, sill), shows(-20, 5, sill)]).toEqual([false, false, false]) // over the glass
    expect([shows(0, -18, sill), shows(0, -40, sill), shows(45, -30, sill)]).toEqual([false, false, false]) // over the panel
    expect([shows(0, 30, sill), shows(30, 0, sill), shows(-30, 0, sill), shows(90, -30, sill), shows(150, 10, sill)]).toEqual([true, true, true, true, true])
  })

  it.runIf(points?.cockpit.sill)('is dark in the view the pilot sits down to, and over every display of the cockpit as built', () => {
    const { eye, screens: faces, sill } = points!.cockpit
    // the view's rest and its eyes' glance below the head's line (engine.ts)
    const engine = readFileSync(read('./engine.ts'), 'utf8')
    const rest = ['PIT_REST', 'PIT_GLANCE'].reduce((sum, name) => sum + Number(engine.match(new RegExp(`\\b${name}=(-?\\d+)\\*D2R`))![1]), 0)
    expect(rest).toBeLessThan(-10)
    expect(shows(0, rest, sill!)).toBe(false)
    for (const [name, corners] of Object.entries(faces)) {
      const [x, y, z] = [0, 1, 2].map((k) => corners.reduce((sum, p) => sum + p[k], 0) / corners.length - eye[k])
      expect(shows(Math.atan2(z, x) / D, Math.atan2(y, Math.hypot(x, z)) / D, sill!), name).toBe(false)
    }
    for (const turn of [-120, -90, -60, -40, 40, 60, 90, 120]) expect(shows(turn, 0, sill!), `${turn}`).toBe(true)
  })

  it('lays the horizon level when the head is level, and has none looking straight up', () => {
    const line = helmet.horizon(level(), -1, 1)
    expect(line).not.toBeNull()
    expect(line![1]).toBeCloseTo(0, 9)
    expect(line![3]).toBeCloseTo(0, 9)
    const up: Attitude = { forward: { x: 0, y: 1, z: 0 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 0, z: 1 } }
    expect(helmet.horizon(up, -1, 1)).toBeNull()
    // and rises in the field as the head drops: a head pitched 10 degrees down
    // sees it by the tangent of that angle above the middle, so a horizon stuck
    // on the middle cannot pass
    const a = 10 * D
    const down: Attitude = { forward: { x: 0, y: -Math.sin(a), z: -Math.cos(a) }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: Math.cos(a), z: -Math.sin(a) } }
    expect(helmet.horizon(down, 0, 0)![1]).toBeCloseTo(Math.tan(a), 6)
  })

  // drawn is what the helmet draws of a flight with the head turned
  const drawn = (turn: number, rise: number, more: Partial<Flight> = {}) => {
    const on = nib()
    helmet.draw(on, flying({ body: level(), head: faced(turn, rise), ...more }))
    return on
  }

  it('marks a contact out to the side, and the chosen one more', () => {
    const at = (chosen: boolean) => drawn(60, 0, { contacts: [contact({ toward: faced(62).forward, chosen })] })
    expect(at(false).strokes).toBe(drawn(60, 0).strokes + 1)
    expect(at(true).strokes).toBe(drawn(60, 0).strokes + 2)
    expect(at(true).words).toContain('20.0') // its range in km, beside the mark
  })

  it('leaves what is seen through the combiner to the combiner', () => {
    const strokes = (away: number, more = (toward: Vector): Partial<Flight> => ({ contacts: [contact({ toward })] })) => drawn(24, -4, more(faced(away, -4).forward)).strokes - drawn(24, -4, { mode: 'missile' }).strokes
    const seeker = (toward: Vector): Partial<Flight> => ({ mode: 'missile', weapon: { name: 'pl10', station: 1, count: 2, ready: false, toward, time: null } })
    expect([strokes(8), strokes(20)]).toEqual([0, 1])
    expect([strokes(8, seeker), strokes(20, seeker)]).toEqual([0, 5])
  })

  it('writes nothing over the combiner at any turn of the head, and its readings once clear of it', () => {
    const readings = (turn: number) => drawn(turn, -11).words.includes('KM/H')
    expect([24, -24, 40, -40].map(readings)).toEqual([false, false, true, true])
    const laid: string[] = []
    let words = 0
    for (let turn = -90; turn <= 90; turn++)
      for (let rise = -20; rise <= 40; rise += 2) {
        const f = { ...busy(), body: level(), head: faced(turn, rise), contacts: [], target: null }
        if (!helmet.shows(f, [])) continue
        const { forward, right, up } = f.head
        const text: Pen['text'] = (line, x, y, size, align) => {
          words++
          const wide = broad(line, size), left = align === 'right' ? x - wide : align === 'center' ? x - wide / 2 : x
          for (const across of [left, left + wide / 2, left + wide])
            for (const rises of [y - size / 2, y + size / 2]) {
              const toward = { x: forward.x + right.x * across + up.x * rises, y: forward.y + right.y * across + up.y * rises, z: forward.z + right.z * across + up.z * rises }
              if (toward.z >= 0) continue // behind the jet's own nose
              const [a, b] = [-toward.x / toward.z, -toward.y / toward.z]
              if (a > hud.FIELD.left && a < hud.FIELD.right && b > hud.FIELD.bottom && b < hud.FIELD.top) laid.push(`${line} at ${turn}, ${rise}`)
            }
        }
        helmet.draw({ ...nib(), text }, f)
      }
    expect(words).toBeGreaterThan(1000)
    expect(laid).toEqual([])
  })
})
