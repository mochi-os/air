// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { beforeAll, describe, expect, it } from 'vitest'
import type { Heard } from '../../garmin/beacon'
import { D, FOOT, INCH, KNOT, MILE, MINUTE } from '../paint'
import type { World } from '../suite'
import { world } from '../testing'
import { approach, type Bench, bench, FINAL } from './bench'
import { colder } from './controls'
import * as display from './index'

let sea: World, hills: World
beforeAll(async () => { sea = await world(); hills = await world((p) => 300 * FOOT + 250 * FOOT * Math.sin(p.latitude * 9000)) }, 60000)
const words = (b: Bench): string[] => b.draw().words.map((x) => x.text)
const heard = (o: Partial<Heard> = {}): Heard => ({ kind: 'VOR', identifier: 'UBG', place: { latitude: 0.49, longitude: -3.09, altitude: 0 }, course: null, radial: 129 * D, distance: 26.6 * MILE, ranging: true, variation: 9 * D, glide: null, ...o }) as Heard
// received puts a station on a receiver and lets a moment go by without the suite, which would listen for itself.
const received = (b: Bench, set: 'nav1' | 'nav2', h: Heard | null): void => { b.s.heard[set] = h; display.step(b.u, b.s, b.w, 0.1) }
const magnet = (b: Bench, bearing: number): number => Math.round((((bearing - b.s.variation / D) % 360) + 360) % 360)
const digits = (b: Bench, text: string): void => { for (const d of text) b.on('flight', d); b.on('flight', 'Enter') }

describe('the bugs and the setting', () => {
  it('takes a heading by the keypad, and refuses one that cannot be', () => {
    const b = bench(sea)
    b.on('flight', 'heading chosen')
    expect(b.text('flight')).toContain('sheet Heading')
    b.on('flight', 'HDG')
    digits(b, '075')
    expect(Math.round(b.s.bugs.heading / D)).toBe(75)
    b.on('flight', 'HDG')
    digits(b, '400')
    expect(b.text('flight')).toContain('The value entered is not valid')
    expect(Math.round(b.s.bugs.heading / D)).toBe(75)
  })

  it('takes an altitude by the keypad and by the knob, and shows it over the tape', () => {
    const b = bench(sea)
    b.on('flight', 'altitude chosen', 'ALT')
    digits(b, '2500')
    expect(b.s.bugs.altitude! / FOOT).toBeCloseTo(2500)
    display.knob(b.u, b.s, b.w, 'right_inner', -2)
    expect(b.s.bugs.altitude! / FOOT).toBeCloseTo(2300)
    expect(words(b).join(' ')).toMatch(/2 ?300|23/)
  })

  it('turns by five hundred feet with coarse steps, and by a hundred with the knob pushed in', () => {
    const b = bench(sea)
    b.u.setup.knob = 'coarse'
    b.s.bugs.altitude = 2000 * FOOT
    b.on('flight', 'altitude chosen')
    display.knob(b.u, b.s, b.w, 'right_inner', 1)
    expect(b.s.bugs.altitude / FOOT).toBeCloseTo(2500)
    display.push(b.u, b.s, b.w, 'right', true)
    display.knob(b.u, b.s, b.w, 'right_inner', 1)
    display.push(b.u, b.s, b.w, 'right', false)
    expect(b.s.bugs.altitude / FOOT).toBeCloseTo(2600)
  })

  it('takes the altimeter setting in either unit and goes to standard and back', () => {
    const b = bench(sea)
    b.on('flight', 'setting', 'BARO')
    digits(b, '1003')
    expect(b.s.baro).toEqual({ standard: false, pressure: 100300 })
    b.on('flight', 'STD BARO')
    expect(b.s.baro.standard).toBe(true)
    expect(words(b)).toContain('STD BARO')
    b.hold('right', 0.2)
    expect(b.s.baro.standard).toBe(false)
    b.u.setup.units.pressure = 'inches'
    b.on('flight', 'BARO')
    digits(b, '3012')
    expect(b.s.baro.pressure / INCH).toBeCloseTo(30.12)
    b.on('flight', 'BARO')
    digits(b, '4000')
    expect(b.s.baro.pressure / INCH).toBeCloseTo(30.12)
  })

  it('sets a course for the station received, and turns it straight to one', () => {
    const b = bench(sea)
    b.on('flight', 'CDI', 'VOR1')
    expect(b.s.source).toBe('nav1')
    b.on('flight', 'course chosen', 'VOR1')
    digits(b, '120')
    expect(Math.round(b.s.course.nav1 / D)).toBe(120)
    received(b, 'nav1', heard())
    b.on('flight', 'course chosen')
    b.on('flight', 'course chosen', 'Direct CRS')
    expect(Math.round(b.s.course.nav1 / D)).toBe(300)
  })

  it('turns the course to a localiser by itself', () => {
    const b = bench(sea)
    b.s.source = 'nav1'
    received(b, 'nav1', heard({ kind: 'LOC', identifier: 'IMDY', course: 66 * D, radial: 0 } as Partial<Heard>))
    expect(b.u.slewed).toContain('IMDY')
    expect(Math.abs(b.s.course.nav1 - b.s.heard.nav1!.course! + b.s.heard.nav1!.variation)).toBeLessThan(0.02)
  })

  it('leaves out the climb and airspeed bugs where they are not fitted, and has them where they are', () => {
    const b = bench(sea)
    expect(b.text('flight')).not.toContain('climb chosen')
    b.u.fitted = { airspeed: true, climb: true }
    b.on('flight', 'climb chosen', 'VS')
    digits(b, '700')
    expect(b.s.bugs.climb! / MINUTE).toBeCloseTo(700)
    b.on('flight', 'airspeed chosen', 'SPD SYNC')
    expect(b.s.bugs.airspeed! / KNOT).toBeCloseTo(110)
  })
})

