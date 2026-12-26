// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The J-20's motion in the model viewer: its surfaces through the throws and at
// the rates the flight model gives them (world aircraft/j20/j20.go, Control),
// its weapon bays by the game's own rule (bays.ts), the rest as its points file
// times it.
import { bays } from '../bays'
import { aircraft, stroke, type Aircraft, type Mover } from '../cycle'

const DEGREE = Math.PI / 180
const CALL = 3.5 // s the bays are called for, and left, in turn: past a side bay's whole opening, door, launcher and door again, with time to see it

// bayed opens every bay and shuts it without end: a side bay's door opens, its
// launcher comes out and the door shuts over it, then the same back
function bayed(): Record<string, Mover> {
  const own = bays('j20')
  let clock = 0
  const step = (seconds: number) => {
    // in slices, since a door that ends its stroke part way through a step starts the launcher only at the next
    for (let left = seconds; left > 1e-9; ) {
      const slice = Math.min(left, 1 / 60)
      own.heed(clock < CALL ? ~0 : 0)
      own.step(slice)
      clock = (clock + slice) % (2 * CALL)
      left -= slice
    }
  }
  const still = () => {} // the first bay's step moves them all
  return Object.fromEntries(
    Object.keys(own.drawn).map((name, i) => [
      `bay.${name}`,
      {
        get value() {
          return own.drawn[name]
        },
        step: i ? still : step,
      },
    ])
  )
}

export const motion = (points: Aircraft) => {
  const surface = (up: number, down: number, rate: number) => stroke(-up * DEGREE, down * DEGREE, rate * DEGREE)
  return aircraft(points, {
    ...bayed(),
    // positive is the trailing edge down, or to port
    'canard.left': surface(50, 25, 80),
    'canard.right': surface(50, 25, 80),
    'trailing.left': surface(25, 30, 60),
    'trailing.right': surface(25, 30, 60),
    'aileron.left': surface(25, 25, 80),
    'aileron.right': surface(25, 25, 80),
    'rudder.left': surface(25, 25, 60),
    'rudder.right': surface(25, 25, 60),
    slat: stroke(0, 30 * DEGREE, 0.6),
  })
}
