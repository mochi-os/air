// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// What moves by itself on a ship under way (claude/plans/air-defences.md, Joints): her
// radars go round, her propellers turn with her speed, her rudders lie over as she turns,
// and her fins work against the sea. All of it is read off the session's clock and where she
// is seen to be then, so a match, a replay wound back or run fast, and single player move it
// alike, and every player sees a radar look the same way. engine.ts poses the joints.
import { schedule } from './joints'
import type { Ship } from './ship'

// Seen is where a ship is at a time on the session's clock: metres on the chart, and her
// heading in radians, growing as she turns to port
export interface Seen {
  time: number
  x: number
  z: number
  heading: number
}

// Works is how what moves on her stands, kept by ship
export interface Works {
  time: number | null // when they were last moved on
  seen: Seen | null // the last place her speed was measured from
  speed: number // m/s
  turn: number // radians a second, to port
  turned: Record<string, number> // what goes round without end, in turns
  laid: Record<string, number> // rudders and fins, in degrees
}

export const still = (): Works => ({
  time: null,
  seen: null,
  speed: 0,
  turn: 0,
  turned: {},
  laid: {},
})

const BEST = 15.4 // m/s, 30 kt, at which a propeller turns at its joint's rate
const APART = 0.5 // s between the places her speed is measured from: closer, and what a frame rounds shows
const LOST = 5 // s: further apart, or backward, it is a jump in a replay, and says nothing of her speed
// A guess: a ship with her rudders hard over, 35 degrees, turns in a circle of twice her length's radius
const HARD = 35
const CIRCLE = 2
// Guesses: a fin's swing either way at her best speed, degrees, against two swells of these periods, s
const SWING = [6, 3]
const SWELL = [9, 13]

type Moved = Pick<Ship, 'joints' | 'radars'> & { length?: number }

// turning names the joints that go round without end
export function turning(ship: Moved): string[] {
  const radars = (ship.radars ?? []).flatMap(({ turn }) =>
    turn && ship.joints[turn]?.keys ? [turn] : []
  )
  return [
    ...new Set([
      ...radars,
      ...Object.keys(ship.joints).filter(
        (n) =>
          ship.joints[n].rate && ship.joints[n].drive?.startsWith('turns made')
      ),
    ]),
  ]
}

// step has everything as it stands at the time she is seen, and answers each joint's
// value, as its keys give it. dead is whether she is without power, out names what of hers
// is broken: a radar stops where it looked, and rudders stay as they lay
export function step(
  ship: Moved,
  works: Works,
  seen: Seen,
  dead = false,
  out: readonly string[] = []
): Record<string, number> {
  const passed = works.seen ? seen.time - works.seen.time : 0
  if (works.seen && passed >= APART && passed <= LOST) {
    works.speed =
      Math.hypot(seen.x - works.seen.x, seen.z - works.seen.z) / passed
    works.turn =
      Math.atan2(
        Math.sin(seen.heading - works.seen.heading),
        Math.cos(seen.heading - works.seen.heading)
      ) / passed
  }
  if (!works.seen || passed < 0 || passed >= APART) works.seen = seen
  const seconds = Math.min(
    LOST,
    Math.max(0, seen.time - (works.time ?? seen.time))
  )
  works.time = seen.time

  const share = Math.min(1, works.speed / BEST)
  const values: Record<string, number> = {}
  const put = (name: string, value: number) => {
    const { keys } = ship.joints[name]
    if (keys) values[name] = schedule(keys, value)
  }
  const radars = new Map(
    (ship.radars ?? []).flatMap((r) => (r.turn ? [[r.turn, r] as const] : []))
  )
  for (const name of turning(ship)) {
    // rates are turns a minute; which way round is the keys'
    const radar = radars.get(name)
    let turned = works.turned[name] ?? 0
    if (!radar)
      turned =
        (turned +
          (Math.abs(ship.joints[name].rate ?? 0) * share * seconds) / 60) %
        1
    else if (!dead && !out.includes(radar.name))
      turned = ((((seen.time * Math.abs(radar.rate)) / 60) % 1) + 1) % 1
    put(name, (works.turned[name] = turned))
  }
  for (const [name, joint] of Object.entries(ship.joints)) {
    if (!joint.pace || !joint.keys) continue
    const from = works.laid[name] ?? 0
    let asked = from
    if (joint.drive.startsWith('degrees from midships')) {
      if (!dead && !out.includes('steering'))
        asked =
          works.speed > 1
            ? (HARD * CIRCLE * (ship.length ?? 0) * works.turn) / works.speed
            : 0
    } else if (joint.drive.includes('rolls her')) {
      if (!dead)
        asked =
          share *
          SWING.reduce(
            (sum, most, i) =>
              sum + most * Math.sin((2 * Math.PI * seen.time) / SWELL[i]),
            0
          )
    } else continue
    asked = Math.min(HARD, Math.max(-HARD, asked))
    const most = joint.pace * seconds
    put(
      name,
      (works.laid[name] = from + Math.min(most, Math.max(-most, asked - from)))
    )
  }
  return values
}

// shadowless names the joints whose moving parts cast no shadow worth drawing her map again for:
// what goes round without end, and what is under water
export function shadowless(ship: Moved): string[] {
  return [
    ...turning(ship),
    ...Object.keys(ship.joints).filter((n) => ship.joints[n].pace),
  ]
}
