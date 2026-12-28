// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { beforeAll, describe, expect, it } from 'vitest'
import { FOOT, MILE } from '../paint'
import { messages, unread, type World } from '../suite'
import { world } from '../testing'
import { approach, type Bench, bench } from './bench'
import * as display from './index'

let sea: World
beforeAll(async () => { sea = await world() }, 60000)
const words = (b: Bench): string => b.draw().words.map((x) => x.text).join(' | ')
const letters = (b: Bench, text: string): void => { for (const l of text) b.on('map', l === ' ' ? 'Space' : l); b.on('map', 'Enter') }

describe('the flight plan', () => {
  it('shows the navigator\'s, with the leg being flown, and has nothing to change it with', () => {
    const b = bench(sea)
    b.open('plan')
    expect(words(b)).toMatch(/No |Create|empty/i)
    approach(b)
    b.run(0.2)
    const all = words(b), before = JSON.stringify(b.s.navigator.plan)
    for (const name of ['EKUZY', 'RW06', 'ESOVY']) expect(all).toContain(name)
    b.on('map', 'Menu')
    b.draw()
    expect(JSON.stringify(b.s.navigator.plan)).toBe(before)
  })

  it('gives each column what the pilot picks', () => {
    const b = bench(sea)
    approach(b)
    b.open('plan')
    b.u.map.windows = ['choice:column/0']
    b.on('map', 'Est. Time En Route')
    expect(b.u.setup.columns[0]).toBe('ETE')
    expect(words(b)).toContain('ETE')
  })
})

describe('waypoints', () => {
  it('finds a field by its letters and shows what is known of it', () => {
    const b = bench(sea)
    b.u.trail = ['home', 'waypoint/airport']
    b.u.map.windows = ['entry:waypoint/airport']
    letters(b, 'PMDY')
    expect(b.text()).toContain('PMDY')
    expect(b.u.recent[0].identifier).toBe('PMDY')
    b.on('map', 'Runways')
    expect(words(b)).toMatch(/06/)
    b.on('map', 'FREQs')
    expect(words(b)).toMatch(/12\d\.\d\d\d/)
  })

  it('lists the nearest, the plan\'s and those looked at', () => {
    const b = bench(sea)
    approach(b)
    b.open('find')
    b.on('map', 'Nearest')
    expect(b.text()).toContain('PMDY')
    b.on('map', 'Flight Plan')
    expect(b.text()).toContain('EKUZY')
  })

  it('leaves out a field whose runway is shorter than the pilot asks for', () => {
    const b = bench(sea)
    b.u.setup.criteria.length = 4 * MILE
    b.open('find')
    b.on('map', 'Nearest')
    expect(b.text()).not.toContain('PMDY')
  })

  it('puts a frequency into the radio from its line', () => {
    const b = bench(sea)
    b.u.waypoints.airport = { kind: 'airport', identifier: 'PMDY', region: b.w.database!.named('PMDY')[0].region }
    b.open('waypoint/airport')
    b.u.frequency = { value: 122900000, name: 'PMDY' }
    b.u.map.windows = ['menu:load']
    b.on('map', 'Standby')
    expect(b.s.radio.tuned.com1.standby).toBe(122900000)
  })
})

describe('charts, music, video and emergency', () => {
  it('has no charts to show and says so', () => {
    const b = bench(sea)
    b.open('charts')
    expect(words(b)).toMatch(/No |not available|unavailable/i)
  })

  it('keeps a channel on a preset held for three seconds and goes to it at a touch', () => {
    const b = bench(sea)
    b.open('music')
    b.on('map', 'Channel up', 'Channel up')
    expect(b.u.tuner.station).toBe(2)
    const at = display.layout({ u: b.u, s: b.s, w: b.w, k: b.k, p: b.u.map, wide: 512 }, 'map').widgets.find((x) => x.name === 'preset 0')!, x = at.x + at.w / 2, y = at.y + at.h / 2
    display.touch(b.u, b.s, b.w, b.k, x, y, 'down', 0)
    b.run(3.2)
    display.touch(b.u, b.s, b.w, b.k, x, y, 'up', 0)
    expect(b.u.tuner.presets[0]).toBe(2)
    b.on('map', 'Channel down', 'preset 0')
    expect(b.u.tuner.station).toBe(2)
  })

  it('sets the picture of a camera that sends none', () => {
    const b = bench(sea)
    b.open('video')
    expect(words(b)).toContain('No Video Input Signal')
    b.on('map', 'Settings', 'Increase')
    expect(b.text()).toContain('55%')
    b.on('map', 'Restore Defaults', 'Yes')
    expect(b.text()).toContain('50%')
  })

  it('has no emergency mode to turn on in a helicopter', () => {
    const b = bench(sea)
    b.open('emergency')
    expect(() => b.on('map', 'Smart Glide')).toThrow()
  })
})

