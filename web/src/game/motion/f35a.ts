// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-35A's motion in the model viewer (cycle.ts aircraft), and what its
// sisters build theirs on: the surfaces through their throws at their rates,
// the gun's door held at each end, and the weapon bays in turn with the gear.
// The rest goes by the points file.
import { aircraft, flight, stroke, type Aircraft, type Motion, type Mover } from '../cycle'
import { course } from './f22'

const DEGREE = Math.PI / 180

// The flight core's own throws and rates (world/games/air/aircraft/f35 f35.go,
// variants.go: Control.Throw, Control.Rate and Control.Slat), trailing edges
// down positive, in radians
export const SURFACES = {
  stabilator: { low: -0.42, high: 0.21, rate: 60 * DEGREE },
  trailing: { low: -25 * DEGREE, high: 35 * DEGREE, rate: 90 * DEGREE },
  rudder: { low: -30 * DEGREE, high: 30 * DEGREE, rate: 90 * DEGREE },
}
export const SLAT = { limit: 30 * DEGREE, rate: 0.6 }

export const HOLD = 1 // s a door stands at each end: an estimate, long enough to see each pose

// turns steps each group of movers alone for its seconds, one group after
// another without end
export function turns(...groups: { movers: Record<string, Mover>; seconds: number }[]): Record<string, Mover> {
  let turn = 0
  let clock = 0 // seconds into it
  const step = (seconds: number) => {
    let left = seconds
    while (left > 1e-12) {
      const { movers, seconds: whole } = groups[turn]
      const used = Math.min(left, whole - clock)
      for (const mover of Object.values(movers)) mover.step(used)
      clock += used
      left -= used
      if (whole - clock > 1e-9) continue
      turn = (turn + 1) % groups.length
      clock = 0
    }
  }
  const movers = groups.flatMap((group) => Object.entries(group.movers))
  return Object.fromEntries(
    movers.map(([drive, mover], i) => [
      drive,
      {
        get value() {
          return mover.value
        },
        // the first steps them all
        step: i === 0 ? step : () => {},
      },
    ])
  )
}

// lightning is any F-35's motion: own are the movers its variant adds. The
// radar reflectors are fitted or not, as the stores are, and stay as they stand.
export function lightning(points: Aircraft, own: Record<string, Mover> = {}): Motion {
  const { gear, seconds = {} } = points.motion ?? {}
  const movers: Record<string, Mover> = { slat: stroke(0, SLAT.limit, SLAT.rate) }
  for (const [name, { low, high, rate }] of Object.entries(SURFACES)) for (const side of ['left', 'right']) movers[`${name}.${side}`] = stroke(low, high, rate)
  const opened = (drives: string[], time: number) =>
    course([{ drives, out: true, seconds: time }, { drives: [], seconds: HOLD }, { drives, seconds: time }, { drives: [], seconds: HOLD }])
  // the legs swing through where an open bay door hangs, and the game drops
  // nothing until they are up and locked
  const bay = seconds.bay ?? 1.2
  const bays = { movers: opened(['bay.left', 'bay.right'], bay), seconds: 2 * (bay + HOLD) }
  const legs = seconds.gear ?? 6
  const under = gear ? turns({ movers: flight(gear, legs), seconds: 2 * (legs + HOLD) }, bays) : bays.movers
  const whole = aircraft(points, { ...movers, ...under, ...opened(['gun'], seconds.gun ?? 0.2), ...own })
  return { step: whole.step, value: (drive, name) => (drive === 'reflectors' ? undefined : whole.value(drive, name)) }
}

export const motion = (points: Aircraft): Motion => lightning(points)
