// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'

import { signed, turned } from '../garmin/path'
import { armed, around, choose, disconnect, fresh, press, step, swing, switched, wheel, type Director, type Sense } from './director'

const D = Math.PI / 180, FOOT = 0.3048, KNOT = 1852 / 3600, MILE = 1852, MINUTE = FOOT / 60, G = 9.80665

// Craft is a point aircraft that takes a little time to do what it is asked: enough to show whether a mode settles.
class Craft {
  d: Director = fresh()
  north = 0
  east = 0
  altitude: number
  pitch = 2 * D
  roll = 0
  heading: number
  slope = 0
  airspeed: number
  thrust = 0 // more than level flight needs, m/s²
  chosen: { heading: number; altitude: number | null }
  source: Sense['source'] = 'GPS'
  line: { north: number; east: number; course: number; scale: number } | null = null
  glide: (c: Craft) => Sense['glide'] = () => null
  descent: (c: Craft) => Sense['descent'] = () => null
  stall = 65 * KNOT
  quickening = 0
  worst = { load: 0, bank: 0 }

  constructor(altitude = 5000, heading = 0, airspeed = 150) {
    this.altitude = altitude * FOOT
    this.heading = heading * D
    this.airspeed = airspeed * KNOT
    this.chosen = { heading: heading * D, altitude: null }
    this.d.heading = this.heading
  }
  get climb() { return this.airspeed * Math.sin(this.slope) }
  sense(): Sense {
    const l = this.line
    const across = l ? (this.east - l.east) * Math.cos(l.course) - (this.north - l.north) * Math.sin(l.course) : 0
    return {
      grounded: false, stalling: this.airspeed < this.stall, pitch: this.pitch, roll: this.roll, heading: this.heading, track: this.heading,
      airspeed: this.airspeed, quickening: this.quickening, true: this.airspeed, speed: this.airspeed, altitude: this.altitude, climb: this.climb, chosen: this.chosen,
      source: this.source, path: l ? { course: l.course, across, curve: 0, scale: l.scale } : null, glide: this.glide(this), descent: this.descent(this),
      protect: { slow: 80 * KNOT, fast: 200 * KNOT }, change: [80 * KNOT, 185 * KNOT],
    }
  }
  key(k: Parameters<typeof press>[1]) { return press(this.d, k, this.sense()) }
  altitudeTo(feet: number) { this.chosen.altitude = feet * FOOT; choose(this.d, this.sense()) }
  headingBy(degrees: number) { this.chosen.heading = turned(this.chosen.heading + degrees * D); swing(this.d, degrees * D) }
  fly(seconds: number, watch?: (c: Craft) => void) {
    const dt = 0.02
    for (let t = 0; t < seconds; t += dt) {
      step(this.d, this.sense(), dt)
      if (this.d.on) {
        this.pitch += ((this.d.command.pitch - this.pitch) * dt) / 0.6
        this.roll += ((this.d.command.bank - this.roll) * dt) / 0.7
      }
      const alpha = 2 * D * (150 * KNOT / this.airspeed) ** 2
      const bend = (this.pitch - alpha - this.slope) / 1.2
      this.slope += bend * dt
      this.worst.load = Math.max(this.worst.load, Math.abs(bend * this.airspeed) / G)
      this.worst.bank = Math.max(this.worst.bank, Math.abs(this.roll))
      this.quickening = this.thrust - G * Math.sin(this.slope) - 0.012 * (this.airspeed - 150 * KNOT)
      this.airspeed += this.quickening * dt
      this.heading = turned(this.heading + (G * Math.tan(this.roll) / this.airspeed) * dt)
      this.north += this.airspeed * Math.cos(this.slope) * Math.cos(this.heading) * dt
      this.east += this.airspeed * Math.cos(this.slope) * Math.sin(this.heading) * dt
      this.altitude += this.climb * dt
      watch?.(this)
    }
  }
}