describe('the system pages', () => {
  it('lists its databases with their dates, and warns of one past its end until it is acknowledged', () => {
    const b = bench(sea)
    b.s.flight.time = Date.parse('2027-06-01T00:00:00Z') / 1000
    b.run(0.3)
    b.open('system/status')
    expect(words(b)).toMatch(/Expired/)
    expect(messages(b.s, 'display').some((m) => m.title.includes('Navigation database'))).toBe(true)
    expect(unread(b.s, 'display')).toBe(true)
    b.open()
    b.on('map', 'Advisory')
    expect(b.page()).toBe('advisories')
    expect(words(b)).toContain('Navigation database')
    b.on('map', 'Advisory')
    expect(b.page()).toBe('home')
    expect(unread(b.s, 'display')).toBe(false)
  })

  it('says when it has no ground to draw, and takes it back when it has', () => {
    const b = bench({ ...sea, relief: null })
    expect(messages(b.s, 'display').map((m) => m.title)).toContain('SVT Disabled.')
    b.w.relief = sea.relief
    b.run(0.2)
    expect(messages(b.s, 'display').map((m) => m.title)).not.toContain('SVT Disabled.')
  })

  it('changes a unit everywhere it is written', () => {
    const b = bench(sea)
    b.open('system/units')
    b.on('map', 'Altitude', 'Meters (M)', 'Distance', 'Metric (KM)')
    expect(b.u.setup.units).toMatchObject({ altitude: 'metres', distance: 'metric' })
    b.on('map', 'NAV Angle', 'User (°U)', '1', '2', 'Enter')
    expect(b.u.setup.units.angle).toBe('user')
    expect((b.u.setup.units.offset * 180) / Math.PI).toBeCloseTo(12)
    expect(b.text()).toContain('12°E')
    b.open('waypoint/airport')
    expect(words(b)).toMatch(/KM/)
  })

  it('has the least runway asked for in the pilot\'s own unit', () => {
    const b = bench(sea)
    b.open('system/setup')
    b.on('map', 'Min Runway Length', '3', '0', '0', '0', 'Enter')
    expect(b.u.setup.criteria.length / FOOT).toBeCloseTo(3000)
    b.on('map', 'Runway Surface', 'Hard Only')
    expect(b.u.setup.criteria.surface).toBe('hard')
  })

  it('gives the click its loudness, and stops at both ends', () => {
    const b = bench(sea)
    b.open('system/setup')
    for (let n = 0; n < 5; n++) b.on('map', 'Louder')
    expect(b.u.setup.click).toBe(1)
    expect(() => b.on('map', 'Louder')).toThrow()
  })

  it('keeps what each of the crew has set apart from the others', () => {
    const b = bench(sea)
    b.open('system/crew')
    b.on('map', 'New Profile')
    letters(b, 'ANNA')
    b.on('map', 'Activate')
    expect(b.u.active).toBe(1)
    b.u.setup.units.distance = 'statute'
    b.on('map', 'profile Default', 'Activate')
    expect(b.u.setup.units.distance).toBe('nautical')
    b.on('map', 'profile ANNA', 'Activate')
    expect(b.u.setup.units.distance).toBe('statute')
    b.on('map', 'profile ANNA', 'Delete', 'OK')
    expect(b.u.profiles.map((p) => p.name)).toEqual(['Default'])
    expect(b.u.active).toBe(0)
    expect(b.u.setup.units.distance).toBe('nautical')
  })

  it('takes no name twice, holds no more than ten, and leaves the first one be', () => {
    const b = bench(sea)
    b.open('system/crew')
    b.on('map', 'New Profile')
    letters(b, 'DEFAULT')
    expect(b.text()).toContain('already in use')
    b.on('map', 'OK', 'profile Default')
    expect(() => b.on('map', 'Delete')).toThrow()
    b.on('map', 'Cancel')
    while (b.u.profiles.length < 10) b.u.profiles = [...b.u.profiles, { name: `P${b.u.profiles.length}`, setup: structuredClone(b.u.setup) }]
    expect(() => b.on('map', 'New Profile')).toThrow()
  })

  it('asks who is flying as it starts, where there is more than one', () => {
    const b = bench(sea)
    b.u.profiles = [...b.u.profiles, { name: 'ANNA', setup: { ...structuredClone(b.u.setup), start: 'traffic' } }]
    display.power(b.u, b.s, false)
    display.power(b.u, b.s, true)
    b.run(8)
    expect(b.u.power.stage).toBe('databases')
    expect(words(b)).toContain('ANNA')
    const at = (x: number, y: number) => { for (const phase of ['down', 'up'] as const) display.touch(b.u, b.s, b.w, b.k, x, y, phase, 0) }, list = display.first(b.u, b.s, b.w, b.k).lists![0]
    at(list.x + 40, list.y + 72 + 30) // the second of the crew
    expect(b.u.active).toBe(1)
    const on = display.first(b.u, b.s, b.w, b.k).widgets.find((x) => x.words === 'Continue')!
    at(on.x + 20, on.y + 20)
    expect(b.u.power.stage).toBe('running')
    expect(b.page()).toBe('traffic')
  })
})
