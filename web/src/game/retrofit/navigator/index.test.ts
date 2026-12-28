// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, test } from 'vitest'
import { EMERGENCY } from '../channel'
import { messages, tell } from '../suite'
import { brightness, fresh, knob, power, push } from './index'
import { bench, country, HOME, NOWHERE, planned } from './samples'
import { top } from './state'

const STILL = { grounded: true, speed: 0, true: 0, airspeed: 0, place: HOME, height: 0 }

describe('radios and transponder', () => {
  test('a frequency typed goes to standby, and across with XFER', async () => {
    const t = bench(await country()), com = () => t.s.radio.tuned.com1
    t.tap('standby')
    t.type('1181')
    t.tap('Enter')
    expect(com()).toEqual({ active: 122800000, standby: 118100000 })
    expect(top(t.u).name).toBe('home')
    t.tap('active')
    expect(com()).toEqual({ active: 118100000, standby: 122800000 })
    t.open('com')
    t.type('12750')
    t.tap('XFER')
    expect(com()).toEqual({ active: 127500000, standby: 118100000 })
  })
  test('a figure no channel has is not taken, and Enter then asks', async () => {
    const t = bench(await country())
    t.open('com')
    t.type('121')
    t.type('3')
    t.type('9') // no channel at 25 kHz spacing
    const before = t.s.radio.tuned.com1.standby
    t.tap('Enter')
    expect(t.see()).toContain('Confirm')
    expect(t.s.radio.tuned.com1.standby).toBe(before) // until it is agreed to
    t.tap('OK')
    expect(t.s.radio.tuned.com1.standby).toBe(121300000)
  })
  test('the field\'s frequencies are behind Find, and one touched is offered for active or standby', async () => {
    const t = bench(await country())
    t.open('com')
    t.tap('Find')
    t.tap('Multiple FREQ')
    const all = t.see()
    expect(all).toContain('118.10')
    expect(all).toContain('127.50')
    expect(all).not.toContain('110.30')
  })
  test('the knob turns the radio it has, and swaps it held down', async () => {
    const t = bench(await country()), of = () => t.s.radio.tuned
    push(t.u, t.s, t.w, 'knob', true)
    push(t.u, t.s, t.w, 'knob', false)
    expect(t.u.knob.mode).toBe('com')
    knob(t.u, t.s, t.w, 'outer', 1)
    knob(t.u, t.s, t.w, 'inner', 1)
    expect(of().com1.standby).toBe(122525000)
    t.hold('knob', 1.2)
    expect(of().com1).toEqual({ active: 122525000, standby: 122800000 })
    t.push('knob')
    knob(t.u, t.s, t.w, 'inner', 1)
    expect(of().nav1.standby).toBe(108050000)
    t.step(155)
    expect(t.u.knob.mode).toBe('page') // 30 s untouched
  })
  test('the volume knob: louder, squelch at a push, the emergency channel held', async () => {
    const t = bench(await country()), was = t.s.radio.volume.com1
    knob(t.u, t.s, t.w, 'volume', -5)
    expect(t.s.radio.volume.com1).toBeCloseTo(was - 0.1)
    const open = t.s.radio.squelch.com1
    t.push('volume')
    expect(t.s.radio.squelch.com1).toBe(!open)
    t.hold('volume', 2.4)
    expect(t.s.radio.tuned.com1.active).toBe(EMERGENCY)
    expect(t.s.radio.squelch.com1).toBe(!open)
  })
  test('a code is typed and entered, VFR gives its own', async () => {
    const t = bench(await country())
    t.tap('transponder')
    t.type('1234')
    expect(t.s.transponder.code).not.toBe('1234')
    t.tap('Enter')
    expect(t.s.transponder.code).toBe('1234')
    t.open('squawk')
    t.tap('VFR')
    t.tap('Enter')
    expect(t.s.transponder.code).toBe('1200')
    t.open('squawk')
    t.tap('IDENT')
    expect(t.s.transponder.identified).toBe(t.s.time)
    t.open('squawk')
    t.tap('Standby')
    expect(t.s.transponder.mode).toBe('standby')
  })
})

