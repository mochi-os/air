// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { beforeAll, describe, expect, it } from 'vitest'
import { D, FOOT, KNOT, MILE } from '../paint'
import type { World } from '../suite'
import { paper, place, world } from '../testing'
import { approach, type Bench, bench, FINAL } from './bench'
import * as display from './index'
import { view } from './state'

let sea: World
beforeAll(async () => { sea = await world() }, 60000)
const words = (b: Bench): string => b.draw().words.map((x) => x.text).join(' | ')
const touch = (b: Bench, x: number, y: number, phase: 'down' | 'move' | 'up' | 'wheel', way = 0) => display.touch(b.u, b.s, b.w, b.k, x, y, phase, way)
const other = (o: object = {}) => ({ identifier: 'N123AB', place: place(28.13, -177.32), height: 300 * FOOT, distance: 1.2 * MILE, bearing: 0, track: 70 * D, speed: 90 * KNOT, climb: 0, category: 'small', grounded: false, level: 'near', ...o }) as unknown as Bench['s']['contacts'][number]

describe('the map', () => {
  it('has three views, each with its own setting up', () => {
    const b = bench(sea)
    b.on('map', 'Menu', 'TOPO')
    expect(view(b.u).chart.topography).toBe(false)
    b.on('map', 'Map View', 'Map 2')
    expect(b.u.setup.view).toBe(1)
    expect(view(b.u).chart.topography).toBe(true)
    expect(words(b)).toContain('Map 2')
  })

  it('goes with the finger and comes home', () => {
    const b = bench(sea)
    b.draw()
    touch(b, 250, 300, 'down')
    touch(b, 300, 380, 'move')
    touch(b, 330, 420, 'move')
    touch(b, 330, 420, 'up')
    expect(view(b.u).chart.middle).not.toBeNull()
    b.on('map', 'Back')
    expect(view(b.u).chart.middle).toBeNull()
    expect(b.page()).toBe('map')
  })

  it('leads from a field touched to its page', () => {
    const b = bench(sea)
    b.draw()
    const item = Object.values(b.k.sights).flatMap((x) => x.items).find((i) => i.name === 'PMDY' && i.kind === 'airport')!
    expect(item).toBeDefined()
    touch(b, item.points[0].x, item.points[0].y, 'down')
    touch(b, item.points[0].x, item.points[0].y, 'up')
    expect(words(b)).toMatch(/BRG/)
    b.on('map', 'Waypoint Info')
    expect(b.page()).toBe('waypoint/airport')
    expect(b.text()).toContain('PMDY')
  })

  it('has the legs already flown in grey, and only those', () => {
    const inks = (b: Bench): Set<unknown> => {
      const all = new Set<unknown>(), c = new Proxy(paper().c, { get: (t, n) => t[n as keyof typeof t], set: (t, n, v) => { if (n === 'strokeStyle') all.add(v); Reflect.set(t, n, v); return true } })
      display.draw(c, b.u, b.s, b.w, b.k)
      return all
    }
    const b = bench(sea, FINAL), field = approach(b)
    expect(field.identifier).toBe('PMDY')
    expect(inks(b).has('#8d949b')).toBe(true)
    b.s.navigator.active = b.s.navigator.stretches[0].leg.key
    expect(inks(b).has('#8d949b')).toBe(false)
  })

  it('draws out with the wheel turned down, and back', () => {
    const b = bench(sea), before = view(b.u).chart.range
    touch(b, 250, 300, 'wheel', 1)
    expect(view(b.u).chart.range).toBeGreaterThan(before)
    touch(b, 250, 300, 'wheel', -1)
    expect(view(b.u).chart.range).toBe(before)
  })
})

