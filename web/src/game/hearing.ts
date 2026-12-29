// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// How sound travels from what makes it to the ear: how long it takes, where its
// maker was when it left, how the two's motion bends its pitch, what the air
// takes out of it on the way, and the boom of what outruns it. Pure, so it is
// tested where no AudioContext exists.

export interface Place {
  x: number
  y: number
  z: number
}

// speed is how fast sound travels at a height, m/s, in the standard atmosphere.
export function speed(height: number): number {
  return 20.0468 * Math.sqrt(288.15 - 0.0065 * Math.min(Math.max(height, 0), 11000))
}

// dulled is the pitch, Hz, above which the air has taken more than 6 dB from a
// sound over a distance: ISO 9613-1 at 25 °C and 75% humidity, where the loss
// grows about as the pitch to the 1.5 between 500 Hz and 8 kHz.
export function dulled(distance: number): number {
  return Math.min(20000, Math.max(120, 1000 * (6 / (LOSS * Math.max(distance, 1))) ** (1 / 1.5)))
}
const LOSS = 0.0055 // dB a metre at 1 kHz

// arrival is how long, in seconds, until a sound made now at a place reaches an
// ear moving steadily, or null where the ear outruns it. what is the way from the
// ear to the place, and going the ear's velocity.
export function arrival(way: Place, going: Place, sound: number): number | null {
  // the ear at going * t is sound * t from the place
  const closing = way.x * going.x + way.y * going.y + way.z * going.z
  const range = way.x * way.x + way.y * way.y + way.z * way.z
  const a = sound * sound - going.x * going.x - going.y * going.y - going.z * going.z
  if (range === 0) return 0
  if (Math.abs(a) < 1e-6 * sound * sound) return closing > 0 ? range / (2 * closing) : null
  const root = closing * closing + a * range
  if (root < 0) return null
  const near = (-closing + Math.sqrt(root)) / a
  if (a > 0) return near
  // an ear faster than sound meets it only ahead, the first time it can
  const far = (-closing - Math.sqrt(root)) / a
  const first = Math.min(near, far)
  return first >= 0 ? first : null
}

// Heard is what reaches the ear of a moving thing at an instant.
export interface Heard {
  at: Place // where it was when this left it
  time: number // and when, on the world's clock
  distance: number // how far it came, m
  bend: number // how much the two's motion raises its pitch: 1 for none
  bearing: number // the angle off its nose it left at, radians: 0 ahead, π behind
  speed: number // how fast it flew then, m/s
  state: number[] // what else was noted of it then
  boom: number // the Mach number its boom arrives with at this instant, 0 for none
}

const EVERY = 1 / 15 // s between the places kept
const KEPT = 256 // and how many: 17 s, 5.8 km of sound's way
const BEFORE = 24 // s it is taken to have flown as it does when first seen
const GAP = 3 // s unheard of after which it is another thing under the same name
const LEAP = 1500 // m/s: faster than anything flies, so it was put elsewhere
const STATE = 10 // where in a mark its state begins, past its time, place, nose and velocity

const dot = (x: number, y: number, z: number, p: Place) => x * p.x + y * p.y + z * p.z

// Track is a moving sound's past, as far back as its sound may still be on its way.
export class Track {
  private marks: Float64Array[] = [] // oldest first
  private silent = false // nothing had come from it yet when last listened for

  // note keeps where it is at an instant, which way it points, how it flies and
  // what else is to be known of it when its sound arrives.
  note(time: number, at: Place, going: Place, nose: Place, state: readonly number[]): void {
    const marks = this.marks
    const mark = (when: number, x: number, y: number, z: number) => Float64Array.of(when, x, y, z, nose.x, nose.y, nose.z, going.x, going.y, going.z, ...state)
    const newest = marks[marks.length - 1]
    if (newest) {
      const gone = time - newest[0]
      const moved = Math.hypot(at.x - newest[1], at.y - newest[2], at.z - newest[3])
      if (gone < 0 || gone > GAP || moved > LEAP * Math.max(gone, EVERY)) marks.length = 0
    }
    if (marks.length === 0) {
      for (let ago = BEFORE; ago >= 0; ago -= 1) marks.push(mark(time - ago, at.x - going.x * ago, at.y - going.y * ago, at.z - going.z * ago))
      this.silent = false
      return
    }
    // the newest place always follows it; the one before stays once it is old enough
    if (marks.length > 1 && time - marks[marks.length - 2][0] < EVERY) marks[marks.length - 1] = mark(time, at.x, at.y, at.z)
    else marks.push(mark(time, at.x, at.y, at.z))
    if (marks.length > KEPT) marks.shift()
  }

  // carry moves its past into another frame, with the world.
  carry(moved: (p: Place) => Place, turned: (p: Place) => Place): void {
    for (const m of this.marks) {
      const at = moved({ x: m[1], y: m[2], z: m[3] })
      const nose = turned({ x: m[4], y: m[5], z: m[6] })
      const going = turned({ x: m[7], y: m[8], z: m[9] })
      m.set([at.x, at.y, at.z, nose.x, nose.y, nose.z, going.x, going.y, going.z], 1)
    }
  }

  // heard is what of it reaches an ear that moves as given: the latest sound
  // that has had the time to come. Null while none has, which is how something
  // faster than sound comes unheard, and for an ear that outruns it.
  heard(time: number, ear: Place, moving: Place): Heard | null {
    const marks = this.marks
    const c = speed(ear.y)
    let k = marks.length - 1
    const spare = (m: Float64Array) => c * (time - m[0]) - Math.hypot(ear.x - m[1], ear.y - m[2], ear.z - m[3])
    while (k >= 0 && spare(marks[k]) < 0) k--
    if (k < 0) {
      this.silent = marks.length > 0
      return null
    }
    const a = marks[k]
    const b = marks[k + 1] ?? a
    let share = 0
    if (b !== a) {
      // the instant between the two, by halving
      let high = 1
      const between = Float64Array.from(a.subarray(0, 4))
      for (let n = 0; n < 24; n++) {
        const middle = (share + high) / 2
        for (let i = 0; i < 4; i++) between[i] = a[i] + (b[i] - a[i]) * middle
        if (spare(between) >= 0) share = middle
        else high = middle
      }
    }
    const m = a.map((v, i) => v + (b[i] - v) * share)
    const way = { x: ear.x - m[1], y: ear.y - m[2], z: ear.z - m[3] }
    const distance = Math.hypot(way.x, way.y, way.z)
    const over = 1 / Math.max(distance, 1e-3)
    const flown = Math.hypot(m[7], m[8], m[9])
    // the ear's flight from it lowers the pitch, its own flight to the ear raises it
    const going = c - dot(way.x, way.y, way.z, moving) * over
    const coming = Math.max(c - dot(m[7], m[8], m[9], way) * over, 0.05 * c)
    if (going < 0.05 * c) {
      this.silent = false
      return null
    }
    const boom = this.silent && flown > c ? flown / c : 0
    this.silent = false
    const nose = Math.hypot(m[4], m[5], m[6])
    return {
      at: { x: m[1], y: m[2], z: m[3] },
      time: m[0],
      distance,
      bend: Math.min(3, going / coming),
      bearing: nose > 0 ? Math.acos(Math.min(1, Math.max(-1, (dot(m[4], m[5], m[6], way) * over) / nose))) : 0,
      speed: flown,
      state: Array.from(m.subarray(STATE)),
      boom,
    }
  }

  // cut forgets that nothing had come yet, as when the ear is put elsewhere: no
  // boom is told from the leap.
  cut(): void {
    this.silent = false
  }
}