describe('the keys and the supply', () => {
  test('Home goes home, and held gives Default NAV', async () => {
    const t = bench(await country())
    t.open('map')
    t.push('home')
    expect(top(t.u).name).toBe('home')
    t.hold('home', 1.2)
    expect(top(t.u).name).toBe('needles')
    t.push('direct')
    expect(top(t.u).name).toBe('direct')
  })
  test('the outer ring goes round the pages of its slots', async () => {
    const t = bench(await country())
    t.open('map')
    knob(t.u, t.s, t.w, 'outer', 1)
    expect(top(t.u).name).toBe('plan')
    knob(t.u, t.s, t.w, 'outer', 1)
    expect(top(t.u).name).toBe('terrain')
    knob(t.u, t.s, t.w, 'outer', -1)
    expect(top(t.u).name).toBe('plan')
  })
  test('fresh is on and past its first pages', async () => {
    const t = bench(await country()), u = fresh(t.s, t.w)
    expect([u.on, u.stage, top(u).name]).toEqual([true, 'on', 'home'])
    expect(brightness(u)).toBe(1)
  })
  test('off is dark and holds nothing; on starts from the splash page, its setup kept and the plan left', async () => {
    const t = planned(bench(await country())), legs = t.s.navigator.legs.length
    t.open('units')
    t.u.settings.units.pressure = 'inches'
    tell(t.s, 'navigator', 'demo', true, 'A')
    push(t.u, t.s, t.w, 'home', true)
    power(t.u, t.s, false)
    expect(brightness(t.u)).toBe(0)
    expect(t.u.held).toEqual({})
    expect(t.draw().words).toEqual([])
    expect(messages(t.s, 'navigator')).toEqual([])
    knob(t.u, t.s, t.w, 'volume', 5)
    t.step(5)
    power(t.u, t.s, true)
    power(t.u, t.s, true) // nothing where it stands so already
    expect(t.u.stage).toBe('splash')
    t.step(60)
    expect(t.u.stage).toBe('databases')
    expect(t.see()).toContain('Expires 2025-12-25')
    t.tap('Continue')
    expect(t.see()).toContain('Selected OBS')
    t.tap('Continue')
    expect(t.u.stage).toBe('on')
    expect(t.u.settings.units.pressure).toBe('inches')
    expect(t.s.navigator.legs.length).toBe(legs)
  })
  test('the backlight as the pilot sets it', async () => {
    const t = bench(await country())
    t.open('light')
    t.tap('light less')
    t.tap('light less')
    expect(brightness(t.u)).toBeCloseTo(0.9)
  })
  test('demo mode flies by itself and touches nothing of the aircraft\'s', async () => {
    const t = bench(await country(), STILL)
    power(t.u, t.s, false)
    push(t.u, t.s, t.w, 'direct', true)
    power(t.u, t.s, true)
    push(t.u, t.s, t.w, 'direct', false)
    expect(t.see()).toContain('Continue')
    expect(t.draw().words.join(' ')).toContain('Demo mode is active.')
    for (let i = 0; i < 4 && t.u.stage !== 'on'; i++) t.tap('Continue')
    const own = structuredClone(t.s.radio.tuned), place = { ...t.desk().s.flight.place }
    t.tap('standby')
    t.type('1181')
    t.tap('Enter')
    expect(t.desk().s.radio.tuned.com1.standby).toBe(118100000)
    expect(t.s.radio.tuned).toEqual(own)
    t.tap('Demo')
    t.tap('Airspeed')
    t.type('100')
    t.tap('Enter')
    t.step(100)
    expect(t.desk().s.flight.place.latitude === place.latitude && t.desk().s.flight.place.longitude === place.longitude).toBe(false)
    expect(t.s.flight.place).toEqual(HOME)
    expect(t.draw().words).toContain('DEMO')
    t.u.demo!.fix = 'none'
    t.step(10)
    t.open('map')
    expect(t.draw().words).toEqual(expect.arrayContaining(['No GPS Position', 'DR']))
    power(t.u, t.s, false)
    power(t.u, t.s, true)
    expect(t.u.demo).toBeNull()
  })
})

describe('messages', () => {
  test('a scheduled one is told once its time has run, and goes when it has been read', async () => {
    const t = bench(await country())
    t.open('notices')
    t.tap('Create Scheduled Message')
    t.tap('Message')
    t.type('CHECK')
    t.tap('Enter')
    t.tap('Timer')
    t.type('10')
    t.tap('Enter')
    t.tap('Create')
    t.step(10)
    expect(t.see()).not.toContain('MSG')
    t.step(50)
    expect(messages(t.s, 'navigator').map((m) => m.words)).toEqual(['CHECK'])
    t.tap('MSG')
    expect(t.draw().words).toContain('CHECK')
    t.step(3)
    t.tap('MSG')
    t.step(3)
    expect(messages(t.s, 'navigator')).toEqual([])
    expect(t.see()).not.toContain('MSG')
  })
  test('one with a cause stays while the cause does', async () => {
    const t = bench(await country())
    t.u.settings.units.angle = 'true'
    t.step(6)
    expect(messages(t.s, 'navigator').map((m) => m.title)).toEqual(['NAV ANGLE'])
    t.tap('MSG')
    t.step(6)
    t.tap('Back')
    t.step(6)
    expect(messages(t.s, 'navigator')).toHaveLength(1)
    t.u.settings.units.angle = 'magnetic'
    t.step(6)
    expect(messages(t.s, 'navigator')).toEqual([])
  })
  test('without databases it says so', () => {
    const t = bench(NOWHERE)
    expect(messages(t.s, 'navigator').map((m) => m.title)).toEqual(['DATABASE', 'DATABASE'])
  })
  test('a timer counts down and rings', async () => {
    const t = bench(await country())
    t.open('timers')
    t.tap('Direction')
    t.tap('Timer Preset')
    t.type('10')
    t.tap('Enter')
    t.tap('Start')
    t.step(20)
    expect(t.see()).toMatch(/00:00:0[56]/)
    t.step(40)
    expect(t.s.sounds).toContainEqual({ ring: 'timer' })
    expect(messages(t.s, 'navigator').map((m) => m.words)).toEqual(['Timer has expired.'])
  })
})
