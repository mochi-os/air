// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What goes on behind the H125's panel (claude/plans/air-h125.md, The displays at
// work): the battery and the generator and what they feed, the engine control's
// starting, the hydraulic circuits, the warning panel's lights and the horn. The
// flight core flies the engine and the rotors; this reads them, works out what the
// core does not keep, and gives the engine display its Reading.
//
// EASA's evaluation report of 2012 (pages 17 to 22) gives what starts the engine and
// what forbids it, what each warning lamp stands for and which alarms are heard; the
// NTSB's report on N390LG (AAR-17/01, pages 10 to 16) the two hydraulic circuits, the
// switch that cuts the tail's servo off and the button that lets its compensator out.
// The horn's speeds are an operator's sheet for the AS350 B2. What each thing draws,
// how the battery sags, how oil warms and how long a start is tried are ours: no source
// found gives them.
import { destination, type Place } from './earth'
import { STATE } from './flight'
import { first, type Reading } from './h125-engine'
import { RATED, WINDOWS, type Window } from './h125-panel'
import type { Flight as Told } from './retrofit/flight'
import type { Alarm, Cabin } from './rotorcraft'
import type { Flight } from './station'

const clamp = (x: number, low = 0, high = 1): number => Math.min(high, Math.max(low, x))
export const CAPACITY = 425 // kg of fuel the tank holds
export const LITTLE = 0.13 * CAPACITY // and what is left as FUEL lights

// ---- the engine and the rotors, from the flight core ----

// Turning is what the core keeps of them (world/games/air/flight helicopter.go, turning).
export interface Turning {
  gas: number // the gas generator's speed, a share of 100%
  turbine: number // the free turbine's
  rotor: number // the rotors'
  heat: number // C, at the free turbine
  torque: number // a share of 100%
  twisting: number // what the main blades twist their servos with, a share of what one circuit holds
  harm: { turbine: number; tail: number; upper: number; lower: number } // what each has lost: the turbine, the tail rotor's drive, the two hydraulic circuits
}
export function turning(f: Flight): Turning {
  const own = f.own, at = (i: number) => own?.[i] ?? 0, harm = (i: number) => clamp(at(STATE.engine_harm + i))
  return {
    gas: at(STATE.engine), turbine: at(STATE.engine + 1), rotor: at(STATE.engine + 2), heat: own ? at(STATE.engine + 6) - 273.15 : f.outside, torque: at(STATE.engine + 7), twisting: at(STATE.stabilator + 1),
    harm: { turbine: harm(0), tail: harm(1), upper: harm(2), lower: harm(3) },
  }
}

// pedals is how much of their travel the tail rotor's blades stand at, 0 with the left
// pedal full forward to 1 with the right (h125.go, Controls.Pedal).
const TAIL = [-6, 21].map((degrees) => (degrees * Math.PI) / 180)
export const pedals = (f: Flight): number => clamp(((f.own?.[STATE.trailing + 1] ?? 0) - TAIL[0]) / (TAIL[1] - TAIL[0]))

// ---- what is given, and what is kept ----

export interface Given { flight: Flight; at: (control: string) => number } // where a control of the cockpit's stands
export interface Systems {
  turning: Turning
  charge: number // the share the battery holds
  volts: number // on the busbar; 0 with nothing on it
  current: number // A, + from the generator
  generating: boolean
  cranking: boolean
  tried: number // s the starter has turned it without its catching; past PATIENCE the control gives up until its switch is cycled
  oil: { heat: number; pressure: number } // C, bar
  compensator: boolean // the tail servo's own charge stands
  flown: number // s, this flight
  turn: number // rad/s, over the last few frames
  quickening: number // m/s²
  last: { heading: number; airspeed: number } | null
}

// The switches' positions, as the points file numbers them from the bottom up.
const ON = 2, SHED = 0
export const started = (g: Given) => g.at('engine') > 0.5 && g.at('fuel_lever') < 0.5
export const flight = (g: Given): boolean => g.at('twist') > 0.95 // the twist grip in its detent
export const isolated = (g: Given): boolean => g.at('hydraulics') < 0.5 || g.at('hydraulics_left') < 0.5
export const braking = (g: Given): boolean => g.at('rotor_brake') > 0.3

