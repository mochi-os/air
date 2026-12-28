// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { beforeEach, describe, expect, it } from 'vitest'
import type { Airport } from '../../garmin/database'
import { activate, adopt } from '../../garmin/guidance'
import { arrive, fresh as empty, load } from '../../garmin/plan'
import { type Kit, kit } from '../chart'
import type { Flight } from '../flight'
import { D, FOOT, INCH, MILE } from '../paint'
import { begin, messages, reading, step as advance, type Suite, type World } from '../suite'
import { flight, lit, make, paper, place, poke, profile, see, tap, world } from '../testing'
import { closest, datum } from './dials'
import * as standby from './index'
import { ALIGN, type At, COUNT, LASTS, open, type Page, PAGES, sheet, START } from './state'

let w: World, s: Suite, u: standby.Unit, k: Kit, f: Flight
const at = (): At => ({ u, s, w, k })
const run = (seconds: number, size = 0.1): void => { for (let t = 0; t < seconds - 1e-9; t += size) { advance(s, f, w, size); standby.step(u, s, w, size) } }
const seen = (): string => { const p = paper(); standby.draw(p.c, u, s, w, k); expect(p.depth()).toBe(0); expect(p.marks()).toBeGreaterThan(0); return p.words.map((x) => x.text).join(' ') }
const front = () => ({ touching: u.touching, layout: () => standby.face(at()), now: () => s.time })
const says = (): string => see(standby.face(at()))
const touch = (words: string, nth = 0): void => { tap(front(), words, nth); run(0.1) }
const push = (seconds = 0): void => { standby.push(u, s, w, 'knob', true); if (seconds) run(seconds); standby.push(u, s, w, 'knob', false); run(0.1) }
const knob = (which: 'outer' | 'inner', clicks: number): void => standby.knob(u, s, w, which, clicks)
const page = (name: Page): void => { u.page = name; u.sheets = []; run(0.1) }
const menu = (name: string): void => { u.sheets = []; open(u, name); run(0.1) }
const titles = (): string[] => messages(s, 'standby').map((m) => m.title)
const spoken = (words: string): number => s.sounds.filter((x) => 'say' in x && x.say === words).length
// start is a fresh cockpit, in the air unless the flight says otherwise.
function start(o: Partial<Flight> = {}): void {
  f = flight({ place: place(28.12, -177.3, 1200), pressure: 1200 * FOOT, ...o })
  s = begin(profile, f, 'M-OCHI', w)
  advance(s, f, w, 0.1)
  u = standby.fresh(s, w)
  run(0.2)
}
const midway = (): Airport => { const d = w.database!; return d.waypoint(d.named('PMDY')[0]) as Airport }
// routed flies the first approach at Midway.
function routed(): void {
  const a = midway(), way = a.procedures[0]
  adopt(s.navigator, load(arrive(empty(''), a), a, way, way.transitions[0], way.runway))
  activate(s.navigator, s.navigator.legs[2].key)
  run(0.2)
}

beforeEach(async () => {
  w = await world()
  k = kit(make)
  start()
})

