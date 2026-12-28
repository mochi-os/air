// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the PERF pages work out, which SurfaceWatch goes by too: the wind along and
// across a runway, and how much of one a take-off or a landing needs.

import type { Flight, Profile } from './flight'
import { KNOT } from './paint'

export interface Wind { head: number; cross: number } // from the right positive
export const wind = (f: Flight, bearing: number): Wind => ({ head: f.wind.speed * Math.cos(f.wind.from - bearing), cross: f.wind.speed * Math.sin(f.wind.from - bearing) })

export interface Need { weight: number; warm: number; roll: number; obstacle: number } // kg, C, and m: along the ground, and over 50 ft
// need is for a runway of a bearing at an altitude, after so many seconds more of flight.
export function need(f: Flight, p: Profile, which: 'takeoff' | 'landing', bearing: number, altitude: number, left = 0): Need {
  // the weight there, the field's pressure from the altimeter setting, and its temperature by the standard fall with height
  const weight = f.weight - Math.min(left * f.engine.flow, f.supplies.fuel[0] + f.supplies.fuel[1]), warm = f.outside + 0.0065 * (f.place.altitude - altitude)
  const d = p.distances(weight, f.setting * (1 - altitude / 44330.8) ** 5.2559, warm), { head } = wind(f, bearing)
  // a headwind shortens a ground roll by a tenth for each 12 knots, and a tailwind lengthens it by a tenth for each 2: the flight manual's own notes
  const factor = head >= 0 ? 1 - head / KNOT / 120 : 1 - head / KNOT / 20, of = which === 'takeoff' ? d : d.landing
  return { weight, warm, roll: of.roll * factor, obstacle: of.obstacle * factor }
}