// settled is how they stand for a flight that begins with the helicopter as it is now.
export function settled(g: Given): Systems {
  const t = turning(g.flight), running = t.gas > 0.5
  return { turning: t, charge: 0.9, volts: 0, current: 0, generating: false, cranking: false, tried: 0, oil: { heat: running ? 74 : g.flight.outside, pressure: running ? 3.6 : 0 }, compensator: true, flown: 0, turn: 0, quickening: 0, last: null }
}

// POSED is where the switches stand with the engine running, for a flight that begins so.
export const POSED: Readonly<Record<string, number>> = { battery: ON, generator: ON, avionics: 1, horn: 1, anticollision: 1, pitot: 1, engine: 1, twist: 1 }

// cabin is what is heard of them inside: the hum the power brings, the fuel pump, the
// igniters, which fire while the starter turns, and the rotor's brake.
export const cabin = (s: Systems, g: Given): Cabin => ({ power: fed(s, g, 'essential'), pump: fed(s, g, 'main') && g.at('fuel_pump') > 0.5, spark: s.cranking, brake: braking(g) })

// ---- the electrics ----

// Feed is what a thing hangs on. EMER SHED leaves the battery nothing but the essentials.
export type Feed = 'essential' | 'main' | 'radio' | 'avionics'
const LEAST = 16 // V: what the displays and relays need
export function fed(s: Systems, g: Given, feed: Feed): boolean {
  if (s.volts < LEAST) return false
  if (feed === 'essential') return true
  if (feed === 'radio') return g.at('avionics') > 0.5 // the navigator and the audio panel, which stay on when the rest is shed
  return g.at('battery') !== SHED && (feed === 'main' || g.at('avionics') > 0.5)
}
// drawn is what everything on the busbar takes, A.
function drawn(s: Systems, g: Given): number {
  const main = g.at('battery') !== SHED
  let sum = 4 // the engine display, the warning panel, the engine control
  if (g.at('avionics') > 0.5) sum += main ? 14 : 6
  if (g.at('fuel_pump') > 0.5) sum += 5
  if (main) {
    if (g.at('pitot') > 0.5) sum += 9
    if (g.at('anticollision') > 0.5) sum += 5
    if (landing(g)) sum += 9
    if (taxi(g)) sum += 9
    if (g.at('lighting') !== 0) sum += 3 * g.at('lighting_level')
  }
  return sum + (s.compensator ? 0 : 1)
}
export const landing = (g: Given): boolean => g.at('landing_light_switch') > 0.5 || g.at('landing_light_switch_left') > 0.5
export const taxi = (g: Given): boolean => g.at('taxi_light') > 0.5 || g.at('taxi_light_left') > 0.5

const HOLDS = 15 * 3600 // A s: a battery of 15 Ah (EASA's report, page 22)
const REST = [[0, 14], [0.05, 21], [0.3, 24], [1, 25.6]] // V, by the share it holds
const INSIDE = 0.011 // ohms
const PATIENCE = 30 // s
const CAUGHT = 0.45 // the gas generator's share at which the starter lets go

function electrics(s: Systems, g: Given, seconds: number): void {
  const t = s.turning, connected = g.at('battery') !== 1
  const i = Math.max(1, REST.findIndex(([share]) => share >= s.charge)), [a, b] = [REST[i - 1], REST[i]]
  const open = a[1] + ((b[1] - a[1]) * (s.charge - a[0])) / (b[0] - a[0])
  // the control starts the engine by itself once its switch is on, unless the rotor is held
  const wants = started(g) && t.gas < CAUGHT && !braking(g) && connected && s.charge > 0.03
  if (!started(g)) s.tried = 0
  s.cranking = wants && s.tried < PATIENCE
  if (s.cranking) s.tried += seconds
  else if (t.gas >= CAUGHT) s.tried = 0
  s.generating = !s.cranking && t.gas > 0.6 && g.at('generator') === ON && t.harm.turbine < 0.9
  const load = drawn(s, g)
  if (s.generating) {
    const charging = connected ? clamp((1 - s.charge) * 300, 0, 60) : 0
    s.volts = 28.4 - 0.004 * load
    s.current = load + charging
    s.charge = clamp(s.charge + (charging * seconds) / HOLDS)
  } else if (connected) {
    const starter = s.cranking ? 700 * clamp(1 - t.gas / 0.6, 0.2, 1) : 0 // a dynamo at rest takes the most
    s.volts = Math.max(0, open - INSIDE * (load + starter))
    s.current = -(load + starter)
    s.charge = clamp(s.charge - ((load + starter) * seconds) / HOLDS)
  } else s.volts = s.current = 0
}

