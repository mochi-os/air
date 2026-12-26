// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Su-57's motion in the model viewer (cycle.ts aircraft): its surfaces'
// throws and rates are the flight core's (world/games/air/aircraft/su57
// su57.go, Throw and Rate).
import { aircraft, stroke, type Aircraft, type Motion, type Mover } from '../cycle'
import { vector, type Side } from '../su57'

const DEGREE = Math.PI / 180
const NOZZLE = 16 * DEGREE // either way: a vector drive's 1
const EJECT = 0.3 // s for a main bay's launcher to push its missile down: a guess
const HOLD = { out: 1, shut: 1 } // s a bay stands open and shut: estimates, long enough to see each

// What this reads of su57-new.json besides what every aircraft's motion does
type Points = Aircraft & { motion: { bay: { side: { door: number; rail: number }; main: { door: number } } } }

// follow is a drive that takes its value from others, which step themselves
const follow = (read: () => number): Mover => ({
  get value() {
    return read()
  },
  step() {},
})

// bay opens a bay's doors, puts its launcher out only once they stand open,
// takes it in and shuts them, without end. The doors' step moves both.
function bay(door: number, extend: number): { door: Mover; rail: Mover } {
  const legs = [door, extend, HOLD.out, extend, door, HOLD.shut]
  const cycle = legs.reduce((a, b) => a + b, 0)
  let clock = 0
  // how far something stands that goes out in one leg and back in another
  const stands = (out: number, back: number) => {
    let [t, leg] = [clock, 0]
    while (leg < legs.length - 1 && t >= legs[leg]) t -= legs[leg++]
    if (leg === out) return t / legs[leg]
    if (leg === back) return 1 - t / legs[leg]
    return leg > out && leg < back ? 1 : 0
  }
  return {
    door: {
      get value() {
        return stands(0, 4)
      },
      step(seconds: number) {
        clock = (clock + seconds) % cycle
      },
    },
    rail: follow(() => stands(1, 3)),
  }
}

// turns moves drives one after another, each from rest through the places given
// and back to rest at one rate. The first one's step moves them all.
function turns(places: number[][], rate: number): Mover[] {
  const legs = places.flatMap((at, drive) => [...at, 0].map((to, i) => ({ drive, from: i ? at[i - 1] : 0, to, long: Math.abs(to - (i ? at[i - 1] : 0)) / rate })))
  const cycle = legs.reduce((sum, leg) => sum + leg.long, 0)
  let clock = 0
  const stands = (drive: number) => {
    let t = clock
    for (const leg of legs) {
      if (t < leg.long) return leg.drive === drive ? leg.from + ((leg.to - leg.from) * t) / leg.long : 0
      t -= leg.long
    }
    return 0
  }
  return places.map((_, drive) => ({
    get value() {
      return stands(drive)
    },
    step(seconds: number) {
      if (drive === 0) clock = (clock + seconds) % cycle
    },
  }))
}

export function motion(points: Aircraft): Motion {
  const { side, main } = (points as Points).motion.bay
  const [left, right] = [bay(side.door, side.rail), bay(side.door, side.rail)]
  const [forward, aft] = [bay(main.door, EJECT), bay(main.door, EJECT)]
  // the tailplanes together, 25 deg trailing edge up and 15 down, then the fins
  // together, 25 either way: both hard over at once, their corners touch
  const [tail, fins] = turns([[-25 * DEGREE, 15 * DEGREE], [25 * DEGREE, -25 * DEGREE]], 60 * DEGREE)
  // the leading edge flaps to the most they droop, and the root extensions with them
  const slat = stroke(0, 30 * DEGREE, 0.6)
  // the nozzles turn with the tail as the game turns them, at no airspeed
  const nozzle = (which: Side) => follow(() => vector({ surfaces: { stabL: tail.value, stabR: tail.value, rudder: fins.value }, toe: 0, pressure: 0 }, which) / NOZZLE)
  return aircraft(points, {
    'stabilator.left': tail,
    'stabilator.right': follow(() => tail.value),
    'rudder.left': fins,
    'rudder.right': follow(() => fins.value),
    'vector.left': nozzle('left'),
    'vector.right': nozzle('right'),
    'aileron.left': stroke(-25 * DEGREE, 25 * DEGREE, 90 * DEGREE),
    'aileron.right': stroke(-25 * DEGREE, 25 * DEGREE, 90 * DEGREE),
    'trailing.left': stroke(-20 * DEGREE, 35 * DEGREE, 60 * DEGREE),
    'trailing.right': stroke(-20 * DEGREE, 35 * DEGREE, 60 * DEGREE),
    slat,
    extension: follow(() => slat.value),
    'bay.left.door': left.door,
    'bay.left.rail': left.rail,
    'bay.right.door': right.door,
    'bay.right.rail': right.rail,
    'bay.main.forward': forward.door,
    'launcher.main.forward.left': forward.rail,
    'launcher.main.forward.right': forward.rail,
    'bay.main.aft': aft.door,
    'launcher.main.aft.left': aft.rail,
    'launcher.main.aft.right': aft.rail,
  })
}
