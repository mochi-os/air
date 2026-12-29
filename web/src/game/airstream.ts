// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the air going by a jet's canopy sounds like from the seat. Its noise is
// the pressure of the turbulent skin of air on the canopy, which goes with the
// pressure of the air flown into: quiet high up and slow, and fast and low
// louder than the engines behind. Pure, so it is tested where no AudioContext
// exists.
import { speed as sound } from './hearing'
import { coloured, RATE } from './noise'

// density is the air's at a height, kg/m³, in the standard atmosphere.
export function density(height: number): number {
  const h = Math.max(height, 0)
  return h < 11000 ? 1.225 * (1 - 0.0065 * h / 288.15) ** 4.2559 : 0.3639 * Math.exp(-(h - 11000) / 6341.6)
}

// pressure is what the air flown into pushes with, Pa.
export const pressure = (speed: number, height: number): number => 0.5 * density(height) * speed * speed

export interface Airstream {
  gain: number
  top: number // Hz above which little is heard
}
const FULL = 23000 // Pa: 375 kt at the sea, where it is about as loud as the engines at full dry power, a guess
const LEVEL = 0.31 // the alert tones stand 6 dB over it and the engines in full reheat

// airstream is what is heard at a speed and height, by how far the gear hangs
// out: hung gear roars, rough and low. Near the speed of sound shocks stand on
// the canopy and shake its skin of air the harder.
export function airstream(speed: number, height: number, gear = 0): Airstream {
  const q = pressure(speed, height) / FULL
  const mach = speed / sound(height)
  const shocks = 0.35 * Math.exp(-(((mach - 0.98) / 0.07) ** 2))
  return {
    gain: Math.min(LEVEL * (q + (1.6 * gear * q) / (0.3 + q)) * (1 + shocks), 1.6),
    top: (300 + 9 * speed) * (1 - 0.35 * gear),
  }
}

// airstream_shape is the loop: the hiss of the skin of air, strongest where its
// thickness and speed put it, some hundreds of hertz, and falling slowly above.
export function airstream_shape(d: Float32Array): void {
  coloured(d, RATE, (pitch) => {
    const x = Math.log2(pitch / 420)
    return (x < 0 ? -2 * -x - x * x * 0.4 : -2.4 * x - 0.35 * x * x) - (pitch < 30 ? 30 : 0)
  }, 0.2, 31)
}
