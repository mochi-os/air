// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The pilot's passive infrared search sensor. How far it sees and when a range
// comes are the flight core's to say (world flight/infrared.go, through Core), as they
// are for the bots; the sweep and the tracks are kept here, by the rules the bots'
// are (world games/air/infrared.go). It gives a direction, and a range only once the
// jet has turned enough or another sensor has had the target. Nothing hears it.
import { clutter } from './radar'

export interface Vector { x: number; y: number; z: number }

// Own is the jet that carries it, in the world's axes.
export interface Own {
  aircraft: string
  position: Vector
  velocity: Vector
  attitude: Vector & { w: number }
  height: number // m above the sea
}

export interface Target {
  id: number | string
  aircraft: string
  position: Vector
  velocity: Vector
  height: number
  reheat: number // 0 to 1
  given: boolean // a radar or the link has it now, so its range is known
}

// Weather is what stands in its way: the sun's direction by day, and the cloud layer.
export interface Weather {
  sun: Vector | null
  layer: { base: number; top: number; cover: number } | null
}

// Core is the flight core's part (world wasm/infrared.go).
export interface Core {
  // the chance that one sweep finds a target, how long a sweep takes, and the unit line to it in the jet's own axes
  sight(own: Own, target: Target, against: number, sun: number): { chance: number; sweep: number; way: Vector } | null
  // one sighting added to a track's range finding: the range's error as a share of it, 0 while it has none
  ranging(slot: number, start: 'begin' | 'given' | 'go on', own: Own, line: Vector, range: number, time: number): number
}

// Track is what it holds of one target.
export interface Track {
  id: number | string
  toward: Vector // unit, world axes
  range: number | null // m, with its error in it
  doubt: number // that error's most, as a share of the range
  velocity: Vector | null // m/s, known once the range is
}

const HOLD = 3 // sweeps a track lasts without a sighting (warm_hold)
const SLOTS = 32 // the range findings the core keeps
const SOLID = 300 // m of cloud on the line that stops it wherever the layer is unbroken, as it does an eye

// Held is a track with its slot in the core, when and where it was last seen, the time
// a sweep takes, whether the last one found it, and which way its range is out, -1 to 1.
interface Held extends Track { slot: number; seen: number; at: number; place: Vector; sweep: number; sighted: boolean; out: number }

const scaled = (v: Vector, by: number): Vector => ({ x: v.x * by, y: v.y * by, z: v.z * by })
const more = (a: Vector, b: Vector, by = 1): Vector => ({ x: a.x + b.x * by, y: a.y + b.y * by, z: a.z + b.z * by })
const less = (a: Vector, b: Vector): Vector => ({ x: a.x - b.x, y: a.y - b.y, z: a.z - b.z })
const dot = (a: Vector, b: Vector) => a.x * b.x + a.y * b.y + a.z * b.z

// veiled is the chance that the cloud layer hides a target.
export function veiled(own: number, target: number, range: number, layer: Weather['layer']): number {
  if (!layer) return 0
  const low = Math.min(own, target), high = Math.max(own, target)
  const over = Math.min(high, layer.top) - Math.max(low, layer.base)
  if (over <= 0) return 0
  return layer.cover * Math.min(1, ((over / Math.max(high - low, 1)) * range) / SOLID)
}

export class Search {
  private held = new Map<number | string, Held>()
  private looks = new Map<number | string, number>() // the sweep each target was last passed on
  private core: Core
  private random: () => number

  constructor(core: Core, random: () => number = Math.random) {
    this.core = core
    this.random = random
  }

  clear(): void {
    this.held.clear()
    this.looks.clear()
  }

  // carry takes what is held into another frame, a point and a direction at a time; the
  // core carries its own part.
  carry(point: (v: Vector) => Vector, vector: (v: Vector) => Vector): void {
    for (const held of this.held.values()) {
      held.toward = vector(held.toward)
      held.place = point(held.place)
      if (held.velocity) held.velocity = vector(held.velocity)
    }
  }