describe('the keys', () => {
  it('starts in roll and pitch hold, whichever of FD and AP is pressed, and only AP engages it', () => {
    const c = new Craft()
    c.key('FD')
    expect([c.d.on, c.d.autopilot, c.d.lateral, c.d.vertical]).toEqual([true, false, 'ROL', 'PIT'])
    c.key('FD')
    expect(c.d.on).toBe(false)
    c.key('AP')
    expect([c.d.on, c.d.autopilot, c.d.damper]).toEqual([true, true, true])
    expect(c.key('FD')).toBe(false) // while the autopilot flies, the director stays
  })
  it('starts from any key in the mode it names, the other axis holding what it has', () => {
    for (const [key, lateral, vertical] of [['ALT', 'ROL', 'ALT'], ['VS', 'ROL', 'VS'], ['FLC', 'ROL', 'FLC'], ['HDG', 'HDG', 'PIT'], ['LVL', 'LVL', 'LVL']] as const) {
      const c = new Craft()
      c.key(key)
      expect([c.d.on, c.d.lateral, c.d.vertical], key).toEqual([true, lateral, vertical])
      expect(c.d.autopilot, key).toBe(key === 'LVL')
    }
  })
  it('needs a signal before NAV or APR does anything', () => {
    const c = new Craft()
    expect(c.key('NAV')).toBe(false)
    expect(c.key('APR')).toBe(false)
    expect(c.d.on).toBe(false)
  })
  it('puts a mode back to its default when its key is pressed again', () => {
    const c = new Craft()
    c.key('AP'); c.key('HDG'); c.key('ALT')
    c.key('HDG'); c.key('ALT')
    expect([c.d.lateral, c.d.vertical]).toEqual(['ROL', 'PIT'])
  })
  it('will not engage on the ground or in a stall', () => {
    const c = new Craft()
    expect(press(c.d, 'AP', { ...c.sense(), grounded: true })).toBe(false)
    expect(press(c.d, 'AP', { ...c.sense(), stalling: true })).toBe(false)
  })
  it('levels a bank under 6 degrees, holds one up to 25 and limits one beyond', () => {
    for (const [bank, holds] of [[4, 0], [15, 15], [40, 25]]) {
      const c = new Craft()
      c.roll = bank * D
      c.key('AP')
      c.fly(15)
      expect(c.roll / D, String(bank)).toBeCloseTo(Math.min(holds, Math.atan((3 * D * c.airspeed) / G) / D), 0)
    }
  })
})

