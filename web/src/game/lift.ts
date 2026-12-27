// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Powered lift, the F-35B's: how far a jet has converted to it and where its
// fan's vanes and its nozzle stand, for the drawn doors and nozzle. A jet the
// flight core flies here tells it in its state; another's comes from the lever
// its wire record carries (the hook's flag, which such a jet has no hook for)
// and its speed.
import type { STATE } from './flight'

// Layout is where the core's state words stand, handed in: this module is read
// where no page is, and flight.ts needs one.
type Layout = Pick<typeof STATE, 'engine' | 'engine_harm' | 'rundown'>

// Stages is how long each part of a conversion takes, s, one after another
// (world/games/air/flight/lift.go, Convert).
export interface Stages {
  doors: number
  clutch: number
  nozzle: number
}

// Lifted is one jet's lift system as it stands: angles in radians, a thrust's
// from straight ahead.
export interface Lifted {
  converted: number // 0 a plain jet .. 1 all of it at work
  vane: number
  nozzle: number
  swing: number // the nozzle's to the side, its exhaust to port above 0
  fan: number // how far its first row has turned
}

export const stowed = (): Lifted => ({ converted: 0, vane: LEAST, nozzle: 0, swing: 0, fan: 0 })

const RADIAN = 180 / Math.PI
const LEAST = 41.75 / RADIAN // the vanes' rest, the furthest aft they blow
const PACE = 2.5 // rad/s of the drawn nozzle and vanes of a jet known by its record
const SPIN = 60 // rad/s of the fan at work: guessed, and drawn no faster than a frame can show

const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)
const whole = (stages: Stages) => stages.doors + stages.clutch + stages.nozzle

// read is the system of a jet whose state the core gives: the core keeps it in
// the engine slots a jet with one engine leaves idle.
export function read(words: ArrayLike<number>, layout: Layout, into: Lifted = stowed()): Lifted {
  into.converted = words[layout.rundown + 1]
  into.vane = words[layout.engine + 2]
  into.nozzle = words[layout.engine + 3]
  into.swing = words[layout.engine + 7]
  return into
}

// single gives the idle second slot of a one-engined jet the engine's own
// readings, so what the panel, the sounds and the trails read of a right engine
// is that engine. The words are read only after it, never set back.
export function single(words: Float64Array | number[], layout: Layout): void {
  for (const [first, step] of [[layout.engine, 2], [layout.engine + 1, 2], [layout.engine_harm, 1], [layout.rundown, 1]]) words[first + step] = words[first]
}

// rest clears those slots in a state about to be set: nothing converted.
export function rest(words: Float64Array | number[], layout: Layout): void {
  for (let slot = 1; slot < 4; slot++) words[layout.engine + 2 * slot] = words[layout.engine + 2 * slot + 1] = words[layout.rundown + slot] = 0
}

// ready opens a jet's flight converted, as it stands for a takeoff run from a
// ship's deck: the doors open, the clutch in, and the vanes and nozzle left for
// the core to turn from their rest.
export function ready(words: Float64Array | number[], layout: Layout): void {
  words[layout.rundown + 1] = 1
  words[layout.engine + 2] = LEAST
}

// follow works the system of a jet known by its record: the stages run while
// its lever is over, and the thrust leans forward with speed, as it does while
// the wing takes the weight.
export function follow(into: Lifted, lever: boolean, speed: number, dt: number, stages: Stages): Lifted {
  into.converted = within(into.converted + ((lever ? 1 : -1) * dt) / whole(stages), 0, 1)
  const engaged = within((into.converted * whole(stages) - stages.doors - stages.clutch) / stages.nozzle, 0, 1)
  const lean = (90 - 40 * within((speed - 20) / 80, 0, 1)) / RADIAN
  const slew = (from: number, to: number) => from + within(to - from, -PACE * dt, PACE * dt)
  into.nozzle = slew(into.nozzle, lean * engaged)
  into.vane = slew(into.vane, Math.max(lean * engaged, LEAST))
  into.swing = 0
  return into
}

// Stop is the speed brake's switch on a jet its lift carries, whose board stays
// shut: the core brings the jet to a stop and holds it there while the switch is
// out (lift.go raise). from is where the throttle stood as that began, or null.
export interface Stop {
  from: number | null
}

const MOVED = 0.005 // of the throttle's travel: a lever's own unsteadiness, and less than one press of a key

// stop follows that switch for a frame. It says 'begin' as the lift takes it up,
// and 'end' as the pilot moves the throttle or lets the lift go, on which the
// switch goes back in.
export function stop(into: Stop, lifted: Lifted | null | undefined, stages: Stages | undefined, lever: boolean, out: boolean, throttle: number): 'begin' | 'end' | '' {
  const carried = !!lifted && !!stages && lifted.converted * whole(stages) > stages.doors + stages.clutch
  const working = carried && lever
  if (into.from === null) {
    if (!working || !out) return ''
    into.from = throttle
    return 'begin'
  }
  const ended = out && (!lever || (working && Math.abs(throttle - into.from) > MOVED))
  if (ended || !out || !working) into.from = null
  return ended ? 'end' : ''
}

// spin turns the fan while the clutch holds it to the engine.
export function spin(into: Lifted, dt: number, stages: Stages): void {
  const clutched = within((into.converted * whole(stages) - stages.doors) / stages.clutch, 0, 1)
  into.fan = ((((into.fan + SPIN * clutched * dt + Math.PI) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI)) - Math.PI
}

// value is a drive's setting (tools/f35 lift.py): the doors open over the
// first stage, the fan in radians, the rest in degrees.
export function value(part: string, lifted: Lifted, stages: Stages): number | undefined {
  switch (part) {
    case 'doors':
      return within((lifted.converted * whole(stages)) / stages.doors, 0, 1)
    case 'fan':
      return lifted.fan
    case 'vane':
      return lifted.vane * RADIAN
    case 'nozzle':
      return lifted.nozzle * RADIAN
    case 'swing':
      return lifted.swing * RADIAN
    default:
      return undefined
  }
}
