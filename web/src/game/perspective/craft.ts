// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A small aeroplane for the tests to fly: it turns, climbs, slows, lands and
// brakes the way its controls ask, near enough to show whether the unit settles.

import { destination, type Place } from '../earth'
import { signed, turned } from '../garmin/path'
import type { Flight } from './flight'
import { clamp, D, FOOT, INCH, KNOT } from './paint'
import type { Hands } from './servo'
import { flight as quiet } from './testing'

const G = 9.80665
export class Craft {
  place: Place
  heading: number
  pitch = 2 * D
  roll = 0
  slope = 0
  airspeed: number
  rates = { pitch: 0, roll: 0 }
  power = 0.55
  flap = 0
  trim = 0 // of the stick's travel
  grounded = false
  time = 0
  climb = 0
  quickening = 0
  worst = { bank: 0, sink: 0, load: 0 }
  field: number // the ground's height
  more: Partial<Flight> = {}
  constructor(place: Place, heading: number, knots: number, field = 0) {
    this.place = place
    this.heading = turned(heading)
    this.airspeed = knots * KNOT
    this.field = field
  }
  get flight(): Flight {
    const height = this.place.altitude - this.field
    return quiet({
      time: 1734441546 + this.time, place: this.place, pressure: this.place.altitude, setting: 101325, height: height < 760 ? Math.max(0, height) : null, grounded: this.grounded,
      pitch: this.pitch, roll: this.roll, heading: this.heading, track: this.heading, turn: this.grounded ? 0 : (G * Math.tan(this.roll)) / Math.max(this.airspeed, 20), airspeed: this.airspeed, true: this.airspeed, speed: this.airspeed * Math.cos(this.slope),
      quickening: this.quickening, climb: this.climb, stalling: !this.grounded && this.airspeed < (68 - 8 * this.flap) * KNOT, wind: { from: 0, speed: 0 }, flap: this.flap, lever: this.flap, trim: this.trim, ...this.more,
    })
  }
  // fly takes the controls for a moment: stick shares, the lever, and the brakes.
  fly(h: Pick<Hands, 'pitch' | 'roll' | 'yaw'> & Partial<Hands>, dt: number): void {
    this.time += dt
    const q = (this.airspeed / (130 * KNOT)) ** 2
    this.power += clamp((h.lever ?? this.power) - this.power, -dt / 2, dt / 2)
    this.flap += clamp((h.flap ?? this.flap) - this.flap, -dt / 7, dt / 7)
    this.trim = clamp(this.trim + (h.trim ?? 0) * 0.05 * dt, -0.5, 0.5)
    this.rates.roll += ((h.roll * 110 * D * Math.sqrt(q) - this.rates.roll) * dt) / 0.25
    this.roll = signed(this.roll + this.rates.roll * dt)
    const lift = 2.76 + 8.8 * this.flap, attack = this.pitch - this.slope
    const load = q * 0.21 * Math.min(attack / D + lift, 15.4 + 6 * this.flap) // g, a fifth of one more for each degree at 130 knots
    if (this.grounded) {
      this.roll *= 1 - Math.min(1, 4 * dt)
      this.pitch += (0 - this.pitch) * Math.min(1, 1.5 * dt)
      this.slope = this.climb = 0
      this.heading = turned(this.heading + h.yaw * 0.5 * Math.min(1, this.airspeed / 10) * dt)
      this.quickening = 3 * this.power - 0.25 - 1.3 * q - (h.brake ?? 0) * 0.35 * G
    } else {
      this.rates.pitch += ((h.pitch + this.trim) * 3 * q - 6 * (attack - 2 * D) * q - 3.5 * Math.sqrt(q) * this.rates.pitch) * dt
      this.pitch += this.rates.pitch * dt
      const bend = (load * G * Math.cos(this.roll) - G * Math.cos(this.slope)) / Math.max(this.airspeed, 20)
      this.worst.load = Math.max(this.worst.load, Math.abs((bend * this.airspeed) / G))
      this.slope += bend * dt
      this.heading = turned(this.heading + ((load * G * Math.sin(this.roll)) / Math.max(this.airspeed, 20)) * dt)
      this.quickening = (113 * this.power) / Math.max(this.airspeed, 35) - (0.68 + 0.6 * this.flap) * q - (0.25 * load * load) / Math.max(q, 0.1) - G * Math.sin(this.slope)
      this.climb = this.airspeed * Math.sin(this.slope)
      this.worst.bank = Math.max(this.worst.bank, Math.abs(this.roll))
    }
    this.airspeed = Math.max(0, this.airspeed + this.quickening * dt)
    const next = destination(this.place, this.heading, this.airspeed * Math.cos(this.slope) * dt)
    this.place = { ...next, altitude: this.place.altitude + this.climb * dt }
    if (!this.grounded && this.place.altitude <= this.field + 0.01) {
      this.worst.sink = -this.climb
      this.grounded = true
      this.place.altitude = this.field
    }
  }
}
export { FOOT, INCH }
