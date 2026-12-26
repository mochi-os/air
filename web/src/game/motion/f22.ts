// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-22A's motion in the model viewer (cycle.ts aircraft): its surfaces
// through their throws at their rates, its nozzles turned with the tailplanes,
// and its weapon bays and gun door in their order.
import { airframe } from '../airframes'
import { aircraft, stroke, type Aircraft, type Motion, type Mover } from '../cycle'
import { LAUNCHERS, vector } from '../raptor'

const DEGREE = Math.PI / 180

// The flight core's own throws and rates (world/games/air/aircraft/f22 f22.go,
// Control.Throw, Control.Rate and Control.Slat), trailing edges down positive
export const SURFACES = {
  stabilator: { low: -30, high: 25, rate: 60 },
  aileron: { low: -30, high: 25, rate: 100 },
  trailing: { low: -8, high: 35, rate: 60 },
  rudder: { low: -30, high: 30, rate: 80 },
}
export const SLAT = { limit: 35, rate: 0.6 } // degrees, and rad/s

const HOLD = 1 // s a door or launcher stands at each end: an estimate, long enough to see each pose

// Leg takes some drives together over their whole stroke, out or back, in some
// seconds; one with no drives waits
interface Leg {
  drives: string[]
  out?: boolean
  seconds: number
}

// course runs legs one after another without end, and moves every drive they name
export function course(legs: Leg[]): Record<string, Mover> {
  const cycle = legs.reduce((total, leg) => total + leg.seconds, 0)
  let clock = 0
  const value = (drive: string) => {
    let left = clock % cycle
    let at = 0
    for (const leg of legs) {
      if (left < 0) break
      const share = leg.seconds > 0 ? Math.min(left / leg.seconds, 1) : 1
      if (leg.drives.includes(drive)) at = leg.out ? share : 1 - share
      left -= leg.seconds
    }
    return at
  }
  const drives = [...new Set(legs.flatMap((leg) => leg.drives))]
  return Object.fromEntries(
    drives.map((drive, i) => [
      drive,
      {
        get value() {
          return value(drive)
        },
        // the first steps the clock for all
        step(seconds: number) {
          if (i === 0) clock += seconds
        },
      },
    ])
  )
}

const wait: Leg = { drives: [], seconds: HOLD }

// weapons opens the bays a pair at a time, both sides alike: the doors, each
// launcher out and back past them, and the doors shut again, at the times the
// game moves them (airframes.json bays)
function weapons(): Leg[] {
  const bays = airframe('f22').bays ?? []
  return ['main', 'side'].flatMap((pair) => {
    const both = bays.filter(({ name }) => name.startsWith(`${pair}.`))
    const [{ open, shut, extend = 0, stations }] = both
    const doors = both.map(({ name }) => `bay.${name}`)
    // from the outermost in, so the two sides' launchers mirror each other
    const launchers = stations.map((_, i) =>
      both.map((bay) => {
        const station = [...bay.stations].sort((a, b) => Math.abs(b - 4.5) - Math.abs(a - 4.5))[i]
        return `launcher.${Object.keys(LAUNCHERS).find((name) => LAUNCHERS[name] === String(station))}`
      })
    )
    return [
      { drives: doors, out: true, seconds: open },
      wait,
      ...launchers.flatMap((drives) => [{ drives, out: true, seconds: extend }, wait, { drives, seconds: extend }]),
      wait,
      { drives: doors, seconds: shut },
      wait,
    ]
  })
}

export function motion(points: Aircraft): Motion {
  const surface = (name: keyof typeof SURFACES) => {
    const { low, high, rate } = SURFACES[name]
    return stroke(low * DEGREE, high * DEGREE, rate * DEGREE)
  }
  const own: Record<string, Mover> = {}
  for (const name of Object.keys(SURFACES) as (keyof typeof SURFACES)[]) for (const side of ['left', 'right']) own[`${name}.${side}`] = surface(name)
  // the nozzles follow the tailplanes as they do in slow flight, where they turn furthest
  const turned: Mover = {
    get value() {
      return vector({ surfaces: { stabL: own['stabilator.left'].value, stabR: own['stabilator.right'].value, rudder: 0 }, toe: 0, pressure: 0 })
    },
    step() {},
  }
  const gun = points.motion?.seconds?.gun ?? 0.4
  return aircraft(points, {
    ...own,
    slat: stroke(0, SLAT.limit * DEGREE, SLAT.rate),
    'vector.left': turned,
    'vector.right': turned,
    ...course(weapons()),
    ...course([{ drives: ['gun'], out: true, seconds: gun }, wait, { drives: ['gun'], seconds: gun }, wait]),
  })
}