// pass is a frame gone by.
export function pass(s: Systems, g: Given, seconds: number): void {
  const f = g.flight, t = (s.turning = turning(f))
  electrics(s, g, seconds)
  const ease = (from: number, to: number, time: number) => from + (to - from) * (1 - Math.exp(-seconds / time))
  s.oil.heat = ease(s.oil.heat, t.gas > 0.3 ? Math.max(40, f.outside + 52 * t.gas) : f.outside, t.gas > 0.3 ? 90 : 1200)
  s.oil.pressure = ease(s.oil.pressure, 3.8 * clamp(t.gas / 0.95) * (1 - clamp((t.harm.turbine - 0.4) / 0.4)), 1)
  // The compensator's charge goes when its button is pressed with nothing behind it, and comes back with the pressure.
  if (pressure(t).lower > 0.5 && !isolated(g)) s.compensator = true
  else if (g.at('accumulator_test') > 0.5 && fed(s, g, 'essential')) s.compensator = false
  s.flown = f.grounded && t.rotor < 0.2 ? 0 : s.flown + seconds
  if (s.last && seconds > 0) {
    const turned = f.heading - s.last.heading
    s.turn = ease(s.turn, Math.atan2(Math.sin(turned), Math.cos(turned)) / seconds, 0.3)
    s.quickening = ease(s.quickening, (f.airspeed - s.last.airspeed) / seconds, 1)
  }
  s.last = { heading: f.heading, airspeed: f.airspeed }
}
// pressure is each hydraulic circuit's, as the core has it.
export function pressure(t: Turning): { upper: number; lower: number } {
  const turned = clamp((t.rotor - 0.2) / 0.3)
  return { upper: turned * (1 - t.harm.upper), lower: turned * (1 - t.harm.lower) }
}

// ---- what the engine display reads ----

// high is the height the air's pressure gives by the standard atmosphere, m.
export const high = (f: Flight): number => f.position.altitude + 8.43 * (1013.25 - f.sea)

export function reading(s: Systems, g: Given): Reading {
  const f = g.flight, t = s.turning
  return {
    time: f.time, date: f.day * 86400 + f.clock, grounded: f.grounded, gas: 100 * t.gas,
    margin: Math.max(-45, 100 * (t.gas - 1.009)), // the certificate's most for takeoff, whatever the air: a guess
    heat: t.heat, torque: 100 * t.torque, turbine: 100 * t.turbine, rotor: RATED * t.rotor, starting: s.cranking,
    bleed: g.at('heating') > 0.05 || g.at('demisting') > 0.05, valve: t.gas < 0.87, oil: s.oil, bus: s.volts, current: s.current,
    fuel: { share: f.fuel.inside / CAPACITY, mass: f.fuel.inside, flow: 3600 * f.fuel.flow },
    outside: f.outside, height: high(f), weight: f.weight, spare: { heat: 32 - 200 * t.harm.turbine, torque: 6.1 - 60 * t.harm.turbine }, failed: [],
  }
}

// ---- what Garmin's units are told ----

