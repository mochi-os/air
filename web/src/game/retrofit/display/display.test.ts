// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { beforeAll, describe, expect, it } from 'vitest'
import { D, FOOT } from '../paint'
import type { World } from '../suite'
import { lit, paper, world } from '../testing'
import { approach, type Bench, bench, FINAL, poke, touching } from './bench'
import * as display from './index'
import { names } from './pages'
import type { Half } from './state'

let sea: World, hills: World
beforeAll(async () => { sea = await world(); hills = await world((p) => 300 * FOOT + 250 * FOOT * Math.sin(p.latitude * 9000)) }, 60000)

// sound draws the whole glass and looks that nothing was left saved, written nowhere or empty.
const sound = (b: Bench, where: string): void => { const p = b.draw(); expect(p.depth(), where).toBe(0); expect(p.marks(), where).toBeGreaterThan(0) }

describe('every page and every key', () => {
  // The walk begins at each page, and at the flight display, and touches everything lit once, each from a fresh unit: a window that opens is walked in its turn.
  function walk(half: Half, from: { trail: string[]; windows: string[] }[], prepared: () => Bench): { touched: number; places: Set<string> } {
    const queue = [...from], places = new Set<string>(), name = (x: { trail: string[]; windows: string[] }) => `${x.trail[x.trail.length - 1]} > ${x.windows.join(' > ')}`
    let touched = 0
    while (queue.length) {
      const at = queue.shift()!
      if (places.has(name(at))) continue
      places.add(name(at))
      const stand = () => { const b = prepared(); b.u.trail = [...at.trail]; b.u[half].windows = [...at.windows]; if (at.windows.some((n) => n.startsWith('entry:'))) b.u.entry.begun = false; return b }
      const first = stand()
      sound(first, name(at))
      const all = lit(touching(first, half).layout())
      all.forEach((_, i) => {
        const b = stand(), p = touching(b, half), found = lit(p.layout())[i], where = `${name(at)}: ${(found.widget.name ?? found.widget.words ?? '').replace(/\n/g, ' ')}`
        if (found.widget.name === 'attitude') return // the ground of the whole side, whose middle lies under the compass: touched in a test of its own
        const next = () => { const own = b.u[half].windows; if (own.length < 4) queue.push({ trail: [...b.u.trail], windows: [...own] }) }
        try { poke(p, found.widget, found.list) } catch (e) { throw new Error(`${where}: ${String(e)}`) }
        b.run(0.1)
        sound(b, where)
        touched++
        next()
      })
    }
    return { touched, places }
  }

  it('opens every page of the map side by name, in both widths, and draws it', () => {
    for (const w of [sea, hills]) for (const name of names) for (const split of ['narrow', 'wide'] as const) { const b = bench(w); b.u.split = split; b.open(name); sound(b, `${name} ${split}`); expect(b.text().length, name).toBeGreaterThan(10) }
  })

  it('touches every key of the map side', () => {
    const done = walk('map', [...names.map((n) => ({ trail: n === 'home' ? ['home'] : ['home', n], windows: [] })), { trail: ['home'], windows: ['menu:display'] }], () => { const b = bench(sea); approach(b); b.run(0.1); return b })
    expect(done.touched).toBeGreaterThan(1000)
    expect([...done.places].filter((p) => p.includes('>')).length).toBeGreaterThan(names.length)
  }, 600000)

  it('touches every key of the flight display', () => {
    const done = walk('flight', [[], ['menu:display']].map((windows) => ({ trail: ['home', 'map'], windows })), () => { const b = bench(hills, FINAL); approach(b); b.u.setup.ranging = true; b.run(0.1); return b })
    expect(done.touched).toBeGreaterThan(200)
  }, 600000)
})

