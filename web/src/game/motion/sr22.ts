// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The Cirrus SR22's motion in the model viewer (cycle.ts aircraft), and the
// SR22T's: the surfaces' throws and rates and the propeller's stops are the
// flight core's (world aircraft/sr22 sr22.go Throw and Rate, piston.go Low and
// High). The doors' times and the propeller's run are estimates.
import {
  aircraft,
  stroke,
  type Aircraft,
  type Motion,
  type Mover,
} from '../cycle'
import { roll, schedule } from '../joints'

const DEGREE = Math.PI / 180

// track runs through [second, value] keys, again and again
function track(keys: number[][]): Mover {
  let clock = 0
  return {
    get value() {
      return schedule(keys, clock)
    },
    step(seconds: number) {
      clock = (clock + seconds) % keys[keys.length - 1][0]
    },
  }
}

// How far a cabin door and its handle turn, and the baggage door
// (tools/sr22/unseen.py OPEN)
const TRAVEL = { door: 80 * DEGREE, handle: 45 * DEGREE, baggage: 100 * DEGREE }

// a cabin door opens once its handle has turned, and shuts before it turns back
const opened = () => ({
  handle: track([
    [0, 0],
    [1, 0],
    [1.5, TRAVEL.handle],
    [7.5, TRAVEL.handle],
    [8, 0],
  ]),
  door: track([
    [0, 0],
    [1.5, 0],
    [4, TRAVEL.door],
    [5, TRAVEL.door],
    [7.5, 0],
    [8, 0],
  ]),
})

// The propeller turns by hand's pace for its blades to be seen, then runs up
// to an idle of 1,000 rpm, drawn as its disc, and down again, rad/s
const RUN = [
  [0, 3],
  [8, 3],
  [10, 105],
  [13, 105],
  [15, 3],
]

function propeller(): { angle: Mover; speed: Mover } {
  const speed = track(RUN)
  let angle = 0
  return {
    speed,
    angle: {
      get value() {
        return angle
      },
      step(seconds: number) {
        angle = roll(angle + speed.value * seconds)
      },
    },
  }
}

// cirrus is either aircraft's motion, by its blades' travel from their fine
// stop to their coarse one
export function cirrus(points: Aircraft, travel: number): Motion {
  const aileron = {
    low: -12.5 * DEGREE,
    high: 12.5 * DEGREE,
    rate: 60 * DEGREE,
  }
  const right = stroke(aileron.low, aileron.high, aileron.rate)
  const [starboard, port, turning] = [opened(), opened(), propeller()]
  return aircraft(points, {
    // trailing edge down is positive: the elevator's goes up 25 degrees and down 15
    elevator: stroke(-25 * DEGREE, 15 * DEGREE, 80 * DEGREE),
    rudder: stroke(-20 * DEGREE, 20 * DEGREE, 60 * DEGREE),
    'aileron.right': right,
    'aileron.left': {
      get value() {
        return -right.value
      },
      step() {}, // the right one's step moves both
    },
    'trailing.left': stroke(0, 35.5 * DEGREE, 5 * DEGREE),
    'trailing.right': stroke(0, 35.5 * DEGREE, 5 * DEGREE),
    'handle.right': starboard.handle,
    'door.right': starboard.door,
    'handle.left': port.handle,
    'door.left': port.door,
    'door.baggage': track([
      [0, 0],
      [1.5, 0],
      [4.5, TRAVEL.baggage],
      [5.5, TRAVEL.baggage],
      [8, 0],
    ]),
    propeller: turning.angle,
    'propeller.speed': turning.speed,
    pitch: stroke(0, travel, travel / 3),
    parachute: { value: 0, step() {} }, // packed: pulled, its covers only vanish
  })
}

export const motion = (points: Aircraft): Motion =>
  cirrus(points, (35 - 14.1) * DEGREE)