describe('its glass and its power', () => {
  it('is on and past its first page when a flight begins', () => {
    expect([standby.WIDE, standby.HIGH]).toEqual([700, 700])
    expect(standby.brightness(u)).toBe(1)
    expect(seen()).not.toContain('AHRS ALIGN')
    expect(says()).toContain('1013')
  })
  it('runs on its battery in the air until that is spent, and then goes dark', () => {
    standby.power(u, s, false)
    run(0.2)
    expect(seen()).toContain('External power lost.')
    expect(titles()).toEqual(expect.arrayContaining(['System is in Battery Mode', 'USB and WiFi Unavailable', 'External power lost.']))
    touch('OK')
    expect(says()).not.toContain('External power lost.')
    run(LASTS / 2, 1)
    expect(standby.brightness(u)).toBe(1)
    menu('Battery')
    expect(says()).toMatch(/(49|50)\.\d%.*Not Charging/)
    run(LASTS / 2 + 5, 1)
    expect(standby.brightness(u)).toBe(0)
    expect(standby.face(at()).widgets).toHaveLength(0)
    expect(messages(s, 'standby')).toHaveLength(0)
  })
  it('counts down on the ground, and goes dark or stays as the pilot says', () => {
    start({ grounded: true, height: 0, speed: 0, airspeed: 0, true: 0 })
    standby.power(u, s, false)
    run(1)
    expect(seen()).toMatch(/Shutting down in (29|30)/)
    run(COUNT)
    expect(standby.brightness(u)).toBe(0)
    standby.power(u, s, true)
    run(1)
    expect(standby.brightness(u)).toBe(1)
    standby.power(u, s, false)
    run(START)
    touch('Stay On')
    run(COUNT * 2)
    expect(standby.brightness(u)).toBe(1)
    menu('System')
    touch('Power Off')
    expect(standby.brightness(u)).toBe(0)
    standby.power(u, s, true)
    standby.power(u, s, false)
    run(START + 1)
    touch('Pwr Off')
    expect(standby.brightness(u)).toBe(0)
  })
  it('starts again on the battery only when the knob is held, and with the aircraft feeding it at a push', () => {
    menu('System')
    touch('Power Off')
    push()
    expect(standby.brightness(u)).toBe(1)
    menu('System')
    run(START)
    menu('System')
    touch('Power Off')
    standby.power(u, s, false)
    push(1)
    expect(standby.brightness(u)).toBe(0)
    push(6)
    expect(standby.brightness(u)).toBe(1)
    expect(seen()).toContain('GARMIN')
  })
  it('finds its attitude only while it is held level', () => {
    standby.power(u, s, false)
    u.powered = false
    standby.power(u, s, true)
    f.roll = 20 * D
    run(START + ALIGN + 5)
    expect(seen()).toContain('KEEP WINGS LEVEL')
    f.roll = 0
    run(ALIGN + 1)
    expect(seen()).not.toContain('AHRS ALIGN')
  })
  it('is dimmed by its slider and by its knob, and set back to look after itself', () => {
    menu('Backlight')
    touch('less')
    expect(standby.brightness(u)).toBeCloseTo(0.95)
    knob('inner', -5)
    expect(standby.brightness(u)).toBeCloseTo(0.7)
    touch('Auto')
    expect(standby.brightness(u)).toBe(1)
  })
})

describe('the attitude page', () => {
  it('has an altimeter setting of its own', () => {
    const others = { ...s.baro }, before = u.altitude
    knob('inner', 10)
    run(0.1)
    expect(s.baro).toEqual(others)
    expect(u.baro.pressure).toBeCloseTo(102300, -1)
    expect(u.altitude).toBeGreaterThan(before + 75)
    push()
    expect(says()).toContain('STD')
    expect(u.altitude).toBeCloseTo(f.pressure, 0)
    push()
    expect(says()).toContain('1023')
  })
  it('shares its setting with the others where the pilot has asked for that', () => {
    menu('Standby SYNC')
    touch('BARO')
    page('ADI')
    knob('inner', 5)
    expect(s.baro.pressure).toBeCloseTo(u.baro.pressure)
    s.baro = { pressure: 100000, standard: false }
    run(0.1)
    expect(u.baro.pressure).toBe(100000)
  })
  it('turns in hundredths of an inch where that is the unit', () => {
    menu('BARO Pressure')
    touch('inHg')
    page('ADI')
    push()
    push()
    knob('inner', 3)
    expect(u.baro.pressure / INCH).toBeCloseTo(29.95, 2)
    expect(says()).toContain('29.95')
  })
  it('shows the heading and the altitude chosen only where the installer has it so', () => {
    expect(says()).not.toContain('altitude')
    expect(says()).not.toContain('heading')
    u.fitted.heading = u.fitted.altitude = true
    s.bugs.heading = 100 * D
    touch('heading')
    knob('inner', 4)
    expect(s.bugs.heading / D).toBeCloseTo(104)
    push()
    expect(s.bugs.heading / D).toBeCloseTo(241) // the nose, with the variation nine degrees east
    touch('altitude')
    knob('inner', 2)
    expect(s.bugs.altitude! / FOOT).toBeCloseTo(1400, 0)
    push()
    expect(s.bugs.altitude! / FOOT).toBeCloseTo(1200, 0)
    expect(seen()).toContain('241')
  })
  it('clears all but what matters when the aircraft is far over', () => {
    f.roll = 75 * D
    run(0.1)
    expect(standby.face(at()).widgets).toHaveLength(0)
    seen()
    f.roll = 0
    f.pitch = -40 * D
    run(0.1)
    expect(standby.face(at()).widgets).toHaveLength(0)
    seen()
  })
  it('says what has failed, and reads the height from the satellites without its air data', () => {
    u.failed.air = true
    run(0.1)
    expect(seen()).toMatch(/AIRSPD FAIL.*GSL/)
    expect(titles()).toContain('ADC 1 MISSING')
    u.failed.position = true
    run(0.1)
    expect(seen()).toContain('ALT FAIL')
    u.failed.attitude = true
    run(0.1)
    expect(seen()).toContain('ATTITUDE FAIL')
    expect(titles()).toEqual(expect.arrayContaining(['AHRS 1 MISSING', 'GPS 1 inoperative']))
  })
  it('adds what its options ask for', () => {
    menu('ADI Options')
    touch('Meters Overlay')
    touch('ADI ACFT Symbol')
    touch('Chevron')
    menu('Misc. Field:ADI')
    touch('OAT key')
    page('ADI')
    expect([u.overlay, u.symbol, u.field.ADI]).toEqual([true, 'Chevron', 'OAT'])
    expect(seen()).toMatch(new RegExp(`${Math.round(u.altitude)} M .*OAT 13`))
    expect(u.altitude).toBeCloseTo(365.4, 0)
    menu('Terrain SVT')
    touch('Synthetic Terrain')
    page('ADI')
    seen()
    expect(u.vision.on).toBe(true)
    menu('Airspeeds')
    touch('All Off')
    expect(u.speeds.off).toEqual(['Y'])
    touch('Restore Defaults')
    expect(u.speeds.off).toEqual([])
  })
  it('sets the minimum that the whole cockpit is told of', () => {
    menu('Minimums')
    touch('Alt Min Value')
    for (const l of '450') touch(l)
    touch('Enter')
    touch('Altitude Minimum Bug')
    expect(s.minimum).toMatchObject({ kind: 'altitude', stage: 'armed' }) // it is well above
    expect(s.minimum.altitude / FOOT).toBeCloseTo(450)
    touch('Alt Min Source')
    expect(s.minimum.kind).toBe('height')
    page('ADI')
    expect(seen()).toContain('RA MIN')
  })
})

