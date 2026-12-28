// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What an aircraft tells its Garmin units each frame, and what they have to be told
// once about the aircraft they are fitted to. Metres, seconds, radians, kilograms,
// pascals and kelvins less 273.15; bearings are true. The units turn them into the
// pilot's units where they draw them, and nowhere else.
// Design: claude/plans/air-h125.md, The displays at work.

import type { Place } from '../earth'
import type { Other } from '../garmin/traffic'

export interface Flight {
  time: number // s since 1970, UTC
  place: Place // altitude: above sea level, as satellites give it
  pressure: number // pressure altitude
  setting: number // the pressure at sea level here: what an altimeter rightly set shows
  height: number | null // by the radar altimeter, null out of its reach
  grounded: boolean // weight on the skids or wheels
  pitch: number
  roll: number // right side down positive
  heading: number
  turn: number // rad/s, right positive
  slip: number // sideways acceleration felt, g, to the right positive
  load: number // g
  airspeed: number // calibrated
  true: number
  quickening: number // m/s², of the airspeed
  track: number
  speed: number // over the ground
  climb: number
  outside: number // the air's temperature, C
  wind: { from: number; speed: number }
  fuel: { mass: number; flow: number } // kg and kg/s
  weight: number // all told
  flown: number // s, this flight
  others: readonly Other[]
}

// Mark is a stretch of the airspeed tape in a colour, in knots, as the flight manual gives it.
export interface Mark { from: number; to: number; colour: 'green' | 'yellow' | 'red' | 'white' }
// Speed is a reference speed's bug beside the airspeed tape, in knots.
export interface Speed { name: string; label: string; speed: number }
export interface Checklist { name: string; items: readonly { ask: string; answer: string }[] }
// Profile is the aircraft the units are fitted to.
export interface Profile {
  name: string // its type
  rotor: boolean // a helicopter: its symbol, its colours of ground and its warnings
  tape: { least: number; marks: (altitude: number, outside: number) => readonly Mark[]; never: (altitude: number, outside: number) => number } // knots, at a pressure altitude and temperature
  speeds: readonly Speed[]
  glide: { ratio: number; speed: number } | null // m forward for each down with the engine off, at a speed in knots
  fuel: { density: number; capacity: number; reserve: number } // kg/m³, kg, and s kept in hand
  weight: { empty: number; most: number }
  lists: readonly Checklist[]
}
