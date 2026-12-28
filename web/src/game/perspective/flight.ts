// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What an aircraft tells the Perspective Touch+ each frame, and what the unit
// has to be told once about the aircraft it is fitted to. Metres, seconds,
// radians, kilograms and kelvins less 273.15; bearings are true. The unit turns
// them into the pilot's units where it draws them, and nowhere else.
// Design: claude/plans/air-sr22.md, The Perspective Touch+.

import type { Place } from '../earth'
import type { Other } from '../garmin/traffic'
import type { Rule } from './alert'

export interface Flight {
  time: number // s since 1970, UTC
  place: Place // altitude: above sea level, as satellites give it
  position: boolean // a satellite receiver has power to give it
  pressure: number // pressure altitude
  setting: number // the pressure at sea level here, Pa: what an altimeter rightly set shows
  height: number | null // by the radar altimeter, null out of its reach
  grounded: boolean // weight on the wheels
  pitch: number
  roll: number // right wing down positive
  heading: number
  turn: number // rad/s, right positive
  slip: number // g felt sideways, pushed to the right positive, as a slip ball rolls
  load: number // g
  airspeed: number // calibrated
  true: number
  quickening: number // m/s², of the airspeed
  track: number
  speed: number // over the ground
  climb: number
  lift: number // angle of attack as a share of the stall's
  stalling: boolean // the stall warning sounds
  spinning: boolean
  outside: number // the air's temperature, C
  wind: { from: number; speed: number }
  flap: number // 0, 0.5 or 1, and between while it moves
  lever: number // where it is asked to stand
  trim: number // what the elevator's trim holds by itself, as the share of the stick's travel that would hold the same, nose up positive
  trimming: boolean // its motor has power
  engine: Engine
  power: Power
  supplies: Supplies
  weight: number // kg, all told
  brake: boolean // the parking brake set
  doors: { cabin: boolean; baggage: boolean } // open
  heat: boolean // the probes'
  hours: number // flown since it was new
  flown: number // s, this flight
  others: readonly Other[]
}
export interface Engine {
  running: boolean
  starter: boolean // turning it
  power: number // share of the most it gives
  speed: number // the propeller's, rad/s
  manifold: number // Pa
  flow: number // kg/s of fuel
  heads: readonly number[] // each cylinder's head, C
  exhaust: readonly number[] // and its exhaust gas
  oil: { pressure: number; temperature: number } // Pa, C
  induction: number // C, the air after the turbochargers or as it is taken in
  pump: 'off' | 'boost' | 'prime'
  alternate: boolean // the alternate air door open
}
export interface Power {
  essential: number // V
  main: readonly [number, number] // V, each main bus
  batteries: readonly [number, number] // A, charging positive
  alternators: readonly [number, number] // A
}
export interface Supplies {
  fuel: readonly [number, number] // kg in the left and right tanks
  selector: 'left' | 'right' | 'off'
  automatic: boolean // the tank is changed by itself
  oxygen: number // Pa in the bottle
  breathing: boolean // the oxygen is turned on
  ice: number // m³ of ice protection fluid
  protection: 'off' | 'normal' | 'high' | 'maximum'
  endurance: Record<'normal' | 'high' | 'maximum', number> // s that fluid lasts at each
}

// Mark is a stretch of a gauge's scale in a colour, in the pilot's own units.
export interface Mark { from: number; to: number; colour: 'green' | 'yellow' | 'red' | 'white' }
export interface Gauge {
  name: string // as it is lettered under the gauge
  least: number
  most: number
  marks: readonly Mark[]
  limits: readonly number[] // red lines across it
  judge: readonly { from: number; to: number; level: 'caution' | 'warning' }[] // where its figure is shown amber or red
}
export type Name = 'power' | 'flow' | 'manifold' | 'speed' | 'heads' | 'exhaust' | 'pressure' | 'temperature' | 'battery' | 'alternator' | 'fuel' | 'oxygen' | 'ice'
export interface Speed { name: string; label: string; speed: number; group: 'general' | 'takeoff' | 'landing' }
// Profile is the aircraft the unit is fitted to. Its speeds are knots and its gauges the units they are lettered in, since that is how its manual gives them.
export interface Profile {
  name: string
  speeds: readonly Speed[] // the bugs beside the airspeed tape
  tape: { slowest: number; white: readonly [number, number] } // knots: where the green begins, and the flaps' range
  limits: (altitude: number) => { normal: number; never: number } // knots, at a pressure altitude in metres: where the yellow begins and ends
  flaps: readonly [number, number] // knots: the most at half and at full
  protect: { slow: readonly [number, number, number]; fast: readonly [number, number, number] } // knots: the autopilot's own least and most, by flap
  change: readonly [number, number] // knots: the references flight level change takes
  gauges: Record<Name, Gauge>
  green: (altitude: number, power: number) => number // US gallons an hour: the top of the fuel flow's green band
  tanks: number // kg each holds
  density: number // kg/m³ of its fuel
  turbocharged: boolean
  glide: number // m forward for each down, at its best
  balance: { envelope: readonly (readonly [number, number])[]; empty: { weight: number; arm: number }; arms: { front: number; rear: number; baggage: number; fuel: number }; most: number; dry: number } // pounds, and inches aft of its datum
  outline: readonly (readonly [number, number])[] // its right half from above, m aft and to the right, nose first
  distances: (weight: number, pressure: number, temperature: number) => { roll: number; obstacle: number; gradient: number; landing: { roll: number; obstacle: number } } // m, by the manual: to lift off, to clear 50 ft, and to stop; and the climb after it, ft a nautical mile
  alerts: readonly Rule[] // what its own crew alerts are raised by
  lists: readonly { name: string; items: readonly { ask: string; answer: string }[] }[] // checklists
}
