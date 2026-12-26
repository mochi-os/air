// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-35B's motion in the model viewer: the F-35A's, and its powered lift
// worked in the order the game works it (lift.ts)
import { airframe } from '../airframes'
import { type Aircraft, type Motion, type Mover } from '../cycle'
import { spin, stowed, value, type Stages } from '../lift'
import { HOLD, lightning } from './f35a'

const DEGREE = Math.PI / 180

// How far the fan's vanes and the nozzle turn, degrees from straight ahead,
// how far the nozzle swings to a side, and their rates, degrees a second
// (world aircraft/f35 variants.go Lift). DOWN is where a hover holds both.
export const VANE = { least: 41.75, most: 104, rate: 40 }
export const NOZZLE = { most: 95, swing: 12.25, rate: 38 }
const DOWN = 90
const FORWARD = 45 // the nozzle's in a short takeoff's climb: an estimate

// path is where something stands that goes from place to place at a rate,
// and how long the whole way takes
function path(places: number[], rate: number): { at: (seconds: number) => number; seconds: number } {
  const legs = places.slice(1).map((to, i) => ({ from: places[i], to, seconds: Math.abs(to - places[i]) / rate }))
  return {
    at: (seconds) => {
      let left = seconds
      for (const { from, to, seconds: time } of legs) {
        if (left < time) return from + ((to - from) * left) / time
        left -= time
      }
      return places[places.length - 1]
    },
    seconds: legs.reduce((total, leg) => total + leg.seconds, 0),
  }
}

// lifting converts the jet to powered lift, turns its vanes and its nozzle
// through their travel, and converts it back, without end: the doors open, then
// the clutch turns the fan, then the thrust swings down, and back the other way
export function lifting(stages: Stages): Record<string, Mover> {
  const whole = stages.doors + stages.clutch + stages.nozzle
  const vane = path([DOWN, VANE.most, VANE.least, DOWN], VANE.rate)
  const nozzle = path([DOWN, NOZZLE.most, FORWARD, DOWN], NOZZLE.rate)
  const swing = path([0, NOZZLE.swing, -NOZZLE.swing, 0], NOZZLE.rate)
  const work = HOLD + Math.max(vane.seconds, nozzle.seconds) + HOLD + swing.seconds + HOLD
  const cycle = whole + work + whole + HOLD
  const lifted = stowed()
  let clock = 0
  const set = () => {
    const t = clock % cycle
    lifted.converted = Math.min(Math.max(Math.min(t, whole + work + whole - t) / whole, 0), 1)
    const engaged = Math.min(Math.max((lifted.converted * whole - stages.doors - stages.clutch) / stages.nozzle, 0), 1)
    const turned = Math.max(t - whole - HOLD, 0)
    lifted.nozzle = (engaged < 1 ? DOWN * engaged : nozzle.at(turned)) * DEGREE
    lifted.vane = Math.max(engaged < 1 ? DOWN * engaged : vane.at(turned), VANE.least) * DEGREE
    lifted.swing = swing.at(Math.max(t - whole - work + HOLD + swing.seconds, 0)) * DEGREE
  }
  const step = (seconds: number) => {
    // in slices, so that the fan has turned as far after a long frame as after several
    for (let left = seconds; left > 1e-12; left -= 1 / 240) {
      const slice = Math.min(left, 1 / 240)
      clock += slice
      set()
      spin(lifted, slice, stages)
    }
  }
  return Object.fromEntries(
    ['doors', 'fan', 'vane', 'nozzle', 'swing'].map((part, i) => [
      `lift.${part}`,
      {
        get value() {
          return value(part, lifted, stages)!
        },
        // the first steps the system for all
        step: i === 0 ? step : () => {},
      },
    ])
  )
}

export const motion = (points: Aircraft): Motion => lightning(points, lifting(airframe('f35b').lift!))
