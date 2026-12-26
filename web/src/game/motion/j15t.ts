// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The J-15T's motion in the model viewer: its surfaces through the throws and
// at the rates the flight model gives them (world aircraft/j15t/j15t.go,
// Control), its mechanisms at the F/A-18C's times, by which the engine moves
// every aircraft's (engine.ts update_anim), and its flaps and ailerons down
// before its wings fold, as its points file has them.
import fa18c from '../../assets/fa18c.json'
import { aircraft, faired, stroke, type Aircraft, type Motion, type Mover } from '../cycle'

const DEGREE = Math.PI / 180
const AILERON = { low: -20 * DEGREE, high: 35 * DEGREE, rate: 90 * DEGREE }
const FLAP = { low: -20 * DEGREE, high: 35 * DEGREE, rate: 30 * DEGREE }
const still: Mover = { value: 0, step() {} }

type Points = Aircraft & { motion: { fold: { lowered: number; by: number } } }

// flap strokes a trailing flap while the wings are spread, and takes it down
// ahead of them as they fold
function flap(fold: Mover, lowered: (fold: number) => number): Mover {
  let swinging = stroke(FLAP.low, FLAP.high, FLAP.rate)
  let angle = 0
  let folded = false
  return {
    get value() {
      return angle
    },
    step(seconds: number) {
      if (fold.value > 0) {
        const most = FLAP.rate * seconds
        angle += Math.min(Math.max(lowered(fold.value) - angle, -most), most)
        folded = true
        return
      }
      if (folded) swinging = stroke(FLAP.low, FLAP.high, FLAP.rate) // from level, where the spreading wings left it
      folded = false
      swinging.step(seconds)
      angle = swinging.value
    },
  }
}

export function motion(points: Points): Motion {
  const { seconds, canopy } = fa18c.motion
  const line = points.motion.fold
  const lowered = (fold: number) => line.lowered * Math.min(fold / line.by, 1)
  const wings = faired(seconds.fold, AILERON)
  const aileron: Mover = {
    get value() {
      return wings.fold.value > 0 ? lowered(wings.fold.value) : wings.aileron.value
    },
    step() {}, // the fold's step moves both
  }
  const surface = (up: number, down: number, rate: number) => stroke(-up * DEGREE, down * DEGREE, rate * DEGREE)
  const stroked = (time: number) => stroke(0, 1, 1 / time)
  return aircraft(points, {
    fold: wings.fold, // first: the flaps' steps read it
    // positive is the trailing edge down, or to port
    'aileron.left': aileron,
    'aileron.right': aileron,
    'trailing.left': flap(wings.fold, lowered),
    'trailing.right': flap(wings.fold, lowered),
    'canard.left': surface(51.5, 3.5, 60),
    'canard.right': surface(51.5, 3.5, 60),
    'stabilator.left': surface(20, 15, 60),
    'stabilator.right': surface(20, 15, 60),
    rudder: surface(25, 25, 60),
    slat: stroke(0, 30 * DEGREE, 0.6),
    speedbrake: stroke(0, 1, 0.5),
    // opening at one pace, closing at two (cycle.ts fa18c)
    canopy: stroke(
      0,
      1,
      (value, rising) => (rising ? 1 / seconds.canopy : value > canopy.unlatch ? (1 - canopy.unlatch) / canopy.fall : canopy.unlatch / canopy.lock),
      [canopy.unlatch]
    ),
    probe: stroked(seconds.probe),
    hook: stroked(seconds.hook),
    holdback: still, // on the catapult only
  })
}