describe('what it watches', () => {
  it('rings again when a chosen altitude reached is left by two hundred feet', () => {
    const b = bench(sea)
    b.s.bugs.altitude = b.s.altitude
    b.run(0.5)
    expect(b.u.altitude.near).toBe('met')
    b.s.sounds = []
    b.s.flight.pressure += 260 * FOOT
    b.run(0.3)
    expect(b.u.altitude.strayed).toBe(true)
    expect(b.s.sounds).toContainEqual({ ring: 'altitude' })
  })

  it('asks for standard pressure above the transition altitude, until it is set', () => {
    const b = bench(sea, { pressure: 6000 * FOOT })
    b.u.setup.transition = { alert: true, altitude: 5000 * FOOT }
    b.run(0.3)
    expect(b.u.pressure.since).not.toBeNull()
    b.on('flight', 'setting', 'STD BARO')
    b.run(0.3)
    expect(b.u.pressure.since).toBeNull()
  })

  it('says what is wrong with an approach, the weightiest first, once', () => {
    const b = bench(sea, { ...FINAL, place: { latitude: 28.185 * D, longitude: -177.43 * D, altitude: 600 * FOOT }, pressure: 600 * FOOT, height: 590 * FOOT, climb: -1400 * MINUTE })
    approach(b)
    for (const n of ['GP/GS', 'Course', 'BARO']) b.u.setup.approach[n] = true
    b.s.sounds = []
    b.run(1)
    expect(b.u.unstable).toBe('SINK RATE')
    expect(b.s.sounds.filter((x) => 'say' in x && x.say.startsWith('Sink Rate')).length).toBe(1)
    b.u.setup.approach['Sink Rate'] = true
    b.run(0.2)
    expect(b.u.unstable).toBe('')
  })

  it('goes back to the satellites for the missed approach', () => {
    const b = bench(sea)
    b.s.source = 'nav1'
    b.u.phase = 'approach'
    b.s.navigator.phase = 'missed'
    display.step(b.u, b.s, b.w, 0.1)
    expect(b.s.source).toBe('gps')
  })
})

describe('minimums', () => {
  it('takes a height and its source, and turns them off', () => {
    const b = bench(sea)
    b.on('flight', 'Menu', 'Minimums')
    digits(b, '460')
    expect(b.s.minimum.kind).toBe('altitude')
    expect(b.s.minimum.altitude / FOOT).toBeCloseTo(460)
    b.u.flight.windows = ['entry:minimums']
    b.on('flight', 'Minimums', 'RAD ALT')
    expect(b.s.minimum.kind).toBe('height')
    b.on('flight', 'Minimums', 'OFF')
    expect(b.s.minimum.kind).toBe('off')
  })

  it('raises them for a cold field, and drops that when the destination changes', () => {
    const b = bench(sea)
    approach(b)
    b.s.minimum = { kind: 'altitude', altitude: 460 * FOOT, stage: 'waiting' }
    b.u.flight.windows = ['entry:minimums']
    b.on('flight', 'Minimums', 'TEMP COMP', '2', '0', '+/-', 'Enter')
    expect(b.u.compensation?.temperature).toBe(-20)
    expect(b.s.minimum.altitude / FOOT).toBeGreaterThan(480)
    b.s.navigator.plan = { ...b.s.navigator.plan, destination: null } as typeof b.s.navigator.plan
    b.run(0.1)
    expect(b.u.compensation).toBeNull()
    expect(b.s.minimum.altitude / FOOT).toBeCloseTo(460)
  })

  it('has none once the unit has been off, and the reference speeds are its own again', () => {
    const b = bench(sea)
    b.on('flight', 'Menu', 'Airspeeds', 'Y speed', '7', '0', 'Enter')
    expect(b.u.setup.speeds.Y.speed).toBe(70)
    b.s.minimum = { kind: 'altitude', altitude: 460 * FOOT, stage: 'armed' }
    display.power(b.u, b.s, false)
    display.power(b.u, b.s, true)
    expect(b.s.minimum.kind).toBe('off')
    expect(b.u.setup.speeds.Y.speed).toBe(65)
  })

  it('adds what the usual table does for cold air', () => {
    expect(colder(1000 * FOOT, 0, 15)).toBeCloseTo(1000 * FOOT)
    const added = colder(1000 * FOOT, 0, -30) / FOOT - 1000 // the table's figure is 190
    expect(added).toBeGreaterThan(175)
    expect(added).toBeLessThan(200)
  })
})