describe('its pages and its menus', () => {
  it('turns through every page with the large knob and stops at either end', () => {
    const passed: Page[] = [u.page]
    for (let n = 0; n < PAGES.length + 2; n++) { knob('outer', 1); run(1); if (u.page !== passed[passed.length - 1]) passed.push(u.page) }
    expect(passed).toEqual(PAGES)
    knob('outer', -1)
    expect(u.page).toBe('FIS-B WX')
    expect(seen()).toContain('Knob: Range')
    run(4)
    expect(seen()).not.toContain('Knob: Range')
  })
  it('goes straight to the attitude when the large knob is spun back', () => {
    page('XPDR')
    for (let n = 0; n < 4; n++) knob('outer', -1)
    expect(u.page).toBe('ADI')
  })
  it('opens and shuts its menu with the knob held, and works it with the two rings', () => {
    push(1)
    expect(sheet(u)?.name).toBe('Menu')
    expect(says()).toContain('ADI Options')
    knob('outer', 1)
    push()
    expect(sheet(u)?.name).toBe('ADI Options')
    knob('outer', 20)
    push()
    expect(sheet(u)?.name).toBe('Sensors')
    touch('Back')
    touch('Back')
    expect(sheet(u)?.name).toBe('Menu')
    push(1)
    expect(u.sheets).toHaveLength(0)
  })
  it('opens its menu to a finger drawn up from its foot, and shuts it to one held on Back', () => {
    const ratio = 700 / 480, put = (y: number, phase: 'down' | 'move' | 'up') => standby.touch(u, s, w, k, 240 * ratio, y * ratio, phase, 0)
    put(420, 'down')
    put(380, 'move')
    put(320, 'move')
    put(320, 'up')
    expect(sheet(u)?.name).toBe('Menu')
    touch('System')
    standby.touch(u, s, w, k, 57 * ratio, 240 * ratio, 'down', 0)
    run(0.8)
    standby.touch(u, s, w, k, 57 * ratio, 240 * ratio, 'up', 0)
    expect(u.sheets).toHaveLength(0)
  })
  it('clicks when a key is touched, as loud as the pilot has it', () => {
    const ratio = 700 / 480, clicks = () => s.sounds.filter((x) => 'ring' in x && x.ring === 'click').length, press = (phase: 'down' | 'up') => standby.touch(u, s, w, k, 237 * ratio, 100 * ratio, phase, 0)
    menu('Units')
    press('down')
    press('up')
    expect(clicks()).toBe(1)
    expect(sheet(u)?.name).toBe('BARO Pressure')
    u.click = 0
    menu('Units')
    press('down')
    press('up')
    expect(clicks()).toBe(1)
  })
  it('takes a number by the knob, or by its keys with a wrong one refused', () => {
    menu('Setup')
    touch('Airport Criteria')
    touch('Runway Length (ft)')
    for (const l of '99999') touch(l)
    touch('Enter')
    expect(sheet(u)?.name).toBe('Runway Length') // longer than any
    touch('BKSP')
    touch('Enter')
    expect(u.criteria.length / FOOT).toBeCloseTo(9999)
    touch('Runway Length (ft)')
    knob('inner', 1)
    push()
    expect(u.criteria.length / FOOT).toBeCloseTo(999) // its first figure gone round to nought
  })
  it('shuts a menu left alone where the pilot has set a time for that', () => {
    menu('Menu Timeout')
    touch('30 sec')
    menu('Units')
    run(31)
    expect(u.sheets).toHaveLength(0)
  })
  it('tells what is wrong in its messages', () => {
    s.receiving = false
    run(62)
    expect(titles()).toEqual(['Traffic system in standby'])
    menu('Menu')
    touch('Messages')
    expect(messages(s, 'standby')[0].read).toBe(true)
    touch('Traffic system in standby')
    expect(says()).toContain('more than 60 seconds')
    s.receiving = true
    standby.push(u, s, w, 'knob', true)
    run(32)
    expect(titles()).toEqual(['Key stuck: Key knob is stuck'])
    standby.push(u, s, w, 'knob', false)
    run(0.1)
    expect(titles()).toEqual([])
  })
})

