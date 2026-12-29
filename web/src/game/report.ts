// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What is heard once and from far off: a burst by its size and by what it goes
// off in, the echoes that roll after it, the boom of what flies faster than
// sound, the sea thrown up and falling back, a missile's motor and a gun heard
// from outside. Pure, so the shapes are tested where no AudioContext exists.
import { coloured, RATE, steepened } from './noise'

const decay = (t: number, over: number) => (t < 0 ? 0 : Math.exp(-t / over))
const clamp = (x: number) => Math.min(1, Math.max(0, x))

// Medium is what a burst goes off in, or on.
export type Medium = 'air' | 'ground' | 'sea' | 'ship'

// SIZES are the bursts laid, as multiples of a missile's warhead's (blast.ts
// magnitude); any other sounds as the nearest.
export const SIZES = [0.5, 1, 2, 4, 8]
export const sized = (magnitude: number): number =>
  SIZES.reduce((best, size) => (Math.abs(Math.log(size / Math.max(magnitude, 0.01))) < Math.abs(Math.log(best / Math.max(magnitude, 0.01))) ? size : best))

// lasts is how long a burst of a size is laid for, s.
export const lasts = (size: number, medium: Medium): number => 2.2 * Math.max(1, Math.sqrt(size)) + (medium === 'air' ? 0 : medium === 'ship' ? 0.6 : 1.6)

// detonation_shape fills a buffer with a burst: a crack, a thump and a long low
// rumble. A blast's push lasts as the cube root of its charge, as its size does,
// so a bigger one cracks lower and rumbles longer. On the ground the earth it
// threw up patters down after it; at sea the water it is in takes the crack, and
// its column hisses as it falls; a ship's hull rings.
export function detonation_shape(d: Float32Array, rate: number, size = 1, medium: Medium = 'air', random: () => number = Math.random): void {
  const long = size ** 0.6
  const sharp = medium === 'sea' ? 0.35 : medium === 'ground' ? 0.8 : 1
  const pitch = 60 / size ** 0.25 // as low as a speaker follows
  // the crack of a small charge is white; a longer push has less of the top
  const top = Math.min(1, 1 / long)
  const deep = 0.03 / long
  let stones = 0
  let edge = 0
  let last = 0
  let grit = 0
  let fall = 0
  for (let i = 0; i < d.length; i++) {
    const t = i / rate
    const white = random() * 2 - 1
    edge += (white - edge) * top
    let v = 0
    if (t < 0.08 * long) v += (edge / Math.sqrt(top)) * decay(t, 0.03 * long) * 1.45 * sharp
    v += Math.sin(t * 2 * Math.PI * pitch) * decay(t, 0.12 * long) * (medium === 'sea' ? 0.7 : 0.5)
    last = (last + deep * white) / (1 + deep)
    v += last * 3.2 * Math.sqrt(long) * decay(t, 0.7 * Math.sqrt(size))
    if (medium === 'ground') {
      // clods and stones coming down, thick at first and then the odd one
      if (t > 0.5 && random() < (40 / rate) * decay(t - 0.5, 0.8)) grit = 0.25 + 0.3 * random()
      grit *= 1 - 260 / rate
      stones += (white - stones) * 0.25
      v += stones * grit * 1.1
    } else if (medium === 'sea') {
      fall += (white - fall) * 0.16
      v += fall * 0.24 * clamp((t - 0.35) / 0.9) * decay(t - 1.3, 0.8)
    } else if (medium === 'ship') {
      for (const [partial, loud, over] of HULL) v += Math.sin(2 * Math.PI * partial * t) * loud * decay(t, over)
    }
    d[i] += v * (d.length / rate - t < 0.05 ? (d.length / rate - t) / 0.05 : 1)
  }
}
// A plate's partials are not a string's: Hz, how loud and how long, s.
const HULL: readonly (readonly [number, number, number])[] = [[74, 0.16, 0.9], [131, 0.12, 0.7], [207, 0.09, 0.55], [342, 0.06, 0.4], [611, 0.035, 0.25]]

