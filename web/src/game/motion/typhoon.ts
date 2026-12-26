// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The Typhoon's motion in the model viewer: its surfaces through the throws and
// at the rates the flight model gives them (world aircraft/typhoon/typhoon.go,
// Control), the rest as its points file times it.
import { aircraft, stroke, type Aircraft } from '../cycle'

const DEGREE = Math.PI / 180

export const motion = (points: Aircraft) => {
  const surface = (up: number, down: number, rate = 100 * DEGREE) => stroke(-up * DEGREE, down * DEGREE, rate)
  return aircraft(points, {
    // positive is the trailing edge down
    'canard.left': surface(50, 20),
    'canard.right': surface(50, 20),
    'trailing.left': surface(25, 20),
    'trailing.right': surface(25, 20),
    'aileron.left': surface(25, 20),
    'aileron.right': surface(25, 20),
    rudder: surface(30, 30),
    slat: surface(0, 20, 0.5),
    speedbrake: stroke(0, 1, 0.5),
  })
}