describe('the needle and the compass', () => {
  it('has a source of its own, which the others follow only where that is asked', () => {
    page('HSI')
    expect(u.source).toBe('gps')
    touch('CDI')
    expect([u.source, s.source]).toEqual(['nav1', 'gps'])
    touch('CDI')
    expect(u.source).toBe('nav2')
    menu('Standby SYNC')
    touch('CDI Source')
    expect(u.source).toBe('gps')
    page('CDI')
    touch('CDI')
    expect(s.source).toBe('nav1')
  })
  it('turns the course of a receiver, and that of the navigator only while it holds one', () => {
    page('HSI')
    routed()
    expect(lit(standby.face(at())).map((x) => x.widget.name)).not.toContain('CRS')
    touch('CDI')
    touch('CRS')
    const before = s.course.nav1
    knob('inner', 7)
    expect(Math.round((s.course.nav1 - before) / D)).toBe(7)
    s.heard.nav1 = { kind: 'VOR', identifier: 'UBG', place: f.place, course: null, radial: 99 * D, distance: 10 * MILE, ranging: true, variation: 9 * D, slope: null }
    standby.push(u, s, w, 'knob', true)
    standby.push(u, s, w, 'knob', false)
    expect(s.course.nav1 / D).toBeCloseTo(270)
  })
  it('turns the heading bug and points at each source it is asked to', () => {
    page('HSI')
    s.bugs.heading = 90 * D
    knob('inner', -5)
    expect(s.bugs.heading / D).toBeCloseTo(85)
    menu('HSI Options')
    touch('Bearing 1')
    touch('Bearing 2')
    page('HSI')
    expect(seen()).toMatch(/NAV1.*NO DATA.*NAV2/)
    u.failed.heading = true
    run(0.1)
    expect(seen()).not.toContain('NAV1')
    expect(seen()).toContain('TRK')
  })
  it('asks whether the localiser of the approach should be followed, once', () => {
    page('HSI')
    routed()
    Object.assign(s.navigator.plan.approach!, { guidance: 'ils' })
    s.radio.tuned.nav1.active = 110300000
    const hear = () => { s.heard.nav1 = { kind: 'LOC', identifier: 'IMDY', place: f.place, course: 60 * D, radial: 240 * D, distance: 8 * MILE, ranging: false, variation: 9 * D, slope: null } }
    hear()
    expect(seen()).toContain('Select LOC1 for IMDY approach?')
    tap(front(), 'No')
    hear()
    expect(seen()).not.toContain('approach?')
    expect(u.source).toBe('gps')
    u.localiser = ''
    tap(front(), 'Yes')
    expect(u.source).toBe('nav1')
    hear()
    expect(seen()).toContain('LOC1')
  })
  it('says so without a position', () => {
    for (const name of ['HSI', 'HSI Map', 'Map'] as const) { page(name); u.failed.position = true; run(0.1); expect(seen()).toContain('No GPS POS') }
  })
})

