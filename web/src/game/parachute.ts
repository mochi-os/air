// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// An aircraft's own parachute, which the eject control pulls on one that has
// it: the whole aircraft comes down under it, its pilot aboard. The flight core
// flies it (world/games/air/flight/parachute.go); this reads what the core says
// of it, and judges a touchdown by the server's rule (Parachute.Gentle).
import { airframe, type Parachute } from './airframes'
import { STATE } from './flight'

// hung is the seconds since the pull, 0 for one still packed, and the share of
// it torn away. The core keeps them in the third engine's slot, which an
// aircraft with a parachute leaves free: the second reads as its one engine does.
export function hung(state: ArrayLike<number>): { seconds: number; torn: number } {
  return { seconds: state[STATE.engine + 4], torn: state[STATE.engine + 5] }
}

// gentle is whether a touchdown at a sink, m/s, was one the parachute let down:
// full by then, and no harder than the aircraft stands.
export function gentle(parachute: Parachute | undefined, state: ArrayLike<number>, sink: number): boolean {
  return !!parachute && sink <= parachute.sink && hung(state).seconds >= parachute.full
}

// control is what an aircraft's eject control works: its pilot's seat, its own
// parachute, or nothing.
export function control(kind: string): 'seat' | 'parachute' | '' {
  const sheet = airframe(kind)
  return sheet.parachute ? 'parachute' : sheet.seat ? 'seat' : ''
}