// here is where the helicopter is, in radians: the game gives degrees.
export const here = (f: Flight): Place => ({ latitude: (f.position.latitude * Math.PI) / 180, longitude: (f.position.longitude * Math.PI) / 180, altitude: f.position.altitude })
const SIGHT = 2500 * 0.3048 // m: the most a helicopter's radar altimeter reads
export function told(s: Systems, f: Flight): Told {
  const place = here(f)
  return {
    time: f.day * 86400 + f.clock, place, pressure: high(f), setting: f.sea * 100, height: f.radar !== null && f.radar < SIGHT ? f.radar : null, grounded: f.grounded,
    pitch: f.pitch, roll: f.roll, heading: f.heading, turn: s.turn, slip: f.side, load: f.load, airspeed: f.airspeed, true: f.true, quickening: s.quickening, track: f.track, speed: f.groundspeed, climb: f.climb,
    outside: f.outside, wind: { from: f.wind.from, speed: f.wind.speed }, fuel: { mass: f.fuel.inside, flow: f.fuel.flow }, weight: f.weight, flown: s.flown,
    others: f.contacts.filter((c) => c.speed > 15).map((c) => ({ identifier: c.name, place: { ...destination(place, Math.atan2(c.east, c.north), Math.hypot(c.north, c.east)), altitude: c.altitude }, altitude: true, track: c.heading, speed: c.speed, climb: 0 })),
  }
}

// ---- the warning panel ----

const FIRES = new Set(['engine_fire_left', 'engine_fire_right', 'fuel_fire'])
// lit is which of its windows burn. Nothing shows while all is as it should be.
export function lit(s: Systems, g: Given): Set<Window> {
  const on = new Set<Window>(), f = g.flight, t = s.turning, p = pressure(t), at = g.at
  if (!fed(s, g, 'essential')) return on
  if (at('lamp_test') > 0.5) return new Set(WINDOWS)
  const lamp = (name: Window, when: boolean) => { if (when) on.add(name) }
  const main = fed(s, g, 'main') // nothing here fails a filter, a gearbox or a door, or heats the battery: those five windows light on the test alone
  lamp('fuel', f.fuel.inside < LITTLE)
  lamp('fuel_pressure', t.gas < 0.3 && at('fuel_pump') < 0.5)
  lamp('generator', !s.generating)
  lamp('battery', at('battery') !== ON)
  lamp('pitot', at('pitot') < 0.5 || !main)
  lamp('horn', at('horn') < 0.5)
  lamp('light', at('lighting') === 0)
  lamp('gearbox_pressure', t.rotor < 0.44)
  lamp('tail_chip', t.harm.tail > 0.2)
  lamp('engine_chip', t.harm.turbine > 0.25)
  lamp('engine_pressure', s.oil.pressure < 1.2)
  lamp('engine_fire', f.cautions.some((c) => FIRES.has(c.name)) || at('fire_test') > 0.5)
  lamp('hydraulics_1', p.upper < 0.5)
  lamp('hydraulics_2', p.lower < 0.5 || (isolated(g) && f.time % 1 < 0.5)) // it flashes while the tail's servo is cut off (AAR-17/01, 1.3.5.1)
  lamp('servo', p.upper + p.lower < 0.5 || t.twisting > 0.95 * (p.upper + p.lower) || at('servo_test') > 0.5) // lit on a parked aircraft in Airbus's photo pm38-898593
  lamp('governor', at('engine_backup_test') > 0.5 || (t.harm.turbine > 0.1 && t.harm.turbine <= 0.5))
  lamp('governor_failed', t.harm.turbine > 0.5)
  lamp('twist', !flight(g))
  return on
}

// ---- the horn ----

const LOW = 360 / RATED, HIGH = 410 / RATED
// alarm is the one that sounds now: the horn, steady for a slow rotor and broken for a
// fast one, while its switch is on, and a steady tone past the engine's takeoff limit.
export function alarm(s: Systems, g: Given): Alarm | null {
  if (!fed(s, g, 'essential')) return null
  if (g.at('horn') > 0.5 && s.turning.rotor < LOW) return 'low'
  if (g.at('horn') > 0.5 && s.turning.rotor > HIGH) return 'high'
  return first(reading(s, g)) > 10.05 ? 'over' : null
}