describe('its maps', () => {
  it('zooms with the small knob, clockwise closer', () => {
    page('Map')
    const before = u.charts.Map.range
    knob('inner', 1)
    expect(u.charts.Map.range).toBeLessThan(before)
    knob('inner', -3)
    expect(u.charts.Map.range).toBeGreaterThan(before)
    for (const name of ['HSI Map', 'SXM WX', 'FIS-B WX'] as const) { page(name); u.focus[name] = 'range'; const was = u.charts[name].range; knob('inner', 1); expect(u.charts[name].range).toBeLessThan(was) }
    page('Terrain')
    knob('inner', -1)
    expect(u.terrain.chart.range).toBe(10 * MILE)
    page('Lightning')
    knob('inner', 9)
    expect(u.storm.range).toBe(25 * MILE)
    page('Traffic')
    knob('inner', -1)
    expect(u.traffic.range).toBe(12 * MILE)
  })
  it('tells what lies under a finger, and all it knows of it', () => {
    page('Map')
    start({ place: place(28.2015, -177.3813, 1200) })
    page('Map')
    seen()
    const ratio = 700 / 480
    for (const phase of ['down', 'up'] as const) standby.touch(u, s, w, k, 240 * ratio, 240 * ratio, phase, 0)
    run(0.1)
    expect(seen()).toContain('ELEV:')
    for (let n = 0; n < 12 && !says().includes('PMDY'); n++) touch('Next')
    touch('Info')
    expect(says()).toContain('Info - PMDY')
    touch('Runways')
    expect(says()).toMatch(/06-24/)
    touch('Back')
    touch('Frequencies')
    touch('Back')
    touch('General Info')
    expect(says()).toContain('PMDY')
    page('Map')
    touch('Back')
    expect(says()).not.toContain('Back')
  })
  it('shows the weather pages empty, as no receiver answers', () => {
    page('SXM WX')
    touch('Time Stamps')
    expect(says()).toContain('No Data')
    menu('Layers:SXM WX')
    touch('Winds Aloft')
    page('SXM WX')
    touch('WX ALT')
    knob('inner', 2)
    expect(u.level / FOOT).toBeCloseTo(15000)
    expect(says()).toContain('15000')
    menu('Datalink Status')
    expect(seen()).toContain('Subscription Level')
  })
  it('keeps out the airspaces and the airways the pilot does not want', () => {
    menu('Aviation Options')
    touch('Airways')
    touch('Low')
    expect(u.airways.Map).toMatchObject({ low: true, high: false })
    expect(u.charts.Map.shown.airways).toBe(true)
    touch('Low Airways')
    expect(u.charts.Map.shown.airways).toBe(false)
    touch('Airspace Options')
    touch('Show Airspaces')
    touch('Off')
    expect(u.skies.show).toBe('Off')
    touch('Smart Airspaces')
    touch('Restore Defaults')
    expect(u.skies).toMatchObject({ show: 'All', smart: false })
    page('Map')
    seen()
  })
  it('puts a map back as it was delivered', () => {
    menu('Chart:Map')
    touch('Orientation')
    touch('Track Up')
    touch('Range Ring')
    touch('Map Detail')
    touch('less')
    expect(u.charts.Map).toMatchObject({ up: 'track', ring: true, detail: 1 })
    touch('Back')
    touch('Restore Defaults')
    expect(u.charts.Map).toMatchObject({ up: 'north', ring: false, detail: 0 })
  })
})