// roll_shape fills one ear's buffer with what follows a burst heard from afar:
// the same sound come round by the ground, the sea and the layers of the air,
// one after another and running together, as thunder's does. Each ear has its own.
export const ROLL = 6 // s
export function roll_shape(d: Float32Array, rate: number, random: () => number = Math.random): void {
  const lobes = Array.from({ length: 16 }, () => ({ at: 0.1 + 4.4 * random() ** 1.6, loud: 0.4 + 0.6 * random(), over: 0.12 + 0.4 * random() }))
  let low = 0
  let lower = 0
  for (let i = 0; i < d.length; i++) {
    const t = i / rate
    // the later it comes the farther round it has been, and the duller
    const dull = 0.03 * decay(t, 3) + 0.004
    low += (random() * 2 - 1 - low) * dull
    lower += (low - lower) * dull * 3
    let swell = 0.12 * decay(t, 1.5)
    for (const lobe of lobes) if (t > lobe.at) swell += lobe.loud * clamp((t - lobe.at) / 0.05) * decay(t - lobe.at, lobe.over) * decay(lobe.at, 1.7)
    d[i] = (lower / Math.sqrt(dull)) * swell * 0.75 * Math.min(1, t / 0.08, (ROLL - t) / 0.4)
  }
}

// rolling is how much of that follows a burst: none beside it, all of it from a
// kilometre and more, and less high over the ground that would send it back.
export function rolling(distance: number, height: number): number {
  return clamp((distance - 100) / 1200) * (0.25 + 0.75 * decay(Math.max(height, 0), 2500))
}

// boom_shape is the boom of a jet flying faster than sound: the air pushed up at
// its nose and let go at its tail, two cracks a tenth of a second apart, and the
// same come round after them.
export const BOOM = 1.8 // s
const APART = 0.1
export function boom_shape(d: Float32Array, rate: number, random: () => number = Math.random): void {
  let last = 0
  let under = 0 // what is too low to hear
  for (let i = 0; i < d.length; i++) {
    const t = i / rate
    const white = random() * 2 - 1
    const wave = t < APART ? 1 - (2 * t) / APART : -decay(t - APART, 0.0003) // the tail's crack as sharp as the nose's
    const crack = white * (decay(t, 0.004) + decay(t - APART, 0.004)) * 0.5
    last = (last + 0.025 * white) / 1.025
    const push = Math.min(1, t / 0.0004) * 0.75 * wave
    under += (push - under) * Math.min(1, (2 * Math.PI * 25) / rate)
    d[i] = push - under + Math.min(1, t / 0.0004) * crack + last * 2.6 * decay(t, 0.45) * Math.min(1, (BOOM - t) / 0.1)
  }
}

// boomed is how loud a boom is from a distance, a gain: it falls off as the
// distance to the three quarters, slower than a burst does.
export function boomed(distance: number, mach: number): number {
  return Math.min(1.4, 1.3 * (300 / Math.max(distance, 30)) ** 0.75 * Math.min(1.3, 0.7 + 0.4 * Math.max(mach - 1, 0)))
}

// splash_shape is something heavy going into the sea: the slap, the water thrown
// up, and its falling back.
export const SPLASH = 2.6 // s
export function splash_shape(d: Float32Array, rate: number, random: () => number = Math.random): void {
  let low = 0
  let soft = 0
  for (let i = 0; i < d.length; i++) {
    const t = i / rate
    const white = random() * 2 - 1
    low = (low + 0.05 * white) / 1.05
    soft += (white - soft) * 0.18
    d[i] =
      low * 4 * decay(t, 0.07) +
      Math.sin(2 * Math.PI * (70 * t - 12 * t * t)) * decay(t, 0.1) * 0.5 +
      soft * (0.32 * decay(t, 0.25) + 0.3 * clamp((t - 0.45) / 0.35) * decay(t - 0.8, 0.45)) * Math.min(1, (SPLASH - t) / 0.2)
  }
}
export const SPLASHED = 1500 // m a splash is heard from at most
export const splashed = (distance: number, size = 1): number => Math.min(0.9, (0.9 * size * 80) / Math.max(distance, 80)) * clamp(1.2 - distance / SPLASHED)

// motor_shape is a missile's motor as a loop: a jet of gas so fast that all of it
// tears.
export function motor_shape(d: Float32Array): void {
  coloured(d, RATE, (pitch) => {
    const x = Math.log2(pitch / 620)
    return (x < 0 ? -3 * -x : -4.5 * x) - (pitch < 40 ? 30 : 0)
  }, 0.2, 21)
  steepened(d, 9)
}