describe('the course', () => {
  it('turns to the heading chosen, at no more than a standard rate, and rolls out on it', () => {
    const c = new Craft(5000, 350)
    c.key('AP'); c.key('HDG')
    c.headingBy(100)
    let most = 0
    c.fly(60, () => { most = Math.max(most, Math.abs((G * Math.tan(c.roll)) / c.airspeed)) })
    expect(Math.abs(signed(c.heading - 90 * D)) / D).toBeLessThan(0.5)
    expect(most / D).toBeLessThan(3.1)
  })
  it('turns the way the knob was turned, even the long way round', () => {
    const c = new Craft(5000, 0)
    c.key('AP'); c.key('HDG')
    c.headingBy(270)
    c.fly(5)
    expect(c.roll).toBeGreaterThan(0)
    c.fly(110)
    expect(Math.abs(signed(c.heading - 270 * D)) / D).toBeLessThan(1)
  })
  it('turns the other way once the knob has gone past 330 degrees', () => {
    const c = new Craft(5000, 0)
    c.key('AP'); c.key('HDG')
    c.headingBy(340)
    c.fly(5)
    expect(c.roll).toBeLessThan(0)
  })
  it('arms a course that is far off, closes on it from the heading flown, and settles on it without weaving', () => {
    const c = new Craft(5000, 45)
    c.line = { north: 0, east: 5 * MILE, course: 0, scale: 2 * MILE }
    c.key('AP'); c.key('HDG'); c.key('NAV')
    expect([c.d.lateral, c.d.waiting]).toEqual(['HDG', 'GPS'])
    let over = 0
    c.fly(260, () => { over = Math.max(over, c.east - 5 * MILE) })
    expect([c.d.lateral, c.d.waiting]).toEqual(['GPS', null])
    expect(Math.abs(c.sense().path!.across)).toBeLessThan(15)
    expect(over).toBeLessThan(120)
    expect(Math.abs(c.roll) / D).toBeLessThan(0.5)
  })
  it('holds a localizer in its last miles, where the scale is narrow', () => {
    const c = new Craft(2000, 30, 100)
    c.source = 'LOC'
    c.line = { north: 0, east: 1.2 * MILE, course: 0, scale: 0.35 * MILE }
    c.key('AP'); c.key('HDG'); c.key('APR')
    c.fly(150)
    expect(c.d.lateral).toBe('LOC')
    expect(Math.abs(c.sense().path!.across)).toBeLessThan(8)
  })
  it('levels the wings when the signal goes, and says which mode was lost', () => {
    const c = new Craft()
    c.line = { north: 0, east: 0, course: 0, scale: MILE }
    c.key('AP'); c.key('NAV')
    c.fly(5)
    expect(c.d.lateral).toBe('GPS')
    c.line = null
    c.fly(5)
    expect(c.d.lateral).toBe('ROL')
    expect(c.d.lost.lateral).toBe('GPS')
    expect(Math.abs(c.roll) / D).toBeLessThan(1)
  })
  it('lets the course go when the source is changed by hand', () => {
    const c = new Craft()
    c.line = { north: 0, east: 0, course: 0, scale: MILE }
    c.key('AP'); c.key('NAV')
    c.fly(2)
    c.source = 'VOR'
    switched(c.d, c.sense())
    expect([c.d.lateral, c.d.waiting]).toEqual(['ROL', null])
  })
  it('keeps to the plan until the localizer is come to, when the source changes by itself', () => {
    const c = new Craft(2000, 0, 110)
    c.line = { north: 0, east: 0, course: 0, scale: MILE }
    c.key('AP'); c.key('APR')
    c.fly(5)
    expect(c.d.lateral).toBe('GPS')
    c.source = 'LOC'
    c.line = { north: 0, east: 2 * MILE, course: 0, scale: 0.4 * MILE }
    c.fly(0.1)
    expect([c.d.lateral, c.d.waiting]).toEqual(['GPS', 'LOC'])
  })
})

describe('the altitude', () => {
  it('climbs at the rate asked for, captures the altitude chosen and holds it, with little felt aboard', () => {
    const c = new Craft(5000)
    c.thrust = 0.6
    c.altitudeTo(7000)
    c.key('AP'); c.key('VS')
    wheel(c.d, 8, c.sense())
    expect(armed(c.d, c.sense())).toEqual(['ALTS'])
    c.fly(30)
    expect(c.climb / MINUTE).toBeGreaterThan(750)
    expect(c.climb / MINUTE).toBeLessThan(850)
    const seen = new Set<string>()
    let high = 0
    c.fly(180, () => { seen.add(c.d.vertical); high = Math.max(high, c.altitude) })
    expect([...seen]).toEqual(['VS', 'ALTS', 'ALT'])
    expect(c.d.vertical).toBe('ALT')
    expect(Math.abs(c.altitude / FOOT - 7000)).toBeLessThan(10)
    expect(high / FOOT).toBeLessThan(7040)
    expect(c.worst.load).toBeLessThan(0.25)
  })
  it('holds the altitude it is at when ALT is pressed, to the nearest 10 ft, whatever is chosen', () => {
    const c = new Craft(5003)
    c.altitudeTo(9000)
    c.key('AP'); c.key('ALT')
    c.fly(60)
    expect(c.altitude / FOOT).toBeCloseTo(5000, -1)
    c.altitudeTo(3000)
    c.fly(30)
    expect(c.d.vertical).toBe('ALT')
    expect(c.altitude / FOOT).toBeCloseTo(5000, -1)
  })
  it('goes back to pitch hold when the altitude being captured is changed', () => {
    const c = new Craft(5000)
    c.thrust = 0.6
    c.altitudeTo(6000)
    c.key('AP'); c.key('VS')
    wheel(c.d, 10, c.sense())
    while (c.d.vertical !== 'ALTS') c.fly(1)
    expect(c.key('VS')).toBe(false)
    c.altitudeTo(8000)
    expect(c.d.vertical).toBe('PIT')
    expect(armed(c.d, c.sense())).toEqual(['ALTS'])
  })
  it('climbs at the airspeed asked for with the power there is, and levels off', () => {
    const c = new Craft(5000, 0, 120)
    c.thrust = 0.35
    c.altitudeTo(8000)
    c.key('AP'); c.key('FLC')
    c.fly(90)
    expect(c.airspeed / KNOT).toBeGreaterThan(117)
    expect(c.airspeed / KNOT).toBeLessThan(123)
    expect(c.climb).toBeGreaterThan(2)
    wheel(c.d, 10, c.sense()) // nose up: slower
    expect(c.d.airspeed / KNOT).toBeCloseTo(110, 0)
    c.fly(300)
    expect(c.d.vertical).toBe('ALT')
    expect(Math.abs(c.altitude / FOOT - 8000)).toBeLessThan(10)
  })
  it('flies level rather than away from the altitude when there is no power to climb at that speed', () => {
    const c = new Craft(5000, 0, 140)
    c.thrust = -0.3
    c.altitudeTo(8000)
    c.key('AP'); c.key('FLC')
    c.fly(60)
    expect(Math.abs(c.altitude / FOOT - 5000)).toBeLessThan(120)
  })
  it('keeps references inside their ranges', () => {
    const c = new Craft()
    c.key('AP'); c.key('VS')
    wheel(c.d, 100, c.sense())
    expect(c.d.climb / MINUTE).toBeCloseTo(1500, 0)
    wheel(c.d, -100, c.sense())
    expect(c.d.climb / MINUTE).toBeCloseTo(-3000, 0)
    c.key('FLC')
    wheel(c.d, -100, c.sense())
    expect(c.d.airspeed / KNOT).toBeCloseTo(185, 0)
    c.key('FLC')
    wheel(c.d, 100, c.sense())
    expect(c.d.pitch / D).toBeCloseTo(20, 5)
  })
})