describe('traffic', () => {
  it('shows what the transponder hears, and more of the one touched', () => {
    const b = bench(sea)
    b.open('traffic')
    b.s.contacts = [other()]
    expect(words(b)).toContain('+03')
    const item = Object.values(b.k.sights).flatMap((x) => x.items).find((i) => i.name === 'N123AB')!
    touch(b, item.points[0].x, item.points[0].y, 'down')
    touch(b, item.points[0].x, item.points[0].y, 'up')
    expect(b.u.contact).toBe('N123AB')
    expect(words(b)).toContain('N123AB')
  })

  it('puts a window over the map for an advisory, which the pilot closes for as long as it lasts', () => {
    const b = bench(sea)
    b.s.contacts = [other({ level: 'advisory' })]
    expect(words(b)).toContain('TRAFFIC ALERT')
    b.on('map', 'Close')
    expect(words(b)).not.toContain('TRAFFIC ALERT')
    b.s.contacts = []
    display.step(b.u, b.s, b.w, 0.1)
    b.s.contacts = [other({ level: 'advisory' })]
    b.on('map', 'Go to Traffic')
    expect(b.page()).toBe('traffic')
    expect(words(b)).not.toContain('TRAFFIC ALERT')
  })

  it('tests its symbols from the menu on the ground, and stops by itself', () => {
    const b = bench(sea)
    b.open('traffic')
    expect(() => b.on('map', 'Menu', 'Test')).toThrow()
    b.u.map.windows = []
    b.s.flight.grounded = true
    b.on('map', 'Menu', 'Test')
    expect(words(b)).toContain('TEST MODE')
    b.run(9)
    expect(words(b)).not.toContain('TEST MODE')
  })
})

describe('terrain', () => {
  const warn = (b: Bench) => { b.s.alerts = [{ kind: 'impact', threat: 'terrain', level: 'warning', place: place(28.14, -177.33, 500), height: 100 }] as typeof b.s.alerts }

  it('puts its window over any other page and goes to its own at a touch', () => {
    const b = bench(sea)
    b.open('system')
    warn(b)
    expect(words(b)).toMatch(/TERRAIN/)
    b.on('map', 'Go to Terrain')
    expect(b.page()).toBe('terrain')
    expect(b.u.map.windows).toEqual([])
  })

  it('is inhibited from the window, and says so', () => {
    const b = bench(sea)
    warn(b)
    b.on('map', 'Inhibit Terrain')
    expect(b.s.terrain.inhibited).toBe(true)
    b.s.alerts = []
    b.open('terrain')
    expect(words(b)).toContain('TER INHB')
  })

  it('has its settings in its menu', () => {
    const b = bench(sea)
    b.open('terrain')
    b.on('map', 'Menu', 'Arc', 'Legend', 'RP Mode')
    expect(b.u.setup.terrain).toMatchObject({ arc: true, legend: false })
    expect(b.s.terrain.reduced).toBe(true)
  })

  it('keeps the shadow round the altitude to the size of its figures, whatever the canvas has', () => {
    const b = bench(sea), blurs: number[] = []
    b.open('terrain')
    const c = new Proxy(paper().c, {
      get: (held, name) => (name === 'getTransform' ? () => ({ a: 0.25 }) : Reflect.get(held, name)),
      set: (held, name, value) => { if (name === 'shadowBlur') blurs.push(value as number); return Reflect.set(held, name, value) },
    })
    display.draw(c, b.u, b.s, b.w, b.k)
    expect(blurs).toEqual([1, 0]) // the canvas's transform leaves a shadow alone
  })

  it('says that it has none where there is none', () => {
    const b = bench({ ...sea, relief: null })
    b.open('terrain')
    expect(words(b)).toContain('No Terrain Data')
  })
})

describe('weather', () => {
  it('opens each service with nothing received', () => {
    const b = bench(sea)
    b.open('weather')
    b.on('map', 'FIS-B Weather')
    expect(b.page()).toBe('weather/broadcast')
    expect(words(b)).toContain('FIS-B')
    b.on('map', 'Menu', 'Legend')
    expect(b.u.setup.weather.broadcast.legend).toBe(true)
  })

  it('has the page of the chosen shortcut on the bar', () => {
    const b = bench(sea)
    b.u.setup.shortcut = 'weather/scope'
    display.knob(b.u, b.s, b.w, 'left_outer', 9)
    expect(b.page()).toBe('weather/scope')
  })
})