describe('where there is nothing to go by', () => {
  it('stands on every page with no database, no ground known and no plan', () => {
    for (const w of [{ ...sea, database: null, relief: null }, { ...sea, database: null }, { ...sea, relief: null }] as World[])
      for (const name of names) { const b = bench(w); b.open(name); sound(b, name) }
  })

  it('stands on every page on the ground, still, with everything at nought', () => {
    for (const name of names) { const b = bench(sea, { grounded: true, height: 0, pressure: 12 * FOOT, airspeed: 0, true: 0, speed: 0, climb: 0, wind: { from: 0, speed: 0 }, flown: 0 }); b.open(name); sound(b, name) }
  })

  it('stands at the ends of what it can be shown', () => {
    for (const o of [{ pitch: 89 * D, roll: 179 * D }, { pitch: -89 * D, roll: -179 * D }, { heading: 0, track: 359.99 * D, turn: 2 }, { airspeed: 400, true: 450, climb: 90, pressure: 12000 }, { airspeed: -5, true: -5, climb: -90, pressure: -300 }, { height: null, slip: 3, load: -4 }] as Partial<Bench['s']['flight']>[])
      for (const split of ['narrow', 'wide', 'full'] as const) { const b = bench(hills, o); b.u.split = split; b.u.setup.load.on = true; b.run(0.3); sound(b, JSON.stringify(o)) }
  })
})

describe('the supply and the light', () => {
  it('is on and past its first page when it is made', () => {
    const b = bench(sea)
    expect(display.brightness(b.u)).toBe(1)
    expect(b.text('flight')).toContain('heading flown')
  })

  it('goes dark with the supply whatever page it is on, lets go of what is held, and starts again with its setup kept', () => {
    const b = bench(sea)
    b.open('system')
    b.u.setup.units.altitude = 'metres'
    b.u.map.windows = ['menu:map']
    display.push(b.u, b.s, b.w, 'left', true)
    display.power(b.u, b.s, false)
    expect(display.brightness(b.u)).toBe(0)
    expect(b.u.held).toEqual([])
    expect(b.u.map.windows).toEqual([])
    expect(b.draw().words).toEqual([])
    display.push(b.u, b.s, b.w, 'power', true)
    display.push(b.u, b.s, b.w, 'power', false)
    expect(display.brightness(b.u)).toBe(0) // its own key does nothing with no supply
    display.power(b.u, b.s, true)
    expect(b.u.power.stage).toBe('splash')
    expect(b.draw().words.map((x) => x.text).join(' ')).toMatch(/G500H/i)
    b.run(10)
    expect(b.u.power.stage).not.toBe('splash')
    expect(b.u.setup.units.altitude).toBe('metres')
    const since = b.u.power.since
    display.power(b.u, b.s, true)
    expect(b.u.power.since).toBe(since)
  })

  it('goes off when its key is held, not before four seconds are up, and comes on at a push', () => {
    const b = bench(sea)
    display.push(b.u, b.s, b.w, 'power', true)
    b.run(3)
    expect(display.brightness(b.u)).toBe(1)
    b.run(1.5)
    display.push(b.u, b.s, b.w, 'power', false)
    expect(display.brightness(b.u)).toBe(0)
    b.hold('power', 0.2)
    expect(b.u.power.stage).toBe('splash')
  })

  it('shines as the pilot sets it', () => {
    const b = bench(sea)
    b.open('system/backlight')
    b.on('map', 'Dimmer', 'Dimmer')
    expect(display.brightness(b.u)).toBeCloseTo(0.9)
    b.on('map', 'Brighter')
    expect(display.brightness(b.u)).toBeCloseTo(0.95)
    expect(b.text()).toContain('95%')
  })
})