describe('the paths down', () => {
  const path = (c: Craft) => { // 3 degrees down to 2,000 ft over a point 12 NM on
    const left = 12 * MILE - c.north
    const wanted = 2000 * FOOT + left * Math.tan(3 * D)
    return { altitude: 2000 * FOOT, deviation: c.altitude - wanted, climb: -c.airspeed * Math.tan(3 * D) }
  }
  it('joins the plan’s path down as it comes to it, and levels at its altitude, not the lower one chosen', () => {
    const c = new Craft(5000, 0, 150)
    c.thrust = -0.45
    c.descent = path
    c.altitudeTo(1000)
    c.key('AP'); c.key('ALT'); c.key('VNV')
    expect(armed(c.d, c.sense())).toEqual(['PATH'])
    let off = 0
    const seen = new Set<string>()
    c.fly(345, () => {
      seen.add(c.d.vertical)
      if (c.d.vertical === 'PATH') off = Math.max(off, Math.abs(c.descent(c)!.deviation))
      if (c.d.vertical === 'ALT' && c.altitude < 4000 * FOOT) c.thrust = 0 // the pilot puts the power back on
    })
    expect([...seen]).toEqual(['ALT', 'PATH', 'ALTV'].concat([...seen].slice(3)))
    expect(c.d.vertical).toBe('ALT')
    expect(Math.abs(c.altitude / FOOT - 2000)).toBeLessThan(10)
    expect(off / FOOT).toBeLessThan(60)
  })
  it('stops at the altitude chosen where that is higher', () => {
    const c = new Craft(5000, 0, 150)
    c.thrust = -0.45
    c.descent = path
    c.altitudeTo(3000)
    c.key('AP'); c.key('ALT'); c.key('VNV')
    c.fly(260)
    expect(Math.abs(c.altitude / FOOT - 3000)).toBeLessThan(10)
  })
  it('leaves the path for a rate chosen by hand, and does not snatch it back', () => {
    const c = new Craft(5000, 0, 150)
    c.thrust = -0.45
    c.descent = path
    c.altitudeTo(1000)
    c.key('AP'); c.key('ALT'); c.key('VNV')
    while (c.d.vertical !== 'PATH') c.fly(1)
    c.fly(5)
    c.key('VS')
    c.fly(20)
    expect(c.d.vertical).toBe('VS')
  })
  it('flies a glidepath down from under it, and only with APR', () => {
    for (const key of ['APR', 'NAV'] as const) {
      const c = new Craft(2000, 0, 90)
      c.thrust = -0.25
      c.line = { north: 0, east: 0, course: 0, scale: 0.3 * MILE }
      c.glide = (o) => {
        const left = 7.5 * MILE - o.north
        return { kind: 'GP', deviation: o.altitude - left * Math.tan(3 * D), climb: -o.airspeed * Math.tan(3 * D) }
      }
      c.key('AP'); c.key('ALT'); c.key(key)
      c.fly(170)
      if (key === 'APR') {
        expect(c.d.vertical).toBe('GP')
        expect(Math.abs(c.glide(c)!.deviation)).toBeLessThan(4)
      } else expect(c.d.vertical).toBe('ALT')
    }
  })
})

