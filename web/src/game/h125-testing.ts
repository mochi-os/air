// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the H125's tests share: the flight core's state, and what the game tells a
// cockpit, in a cruise near Midway and parked with everything off.
import { STATE } from './flight'
import type { Flight } from './station'

const D = Math.PI / 180, KNOT = 1852 / 3600, FOOT = 0.3048
const FIELD = { latitude: 28.2015, longitude: -177.3813 }
export interface Core { gas?: number; turbine?: number; rotor?: number; heat?: number; torque?: number; twisting?: number; harm?: [number, number, number, number]; fuel?: number }
export function core(o: Core = {}): Float64Array {
  const words = new Float64Array(256) // more than the core has
  words.set([o.gas ?? 0.93, o.turbine ?? o.rotor ?? 1, o.rotor ?? 1], STATE.engine)
  words[STATE.engine + 6] = o.heat ?? 1030
  words[STATE.engine + 7] = o.torque ?? 0.72
  words[STATE.stabilator + 1] = o.twisting ?? 0.3
  words.set(o.harm ?? [0, 0, 0, 0], STATE.engine_harm)
  words[STATE.fuel] = o.fuel ?? 300
  return words
}
export function flying(o: Partial<Flight> = {}): Flight {
  const own = o.own ?? core(), level = { forward: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: 0, y: 1, z: 0 } }
  return {
    time: 100, clock: 43200, day: 20800, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false }, body: level, head: level, path: null,
    heading: 90 * D, variation: 9 * D, track: 90 * D, pitch: -0.03, roll: 0, alpha: 0, slip: 0, side: 0, position: { ...FIELD, altitude: 1500 * FOOT }, grounded: false,
    airspeed: 120 * KNOT, true: 123 * KNOT, groundspeed: 123 * KNOT, mach: 0.18, climb: 0, acceleration: 0, load: 1, most: 1, least: 1, altitude: 1500 * FOOT, pressure: 1013.25, sea: 1013.25,
    outside: 22, wind: { from: 0, speed: 0 }, radar: 1500 * FOOT, floor: 0, weight: 1900, engines: [], throttles: [0.6], fuel: { inside: own[STATE.fuel], capacity: 425, outside: 0, flow: 0.045, joker: 0, bingo: 0, dump: false },
    hydraulics: [], auxiliary: 0, cabin: 0, stick: { right: 0.2, aft: 0.1, yaw: 0.3 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false, gear: 1, drive: () => 0,
    autopilot: { on: false, throttle: false, altitude: null, heading: null, speed: null }, director: null, mode: 'navigation', armed: false, weapon: null, zone: null, loads: [], rounds: [], gun: 0, shots: [],
    contacts: [], target: null, scan: null, cursor: null, threats: [], countermeasures: { chaff: 0, flares: 0, jamming: false }, route: [], steer: null, selected: { heading: 0, course: null }, beacon: null, landing: null,
    radios: [], code: '1200', cautions: [], caution: false, alarm: '', ...o, own,
  } as Flight
}
export const cold = (own = core({ gas: 0, turbine: 0, rotor: 0, heat: 295, torque: 0, twisting: 0 })): Flight =>
  flying({ own, position: { ...FIELD, altitude: 4 }, grounded: true, radar: 2, airspeed: 0, true: 0, groundspeed: 0, throttles: [0], fuel: { inside: 300, capacity: 425, outside: 0, flow: 0, joker: 0, bingo: 0, dump: false } })
