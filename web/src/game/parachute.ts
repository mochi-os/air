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

// ditch is how high over where it will float an aircraft let down on the sea
// stands, m, some seconds after its flight ended so far over that. A flight ends
// a little over the water (engine.ts SEA), so it falls on at its own rate until
// the water takes its hull, goes under, and comes up to float.
const DITCH = {
  falls: 8.4, // m/s, as the flight core lets the SR22 down
  meets: 0.5, // m over where it floats at which the water takes its hull, whose belly hangs so far under its datum
  stops: 4, // 1/s, how hard the water stops it, guessed
}
export function ditch(over: number, seconds: number): number {
  const { falls, meets, stops } = DITCH, met = Math.min(over, meets), since = seconds - (over - met) / falls
  return since < 0 ? over - falls * seconds : (met + (stops * met - falls) * since) * Math.exp(-stops * since)
}

// control is what an aircraft's eject control works: its pilot's seat, its own
// parachute, or nothing.
export function control(kind: string): 'seat' | 'parachute' | '' {
  const sheet = airframe(kind)
  return sheet.parachute ? 'parachute' : sheet.seat ? 'seat' : ''
}