describe('the rest', () => {
  it('asks for 7 degrees, wings level, from the button on the power lever', () => {
    const c = new Craft(500, 0, 80)
    c.thrust = 1.5
    c.altitudeTo(3000)
    c.key('AP'); c.key('ALT')
    around(c.d, c.sense())
    expect([c.d.lateral, c.d.vertical, c.d.autopilot]).toEqual(['GA', 'GA', true])
    c.fly(8)
    expect(c.d.command.pitch / D).toBeCloseTo(7, 1)
    expect(armed(c.d, c.sense())).toEqual(['ALTS'])
    wheel(c.d, 1, c.sense())
    expect(c.d.vertical).toBe('PIT')
  })
  it('lets the autopilot go on the ground', () => {
    const c = new Craft()
    c.key('AP')
    around(c.d, { ...c.sense(), grounded: true })
    expect([c.d.autopilot, c.d.lateral]).toEqual([false, 'TO'])
  })
  it('levels from a steep bank and dive', () => {
    const c = new Craft(6000, 0, 160)
    c.roll = 50 * D
    c.pitch = -12 * D
    c.slope = -10 * D
    c.key('LVL')
    c.fly(40)
    expect(Math.abs(c.roll) / D).toBeLessThan(0.5)
    expect(Math.abs(c.climb) / MINUTE).toBeLessThan(40)
  })
  it('gives up its climb for speed when it slows too far, and takes it again when the power comes back', () => {
    const c = new Craft(5000, 0, 110)
    c.thrust = -0.4
    c.altitudeTo(9000)
    c.key('AP'); c.key('VS')
    wheel(c.d, 7, c.sense())
    let least = Infinity
    c.fly(120, () => { least = Math.min(least, c.airspeed) })
    expect(c.d.guard).toBe('slow')
    expect(least / KNOT).toBeGreaterThan(74)
    expect(c.airspeed / KNOT).toBeGreaterThan(79)
    c.thrust = 1.2
    c.fly(60)
    expect(c.d.guard).toBeNull()
    expect(c.climb / MINUTE).toBeGreaterThan(600)
  })
  it('raises the nose before the speed never to be exceeded', () => {
    const c = new Craft(12000, 0, 180)
    c.thrust = 0.8
    c.altitudeTo(3000)
    c.key('AP'); c.key('VS')
    wheel(c.d, -30, c.sense())
    let most = 0
    c.fly(120, () => { most = Math.max(most, c.airspeed) })
    expect(most / KNOT).toBeLessThan(207)
  })
  it('says how the autopilot came to let go', () => {
    const c = new Craft()
    c.key('AP')
    disconnect(c.d)
    expect(c.d.notice).toEqual({ what: 'both', automatic: false, time: 0 })
    c.fly(6)
    expect(c.d.notice).toBeNull()
    c.key('AP')
    c.key('AP')
    expect([c.d.notice!.what, c.d.damper]).toEqual(['autopilot', true]) // the key leaves the yaw damper on
    c.key('AP')
    disconnect(c.d, true)
    c.fly(20)
    expect(c.d.notice!.automatic).toBe(true) // until it is acknowledged
    disconnect(c.d)
    disconnect(c.d)
    expect(c.d.notice).toBeNull()
  })
})