  // step looks at every target the sweep has passed since the last, and moves what is
  // held. It turns once round the jet a sweep, so it passes each target once in each
  // wherever that one stands; its field is the core's to judge.
  step(time: number, on: boolean, own: Own, targets: Target[], weather: Weather): Track[] {
    if (!on) {
      this.clear()
      return []
    }
    const present = new Set(targets.map((one) => one.id))
    for (const id of [...this.held.keys(), ...this.looks.keys()]) if (!present.has(id)) this.held.delete(id), this.looks.delete(id)
    for (const target of targets) this.look(time, own, target, weather)
    return [...this.held.values()].map(({ id, toward, range, doubt, velocity }) => ({ id, toward, range, doubt, velocity }))
  }

  private look(time: number, own: Own, target: Target, weather: Weather): void {
    const line = less(target.position, own.position), range = Math.hypot(line.x, line.y, line.z)
    if (!(range > 0)) return
    const toward = scaled(line, 1 / range)
    let against = clutter({ ...own.position, heading: 0, aircraft: own.aircraft }, { ...target.position, id: 0, vx: 0, vy: 0, vz: 0 } as Parameters<typeof clutter>[1])
    if (weather.layer && target.height < weather.layer.base) against = Math.max(against, weather.layer.cover) // under the layer, what is not sea behind it is cloud
    const sight = this.core.sight(own, target, against, weather.sun ? dot(toward, weather.sun) : -1)
    let held = this.held.get(target.id)
    if (sight && sight.sweep > 0) {
      const turn = Math.floor(time / sight.sweep - (Math.atan2(sight.way.z, sight.way.x) / (2 * Math.PI) + 0.5)), last = this.looks.get(target.id)
      this.looks.set(target.id, Math.max(turn, last ?? turn))
      if (last !== undefined && turn > last) {
        const found = this.random() < sight.chance && this.random() >= veiled(own.height, target.height, range, weather.layer)
        if (held) held.sighted = found
        if (found) {
          held ??= this.begin(time, own, target, toward, range, sight.sweep)
          if (held) held.seen = time
        }
      }
    } else {
      this.looks.delete(target.id) // out of its field, in the sun or behind the sea
      if (held) held.sighted = false
    }
    if (!held) return
    if (time - held.seen > HOLD * held.sweep) {
      this.held.delete(target.id)
      return
    }
    if (!held.sighted) {
      // flown on from where it was last seen, once that is known, else kept in the same direction
      if (held.range === null || !held.velocity) return
      const on = less(more(held.place, held.velocity, time - held.at), own.position)
      held.range = Math.hypot(on.x, on.y, on.z) || 1
      held.toward = scaled(on, 1 / held.range)
      return
    }
    if (target.given) this.core.ranging(held.slot, 'given', own, toward, range, time)
    held.toward = toward
    held.doubt = this.core.ranging(held.slot, 'go on', own, toward, range, time)
    // out one way for as long as the track lasts, and its motion about the jet by the same share
    const out = 1 + held.doubt * held.out
    held.range = held.doubt > 0 ? range * out : null
    held.velocity = held.doubt > 0 ? more(own.velocity, less(target.velocity, own.velocity), out) : null
    held.place = more(own.position, toward, range * out)
    held.at = time
  }

  private begin(time: number, own: Own, target: Target, toward: Vector, range: number, sweep: number): Held | undefined {
    const taken = new Set([...this.held.values()].map((one) => one.slot))
    const slot = Array.from({ length: SLOTS }, (_, k) => k).find((k) => !taken.has(k))
    if (slot === undefined) return undefined // more than it can track
    const held: Held = { id: target.id, toward, range: null, doubt: 0, velocity: null, slot, seen: time, at: time, place: target.position, sweep, sighted: true, out: 2 * this.random() - 1 }
    this.core.ranging(slot, 'begin', own, toward, range, time)
    this.held.set(target.id, held)
    return held
  }
}