describe('the ground and the traffic', () => {
  it('brings up the ground ahead over any page, and can be told to be quiet', async () => {
    w = await world(() => 300)
    k = kit(make)
    start({ place: place(28.12, -177.3, 1100), pressure: 1100 * FOOT, height: 35, climb: -5 })
    run(3)
    expect(s.alerts.length).toBeGreaterThan(0)
    expect(says()).toContain('Go to')
    seen()
    touch('Close')
    expect(standby.face(at()).over ?? null).toBeNull()
    u.shut = ''
    touch('Go to Terrain')
    expect(u.page).toBe('Terrain')
    expect(seen()).toContain('HTER-FLTA')
    page('ADI')
    u.shut = ''
    touch('Inhibit')
    expect(s.terrain.inhibited).toBe(true)
    run(1)
    page('Terrain')
    expect(seen()).toContain('TER INHB')
  })
  it('tests its terrain only when slow', () => {
    menu('Terrain Options')
    expect(lit(standby.face(at())).map((x) => x.widget.name)).not.toContain('Terrain Test')
    start({ grounded: true, height: 0, speed: 0, airspeed: 0, true: 0 })
    menu('Terrain Options')
    touch('Terrain Test')
    expect(u.page).toBe('Terrain')
    expect(seen()).toContain('TER TEST')
  })
  it('warns of traffic in a window, shows it on its page, and leaves out what the filter does', () => {
    f.others = [
      { identifier: 'N1', place: place(28.12, -177.32, 1250), altitude: true, track: 90 * D, speed: 60, climb: 0, category: 'Light' },
      { identifier: 'N2', place: place(28.2, -177.3, 6200), altitude: true, track: 90 * D, speed: 60, climb: 0, category: 'Light' },
    ]
    run(8)
    expect(s.contacts.some((n) => n.level === 'advisory')).toBe(true)
    touch('Go to Traffic')
    expect(u.page).toBe('Traffic')
    expect(seen()).toContain('TRAFFIC')
    expect(seen()).not.toContain('+50')
    menu('Altitude Filter')
    touch('Above')
    page('Traffic')
    expect(seen()).toContain('+50')
    menu('Traffic Options')
    touch('Traffic Status')
    page('Traffic')
    expect(s.receiving).toBe(false)
    expect(seen()).toContain('STANDBY')
  })
  it('puts up a pattern as its traffic test', () => {
    start({ grounded: true, height: 0, speed: 0, airspeed: 0, true: 0 })
    menu('Traffic Options')
    touch('Traffic Test')
    expect(u.page).toBe('Traffic')
    expect(seen()).toMatch(/TRAFFIC.*TEST/)
    run(11)
    expect(seen()).not.toContain('TEST')
  })
})

describe('the radar altimeter', () => {
  it('calls the decision height once, and again only from twenty feet over it', () => {
    page('Rad Alt')
    knob('inner', 2)
    expect(u.decision.height / FOOT).toBeCloseTo(210)
    const down = (from: number, to: number) => { for (let h = from; h >= to; h -= 5) { f.height = h * FOOT; run(0.1) } }
    down(300, 190)
    expect(spoken('Decision height')).toBe(1)
    expect(seen()).toContain('DH')
    f.height = 220 * FOOT
    run(0.2)
    down(220, 190)
    expect(spoken('Decision height')).toBe(1)
    f.height = 240 * FOOT
    run(0.2)
    down(240, 190)
    expect(spoken('Decision height')).toBe(2)
    menu('Rad Alt Options')
    touch('RA Mute')
    f.height = 240 * FOOT
    run(0.2)
    down(240, 190)
    expect(spoken('Decision height')).toBe(2)
  })
  it('is given its height by its keys, and tested on the ground', () => {
    page('Rad Alt')
    touch('DH')
    for (const l of '350') touch(l)
    touch('Enter')
    expect(u.decision.height / FOOT).toBeCloseTo(350)
    menu('Rad Alt Options')
    expect(lit(standby.face(at())).map((x) => x.widget.name)).not.toContain('Test')
    start({ grounded: true, height: 0, speed: 0, airspeed: 0, true: 0 })
    page('Rad Alt')
    menu('Rad Alt Options')
    touch('Test')
    run(2)
    expect(seen()).toMatch(/50.*RA TEST/)
  })
})

describe('the six fields and the transponder', () => {
  it('shows what the pilot has put in each, blank without a plan', () => {
    page('MFD Data')
    expect(says()).toContain('____')
    routed()
    expect(says()).toContain('Active WPT')
    expect(says()).toContain(`Active WPT | ${reading(s)!.leg.name}`)
    const far = (name: string): number => Number(datum(at(), name).text)
    expect(far('DIS')).toBeGreaterThan(1)
    expect(far('DIS to DEST')).toBeGreaterThanOrEqual(far('DIS')) // though it is abeam and past the end of the leg
    touch('box 1')
    touch('GSL')
    expect(u.boxes[0]).toBe('GSL')
    expect(says()).toContain('1200FT')
    knob('inner', 1)
    push()
    expect(sheet(u)?.name).toBe('Box:1')
    for (const name of ['ETA', 'ETE to DEST', 'XTK', 'TKE', 'OAT (Total)', 'DALT', 'MSA']) { menu('Box:2'); touch(name); page('MFD Data'); seen(); expect(u.boxes[2]).toBe(name) }
  })
  it('names the closest airport the pilot could use', () => {
    page('MFD Data')
    expect(closest(at())?.airport.identifier).toBe('PMDY')
    expect(seen()).toContain('PMDY')
    u.criteria.length = 9000 * FOOT
    expect(closest(at())).toBeNull()
    seen()
    u.criteria = { surface: 'Hard Only', length: 5000 * FOOT }
    expect(closest(at())?.airport.identifier).toBe('PMDY')
  })
  it('sets the code, takes back the one before, and names itself', () => {
    page('XPDR')
    touch('code')
    for (const l of '4321') touch(l)
    touch('ENT + ID')
    expect(s.transponder.code).toBe('4321')
    expect(seen()).toContain('IDNT')
    touch('Previous Code')
    expect(s.transponder.code).toBe('1200')
    s.transponder.code = '1234'
    touch('VFR')
    expect(s.transponder.code).toBe('1200')
    touch('XPDR Mode')
    touch('Standby')
    expect(s.transponder.mode).toBe('standby')
    expect(lit(standby.face(at())).map((x) => x.widget.name)).not.toContain('IDENT')
    touch('Flight ID')
    for (let n = 0; n < 7; n++) if (lit(standby.face(at())).some((x) => x.widget.name === 'BKSP')) touch('BKSP')
    for (const l of 'AIR1') touch(l)
    touch('Enter')
    expect(s.transponder.flight).toBe('AIR1')
  })
})