describe('the knobs and the glass', () => {
  const knob = (b: Bench, ring: string, clicks: number) => display.knob(b.u, b.s, b.w, ring, clicks)

  it('goes along the pages with the left outer ring and draws the map in with the inner', () => {
    const b = bench(sea), before = b.u.setup.views[0].chart.range
    knob(b, 'left_inner', 1)
    expect(b.u.setup.views[0].chart.range).toBeLessThan(before)
    knob(b, 'left_outer', 1)
    expect(b.page()).toBe('traffic')
    knob(b, 'left_outer', 1)
    expect(b.page()).toBe('terrain')
    knob(b, 'left_outer', 1)
    expect(b.page()).toBe('charts')
    knob(b, 'left_outer', 1)
    expect(b.page()).toBe('weather/broadcast')
    knob(b, 'left_outer', 5)
    expect(b.page()).toBe('weather/broadcast')
    knob(b, 'left_outer', -9)
    expect(b.page()).toBe('map')
  })

  it('goes along the bugs with the right outer ring, turns one with the inner, and goes back to the heading by itself', () => {
    const b = bench(sea), pressure = b.s.baro.pressure, before = b.s.bugs.heading
    knob(b, 'right_inner', 3)
    expect((b.s.bugs.heading - before) / D).toBeCloseTo(3)
    knob(b, 'right_outer', 1)
    knob(b, 'right_inner', 1)
    expect(b.s.bugs.altitude).not.toBeNull()
    knob(b, 'right_outer', 2)
    expect(b.u.control.which).toBe('setting')
    knob(b, 'right_inner', 1)
    expect(b.s.baro.pressure).toBeGreaterThan(pressure)
    b.run(10.5)
    expect(b.u.control.which).toBe('heading')
  })

  it('brings a bug to what is flown at a push of the knob', () => {
    const b = bench(sea, { heading: 100 * D })
    knob(b, 'right_inner', 30)
    b.hold('right', 0.2)
    expect(Math.round(b.s.bugs.heading / D)).toBe(Math.round(100 - b.s.variation / D))
  })

  it('works the flight display with the left knob after it has been held in, and the map again after another', () => {
    const b = bench(sea)
    b.hold('left', 1.5)
    const before = b.s.bugs.heading, range = b.u.setup.views[0].chart.range
    knob(b, 'left_inner', 2)
    expect(b.s.bugs.heading).not.toBe(before)
    expect(b.u.setup.views[0].chart.range).toBe(range)
    b.hold('left', 1.5)
    knob(b, 'left_inner', 1)
    expect(b.u.setup.views[0].chart.range).not.toBe(range)
  })

  it('gives the flight display the whole glass and shares it again', () => {
    const b = bench(sea)
    b.on('flight', 'Full')
    expect(b.u.split).toBe('full')
    sound(b, 'full')
    b.on('flight', 'Split')
    expect(b.u.split).toBe('narrow')
    b.open()
    b.on('map', 'Resize')
    expect(b.u.split).toBe('wide')
    b.on('map', 'Resize')
    expect(b.u.split).toBe('narrow')
  })

  it('takes a finger where it is, on whichever side', () => {
    const b = bench(sea), at = (x: number, y: number) => { for (const phase of ['down', 'up'] as const) display.touch(b.u, b.s, b.w, b.k, x, y, phase, 0) }
    b.draw()
    at(115, 694) // Home, at the foot of the map's side
    expect(b.page()).toBe('home')
    at(512 + 115, 700) // Menu, at the foot of the flight display
    expect(b.u.flight.windows).toEqual(['menu:primary'])
    expect(b.page()).toBe('home')
  })

  it('puts a control\'s small menu away at a touch on the open sky', () => {
    const b = bench(sea)
    b.on('flight', 'heading chosen')
    expect(b.u.control.open).toBe(true)
    for (const phase of ['down', 'up'] as const) display.touch(b.u, b.s, b.w, b.k, 540, 40, phase, 0)
    expect(b.u.control.open).toBe(false)
  })

  it('draws the same from the same: nothing hangs on when or how often', () => {
    const one = bench(hills, FINAL), two = bench(hills, FINAL), a = paper(), c = paper()
    display.draw(a.c, one.u, one.s, one.w, one.k)
    display.draw(paper().c, two.u, two.s, two.w, two.k)
    display.draw(c.c, two.u, two.s, two.w, two.k)
    expect(c.words.map((x) => x.text)).toEqual(expect.arrayContaining(a.words.filter((x) => /^[A-Z]{3,}$/.test(x.text)).map((x) => x.text)))
  })
})
