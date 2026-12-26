// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// How the model viewer moves both F-16Cs (cycle.ts aircraft): their throws and
// rates as they are flown (world games/air/aircraft/f16/f16.go), and, as in the
// game, the F/A-18C's times for what our F-16s have none of their own for: the
// gear's sequence, the canopy and the hook.
import fa18c_points from '../../assets/fa18c.json'
import { aircraft, flight, stroke, type Aircraft, type Motion } from '../cycle'
import type { Timeline } from '../gear'

const DEGREE = Math.PI / 180
const GEAR = 4 // s each way (Gear.Travel)

export function motion(points: Aircraft): Motion {
  const { gear, seconds } = fa18c_points.motion
  // each side a mover of its own, all of a pair together
  const both = (name: string, throw_: number, rate: number) =>
    Object.fromEntries(['left', 'right'].map((side) => [`${name}.${side}`, stroke(-throw_ * DEGREE, throw_ * DEGREE, rate * DEGREE)]))
  return aircraft(points, {
    ...flight(gear as unknown as Timeline, GEAR),
    ...both('stabilator', 25, 60),
    ...both('trailing', 21.5, 80),
    slat: stroke(0, 25 * DEGREE, 25 * DEGREE),
    rudder: stroke(-30 * DEGREE, 30 * DEGREE, 120 * DEGREE),
    speedbrake: stroke(0, 1, 0.5),
    canopy: stroke(0, 1, 1 / seconds.canopy),
    hook: stroke(0, 1, 1 / seconds.hook),
  })
}