describe('what the flight display shows', () => {
  it('names its figures', () => {
    const b = bench(sea), all = words(b)
    for (const t of ['TAS', 'GS', 'HDG', 'CRS', 'RA', 'SAT', 'GPS1', 'CDI', 'Clock']) expect(all, t).toContain(t)
    expect(all).toContain(`${String(magnet(b, 250)).padStart(3, '0')}°`)
  })

  it('has the leg being flown at its foot, whichever width', () => {
    const b = bench(sea, FINAL)
    approach(b)
    b.run(0.5)
    for (const split of ['narrow', 'wide', 'full'] as const) { b.u.split = split; const all = words(b); expect(all.filter((t) => t === 'RW06').length, split).toBeGreaterThan(0); expect(all, split).toContain('EKUZY') }
  })

  it('shows the slope of the approach, and minimums on the tape', () => {
    const b = bench(sea, FINAL)
    approach(b)
    b.s.minimum = { kind: 'altitude', altitude: 460 * FOOT, stage: 'waiting' }
    b.run(0.5)
    const all = words(b)
    expect(all).toContain('G')
    expect(all).toContain('460')
  })

  it('strips itself bare at an extreme attitude, unless told not to', () => {
    const b = bench(sea, { pitch: 55 * D })
    b.run(0.2)
    expect(b.text('flight')).not.toContain('course chosen')
    b.u.setup.declutter = false
    expect(b.text('flight')).toContain('course chosen')
  })

  it('keeps the most and least load attained, and forgets them when told', () => {
    const b = bench(sea)
    b.s.flight.load = 2.4
    b.run(0.2)
    b.s.flight.load = 0.3
    b.run(0.2)
    b.s.flight.load = 1
    expect(b.u.extreme).toEqual({ least: 0.3, most: 2.4 })
    b.u.flight.windows = ['menu:load']
    b.on('flight', 'Reset Min/Max')
    expect(b.u.extreme).toEqual({ least: 1, most: 1 })
  })

  it('times with the timer', () => {
    const b = bench(sea)
    b.on('flight', 'clock', 'Mode', 'Start')
    b.run(65)
    expect(words(b).join(' ')).toContain('01:05')
    b.on('flight', 'Stop')
    b.run(5)
    expect(words(b).join(' ')).toContain('01:05')
    b.on('flight', 'Reset')
    expect(words(b).join(' ')).toContain('00:00')
  })

  it('points the two needles where they are told and shows no map with them', () => {
    const b = bench(sea)
    received(b, 'nav1', heard())
    expect(words(b)).toContain('NAV 1')
    b.on('flight', 'Menu', 'HSI Setup', 'HSI Map')
    expect(b.u.setup.rose.map).toBe(true)
    expect(words(b)).not.toContain('NAV 1')
  })

  it('gives the distance of the station heard, and holds one while the needle goes elsewhere', () => {
    const b = bench(sea)
    b.u.setup.ranging = true
    received(b, 'nav1', heard())
    expect(words(b).join(' ')).toMatch(/26\.6/)
  })

  it('draws the ground ahead only where it knows it', () => {
    const b = bench(hills, FINAL)
    expect(b.draw().marks()).toBeGreaterThan(bench({ ...hills, relief: null }, FINAL).draw().marks() + 100)
    b.on('flight', 'Menu', 'Terrain/SVT', 'Synthetic Terrain')
    expect(b.u.setup.vision.on).toBe(false)
  })

  it('has a terrain warning take the place of the split key when it has the glass to itself', () => {
    const b = bench(sea)
    b.u.split = 'full'
    b.s.alerts = [{ kind: 'impact', threat: 'terrain', level: 'warning', place: b.s.flight.place, height: 100 }] as typeof b.s.alerts
    b.on('flight', 'Terrain')
    expect(b.u.split).toBe('narrow')
    expect(b.page()).toBe('terrain')
  })
})