describe('its settings', () => {
  it('writes every measure in the unit asked for', () => {
    menu('Altitude')
    touch('Meters')
    menu('Distance')
    touch('Kilometers')
    menu('Temperature')
    touch('Fahrenheit (°F)')
    menu('Nav Angle')
    touch('True (°T)')
    menu('Misc. Field:ADI')
    touch('OAT key')
    for (const name of PAGES) { page(name); seen() }
    page('MFD Data')
    u.boxes[0] = 'GSL'
    expect(says()).toContain('366M')
    expect(says()).toMatch(/BRG/)
    page('ADI')
    expect(seen()).toContain('55')
  })
  it('keeps each pilot’s settings apart', () => {
    u.overlay = true
    menu('Crew Profile')
    touch('New')
    for (const l of 'BOB') touch(l)
    touch('Enter')
    touch('Create/Act')
    expect(u.profiles.active).toBe('BOB')
    u.overlay = false
    menu('Crew Profile')
    touch('Default')
    touch('Activate')
    expect([u.profiles.active, u.overlay]).toEqual(['Default', true])
    menu('Profile:BOB')
    touch('Delete')
    touch('OK')
    expect(Object.keys(u.profiles.kept)).toEqual(['Default'])
    for (let n = 0; n < 9; n++) { menu(`Create:P${n}`); touch('Create/Act') }
    expect(Object.keys(u.profiles.kept)).toHaveLength(7)
    menu('Crew Profile')
    expect(lit(standby.face(at())).map((x) => x.widget.name)).not.toContain('New')
  })
  it('tells the time as asked', () => {
    menu('Time Format')
    touch('24 Hour')
    menu('Time Options')
    touch('Time Offset')
    touch('5')
    touch('±')
    touch('Enter')
    expect(u.clock).toEqual({ kind: 'local', offset: -5 })
    menu('VFR GPS')
    expect(says()).toContain('Time')
    seen()
  })
  it('tells what it is and what databases it has, and which have run out', () => {
    menu('System')
    touch('Info')
    expect(says()).toContain('System ID')
    menu('Active DBs')
    expect(says()).toMatch(/Navigation.*Units are Synced/)
    expect(says()).toMatch(/SafeTaxi.*Not Available/)
    touch('Navigation')
    expect(seen()).toContain('In sync across:')
    expect(titles()).toEqual([])
    f.time = 4e9
    run(0.1)
    expect(titles()).toEqual(['Navigation database expired'])
    menu('Active DBs')
    expect(says()).toContain('Expired')
  })
  it('turns its wireless off on the battery', () => {
    menu('System')
    expect(lit(standby.face(at())).map((x) => x.widget.name)).toContain('Wireless')
    standby.power(u, s, false)
    u.lost = false
    expect(lit(standby.face(at())).map((x) => x.widget.name)).not.toContain('Wireless')
  })
})

// ---- every page, every key ----

