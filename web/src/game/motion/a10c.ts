// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The A-10C's motion in the model viewer (cycle.ts aircraft): its surfaces
// through their throws at their rates, each aileron splitting in two as the
// speedbrake, its flaps to 20 degrees, and its fans and gun turning.
import { TAB } from '../a10c'
import { aircraft, spin, stroke, type Aircraft, type Motion, type Mover } from '../cycle'

const DEGREE = Math.PI / 180

// The flight core's own throws and rates (world/games/air/aircraft/a10c
// a10c.go, Control.Throw and Control.Rate), trailing edges down positive
export const SURFACES = {
  elevator: { low: -25, high: 15, rate: 40 },
  aileron: { low: -25, high: 25, rate: 80 },
  rudder: { low: -25, high: 25, rate: 60 },
}
export const FLAP = { limit: 20, rate: 4 } // degrees, and degrees a second; the drive is the share of it
export const BRAKE = 0.5 // of the whole travel, a second
export const SLAT = 0.35

// A fan turning by hand's pace, and the barrels likewise, so their blades and
// muzzles are seen, rad/s: estimates (the gun fires at 58)
const FAN = 2.5
const GUN = 4

export function motion(points: Aircraft): Motion {
  const surface = ({ low, high, rate }: { low: number; high: number; rate: number }) => stroke(low * DEGREE, high * DEGREE, rate * DEGREE)
  const elevator = surface(SURFACES.elevator)
  const right = surface(SURFACES.aileron)
  const follows = (value: () => number): Mover => ({
    get value() {
      return value()
    },
    step() {},
  })
  return aircraft(points, {
    elevator,
    elevator_tab: follows(() => -TAB * elevator.value),
    'aileron.right': right,
    'aileron.left': follows(() => -right.value),
    rudder: surface(SURFACES.rudder),
    flap: stroke(0, 1, FLAP.rate / FLAP.limit),
    slat: stroke(0, 1, SLAT),
    speedbrake: stroke(0, 1, BRAKE),
    'fan.left': spin(FAN),
    'fan.right': spin(FAN),
    gun: spin(GUN),
  })
}