interface Spot { page: Page; stack: string[] }
const names = (): string => u.sheets.map((x) => x.name).join(' > ')
// visit presses each key that a finger can work on one page or menu, each from a fresh unit, and tells what menus that opened.
function visit(spot: Spot, ready: () => void): string[][] {
  const out: string[][] = [], begin = () => { start({ ...f, others: [] }); ready(); u.page = spot.page; for (const name of spot.stack) { open(u, name); run(0.1) } }
  begin()
  seen()
  const count = lit(standby.face(at())).length
  for (let n = 0; n < count; n++) {
    begin()
    seen()
    const { widget, list } = lit(standby.face(at()))[n]
    try { poke(front(), widget, list) } catch (e) { throw new Error(`${spot.page} > ${names()}: ${String(e)}`) }
    run(0.1)
    seen()
    if (u.sheets.length > spot.stack.length) out.push(u.sheets.map((x) => x.name))
  }
  return out
}
function walk(ready: () => void, pages: readonly Page[]): Set<string> {
  const met = new Set<string>()
  for (const name of pages) {
    const left: Spot[] = [{ page: name, stack: [] }, { page: name, stack: ['Menu'] }]
    while (left.length) {
      const spot = left.pop()!
      for (const stack of visit(spot, ready)) { const last = stack[stack.length - 1]; if (!met.has(last)) { met.add(last); left.push({ page: name, stack }) } }
    }
  }
  return met
}

describe('every page and every key', () => {
  it('opens and draws in the air, with a plan', () => {
    const met = walk(routed, PAGES)
    for (const name of ['Airspeeds', 'Minimums', 'Misc. Field:ADI', 'Misc. Field:HSI', 'Sensors', 'HSI Options', 'CDI Source', 'Chart:Map', 'Chart:HSI Map', 'Aviation Options', 'Airport Options', 'Airspace Options', 'Land Options', 'Weather Options:Map', 'Range:VOR', 'Layers:SXM WX', 'Layers:FIS-B WX', 'AIRMET Setup', 'Datalink Status',
      'Terrain Options', 'Traffic Options', 'Lightning Options', 'Rad Alt Options', 'Decision Height', 'Box:5', 'XPDR Entry', 'XPDR Mode', 'Flight ID', 'System', 'Units', 'Databases', 'Active DBs', 'Database:Navigation', 'Setup', 'SYNC Control', 'Date / Time', 'Crew Profile', 'New Profile', 'Battery', 'VFR GPS', 'GPS Signal', 'Wireless', 'SSID', 'Password', 'External LRUs', 'Information', 'Export Logs', 'Backlight']) expect(met).toContain(name)
  }, 600000)
  it('opens and draws on the ground, with no plan, no database and no relief', () => {
    w = { ...w, database: null, relief: null }
    f = flight({ grounded: true, height: 0, speed: 0, airspeed: 0, true: 0 })
    walk(() => undefined, PAGES)
  }, 600000)
  it('opens and draws on its battery with everything failed, in metres, with all that can be fitted', () => {
    for (const name of PAGES) for (const stack of [[], ['Menu'], ['System'], ['Battery'], ['VFR GPS']]) visit({ page: name, stack }, () => {
      u.fitted = { heading: true, altitude: true, field: true }
      u.deviations = u.overlay = u.preview = true
      u.pointers[0].on = u.pointers[1].on = true
      u.field.ADI = 'Wind'
      Object.assign(u.units, { altitude: 'metres', distance: 'metric', pressure: 'inches' })
      u.failed = { attitude: true, air: true, heading: true, position: true }
      standby.power(u, s, false)
      u.lost = false
    })
  }, 600000)
  it('opens what each kind of thing on the map has to tell', () => {
    const d = w.database!, a = midway(), others = d.within(a.place, 200 * MILE, ['vor', 'dme', 'ndb', 'fix', 'heliport']).map((x) => x.record)
    const kinds = [a, ...['vor', 'dme', 'ndb', 'fix', 'heliport'].flatMap((kind) => others.find((o) => o.kind === kind) ?? [])]
    for (const record of kinds) visit({ page: 'Map', stack: ['Info'] }, () => { u.subject = { kind: record.kind, record } })
    const space = { name: 'TEST', class: 'D', floor: 0, ceiling: 900, grounded: false, identifier: 'X', ring: [] }
    visit({ page: 'Map', stack: ['Info'] }, () => { u.subject = { kind: 'airspace', record: space } })
  }, 600000)
})

describe('its keys that cannot be used', () => {
  it('are grey: there is no engine, no radio of its own and nothing to take a database from', () => {
    const dead = (sheet: string): string[] => { menu(sheet); return (standby.face(at()).lists ?? []).flatMap((l) => l.widgets.filter((x) => x.off && x.words).map((x) => x.name ?? '')) }
    expect(dead('SYNC Control')).toEqual(['Side SYNC'])
    expect(dead('Update')).toEqual(['Update Using USB', 'Update Using Connext'])
    expect(dead('Land Options')).toEqual(['Cities', 'Roads', 'Railroads', 'Rivers/Lakes', 'State Borders'])
    expect(dead('Date / Time')).toEqual(['Set Date', 'Set Time'])
  })
})
